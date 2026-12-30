import hmac
import json
import time
from dataclasses import replace
from hashlib import sha256
from urllib.parse import urlencode

import pytest

from miniapp import handle_miniapp, verify_init_data
from test_accounting_panel import ADMIN, buy, panel_context

TOKEN = "123:test-token"


def signed(user_id, token=TOKEN, age=0):
    fields = {"auth_date": str(int(time.time()) - age), "user": json.dumps({"id": user_id})}
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), sha256).hexdigest()
    return urlencode(fields)


def test_only_fresh_telegram_signatures_are_accepted():
    assert verify_init_data(signed(42), TOKEN) == 42
    assert verify_init_data(signed(42, "999:other"), TOKEN) is None
    assert verify_init_data(signed(42, age=90000), TOKEN) is None
    assert verify_init_data(signed(42).replace("42", "43"), TOKEN) is None
    assert verify_init_data(None, TOKEN) is None


@pytest.mark.asyncio
async def test_data_is_private_to_its_owner_and_finance_to_admins():
    server, store, tg, settings = panel_context()
    store.auto_provision = True
    await buy(store, tg, settings)

    async def load(user):
        status, _, text = await handle_miniapp("GET", "/app/api/data", signed(user), "", store, tg, settings, TOKEN)
        assert status == 200
        return json.loads(text)

    mine, other, admin = await load(42), await load(43), await load(ADMIN)
    assert len(mine["services"]) == 1 and mine["services"][0]["link"] and mine["finance"] is None
    assert mine["wallet"] == 0 and mine["referral"]["members"] == 0 and mine["waiting"] == []
    assert other["services"] == [] and admin["finance"]["income"] > 0
    assert (await handle_miniapp("GET", "/app/api/data", "", "", store, tg, settings, TOKEN))[0] == 401


@pytest.mark.asyncio
async def test_app_shows_own_invite_link_waiting_order_and_offers_the_trial_once():
    server, store, tg, settings = panel_context()
    settings = replace(settings, bot_username="ExampleBot", trial_mb=200)

    async def load():
        return json.loads((await handle_miniapp("GET", "/app/api/data", signed(42), "", store, tg, settings, TOKEN))[2])

    first = await load()
    assert first["trial"] is True and first["referral"]["link"] == "https://t.me/ExampleBot?start=r42"
    await store.claim_trial(42, "test_42")
    store.auto_provision = True
    await store.create_order("E" * 32, 42, 10, "waiting")
    second = await load()
    assert second["trial"] is False
    assert [row["status"] for row in second["waiting"]] == ["awaiting_receipt"]


@pytest.mark.asyncio
async def test_actions_continue_in_the_chat_and_reject_other_buttons():
    server, store, tg, settings = panel_context()

    async def act(body):
        return (await handle_miniapp("POST", "/app/api/action", signed(42), json.dumps(body), store, tg, settings, TOKEN))[0]

    assert await act({"action": "plan", "id": 10}) == 200 and tg.messages[-1][0] == 42
    assert await act({"action": "review", "id": 10}) == 400
    assert await act([1]) == 400
