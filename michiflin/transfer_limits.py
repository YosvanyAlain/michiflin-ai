"""Role-aware transfer policy. Fixed quotas never override physical headroom."""
from __future__ import annotations
import shutil
from . import config, state

RULES = {'user_download_mb': (0, 1_000_000), 'user_upload_mb': (0, 1_000_000),
         'admin_download_mb': (0, 1_000_000), 'admin_upload_mb': (0, 1_000_000),
         'transfer_disk_percent': (10, 75)}


def _setting(key):
    return int(state.setting(key))


def headroom() -> int:
    root=config.JOB_ROOT if config.JOB_ROOT.exists() else config.JOB_ROOT.parent
    while not root.exists():root=root.parent
    return max(0,shutil.disk_usage(root).free-config.MIN_FREE_DISK_BYTES)


def queue_budget() -> int:
    if not config.TRANSFER_DYNAMIC_LIMITS:return config.MAX_QUEUE_BYTES
    from .queue import queue_bytes
    return queue_bytes()+headroom()*_setting('transfer_disk_percent')//100


def maximum(address: str, method: str='chat', provider: int | None=None) -> int:
    if provider is not None:
        provider = max(0, int(provider))
    if method not in ('chat', 'link'):
        method = 'chat'
    if not config.TRANSFER_DYNAMIC_LIMITS:
        return min(config.MAX_FILE_BYTES,provider) if provider is not None else config.MAX_FILE_BYTES
    from . import admin
    role='admin' if bool(address) and admin.is_admin(address) else 'user'
    kind='upload' if method=='link' else 'download'
    chosen=_setting(role+'_'+kind+'_mb')
    # Divide available quota by four: two concurrent preparers, with originals
    # plus intermediate/packing copies. Disk checks continue during transfers.
    available=headroom()*_setting('transfer_disk_percent')//400
    if role=='user' and chosen==0:
        chosen=max(1,config.MAX_FILE_BYTES//config.MIB) if method!='link' else max(1,min(512*config.MIB,config.MAX_FILE_BYTES)//config.MIB)
    cap=min(available,chosen*config.MIB) if chosen else available
    return min(cap,provider) if provider is not None else cap


def snapshot(address: str) -> dict:
    return {'enabled':config.TRANSFER_DYNAMIC_LIMITS,'settings':{k:_setting(k) for k in RULES},
            'effective_download_bytes':maximum(address),'effective_upload_bytes':maximum(address,'link'),
            'free_headroom_bytes':headroom()}
