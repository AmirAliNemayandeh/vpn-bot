"""HTTPS fetch that reuses connections, so each bot reply skips a new TLS handshake."""
import asyncio
import select
import time
from http.client import HTTPSConnection
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass

from .run_standby import HTTPResponse

IDLE_LIMIT = 20
REUSED_HOSTS = {'api.telegram.org'}  # Other servers drop idle connections within seconds.
_idle = {}


def _connect(host, port):
    proxy = getproxies().get('https')
    if proxy and not proxy_bypass(host):
        address = urlsplit(proxy if '://' in proxy else 'http://' + proxy)
        connection = HTTPSConnection(address.hostname, address.port, timeout=40)
        connection.set_tunnel(host, port)
        return connection
    return HTTPSConnection(host, port, timeout=40)


def fetch_sync(url, *, method='GET', headers=None, body=None, redirect='manual'):
    parts = urlsplit(url)
    key = (parts.hostname, parts.port or 443)
    pool = _idle.setdefault(key, [])
    connection = None
    while pool and connection is None:
        candidate, used = pool.pop()
        # A readable idle socket means the server has closed it.
        if (time.monotonic() - used < IDLE_LIMIT and candidate.sock is not None
                and not select.select([candidate.sock], [], [], 0)[0]):
            connection = candidate
        else:
            candidate.close()
    connection = connection or _connect(*key)
    target = parts.path + ('?' + parts.query if parts.query else '')
    try:
        # Never retried: a lost reply must not send the same message twice.
        connection.request(method, target, body.encode('utf-8') if isinstance(body, str) else body, headers or {})
        response = connection.getresponse()
        content = response.read(2_000_001)
    except Exception:
        connection.close()
        raise RuntimeError('Telegram network request failed') from None
    if parts.hostname not in REUSED_HOSTS or response.will_close or not response.isclosed():
        connection.close()
    else:
        pool.append((connection, time.monotonic()))
    return HTTPResponse(response.status, content)


async def fetch(url, **options):
    return await asyncio.to_thread(fetch_sync, url, **options)
