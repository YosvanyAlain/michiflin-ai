"""The queue propagates destination ceilings without leaking between requests."""
import io
from pathlib import Path
from unittest import mock
from michiflin import config,delivery,media,queue,chat
from tests.test_delivery_adapter import adapter_environment
from tests.test_international_policy import isolated


def test_unknown_media_size_has_destination_limit_before_download(adapter_environment,monkeypatch):
    chat.set_sender('synthetic@example.org')
    handler=mock.Mock(return_value={'error':'delivery_capacity'})
    delivery.configure(handler,250)
    with delivery.select('link'):
        job,error=queue.enqueue_local(11,io.BytesIO(b'a'),'sample.bin',1,'application/octet-stream','es')
    assert not error
    (queue.folder(job)/'src/download.bin').unlink()
    job.update(filekit_local=False,kind='video',size_est=0,quality=360)
    limits=[]
    def download(url,work,*args):
        limits.append(media.download_maximum())
        source=work/'media.mp4';source.write_bytes(b'x'*200);return source
    with mock.patch.object(media,'download',side_effect=download):queue._prepare(job)
    assert limits==[250] and handler.call_count==1
    assert media.download_maximum()==config.MAX_FILE_BYTES
    assert job['delivery_phase']=='rejected' and job['delivery_capacity_attempts']==1 and job['not_before']>0
