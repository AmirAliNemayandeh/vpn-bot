import asyncio
import base64
import json
from dataclasses import replace
from types import SimpleNamespace

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

import club
import web_push
from datetime import datetime

from reports import TEHRAN, push_summary
from admin_notify import notify_admins
from miniapp import handle_miniapp
from test_accounting_panel import ADMIN, press, send
from test_alerts_renewal_trial import delivered
from web_page import SCRIPT


def run(coroutine):
    return asyncio.run(coroutine)


async def panel(server, store, tg, settings, path, data=None, session=None):
    status, _, body = await handle_miniapp('POST', '/panel/api/' + path, session, json.dumps(data or {}),
                                           store, tg, settings, 'token')
    return status, json.loads(body)


async def set_password(store, tg, settings, password='owner-pass-1'):
    await press(store, tg, settings, 'web:pass', f'pw{len(tg.messages)}')
    await send(store, tg, settings, password, 900 + len(tg.messages))


async def sign_in(server, store, tg, settings):
    await set_password(store, tg, settings)
    status, reply = await panel(server, store, tg, settings, 'login', {'password': 'owner-pass-1'})
    assert status == 200
    return reply['session']


def test_only_the_password_set_in_the_bot_signs_in():
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        settings = replace(settings, miniapp_url='https://shop.example/app', panel_pepper='secret')

        async def login(password):
            return await panel(server, store, tg, settings, 'login', {'password': password})
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}))[0] == 401
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, 'guess'))[0] == 401
        assert (await login(''))[1]['error'] == 'no_password'
        await send(store, tg, settings, 'nobody-asked-for-this', 500)
        assert (await login('nobody-asked-for-this'))[1]['error'] == 'no_password'
        await set_password(store, tg, settings, 'short')
        assert (await login('short'))[1]['error'] == 'no_password'
        await send(store, tg, settings, 'رمز-من-۱۲۳۴۵', 501)  # still waiting for a long enough one
        status, reply = await login('رمز-من-12345')
        assert status == 200
        session = reply['session']
        row = await store.db.prepare('SELECT hash FROM panel_password').bind().first()
        assert '12345' not in row['hash']
        assert not any('12345' in str(message) for message in tg.messages)
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, session))[0] == 200
        await set_password(store, tg, settings, 'another-pass-2')
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, session))[0] == 401
        assert (await login('رمز-من-12345'))[0] == 401
        for _ in range(7):
            await login('wrong-guess')
        assert (await login('another-pass-2'))[0] == 429
        await set_password(store, tg, settings, 'third-pass-333')
        status, reply = await login('third-pass-333')
        assert status == 200
        await panel(server, store, tg, settings, 'op', {'op': 'logout'}, reply['session'])
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, reply['session']))[0] == 401
    run(scenario())


def test_revoking_cuts_the_server_tells_the_customer_and_can_be_undone():
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        settings = replace(settings, miniapp_url='https://shop.example/app')
        session = await sign_in(server, store, tg, settings)

        async def op(**data):
            return await panel(server, store, tg, settings, 'op', data, session)
        status, found = await op(op='order', id=order_id)
        assert status == 200 and found['order']['status'] == 'delivered' and found['live']
        income = (await store.accounting_report(settings.cost_per_gb))['income']

        status, reply = await op(op='revoke', id=order_id, reason='ab', mode='none')
        assert status == 400 and user['status'] == 'active'
        server.deny = True
        status, reply = await op(op='revoke', id=order_id, reason='رسید اشتباه بود', mode='never')
        assert status == 400 and (await store.get_order(order_id))['status'] == 'delivered'
        server.deny = False

        status, reply = await op(op='revoke', id=order_id, reason='رسید <اشتباه> بود', mode='never')
        assert status == 200 and user['status'] == 'disabled'
        assert (await store.get_order(order_id))['status'] == 'rejected'
        assert any(chat == 42 and 'رسید &lt;اشتباه&gt; بود' in text for chat, text, *_ in tg.messages)
        assert (await store.accounting_report(settings.cost_per_gb))['income'] < income
        assert (await op(op='revoke', id=order_id, reason='دوباره', mode='none'))[0] == 400
        assert (await op(op='orders', status='revoked'))[1]['orders'][0]['id'] == order_id

        status, reply = await op(op='restore', id=order_id)
        assert status == 200 and user['status'] == 'active'
        assert (await store.get_order(order_id))['status'] == 'delivered'
        assert (await store.accounting_report(settings.cost_per_gb))['income'] == income

        before = await store.wallet_balance(42)
        status, reply = await op(op='revoke', id=order_id, reason='سرور مشکل داشت', mode='wallet', refund='')
        amount = (await store.get_order(order_id))['amount_toman']
        assert status == 200 and await store.wallet_balance(42) == before + amount
        assert (await store.accounting_report(settings.cost_per_gb))['income'] == income
        assert (await op(op='restore', id=order_id))[0] == 200 and await store.wallet_balance(42) == before
    run(scenario())


