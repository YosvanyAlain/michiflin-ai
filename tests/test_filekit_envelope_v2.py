"""Filekit envelope v2: purpose/sender/expiry/context separation, dual v1.

Synthetic and offline. The seal helpers re-implement the wire format from the
specification (HKDF info ``michiflin-filekit/v2/<purpose>``, AAD
``michiflin-filekit/v2|<purpose>|<keyId>|<sender>|<exp>|<ctxHash>`` with a
length-prefixed context hash) instead of calling the code under test, and a
fixed vector plus a Node run of the vendored mini-app bundle pin the
JS<->Python format without a browser.
"""
import base64
import hashlib
import io
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from michiflin import chat, config, filekit, filekit_crypto, miniapp, state

OWNER = "owner@example.invalid"
OTHER = "other@example.invalid"
ROOT = Path(__file__).resolve().parent.parent

CONTEXTS = {
    "import-digest": ["prepare_import", "", "copia.txt", "5"],
    "write-text": ["write", "/doc.txt", "version-sintetica"],
    "join-hash": ["join_raw", "", "unido.rar", "1", "/a.001"],
    "rar-selection": ["rar_extract", "", "salida", "/a.rar", "1", "/a.rar"],
    "rar-list-password": ["rar_list", "/a.rar", "1", "/a.rar"],
    "rar-extract-password": ["rar_extract", "", "salida", "/a.rar", "1", "/a.rar"],
    "archive-create-password": ["archive_create", "", "x.zip", "zip", "0", "1", "/doc.txt"],
    "archive-extract-password": ["archive_extract", "", "salida", "/a.zip", "1", "/a.zip"],
}
TEXT_PURPOSES = {"write-text", "join-hash", "rar-selection"}


@pytest.fixture(autouse=True)
def clean_replay_cache():
    filekit_crypto._replay_cache.clear()
    yield
    filekit_crypto._replay_cache.clear()


def enc(data):
    return base64.b64encode(data).decode()


def public(private):
    return private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def context_hash(fields):
    digest = hashlib.sha256()
    for field in fields:
        raw = str(field).encode()
        digest.update(len(raw).to_bytes(4, "big") + raw)
    return digest.hexdigest()


def seal_v2(text, purpose, context, sender=OWNER, exp=None):
    info = filekit_crypto.public_key(sender)
    private = X25519PrivateKey.generate()
    shared = private.exchange(
        X25519PublicKey.from_public_bytes(base64.b64decode(info["publicKey"])))
    nonce = b"\x11" * 12
    exp = int(time.time()) + 1800 if exp is None else exp
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce,
               info=f"michiflin-filekit/v2/{purpose}".encode()).derive(shared)
    aad = (f"michiflin-filekit/v2|{purpose}|{info['keyId']}|{info['sender']}|{exp}|"
           f"{context_hash(context)}").encode()
    ciphertext = ChaCha20Poly1305(key).encrypt(nonce, text.encode(), aad)
    return {"v": 2, "purpose": purpose, "keyId": info["keyId"], "sender": info["sender"],
            "exp": exp, "ephemeral": enc(public(private)), "nonce": enc(nonce),
            "ciphertext": enc(ciphertext)}


def seal_v1(text):
    info = filekit_crypto.public_key()
    private = X25519PrivateKey.generate()
    shared = private.exchange(
        X25519PublicKey.from_public_bytes(base64.b64decode(info["publicKey"])))
    nonce = b"\x22" * 12
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce,
               info=b"michiflin-filekit-password-v1").derive(shared)
    ciphertext = ChaCha20Poly1305(key).encrypt(
        nonce, text.encode(), b"michiflin-filekit-password-v1|" + info["keyId"].encode())
    return {"keyId": info["keyId"], "ephemeral": enc(public(private)),
            "nonce": enc(nonce), "ciphertext": enc(ciphertext)}


def open_envelope(envelope, purpose, context=None, sender=OWNER, allow_legacy=False):
    context = CONTEXTS[purpose] if context is None else context
    decrypt = filekit_crypto.decrypt_text if purpose in TEXT_PURPOSES else filekit_crypto.decrypt
    return decrypt(envelope, purpose=purpose, context=context, sender=sender,
                   allow_legacy=allow_legacy)


