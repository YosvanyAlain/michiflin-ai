"""Role and disk policy never trusts a user-supplied role or bypasses headroom."""
from unittest import mock
import pytest
from michiflin import config,state,transfer_limits,media,network_status,miniapp,chat,admin
from tests.test_international_policy import isolated

@pytest.fixture
def dynamic(isolated,monkeypatch):
    monkeypatch.setattr(config,'TRANSFER_DYNAMIC_LIMITS',True)
    monkeypatch.setattr(config,'MAX_FILE_BYTES',2*1024**3)
    monkeypatch.setattr(transfer_limits,'headroom',lambda:64*1024**3)
    monkeypatch.setattr(admin,'is_admin',lambda addr:addr=='owner@example.org')
    return monkeypatch


def test_admin_no_fixed_cap_user_prudent_defaults(dynamic):
    assert transfer_limits.maximum('owner@example.org')==8*1024**3
    assert transfer_limits.maximum('member@example.org')==2*1024**3
    assert transfer_limits.maximum('member@example.org','link')==512*1024**2
    assert transfer_limits.maximum('owner@example.org','link',250_000_000)==250_000_000


def test_disk_guard_always_applies_and_settings_never_leak(dynamic):
    state.data['settings'].update(user_download_mb=5000,admin_download_mb=0,transfer_disk_percent=10)
    dynamic.setattr(transfer_limits,'headroom',lambda:100*1024**2)
    assert transfer_limits.maximum('owner@example.org')==int(2.5*1024**2)
    assert transfer_limits.maximum('member@example.org')==int(2.5*1024**2)
    dynamic.setattr(transfer_limits,'headroom',lambda:0)
    assert transfer_limits.maximum('owner@example.org')==0


def test_admin_can_choose_a_finite_quota(dynamic):
    state.data['settings']['admin_upload_mb']=128
    assert transfer_limits.maximum('owner@example.org','link')==128*1024**2


def test_member_cannot_change_shared_limits(dynamic):
    with state.person('member@example.org'):
        assert not state.can_change('admin_upload_mb')
        assert not state.set_setting('admin_upload_mb',999999)
    dynamic.setattr(chat,'sender',lambda:'member@example.org')
    with pytest.raises(miniapp.AppError):miniapp.op_admin(11,{'do':'transfer_limits','values':{'admin_upload_mb':999999}},'es')


def test_bad_values_rejected_before_any_change(dynamic):
    dynamic.setattr(chat,'sender',lambda:'owner@example.org')
    before=dict(state.data['settings'])
    for v in [True,-1,'0',1000001]:
        with pytest.raises(miniapp.AppError):miniapp.op_admin(11,{'do':'transfer_limits','values':{'admin_upload_mb':v}},'es')
    assert state.data['settings']==before


def test_explicit_download_context_can_exceed_legacy_default(dynamic):
    with media.bounded_download(4*1024**3):assert media.download_maximum()==4*1024**3
    assert media.download_maximum()==2*1024**3


def test_proxy_configured_no_direct_fallback(dynamic):
    dynamic.setattr(config,'MEDIA_PROXY','socks5://127.0.0.1:40000')
    assert media._routes('https://www.youtube.com/watch?v=synthetic')==[config.MEDIA_PROXY]


def test_network_check_does_not_use_direct_without_proxy(dynamic):
    dynamic.setattr(config,'MEDIA_PROXY','')
    with mock.patch.object(network_status.requests.Session,'get') as get:
        result=network_status.check()
    get.assert_not_called()
    assert result['status']=='not_configured' and not result['warp_verified']
    assert not any(k in result for k in ['ip','proxy','url','cookies'])


def test_admin_response_exposes_policy_and_network(dynamic):
    dynamic.setattr(chat,'sender',lambda:'owner@example.org')
    dynamic.setattr(miniapp.perf,'snapshot',lambda:{})
    dynamic.setattr(miniapp.usage,'report',lambda *args:{})
    dynamic.setattr(admin,'snapshot',lambda:{'users':[]})
    response=miniapp.op_admin(11,{},'es')
    assert response['transfer_limits']['enabled'] is True
    assert 'warp_verified' in response['network_status']
    saved=miniapp.op_admin(11,{'do':'transfer_limits','values':{'user_upload_mb':700}},'es')
    assert saved['transfer_limits']['settings']['user_upload_mb']==700


def test_network_trace_decodes_compressed_responses(dynamic):
    dynamic.setattr(config,'MEDIA_PROXY','socks5://127.0.0.1:40000')
    gateway=mock.MagicMock();gateway.__enter__.return_value.url='http://127.0.0.1:12345'
    response=mock.MagicMock();response.status_code=200;response.raw.read.return_value=b'warp=on\nip=redacted\n'
    session=mock.MagicMock();session.__enter__.return_value.get.return_value.__enter__.return_value=response
    with mock.patch.object(network_status.egress,'EgressProxy',return_value=gateway),mock.patch.object(network_status.requests,'Session',return_value=session):
        result=network_status.check()
    response.raw.read.assert_called_once_with(16384,decode_content=True)
    assert result['warp_verified'] is True
    assert 'ip' not in result
