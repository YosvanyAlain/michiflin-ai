"""Silent miniapp delivery in every normal mode (synthetic).

Owner decision (2026-12-24): each new/updated copy arrives with no caption.
Previous copies keep connecting until the announced cut-off, so a caption
claiming they already stopped connecting would also be false. Only an
explicit connection recovery or a maintenance advisory may add text.
"""
from unittest.mock import Mock

import pytest

from michiflin import chat, config, miniapp, state


@pytest.mark.parametrize('locale', ['es', 'en', ''])
@pytest.mark.parametrize('mode', [{}, {'updated': True}, {'announce_release': True},
                                  {'replace_previous': True}])
def test_miniapp_delivery_is_silent(monkeypatch, locale, mode):
    monkeypatch.setattr(miniapp, '_verified_binding', lambda entry: True)
    monkeypatch.setattr(miniapp, 'build', lambda: '/synthetic/app.xdc')
    monkeypatch.setattr(miniapp, 'app_build', lambda: 'unchanged-build')
    monkeypatch.setattr(miniapp.access, 'session_stamp', lambda address: 'synthetic-session')
    monkeypatch.setattr(miniapp.maintenance, 'text', lambda language: '')
    monkeypatch.setattr(config, 'REVOKE_LEGACY_MINIAPPS', True)
    monkeypatch.setattr(chat, 'sender', lambda: 'visitor@example.invalid')
    monkeypatch.setattr(chat, 'send', send := Mock(return_value=101))
    monkeypatch.setattr(state, 'save', Mock())
    monkeypatch.setitem(state.data, 'apps', {})
    assert miniapp.send_app(21, locale, **mode) == 101
    assert send.call_args.args[1] == ""
    assert send.call_count == 1 and send.call_args.kwargs['viewtype'] == 'Webxdc'
    assert state.data['apps']['101']['locale'] == ('en' if locale == 'en' else 'es')
