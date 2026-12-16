from unittest.mock import Mock
import pytest
from michiflin import media,config,private_media

URL='https://www.youtube.com/watch?v=synthetic'

def test_public_success_never_loads_session(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',True)
    load=Mock();monkeypatch.setattr(private_media,'storage_for',load)
    assert media._with_session_fallback(URL,lambda:'public')=='public'
    load.assert_not_called()

def test_exactly_one_sender_scoped_fallback(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',True)
    monkeypatch.setattr(private_media,'storage_for',lambda url:{'cookies':[]})
    attempts=[]
    def run():
        attempts.append(media._public_attempt.get())
        if attempts[-1]:raise ValueError('bot_check')
        return 'authenticated'
    assert media._with_session_fallback(URL,run)=='authenticated'
    assert attempts==[True,False]
    assert not media._public_attempt.get()

@pytest.mark.parametrize('code',['rate_limited','too_large','disk_full','geo','unavailable'])
def test_no_fallback_for_limits_or_restrictions(monkeypatch,code):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',True)
    load=Mock();monkeypatch.setattr(private_media,'storage_for',load)
    with pytest.raises(ValueError,match=code):media._with_session_fallback(URL,lambda:(_ for _ in ()).throw(ValueError(code)))
    load.assert_not_called()

def test_missing_session_preserves_original_failure(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',True)
    monkeypatch.setattr(private_media,'storage_for',lambda url:None)
    with pytest.raises(ValueError,match='private'):media._with_session_fallback(URL,lambda:(_ for _ in ()).throw(ValueError('private')))
    assert not media._public_attempt.get()


def test_session_first_success_does_not_attempt_public(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',False)
    attempts=[]
    def run():
        attempts.append(media._public_attempt.get())
        return 'private'
    assert media._with_session_fallback(URL,run)=='private'
    assert attempts==[False]


def test_session_first_public_fallback_is_anonymous_and_once(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',False)
    monkeypatch.setattr(private_media,'storage_for',lambda url:{'cookies':[]})
    attempts=[]
    def run():
        attempts.append(media._public_attempt.get())
        if not attempts[-1]:raise ValueError('http_forbidden')
        assert media._cookies()==''
        return 'public'
    assert media._with_session_fallback(URL,run)=='public'
    assert attempts==[False,True]
    assert media._public_attempt.get() is False

@pytest.mark.parametrize('code',['rate_limited','too_large','disk_full','geo','unavailable'])
def test_session_first_does_not_retry_limits(monkeypatch,code):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',False)
    attempts=[]
    def run():
        attempts.append(media._public_attempt.get())
        raise ValueError(code)
    with pytest.raises(ValueError,match=code):media._with_session_fallback(URL,run)
    assert attempts==[False]


def test_no_saved_session_no_duplicate_public_attempt(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',False)
    monkeypatch.setattr(private_media,'storage_for',lambda url:None)
    operation=Mock(side_effect=ValueError('bot_check'))
    with pytest.raises(ValueError,match='bot_check'):media._with_session_fallback(URL,operation)
    assert operation.call_count==1


def test_session_first_cancellation_is_never_retried(monkeypatch):
    monkeypatch.setattr(config,'MEDIA_PUBLIC_FIRST',False)
    operation=Mock(side_effect=InterruptedError())
    with pytest.raises(InterruptedError):media._with_session_fallback(URL,operation)
    assert operation.call_count==1
