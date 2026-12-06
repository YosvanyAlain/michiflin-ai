"""Fetch only a hash-pinned encrypted optional runtime from a private repository.
No execution, decryption, credentials, URLs or response bodies are printed.
"""
import base64
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
import requests


def fetch() -> bool:
    key=os.getenv('PRIVATE_RUNTIME_KEY','')
    account=os.getenv('PRIVATE_RUNTIME_ACCOUNT_KEY','')
    pin=os.getenv('PRIVATE_RUNTIME_SHA256','')
    blob=os.getenv('PRIVATE_RUNTIME_BLOB_SHA','')
    if not key and not account and not pin and not blob:
        return False
    repo=os.getenv('STATE_BACKUP_REPO','')
    token=os.getenv('GITHUB_TOKEN','')
    destination=os.getenv('PRIVATE_RUNTIME_BUNDLE','')
    if (not key or not account or not token or not destination or not re.fullmatch('[0-9a-f]{64}',pin) or
            not re.fullmatch('[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) or not re.fullmatch('[0-9a-f]{40}',blob)):
        raise ValueError('runtime_configuration')
    with requests.Session() as session:
        session.trust_env=False
        session.headers.update({'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'})
        def get(path):
            # Repository and blob IDs are validated; no redirects carry a token.
            response=session.get('https://api.github.com/repos/'+repo+path,timeout=(10,45),allow_redirects=False)
            if response.status_code!=200 or len(response.content)>12_000_000:
                raise ValueError('runtime_fetch')
            return response.json()
        if get('').get('private') is not True:
            raise ValueError('runtime_repository')
        # Fetch the immutable Git object, not a moving backup pathname.
        obj=get('/git/blobs/'+blob)
        if obj.get('encoding')!='base64':raise ValueError('runtime_encoding')
        payload=base64.b64decode(obj.get('content',''))
    if not 0<len(payload)<=8_000_000 or hashlib.sha256(payload).hexdigest()!=pin:
        raise ValueError('runtime_integrity')
    target=Path(destination);target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.runtime-',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as output:
            output.write(payload);output.flush();os.fsync(output.fileno())
        os.replace(name,target)
    finally:
        Path(name).unlink(missing_ok=True)
    return True


if __name__=='__main__':
    try:
        loaded=fetch()
        print('Encrypted runtime staged.' if loaded else 'Optional runtime disabled.')
    except Exception:
        # Fail the staging step without printing the inner exception or token.
        raise SystemExit('Encrypted runtime staging failed.')