def test_roundtrip_every_purpose_and_sender_normalization():
    for purpose, context in CONTEXTS.items():
        envelope = seal_v2("secreto-sintetico", purpose, context, sender="Owner@Example.Invalid")
        assert envelope["v"] == 2 and envelope["purpose"] == purpose
        assert "secreto" not in str(envelope)
        assert open_envelope(envelope, purpose, context) == "secreto-sintetico"


def test_cross_purpose_matrix_is_rejected():
    for sealed_purpose, context in CONTEXTS.items():
        envelope = seal_v2("secreto-sintetico", sealed_purpose, context)
        for presented_purpose in CONTEXTS:
            if presented_purpose == sealed_purpose:
                continue
            # As captured (purpose claim intact) and with the claim rewritten
            # to the target purpose: both must fail, neither may consume it.
            with pytest.raises(filekit.FileKitError):
                open_envelope(envelope, presented_purpose)
            forged = dict(envelope, purpose=presented_purpose)
            with pytest.raises(filekit.FileKitError):
                open_envelope(forged, presented_purpose)
        assert open_envelope(envelope, sealed_purpose, context) == "secreto-sintetico"


def test_altered_context_is_rejected():
    for purpose, context in CONTEXTS.items():
        envelope = seal_v2("secreto-sintetico", purpose, context)
        altered = list(context)
        altered[1] = altered[1] + "-alterado" if altered[1] else "alterado"
        with pytest.raises(filekit.FileKitError):
            open_envelope(envelope, purpose, altered)
        with pytest.raises(filekit.FileKitError):
            open_envelope(envelope, purpose, context + ["extra"])
        assert open_envelope(envelope, purpose, context) == "secreto-sintetico"


def test_foreign_sender_is_rejected():
    envelope = seal_v2("clave-sintetica", "archive-extract-password",
                       CONTEXTS["archive-extract-password"])
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, "archive-extract-password", sender=OTHER)
    forged = dict(envelope, sender=filekit_crypto.sender_tag(OTHER))
    with pytest.raises(filekit.FileKitError):
        open_envelope(forged, "archive-extract-password", sender=OTHER)
    assert open_envelope(envelope, "archive-extract-password") == "clave-sintetica"


def test_expiry_is_enforced_and_bound():
    purpose, context = "write-text", CONTEXTS["write-text"]
    now = int(time.time())
    expired = seal_v2("texto", purpose, context, exp=now - 3600)
    with pytest.raises(filekit.FileKitError, match="secret_expired"):
        open_envelope(expired, purpose, context)
    far_future = seal_v2("texto", purpose, context, exp=now + 7200)
    with pytest.raises(filekit.FileKitError, match="secret_expired"):
        open_envelope(far_future, purpose, context)
    envelope = seal_v2("texto", purpose, context)
    with pytest.raises(filekit.FileKitError, match="secret_invalid"):
        open_envelope(dict(envelope, exp=envelope["exp"] + 60), purpose, context)
    assert open_envelope(envelope, purpose, context) == "texto"


def test_replay_with_fresh_request_is_rejected():
    purpose, context = "archive-create-password", CONTEXTS["archive-create-password"]
    envelope = seal_v2("clave-sintetica", purpose, context)
    assert open_envelope(envelope, purpose, context) == "clave-sintetica"
    with pytest.raises(filekit.FileKitError, match="secret_expired"):
        open_envelope(envelope, purpose, context)
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, "archive-extract-password")


def test_tampered_copy_of_used_envelope_is_invalid_not_expired():
    purpose, context = "archive-extract-password", CONTEXTS["archive-extract-password"]
    envelope = seal_v2("clave-sintetica", purpose, context)
    assert open_envelope(envelope, purpose, context) == "clave-sintetica"
    body = bytearray(base64.b64decode(envelope["ciphertext"]))
    body[0] ^= 1
    tampered = dict(envelope, ciphertext=base64.b64encode(body).decode())
    with pytest.raises(filekit.FileKitError, match="secret_invalid"):
        open_envelope(tampered, purpose, context)
    # The intact envelope is still a replay, reported as expired/used.
    with pytest.raises(filekit.FileKitError, match="secret_expired"):
        open_envelope(envelope, purpose, context)


