"""Generic deployment staging never executes a remote response."""
import base64,hashlib,importlib.util,json
from pathlib import Path
from unittest import mock
import pytest
spec=importlib.util.spec_from_file_location('runtime_staging',Path(__file__).parents[1]/'.github/scripts/runtime_bundle.py')
staging=importlib.util.module_from_spec(spec);spec.loader.exec_module(staging)

@pytest.fixture
def configured(monkeypatch,tmp_path):
    payload=b'opaque encrypted test payload'
    env={'PRIVATE_RUNTIME_KEY':'configured','PRIVATE_RUNTIME_ACCOUNT_KEY':'configured',
         'PRIVATE_RUNTIME_SHA256':hashlib.sha256(payload).hexdigest(),'PRIVATE_RUNTIME_BLOB_SHA':'a'*40,'STATE_BACKUP_REPO':'owner/private',
         'GITHUB_TOKEN':'synthetic-secret','PRIVATE_RUNTIME_BUNDLE':str(tmp_path/'runtime.enc')}
    for key,value in env.items():monkeypatch.setenv(key,value)
    return payload,tmp_path/'runtime.enc'


def response(obj,status=200):
    r=mock.Mock();r.status_code=status;r.content=json.dumps(obj).encode();r.json.return_value=obj;return r


def test_private_pinned_ciphertext_is_staged(configured,monkeypatch):
    payload,path=configured
    client=mock.MagicMock();client.__enter__.return_value=client
    client.get.side_effect=[response({'private':True}),response({'encoding':'base64','content':base64.b64encode(payload).decode()})]
    monkeypatch.setattr(staging.requests,'Session',lambda:client)
    assert staging.fetch() and path.read_bytes()==payload
    assert all(call.kwargs['allow_redirects'] is False for call in client.get.call_args_list)
    assert client.trust_env is False


def test_public_repository_is_refused(configured,monkeypatch):
    _,path=configured;client=mock.MagicMock();client.__enter__.return_value=client
    client.get.return_value=response({'private':False})
    monkeypatch.setattr(staging.requests,'Session',lambda:client)
    with pytest.raises(ValueError,match='runtime_repository'):staging.fetch()
    assert not path.exists() and client.get.call_count==1


def test_pin_mismatch_never_overwrites_previous_bundle(configured,monkeypatch):
    payload,path=configured;path.write_bytes(b'previous encrypted bundle')
    client=mock.MagicMock();client.__enter__.return_value=client
    client.get.side_effect=[response({'private':True}),response({'encoding':'base64','content':base64.b64encode(b'tampered').decode()})]
    monkeypatch.setattr(staging.requests,'Session',lambda:client)
    with pytest.raises(ValueError,match='runtime_integrity'):staging.fetch()
    assert path.read_bytes()==b'previous encrypted bundle'


def test_redirect_cannot_receive_deployment_token(configured,monkeypatch):
    client=mock.MagicMock();client.__enter__.return_value=client;client.get.return_value=response({},302)
    monkeypatch.setattr(staging.requests,'Session',lambda:client)
    with pytest.raises(ValueError,match='runtime_fetch'):staging.fetch()
    assert client.get.call_count==1


def test_immutable_blob_is_used_without_moving_contents_lookup(configured,monkeypatch):
    payload,_=configured
    client=mock.MagicMock();client.__enter__.return_value=client
    client.get.side_effect=[response({'private':True}),response({'encoding':'base64','content':base64.b64encode(payload).decode()})]
    monkeypatch.setattr(staging.requests,'Session',lambda:client)
    assert staging.fetch()
    assert client.get.call_args_list[-1].args[0].endswith('/git/blobs/'+'a'*40)
    assert not any('/contents/' in c.args[0] for c in client.get.call_args_list)


@pytest.mark.parametrize('bad', ['', '../main', 'g'*40, 'a'*39])
def test_invalid_or_missing_blob_pin_fails_before_network(configured,monkeypatch,bad):
    _,path=configured
    monkeypatch.setenv('PRIVATE_RUNTIME_BLOB_SHA',bad)
    client=mock.Mock();monkeypatch.setattr(staging.requests,'Session',client)
    with pytest.raises(ValueError,match='runtime_configuration'):staging.fetch()
    client.assert_not_called()
    assert not path.exists()
