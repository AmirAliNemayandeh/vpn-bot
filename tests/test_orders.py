import asyncio

import pytest

from bot import valid_webhook_secret
from menu import plan_details
from service import Settings, process_update
from store import Store
from fakes import FakeD1, FakeTelegram, add_fake_stock, callback, fake_vault, message


VAULT = fake_vault()
SETTINGS = Settings(999, "0" * 16, "نام آزمایشی", VAULT)


@pytest.fixture
def system():
    db = FakeD1()
    return db, Store(db), FakeTelegram()


async def approve(order_id, store, telegram):
    await process_update(callback(f"review:approve:{order_id}", user_id=999), store, telegram, SETTINGS)
    await process_update(callback(f"review:confirm:{order_id}", user_id=999), store, telegram, SETTINGS)


def test_secret_and_escaped_text():
    assert valid_webhook_secret("abc", "abc")
    assert not valid_webhook_secret("abd", "abc")
    text = plan_details({"name": "<unsafe>", "volume_gb": 25, "duration_days": 30,
                         "price_toman": 175000, "available_count": 1})
    assert "&lt;unsafe&gt;" in text and "<unsafe>" not in text


@pytest.mark.asyncio
async def test_zero_stock_blocks_new_order_and_retries_do_not_duplicate(system):
    db, store, telegram = system
    await process_update(message("/start"), store, telegram, SETTINGS)
    await process_update(callback("menu:plans"), store, telegram, SETTINGS)
    await process_update(callback("menu:volume", query_id="volume-menu"), store, telegram, SETTINGS)
    assert "ناموجود" in telegram.messages[-1][2]["inline_keyboard"][0][0]["text"]
    await process_update(callback("order:create:25", query_id="empty"), store, telegram, SETTINGS)
    assert db.count_orders() == 0
    await add_fake_stock(store, VAULT, 25)
    await process_update(callback("plan:25"), store, telegram, SETTINGS)
    assert telegram.messages[-1][2]["inline_keyboard"][0][0]["callback_data"] == "order:create:25"
    update = callback("order:create:25", query_id="purchase-one")
    await process_update(update, store, telegram, SETTINGS)
    name_update = message("خرید اول", message_id=60)
    await process_update(name_update, store, telegram, SETTINGS)
    first = await store.active_order(42)
    assert first["amount_toman"] == 175000 and first["duration_days"] == 30
    await process_update(update, store, telegram, SETTINGS)
    await process_update(name_update, store, telegram, SETTINGS)
    await process_update(callback("order:create:25", query_id="purchase-two"), store, telegram, SETTINGS)
    await process_update(message("خرید دوم", message_id=61), store, telegram, SETTINGS)
    assert db.count_orders() == 2


@pytest.mark.asyncio
async def test_invalid_plan_and_group_access(system):
    db, store, telegram = system
    await process_update(callback("order:create:999"), store, telegram, SETTINGS)
    await process_update(callback("order:create:bad"), store, telegram, SETTINGS)
    await process_update(callback("order:create:25", chat_type="group"), store, telegram, SETTINGS)
    await process_update(message("/start", chat_type="group"), store, telegram, SETTINGS)
    assert db.count_orders() == 0 and len(telegram.answers) == 3


