"""On-demand proxy check. Never returns an IP, proxy URL or cookie data."""
import time
import requests
from . import config, egress
_last={'checked':0,'proxy_configured':False,'warp_verified':False,'status':'not_checked'}


def snapshot():return dict(_last)


def check():
    result={'checked':time.time(),'proxy_configured':bool(config.MEDIA_PROXY),'warp_verified':False,'status':'not_configured'}
    if config.MEDIA_PROXY:
        try:
            with egress.EgressProxy(upstream=config.MEDIA_PROXY,max_bytes=100_000,allow_http=True) as gateway:
                with requests.Session() as s:
                    s.trust_env=False
                    with s.get('https://www.cloudflare.com/cdn-cgi/trace',proxies={'http':gateway.url,'https':gateway.url},timeout=(8,12),stream=True,allow_redirects=False) as response:
                        body=response.raw.read(16384, decode_content=True).decode('utf-8','replace')
                        result['warp_verified']=response.status_code==200 and any(x in {'warp=on','warp=plus'} for x in body.splitlines())
                        result['status']='verified' if result['warp_verified'] else 'not_verified'
        except Exception:result['status']='connection_failed'
    _last.update(result)
    return snapshot()
