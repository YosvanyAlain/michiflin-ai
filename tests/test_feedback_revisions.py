import pytest
from tests.test_wave8_features import _fresh_state
from michiflin import community_chat as c, config, miniapp, app_compat


def test_explicit_revision_read_and_isolation(monkeypatch, tmp_path):
    _fresh_state(monkeypatch, tmp_path)
    monkeypatch.setattr(config, 'OWNER_ADDRESS', 'owner@x.org')
    def call(who, action, **kw):
        return c.handle_feedback(who, dict(do=action, **kw))
    tid = call('user@x.org', 'submit', text='Una sugerencia de prueba', category='idea')['ticket']['id']
    assert call('owner@x.org', 'list')['tickets'][0]['unread']
    assert call('owner@x.org', 'summary')['unread_count'] == 1
    with pytest.raises(c.CommunityError):
        call('other@x.org', 'read', id=tid, revision=1)
    call('owner@x.org', 'read', id=tid, revision=1)
    assert call('owner@x.org', 'summary')['unread_count'] == 0
    call('owner@x.org', 'reply', id=tid, text='Respuesta de prueba')
    call('owner@x.org', 'reply', id=tid, text='Otra respuesta de prueba')
    call('user@x.org', 'read', id=tid, revision=2)
    assert call('user@x.org', 'get', id=tid)['ticket']['unread']
    assert call('owner@x.org', 'get', id=tid)['ticket']['recipient_read_revision'] == 2
    call('user@x.org', 'read', id=tid, revision=1)
    assert call('owner@x.org', 'get', id=tid)['ticket']['recipient_read_revision'] == 2
    for rev in (True, 0, 4, '3'):
        with pytest.raises(c.CommunityError):
            call('user@x.org', 'read', id=tid, revision=rev)
    call('user@x.org', 'read', id=tid, revision=3)
    assert call('user@x.org', 'summary')['unread_count'] == 0


def test_stable_baseline_exact_and_epoch_bound(monkeypatch):
    monkeypatch.setattr(config, 'BOT_EPOCH', 'stable-test')
    build = app_compat.stable_v19_build(config.BOT_EPOCH, str(miniapp.APP_DIR), miniapp.APP_FILES)
    assert build
    assert build != app_compat.stable_v19_build('different', str(miniapp.APP_DIR), miniapp.APP_FILES)
    monkeypatch.setattr(config, 'MINIAPP_CURRENT_ONLY', True)
    assert miniapp.compatible_build({'build': build, 'epoch': config.BOT_EPOCH})
