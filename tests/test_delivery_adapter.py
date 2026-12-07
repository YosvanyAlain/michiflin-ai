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
