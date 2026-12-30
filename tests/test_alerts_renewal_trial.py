import json
from dataclasses import replace

import pytest

from maintenance import run_maintenance
from pasarguard import GIB
from test_accounting_panel import FakePanelServer, buy, panel_context, press

ADMIN_ACTIONS = ("approve", "confirm")


class Server(FakePanelServer):
    deny = False

    async def fetch(self, url, **options):
        if options["method"] == "PUT":
            if self.deny:
                return self.reply(403, {})
            user = self.users[url.rsplit("/", 1)[1]]
            user.update(json.loads(options["body"]))
            return self.reply(200, user)
        return await super().fetch(url, **options)


async def delivered():
    server, store, tg, settings = panel_context()
    server.__class__ = Server
    settings.panel.fetch = server.fetch
    store.auto_provision = True
    order_id = await buy(store, tg, settings)
    user = next(iter(server.users.values()))
    user.update(status="active", data_limit=10 * GIB, expire="2999-01-01T00:00:00Z",
                used_traffic=0, lifetime_used_traffic=0)
    return server, store, tg, settings, order_id, user


def to_buyer(tg, start=0):
    return [text for chat, text, _ in tg.messages[start:] if chat == 42]


@pytest.mark.asyncio
async def test_low_volume_warns_once_per_period():
    server, store, tg, settings, order_id, user = await delivered()
    before = len(tg.messages)
    await run_maintenance(store, tg, settings)
    assert not to_buyer(tg, before)
    user["used_traffic"] = 9 * GIB
    await run_maintenance(store, tg, settings)
    await run_maintenance(store, tg, settings)
    assert len(to_buyer(tg, before)) == 1 and "90٪" in to_buyer(tg, before)[0]
    user.update(status="limited", used_traffic=10 * GIB)
    await run_maintenance(store, tg, settings)
    assert "قطع شده" in to_buyer(tg, before)[-1]


async def pay_renewal(store, tg, settings, order_id):
    await press(store, tg, settings, f"renew:create:{order_id}", "r", user=42)
    renewal = await store.open_renewal(order_id)
    await store.attach_renewal_receipt(42, 90, "receipt")
    for step in ADMIN_ACTIONS:
        await press(store, tg, settings, f"renew:admin:{step}:{renewal['id']}", "rn" + step)
    return renewal["id"]


@pytest.mark.asyncio
async def test_verified_renewal_extends_the_panel_once():
    server, store, tg, settings, order_id, user = await delivered()
    user.update(status="expired", expire="2020-01-01T00:00:00Z")
    renewal_id = await pay_renewal(store, tg, settings, order_id)
    assert user["data_limit"] == 20 * GIB and user["status"] == "active" and user["expire"] > "2020"
    assert (await store.get_renewal(renewal_id))["status"] == "completed"
    await press(store, tg, settings, f"renew:admin:auto:{renewal_id}", "again")
    assert user["data_limit"] == 20 * GIB


@pytest.mark.asyncio
async def test_refused_panel_update_stays_manual_and_can_retry():
    server, store, tg, settings, order_id, user = await delivered()
    server.deny = True
    renewal_id = await pay_renewal(store, tg, settings, order_id)
    assert (await store.get_renewal(renewal_id))["status"] == "payment_verified"
    server.deny = False
    await press(store, tg, settings, f"renew:admin:auto:{renewal_id}", "retry")
    assert user["data_limit"] == 20 * GIB
    assert (await store.get_renewal(renewal_id))["status"] == "completed"


@pytest.mark.asyncio
async def test_free_trial_is_given_once_and_failure_keeps_the_chance():
    from service import process_update
    server, store, tg, settings = panel_context()
    settings = replace(settings, trial_mb=200)
    async def share(owner, message_id, sender=42, phone="+989121234567"):
        await process_update({"message": {"message_id": message_id, "chat": {"id": sender, "type": "private"},
                              "from": {"id": sender}, "contact": {"user_id": owner, "phone_number": phone}}},
                             store, tg, settings)

    await press(store, tg, settings, "trial:get", "t0", user=42)
    await share(99, 1)
    assert not server.users
    server.down = True
    await share(42, 2)
    await press(store, tg, settings, "trial:get", "t1", user=42)
    server.down = False
    await press(store, tg, settings, "trial:get", "t2", user=42)
    assert server.users["test_42"]["data_limit"] == 200 * 1024 ** 2
    await press(store, tg, settings, "trial:get", "t3", user=42)
    assert len(server.users) == 1 and "فقط یک بار" in tg.messages[-1][1]
    await share(43, 3, sender=43)  # The same number on another account.
    assert len(server.users) == 1 and "فقط یک بار" in tg.messages[-1][1]
