"""Web Push to the owner's installed panel.

A push carries no content. The service worker wakes up and asks for the latest
notice, naming its own secret subscription address, so nothing about a sale
passes through Apple or Google.
"""
import base64
import json
import time
import preferences
from urllib.parse import urlsplit

HOSTS = ('.push.apple.com', 'fcm.googleapis.com', '.push.services.mozilla.com', '.notify.windows.com')
backend = None  # Tests and the local server put their own signer here.


def b64(data):
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


class WorkerECDSA:
    """Cloudflare's Web Crypto through the Python Workers FFI."""

    @staticmethod
    def _js(value):
        from js import Object
        from pyodide.ffi import to_js
        return to_js(value, dict_converter=Object.fromEntries)

    async def generate(self):
        from js import JSON, crypto
        pair = await crypto.subtle.generateKey(self._js({'name': 'ECDSA', 'namedCurve': 'P-256'}), True,
                                               self._js(['sign', 'verify']))
        return str(JSON.stringify(await crypto.subtle.exportKey('jwk', pair.privateKey)))

    async def sign(self, jwk, data):
        from js import JSON, Uint8Array, crypto
        key = await crypto.subtle.importKey('jwk', JSON.parse(jwk), self._js({'name': 'ECDSA', 'namedCurve': 'P-256'}),
                                            False, self._js(['sign']))
        signature = await crypto.subtle.sign(self._js({'name': 'ECDSA', 'hash': 'SHA-256'}), key,
                                             Uint8Array.new(list(data)))
        return bytes(Uint8Array.new(signature).to_py())


def _signer():
    return backend or WorkerECDSA()


def allowed(endpoint):
    """Only the browsers' own push services: the server must not call arbitrary addresses."""
    try:
        parts = urlsplit(endpoint)
        host = parts.hostname or ''
        return (len(endpoint) <= 1000 and parts.scheme == 'https' and parts.port is None and parts.username is None
                and any(host.endswith(item) if item.startswith('.') else host == item for item in HOSTS))
    except (ValueError, TypeError, AttributeError):
        return False


async def _jwk(store):
    query = 'SELECT private_jwk FROM panel_keys WHERE id=1'
    row = await store.db.prepare(query).bind().first()
    if not row:
        await store.db.prepare('INSERT OR IGNORE INTO panel_keys(id,private_jwk) VALUES(1,?)'
                               ).bind(await _signer().generate()).run()
        row = await store.db.prepare(query).bind().first()
    return row['private_jwk']


def _public(jwk):
    key = json.loads(jwk)
    raw = lambda value: base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
    return b64(b'\x04' + raw(key['x']) + raw(key['y']))


async def public_key(store):
    return _public(await _jwk(store))


async def subscribe(store, endpoint):
    if not allowed(endpoint):
        raise ValueError('unsupported push service')
    await store.db.prepare('INSERT OR IGNORE INTO push_subscriptions(endpoint) VALUES(?)').bind(endpoint).run()
    await store.db.prepare('DELETE FROM push_subscriptions WHERE endpoint NOT IN '
                           '(SELECT endpoint FROM push_subscriptions ORDER BY rowid DESC LIMIT 5)').bind().run()


async def latest(store, endpoint):
    known = await store.db.prepare('SELECT 1 AS x FROM push_subscriptions WHERE endpoint=?').bind(str(endpoint)[:1000]).first()
    note = await store.db.prepare('SELECT title,body,url FROM push_notes WHERE id=1').bind().first() if known else None
    return {'title': note['title'], 'body': note['body'], 'url': note['url']} if note else None


async def send(store, settings, title, body, target=''):
    """Returns how many devices accepted the push."""
    await store.db.prepare('INSERT INTO push_notes(id,title,body,url) VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET '
                           'title=excluded.title,body=excluded.body,url=excluded.url').bind(title, body, f'/panel#open={target}' if target else '/panel').run()
    devices = (await store.db.prepare('SELECT endpoint FROM push_subscriptions').bind().run()).results
    if not devices or settings.fetcher is None:
        return 0
    jwk, sent = await _jwk(store), 0
    base = settings.miniapp_url or ''
    subject = base if base.startswith('https://') else 'https://example.invalid'
    for device in list(devices):
        endpoint = device['endpoint']
        try:
            origin = 'https://' + urlsplit(endpoint).netloc
            claims = {'aud': origin, 'exp': int(time.time()) + 12 * 3600, 'sub': subject}
            unsigned = '.'.join(b64(json.dumps(part, separators=(',', ':')).encode())
                                for part in ({'typ': 'JWT', 'alg': 'ES256'}, claims))
            token = unsigned + '.' + b64(await _signer().sign(jwk, unsigned.encode()))
            reply = await settings.fetcher(endpoint, method='POST', headers={
                'Authorization': f'vapid t={token}, k={_public(jwk)}', 'TTL': '86400', 'Urgency': 'high'})
            if reply.status in (404, 410):  # The device took its permission back.
                await store.db.prepare('DELETE FROM push_subscriptions WHERE endpoint=?').bind(endpoint).run()
            elif reply.status < 300:
                sent += 1
            else:
                print('push refused:', reply.status)
        except Exception as error:
            print('push failed:', type(error).__name__)
    return sent


async def _describe(store, event):
    kind, _, rest = event.partition(':')
    item = rest.split(':')[0]
    money = lambda row: f"{row['amount_toman']:,} تومان" if row else ''
    if kind == 'receipt':
        order = await store.get_order(item)
        return '🧾 سفارش تازه، منتظر تأیید', f"{order['plan_name']} · {money(order)}" if order else '', f'order:{item}'
    if kind == 'wallet-topup':
        return '👛 رسید شارژ کیف پول', money(await store.get_topup(item)), f'topup:{item}'
    if kind == 'renewal-receipt':
        return '🔁 رسید تمدید، منتظر تأیید', money(await store.get_renewal(item)), f'renewal:{item}'
    if kind == 'support':
        row = await store.get_support_row(item)
        return '💬 پیام تازهٔ پشتیبانی', 'یک مشتری منتظر پاسخ است.', f"ticket:{row['ticket_id']}" if row else ''
    if kind == 'inventory-delivered':
        order = await store.get_order(item)  # Card sales were already announced with their receipt.
        if order and order['payment_method'] == 'wallet':
            return '🛒 فروش تازه از کیف پول', f"{order['plan_name']} · {money(order)} · تحویل شد", f'detail:{item}'
        return None
    if kind in ('inventory-wait', 'inventory-issue'):
        return '⚠️ تحویل یک سفارش گیر کرده', 'برای دیدنش بزنید.', f'detail:{item}'
    return None


async def event(event_key, store, settings):
    found = await _describe(store, event_key)
    if found and (await preferences.notices(store))['support' if event_key.startswith('support:') else 'orders']:
        await send(store, settings, *found)
