"""International delivery and UI regressions. No real mail is sent."""
import copy
import json
from pathlib import Path
import pytest
from michiflin import access, chat, commands, community_chat, config, maintenance, miniapp, queue, reader, state

@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(state, 'data', copy.deepcopy(state.data))
    for key in ['prefs', 'settings', 'maintenance_notice', 'jobs', 'flags']:
        state.data[key] = {}
    state.data.pop('community_chat', None)
    monkeypatch.setattr(state, 'save', lambda: None)
    monkeypatch.setattr(state, '_save_soon', lambda: None)
    monkeypatch.setattr(config, 'MAILBOX_PROFILES_JSON', '')
    monkeypatch.setattr(config, 'MAINTENANCE_MODE', False)
    monkeypatch.setattr(config, 'OWNER_ADDRESS', 'owner@example.org')
    monkeypatch.setattr(config, 'ADMIN_ADDRESSES', {'owner@example.org'})
    monkeypatch.setattr(config, 'JOB_ROOT', tmp_path)
    monkeypatch.setattr(config, 'DEFAULTS', {**config.DEFAULTS, 'part_mb': 100})
    monkeypatch.setattr(community_chat, 'MEDIA_DIR', tmp_path/'media')
    access.reset()
    yield
    chat.set_sender('')
    access.reset()

@pytest.mark.parametrize('address,size', [('x@nauta.cu',10),('X@NAUTA.CU',10),('x@nauta.cu.evil.org',100),('x@nine.testrun.org',100),('x@example.org',100)])
def test_domain_defaults_and_personal_settings(isolated,address,size):
    from michiflin import mail_profiles
    assert mail_profiles.default_part_mb(address)==size
    with state.person(address):
        state.own_settings()
        assert state.setting('part_mb')==size
        assert state.set_setting('part_mb', 7)
        assert state.setting('part_mb')==7
        assert state.set_setting('part_mb', 50)
        assert state.setting('part_mb')==50


def test_verified_limit_still_wins(isolated):
    from michiflin import mail_profiles
    raw=json.dumps({'x@example.org':{'verified':True,'safe_part_mb':8,'source':'synthetic test','checked_at':'2026-12-03'}})
    assert mail_profiles.effective_settings('x@example.org',{'part_mb':100},raw)['part_mb']==8
    assert mail_profiles.part_limit_bytes('x@example.org',raw)==8*config.MIB


def test_summary_private_metadata_only_and_two_rooms(isolated):
    def call(address, **args): return community_chat.handle_community(address,args)
    assert call('never@example.org',do='summary')=={'subscribed':False,'rooms':[]}
    call('owner@example.org',do='set_profile',alias='Owner')
    call('user@example.org',do='set_profile',alias='Reader')
    initial=call('user@example.org',do='summary')
    assert [r['id'] for r in initial['rooms']]==['anuncios','general']
    call('owner@example.org',do='send',room='anuncios',text='Synthetic notice')
    latest=call('user@example.org',do='summary')
    assert latest['rooms'][0]['seq']>initial['rooms'][0]['seq']
    assert 'Synthetic notice' not in json.dumps(latest)
    assert '@' not in json.dumps(latest)
    with pytest.raises(community_chat.CommunityError):
        call('user@example.org',do='send',room='anuncios',text='Forbidden')
    with pytest.raises(community_chat.CommunityError):
        call('owner@example.org',do='send',room='ayuda',text='Retired room')


def test_maintenance_epoch_and_access_controls_survive(isolated, monkeypatch):
    monkeypatch.setattr(config,'OWNER_ONLY',True)
    assert config.service_access_allowed('owner@example.org')
    assert not config.service_access_allowed('user@example.org')
    generation=state.work_generation('owner@example.org')
    with pytest.raises(state.WorkPaused):
        with state.guard_work('owner@example.org', generation):
            maintenance.set_notice(True,'Prueba','Test',0)
    maintenance.set_notice(False,'Prueba','Test',0)
    assert state.work_interrupted('owner@example.org',generation)


def test_amp_images_and_generic_sidebar_guard():
    from bs4 import BeautifulSoup
    soup=BeautifulSoup('<body><div class="content">'+('sidebar '*90)+'</div><section>'+('real article '*1000)+'<amp-img src="https://example.org/a.jpg"></amp-img></section></body>','lxml')
    reader._remove_junk(soup)
    assert soup.find('img') is not None
    assert len(reader._main(soup).get_text())>10000
