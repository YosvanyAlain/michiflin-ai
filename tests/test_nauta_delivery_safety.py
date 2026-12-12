"""Synthetic Nauta ceilings and local-only repacking; never sends real email."""
import hashlib
import io
from pathlib import Path
from unittest import mock
import pytest
from michiflin import access, chat, config, delivery, mail_profiles, queue, state, usage
from tests.test_international_policy import isolated


@pytest.fixture
def environment(isolated, monkeypatch):
    monkeypatch.setattr(queue, '_capacity_error', lambda *a: '')
    monkeypatch.setattr(queue, '_status', lambda *a, **k: None)
    monkeypatch.setattr(queue, '_notify', lambda *a, **k: None)
    monkeypatch.setattr(queue, '_stop_flags', {})
    monkeypatch.setattr(state, 'work_interrupted', lambda *a: False)
    monkeypatch.setattr(access, 'job_allowed', lambda *a: True)
    monkeypatch.setattr(usage, 'note', lambda *a, **k: None)
    monkeypatch.setattr(config, 'MIN_FREE_DISK_BYTES', 0)
    delivery.configure(None)
    chat.set_sender('synthetic@nauta.cu')
    yield
    delivery.configure(None)


@pytest.mark.parametrize('address', ['synthetic@nauta.cu', 'SYNTHETIC@NAUTA.CU'])
def test_hard_ceiling_margin_and_manual_batch(environment, address):
    chosen = {'part_mb': 100, 'batch': 0, 'delay': 0, 'daily_cap_mb': 0}
    result = mail_profiles.effective_settings(address, chosen)
    assert result == {'part_mb': 10, 'batch': 1, 'delay': 60, 'daily_cap_mb': 0}
    assert mail_profiles.part_limit_bytes(address) == 10 * config.MIB
    assert mail_profiles.estimated_message_bytes(10 * config.MIB) < mail_profiles.NAUTA_MESSAGE_BYTES
    assert chosen['part_mb'] == 100


def test_lookalike_not_affected(environment):
    chosen = {'part_mb': 100, 'batch': 0, 'delay': 0, 'daily_cap_mb': 0}
    assert mail_profiles.effective_settings('synthetic@nauta.cu.evil.test', chosen) == chosen


def test_new_job_and_restored_preparation_clamped(environment):
    data = b'x' * (11 * config.MIB)
    job, error = queue.enqueue_local(11, io.BytesIO(data), 'sample.bin', len(data), 'application/octet-stream', 'es', part_mb=100)
    assert not error and job['part_mb'] == 10 and job['delivery_batch'] == 1
    job['part_mb'] = 100  # simulate persisted work predating the fix
    queue._prepare(job)
    assert job['part_mb'] == 10 and len(job['part_files']) == 2
    assert all(Path(p).stat().st_size <= 10 * config.MIB for p in job['part_files'])
    source = queue.folder(job) / 'src' / job['source_complete']
    assert source.read_bytes() == data


def test_source_retained_and_retry_does_not_redownload_youtube(environment):
    chat.set_sender('synthetic@example.org')
    data = b'x' * (2 * config.MIB + 10)
    job, error = queue.enqueue_local(11, io.BytesIO(data), 'sample.mp4', len(data), 'video/mp4', 'es', part_mb=4)
    assert not error
    job.update(kind='video', url='https://www.youtube.com/watch?v=synthetic', quality=720)
    queue._prepare(job)
    source = queue.folder(job) / 'src' / job['source_complete']
    assert source.read_bytes() == data
    with mock.patch.object(queue.media, 'download', side_effect=AssertionError('no redownload')), mock.patch.object(queue, '_segments', return_value=[]):
        assert queue._retry_with_smaller_parts(job, '552 5.3.4 message size exceeds maximum')
        assert job['part_mb'] == 3
        queue._prepare(job)
    assert source.read_bytes() == data


def test_old_single_part_recovered_by_hash_before_metadata_reset(environment):
    data = b'legacy exact original'
    job = {'id': 'old', 'kind': 'video', 'addr': 'synthetic@nauta.cu', 'locale': 'es', 'part_mb': 100,
           'size': len(data), 'sha': hashlib.sha256(data).hexdigest(), 'sent': 0}
    part = queue.folder(job) / 'parts' / 'legacy.mp4'
    part.parent.mkdir(parents=True)
    part.write_bytes(data)
    job['part_files'] = [str(part)]
    assert queue._retry_with_smaller_parts(job, 'message too large')
    assert job['part_mb'] == 10  # not 75
    assert (queue.folder(job) / 'src' / job['source_complete']).read_bytes() == data
    assert part.read_bytes() == data


def test_missing_original_holds_without_network_or_metadata_loss(environment):
    job = {'id': 'missing', 'kind': 'video', 'addr': 'synthetic@nauta.cu', 'locale': 'es', 'part_mb': 100,
           'size': 3, 'sha': hashlib.sha256(b'abc').hexdigest(), 'sent': 0, 'part_files': ['missing.mp4']}
    with mock.patch.object(queue.media, 'download') as fetch:
        assert queue._retry_with_smaller_parts(job, 'message too large')
    fetch.assert_not_called()
    assert job['hold'] and job['error'] == 'source_preservation' and job['part_files'] == ['missing.mp4']


def test_no_repartition_after_any_part_was_sent(environment):
    job = {'id': 'partial', 'addr': 'synthetic@nauta.cu', 'part_mb': 100, 'sent': 1}
    with mock.patch.object(queue, '_retain_repack_source') as recover:
        assert not queue._retry_with_smaller_parts(job, 'message too large')
    recover.assert_not_called()


def test_before_rpc_existing_unsafe_part_repacked_locally(environment):
    data = b'x' * (11 * config.MIB)
    job = {'id': 'oldlarge', 'kind': 'file', 'addr': 'synthetic@nauta.cu', 'locale': 'es', 'part_mb': 100,
           'size': len(data), 'sha': hashlib.sha256(data).hexdigest(), 'sent': 0, 'todo': [0], 'parts': 1,
           'status': 'sending', 'chat': 11, 'delivery_delay': 60}
    part = queue.folder(job) / 'parts' / 'original.bin'
    part.parent.mkdir(parents=True)
    part.write_bytes(data)
    job['part_files'] = [str(part)]
    with mock.patch.object(queue, '_blocked', return_value=False), mock.patch.object(queue, '_verified_target', return_value=True), mock.patch.object(chat, 'send') as send:
        queue._send_one(job)
    send.assert_not_called()
    assert job['status'] == 'queued' and job['part_mb'] == 10
    assert (queue.folder(job) / 'src' / job['source_complete']).read_bytes() == data
