"""Provider-neutral delivery contracts. Synthetic adapters only; no real network."""
import hashlib
import io
from pathlib import Path
from unittest import mock
import pytest
from michiflin import access, chat, config, delivery, miniapp, queue, state, usage
from tests.test_international_policy import isolated

@pytest.fixture
def adapter_environment(isolated,monkeypatch):
    delivery.configure(None)
    monkeypatch.setattr(queue,'_capacity_error',lambda *a:'')
    monkeypatch.setattr(queue,'_status',lambda *a,**k:None)
    monkeypatch.setattr(queue,'_stop_flags',{})
    monkeypatch.setattr(state,'work_interrupted',lambda *a:False)
    monkeypatch.setattr(access,'job_allowed',lambda *a:True)
    monkeypatch.setattr(usage,'note',lambda *a,**k:None)
    monkeypatch.setattr(config,'MIN_FREE_DISK_BYTES',0)
    yield
    delivery.configure(None)


def verified(stream,**kw):
    assert hashlib.sha256(stream.read()).hexdigest()==kw['sha256']
    return {'url':'https://files.example.test/file?signature=synthetic','size':kw['size'],'sha256':kw['sha256']}


def test_unavailable_never_falls_back_to_attachment(adapter_environment,monkeypatch):
    action=mock.Mock()
    monkeypatch.setitem(miniapp.ACTIONS,'download',lambda *a:action())
    with pytest.raises(miniapp.AppError):miniapp.op_action(11,{'kind':'download','url':'https://example.test/file','delivery':'link'},'es')
    action.assert_not_called()
    assert delivery.current()=='chat'


@pytest.mark.parametrize('address',['owner@example.org','reader@example.org'])
def test_whole_file_bypasses_split_and_is_not_mailed(adapter_environment,monkeypatch,address):
    chat.set_sender(address)
    def named(stream, **kw):
        assert kw['filename']=='sample.bin'
        return verified(stream, **kw)
    delivery.configure(named,10*1024*1024)
    data=b'x'*(2*1024*1024+7)
    with delivery.select('link'):
        job,error=queue.enqueue_local(11,io.BytesIO(data),'sample.bin',len(data),'application/octet-stream','es',part_mb=1)
    assert not error and job['delivery_method']=='link'
    with mock.patch.object(queue,'_split',side_effect=AssertionError('must not split')):
        queue._prepare(job)
    assert job['status']=='done' and job['parts']==0 and job['todo']==[]
    assert job['result_link'].startswith('https://files.example.test/')
    assert (queue.folder(job)/'src/download.bin').read_bytes()==data
    view=miniapp.job_view(job,'es');assert view['result_link']==job['result_link']


def test_uncertain_upload_never_replays_or_falls_back(adapter_environment):
    chat.set_sender('owner@example.org');callback=mock.Mock(side_effect=RuntimeError('secret address'))
    delivery.configure(callback,1024)
    with delivery.select('link'):job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'a.bin',4,'application/octet-stream','es')
    queue._prepare(job)
    assert job['delivery_phase']=='uncertain' and job['hold'] and 'secret' not in job['error']
    queue._prepare_link(job,queue.folder(job)/'src/download.bin',4,hashlib.sha256(b'data').hexdigest(),lambda:False)
    assert callback.call_count==1 and 'result_link' not in job


def test_cancelled_upload_cannot_resurrect_job(adapter_environment):
    chat.set_sender('owner@example.org')
    def cancel(stream,**kw):
        job['status']='cancelled'
        raise RuntimeError('interrupted')
    delivery.configure(cancel,1024)
    with delivery.select('link'):job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'a.bin',4,'application/octet-stream','es')
    queue._prepare(job)
    assert job['status']=='cancelled' and 'result_link' not in job


@pytest.mark.parametrize('address',['owner@example.org','reader@example.org'])
def test_own_job_visibility_even_for_admin(adapter_environment,address):
    chat.set_sender(address)
    other='reader@example.org' if address.startswith('owner') else 'owner@example.org'
    base={'chat':11,'kind':'file','title':'x','status':'done','delivery_phase':'complete','result_link':'https://files.example.test/private'}
    state.data['jobs']={'1':dict(base,id='1',addr=address),'2':dict(base,id='2',addr=other)}
    assert [j['id'] for j in miniapp.jobs_view(11,'es')]==['1']


def test_method_context_is_scoped_and_restored(adapter_environment):
    delivery.configure(verified,1024)
    with pytest.raises(RuntimeError):
        with delivery.select('link'):
            assert delivery.current()=='link'
            raise RuntimeError()
    assert delivery.current()=='chat'


