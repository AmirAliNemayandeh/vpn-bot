from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message
from order_names import panel_usernames
from pasarguard import GIB, PasarGuardAPI
from service import Settings, process_update
from store import Store

ADMIN = 999


def context(panel=None):
    store, tg = Store(FakeD1()), FakeTelegram()
    return store, tg, Settings(ADMIN, "6037000000000000", "dummy", fake_vault(), panel=panel)


class FakePanelServer:
    def __init__(self):
        self.users, self.down = {}, False

    async def fetch(self, url, **options):
        if self.down:
            raise RuntimeError("offline")
        assert options["headers"]["X-Api-Key"] == "pg_key_test"
        if options["method"] == "POST":
            body = json.loads(options["body"])
            if body["username"] in self.users:
                return self.reply(409, {})
            self.users[body["username"]] = dict(body, used_traffic=0, subscription_url="/sub/" + body["username"])
            return self.reply(201, self.users[body["username"]])
        return self.reply(200, self.users[url.rsplit("/", 1)[1]])

    @staticmethod
    def reply(status, data):
        async def body():
            return data
        return SimpleNamespace(status=status, json=body)


def panel_context():
    server = FakePanelServer()
    return server, *context(PasarGuardAPI("https://panel.example.invalid", "pg_key_test", [1], server.fetch))


async def buy(store, tg, settings, buyer=42, plan=10):
    order_id = "A" * 32
    await store.insert_user(buyer)
    order, _ = await store.create_order(order_id, buyer, plan, "cb")
    assert order is not None
    await store.attach_receipt(buyer, 20, "receipt")
    for step in ("approve", "confirm"):
        await process_update(callback(f"review:{step}:{order_id}", user_id=ADMIN, query_id=step), store, tg, settings)
    return order_id


async def send(store, tg, settings, text, message_id, user=ADMIN):
    await process_update(message(text, user_id=user, message_id=message_id), store, tg, settings)


async def press(store, tg, settings, data, query_id, user=ADMIN):
    await process_update(callback(data, user_id=user, query_id=query_id), store, tg, settings)


@pytest.mark.asyncio
async def test_profit_split_expenses_settlements_and_voiding():
    store, tg, settings = context()
    await add_fake_stock(store, settings.vault, 10)
    await buy(store, tg, settings)  # 60,000 toman card sale
    await press(store, tg, settings, "acc:add:expense", "q1")
    await send(store, tg, settings, "۱۰,۰۰۰ دامنه", 50)
    await press(store, tg, settings, "acc:add:settlement", "q2")
    await send(store, tg, settings, "5000 کارت", 51)
    await send(store, tg, settings, "5000 کارت", 51)  # Telegram retry
    report = await store.accounting_report(2000)
    assert (report["income"], report["expenses"], report["profit"]) == (60000, 10000, 50000)
    assert (report["partner_share"], report["settled"], report["pending"]) == (25000, 5000, 20000)
    entry = next(e for e in await store.accounting_entries() if e["kind"] == "expense")
    await press(store, tg, settings, "acc:void:" + entry["id"], "q3")
    assert (await store.accounting_report(2000))["profit"] == 60000
    await press(store, tg, settings, "acc:home", "q4")
    assert "منتظر تسویه: ۲۵٬۰۰۰" in tg.messages[-1][1]


@pytest.mark.asyncio
async def test_accounting_is_admin_only_and_navigation_leaves_input():
    store, tg, settings = context()
    for number, data in enumerate(("acc:home", "acc:add:expense", "acc:list:0", "acc:sync")):
        await press(store, tg, settings, data, str(number), user=42)
        assert tg.answers[-1][2] is True
    await press(store, tg, settings, "acc:add:expense", "a")
    await press(store, tg, settings, "adm:home", "b")
    assert await store.get_accounting_input(ADMIN) is None
    assert not await store.accounting_entries()


@pytest.mark.asyncio
async def test_panel_sale_needs_no_stock_and_usage_becomes_cost():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    order_id = await buy(store, tg, settings)
    created, = server.users.values()
    assert (created["status"], created["data_limit"], created["on_hold_expire_duration"]) == (
        "on_hold", 10 * GIB, 30 * 86400)
    assert (await store.get_order(order_id))["status"] == "delivered"
    assert any(chat == 42 and "https://panel.example.invalid/sub/" in text for chat, text, _ in tg.messages)
    created["used_traffic"] = 5 * GIB
    await press(store, tg, settings, "acc:sync", "s1")
    created["used_traffic"] = 0  # A panel reset keeps the traffic already counted.
    await press(store, tg, settings, "acc:sync", "s2")
    report = await store.accounting_report(2000)
    assert (report["traffic_cost"], report["profit"]) == (10000, 50000)