def test_malformed_or_downgraded_v2_is_rejected():
    purpose, context = "import-digest", CONTEXTS["import-digest"]
    envelope = seal_v2("a" * 64, purpose, context)
    for mutated in (dict(envelope, extra="x"),
                    {k: v for k, v in envelope.items() if k != "purpose"},
                    {k: v for k, v in envelope.items() if k != "sender"},
                    dict(envelope, v=1),
                    dict(envelope, v="2"),
                    dict(envelope, exp=str(envelope["exp"]))):
        with pytest.raises(filekit.FileKitError):
            open_envelope(mutated, purpose, context)
    assert open_envelope(envelope, purpose, context) == "a" * 64


def test_legacy_v1_only_under_dual_conditions():
    purpose, context = "write-text", CONTEXTS["write-text"]
    envelope = seal_v1("texto-heredado")
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, purpose, context, allow_legacy=False)
    assert open_envelope(envelope, purpose, context, allow_legacy=True) == "texto-heredado"
    # Single-use even in the dual window, and no cross-purpose second life.
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, purpose, context, allow_legacy=True)
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, "archive-create-password", allow_legacy=True)


def test_legacy_v1_rar_password_pair_is_the_only_reuse():
    envelope = seal_v1("clave-sintetica")
    assert open_envelope(envelope, "rar-list-password", allow_legacy=True) == "clave-sintetica"
    assert open_envelope(envelope, "rar-extract-password", allow_legacy=True) == "clave-sintetica"
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, "rar-extract-password", allow_legacy=True)
    with pytest.raises(filekit.FileKitError):
        open_envelope(envelope, "archive-extract-password", allow_legacy=True)


def test_replay_cache_fails_closed_when_full(monkeypatch):
    monkeypatch.setattr(filekit_crypto, "_REPLAY_CACHE_MAX", 2)
    purpose, context = "import-digest", CONTEXTS["import-digest"]
    for _ in range(2):
        assert open_envelope(seal_v2("b" * 64, purpose, context), purpose, context) == "b" * 64
    with pytest.raises(filekit.FileKitError, match="secret_expired"):
        open_envelope(seal_v2("b" * 64, purpose, context), purpose, context)


def test_reply_v2_binds_purpose_sender_expiry_context():
    private = X25519PrivateKey.generate()
    envelope = filekit_crypto.encrypt_reply(
        enc(public(private)), b"contenido", purpose="read-reply",
        context=["read", "/doc.txt"], sender=OWNER)
    assert set(envelope) == {"v", "purpose", "sender", "exp", "ephemeral", "nonce", "ciphertext"}
    assert envelope["sender"] == filekit_crypto.sender_tag(OWNER)
    assert int(time.time()) < envelope["exp"] <= int(time.time()) + filekit_crypto.REPLY_TTL + 5
    peer = X25519PublicKey.from_public_bytes(base64.b64decode(envelope["ephemeral"]))
    nonce = base64.b64decode(envelope["nonce"])
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce,
               info=b"michiflin-filekit/v2/read-reply").derive(private.exchange(peer))
    aad = (f"michiflin-filekit/v2|read-reply|{enc(public(private))}|{envelope['sender']}|"
           f"{envelope['exp']}|{context_hash(['read', '/doc.txt'])}").encode()
    assert ChaCha20Poly1305(key).decrypt(
        nonce, base64.b64decode(envelope["ciphertext"]), aad) == b"contenido"


