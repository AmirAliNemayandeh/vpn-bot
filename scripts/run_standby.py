"""Run the existing bot privately from a D1 snapshot using Telegram long polling."""

import argparse
import asyncio
import getpass
import json
import os
import re
import secrets
import sqlite3
import sys
import warnings
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .recovery_bundle import DPAPI_FILE, ROOT, export_d1, read_dpapi_key

sys.path.insert(0, str(ROOT / "src"))
from bot import callback_query, private_message
from chat_ui import render_callback
from custom_plans import custom_plan_callback, custom_plan_message
from menu import BACK_PLANS, PLAN_CATEGORIES, plan_actions, plan_details
from service import numeric_suffix, process_update, settings_from_env, show_navigation
from store import Store
from telegram_api import TelegramAPI, TelegramAPIError
from ui_state import leave_input_mode


EXPECTED_BOT = "AF_VPNN_bot"
PRODUCTION = "https://telegram-vpn-bot-python.telegram-vpn-bot-python.workers.dev"
KNOWN_WEBHOOKS = {
    PRODUCTION + "/webhook",
    "https://47c7e192-telegram-vpn-bot-python.telegram-vpn-bot-python.workers.dev/webhook",
}
ALLOWED_UPDATES = ["message", "callback_query"]
DEFAULT_DB = ROOT / ".private" / "standby.sqlite3"
FRESH_DB = ROOT / ".private" / "standby-fresh.sqlite3"
STATUS_FILE = ROOT / ".private" / "standby-status.json"


class SetupError(RuntimeError):
    pass


def authorized_webhook(url, take_over):
    return not url or (take_over and url in KNOWN_WEBHOOKS)


class SQLiteStatement:
    def __init__(self, connection, query, parameters=()):
        self.connection = connection
        self.query = query
        self.parameters = parameters

    def bind(self, *parameters):
        return SQLiteStatement(self.connection, self.query, parameters)

    def execute(self):
        before = self.connection.total_changes
        cursor = self.connection.execute(self.query, self.parameters)
        rows = [dict(row) for row in cursor.fetchall()] if cursor.description else []
        return SimpleNamespace(
            results=rows,
            meta=SimpleNamespace(changes=self.connection.total_changes - before),
        )

    async def run(self):
        return self.execute()

    async def first(self):
        rows = self.execute().results
        return rows[0] if rows else None


class SQLiteStoreAdapter:
    def __init__(self, connection):
        self.connection = connection
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")

    def prepare(self, query):
        return SQLiteStatement(self.connection, query)

    async def batch(self, statements):
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            results = [statement.execute() for statement in statements]
            self.connection.execute("COMMIT")
        except BaseException:
            self.connection.execute("ROLLBACK")
            raise
        return results


class NativeAESGCM:
    random_bytes = staticmethod(secrets.token_bytes)

    @staticmethod
    async def encrypt(key, nonce, aad, plaintext):
        return AESGCM(key).encrypt(nonce, plaintext, aad)

    @staticmethod
    async def decrypt(key, nonce, aad, ciphertext):
        return AESGCM(key).decrypt(nonce, ciphertext, aad)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class HTTPResponse:
    def __init__(self, status, content):
        self.status = status
        self.content = content

    async def json(self):
        try:
            return json.loads(self.content)
        except (UnicodeError, ValueError):
            raise TelegramAPIError(self.status) from None

    async def bytes(self):
        return self.content


def fetch_sync(url, *, method="GET", headers=None, body=None, redirect="manual"):
    data = body.encode("utf-8") if body is not None else None
    request = Request(url, method=method, headers=headers or {}, data=data)
    try:
        with build_opener(NoRedirect()).open(request, timeout=40) as response:
            return HTTPResponse(response.status, response.read(2_000_001))
    except HTTPError as error:
        with error:
            return HTTPResponse(error.code, error.read(65_536))
    except (OSError, URLError):
        raise RuntimeError("Telegram network request failed") from None


async def fetch(url, **options):
    return await asyncio.to_thread(fetch_sync, url, **options)


def inventory_key():
    if os.environ.get("INVENTORY_MASTER_KEY"):
        return os.environ["INVENTORY_MASTER_KEY"]
    if sys.platform == "win32" and DPAPI_FILE.is_file():
        return read_dpapi_key(DPAPI_FILE.read_text(encoding="ascii"))
    return getpass.getpass("Existing inventory encryption key: ").strip()


def credentials():
    warnings.filterwarnings("error", category=getpass.GetPassWarning)
    env = SimpleNamespace(BOT_USERNAME=EXPECTED_BOT, INVENTORY_MASTER_KEY=inventory_key())
    prompts = {
        "TELEGRAM_BOT_TOKEN": "BotFather token for @AF_VPNN_bot: ",
        "ADMIN_ID": "Primary admin Telegram numeric ID: ",
        "ADMIN_IDS": "Additional admin IDs, comma separated (optional): ",
        "CARD_NUMBER": "Current payment card number: ",
        "CARD_HOLDER": "Current payment cardholder name: ",
    }
    for key, prompt in prompts.items():
        setattr(env, key, (os.environ.get(key) if key in os.environ else getpass.getpass(prompt)).strip())
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", env.TELEGRAM_BOT_TOKEN):
        raise ValueError("Invalid Telegram bot token format")
    return env


