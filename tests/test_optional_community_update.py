"""Opt-in update keeps the exact preceding package and never sends attachments."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from michiflin import app_compat, config, miniapp, state


def previous():
    return app_compat.stable_v19_build(config.BOT_EPOCH, str(miniapp.APP_DIR), miniapp.APP_FILES)


def test_lite_package_does_not_admit_removed_reader_in_either_policy(monkeypatch):
    monkeypatch.setattr(config,'BOT_EPOCH','synthetic-epoch')
    for strict in (True,False):
        monkeypatch.setattr(config,'MINIAPP_CURRENT_ONLY',strict)
        assert previous()==''
        assert miniapp.compatible_build({'epoch':config.BOT_EPOCH,'build':miniapp.app_build()})
        assert not miniapp.compatible_build({'epoch':config.BOT_EPOCH,'build':'retired0000'})


def test_historical_manifest_cannot_restore_removed_current_resources():
    import hashlib,json
    directory=Path('michiflin/compat/stable-v19')
    manifest=json.loads((directory/'manifest.json').read_text())
    assert hashlib.sha256((directory/'app.js').read_bytes()).hexdigest()==manifest['app.js']
    assert not set(manifest)<=set(miniapp.APP_FILES)
    assert previous()==''


def test_announce_once_inside_existing_instance_under_concurrent_hello(monkeypatch):
    entry = {'build': 'previous01'}
    monkeypatch.setattr(miniapp, '_apps', lambda: {'123': entry})
    monkeypatch.setattr(miniapp, 'app_build', lambda: 'newbuild01')
    monkeypatch.setattr(miniapp, '_status_allowed', Mock(return_value=True))
    send = Mock(return_value=True)
    monkeypatch.setattr(miniapp, '_send_status', send)
    attachment = Mock(); monkeypatch.setattr(miniapp, 'send_app', attachment)
    monkeypatch.setattr(state, '_save_soon', Mock())
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(miniapp.announce_optional_update, [123] * 8))
    send.assert_called_once()
    assert send.call_args.args[0] == 123
    payload = send.call_args.args[1]
    assert payload['t'] == 'push' and payload['kind'] == 'notice'
    assert 'Tú decides' in payload['data']['es']
    attachment.assert_not_called()
    assert entry['build'] == 'previous01'


def test_revoked_binding_not_notified_and_failed_delivery_can_retry(monkeypatch):
    entry = {'build': 'previous01'}
    monkeypatch.setattr(miniapp, '_apps', lambda: {'123': entry})
    monkeypatch.setattr(miniapp, 'app_build', lambda: 'newbuild01')
    allowed = Mock(return_value=False); monkeypatch.setattr(miniapp, '_status_allowed', allowed)
    send = Mock(return_value=False); monkeypatch.setattr(miniapp, '_send_status', send)
    monkeypatch.setattr(state, '_save_soon', Mock())
    miniapp.announce_optional_update(123); send.assert_not_called()
    allowed.return_value = True
    miniapp.announce_optional_update(123)
    assert not entry.get('optional_update_notice')
    send.return_value = True
    miniapp.announce_optional_update(123)
    assert send.call_count == 2 and entry['optional_update_notice'] == 'newbuild01'


def test_workflow_no_longer_has_automatic_owner_refresh():
    source = Path('.github/workflows/michiflin.yml').read_text()
    assert 'deliver_owner_refresh' not in source
    assert 'OWNER_UI_REFRESH_REVISION' not in source
    assert "cancel-in-progress: false" in source


def test_current_only_rejects_even_a_valid_historical_baseline(monkeypatch):
    monkeypatch.setattr(config,'MINIAPP_CURRENT_ONLY',True)
    monkeypatch.setattr(miniapp,'app_build',lambda:'current')
    monkeypatch.setattr(app_compat,'stable_v19_build',lambda *a:'historical')
    assert not miniapp.compatible_build({'epoch':config.BOT_EPOCH,'build':'historical'})
    assert miniapp.compatible_build({'epoch':config.BOT_EPOCH,'build':'current'})
