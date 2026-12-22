"""Maintenance restart uses the normal shutdown path; no actual process exits."""
import signal
from types import SimpleNamespace
from unittest import mock

import pytest
from michiflin import admin, app, config


def test_remote_restart_dispatches_once_then_drains_instead_of_hard_exit(monkeypatch):
    monkeypatch.setenv('GITHUB_REPOSITORY','example/test')
    monkeypatch.setenv('GITHUB_REF_NAME','main')
    monkeypatch.setattr(config,'MICHIFLIN_GITHUB_TOKEN','synthetic-token')
    with mock.patch.object(admin.requests,'post',return_value=SimpleNamespace(status_code=204)) as request, \
         mock.patch.object(admin.threading,'Thread') as thread, \
         mock.patch.object(admin.time,'sleep') as sleep, \
         mock.patch.object(app,'_graceful') as graceful, \
         mock.patch.object(admin.os,'_exit') as hard_exit:
        result=admin.restart('en')
        assert 'Restarting' in result
        request.assert_called_once()
        assert request.call_args.kwargs['json']=={'ref':'main'}
        assert request.call_args.kwargs['allow_redirects'] is False
        thread.return_value.start.assert_called_once()
        graceful.assert_not_called()
        thread.call_args.kwargs['target']()
        sleep.assert_called_once_with(20)
        graceful.assert_called_once_with(signal.SIGTERM,None)
        hard_exit.assert_not_called()


@pytest.mark.parametrize('status',[401,403,422,500])
def test_failed_dispatch_never_stops_current_bot(monkeypatch,status):
    monkeypatch.setenv('GITHUB_REPOSITORY','example/test')
    monkeypatch.setattr(config,'MICHIFLIN_GITHUB_TOKEN','synthetic-token')
    with mock.patch.object(admin.requests,'post',return_value=SimpleNamespace(status_code=status)), \
         mock.patch.object(admin.threading,'Thread') as thread, \
         mock.patch.object(app,'_graceful') as graceful:
        assert str(status) in admin.restart('en')
        thread.assert_not_called()
        graceful.assert_not_called()
