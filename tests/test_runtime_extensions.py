"""Authenticated local package loader: no network, provider or real credentials."""
import hashlib
import io
import tarfile
from pathlib import Path
import pytest
from cryptography.fernet import Fernet
from michiflin import app_compat,config,delivery,runtime_extensions as runtime

@pytest.fixture
def environment(monkeypatch,tmp_path):
    for key in ('PRIVATE_RUNTIME_BUNDLE','PRIVATE_RUNTIME_KEY','PRIVATE_RUNTIME_SHA256','PRIVATE_RUNTIME_ACCOUNT_KEY'):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setattr(config,'CONFIG_DIR',tmp_path/'state')
    monkeypatch.setattr(runtime,'_loaded',False)
    monkeypatch.setattr(runtime,'_runtime_dir',None)
    app_compat.configure_archive_root(None)
    delivery.configure(None)
    yield
    app_compat.configure_archive_root(None)
    if runtime._runtime_dir:runtime._runtime_dir.cleanup()
    delivery.configure(None)


def bundle(monkeypatch,tmp_path,entries):
    memory=io.BytesIO()
    with tarfile.open(fileobj=memory,mode='w:gz') as tar:
        for name,data in entries.items():
            info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    key=Fernet.generate_key();blob=Fernet(key).encrypt(memory.getvalue())
    path=tmp_path/'runtime.enc';path.write_bytes(blob)
    for name,value in {'PRIVATE_RUNTIME_BUNDLE':str(path),'PRIVATE_RUNTIME_KEY':key.decode(),
                       'PRIVATE_RUNTIME_SHA256':hashlib.sha256(blob).hexdigest(),'PRIVATE_RUNTIME_ACCOUNT_KEY':Fernet.generate_key().decode()}.items():
        monkeypatch.setenv(name,value)
    return path


def test_missing_configuration_is_disabled(environment):
    assert runtime.load() is False and not delivery.capabilities()['link']


def test_authenticated_package_can_register_only_on_server(environment,monkeypatch,tmp_path):
    entry=b'def install(host):\n assert host["api_version"]==1\n host["register_delivery"](lambda *a,**kw: {}, 1024)\n'
    bundle(monkeypatch,tmp_path,{'source/entrypoint.py':entry})
    assert runtime.load() is True
    assert delivery.capabilities()=={'link':True,'max_bytes':1024}
    assert runtime.load() is True


def test_wrong_pin_never_executes_package(environment,monkeypatch,tmp_path):
    bundle(monkeypatch,tmp_path,{'source/entrypoint.py':b'raise Exception("private")'})
    monkeypatch.setenv('PRIVATE_RUNTIME_SHA256','0'*64)
    with pytest.raises(ValueError,match='private_runtime_unavailable'):runtime.load()
    assert not delivery.capabilities()['link']


@pytest.mark.parametrize('name',['../outside','/tmp/outside','source/../../outside'])
def test_path_traversal_is_rejected(environment,monkeypatch,tmp_path,name):
    bundle(monkeypatch,tmp_path,{name:b'x','source/entrypoint.py':b'def install(host): pass'})
    with pytest.raises(ValueError,match='private_runtime_unavailable'):runtime.load()
    assert not delivery.capabilities()['link']


def test_authentication_failure_is_sanitized(environment,monkeypatch,tmp_path):
    bundle(monkeypatch,tmp_path,{'source/entrypoint.py':b'x'})
    monkeypatch.setenv('PRIVATE_RUNTIME_KEY',Fernet.generate_key().decode())
    with pytest.raises(ValueError) as err:runtime.load()
    assert str(err.value)=='private_runtime_unavailable' and err.value.__suppress_context__


def test_failed_install_disables_partial_registration(environment,monkeypatch,tmp_path):
    entry=b'def install(host):\n host["register_delivery"](lambda *a,**kw: {}, 1024)\n raise RuntimeError("private account secret")\n'
    bundle(monkeypatch,tmp_path,{'source/entrypoint.py':entry})
    with pytest.raises(ValueError,match='private_runtime_unavailable'):runtime.load()
    assert not delivery.capabilities()['link']


def test_authenticated_archive_fallback_is_verified(environment,monkeypatch,tmp_path):
    import json
    data = b'original archived asset'
    source = tmp_path / 'public' / 'baseline'
    source.mkdir(parents=True)
    (source / 'manifest.json').write_text(json.dumps({'asset.js': hashlib.sha256(data).hexdigest()}))
    args = ('epoch', str(tmp_path / 'app'), ('asset.js',), source, {'asset.js'})
    assert app_compat._uncached_pinned_build(*args) == ''
    entry = b'def install(host):\n host["register_delivery"](lambda *a,**kw: {}, 1024)\n'
    bundle(monkeypatch,tmp_path,{'source/entrypoint.py':entry,'compat/baseline/asset.js':data})
    assert runtime.load()
    assert len(app_compat._uncached_pinned_build(*args)) == 10
    private = app_compat._archive_file(source, 'asset.js')
    private.write_bytes(b'tampered')
    assert app_compat._uncached_pinned_build(*args) == ''


def test_failed_install_clears_archive_root(environment,monkeypatch,tmp_path):
    bundle(monkeypatch,tmp_path,{'source/entrypoint.py':b'def install(host): raise RuntimeError()','compat/baseline/asset.js':b'x'})
    with pytest.raises(ValueError,match='private_runtime_unavailable'):
        runtime.load()
    assert app_compat._PRIVATE_ARCHIVE_ROOT is None