def test_adapter_result_is_sanitized(adapter_environment):
    delivery.configure(lambda *a,**k:{'url':'http://unsafe.test/file','size':4,'sha256':hashlib.sha256(b'data').hexdigest(),'secret':'private'},1024)
    with pytest.raises(delivery.DeliveryError,match='delivery_uncertain'):
        delivery.transfer(io.BytesIO(b'data'),size=4,sha256=hashlib.sha256(b'data').hexdigest(),cancelled=lambda:False,progress=lambda *a:None)


def test_optional_method_cannot_be_sent_as_mail(adapter_environment,monkeypatch):
    job={'delivery_method':'link','status':'sending'}
    monkeypatch.setattr(queue,'update',lambda job,**values:job.update(values))
    with mock.patch.object(queue,'_verified_target') as target:queue._send_one(job)
    target.assert_not_called();assert job['hold'] and job['status']=='queued'


def test_active_admission_is_deduplicated(adapter_environment):
    chat.set_sender('reader@example.org')
    original={'id':'1','addr':chat.sender(),'chat':11,'url':'https://example.test/a','kind':'file','quality':0,'audio_format':'m4a','ext':'bin','delivery_method':'chat','status':'queued'}
    state.data['jobs']={'1':dict(original)}
    assert queue._register_job(dict(original,id='2'))['id']=='1'
    assert set(state.data['jobs'])=={'1'}
    other=dict(original,id='3',delivery_method='link')
    assert queue._register_job(other)['id']=='3'


def test_verification_failure_is_distinct_and_resume_cannot_restart_upload(adapter_environment):
    chat.set_sender('owner@example.org')
    def fail_verification(stream,**kw):
        stream.read()
        kw['progress']('uploading',4,4)
        kw['progress']('verifying',2,4)
        raise RuntimeError('private diagnostics must not escape')
    callback=mock.Mock(side_effect=fail_verification)
    delivery.configure(callback,1024)
    with delivery.select('link'):
        job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'audio.m4a',4,'audio/mp4','es')
    with mock.patch.object(chat,'send') as send:
        queue._prepare(job)
        assert job['delivery_method']=='link' and job['delivery_phase']=='uncertain'
        assert job['error']=='delivery_verification' and job['hold']
        view=miniapp.job_view(job,'es')
        assert not view['can_resume']
        assert view['done']==2 and view['size']==4
        assert 'verificar el archivo subido' in view['error']
        before=dict(job)
        assert 'requiere revisión' in queue.hold(job['id'],False,'es')
        assert job==before and callback.call_count==1
        send.assert_not_called()
    assert (queue.folder(job)/'src/download.bin').read_bytes()==b'data'


def test_upload_error_view_does_not_show_download_counter_as_upload_progress(adapter_environment):
    job={'id':'1','title':'audio','kind':'audio','status':'queued','hold':True,'size':2300000,
         'progress':2400000,'delivery_method':'link','delivery_phase':'uncertain','delivery_progress':1100000}
    view=miniapp.job_view(job,'es')
    assert view['done']==1100000 and view['size']==2300000
    assert not view['can_resume']


@pytest.mark.parametrize('kind,quality,fmt',[('audio',64,'m4a'),('video',720,'mp4')])
def test_media_action_preserves_selected_external_delivery(adapter_environment,monkeypatch,kind,quality,fmt):
    from michiflin import web
    chat.set_sender('owner@example.org')
    delivery.configure(verified,1024)
    observed=[]
    def enqueue(chat_id,url,mode,selected_quality,locale,*formats):
        job=queue._new_job(chat_id,mode,url,'Synthetic media',4)
        observed.append((job,selected_quality,formats))
    monkeypatch.setattr(web,'enqueue_media',enqueue)
    monkeypatch.setattr(miniapp,'jobs_view',lambda *args:[])
    args={'kind':kind,'url':'https://example.test/media','quality':quality,'delivery':'link',kind+'_format':fmt}
    with mock.patch.object(chat,'send') as send:
        miniapp.op_action(11,args,'es')
        send.assert_not_called()
    job,actual_quality,formats=observed[0]
    assert job['delivery_method']=='link' and job['kind']==kind and actual_quality==quality
    assert formats==((fmt,) if kind=='audio' else ('',fmt))
    assert delivery.current()=='chat'