def test_reply_v1_legacy_format_is_unchanged():
    private = X25519PrivateKey.generate()
    envelope = filekit_crypto.encrypt_reply(enc(public(private)), b"contenido", version=1)
    assert set(envelope) == {"ephemeral", "nonce", "ciphertext"}
    peer = X25519PublicKey.from_public_bytes(base64.b64decode(envelope["ephemeral"]))
    nonce = base64.b64decode(envelope["nonce"])
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce,
               info=b"michiflin-filekit-reply-v1").derive(private.exchange(peer))
    aad = b"michiflin-filekit-reply-v1|" + enc(public(private)).encode()
    assert ChaCha20Poly1305(key).decrypt(
        nonce, base64.b64decode(envelope["ciphertext"]), aad) == b"contenido"


# Fixed wire vector: server private 0x01*32, sender secret 0x02*32, ephemeral
# private 0x03*32, nonce 0x04*12, exp 1893456000. Generated from the spec
# independently of filekit_crypto; any format drift breaks it.
FIXED_ENVELOPE = {
    "v": 2, "purpose": "archive-extract-password", "keyId": "vector-key-id-0001",
    "sender": "a8d8584f71685f172b5f55a1277b15f3", "exp": 1893456000,
    "ephemeral": "Xf7dO2vUf2+ijuFdlp1bsOpTd01Ii9r53xxuASSz7yI=",
    "nonce": "BAQEBAQEBAQEBAQE",
    "ciphertext": "w9mTzOxRUedog2nEJrhV+ALCm+A6wMy9nzeT/Jm3kQ==",
}
FIXED_REPLY = {
    "v": 2, "purpose": "read-reply", "sender": "a8d8584f71685f172b5f55a1277b15f3",
    "exp": 1893456000, "ephemeral": "9bLW5g+Ud+MQwpgtqqbJE2wQihd3xZR+RI+jfWgXRVc=",
    "nonce": "BwcHBwcHBwcHBwcH",
    "ciphertext": "S7+JwYVyxeQLuS6PqM+Hs9szo5H7RiTWRBo4bA170Kus46M=",
}
FIXED_REPLY_PUBLIC = "UKYUCbHd0DJemxa3AOcZ6XcsBwALG9d4bpB8ZT0gSV0="


def test_fixed_vector_python_side(monkeypatch):
    monkeypatch.setattr(filekit_crypto, "_PRIVATE",
                        X25519PrivateKey.from_private_bytes(b"\x01" * 32))
    monkeypatch.setattr(filekit_crypto, "_KEY_ID", "vector-key-id-0001")
    monkeypatch.setattr(filekit_crypto, "_SENDER_SECRET", b"\x02" * 32)
    monkeypatch.setattr(filekit_crypto, "_now", lambda: 1893456000 - 600)
    assert filekit_crypto.sender_tag("vector@example.invalid") == FIXED_ENVELOPE["sender"]
    assert filekit_crypto.decrypt(
        FIXED_ENVELOPE, purpose="archive-extract-password",
        context=["archive_extract", "", "salida", "/a.rar", "1", "/a.rar"],
        sender="vector@example.invalid") == "clave-vector-ñ"


