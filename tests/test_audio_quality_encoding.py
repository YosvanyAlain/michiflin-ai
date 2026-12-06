"""Real local encoding: a matching source codec must not ignore bitrate."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from michiflin import config, media


@pytest.fixture
def source(tmp_path, monkeypatch):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('requires ffmpeg and ffprobe')
    monkeypatch.setattr(config, 'MIN_FREE_DISK_BYTES', 0)
    path = tmp_path / 'source.mp3'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                    'sine=frequency=440:duration=2', '-c:a', 'libmp3lame', '-b:a', '160k', str(path)], check=True)
    return path


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'a:0',
        '-show_entries', 'stream=codec_name,bit_rate', '-of', 'json', str(path)]))['streams'][0]


@pytest.mark.parametrize('rate', media.AUDIO_RATES)
def test_mp3_same_codec_really_honors_each_selected_rate(source, rate):
    original = source.read_bytes()
    result = media.ensure_audio_quality(source, rate, 'mp3')
    stream = probe(result)
    assert stream['codec_name'] == 'mp3'
    assert int(stream['bit_rate']) == rate * 1000
    assert source.read_bytes() == original
    assert (result == source) == (rate == 160)


@pytest.mark.parametrize('fmt,codec', [('m4a', 'aac'), ('opus', 'opus')])
def test_formats_are_real_encodings(source, fmt, codec):
    result = media.ensure_audio_quality(source, 96, fmt)
    assert result.suffix == '.' + fmt
    assert probe(result)['codec_name'] == codec


def test_cancel_does_not_start_encoding(source, monkeypatch):
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail('must not launch'))
    with pytest.raises(InterruptedError):
        media.ensure_audio_quality(source, 32, 'mp3', lambda: True)
    assert not list(source.parent.glob('audio-quality-*'))


def test_failed_encoding_never_replaces_original(source, monkeypatch):
    original = source.read_bytes()
    class Failed:
        def __init__(self, *a, **k):
            self.returncode = 1
        def poll(self): return 1
    monkeypatch.setattr(subprocess, 'Popen', Failed)
    # Probe separately so this check targets the encoder failure, not ffprobe.
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: type('Probe', (), {'stdout': b'{"streams":[{"codec_name":"mp3","bit_rate":"160000"}]}'})())
    with pytest.raises(ValueError, match='audio_encoding'):
        media.ensure_audio_quality(source, 32, 'mp3')
    assert source.read_bytes() == original
    assert not list(source.parent.glob('audio-quality-*'))


def test_cancel_during_encoding_kills_process_and_discards_partial_output(source, monkeypatch):
    state = {'calls': 0, 'killed': False}
    class Running:
        returncode = None
        def __init__(self, args, **kwargs):
            Path(args[-1]).write_bytes(b'partial-output')
        def poll(self): return None
        def kill(self): state['killed'] = True
        def wait(self, timeout): return -9
    monkeypatch.setattr(subprocess, 'Popen', Running)
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: type('Probe', (), {'stdout': b'{"streams":[{"codec_name":"mp3","bit_rate":"160000"}]}'})())
    def stop():
        state['calls'] += 1
        return state['calls'] > 1
    with pytest.raises(InterruptedError):
        media.ensure_audio_quality(source, 32, 'mp3', stop)
    assert state['killed']
    assert not list(source.parent.glob('audio-quality-*'))
