from dataclasses import replace
from datetime import datetime, timezone

import pytest

import addons
import alerts
import club
import ratings
import reseller
from reminders import send_unpaid
import comeback
import discounts
import gifts
import guides
import weekly
from pasarguard import GIB
from service import process_update
from test_accounting_panel import ADMIN, press, send
from test_alerts_renewal_trial import delivered
from user_profile import search_users


def text_from(user_id, text, message_id):
    return {'message': {'message_id': message_id, 'chat': {'id': user_id, 'type': 'private'},
                        'from': {'id': user_id}, 'text': text}}


@pytest.mark.asyncio
async def test_club_level_gives_the_larger_discount_and_shows_in_the_account():
    server, store, tg, settings, order_id, user = await delivered()
    price = (await store.get_plan(10))['price_toman']
    assert await club.status(store, 42) is None  # Off until the owner turns it on.
    await club.save(store, ADMIN, {'club_on': True, 'tiers': [{'name': 'برنزی', 'from': 1, 'percent': 10}]})
    await discounts.save_code(store, ADMIN, {'code': 'SMALL', 'percent': 5, 'max_uses': 5})
    await discounts.attempt(store, 42, 'SMALL')
    renewal, _ = await store.create_renewal(order_id, 42, 'cb-club')
    assert renewal['amount_toman'] == price - price // 10
    assert await store.db.prepare('SELECT code FROM user_discounts WHERE user_id=42').bind().first()  # Code kept.
    await press(store, tg, settings, 'me:show', 'me', user=42)
    assert 'برنزی' in tg.messages[-1][1]
    with pytest.raises(ValueError):
        await club.save(store, ADMIN, {'tiers': [{'name': 'x', 'from': 1, 'percent': 99}]})


@pytest.mark.asyncio
async def test_a_gift_moves_the_service_to_the_friend_once():
    server, store, tg, settings, order_id, user = await delivered()

    settings = replace(settings, bot_username='afvpn_bot')  # The fake Telegram cannot answer getMe.
    link, reason = await gifts.create_link(store, tg, settings, 42, order_id)
    assert reason is None
    token = link.split('gift_')[1]
    assert (await gifts.claim(store, token, 42))[2]  # Not for the giver.
    await process_update(text_from(43, f'/start gift_{token}', 5), store, tg, settings)
    assert (await store.get_order(order_id))['buyer_id'] == 43
    assert (await gifts.claim(store, token, 44))[0] is None
    assert await club.spent(store, 42) > 0 and await club.spent(store, 43) == 0


@pytest.mark.asyncio
async def test_comeback_offer_is_personal_and_sent_once():
    server, store, tg, settings, order_id, user = await delivered()
    await store.insert_user(77)
    await store.claim_trial(77, 'test_77')
    await store.db.prepare("UPDATE trial_accounts SET created_at=datetime('now','-3 days')").bind().run()
    noon = datetime.now(timezone.utc).replace(hour=9)
    assert await comeback.send_offers(store, tg, settings, noon) == 0  # Off by default.
    await club.save(store, ADMIN, {'comeback_on': True})
    assert await comeback.send_offers(store, tg, settings, noon) == 1
    assert await comeback.send_offers(store, tg, settings, noon) == 0
    code = (await store.db.prepare('SELECT code FROM code_owners').bind().first())['code']
    assert (await discounts.check(store, code, 77))[0] and not (await discounts.check(store, code, 42))[0]
    assert await discounts.list_codes(store) == []


@pytest.mark.asyncio
async def test_weekly_report_needs_real_use_and_can_be_turned_off():
    server, store, tg, settings, order_id, user = await delivered()
    friday = datetime(2027, 1, 1, 9, tzinfo=timezone.utc)
    user.update(status='active', used_traffic=2 * GIB, lifetime_used_traffic=2 * GIB)
    assert await weekly.send_weekly(store, tg, settings, friday) == 1
    assert await weekly.send_weekly(store, tg, settings, friday) == 0
    assert await weekly.send_weekly(store, tg, settings, friday.replace(day=8)) == 0  # Nothing used since.
    user.update(used_traffic=4 * GIB, lifetime_used_traffic=4 * GIB)
    await press(store, tg, settings, 'wr:off', 'off', user=42)
    assert await weekly.send_weekly(store, tg, settings, friday.replace(day=15)) == 0