@pytest.mark.parametrize('code', sorted(delivery.REJECTED_CODES))
def test_explicit_rejection_retains_original_and_waits_for_manual_resume(adapter_environment,code):
    chat.set_sender('owner@example.org')
    callback=mock.Mock(return_value={'error':code})
    delivery.configure(callback,1024)
    with delivery.select('link'):
        job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'original.bin',4,'application/octet-stream','es')
    with mock.patch.object(chat,'send') as send:
        queue._prepare(job)
        if code=='delivery_capacity':
            assert not job['hold'] and job['delivery_capacity_attempts']==1 and job['not_before']>0
            job['not_before']=0; job['hold']=True  # exhaust path covered separately
        else:
            assert job['hold']
        assert job['status']=='queued'
        assert job['delivery_phase']=='rejected' and job['error']==code
        assert not job['result_link'] and job['delivery_progress']==0
        view=miniapp.job_view(job,'es')
        assert view['can_resume'] and view['done']==0 and view['size']==4
        assert 'se conservó' in view['error']
        if code=='delivery_capacity':assert '507' in view['error']
        assert callback.call_count==1
        unchanged=dict(job);queue._prepare(job)
        assert job==unchanged and callback.call_count==1
        assert (queue.folder(job)/'src/download.bin').read_bytes()==b'data'
        assert 'continúa' in queue.hold(job['id'],False,'es')
        assert callback.call_count==1  # waking the worker is not a synchronous PUT
        callback.side_effect=verified
        queue._prepare(job)
        assert job['status']=='done' and callback.call_count==2
        send.assert_not_called()


@pytest.mark.parametrize('value',[
    {'error':'https://secret.invalid/token'},
    {'error':'delivery_capacity','url':'https://example.test/maybe-committed'},
    {'error':[]}, {'error':'delivery_unknown'},
])
def test_only_exact_trusted_rejection_contract_can_enable_retry(adapter_environment,value):
    delivery.configure(lambda *a,**k:value,1024)
    with pytest.raises(delivery.DeliveryError,match='^delivery_uncertain$'):
        delivery.transfer(io.BytesIO(b'data'),size=4,sha256=hashlib.sha256(b'data').hexdigest(),cancelled=lambda:False,progress=lambda *a:None)


def test_adapter_exception_text_cannot_leak_credentials_or_claim_safe_retry(adapter_environment):
    def fail(*a,**k):raise delivery.DeliveryError('https://private.invalid/?token=secret')
    delivery.configure(fail,1024)
    with pytest.raises(delivery.DeliveryError,match='^delivery_uncertain$'):
        delivery.transfer(io.BytesIO(b'data'),size=4,sha256=hashlib.sha256(b'data').hexdigest(),cancelled=lambda:False,progress=lambda *a:None)


def test_rejected_job_remains_held_after_recovery(adapter_environment):
    chat.set_sender('owner@example.org')
    callback=mock.Mock(return_value={'error':'delivery_capacity'})
    delivery.configure(callback,1024)
    with delivery.select('link'):
        job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'original.bin',4,'application/octet-stream','es')
    queue._prepare(job);queue.recover()
    assert job['delivery_phase']=='rejected' and job['delivery_capacity_attempts']==1
    assert callback.call_count==1


def test_capacity_retries_are_bounded_then_manual(adapter_environment):
    chat.set_sender('owner@example.org')
    callback=mock.Mock(return_value={'error':'delivery_capacity'})
    delivery.configure(callback,1024)
    with delivery.select('link'):
        job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'original.bin',4,'application/octet-stream','es')
    for attempt in (1,2,3):
        queue._prepare(job)
        assert not job['hold'] and job['delivery_capacity_attempts']==attempt
        assert job['not_before']>0
        job['not_before']=0
    queue._prepare(job)
    assert job['hold'] and job['error']=='delivery_capacity' and callback.call_count==4
    assert (queue.folder(job)/'src/download.bin').read_bytes()==b'data'

def test_rejected_link_job_can_convert_to_chat(adapter_environment):
    chat.set_sender('owner@example.org')
    delivery.configure(mock.Mock(return_value={'error':'delivery_capacity'}),1024)
    with delivery.select('link'):
        job,_=queue.enqueue_local(11,io.BytesIO(b'data'),'original.bin',4,'application/octet-stream','es')
    queue._prepare(job)
    assert 'chat' in queue.convert_to_chat(job['id'],'es')
    assert job['delivery_method']=='chat' and not job['hold'] and job['error']==''

def test_adapter_limit_is_clamped_to_sane_ceiling(adapter_environment):
    delivery.configure(lambda *a,**k:{},9007199254740991)
    assert delivery.capabilities()['max_bytes']==delivery.MAX_LINK_BYTES
