import pytest
from tests.test_wave8_features import _fresh_state
from michiflin import community_chat as c, config, state

@pytest.fixture
def group(monkeypatch,tmp_path):
    _fresh_state(monkeypatch,tmp_path)
    monkeypatch.setattr(config,'OWNER_ADDRESS','owner@x.org')
    monkeypatch.setattr(config,'ADMIN_ADDRESSES',{'owner@x.org'})
    def call(who,do='sync',**kw):
        return c.handle_community(who,dict(do=do,**kw),display_name='Nombre Delta Chat')
    return call


def test_single_group_opt_in_and_verified_default_name(group):
    assert not group('a@x.org')['joined']
    assert group('a@x.org')['default_name']=='Nombre Delta Chat'
    assert group('a@x.org','join')['me']['alias']=='Nombre Delta Chat'
    group('a@x.org','send',text='Hola grupo',nonce='first')
    assert not group('b@x.org')['messages']
    result=group('b@x.org','join')
    assert len(result['members'])==2
    assert result['messages'][0]['text']=='Hola grupo'
    assert '@x.org' not in str(result)
    assert 'rooms' not in result
    assert 'nonce' not in result['messages'][0]
    assert group('b@x.org','summary')['seq']>0


def test_profiles_unique_avatars_and_edit(group):
    a=group('a@x.org','join')['me'];b=group('b@x.org','join')['me']
    assert a['avatar'] != b['avatar']
    new=group('a@x.org','set_profile',alias='Nuevo nombre',color='rose',new_avatar=True)['me']
    assert new['avatar'] not in (a['avatar'],b['avatar'])
    assert new['alias']=='Nuevo nombre' and new['color']=='rose'
    assert group('a@x.org','leave')['joined'] is False
    assert group('a@x.org','join')['me']['avatar']==new['avatar']


def test_history_reset_preserves_private_tickets(group):
    ticket=c.handle_feedback('a@x.org',{'do':'submit','text':'Sugerencia privada'})['ticket']['id']
    salt=state.data['community_chat']['salt']
    state.data['community_chat']['rooms']={'general':{'messages':[{'text':'LEGACY'}]}}
    group('a@x.org','join')
    assert 'rooms' not in state.data['community_chat']
    assert state.data['community_chat']['salt']==salt
    assert c.handle_feedback('a@x.org',{'do':'get','id':ticket})['ticket']['id']==ticket
    with pytest.raises(c.CommunityError):c.handle_feedback('b@x.org',{'do':'get','id':ticket})
    group('a@x.org')
    assert 'rooms' not in state.data['community_chat']


def test_permissions_duplicate_send_and_delete(group):
    with pytest.raises(c.CommunityError):group('a@x.org','send',text='No')
    group('a@x.org','join');group('b@x.org','join')
    first=group('a@x.org','send',text='Hola',nonce='one')
    assert len(group('a@x.org','send',text='Hola',nonce='one')['messages'])==1
    mid=first['messages'][0]['id']
    with pytest.raises(c.CommunityError):group('b@x.org','delete',id=mid)
    assert not group('a@x.org','delete',id=mid)['messages']
    group('a@x.org','leave')
    with pytest.raises(c.CommunityError):group('a@x.org','send',text='No')
    with pytest.raises(c.CommunityError):group('b@x.org','set_profile',alias='x@y.org')


def test_replies_edit_permissions_and_pin(group,monkeypatch):
    group('a@x.org','join');group('b@x.org','join');group('owner@x.org','join')
    first=group('a@x.org','send',text='Pregunta original')['messages'][0]
    response=group('b@x.org','send',text='Una respuesta',reply_to=first['id'])['messages'][-1]
    assert response['reply_to']==first['id']
    with pytest.raises(c.CommunityError):group('b@x.org','edit',id=first['id'],text='Suplantación')
    edited=group('a@x.org','edit',id=first['id'],text='Pregunta corregida')
    assert edited['messages'][0]['edited_at'] and edited['messages'][0]['text']=='Pregunta corregida'
    with pytest.raises(c.CommunityError):group('a@x.org','pin',id=first['id'])
    assert group('owner@x.org','pin',id=first['id'])['pinned']==first['id']
    assert group('owner@x.org','pin',id=first['id'])['pinned']==''
    group('owner@x.org','pin',id=first['id'])
    assert group('a@x.org','delete',id=first['id'])['pinned']==''
    assert group('b@x.org')['messages'][0]['reply_to']==first['id']


def test_invalid_reply_and_expired_edit_rejected(group,monkeypatch):
    group('a@x.org','join')
    with pytest.raises(c.CommunityError):group('a@x.org','send',text='Respuesta',reply_to='missing')
    message=group('a@x.org','send',text='Mensaje')['messages'][0]
    state.data['help_group']['messages'][0]['at']-=901
    with pytest.raises(c.CommunityError):group('a@x.org','edit',id=message['id'],text='Fuera de plazo')


def test_unchanged_sync_is_small_and_profile_changes_invalidate_cursor(group):
    first=group('a@x.org','join')
    assert group('a@x.org','sync',since_seq=first['seq'])['unchanged']
    assert 'messages' not in group('a@x.org','sync',since_seq=first['seq'])
    group('b@x.org','join',alias='Miembro nuevo')
    changed=group('a@x.org','sync',since_seq=first['seq'])
    assert len(changed['members'])==2
    group('b@x.org','set_profile',alias='Nombre editado')
    assert not group('a@x.org','sync',since_seq=changed['seq']).get('unchanged')
    latest=group('a@x.org')
    group('b@x.org','leave')
    assert len(group('a@x.org','sync',since_seq=latest['seq'])['members'])==1
    assert not group('never@x.org','sync',since_seq=state.data['help_group']['seq']).get('unchanged')


def test_advanced_palette_custom_hex_and_invalid_input(group):
    result=group('a@x.org','join',color='#AABBCC')
    assert len(result['colors'])==24
    assert result['me']['color']=='#aabbcc'
    for color in result['colors']:
        assert group('a@x.org','set_profile',color=color)['me']['color']==color
    for color in ['#fff','#1234567','red;position:fixed','url(x)',None,[],{}]:
        with pytest.raises(c.CommunityError):group('a@x.org','set_profile',color=color)