NODE_SCRIPT = r"""
const fs = require('fs'), vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const ctx = { console, crypto: globalThis.crypto, TextEncoder, TextDecoder, btoa, atob, Blob };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(input.bundle, 'utf8'), ctx);
const F = ctx.FileKitCrypto;
const out = { sealed: {}, checks: {} };
const attempt = (fn) => { try { fn(); return 'accepted'; } catch (e) { return e.message; } };

// Fixed reply vector under a fixed clock (reply private key 0x05 * 32).
ctx.__fixedNowMs = (input.fixedReply.exp - 600) * 1000;
vm.runInContext('globalThis.__realDateNow = Date.now; Date.now = () => __fixedNowMs;', ctx);
const fixedReplyKey = {
  publicKey: input.fixedReplyPublic,
  // Construct inside the bundle's realm so its Uint8Array check passes.
  secretKey: vm.runInContext('new Uint8Array(32).fill(5)', ctx),
};
out.fixedReplyText = new TextDecoder().decode(F.openReply(
  fixedReplyKey, input.fixedReply, 'read-reply', ['read', '/doc.txt'], input.fixedReply.sender));
vm.runInContext('Date.now = __realDateNow;', ctx);

// Seal one envelope per purpose for the bot to open.
for (const [purpose, context] of Object.entries(input.contexts)) {
  const seal = ['write-text', 'join-hash', 'rar-selection'].includes(purpose)
    ? F.sealText : F.seal;
  out.sealed[purpose] = seal(input.info, 'secreto-js', purpose, context);
}
// No sender tag / no v2 announcement: refuse instead of downgrading to v1.
out.checks.sealWithoutSender = attempt(() =>
  F.seal({ keyId: input.info.keyId, publicKey: input.info.publicKey },
         'clave', 'archive-extract-password', input.contexts['archive-extract-password']));
out.checks.sealUnknownPurpose = attempt(() =>
  F.seal(input.info, 'clave', 'otra-cosa', ['x']));

// Open the bot's v2 reply, then every tampered variant.
ctx.__replySecret = input.replySecret;
const replyKey = {
  publicKey: input.replyPublic,
  secretKey: vm.runInContext(
    'Uint8Array.from(atob(__replySecret), (c) => c.charCodeAt(0))', ctx),
};
const freshKey = () => ({ publicKey: replyKey.publicKey, secretKey: replyKey.secretKey.slice() });
out.replyText = new TextDecoder().decode(F.openReply(
  freshKey(), input.reply, 'read-reply', ['read', '/doc.txt'], input.info.sender));
out.checks.replyCrossPurpose = attempt(() => F.openReply(
  freshKey(), input.reply, 'rar-list-reply', ['read', '/doc.txt'], input.info.sender));
out.checks.replyAlteredContext = attempt(() => F.openReply(
  freshKey(), input.reply, 'read-reply', ['read', '/otro.txt'], input.info.sender));
out.checks.replyForeignSender = attempt(() => F.openReply(
  freshKey(), input.reply, 'read-reply', ['read', '/doc.txt'], '0'.repeat(32)));
out.checks.replyExpired = attempt(() => F.openReply(
  freshKey(), { ...input.reply, exp: Math.floor(Date.now() / 1000) - 3600 },
  'read-reply', ['read', '/doc.txt'], input.info.sender));
out.checks.replyLegacyV1 = attempt(() => F.openReply(
  freshKey(), input.replyV1, 'read-reply', ['read', '/doc.txt'], input.info.sender));
process.stdout.write(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_node_bundle_interoperates_without_browser(tmp_path):
    info = filekit_crypto.public_key(OWNER)
    reply_private = X25519PrivateKey.generate()
    reply_public = enc(public(reply_private))
    reply = filekit_crypto.encrypt_reply(
        reply_public, "contenido-bot-ñ".encode(), purpose="read-reply",
        context=["read", "/doc.txt"], sender=OWNER)
    reply_v1 = filekit_crypto.encrypt_reply(reply_public, b"contenido", version=1)
    script = tmp_path / "envelope-node-check.js"
    script.write_text(NODE_SCRIPT)
    payload = {
        "bundle": str(ROOT / "webxdc/vendor/noble/filekit-crypto.js"),
        "info": info, "contexts": CONTEXTS,
        "reply": reply, "replyV1": reply_v1, "replyPublic": reply_public,
        "replySecret": enc(reply_private.private_bytes(
            serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
            serialization.NoEncryption())),
        "fixedReply": FIXED_REPLY, "fixedReplyPublic": FIXED_REPLY_PUBLIC,
    }
    result = subprocess.run(["node", str(script)], input=json.dumps(payload),
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["fixedReplyText"] == "contenido-vector-ñ"
    assert out["replyText"] == "contenido-bot-ñ"
    assert out["checks"] == {
        "sealWithoutSender": "secret_invalid",
        "sealUnknownPurpose": "secret_invalid",
        "replyCrossPurpose": "secret_invalid",
        "replyAlteredContext": "secret_invalid",
        "replyForeignSender": "secret_invalid",
        "replyExpired": "secret_expired",
        "replyLegacyV1": "secret_invalid",
    }
    for purpose, context in CONTEXTS.items():
        assert open_envelope(out["sealed"][purpose], purpose, context) == "secreto-js"


@pytest.fixture
def api_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "JOB_ROOT", tmp_path / "jobs")
    monkeypatch.setattr(config, "MIN_FREE_DISK_BYTES", 0)
    monkeypatch.setattr(state, "check_work_allowed", lambda *a, **k: None)
    previous_sender = chat.sender()
    chat.set_sender(OWNER)
    space = filekit.Workspace(OWNER)
    space.put("", [{"path": "doc.txt", "source": io.BytesIO(b"antes"), "mime": "text/plain"},
                   {"path": "otro.txt", "source": io.BytesIO(b"otro"), "mime": "text/plain"}])
    yield space
    chat.set_sender(previous_sender)


def call(action, build="current", **args):
    if build is not None:
        args["_filekit_build"] = build
    return miniapp.op_filekit(31, {"action": action, **args}, "es")


def test_api_current_build_rejects_v1_and_forces_v2_reply(api_workspace):
    space = api_workspace
    version = space.content("/doc.txt")[0]["blob"]
    with pytest.raises(miniapp.AppError):
        call("write", path="/doc.txt", version=version, sealed=seal_v1("nuevo"))
    with pytest.raises(miniapp.AppError):
        call("write", build=None, path="/doc.txt", version=version, sealed=seal_v1("nuevo"))
    assert space.content("/doc.txt")[1].read_bytes() == b"antes"
    private = X25519PrivateKey.generate()
    result = call("read", path="/doc.txt", replyKey=enc(public(private)))
    assert result["sealed"]["v"] == 2 and result["sealed"]["purpose"] == "read-reply"


def test_api_previous_build_dual_v1_and_v1_reply(api_workspace):
    space = api_workspace
    version = space.content("/doc.txt")[0]["blob"]
    call("write", build="previous", path="/doc.txt", version=version, sealed=seal_v1("desde-v1"))
    assert space.content("/doc.txt")[1].read_bytes() == b"desde-v1"
    private = X25519PrivateKey.generate()
    # Even claiming v2, the previous build only ever receives v1 replies.
    result = call("read", build="previous", path="/doc.txt",
                  replyKey=enc(public(private)), replyVersion=2)
    assert set(result["sealed"]) == {"ephemeral", "nonce", "ciphertext"}


def test_api_context_alteration_and_replay_are_rejected(api_workspace):
    space = api_workspace
    version = space.content("/doc.txt")[0]["blob"]
    other_version = space.content("/otro.txt")[0]["blob"]
    envelope = seal_v2("nuevo", "write-text", ["write", "/doc.txt", version])
    with pytest.raises(miniapp.AppError):
        call("write", path="/otro.txt", version=other_version, sealed=envelope)
    assert space.content("/otro.txt")[1].read_bytes() == b"otro"
    call("write", path="/doc.txt", version=version, sealed=envelope)
    assert space.content("/doc.txt")[1].read_bytes() == b"nuevo"
    # Re-presenting the consumed envelope under a fresh request id fails
    # even with the now-current version in the cleartext arguments.
    current_version = space.content("/doc.txt")[0]["blob"]
    with pytest.raises(miniapp.AppError):
        call("write", path="/doc.txt", version=current_version, sealed=envelope)
    assert space.content("/doc.txt")[1].read_bytes() == b"nuevo"


def test_filekit_build_classification(monkeypatch):
    monkeypatch.setattr(miniapp, "app_build", lambda: "current-build")
    monkeypatch.setattr(miniapp, "compatible_build",
                        lambda entry: entry.get("build") in ("current-build", "previous-build"))
    epoch = config.BOT_EPOCH
    assert miniapp.filekit_build_class({"build": "current-build", "epoch": epoch}) == "current"
    assert miniapp.filekit_build_class({"build": "previous-build", "epoch": epoch}) == "previous"
    assert miniapp.filekit_build_class({"build": "retired-build", "epoch": epoch}) == ""
    assert miniapp.filekit_build_class({"build": "current-build", "epoch": "other"}) == ""
    assert miniapp.filekit_build_class({}) == ""