@pytest.mark.asyncio
async def test_admin_inventory_text_file_duplicate_and_disable(system):
    db, store, telegram = system
    await process_update(message("/stock", user_id=42), store, telegram, SETTINGS)
    await process_update(callback("stock:home", user_id=42), store, telegram, SETTINGS)
    assert "فقط برای مدیر" in telegram.messages[-1][1]
    assert telegram.answers[-1][2] is True
    await process_update(message("/stock", user_id=999), store, telegram, SETTINGS)
    assert "آماده: 0" in telegram.messages[-1][1]
    await process_update(callback("stock:add:999", user_id=999), store, telegram, SETTINGS)
    assert await store.get_stock_input(999) is None
    await process_update(callback("stock:add:25", user_id=999), store, telegram, SETTINGS)
    await process_update(message(" ", user_id=999, message_id=100), store, telegram, SETTINGS)
    assert "نامعتبر" in telegram.messages[-1][1]
    assert await store.get_stock_input(999) is not None

    link = "vless://client-one@example.invalid"
    await process_update(message(link, user_id=999, message_id=101), store, telegram, SETTINGS)
    assert telegram.deleted[-1] == (999, 101)
    assert (await store.get_stock_input(999))["plan_id"] == 25
    assert "stock:exit:" in str(telegram.messages[-1][2])
    row = db.connection.execute("SELECT * FROM inventory_items").fetchone()
    assert link not in row["ciphertext_b64"]
    assert link not in telegram.messages[-1][1]

    await process_update(callback("stock:add:25", user_id=999), store, telegram, SETTINGS)
    telegram.files["file-one"] = link + "\n" + "vless://client-two@example.invalid"
    document = {"file_name": "inventory.txt", "file_size": 80, "file_id": "file-one"}
    await process_update(message(user_id=999, message_id=102, document=document), store, telegram, SETTINGS)
    assert (await store.get_plan(25))["available_count"] == 2
    assert "تکراری رد شد" in telegram.messages[-1][1]

    await process_update(callback("stock:list:25:0", user_id=999), store, telegram, SETTINGS)
    text, markup = telegram.messages[-1][1:]
    assert link not in text and "ciphertext" not in text
    disable_data = markup["inline_keyboard"][0][0]["callback_data"]
    await process_update(callback(disable_data, user_id=999), store, telegram, SETTINGS)
    assert (await store.get_plan(25))["available_count"] == 1


@pytest.mark.asyncio
async def test_same_link_cannot_be_stocked_under_another_plan(system):
    db, store, telegram = system
    link = "vless://one-customer@example.invalid"
    await process_update(callback("stock:add:25", user_id=999), store, telegram, SETTINGS)
    await process_update(message(link, user_id=999, message_id=110), store, telegram, SETTINGS)
    await process_update(callback("stock:add:50", user_id=999), store, telegram, SETTINGS)
    await process_update(message(link, user_id=999, message_id=111), store, telegram, SETTINGS)
    counts = await store.stock_counts()
    assert {row["id"]: row["available"] for row in counts if row["available"]} == {25: 1}
    assert db.connection.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0] == 1


@pytest.mark.asyncio
async def test_admin_can_disable_exact_available_link_without_listing_it(system):
    db, store, telegram = system
    link = "vless://mistake@example.invalid"
    await process_update(callback("stock:add:25", user_id=999), store, telegram, SETTINGS)
    await process_update(message(link, user_id=999, message_id=120), store, telegram, SETTINGS)
    command = message(f"/stock disable {link}", user_id=999, message_id=121)
    await process_update(message(f"/stock disable {link}", user_id=42, message_id=122), store, telegram, SETTINGS)
    assert (await store.get_plan(25))["available_count"] == 1
    await process_update(command, store, telegram, SETTINGS)
    await process_update(command, store, telegram, SETTINGS)
    assert (await store.get_plan(25))["available_count"] == 0
    assert (999, 121) in telegram.deleted
    assert not any(link in text for _, text, _ in telegram.messages)


@pytest.mark.asyncio
async def test_receipt_only_reaches_admin_and_never_delivers(system):
    db, store, telegram = system
    await add_fake_stock(store, VAULT, 50)
    await process_update(callback("order:create:50"), store, telegram, SETTINGS)
    await process_update(message("خرید تست", message_id=60), store, telegram, SETTINGS)
    order = await store.active_order(42)
    photo = message(user_id=42, message_id=77, photo="receipt-file-id")
    await process_update(photo, store, telegram, SETTINGS)
    await process_update(photo, store, telegram, SETTINGS)
    assert len(telegram.photos) == 1
    assert (await store.get_order(order["id"]))["status"] == "pending_review"
    assert db.connection.execute("SELECT status FROM inventory_items").fetchone()[0] == "available"