@pytest.mark.asyncio
async def test_guides_walk_through_every_step():
    server, store, tg, settings, order_id, user = await delivered()
    for key, app in guides.APPS.items():
        for index, step in enumerate(app['steps']):
            await press(store, tg, settings, f'gd:s:{key}:{index}', f'{key}{index}', user=42)
            assert step['title'] in tg.messages[-1][1]
    await press(store, tg, settings, 'gd:s:hiddify:1', 'copy', user=42)
    assert f'cfg:{order_id}' in str(tg.messages[-1])
    await press(store, tg, settings, 'gd:s:hiddify:99', 'bad', user=42)
    assert 'گوشی شما' in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_owner_sees_and_searches_customer_names():
    server, store, tg, settings, order_id, user = await delivered()
    update = text_from(42, '/start', 900)
    update['message']['from'].update(first_name='سارا', username='sara_t')
    await process_update(update, store, tg, settings)
    for term in ('', 'سارا', '@sara_t'):
        found = next(p for p in await search_users(store, term) if p['id'] == 42)
        assert (found['name'], found['username']) == ('سارا', 'sara_t')


@pytest.mark.asyncio
async def test_extra_volume_is_paid_from_the_wallet_and_refunded_on_failure():
    server, store, tg, settings, order_id, user = await delivered()
    user.update(status='active')
    await club.save(store, ADMIN, {'addon_on': True})
    ok, _ = await addons.buy(store, tg, settings, 42, order_id, 5, 'a')
    assert not ok and await store.wallet_balance(42) == 0
    await store.db.prepare("INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
                           "VALUES('t',42,1000000,'topup','t')").bind().run()
    before = user['data_limit']
    ok, text = await addons.buy(store, tg, settings, 42, order_id, 5, 'b')
    assert ok, text
    assert user['data_limit'] == before + 5 * GIB
    assert await store.wallet_balance(42) == 1000000 - addons.price(store, 5)
    assert not (await addons.buy(store, tg, settings, 42, order_id, 5, 'b'))[0]  # Same confirmation twice.

    async def broken(*args):
        raise RuntimeError('http_403')

    original, settings.panel.modify_user = settings.panel.modify_user, broken
    balance = await store.wallet_balance(42)
    assert not (await addons.buy(store, tg, settings, 42, order_id, 10, 'c'))[0]
    assert await store.wallet_balance(42) == balance
    settings.panel.modify_user = original
    assert any('هشدار' in message[1] for message in tg.messages if message[0] == ADMIN)


@pytest.mark.asyncio
async def test_low_rating_reaches_the_owner_and_alerts_are_not_repeated():
    server, store, tg, settings, order_id, user = await delivered()
    await press(store, tg, settings, 'rate:2', 'r', user=42)
    assert (await ratings.summary(store))['average'] == 2
    now = datetime(2027, 1, 1, 9, tzinfo=timezone.utc)
    assert await alerts.report(store, tg, settings, 'panel', 'x', now)
    assert not await alerts.report(store, tg, settings, 'panel', 'x', now)
    await alerts.check(store, tg, settings)


@pytest.mark.asyncio
async def test_panel_shop_asks_no_name_and_confirms_before_spending_the_wallet():
    server, store, tg, settings, order_id, user = await delivered()
    store.auto_provision = True
    await store.db.prepare("INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
                           "VALUES('t',42,1000000,'topup','t')").bind().run()
    await press(store, tg, settings, 'order:wallet:10', 'w', user=42)
    assert await store.wallet_balance(42) == 1000000  # Only asked so far.
    confirm = next(item['callback_data'] for _, _, markup in reversed(tg.messages)
                   for row in (markup or {}).get('inline_keyboard', []) for item in row
                   if item.get('callback_data', '').startswith('buy:ok:'))
    await press(store, tg, settings, confirm, 'y', user=42)
    await press(store, tg, settings, confirm, 'y2', user=42)
    assert await store.wallet_balance(42) == 1000000 - 60000


