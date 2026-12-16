import json
from unittest import mock
from michiflin import live_web,commands


def test_ordinary_start_is_silent_and_does_not_spawn_browser():
    identity=({'chat':7},'member@example.org')
    with mock.patch.object(live_web,'_authorized',return_value=identity),mock.patch.object(live_web.admin,'is_admin',return_value=False),mock.patch.object(live_web,'_deny') as deny,mock.patch.object(live_web.Session,'start') as start:
        live_web.receive(11,list(json.dumps({'v':1,'sid':'1'*32,'t':'start','url':'https://example.org'}).encode()))
    deny.assert_not_called();start.assert_not_called()


def test_ordinary_live_reply_suppressed_but_generic_identity_preserved():
    identity=({'chat':7},'member@example.org')
    with mock.patch.object(live_web,'_authorized',return_value=identity),mock.patch.object(live_web.admin,'is_admin',return_value=False),mock.patch.object(live_web.chat,'rpc') as rpc:
        assert not live_web._send(11,'1'*32,{'t':'frame'})
    rpc.assert_not_called()


def test_normal_chat_help_has_no_live_reference():
    for locale in ['es','en']:
        assert 'Live' not in '\n'.join(commands.help_pages(locale,False))
        assert 'Live' in '\n'.join(commands.help_pages(locale,True))


def test_existing_live_session_stops_being_authorized_after_admin_removal():
    identity=({'chat':7},'member@example.org')
    session=live_web.Session(11,'1'*32,identity[1],'host:example.org','https://example.org')
    with mock.patch.object(live_web,'_authorized',return_value=identity),mock.patch.object(live_web.admin,'is_admin',return_value=False):
        assert session._allowed() is False
