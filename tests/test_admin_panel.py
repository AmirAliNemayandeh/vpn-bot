import json

import pytest

from miniapp import handle_miniapp
from test_accounting_panel import ADMIN, buy, panel_context
from test_miniapp import TOKEN, signed
from fakes import callback
from service import process_update


def setup():
    server, store, tg, settings = panel_context()

    async def admin(user=ADMIN, **payload):
        status, _, text = await handle_miniapp("POST", "/app/api/admin", signed(user), json.dumps(payload),
                                               store, tg, settings, TOKEN)
        return status, json.loads(text)

    return server, store, tg, settings, admin


@pytest.mark.asyncio
async def test_only_admins_reach_the_panel():
    *_, admin = setup()
    assert (await admin(42, op="overview"))[0] == 403
    assert (await admin(op="overview"))[0] == 200
    assert (await admin(op="nonsense"))[0] == 400


@pytest.mark.asyncio
async def test_receipt_is_approved_once_from_the_panel():
    server, store, tg, settings, admin = setup()
    store.auto_provision = True
    await store.insert_user(42)
    await store.create_order("B" * 32, 42, 10, "cb")
    await store.attach_receipt(42, 20, "receipt")
    assert (await admin(op="overview"))[1]["receipts"][0]["id"] == "B" * 32
    decision = {"op": "decide", "kind": "order", "id": "B" * 32, "decision": "approve"}
    assert (await admin(**decision))[0] == 200
    assert (await store.get_order("B" * 32))["status"] == "delivered" and len(server.users) == 1
    await admin(**decision)
    assert len(server.users) == 1


@pytest.mark.asyncio
async def test_settings_and_prices_take_effect_in_the_bot():
    server, store, tg, settings, admin = setup()
    assert (await admin(op="set", key="card_number", value="۶۰۳۷ ۹۹۱۱ ۲۲۳۳ ۴۴۵۵"))[0] == 200
    assert "6037991122334455" in tg.messages[-1][1]
    assert (await admin(op="set", key="card_number", value="123"))[0] == 400
    plan = {"id": 10, "name": "ده گیگ", "price": "۷۰,۰۰۰", "days": 30, "volume": 10, "category": "volume", "active": True}
    assert (await admin(op="plan", plan=plan))[0] == 200
    assert (await store.get_plan(10))["price_toman"] == 70000
    assert (await admin(op="plan", plan=dict(plan, id=None, name="تازه")))[0] == 200
    await admin(op="set", key="sales_open", value=False)
    await process_update(callback("order:create:10", user_id=42, query_id="closed"), store, tg, settings)
    assert await store.latest_order(42) is None
    await admin(op="set", key="sales_open", value=True)
    await process_update(callback("order:create:10", user_id=42, query_id="open"), store, tg, settings)
    assert (await store.latest_order(42))["status"] == "awaiting_receipt"


@pytest.mark.asyncio
async def test_expenses_and_ticket_replies():
    server, store, tg, settings, admin = setup()
    assert (await admin(op="entry", kind="expense", amount="۵۰۰۰", title="دامنه"))[0] == 200
    entry = (await admin(op="overview"))[1]["entries"][0]
    assert entry["amount"] == 5000 and (await admin(op="void", id=entry["id"]))[0] == 200
    await store.db.prepare("INSERT INTO support_tickets(id,buyer_id) VALUES(?,?)").bind("C" * 16, 42).run()
    assert (await admin(op="reply", id="C" * 16, text="درست شد"))[0] == 200
    assert any(chat == 42 and "درست شد" in text for chat, text, _ in tg.messages)
    assert (await admin(op="close", id="C" * 16))[0] == 200