@pytest.mark.asyncio
async def test_panel_outage_keeps_order_and_retry_delivers_once():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    server.down = True
    order_id = await buy(store, tg, settings)
    assert (await store.get_order(order_id))["fulfillment_status"] == "awaiting_inventory"
    server.down = False
    await press(store, tg, settings, "review:confirm:" + order_id, "retry")
    await press(store, tg, settings, "review:confirm:" + order_id, "again")
    assert (await store.get_order(order_id))["status"] == "delivered"
    assert len(server.users) == 1
    assert sum(chat == 42 and "/sub/" in text for chat, text, _ in tg.messages) == 1


@pytest.mark.asyncio
async def test_config_takes_the_buyers_name_without_exposing_another_user():
    server, store, tg, settings = panel_context()
    server.users["ali_home"] = {"username": "ali_home", "note": "", "subscription_url": "/sub/other"}
    store.auto_provision = True
    await press(store, tg, settings, "order:create:10", "c", user=42)
    order = await store.latest_order(42)
    assert order["display_name"].startswith("af-")  # Nothing is asked before paying.
    await press(store, tg, settings, "nm:" + order["id"], "rename", user=42)
    await send(store, tg, settings, "علی", 30, user=42)
    assert "حروف انگلیسی" in tg.messages[-1][1]
    await send(store, tg, settings, "ali home", 31, user=42)
    order = await store.latest_order(42)
    await store.attach_receipt(42, 40, "receipt", order["id"])
    for step in ("approve", "confirm"):
        await press(store, tg, settings, f"review:{step}:{order['id']}", step)
    assert "ali_home_" + order["id"][:4].lower() in server.users
    assert not any("/sub/other" in text for _, text, _ in tg.messages)


def test_usernames_from_order_names():
    order = {"id": "ABCD" + "0" * 28, "display_name": "Ali Home"}
    assert panel_usernames(order)[0] == "Ali_Home"
    assert panel_usernames(dict(order, display_name="2"))[0] == "2_abcd"
    assert panel_usernames(dict(order, display_name="علی"))[0].startswith("uabcd")


def test_panel_requires_https_and_key():
    for url, key in (("http://panel.example.invalid", "k"), ("https://panel.example.invalid", "")):
        with pytest.raises(ValueError):
            PasarGuardAPI(url, key, [1], None)


@pytest.mark.asyncio
async def test_subscription_card_shows_live_volume_and_time():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    order = await buy(store, tg, settings)
    name = next(iter(server.users))
    server.users[name].update(status="active", used_traffic=5 * GIB, lifetime_used_traffic=5 * GIB,
                              data_limit=10 * GIB, expire="2999-01-01T00:00:00Z")
    await press(store, tg, settings, f"ord:{order if isinstance(order, str) else order[0]}", "usage", user=42)
    text = tg.messages[-1][1]
    assert "۵٫۰۰" in text and "۵۰٪" in text and "🟢 فعال" in text


class NumberedTelegram(FakeTelegram):
    def __init__(self):
        super().__init__()
        self.removed, self.counter = [], 100

    async def send_message(self, chat_id, text, markup):
        await super().send_message(chat_id, text, markup)
        self.counter += 1
        return self.counter

    async def delete_message(self, chat_id, message_id):
        self.removed.append((chat_id, message_id))


@pytest.mark.asyncio
async def test_clean_chat_keeps_one_screen_and_removes_typed_text():
    server, store, _, settings = panel_context()
    settings = replace(settings, clean_chat=True)
    tg = NumberedTelegram()
    await send(store, tg, settings, "/start", 5, user=42)
    first_screen = tg.counter
    await send(store, tg, settings, "/start", 6, user=42)
    assert (42, 5) in tg.removed and (42, 6) in tg.removed and (42, first_screen) in tg.removed
    assert (42, tg.counter) not in tg.removed


@pytest.mark.asyncio
async def test_menu_buttons_change_the_same_screen_and_config_stays():
    server, store, _, settings = panel_context()
    settings = replace(settings, clean_chat=True)
    tg = NumberedTelegram()
    await send(store, tg, settings, "/start", 5, user=42)
    screen = tg.counter
    for number, data in enumerate(("menu:wallet", "menu:help", "menu:home", "menu:mine")):
        await process_update(callback(data, user_id=42, query_id=f"n{number}", message_id=screen), store, tg, settings)
    assert tg.counter == screen and [edit[1] for edit in tg.edits] == [screen] * 4
    assert (42, screen) not in tg.removed
    # A button on a message that is not the current screen, such as a delivered config, never overwrites it.
    await process_update(callback("menu:wallet", user_id=42, query_id="old", message_id=2), store, tg, settings)
    assert len(tg.edits) == 4 and tg.counter == screen + 1


@pytest.mark.asyncio
async def test_payment_screen_accepts_the_photo_without_a_button():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    await press(store, tg, settings, "order:create:10", "c", user=42)
    await send(store, tg, settings, "ali", 30, user=42)
    buttons = [b for row in tg.messages[-1][2]["inline_keyboard"] for b in row]
    assert not any(b.get("callback_data", "").startswith("receipt:") for b in buttons)
    await process_update(message(user_id=42, message_id=31, photo="receipt"), store, tg, settings)
    assert (await store.latest_order(42))["status"] == "pending_review"