@pytest.mark.asyncio
async def test_approval_delivers_one_link_and_manual_path_cannot_repeat(system):
    db, store, telegram = system
    link = "vless://approved-client@example.invalid"
    await add_fake_stock(store, VAULT, 100, link)
    await process_update(callback("order:create:100"), store, telegram, SETTINGS)
    await process_update(message("خرید تست", message_id=60), store, telegram, SETTINGS)
    order = await store.active_order(42)
    await process_update(message(user_id=42, message_id=77, photo="receipt"), store, telegram, SETTINGS)
    await process_update(callback(f"review:confirm:{order['id']}", user_id=42), store, telegram, SETTINGS)
    await process_update(callback(f"review:confirm:{order['id']}", user_id=999), store, telegram, SETTINGS)
    assert (await store.get_order(order["id"]))["status"] == "pending_review"
    await process_update(callback(f"review:approve:{order['id']}", user_id=999), store, telegram, SETTINGS)
    assert (await store.get_order(order["id"]))["status"] == "pending_review"
    await process_update(callback(f"review:confirm:{order['id']}", user_id=999), store, telegram, SETTINGS)
    await process_update(callback(f"review:confirm:{order['id']}", user_id=999), store, telegram, SETTINGS)
    delivered = await store.get_order(order["id"])
    assert delivered["status"] == "delivered" and delivered["fulfillment_status"] == "delivered"
    assert delivered["reviewed_by"] == 999 and delivered["delivered_at"]
    assert db.connection.execute("SELECT status FROM inventory_items").fetchone()[0] == "delivered"
    assert sum(link in item[1] for item in telegram.messages) == 1
    await process_update(message(f"/deliver {order['id']} another-link", user_id=999, message_id=90), store, telegram, SETTINGS)
    assert not any("another-link" in item[1] for item in telegram.messages)


@pytest.mark.asyncio
async def test_two_concurrent_buys_share_no_link_and_second_waits(system):
    db, store, telegram = system
    await add_fake_stock(store, VAULT, 25, "vless://one@example.invalid")
    orders = []
    for buyer in (42, 43):
        await process_update(callback("order:create:25", user_id=buyer, query_id=f"buy-{buyer}"), store, telegram, SETTINGS)
        await process_update(message("خرید تست", user_id=buyer, message_id=60), store, telegram, SETTINGS)
        order = await store.active_order(buyer)
        orders.append(order)
        await process_update(message(user_id=buyer, message_id=77, photo=f"receipt-{buyer}"), store, telegram, SETTINGS)
        await process_update(callback(f"review:approve:{order['id']}", user_id=999), store, telegram, SETTINGS)
    await asyncio.gather(*[
        process_update(callback(f"review:confirm:{order['id']}", user_id=999, query_id=f"confirm-{i}"),
                       store, telegram, SETTINGS)
        for i, order in enumerate(orders)
    ])
    statuses = [await store.get_order(order["id"]) for order in orders]
    assert sorted(row["status"] for row in statuses) == ["approved", "delivered"]
    assert sum(row["fulfillment_status"] == "awaiting_inventory" for row in statuses) == 1
    assert db.connection.execute("SELECT COUNT(*) FROM inventory_items WHERE status = 'delivered'").fetchone()[0] == 1
    assert sum("vless://one@example.invalid" in item[1] for item in telegram.messages) == 1


