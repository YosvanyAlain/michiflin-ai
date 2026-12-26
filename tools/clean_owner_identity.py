#!/usr/bin/env python3
"""Seed and activate a separately paired, owner-only fresh identity.

No legacy account, contacts, messages, jobs, app data or backup are read by
this module. The old encrypted assets remain untouched. Seeding is a deliberate
operator action after out-of-band owner confirmation; normal sessions only
restore and activate an independently verified clean-namespace backup.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import state_backup  # noqa: E402
from michiflin import config, identity_guard  # noqa: E402
from tools import cutover_identity_once as verified  # noqa: E402
from tools import migrate_relay_once as relay  # noqa: E402


class CleanIdentityError(RuntimeError):
    pass


def _require(value: Any, reason: str) -> None:
    if not value:
        raise CleanIdentityError(reason)


def _is_v2() -> bool:
    return state_backup._namespace() == state_backup.CLEAN2_OWNER_NAMESPACE


def _verifier_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Adapt v2 verifier pairing to the shared candidate validator."""
    if not _is_v2():
        return metadata
    return {"verified": metadata.get("verified"), "owner_address": metadata.get("verifier_address"),
            "owner_fingerprint": metadata.get("verifier_fingerprint"),
            "bot_fingerprint": metadata.get("bot_fingerprint"),
            "chat_id": metadata.get("verifier_chat")}


def _paired_address(metadata: dict[str, Any], owner: str) -> str:
    if _is_v2():
        return str(metadata.get("verifier_address") or "").strip().casefold()
    return str(owner or "").strip().casefold()


def make_marker(metadata: dict[str, Any], owner: str, epoch: str) -> dict[str, Any]:
    observed = str(metadata.get("owner_address") or "").strip().casefold()
    expected = str(owner or "").strip().casefold()
    if _is_v2():
        marker = {"version": 2, "confirmed": True, "fresh_account": True, "epoch": epoch,
                  "owner_address": expected,
                  "owner_fingerprint": identity_guard.normalize_fingerprint(metadata.get("owner_fingerprint", "")),
                  "bot_fingerprint": identity_guard.normalize_fingerprint(metadata.get("bot_fingerprint", "")),
                  "owner_chat": metadata.get("verifier_chat"),
                  "verifier_address": str(metadata.get("verifier_address") or "").strip().casefold(),
                  "verifier_fingerprint": identity_guard.normalize_fingerprint(metadata.get("verifier_fingerprint", "")),
                  "verifier_chat": metadata.get("verifier_chat")}
    else:
        marker = {"version": 1, "confirmed": True, "fresh_account": True, "epoch": epoch,
                  "owner_address": expected,
                  "owner_fingerprint": identity_guard.normalize_fingerprint(metadata.get("owner_fingerprint", "")),
                  "bot_fingerprint": identity_guard.normalize_fingerprint(metadata.get("bot_fingerprint", "")),
                  "owner_chat": metadata.get("chat_id")}
    _require(metadata.get("verified") is True and expected and observed == expected, "owner_not_verified")
    _require(state_backup._clean_origin_valid(marker), "clean_marker_invalid")
    return marker


def _no_other_contacts(candidate: Path, expected_owner: str) -> None:
    """Fail closed rather than carrying any unrelated contacts into the seed."""
    expected = expected_owner.strip().casefold()
    with relay.account_rpc(candidate / "accounts") as rpc:
        account = relay.only_account(rpc)
        # Delta Chat normally lists key contacts; 0x04 additionally lists
        # address contacts. Inspect both, plus blocked contacts, without deletion.
        ids = set(rpc.get_contact_ids(account, 0, None)) | set(rpc.get_contact_ids(account, 0x04, None))
        contacts = [rpc.get_contact(account, cid) for cid in ids if int(cid) > 9]
        contacts += list(rpc.get_blocked_contacts(account))
        for contact in contacts:
            address = str(getattr(contact, "address", "") or "").strip().casefold()
            _require(address == expected, "unexpected_contact_in_new_account")
    # Some low-origin contacts are intentionally omitted by the public contact
    # lists. Inspect the fresh candidate database too; never delete contacts.
    databases = list((candidate / "accounts").rglob("dc.db"))
    _require(len(databases) == 1 and not databases[0].is_symlink(), "candidate_database_invalid")
    with sqlite3.connect(f"file:{databases[0]}?mode=ro", uri=True, timeout=30) as db:
        for (value,) in db.execute("SELECT addr FROM contacts WHERE id > 9"):
            _require(str(value or "").strip().casefold() == expected, "unexpected_contact_in_new_account")