def check_snapshot(connection):
    result = connection.execute(
        "SELECT id,price_toman,duration_days FROM plans WHERE active=1 AND category='unlimited' AND id=102"
    ).fetchone()
    if not result or tuple(result) != (102, 450000, 30):
        raise RuntimeError("The snapshot does not contain the new catalog")
    if connection.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("The snapshot failed referential integrity checks")
    for table in ("wallet_accounts", "orders", "inventory_items", "custom_plan_inputs",
                  "purchase_inputs", "payment_receipt_history", "renewals"):
        connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()


def restore_snapshot(sql, destination):
    destination.parent.mkdir(exist_ok=True, parents=True)
    with destination.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(destination, autocommit=True)) as db:
            db.executescript(sql.decode("utf-8-sig"))
            check_snapshot(db)
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("The snapshot failed SQLite integrity checks")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def create_fresh_catalog(destination):
    migrations = sorted((ROOT / "migrations").glob("*.sql"))
    sql = "\n".join(path.read_text(encoding="utf-8-sig") for path in migrations)
    restore_snapshot(sql.encode("utf-8"), destination)


def state(name, **details):
    STATUS_FILE.parent.mkdir(exist_ok=True)
    temporary = STATUS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps({"state": name, **details}), encoding="utf-8")
    temporary.replace(STATUS_FILE)


async def catalog_update(update, store, telegram, _settings):
    callback = callback_query(update)
    if callback:
        if not callback.is_private or not callback.data:
            await telegram.answer_callback(callback.query_id, "در چت خصوصی بات باز کنید.", True)
            return
        if await custom_plan_callback(callback, store, telegram, allow_checkout=False):
            return
        target = callback.data.removeprefix("menu:")
        if target in {"plans", "home", *PLAN_CATEGORIES}:
            await telegram.answer_callback(callback.query_id, None, False)
            await leave_input_mode(callback.user_id, store, telegram)
            await show_navigation(callback.user_id, target if target in PLAN_CATEGORIES else "buy",
                                  store, telegram, None, source_callback=callback)
        elif callback.data.startswith("plan:"):
            await telegram.answer_callback(callback.query_id, None, False)
            plan = await store.get_plan(numeric_suffix(callback.data, "plan:"))
            if not plan or plan["category"] not in PLAN_CATEGORIES:
                await render_callback(callback, "پلن در دسترس نیست.", BACK_PLANS, telegram)
                return
            await render_callback(callback, plan_details(plan), plan_actions(plan["id"], False, plan["category"]),
                                  telegram)
        else:
            await telegram.answer_callback(callback.query_id, "ثبت سفارش فعلاً در دسترس نیست.", True)
        return
    message = private_message(update)
    if message:
        text = str(message.get("text", "")).split(maxsplit=1)
        if text and text[0] in ("/start", "/buy"):
            user_id = message["from"]["id"]
            await leave_input_mode(user_id, store, telegram)
            await show_navigation(user_id, "buy", store, telegram, None)
        else:
            await custom_plan_message(message, store, telegram)


async def catalog_update_with_backlog(update, store, telegram, settings):
    callback = callback_query(update)
    if (callback and callback.is_private) or private_message(update):
        await store.db.prepare(
            "INSERT OR IGNORE INTO standby_catalog_pending(update_id,payload) VALUES(?,?)"
        ).bind(update["update_id"], json.dumps(update, ensure_ascii=False)).run()
    await catalog_update(update, store, telegram, settings)


async def poll_update(telegram, store, settings, offset, timeout=25, handler=process_update):
    arguments = {"timeout": timeout, "limit": 1, "allowed_updates": ALLOWED_UPDATES}
    if offset is not None:
        arguments["offset"] = offset
    updates = (await telegram.call("getUpdates", arguments))["result"]
    if not updates:
        return offset
    update = updates[0]
    try:
        await handler(update, store, telegram, settings)
    except TelegramAPIError as error:
        if error.status not in (400, 403):
            raise
        print(f"Telegram declined a response to update {update['update_id']} (HTTP {error.status}).", flush=True)
    return update["update_id"] + 1


async def poll_forever(telegram, store, settings, source, handler=process_update):
    state("starting_poll", source=source)
    offset = None
    timeout = 0
    while True:
        try:
            offset = await poll_update(telegram, store, settings, offset, timeout, handler)
        except TelegramAPIError as error:
            if error.status in (401, 409):
                raise RuntimeError(f"Telegram stopped polling (HTTP {error.status})") from None
            state("retrying", status=error.status)
            await asyncio.sleep(4)
            continue
        except RuntimeError as error:
            if str(error) != "Telegram network request failed":
                raise
            state("retrying")
            await asyncio.sleep(4)
            continue
        state("polling", bot=EXPECTED_BOT, source=source)
        if timeout == 0:
            print(f"@{EXPECTED_BOT} is receiving updates. Keep this process running.", flush=True)
        timeout = 25


