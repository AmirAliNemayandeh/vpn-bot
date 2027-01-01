import json
from dataclasses import replace

import bank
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


SMS = 'بانك ملي ايران\nحواله پل:{}+\nحساب:00000\nمانده:100,000,000\n1009-20:49'


def test_the_bank_message_is_matched_to_a_waiting_payment_and_approval_stays_manual():
    assert bank.amount_of(SMS.format('4,500,000')) == 450000
    assert bank.amount_of('رمز پویا\n' + SMS.format('4,500,000')) is None
    assert bank.amount_of('برداشت 4,500,000-\nمانده:1') is None

    async def scenario():
        server, store, tg, settings, _, op = await ready()
        await store.insert_user(55)
        order, _ = await store.create_order('E' * 32, 55, 10, 'bank')
        await store.attach_receipt(55, 900, 'photo')
        order = await store.get_order('E' * 32)
        sms = json.dumps({'text': SMS.format(f"{order['amount_toman'] * 10:,}")})
        assert (await bank.receive('x', sms, store, tg, settings))[0] == 403
        key = (await op(op='bank_key'))[1]['key']
        start = len(tg.messages)
        assert (await bank.receive(key, sms, store, tg, settings))[1] == {'result': 'matched'}
        assert f"review:approve:{'E' * 32}" in str(tg.messages[start:])
        assert (await bank.receive(key, sms, store, tg, settings))[1] == {'result': 'duplicate'}
        assert (await store.get_order('E' * 32))['status'] == 'pending_review'
        info = (await op(op='bank'))[1]
        assert info['on'] and [m['id'] for m in info['seen']] == ['E' * 32]
        await op(op='bank_off')
        assert (await bank.receive(key, sms, store, tg, settings))[0] == 403
    run(scenario())
