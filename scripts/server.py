"""Run the bot, the Mini App and the periodic jobs on any always-on Linux or Windows host.

Settings come from environment variables; DATA_DIR keeps the database. The Mini App
listens on PORT (default 8080) and needs an HTTPS address in front of it (MINIAPP_URL).
"""
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .keepalive import fetch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from growth import run_growth  # noqa: E402
from maintenance import run_maintenance  # noqa: E402
from miniapp import handle_miniapp  # noqa: E402
from miniapp_page import HEADERS  # noqa: E402
from web_page import HEADERS as PANEL_HEADERS  # noqa: E402
from service import process_update, settings_from_env  # noqa: E402
from shop_api import UPLOAD_BODY_LIMIT  # noqa: E402
from connect_page import HEADERS as CONNECT_HEADERS  # noqa: E402
from store import Store  # noqa: E402
from telegram_api import TelegramAPI, TelegramAPIError  # noqa: E402

MAINTENANCE_SECONDS = 1800
BACKUP_SECONDS = 86400


class Statement:
    def __init__(self, connection, query, parameters=()):
        self.connection, self.query, self.parameters = connection, query, parameters

    def bind(self, *parameters):
        return Statement(self.connection, self.query, parameters)

    def execute(self):
        before = self.connection.total_changes
        cursor = self.connection.execute(self.query, self.parameters)
        rows = [dict(row) for row in cursor.fetchall()] if cursor.description else []
        return SimpleNamespace(results=rows, meta=SimpleNamespace(changes=self.connection.total_changes - before))

    async def run(self):
        return self.execute()

    async def first(self):
        rows = self.execute().results
        return rows[0] if rows else None


class Database:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("CREATE TABLE IF NOT EXISTS dev_migrations (name TEXT PRIMARY KEY)")
        done = {row[0] for row in self.connection.execute("SELECT name FROM dev_migrations")}
        for migration in sorted((ROOT / "migrations").glob("*.sql")):
            if migration.name not in done:
                self.connection.executescript(migration.read_text(encoding="utf-8"))
                self.connection.execute("INSERT INTO dev_migrations VALUES (?)", (migration.name,))

    def prepare(self, query):
        return Statement(self.connection, query)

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
    random_bytes = staticmethod(os.urandom)

    @staticmethod
    async def encrypt(key, nonce, aad, plaintext):
        return AESGCM(key).encrypt(nonce, plaintext, aad)

    @staticmethod
    async def decrypt(key, nonce, aad, ciphertext):
        return AESGCM(key).decrypt(nonce, ciphertext, aad)


def send_backup(token, chat_id, database):
    """Send a consistent copy of the database to the owner's private chat."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "backup.sqlite3"
        with closing(sqlite3.connect(copy)) as target:
            database.connection.backup(target)
        content = copy.read_bytes()
    boundary = uuid.uuid4().hex
    name = time.strftime("bot-backup-%Y%m%d.sqlite3")
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n').encode()
    request = Request(f"https://api.telegram.org/bot{token}/sendDocument",
                      data=head + content + f"\r\n--{boundary}--\r\n".encode(),
                      headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urlopen(request, timeout=60):
            pass
    except Exception:
        raise RuntimeError("backup upload failed") from None


async def serve_http(reader, writer, store, telegram, settings, token):
    try:
        head = (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 15)).decode("latin-1").split("\r\n")
        method, target, _ = head[0].split(" ", 2)
        headers = {k.lower(): v.strip() for k, _, v in (line.partition(":") for line in head[1:] if line)}
        length = int(headers.get("content-length") or 0)
        if not 0 <= length <= (UPLOAD_BODY_LIMIT if '/app/api/receipt' in head[0] else 16384):
            raise ValueError("body too large")
        body = await asyncio.wait_for(reader.readexactly(length), 15)
        path = urlsplit(target).path
        if path == "/health":
            result = 200, "application/json", '{"status":"ok"}'
        else:
            try:
                result = await handle_miniapp(method, path, headers.get("x-panel-session" if path.startswith("/panel") else "x-init-data"), body,
                                              store, telegram, settings, token)
            except Exception as error:
                print("mini app request failed:", type(error).__name__)
                result = 503, "application/json", '{"error":"unavailable"}'
        status, kind, text = result or (404, "text/plain", "Not Found")
        content = text if isinstance(text, bytes) else text.encode("utf-8")
        writer.write((f"HTTP/1.1 {status} X\r\nContent-Type: {kind}\r\nContent-Length: {len(content)}\r\n"
                      + "".join(f"{name}: {value}\r\n" for name, value in
                                (CONNECT_HEADERS if path == "/connect" else PANEL_HEADERS if path.startswith("/panel") else HEADERS).items()) +
                      "Connection: close\r\n\r\n").encode() + content)
        await writer.drain()
    except Exception:
        pass  # A broken or hostile connection only ends itself.
    finally:
        writer.close()


async def jobs(store, telegram, settings, token, data_dir):
    stamp = data_dir / "last-backup"
    while True:
        try:
            await run_growth(store, telegram, settings)
            await run_maintenance(store, telegram, settings)
            if not stamp.exists() or time.time() - stamp.stat().st_mtime >= BACKUP_SECONDS:
                await asyncio.sleep(0)
                send_backup(token, settings.admin_id, store.db)
                stamp.touch()
        except Exception as error:
            print("scheduled job failed:", type(error).__name__, error)
        await asyncio.sleep(MAINTENANCE_SECONDS)


async def poll(store, telegram, settings, offset_file):
    offset = int(offset_file.read_text()) if offset_file.exists() else None
    while True:
        arguments = {"timeout": 25, "limit": 20, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            arguments["offset"] = offset
        try:
            updates = (await telegram.call("getUpdates", arguments))["result"]
        except RuntimeError as error:
            if isinstance(error, TelegramAPIError) and error.status in (401, 409):
                raise
            await asyncio.sleep(4)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            try:
                await process_update(update, store, telegram, settings)
            except Exception as error:
                print("update failed:", type(error).__name__, error)
            offset_file.write_text(str(offset))


async def main():
    env = SimpleNamespace(**os.environ)
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    data_dir = Path(os.environ.get("DATA_DIR") or ROOT / ".private" / "server")
    telegram = TelegramAPI(token, fetch)
    bot = (await telegram.call("getMe", {}))["result"]
    if (await telegram.call("getWebhookInfo", {}))["result"]["url"]:
        raise SystemExit("This bot still has a webhook. Remove it before running the server.")
    env.BOT_USERNAME = bot["username"]
    settings = settings_from_env(env, NativeAESGCM(), fetch)
    store = Store(Database(data_dir / "bot.sqlite3"))
    server = await asyncio.start_server(
        lambda r, w: serve_http(r, w, store, telegram, settings, token),
        "0.0.0.0", int(os.environ.get("PORT") or 8080))
    print(f"@{bot['username']} is running.", flush=True)
    async with server:
        await asyncio.gather(poll(store, telegram, settings, data_dir / "offset"),
                             jobs(store, telegram, settings, token, data_dir))


if __name__ == "__main__":
    asyncio.run(main())