@pytest.mark.asyncio
async def test_no_stock_after_approval_waits_then_manual_deliver_rescues(system):
    db, store, telegram = system
    await add_fake_stock(store, VAULT, 25)
    await process_update(callback("order:create:25"), store, telegram, SETTINGS)
    await process_update(message("خرید تست", message_id=60), store, telegram, SETTINGS)
    order = await store.active_order(42)
    db.connection.execute("UPDATE inventory_items SET status = 'disabled' WHERE plan_id = 25")
    await process_update(message(user_id=42, message_id=77, photo="receipt"), store, telegram, SETTINGS)
    await approve(order["id"], store, telegram)
    waiting = await store.get_order(order["id"])
    assert waiting["status"] == "approved" and waiting["fulfillment_status"] == "awaiting_inventory"
    assert any("در انتظار موجودی" in text for chat_id, text, _ in telegram.messages if chat_id == 999)
    await process_update(message(f"/deliver {order['id']} vpn://manual", user_id=42, message_id=88), store, telegram, SETTINGS)
    assert (await store.get_order(order["id"]))["status"] == "approved"
    command = message(f"/deliver {order['id']} vpn://manual", user_id=999, message_id=89)
    await process_update(command, store, telegram, SETTINGS)
    await process_update(command, store, telegram, SETTINGS)
    delivered = await store.get_order(order["id"])
    assert delivered["status"] == "delivered" and delivered["delivery_source"] == "manual"
    assert sum("vpn://manual" in item[1] for item in telegram.messages) == 1


@pytest.mark.asyncio
async def test_replenishment_delivers_waiting_order_without_new_approval(system):
    db, store, telegram = system
    await add_fake_stock(store, VAULT, 25)
    await process_update(callback("order:create:25"), store, telegram, SETTINGS)
    await process_update(message("خرید تست", message_id=60), store, telegram, SETTINGS)
    order = await store.active_order(42)
    db.connection.execute("UPDATE inventory_items SET status = 'disabled'")
    await process_update(message(user_id=42, message_id=77, photo="receipt"), store, telegram, SETTINGS)
    await approve(order["id"], store, telegram)
    await process_update(callback("stock:add:25", user_id=999), store, telegram, SETTINGS)
    await process_update(message("vless://replenished@example.invalid", user_id=999, message_id=200), store, telegram, SETTINGS)
    assert (await store.get_order(order["id"]))["status"] == "delivered"
    assert sum("vless://replenished@example.invalid" in item[1] for item in telegram.messages) == 1


@pytest.mark.asyncio
async def test_uncertain_telegram_send_keeps_same_link_reserved(system):
    db, store, telegram = system
    link = "vless://uncertain@example.invalid"
    await add_fake_stock(store, VAULT, 25, link)
    await process_update(callback("order:create:25"), store, telegram, SETTINGS)
    await process_update(message("خرید تست", message_id=60), store, telegram, SETTINGS)
    order = await store.active_order(42)
    await process_update(message(user_id=42, message_id=77, photo="receipt"), store, telegram, SETTINGS)
    await process_update(callback(f"review:approve:{order['id']}", user_id=999), store, telegram, SETTINGS)

    class UncertainTelegram(FakeTelegram):
        async def send_message(self, chat_id, text, markup):
            if chat_id == 42 and text.startswith("📦"):
                self.messages.append((chat_id, text, markup))
                raise RuntimeError("lost Telegram response")
            await super().send_message(chat_id, text, markup)

    uncertain = UncertainTelegram()
    confirm = callback(f"review:confirm:{order['id']}", user_id=999)
    await process_update(confirm, store, uncertain, SETTINGS)
    await process_update(confirm, store, uncertain, SETTINGS)
    state = await store.get_order(order["id"])
    assert state["status"] == "delivery_started" and state["fulfillment_status"] == "needs_review"
    assert db.connection.execute("SELECT status FROM inventory_items").fetchone()[0] == "assigned"
    assert sum(link in item[1] for item in uncertain.messages) == 1
    await process_update(message(f"/deliver {order['id']} second-link", user_id=999, message_id=90), store, uncertain, SETTINGS)
    assert not any("second-link" in item[1] for item in uncertain.messages)
    await process_update(callback("stock:issues", user_id=999), store, uncertain, SETTINGS)
    assert order["public_code"] in uncertain.messages[-1][1] and link not in uncertain.messages[-1][1]
