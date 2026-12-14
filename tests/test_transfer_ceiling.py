"""Destination limits propagated before bytes are accepted; no network or accounts."""
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import pytest
from michiflin import config, media, private_media


class Gateway:
    url='http://127.0.0.1:18080'
    def __init__(self, **kw):pass
    def __enter__(self):return self
    def __exit__(self,*a):pass


@pytest.fixture
def downloader(monkeypatch, tmp_path):
    monkeypatch.setattr(media.net,'validate_public_url',lambda x:x)
    monkeypatch.setattr(media,'supported',lambda x:True)
    monkeypatch.setattr(private_media,'storage_for',lambda x:None)
    monkeypatch.setattr(media,'_routes',lambda x:[''])
    monkeypatch.setattr(media,'_options',lambda x:{})
    monkeypatch.setattr(media.egress,'EgressProxy',Gateway)
    monkeypatch.setattr(config,'MAX_FILE_BYTES',1000)
    monkeypatch.setattr(config,'MIN_FREE_DISK_BYTES',0)
    monkeypatch.setattr(config,'MAX_MEDIA_MINUTES',0)
    return tmp_path


def install_fake(monkeypatch, action):
    seen=[]
    class Client:
        def __init__(self, options):self.options=options;seen.append(options)
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def download(self, urls):action(self.options)
    monkeypatch.setattr(media,'yt_dlp',SimpleNamespace(YoutubeDL=Client, utils=SimpleNamespace(DownloadCancelled=type('Cancelled',(Exception,),{}))),raising=False)
    return seen


def test_destination_limit_restores_and_cannot_be_widened(downloader):
    assert media.download_maximum()==1000
    with media.bounded_download(250):
        assert media.download_maximum()==250
        with media.bounded_download(500):assert media.download_maximum()==250
        with pytest.raises(RuntimeError):
            with media.bounded_download(100):raise RuntimeError()
        assert media.download_maximum()==250
    assert media.download_maximum()==1000
    with pytest.raises(ValueError):
        with media.bounded_download(True):pass


def test_concurrent_limits_do_not_leak(downloader):
    def read(n):
        with media.bounded_download(n):return media.download_maximum()
    with ThreadPoolExecutor(max_workers=2) as pool:assert list(pool.map(read,[100,250]))==[100,250]
    assert media.download_maximum()==1000


def test_unknown_size_stops_during_download_before_output(downloader,monkeypatch):
    def action(options):
        assert options['max_filesize']==250
        options['progress_hooks'][0]({'status':'downloading','filename':'stream.mp4','downloaded_bytes':251})
    seen=install_fake(monkeypatch,action)
    with media.bounded_download(250), pytest.raises(ValueError,match='too_large'):
        media.download('https://example.org/file',downloader,'video',360,'mp4')
    assert len(seen)==1


def test_separate_audio_video_streams_share_limit(downloader,monkeypatch):
    def action(options):
        hook=options['progress_hooks'][0]
        hook({'status':'finished','filename':'video.mp4','downloaded_bytes':200})
        hook({'status':'downloading','filename':'audio.m4a','downloaded_bytes':51})
    install_fake(monkeypatch,action)
    with media.bounded_download(250),pytest.raises(ValueError,match='too_large'):
        media.download('https://example.org/file',downloader,'video',360,'mp4')


def test_final_output_checked_even_without_hooks(downloader,monkeypatch):
    def action(options):Path(options['outtmpl'].replace('%(ext)s','mp4')).write_bytes(b'x'*251)
    install_fake(monkeypatch,action)
    with media.bounded_download(250),pytest.raises(ValueError,match='too_large'):
        media.download('https://example.org/file',downloader,'video',360,'mp4')
    assert not list(downloader.glob('media-result-*'))


def test_small_output_keeps_selected_quality_and_source(downloader,monkeypatch):
    def action(options):
        Path(options['outtmpl'].replace('%(ext)s','mp4')).write_bytes(b'x'*200)
    seen=install_fake(monkeypatch,action)
    with media.bounded_download(250):
        source=media.download('https://example.org/file',downloader,'video',720,'mp4')
    assert source.read_bytes()==b'x'*200 and 'res:720' in seen[0]['format_sort']


def test_wrapped_limit_code_does_not_trigger_network_fallback():
    assert media.error_code(RuntimeError('ERROR: too_large'))=='too_large'
