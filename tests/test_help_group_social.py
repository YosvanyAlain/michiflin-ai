import base64
import io
import json
import pytest
from PIL import Image
from tests.test_help_group import group
from michiflin import state, community_chat as c


def test_avatar_roles_and_unique_premium_styles(group):
    owner=group('owner@x.org','join')['me']
    assert owner['role']=='admin' and owner['avatar_style']=='portrait'
    seed='a'*24
    one=group('one@x.org','join',avatar_seed=seed,avatar_style='orbit',role='admin')['me']
    assert one['avatar']==seed and one['role']=='member'
    with pytest.raises(c.CommunityError):group('two@x.org','join',avatar_seed=seed)
    with pytest.raises(c.CommunityError):group('one@x.org','set_profile',avatar_style='unknown')
    changed=group('one@x.org','set_profile',avatar_style='prism',new_avatar=True)['me']
    assert changed['avatar_style']=='prism' and changed['avatar']!=seed


def test_reactions_toggle_replace_and_opaque_aggregates(group):
    group('one@x.org','join');group('two@x.org','join')
    m=group('one@x.org','send',text='Hola')['messages'][0]
    reacted=group('two@x.org','react',id=m['id'],emoji='👍')['messages'][0]
    assert reacted['reactions']==[{'emoji':'👍','count':1,'mine':True,'by':['Nombre Delta Chat']}]
    assert group('one@x.org')['messages'][0]['reactions'][0]['mine'] is False
    changed=group('two@x.org','react',id=m['id'],emoji='❤️')['messages'][0]
    assert changed['reactions']==[{'emoji':'❤️','count':1,'mine':True,'by':['Nombre Delta Chat']}]
    assert not group('two@x.org','react',id=m['id'],emoji='❤️')['messages'][0]['reactions']
    with pytest.raises(c.CommunityError):group('two@x.org','react',id=m['id'],emoji='<script>')
    with pytest.raises(c.CommunityError):group('outsider@x.org','react',id=m['id'],emoji='👍')


def test_poll_votes_private_replace_and_close(group):
    group('one@x.org','join');group('two@x.org','join')
    m=group('one@x.org','send',poll={'question':'¿Cuándo?','options':['Hoy','Mañana']})['messages'][0]
    voted=group('two@x.org','vote',id=m['id'],option=1)['messages'][0]['poll']
    assert voted['total']==1 and voted['mine']==1 and voted['options'][1]['count']==1
    assert 'votes' not in voted
    changed=group('two@x.org','vote',id=m['id'],option=0)['messages'][0]['poll']
    assert changed['total']==1 and changed['options'][0]['count']==1
    with pytest.raises(c.CommunityError):group('two@x.org','close_poll',id=m['id'])
    with pytest.raises(c.CommunityError):group('two@x.org','vote',id=m['id'],option=True)
    group('one@x.org','close_poll',id=m['id'])
    with pytest.raises(c.CommunityError):group('two@x.org','vote',id=m['id'],option=1)


def test_moderation_real_authority_and_report_isolation(group):
    admin=group('owner@x.org','join')['me'];one=group('one@x.org','join')['me'];two=group('two@x.org','join')['me']
    msg=group('one@x.org','send',text='Mensaje reportado')['messages'][0]
    group('two@x.org','report',id=msg['id'],reason='Spam')
    assert 'moderation' not in group('two@x.org')
    assert group('owner@x.org')['moderation']['reports'][0]['reason']=='Spam'
    with pytest.raises(c.CommunityError):group('two@x.org','moderate',uid=one['uid'],action='ban')
    group('owner@x.org','moderate',uid=two['uid'],action='promote')
    assert group('two@x.org')['me']['role']=='moderator'
    with pytest.raises(c.CommunityError):group('two@x.org','moderate',uid=admin['uid'],action='ban')
    with pytest.raises(c.CommunityError):group('two@x.org','moderate',uid=one['uid'],action='promote')
    group('two@x.org','moderate',uid=one['uid'],action='mute')
    with pytest.raises(c.CommunityError):group('one@x.org','send',text='No permitido')
    group('two@x.org','moderate',uid=one['uid'],action='unmute')
    group('two@x.org','moderate',uid=one['uid'],action='ban')
    with pytest.raises(c.CommunityError):group('one@x.org','join')
    group('owner@x.org','moderate',uid=one['uid'],action='unban')
    assert group('one@x.org','join')['joined']
    group('owner@x.org','dismiss_report',id=msg['id'])
    assert not group('owner@x.org')['moderation']['reports']


