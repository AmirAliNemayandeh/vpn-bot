import time
from dataclasses import replace

from pasarguard import GIB
from test_accounting_panel import ADMIN, press, send
from test_alerts_renewal_trial import delivered
from test_web_panel import panel, run, sign_in


async def with_trial():
    server, store, tg, settings, _, _ = await delivered()
    settings = replace(settings, trial_mb=200, panel_pepper='secret')
    await store.insert_user(77)
    await store.claim_trial(77, 'test_77')
    await settings.panel.create_user('test_77', 0, 1, False, 'trial:77', 200 * 1024 ** 2)
    server.users['test_77'].update(status='expired', used_traffic=5 * 1024 ** 2, lifetime_used_traffic=5 * 1024 ** 2,
                                   expire='2020-01-01T00:00:00Z')
    return server, store, tg, settings


def texts(tg, start=0):
    return [(text, markup) for chat, text, markup in tg.messages[start:] if chat == 77]


def test_a_test_is_a_service_that_can_be_named_and_renewed_on_the_same_link():
    async def scenario():
        server, store, tg, settings = await with_trial()
        await press(store, tg, settings, 'mine:0', 'a', user=77)
        assert 'tr:show' in str(texts(tg)[-1][1])
        await press(store, tg, settings, 'tr:name', 'b', user=77)
        await send(store, tg, settings, 'گوشی من', 600, user=77)
        assert 'گوشی من' in texts(tg)[-1][0]
        await press(store, tg, settings, 'tr:up', 'c', user=77)
        assert 'plan:10' in str(texts(tg)[-1][1])

        order, _ = await store.create_order('F' * 32, 77, 10, 'renew-test')
        await store.attach_receipt(77, 601, 'photo')
        for step in ('approve', 'confirm'):
            await press(store, tg, settings, f"review:{step}:{'F' * 32}", 'd' + step, user=ADMIN)
        order = await store.get_order('F' * 32)
        user = server.users['test_77']
        assert order['status'] == 'delivered' and order['display_name'] == 'گوشی من'
        assert (await store.panel_client('F' * 32))['username'] == 'test_77'
        assert user['status'] == 'active' and user['data_limit'] == 5 * 1024 ** 2 + order['volume_gb'] * GIB
        assert user['expire'] > '2026'
        assert len([name for name in server.users if name.startswith('test_')]) == 1
        await press(store, tg, settings, 'mine:0', 'e', user=77)
        assert 'tr:show' not in str(texts(tg)[-1][1])
    run(scenario())


def test_leaving_the_renewal_makes_the_next_order_a_new_service():
    async def scenario():
        server, store, tg, settings = await with_trial()
        await press(store, tg, settings, 'tr:up', 'a', user=77)
        await press(store, tg, settings, 'menu:home', 'b', user=77)
        await store.create_order('F' * 32, 77, 10, 'new-one')
        row = await store.db.prepare('SELECT upgrade_order FROM trial_accounts WHERE user_id=77').bind().first()
        assert row['upgrade_order'] is None
    run(scenario())


def test_the_owner_follows_up_tests_and_reads_the_full_report():
    async def scenario():
        server, store, tg, settings = await with_trial()
        session = await sign_in(server, store, tg, settings)

        async def op(**data):
            status, reply = await panel(server, store, tg, settings, 'op', data, session)
            return status, reply
        status, reply = await op(op='trials')
        assert status == 200 and reply['trials'][0]['user'] == 77 and not reply['trials'][0]['orders']
        assert (await op(op='trial_live', id=77))[1]['live']['status'] == 'expired'
        assert (await op(op='crm_save', id=77, stage='interested', note='فردا پیگیری'))[0] == 200
        assert (await op(op='crm_save', id=77, stage='whatever', note=''))[0] == 400
        assert (await op(op='trials'))[1]['trials'][0]['stage'] == 'interested'
        for days in (7, 30, 90, 3650):
            status, reply = await op(op='report', days=days)
            assert status == 200 and reply['sales']['orders'] == 1 and reply['people']['trials'] == 1, reply
        assert (await op(op='report', days=5))[0] == 400
    run(scenario())


def test_the_mini_app_knows_about_the_test():
    async def scenario():
        from miniapp import _chat_action, _data
        server, store, tg, settings = await with_trial()
        assert (await _data(77, store, tg, settings))['test'] == 'اکانت تست'
        assert _chat_action({'action': 'mytrial'}) == 'tr:show'
    run(scenario())


def test_services_about_to_end_can_be_reminded_once_with_a_personal_code():
    async def scenario():
        from maintenance import run_maintenance
        server, store, tg, settings, order_id, user = await delivered()
        settings = replace(settings, panel_pepper='secret')
        buyer = (await store.get_order(order_id))['buyer_id']
        username = (await store.panel_client(order_id))['username']
        server.users[username].update(status='expired', expire=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - 3600)))
        await run_maintenance(store, tg, settings)
        session = await sign_in(server, store, tg, settings)

        async def op(**data):
            return await panel(server, store, tg, settings, 'op', data, session)
        status, reply = await op(op='expiring')
        assert status == 200 and [s['id'] for s in reply['services']] == [order_id] and not reply['unread'], reply
        start = len(tg.messages)
        assert (await op(op='nudge', id=order_id, percent=15, hours=24))[1] == {'ok': True}
        chat, text, markup = tg.messages[start]
        assert chat == buyer and '۱۵٪' in text and f'renew:ask:{order_id}' in str(markup)
        assert (await op(op='nudge', id=order_id))[1] == {'ok': False, 'why': 'recent'}
        code = await store.db.prepare('SELECT code FROM user_discounts WHERE user_id=?').bind(buyer).first()
        owner = await store.db.prepare('SELECT user_id FROM code_owners WHERE code=?').bind(code['code']).first()
        assert owner['user_id'] == buyer
        assert (await op(op='nudge', id=order_id, percent=99))[0] == 400
    run(scenario())


def test_a_test_account_gets_one_personal_offer():
    async def scenario():
        server, store, tg, settings = await with_trial()
        session = await sign_in(server, store, tg, settings)

        async def op(**data):
            return await panel(server, store, tg, settings, 'op', data, session)
        assert (await op(op='trial_offer', id=77, percent=20, hours=24))[1] == {'ok': True}
        assert (await op(op='trial_offer', id=77, percent=20, hours=24))[1]['why'] == 'recent'
        row = (await op(op='trials'))[1]['trials'][0]
        assert row['offer'] == 20 and row['stage'] == 'contacted' and not row['offer_used']
    run(scenario())