def prepare(candidate: Path, metadata: dict[str, Any], owner: str, epoch: str) -> dict[str, Any]:
    """Start with an independent verified account and a genuinely empty state."""
    _require(candidate.is_dir() and {p.name for p in candidate.iterdir()} == {"accounts"}, "candidate_not_clean")
    _require(re.fullmatch(r"[0-9a-f]{48}", epoch) is not None, "bad_epoch")
    _require(os.getenv("MICHIFLIN_CLEAN_EPOCH", "") == epoch, "epoch_environment_mismatch")
    marker = make_marker(metadata, owner, epoch)
    paired = _paired_address(metadata, owner)
    verified.validate_candidate(candidate, _verifier_metadata(metadata), paired, require_probe=True)
    _no_other_contacts(candidate, paired)
    # This new account has no old tasks. Do not replay any messages accumulated
    # during pairing, including the explicit verification probe. Do not send an
    # unsolicited read receipt; the conversation remains in the new account.
    with relay.account_rpc(candidate / "accounts") as rpc:
        account = relay.only_account(rpc)
        pending = rpc.get_next_msgs(account)
        if pending:
            rpc.set_config(account, "last_msg_id", str(max(int(item) for item in pending)))
    verified._write_json(candidate / state_backup._clean_origin_name(), marker)
    verified._write_json(candidate / "michiflin-state.json", {"version": 5, "flags": {}})
    plaintext = state_backup.archive(candidate)
    state_backup._verify_plaintext(plaintext)
    state_backup._verify_clean_origin(plaintext)
    return marker


def _validate_recovered(path: Path, marker: dict[str, Any], owner: str, *, require_probe: bool) -> None:
    recovered = json.loads((path / state_backup._clean_origin_name()).read_text(encoding="utf-8"))
    _require(recovered == marker and state_backup._clean_origin_valid(recovered), "recovered_marker_mismatch")
    if _is_v2():
        metadata = {"verified": True, "owner_address": marker["verifier_address"],
                    "owner_fingerprint": marker["verifier_fingerprint"], "bot_fingerprint": marker["bot_fingerprint"],
                    "chat_id": marker["verifier_chat"]}
        paired = marker["verifier_address"]
    else:
        metadata = {"verified": True, "owner_address": marker["owner_address"],
                    "owner_fingerprint": marker["owner_fingerprint"], "bot_fingerprint": marker["bot_fingerprint"],
                    "chat_id": marker["owner_chat"]}
        paired = owner
    verified.validate_candidate(path, metadata, paired, require_probe=require_probe,
                                allow_owner_rotation=False)
    _no_other_contacts(path, paired)
    state = json.loads((path / "michiflin-state.json").read_text(encoding="utf-8"))
    _require(state == {"version": 5, "flags": {}}, "new_runtime_state_not_empty")
    _require(not (path / ".github-native-origin-v1.json").exists()
             and not (path / verified.MARKER).exists()
             and not (path / verified.LEGACY_BINDINGS).exists(), "legacy_marker_present")


def seed(candidate: Path, metadata: dict[str, Any], owner: str, epoch: str) -> str:
    """Publish only a verified new-account seed, never restore an old snapshot."""
    _require(state_backup._is_clean_namespace(), "wrong_namespace")
    _require(os.getenv("STATE_BACKUP_STORAGE", "releases") == "releases", "wrong_storage")
    settings = state_backup.configuration()
    _require(settings is not None, "backup_credentials_missing")
    token, repo, password = settings
    state_backup._assert_private(token, repo)
    release = state_backup._release(token, repo)
    _require(release is not None, "private_release_missing")
    anchor = state_backup._get_ref(token, repo, state_backup.RELEASE_TAG)
    seal = state_backup._get_ref(token, repo, state_backup._clean_ready_tag())
    _require(anchor and (not seal or seal == anchor), "clean_seal_mismatch")
    # A sealed account may already contain new activity. Never replace it with
    # the original seed, even when a later operator retries the same command.
    _require(not seal, "clean_identity_already_sealed")
    marker = prepare(candidate, metadata, owner, epoch)
    def _existing():
        import backup_generations
        items = (backup_generations.restoration_assets(token, repo, release)
                 if backup_generations.enabled() else state_backup._assets(token, repo, release["id"]))
        return sorted((x for x in items if state_backup._managed(x)),
                      key=lambda x: (state_backup._created(x), x["id"]), reverse=True)
    existing = _existing()
    if not existing:
        old_dir = os.environ.get("CONFIG_DIR")
        try:
            os.environ["CONFIG_DIR"] = str(candidate)
            state_backup.save(rotate=False)
        finally:
            if old_dir is None:
                os.environ.pop("CONFIG_DIR", None)
            else:
                os.environ["CONFIG_DIR"] = old_dir
        existing = _existing()
    _require(existing, "clean_seed_upload_missing")
    # Verify the downloaded encrypted bytes by extraction and live account/key
    # checks *before* the new namespace becomes eligible for restoration.
    blob = state_backup._download_asset(token, repo, existing[0]["id"])
    plaintext = state_backup.decrypt_backup(blob, password)
    state_backup._verify_plaintext(plaintext)
    state_backup._verify_clean_origin(plaintext)
    with tempfile.TemporaryDirectory(prefix="clean-seed-check-") as root:
        recovered = Path(root) / "recovered"
        state_backup._install_restored(plaintext, recovered)
        _validate_recovered(recovered, marker, owner, require_probe=True)
    state_backup._make_ref(token, repo, state_backup._clean_ready_tag(), anchor)
    _require(state_backup._get_ref(token, repo, state_backup._clean_ready_tag()) == anchor, "clean_seal_unverified")
    with tempfile.TemporaryDirectory(prefix="clean-restore-check-") as root:
        old_dir = os.environ.get("CONFIG_DIR")
        try:
            recovered = Path(root) / "recovered"
            os.environ["CONFIG_DIR"] = str(recovered)
            state_backup.restore()
            _validate_recovered(recovered, marker, owner, require_probe=True)
        finally:
            if old_dir is None:
                os.environ.pop("CONFIG_DIR", None)
            else:
                os.environ["CONFIG_DIR"] = old_dir
    return "verified_and_sealed"