async def run_catalog(take_over):
    warnings.filterwarnings("error", category=getpass.GetPassWarning)
    state("waiting_for_catalog_token")
    print("Paste the bot token at the hidden prompt.", flush=True)
    token = getpass.getpass("Bot token: ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SetupError("Invalid Telegram bot token format")
    telegram = TelegramAPI(token, fetch)
    state("checking_bot_identity")
    bot = (await telegram.call("getMe", {}))["result"]
    if bot.get("username", "").casefold() != EXPECTED_BOT.casefold():
        raise SetupError("The token does not belong to @AF_VPNN_bot")
    webhook = (await telegram.call("getWebhookInfo", {}))["result"]
    url = webhook.get("url")
    if not authorized_webhook(url, take_over):
        raise SetupError("Telegram has a webhook that was not authorized for this switch")

    snapshot = DEFAULT_DB if url or DEFAULT_DB.exists() else FRESH_DB
    if not snapshot.exists():
        if url:
            state("copying_live_database")
            restore_snapshot(await asyncio.to_thread(export_d1), snapshot)
        else:
            create_fresh_catalog(snapshot)
    with closing(sqlite3.connect(snapshot, autocommit=True)) as db:
        check_snapshot(db)
        handler = catalog_update
        if snapshot == DEFAULT_DB:
            db.execute("CREATE TABLE IF NOT EXISTS standby_catalog_pending "
                       "(update_id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
            handler = catalog_update_with_backlog
        if url:
            state("switching_telegram_webhook")
            result = await telegram.call("deleteWebhook", {"drop_pending_updates": False})
            if result.get("result") is not True:
                raise SetupError("Telegram did not confirm the switch")
        await poll_forever(telegram, Store(SQLiteStoreAdapter(db)), None, "catalog_only", handler)


async def run(database, take_over, fresh_if_unregistered):
    state("waiting_for_configuration")
    config = credentials()
    settings = settings_from_env(config, NativeAESGCM())
    telegram = TelegramAPI(config.TELEGRAM_BOT_TOKEN, fetch)
    bot = (await telegram.call("getMe", {}))["result"]
    if bot.get("username", "").casefold() != EXPECTED_BOT.casefold():
        raise RuntimeError("The token belongs to a different bot")
    webhook = (await telegram.call("getWebhookInfo", {}))["result"]
    url = webhook.get("url")
    if not authorized_webhook(url, take_over):
        raise RuntimeError("Telegram has a webhook that was not authorized for this switch")

    source = "existing_snapshot"
    if not database.exists():
        if url:
            print("Copying the live catalog and orders through Wrangler...", flush=True)
            restore_snapshot(await asyncio.to_thread(export_d1), database)
        elif fresh_if_unregistered:
            database = FRESH_DB
            source = "fresh_catalog"
            if not database.exists():
                create_fresh_catalog(database)
        else:
            raise RuntimeError("The live webhook is absent and no local snapshot exists")
    with closing(sqlite3.connect(database, autocommit=True)) as db:
        check_snapshot(db)
        adapter = SQLiteStoreAdapter(db)
        sample = await adapter.prepare(
            "SELECT id,plan_id,fingerprint,nonce_b64,ciphertext_b64 FROM inventory_items LIMIT 1"
        ).first()
        if sample:
            await settings.vault.open(sample)
        if url:
            result = await telegram.call("deleteWebhook", {"drop_pending_updates": False})
            if result.get("result") is not True:
                raise RuntimeError("Telegram did not confirm the switch")
        await poll_forever(telegram, Store(adapter), settings, source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--take-over", action="store_true", help="Replace the original unavailable webhook")
    parser.add_argument("--fresh-if-unregistered", action="store_true",
                        help="Use a separate empty catalog when Telegram has no original webhook")
    parser.add_argument("--catalog-only", action="store_true", help="Show prices for an unregistered bot without payment")
    args = parser.parse_args()
    try:
        if args.catalog_only:
            asyncio.run(run_catalog(args.take_over))
        else:
            asyncio.run(run(args.db, args.take_over, args.fresh_if_unregistered))
    except KeyboardInterrupt:
        state("stopped")
        return 0
    except SetupError as error:
        state("failed", reason=str(error))
        print(str(error), flush=True)
        return 1
    except TelegramAPIError as error:
        state("failed", error="telegram_api", status=error.status)
        print(f"Telegram rejected setup (HTTP {error.status}).", flush=True)
        return 1
    except Exception as error:
        state("failed", error=type(error).__name__)
        print(f"Standby stopped ({type(error).__name__}).", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
