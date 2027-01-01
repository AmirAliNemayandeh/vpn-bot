import asyncio
import json
from dataclasses import replace

from miniapp import handle_miniapp
from test_accounting_panel import ADMIN
from test_alerts_renewal_trial import delivered
from web_page import SCRIPT


def run(coroutine):
    return asyncio.run(coroutine)


async def panel(server, store, tg, settings, path, data=None, session=None):
    status, _, body = await handle_miniapp('POST', '/panel/api/' + path, session, json.dumps(data or {}),
                                           store, tg, settings, 'token')
    return status, json.loads(body)


async def sign_in(server, store, tg, settings):
    await panel(server, store, tg, settings, 'request')
    chat, text, markup = [row for row in tg.messages if 'پنل وب' in row[1]][-1][:3]
    assert chat == ADMIN
    key = markup['inline_keyboard'][0][0]['url'].split('#k=')[1]
    status, reply = await panel(server, store, tg, settings, 'login', {'key': key})
    assert status == 200
    assert (await panel(server, store, tg, settings, 'login', {'key': key}))[0] == 401  # single use
    return reply['session']


def test_only_the_owner_link_signs_in_and_logout_ends_it():
    async def scenario():
        server, store, tg, settings, order_id, user = await delivered()
        settings = replace(settings, miniapp_url='https://shop.example/app')
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}))[0] == 401
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, 'guess'))[0] == 401
        assert (await panel(server, store, tg, settings, 'login', {'key': 'guess'}))[0] == 401
        session = await sign_in(server, store, tg, settings)
        status, reply = await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, session)
        assert status == 200 and reply['report']['income'] > 0 and reply['days']
        await panel(server, store, tg, settings, 'op', {'op': 'logout'}, session)
        assert (await panel(server, store, tg, settings, 'op', {'op': 'dashboard'}, session))[0] == 401
        for _ in range(9):
            await panel(server, store, tg, settings, 'request')
        assert len([1 for chat, text, *_ in tg.messages if 'ورود به پنل وب' in text]) <= 6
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