def test_wallet_adjustments_exports_and_other_ops():
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        settings = replace(settings, miniapp_url='https://shop.example/app')
        session = await sign_in(server, store, tg, settings)

        async def op(**data):
            return await panel(server, store, tg, settings, 'op', data, session)
        assert (await op(op='wallet_adjust', id=42, amount=5000, reason='جبران'))[1]['balance'] >= 5000
        assert (await op(op='wallet_adjust', id=42, amount=-10 ** 7, reason='زیاد'))[0] == 400
        await store.db.prepare("INSERT OR REPLACE INTO user_names(user_id,name,username) VALUES(42,'=2+2','x')").run()
        status, file = await op(op='export', what='users')
        assert status == 200 and "'=2+2" in file['csv']
        for name in ('overview', 'users', 'resellers', 'broadcasts', 'topups'):
            assert (await op(op=name))[0] == 200, name
        assert (await op(op='user', id=42))[0] == 200
        assert (await op(op='nope'))[0] == 400
        page = (await handle_miniapp('GET', '/panel', None, b'', store, tg, settings, 'token'))
        assert page[0] == 200 and 'innerHTML' not in SCRIPT
    run(scenario())


class Signer:
    """Real P-256 signing, so the token the push services receive is checked for real."""

    async def generate(self):
        key = ec.generate_private_key(ec.SECP256R1())
        public = key.public_key().public_numbers()
        return json.dumps({name: web_push.b64(value.to_bytes(32, 'big')) for name, value in
                           (('d', key.private_numbers().private_value), ('x', public.x), ('y', public.y))})

    async def sign(self, jwk, data):
        value = int.from_bytes(base64.urlsafe_b64decode(json.loads(jwk)['d'] + '='), 'big')
        r, s = decode_dss_signature(ec.derive_private_key(value, ec.SECP256R1()).sign(data, ec.ECDSA(hashes.SHA256())))
        return r.to_bytes(32, 'big') + s.to_bytes(32, 'big')


