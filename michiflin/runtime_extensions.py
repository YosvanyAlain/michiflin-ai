"""Owner-provisioned encrypted server extensions; no network or client code.

Only a local authenticated, hash-pinned package may run. Configuration comes
from deployment secrets, never RPC arguments or a miniapp status update.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import re
import sys
import tarfile
import tempfile
import threading
from pathlib import Path

from cryptography.fernet import Fernet
from . import app_compat, config, delivery

_lock = threading.Lock()
_loaded = False
_runtime_dir: tempfile.TemporaryDirectory | None = None


def load() -> bool:
    global _loaded, _runtime_dir
    with _lock:
        if _loaded:
            return True
        path = os.getenv('PRIVATE_RUNTIME_BUNDLE', '')
        key = os.getenv('PRIVATE_RUNTIME_KEY', '')
        pin = os.getenv('PRIVATE_RUNTIME_SHA256', '')
        account_key = os.getenv('PRIVATE_RUNTIME_ACCOUNT_KEY', '')
        if not key and not pin and not account_key:
            return False
        temp = None
        delivery.configure(None)
        try:
            if not path or not key or not account_key or not re.fullmatch('[0-9a-f]{64}', pin):
                raise ValueError()
            source = Path(path)
            if source.is_symlink() or not source.is_file() or source.stat().st_size > 8_000_000:
                raise ValueError()
            payload = source.read_bytes()
            if hashlib.sha256(payload).hexdigest() != pin:
                raise ValueError()
            compressed = Fernet(key.encode()).decrypt(payload)
            storage = config.CONFIG_DIR / 'private-runtime'
            storage.mkdir(mode=0o700, parents=True, exist_ok=True)
            storage.chmod(0o700)
            temp = tempfile.TemporaryDirectory(prefix='runtime-', dir=storage)
            root = Path(temp.name).resolve()
            with tarfile.open(fileobj=io.BytesIO(compressed), mode='r:gz') as archive:
                members = archive.getmembers()
                if len(members) > 512 or sum(m.size for m in members) > 32_000_000:
                    raise ValueError()
                for member in members:
                    target = (root / member.name).resolve()
                    if not member.isfile() or not target.is_relative_to(root) or member.size > 4_000_000:
                        raise ValueError()
                selected = [m for m in members if m.name.startswith(('source/', 'account/', 'compat/'))]
                archive.extractall(root, members=selected, filter='data')
            app_compat.configure_archive_root(root / 'compat')
            entry = root / 'source' / 'entrypoint.py'
            if not entry.is_file():
                raise ValueError()
            spec = importlib.util.spec_from_file_location('_private_runtime_entry', entry)
            module = importlib.util.module_from_spec(spec)
            # Trusted encrypted package, verified above. No browser evaluation.
            sys.path.insert(0, str(root / 'source'))
            try:
                spec.loader.exec_module(module)
                module.install({'api_version': 1, 'bundle_root': root, 'storage_root': storage,
                                'account_key': account_key, 'register_delivery': delivery.configure})
            finally:
                sys.path.remove(str(root / 'source'))
            if not delivery.capabilities()['link']:
                raise ValueError()
            _runtime_dir, _loaded = temp, True
            return True
        except Exception:
            app_compat.configure_archive_root(None)
            delivery.configure(None)
            if temp is not None:
                temp.cleanup()
            # Startup callers may log this fixed code, never the inner exception.
            raise ValueError('private_runtime_unavailable') from None