def activate(path: Path, owner: str) -> dict[str, Any]:
    """Verify the new account on every later session; never initialize anew."""
    _require(state_backup._is_clean_namespace(), "wrong_namespace")
    # Private mode, or the invitation mode whose guard already demands a
    # verified contact for every guest. What stays forbidden is the only
    # genuinely unsafe combination: wide open with no invitation at all.
    _require(config.OWNER_ONLY or config.INVITE_AUTO_ACCESS, "owner_only_policy_required")
    _require(config.ALLOWED_SENDERS <= {str(owner or "").strip().casefold()}, "legacy_allowlist_present")
    _require(not config.MAILBOX_PROFILES_JSON and not config.OWNER_NOTICE, "legacy_configuration_present")
    settings = state_backup.configuration()
    _require(settings is not None, "backup_credentials_missing")
    token, repo, _password = settings
    anchor = state_backup._get_ref(token, repo, state_backup.RELEASE_TAG)
    _require(anchor and state_backup._get_ref(token, repo, state_backup._clean_ready_tag()) == anchor,
             "clean_seal_missing")
    marker = json.loads((path / state_backup._clean_origin_name()).read_text(encoding="utf-8"))
    _require(state_backup._clean_origin_valid(marker), "clean_marker_invalid")
    _require(marker["owner_address"] == str(owner or "").strip().casefold(), "owner_mismatch")
    if _is_v2():
        metadata = {"verified": True, "owner_address": marker["verifier_address"],
                    "owner_fingerprint": marker["verifier_fingerprint"], "bot_fingerprint": marker["bot_fingerprint"],
                    "chat_id": marker["verifier_chat"]}
        paired = marker["verifier_address"]
    else:
        metadata = {"verified": True, "owner_address": marker["owner_address"],
                    "owner_fingerprint": marker["owner_fingerprint"], "bot_fingerprint": marker["bot_fingerprint"],
                    "chat_id": marker["owner_chat"]}
        paired = owner
    verified.validate_candidate(path, metadata, paired, require_probe=False,
                                allow_owner_rotation=config.EMAIL_KEY_RECOVERY)
    return marker


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "seed":
        # Operator-only: candidate dir + metadata JSON file; secrets via env.
        metadata = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
        result = seed(Path(sys.argv[2]), metadata, str(metadata.get("owner_address") or ""),
                      os.environ.get("MICHIFLIN_CLEAN_EPOCH", ""))
        print("SAFE_CLEAN_SEED_" + result.upper())
        return
    _require(len(sys.argv) == 2 and sys.argv[1] == "activate", "usage")
    marker = activate(Path(os.environ["CONFIG_DIR"]), os.environ.get("OWNER_ADDRESS", ""))
    environment = Path(os.environ["GITHUB_ENV"])
    with environment.open("a", encoding="utf-8") as stream:
        stream.write("BOT_EPOCH=" + marker["epoch"] + "\n")
        stream.write("BOT_EPOCH_STRICT=1\nBOT_VERIFIED_CONTACTS_ONLY=1\n")
        stream.write("OWNER_PGP_FINGERPRINT=" + marker["owner_fingerprint"] + "\n")
        stream.write("MICHIFLIN_NATIVE_FENCE_REQUIRED=0\nMICHIFLIN_GITHUB_RESUME_ONCE=0\n")
        stream.write("ALLOWED_SENDERS=\nMAILBOX_PROFILES_JSON=\nOWNER_NOTICE=\n")
        # Preserve the generous owner-only margins without enabling invitations.
        # These are application limits, not overrides of provider/platform caps.
        stream.write("USER_MAX_JOBS=5\nUSER_AI_DAILY=0\nUSER_IMAGE_DAILY=0\n")
        stream.write("USER_CODE_DAILY=0\nAI_RESERVE_PERCENT=10\n")
    print("SAFE_CLEAN_OWNER_ACTIVATED")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never log an address, fingerprint, token, secret or message contents.
        print("SAFE_CLEAN_OWNER_FAILED", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