def test_read_receipts_require_explicit_bounded_read(group):
    group('one@x.org','join');group('two@x.org','join')
    m=group('one@x.org','send',text='Lee esto')['messages'][0]
    assert group('one@x.org')['messages'][0]['read_count']==0
    group('two@x.org','sync')
    assert group('one@x.org')['messages'][0]['read_count']==0
    group('two@x.org','read',seq=m['seq'])
    assert group('one@x.org')['messages'][0]['read_count']==1
    with pytest.raises(c.CommunityError):group('two@x.org','read',seq=m['seq']+1)
    with pytest.raises(c.CommunityError):group('outsider@x.org','read',seq=m['seq'])


def test_attachments_sanitized_lazily_fetched_and_revoked(group):
    group('one@x.org','join');group('two@x.org','join')
    stream=io.BytesIO();Image.new('RGB',(30,20),'red').save(stream,format='PNG')
    encoded=base64.b64encode(stream.getvalue()).decode()
    result=group('one@x.org','send',attachment={'name':'foto.png','mime':'image/png','data':encoded})
    m=result['messages'][0];meta=m['attachment']
    assert meta['kind']=='image' and meta['mime']=='image/jpeg' and meta['name']=='foto.jpg'
    assert encoded not in json.dumps(result)
    got=group('two@x.org','get_media',id=meta['id'])
    assert base64.b64decode(got['data']).startswith(b'\xff\xd8')
    with pytest.raises(c.CommunityError):group('outsider@x.org','get_media',id=meta['id'])
    group('one@x.org','delete',id=m['id'])
    with pytest.raises(c.CommunityError):group('two@x.org','get_media',id=meta['id'])
    assert meta['id'] not in state.data['help_group']['media']


def test_unsafe_and_oversized_attachments_rejected(group):
    group('one@x.org','join')
    for value in [dict(name='bad.svg',mime='image/svg+xml',data=base64.b64encode(b'<svg onload="evil"/>').decode()),dict(name='huge',data=base64.b64encode(b'x'*262145).decode()),dict(name='audio',mime='audio/mpeg',data=base64.b64encode(b'not audio').decode())]:
        with pytest.raises(c.CommunityError):group('one@x.org','send',attachment=value)
    assert not group('one@x.org')['messages']


def test_bounded_attachment_storage_and_nonce_no_duplicate(group,monkeypatch):
    from michiflin import help_group
    monkeypatch.setattr(help_group,'MEDIA_BUDGET',10)
    group('one@x.org','join')
    attachment={'name':'prueba.txt','mime':'text/plain','data':base64.b64encode(b'hello world').decode()}
    first=group('one@x.org','send',attachment=attachment,nonce='file-once')
    assert first['messages'][0]['attachment']['available'] is False
    again=group('one@x.org','send',attachment=attachment,nonce='file-once')
    assert len(again['messages'])==1
    assert not state.data['help_group']['media']


def test_invalid_poll_options_and_feedback_survives(group):
    ticket=c.handle_feedback('one@x.org',{'do':'submit','text':'Mi sugerencia privada'})['ticket']['id']
    group('one@x.org','join')
    for options in [['Una'],['A','a'],['a']*7,[True,'b']]:
        with pytest.raises(c.CommunityError):group('one@x.org','send',poll={'question':'Pregunta','options':options})
    assert c.handle_feedback('one@x.org',{'do':'get','id':ticket})['ticket']['id']==ticket
    with pytest.raises(c.CommunityError):c.handle_feedback('other@x.org',{'do':'get','id':ticket})


def test_audio_and_document_binary_roundtrip(group):
    import wave
    group('one@x.org','join');group('two@x.org','join')
    output=io.BytesIO()
    with wave.open(output,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(1);wav.setframerate(8000);wav.writeframes(bytes([128])*800)
    raw=output.getvalue()
    result=group('one@x.org','send',attachment={'name':'audio.wav','mime':'audio/wav','data':base64.b64encode(raw).decode()})
    meta=result['messages'][0]['attachment']
    assert meta['kind']=='audio' and meta['mime']=='audio/wav'
    assert base64.b64decode(group('two@x.org','get_media',id=meta['id'])['data'])==raw
    document=group('two@x.org','send',attachment={'name':'guia.txt','mime':'text/plain','data':base64.b64encode(b'Guia de prueba').decode()})['messages'][-1]['attachment']
    assert document['kind']=='file' and document['mime']=='application/octet-stream'
    assert base64.b64decode(group('one@x.org','get_media',id=document['id'])['data'])==b'Guia de prueba'
