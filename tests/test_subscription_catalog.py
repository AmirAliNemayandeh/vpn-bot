import asyncio

import pytest

from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message
from menu import toman
from service import Settings, process_update
from store import Store


@pytest.fixture
def bot():
    store, telegram = Store(FakeD1()), FakeTelegram()
    settings = Settings(999, "0" * 16, "آزمایشی", fake_vault())

    async def send(update):
        await process_update(update, store, telegram, settings)

    return store, telegram, settings, send


def buttons(markup):
    return {entry["callback_data"]: entry["text"]
            for row in markup["inline_keyboard"] for entry in row}


@pytest.mark.asyncio
async def test_catalog_menu_and_unlimited_order(bot):
    store, telegram, settings, send = bot
    await send(message("/buy", message_id=50))
    assert list(buttons(telegram.messages[-1][2])) == [
        "menu:volume", "menu:unlimited", "menu:custom", "dc:ask", "menu:home"
    ]

    for category, expected in {
        "unlimited": {101: 390000, 102: 450000},
        "volume": {10: 60000, 15: 75000, 20: 120000, 50: 300000, 100: 600000},
    }.items():
        await send(callback(f"menu:{category}", query_id=category, message_id=51))
        menu = buttons(telegram.edits[-1][3])
        assert list(menu) == [*(f"plan:{plan_id}" for plan_id in expected), "menu:plans"]
        for plan_id, price in expected.items():
            assert toman(price) in menu[f"plan:{plan_id}"]

    await send(callback("plan:104", query_id="retired", message_id=51))
    assert "پیدا نشد یا دیگر فعال نیست" in telegram.edits[-1][2]

    await add_fake_stock(store, settings.vault, 102)
    await send(callback("plan:102", query_id="details", message_id=51))
    assert "حجم: <b>نامحدود</b>" in telegram.edits[-1][2]
    assert "۳۰ روز" in telegram.edits[-1][2]
    assert list(buttons(telegram.edits[-1][3]))[-1] == "menu:unlimited"
    await send(callback("order:create:102", query_id="buy", message_id=51))
    await send(message("اشتراک خانواده", message_id=52))
    order = await store.latest_order(42)
    assert (order["unlimited"], order["amount_toman"], order["duration_days"]) == (1, 450000, 30)


@pytest.mark.asyncio
async def test_custom_card_order_keeps_quote_and_can_be_delivered(bot):
    store, telegram, _, send = bot
    await send(callback("menu:custom", query_id="start", message_id=100))
    await send(message("۰", message_id=101))
    assert "بزرگ‌تر از صفر" in telegram.messages[-1][1]
    volume = message("۵۰", message_id=102)
    await send(volume)
    durations = buttons(telegram.edits[-1][3])
    assert list(durations.values())[:3] == [
        "۱ ماهه  |  ۳۰۰٬۰۰۰ تومان", "۲ ماهه  |  ۴۰۰٬۰۰۰ تومان",
        "۴ ماهه  |  ۶۰۰٬۰۰۰ تومان",
    ]
    quote = list(durations)[1]
    retired_quote = quote.rsplit(":", 1)[0] + ":3"
    await send(callback(retired_quote, query_id="retired-quote", message_id=100))
    assert "مدت سه‌ماهه از فروش خارج شده است" in telegram.edits[-1][2]
    await send(callback(retired_quote.replace(":quote:", ":card:"), query_id="retired-card", message_id=100))
    assert await store.get_purchase_input(42) is None
    await send(callback(quote, query_id="quote", message_id=100))
    assert "۴۰۰٬۰۰۰ تومان" in telegram.edits[-1][2]
    card, wallet = list(buttons(telegram.edits[-1][3]))[:2]
    await send(callback(card, user_id=43, query_id="other-buyer"))
    assert await store.get_purchase_input(43) is None
    await send(callback(wallet, query_id="no-balance", message_id=100))
    assert "کافی نیست" in telegram.edits[-1][2]
    assert quote in buttons(telegram.edits[-1][3])

    payment = callback(card, query_id="card", message_id=100)
    await asyncio.gather(send(payment), send(payment))
    assert await store.custom_plan_input(42) is None
    await send(volume)
    assert await store.latest_order(42) is None
    await send(message("اشتراک سفر", message_id=103))
    order = await store.latest_order(42)
    assert (order["amount_toman"], order["duration_days"], order["volume_gb"]) == (400000, 60, 50)
    assert store.db.count_orders() == 1
    assert "۴۰۰٬۰۰۰ تومان" in telegram.edits[-1][2]

    order_id = order["id"]
    await send(callback(f"receipt:for:{order_id}", query_id="receipt"))
    await send(message(photo="synthetic", message_id=104))
    await send(callback(f"review:approve:{order_id}", user_id=999, query_id="review"))
    await send(callback(f"review:confirm:{order_id}", user_id=999, query_id="confirm"))
    assert (await store.get_order(order_id))["fulfillment_status"] == "awaiting_inventory"
    stock_action = f"stock:add:{order['plan_id']}"
    assert any(chat == 999 and stock_action in buttons(markup)
               for chat, _, markup in telegram.messages if markup and "inline_keyboard" in markup)
    await send(callback(stock_action, user_id=999, query_id="add"))
    link = "vless://synthetic@example.invalid"
    await send(message(link, user_id=999, message_id=200))
    assert (await store.get_order(order_id))["status"] == "delivered"
    assert sum(chat == 42 and link in text for chat, text, _ in telegram.messages) == 1


@pytest.mark.asyncio
async def test_custom_wallet_checkout_rejects_stale_options_and_debits_once(bot):
    store, telegram, _, send = bot
    await store.insert_user(42)
    store.db.connection.execute(
        "INSERT INTO wallet_transactions(id,user_id,amount_toman,kind,source_id) "
        "VALUES('test-credit',42,500000,'topup','test-credit')"
    )
    await send(callback("menu:custom", query_id="first", message_id=100))
    await send(message("۲۵", message_id=101))
    old_quote = next(iter(buttons(telegram.edits[-1][3])))
    await send(callback("menu:plans", query_id="back", message_id=100))
    await send(callback(old_quote.replace(":quote:", ":wallet:"), query_id="stale", message_id=100))
    assert await store.get_purchase_input(42) is None

    await send(callback("menu:custom", query_id="again", message_id=102))
    await send(message("٢٥", message_id=103))
    await send(callback(list(buttons(telegram.edits[-1][3]))[2], query_id="quote", message_id=102))
    wallet = list(buttons(telegram.edits[-1][3]))[1]
    await send(callback(wallet, query_id="wallet", message_id=102))
    name = message("سرویس آزمایشی", message_id=104)
    await send(name)
    await send(name)
    order = await store.latest_order(42)
    assert (order["amount_toman"], order["duration_days"], order["payment_method"]) == (300000, 120, "wallet")
    assert order["fulfillment_status"] == "awaiting_inventory"
    assert order["plan_id"] == 1000000100
    assert await store.wallet_balance(42) == 200000
    assert store.db.count_orders() == 1