def test_a_new_receipt_pushes_the_owner_and_carries_nothing(monkeypatch):
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        pushed, answer = [], [201]

        async def fetch(url, **options):
            pushed.append((url, options))
            return SimpleNamespace(status=answer[0])
        monkeypatch.setattr(web_push, 'backend', Signer())
        settings = replace(settings, miniapp_url='https://shop.example/app', fetcher=fetch)
        session = await sign_in(server, store, tg, settings)

        async def op(**data):
            return await panel(server, store, tg, settings, 'op', data, session)
        endpoint = 'https://web.push.apple.com/secret-device'
        for bad in ('http://web.push.apple.com/x', 'https://evil.example/x', 'https://fcm.googleapis.com.evil.example/x',
                    'https://127.0.0.1/x'):
            assert (await op(op='push_on', endpoint=bad))[0] == 400, bad
        public = base64.urlsafe_b64decode((await op(op='push_key'))[1]['key'] + '==')
        assert len(public) == 65 and public[0] == 4
        assert (await op(op='push_on', endpoint=endpoint))[0] == 200

        order, _ = await store.create_order('E' * 32, 77, 10, 'push') if await store.insert_user(77) is None else (None, None)
        if order is None:
            order, _ = await store.create_order('E' * 32, 77, 10, 'push')
        await store.attach_receipt(77, 55, 'photo')
        await notify_admins('receipt:' + 'E' * 32 + ':55', store, tg, settings, 'رسید')
        await notify_admins('receipt:' + 'E' * 32 + ':55', store, tg, settings, 'رسید')
        assert len(pushed) == 1
        url, options = pushed[0]
        assert url == endpoint and 'body' not in options
        token, key = options['headers']['Authorization'][len('vapid t='):].split(', k=')
        head, claims, signature = token.split('.')
        raw = base64.urlsafe_b64decode(signature + '==')
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), base64.urlsafe_b64decode(key + '==')).verify(
            encode_dss_signature(int.from_bytes(raw[:32], 'big'), int.from_bytes(raw[32:], 'big')),
            f'{head}.{claims}'.encode(), ec.ECDSA(hashes.SHA256()))
        assert json.loads(base64.urlsafe_b64decode(claims + '==='))['aud'] == 'https://web.push.apple.com'

        status, note = await panel(server, store, tg, settings, 'peek', {'endpoint': endpoint})
        assert status == 200 and 'سفارش تازه' in note['title'] and note['url'] == '/panel#open=order:' + 'E' * 32
        await push_summary(store, settings, datetime.now(TEHRAN))
        note = (await panel(server, store, tg, settings, 'peek', {'endpoint': endpoint}))[1]
        assert 'خلاصه' in note['title'] and '1 فروش' in note['body'] and '1 رسید' in note['body'], note
        pushed.pop()
        assert (await panel(server, store, tg, settings, 'peek', {'endpoint': endpoint + 'x'}))[0] == 404

        answer[0] = 410
        assert (await op(op='push_test'))[1]['sent'] == 0
        assert (await op(op='push_test'))[1]['sent'] == 0 and len(pushed) == 2  # the dead device was dropped
        assert (await op(op='push_on', endpoint=endpoint))[0] == 200
        await op(op='logout')
        assert (await panel(server, store, tg, settings, 'peek', {'endpoint': endpoint}))[0] == 404
    run(scenario())


def test_the_app_files_are_served():
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        for path, start in (('/panel/manifest.webmanifest', '{'), ('/panel/sw.js', '\nself'), ('/panel/icon-180.png', b'\x89PNG')):
            status, _, body = await handle_miniapp('GET', path, None, b'', store, tg, settings, 'token')
            assert status == 200 and body.startswith(start), path
    run(scenario())


def test_the_dashboard_costs_the_same_however_many_buyers_there_are():
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        session = await sign_in(server, store, tg, settings)

        async def queries():
            prepare, count = store.db.prepare, [0]

            def counted(sql):
                count[0] += 1
                return prepare(sql)
            store.db.prepare = counted
            status, reply = await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, session)
            store.db.prepare = prepare
            assert status == 200
            return count[0], reply['growth']['sizes']

        few, sizes = await queries()
        assert sum(sizes) == 0
        for n in range(60):
            await store.insert_user(1000 + n)
            await store.create_order(f'{n + 1:032X}', 1000 + n, 10, f'many{n}')
        store.db.connection.execute("UPDATE orders SET status='delivered',amount_toman=900000 WHERE buyer_id>=1000")
        many, sizes = await queries()
        assert many == few and few < 40, (few, many)
        cfg = await club.config(store)
        assert sizes[1] == 60 and await club.spent(store, 1000) == 900000 and cfg['tiers'][1]['from'] <= 900000
    run(scenario())
