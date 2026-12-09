"""Package budget, lossless source redistribution and real offline engine smoke."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import lzma
from unittest import mock
import zipfile

import pytest
from playwright.sync_api import sync_playwright

from michiflin import app_package, config, miniapp
from tests.test_filekit_archive import INIT

pytest_plugins = ['tests.test_android_startup']  # provides the real extracted-package host


@pytest.mark.parametrize('stem', ['source-7zip-26.05', 'source-wrapper-26.5.0'])
def test_archive_sources_are_complete_on_host_not_client(stem,tmp_path,monkeypatch):
    from michiflin.filekit_archive import APP
    monkeypatch.setattr(config,'TEMP_ROOT',tmp_path)
    package=miniapp.build()
    assert package.stat().st_size<500_000
    with zipfile.ZipFile(package) as archive:
        assert archive.testzip() is None
        assert not any('7zip' in name or 'vendor/books' in name for name in archive.namelist())
    assert lzma.decompress((APP/f'vendor/7zip/{stem}.tar.xz').read_bytes())==gzip.decompress((APP/f'vendor/7zip/{stem}.tar.gz').read_bytes())
    assert b'LGPL' in (APP/'vendor/7zip/LICENSE').read_bytes()


def test_package_hash_tracks_only_actual_client_inputs(monkeypatch,tmp_path):
    monkeypatch.setattr(miniapp,'APP_DIR',tmp_path)
    monkeypatch.setattr(miniapp,'APP_FILES',('books.js',))
    (tmp_path/'books.js').write_bytes(b'first');first=miniapp.app_build()
    (tmp_path/'unused-host-engine.wasm').write_bytes(b'host-only')
    assert miniapp.app_build()==first
    (tmp_path/'books.js').write_bytes(b'second')
    assert miniapp.app_build()!=first


def test_concurrent_builds_publish_only_complete_archives(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'TEMP_ROOT', tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        targets = list(pool.map(lambda _i: miniapp.build(), range(4)))
    assert len(set(targets)) == 1
    with zipfile.ZipFile(targets[0]) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(miniapp.package_names())
    assert not list(tmp_path.glob('*.part'))


def test_compact_restoration_manifest_matches_exact_tracked_sources():
    from tools.restore_compact_sources import SOURCES

    folder = __import__('michiflin.filekit_archive',fromlist=['APP']).APP / 'vendor' / '7zip'
    assert len(SOURCES) == 2
    for stem, gzip_hash, tar_hash, xz_hash in SOURCES:
        original = (folder / f'{stem}.tar.gz').read_bytes()
        compact = (folder / f'{stem}.tar.xz').read_bytes()
        assert hashlib.sha256(original).hexdigest() == gzip_hash
        assert hashlib.sha256(gzip.decompress(original)).hexdigest() == tar_hash
        assert hashlib.sha256(compact).hexdigest() == xz_hash
        assert lzma.decompress(compact) == gzip.decompress(original)


@pytest.mark.parametrize('as_symlink', [False, True])
def test_compact_source_restore_never_overwrites_unexpected_existing_file(tmp_path, as_symlink):
    from tools.restore_compact_sources import restore

    folder = tmp_path / 'michiflin' / 'host_archive' / 'vendor' / '7zip'
    folder.mkdir(parents=True)
    target = folder / 'source-7zip-26.05.tar.xz'
    other = tmp_path / 'keep'; other.write_bytes(b'preserve')
    if as_symlink:
        target.symlink_to(other)
    else:
        target.write_bytes(b'preserve')
    with pytest.raises(ValueError, match='not overwritten'):
        restore(tmp_path)
    assert target.read_bytes() == b'preserve' and other.read_bytes() == b'preserve'
    assert target.is_symlink() is as_symlink
    assert not list(folder.glob('*.part'))


def test_failed_build_does_not_leave_a_partial_or_publish_corrupt_zip(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'TEMP_ROOT', tmp_path)
    with mock.patch.object(zipfile.ZipFile, 'writestr', side_effect=OSError('synthetic disk failure')):
        with pytest.raises(OSError, match='synthetic disk failure'):
            miniapp.build()
    assert not list(tmp_path.glob('*.part'))
    assert not list(tmp_path.glob('*.xdc'))


@pytest.mark.parametrize('engine',['chromium','webkit'])
def test_packaged_client_has_no_archive_worker(packaged_app,engine):
    _root,url=packaged_app
    with sync_playwright() as playwright:
        browser=getattr(playwright,engine).launch(**({'args':['--no-sandbox']} if engine=='chromium' else {}))
        try:
            page=browser.new_page();page.goto(url,wait_until='domcontentloaded')
            page.wait_for_function('window.__michiflinStartupDone')
            assert page.evaluate("typeof FileKitStore==='undefined' && typeof FileKitJoin==='undefined'")
            assert not list(_root.rglob('*.wasm'))
        finally:browser.close()
