import sqlite3
from contextlib import closing

import pytest

from fakes import FakeTelegram, callback, message
from scripts.run_standby import SQLiteStoreAdapter, catalog_update, create_fresh_catalog, poll_update
from service import Settings
from store import Store


def test_standby_takeover_accepts_only_known_bot_webhooks():
    from scripts.run_standby import KNOWN_WEBHOOKS, authorized_webhook

    assert authorized_webhook("", False)
    for url in KNOWN_WEBHOOKS:
        assert authorized_webhook(url, True)
        assert not authorized_webhook(url, False)
        assert not authorized_webhook(url + "?redirect=1", True)
        assert not authorized_webhook(url.replace("https://", "http://"), True)
    assert not authorized_webhook("https://example.invalid/webhook", True)


@pytest.mark.asyncio
async def test_standby_reads_a_telegram_callback_and_shows_the_live_catalog(tmp_path):
    class PollingTelegram(FakeTelegram):
        async def call(self, method, params):
            assert method == "getUpdates" and params["offset"] == 10
            return {"result": [{"update_id": 10, **callback("menu:unlimited", message_id=50)}]}

    snapshot = tmp_path / "standby.sqlite3"
    create_fresh_catalog(snapshot)
    telegram = PollingTelegram()
    with closing(sqlite3.connect(snapshot, autocommit=True)) as connection:
        store = Store(SQLiteStoreAdapter(connection))
        next_offset = await poll_update(telegram, store, Settings(999, "0" * 16, "آزمایشی"), 10)

    assert next_offset == 11
    keyboard = telegram.edits[-1][3]["inline_keyboard"]
    plan = next(button for row in keyboard for button in row if button["callback_data"] == "plan:102")
    assert "450,000 تومان" in plan["text"]


@pytest.mark.asyncio
async def test_catalog_mode_shows_prices_without_accepting_checkout(tmp_path):
    snapshot = tmp_path / "catalog.sqlite3"
    create_fresh_catalog(snapshot)
    telegram = FakeTelegram()
    with closing(sqlite3.connect(snapshot, autocommit=True)) as connection:
        store = Store(SQLiteStoreAdapter(connection))
        await catalog_update(callback("menu:unlimited", message_id=50), store, telegram, None)
        assert "450,000 تومان" in str(telegram.edits[-1][3])
        await catalog_update(callback("order:create:102"), store, telegram, None)
        assert telegram.answers[-1][2] is True
        await catalog_update(callback("menu:custom", query_id="enter", message_id=50), store, telegram, None)
        await catalog_update(message("۵۰", message_id=51), store, telegram, None)
        quote_callback = telegram.edits[-1][3]["inline_keyboard"][1][0]["callback_data"]
        await catalog_update(callback(quote_callback, query_id="quote", message_id=50), store, telegram, None)
        quote = telegram.edits[-1]
        assert "400,000 تومان" in quote[2]
        assert "custom:card:" not in str(quote[3]) and "custom:wallet:" not in str(quote[3])
        assert connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0


@pytest.mark.asyncio
async def test_standby_batch_rolls_back_all_changes_on_failure():
    with closing(sqlite3.connect(":memory:", autocommit=True)) as connection:
        adapter = SQLiteStoreAdapter(connection)
        connection.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY)")
        insert = adapter.prepare("INSERT INTO sample(id) VALUES(?)").bind(1)
        with pytest.raises(sqlite3.IntegrityError):
            await adapter.batch([insert, insert])
        assert connection.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 0
