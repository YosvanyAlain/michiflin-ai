"""Tests for bot log fixes and benign warning filtering (without bumping MINIAPP_RELEASE)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
import requests

import state_backup
from michiflin import app as bot_app, chat, config

REPO = Path(__file__).resolve().parent.parent


class JsonRpcError(Exception):
    pass


def test_discard_delivered_media_skips_deleted_and_special_messages_without_warning(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RETAIN_DOWNLOADED_MEDIA", False)
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    kept_blob = tmp_path / "accounts" / "acc-blobs" / "part2.mp4"
    kept_blob.parent.mkdir(parents=True)
    kept_blob.write_bytes(b"video-bytes")

    def fake_get_message(_acc, mid):
        if mid == 101:
            raise JsonRpcError("{'code': -1, 'message': 'Message Msg#101 does not exist for account 1'}")
        if mid == 102:
            return SimpleNamespace(file=str(kept_blob), state=26, file_mime="video/mp4")
        raise JsonRpcError("{'code': -1, 'message': 'Message Msg#999 does not exist for account 1'}")

    rpc = mock.Mock()
    rpc.get_message.side_effect = fake_get_message
    # Include special chat ID 6 (ARCHIVED_LINK) plus a normal chat 12.
    rpc.get_chatlist_entries.return_value = [6, 12]
    rpc.get_message_ids.side_effect = lambda _a, cid, _i, _d: [102, 999] if cid == 12 else (_ for _ in ()).throw(JsonRpcError("bad chat"))
    monkeypatch.setattr(chat, "_bot", SimpleNamespace(rpc=rpc))
    monkeypatch.setattr(chat, "_accid", 1)

    with mock.patch.object(chat.log, "warning") as warn:
        removed = chat.discard_delivered_media([0, 101, 102])

    assert removed == 1
    assert not kept_blob.exists()
    warn.assert_not_called()


def test_discard_delivered_media_still_fails_closed_on_unexpected_rpc_error(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RETAIN_DOWNLOADED_MEDIA", False)
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    blob = tmp_path / "accounts" / "acc-blobs" / "keep.mp4"
    blob.parent.mkdir(parents=True)
    blob.write_bytes(b"video-bytes")

    rpc = mock.Mock()
    rpc.get_message.return_value = SimpleNamespace(file=str(blob), state=26, file_mime="video/mp4")
    rpc.get_chatlist_entries.side_effect = JsonRpcError("database is locked")
    monkeypatch.setattr(chat, "_bot", SimpleNamespace(rpc=rpc))
    monkeypatch.setattr(chat, "_accid", 1)

    with mock.patch.object(chat.log, "warning") as warn:
        removed = chat.discard_delivered_media([10])

    assert removed == 0
    assert blob.exists()
    warn.assert_called_once()


@pytest.mark.parametrize("msg", [
    "src/smtp/connect.rs:132: SMTP failed to connect to nine.testrun.org ([[ip]]:465): Connection to [[ip]]:465 failed: Network unreachable (os error 101).",
    "src/imap/client.rs:163: IMAP failed to connect to nine.testrun.org ([[ip]]:143): Connection to [[ip]]:143 failed: Network unreachable (os error 101).",
    "src/mimeparser.rs:962: [address] requested a read receipt to [address], ignoring",
    'src/receive_imf.rs:2417: Delete message: "a1e58a2f-641b-4915-9944-02583c4eb87a@localhost" not found.',
    "src/receive_imf.rs:514: Fetched unencrypted message, ignoring",
    "src/scheduler.rs:579: send_smtp_messages failed: Failed to send message: Retry.",
])
def test_benign_core_warnings_are_suppressed_from_warning_log(msg):
    assert bot_app._is_benign_core_warning(msg) is True
    bot_app._core_seen.clear()
    ev = bot_app.EventTypeWarning(msg=msg)
    with mock.patch.object(bot_app.log, "log") as emit, mock.patch.object(bot_app.log, "debug") as dbg:
        bot_app.on_core_event(None, 1, ev)
    emit.assert_not_called()
    dbg.assert_called_once()


def test_real_core_warnings_and_errors_are_still_logged():
    assert bot_app._is_benign_core_warning("src/smtp/connect.rs:99: Authentication failed") is False
    bot_app._core_seen.clear()
    ev = bot_app.EventTypeWarning(msg="src/smtp/connect.rs:99: Authentication failed")
    with mock.patch.object(bot_app.log, "log") as emit:
        bot_app.on_core_event(None, 1, ev)
    emit.assert_called_once()
    # EventTypeError is never suppressed even if text mentions os error 101.
    bot_app._core_seen.clear()
    err_ev = bot_app.EventTypeError(msg="Network unreachable (os error 101)")
    with mock.patch.object(bot_app.log, "log") as emit:
        bot_app.on_core_event(None, 1, err_ev)
    emit.assert_called_once()


def test_state_backup_transient_error_classifier_and_download_retry(monkeypatch):
    r502 = requests.Response()
    r502.status_code = 502
    assert state_backup._is_transient_request_error(requests.HTTPError(response=r502)) is True
    r403 = requests.Response()
    r403.status_code = 403
    assert state_backup._is_transient_request_error(requests.HTTPError(response=r403)) is False
    assert state_backup._is_transient_request_error(requests.Timeout()) is True

    good = mock.Mock()
    good.headers = {"Content-Length": "4"}
    good.raise_for_status.return_value = None
    good.iter_content.return_value = [b"data"]

    bad = mock.Mock()
    bad.raise_for_status.side_effect = requests.HTTPError(response=r502)

    monkeypatch.setattr(state_backup.time, "sleep", lambda _s: None)
    with mock.patch.object(state_backup.requests, "get", side_effect=[bad, good]) as get_mock:
        data = state_backup._download_asset("tok", "owner/repo", 123)
    assert data == b"data"
    assert get_mock.call_count == 2


def test_workflow_guards_oneshot_cutover_and_keeps_v16_miniapp_release():
    wf = (REPO / ".github" / "workflows" / "michiflin.yml").read_text(encoding="utf-8")
    assert 'MINIAPP_RELEASE: "ui-premium-20261205-v16"' in wf
    assert "if: ${{ env.MINIAPP_RELEASE == 'public-private-20261119-v1' && env.PUBLIC_ACCESS_RELEASE == 'private-invites-20261119-v1' }}" in wf
    assert "actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce" in wf
    assert "denoland/setup-deno@22d081ff2d3a40755e97629de92e3bcbfa7cf2ed" in wf
    assert "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9" in wf
