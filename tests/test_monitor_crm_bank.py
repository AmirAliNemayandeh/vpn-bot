from dataclasses import replace

import health
from pasarguard import PasarGuardError
from test_accounting_panel import ADMIN
from test_alerts_renewal_trial import delivered
from test_web_panel import panel, run, sign_in


async def ready():
    server, store, tg, settings, order_id, user = await delivered()
    settings = replace(settings, panel_pepper='secret')
    session = await sign_in(server, store, tg, settings)

    async def op(**data):
        return await panel(server, store, tg, settings, 'op', data, session)
    return server, store, tg, settings, order_id, op


def owner(tg, start):
    return [text for chat, text, _ in tg.messages[start:] if chat == ADMIN]


def test_an_outage_is_told_once_after_two_checks_and_once_when_it_ends():
    async def scenario():
        server, store, tg, settings, _, op = await ready()
        answers = {'down': False, 'node': 'connected'}

        async def call(method, path, body=None):
            if answers['down']:
                raise PasarGuardError('unreachable')
            if path == '/api/system':
                return 200, {'cpu_usage': 12, 'online_users': 3}
            return 200, {'nodes': [{'name': 'de', 'status': answers['node'], 'message': ''}]}
        settings.panel._call = call
        start = len(tg.messages)
        await health.check(store, tg, settings)
        answers['down'] = True
        await health.check(store, tg, settings)
        assert not owner(tg, start)
        await health.check(store, tg, settings)
        await health.check(store, tg, settings)
        assert len(owner(tg, start)) == 1 and '🔴' in owner(tg, start)[0]
        answers.update(down=False, node='error')
        await health.check(store, tg, settings)
        await health.check(store, tg, settings)
        texts = owner(tg, start)
        assert len(texts) == 3 and '🟢' in texts[1] and 'de' in texts[2], texts
        reply = (await op(op='health'))[1]
        assert reply['state']['ok'] and reply['checks'] == 6 and reply['good'] == 3
        assert [i['key'] for i in reply['incidents']] == ['node:de', 'panel']
    run(scenario())


def test_a_customer_file_keeps_notes_tags_and_a_follow_up():
    async def scenario():
        server, store, tg, settings, order_id, op = await ready()
        buyer = (await store.get_order(order_id))['buyer_id']
        assert (await op(op='crm_save', id=buyer, stage='interested', note='خوب', tags='ویژه، دوست', follow_up='2020-01-01'))[0] == 200
        assert (await op(op='crm_save', id=buyer, stage='contacted', note='x'))[0] == 200
        row = (await op(op='crm'))[1]['customers'][0]
        assert row['user'] == buyer and row['tags'] == 'ویژه,دوست' and row['due'] and row['orders'] == 1
        events = (await op(op='crm_file', id=buyer))[1]
        assert events['crm']['follow_up'] == '2020-01-01' and events['events'][0]['kind'] == 'order'
        assert (await op(op='crm_save', id=buyer, stage='new', note='', follow_up='soon'))[0] == 400
        assert (await op(op='report', days=30))[1]['previous']['orders'] == 0
    run(scenario())


def test_devices_notices_replies_and_profit():
    async def scenario():
        server, store, tg, settings, order_id, op = await ready()
        status, second = await panel(server, store, tg, settings, 'login', {'password': 'owner-pass-1', 'agent': 'iPhone Safari'})
        assert status == 200, second
        devices = (await op(op='devices'))[1]['devices']
        here, other = [d for d in devices if d['here']], [d for d in devices if not d['here']]
        assert len(here) == 1 and other and (await op(op='device_out', id=here[0]['id']))[0] == 400
        for d in other:
            assert (await op(op='device_out', id=d['id']))[0] == 200
        assert (await panel(server, store, tg, settings, 'op', {'op': 'devices'}, second['session']))[0] == 401
        assert (await op(op='notice_set', key='orders', on=False))[1]['notices']['orders'] is False
        assert (await op(op='notice_set', key='nope', on=False))[0] == 400
        assert (await op(op='replies_set', replies=[' سلام ', '']))[1]['replies'] == ['سلام']
        assert (await op(op='prefs'))[1]['replies'] == ['سلام']
        report = (await op(op='report', days=30))[1]
        assert report['margins'][0]['profit'] <= report['margins'][0]['total'] and report['ledger'][0]['income'] > 0
    run(scenario())


def test_the_bot_lists_services_with_their_standing():
    async def scenario():
        from test_accounting_panel import press
        from maintenance import run_maintenance
        server, store, tg, settings, order_id, user = await delivered()
        buyer = (await store.get_order(order_id))['buyer_id']
        server.users[(await store.panel_client(order_id))['username']].update(status='expired')
        await run_maintenance(store, tg, settings)
        await press(store, tg, settings, 'mine:0', 'list', user=buyer)
        assert 'زمان تمام شده' in [text for chat, text, _ in tg.messages if chat == buyer][-1]
    run(scenario())