@pytest.mark.asyncio
async def test_home_shows_the_customers_service_and_unpaid_orders_are_reminded_once():
    server, store, tg, settings, order_id, user = await delivered()
    user.update(status='active')
    await send(store, tg, settings, '/start', 900, user=42)
    text, markup = tg.messages[-1][1], tg.messages[-1][2]
    assert 'گیگ' in text and any(item.get('callback_data') == 'cfg:' + order_id
                                 for row in markup['inline_keyboard'] for item in row)
    store.auto_provision = True
    await press(store, tg, settings, 'order:create:10', 'again', user=42)
    assert await send_unpaid(store, tg, settings) == 0  # Too fresh.
    await store.db.prepare("UPDATE orders SET created_at=datetime('now','-40 minutes') WHERE status='awaiting_receipt'").bind().run()
    assert await send_unpaid(store, tg, settings) == 1
    assert await send_unpaid(store, tg, settings) == 0


@pytest.mark.asyncio
async def test_typed_questions_status_banner_and_buying_again():
    server, store, tg, settings, order_id, user = await delivered()
    await send(store, tg, settings, 'سلام وصل نمیشه', 901, user=77)
    assert any(item.get('callback_data') == 'gd:os:ios' for row in tg.messages[-1][2]['inline_keyboard'] for item in row)
    await send(store, tg, settings, 'قیمت چنده', 902, user=77)
    assert 'قیمت' in tg.messages[-1][1]
    await store.db.prepare("INSERT INTO app_settings(key,value,updated_by) VALUES('service_status','degraded',?)").bind(ADMIN).run()
    await press(store, tg, settings, 'menu:home', 'h', user=42)
    assert 'اختلال' in tg.messages[-1][1]
    await press(store, tg, settings, 'again:' + order_id, 'r', user=42)
    assert 'خرید دوباره' in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_reseller_discount_applies_to_wallet_purchases_only():
    server, store, tg, settings, order_id, user = await delivered()
    store.auto_provision = True
    await reseller.set_percent(store, 42, 20)
    await store.db.prepare("INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
                           "VALUES('t',42,1000000,'topup','t')").bind().run()
    await press(store, tg, settings, 'order:wallet:10', 'w', user=42)
    assert 'نام مشتری' in tg.messages[-1][1]
    await send(store, tg, settings, 'reza', 950, user=42)
    assert await store.wallet_balance(42) == 1000000 - 48000
    await press(store, tg, settings, 'order:create:10', 'c', user=42)
    await send(store, tg, settings, 'sara', 951, user=42)
    assert (await store.latest_order(42))['amount_toman'] == 60000
    await press(store, tg, settings, 'rs:home', 'p', user=42)
    assert 'پنل نماینده' in tg.messages[-1][1]
    with pytest.raises(ValueError):
        await reseller.set_percent(store, 42, 90)


@pytest.mark.asyncio
async def test_owners_oversee_resellers_and_resellers_renew_at_their_price():
    server, store, tg, settings, order_id, user = await delivered()
    await reseller.set_percent(store, 42, 20)
    await store.db.prepare("INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
                           "VALUES('t',42,1000000,'topup','t')").bind().run()
    await press(store, tg, settings, 'renew:ask:' + order_id, 'a', user=42)
    assert any(item.get('callback_data') == 'rs:renew:' + order_id
               for row in tg.messages[-1][2]['inline_keyboard'] for item in row)
    await press(store, tg, settings, 'rs:renewok:' + order_id, 'b', user=42)
    assert await store.wallet_balance(42) == 1000000 - 48000
    assert (await store.latest_renewal(order_id))['status'] == 'completed'
    row = (await reseller.listing(store))[0]
    assert row['percent'] == 20 and row['services'] == 1
    await press(store, tg, settings, 'rs:all', 'c')
    assert 'نمایندگان' in tg.messages[-1][1]
    await press(store, tg, settings, 'rs:pct:42:30', 'd')
    assert await reseller.percent_of(store, 42) == 30
    await press(store, tg, settings, 'rs:pct:42:0', 'e', user=42)  # A reseller cannot manage resellers.
    assert await reseller.percent_of(store, 42) == 30
    await press(store, tg, settings, 'rs:pct:42:0', 'f')
    assert await reseller.percent_of(store, 42) == 0
