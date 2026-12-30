"""Run the real bot handlers locally, without Cloudflare.

    python -m scripts.dev          browser chat simulator, no Telegram account needed
    python -m scripts.dev --bot    long polling with your own TEST bot (token in .dev.vars)

Data lives in .private/dev.sqlite3. Delete that file to start over.
"""

import argparse
import asyncio
import json
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import count
from pathlib import Path
from types import SimpleNamespace

from .keepalive import fetch
from .run_standby import ALLOWED_UPDATES, EXPECTED_BOT, NativeAESGCM, SQLiteStoreAdapter

# run_standby has already put src/ on sys.path.
from maintenance import run_maintenance
from service import process_update, settings_from_env
from store import Store
from telegram_api import TelegramAPI, TelegramAPIError

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / ".private" / "dev.sqlite3"
ADMIN, CUSTOMER = 1000, 2000
SIMULATOR_ENV = {
    "ADMIN_ID": str(ADMIN),
    "CARD_NUMBER": "0000000000000000",
    "CARD_HOLDER": "نام آزمایشی",
    "INVENTORY_MASTER_KEY": "A" * 43,
    "BOT_USERNAME": "ExampleBot",
}


MAINTENANCE_SECONDS = 1800


def open_database(path=DATABASE):
    path.parent.mkdir(exist_ok=True)
    connection = sqlite3.connect(path, autocommit=True)
    existed = connection.execute("SELECT 1 FROM sqlite_master WHERE name='users'").fetchone()
    tracked = connection.execute("SELECT 1 FROM sqlite_master WHERE name='dev_migrations'").fetchone()
    connection.execute("CREATE TABLE IF NOT EXISTS dev_migrations(name TEXT PRIMARY KEY)")
    applied = {row[0] for row in connection.execute("SELECT name FROM dev_migrations")}
    for migration in sorted((ROOT / "migrations").glob("*.sql")):
        if migration.name in applied:
            continue
        # A database from before tracking already holds migrations 0001-0018.
        if not (existed and not tracked and migration.name < "0019"):
            connection.executescript(migration.read_text(encoding="utf-8-sig"))
        connection.execute("INSERT INTO dev_migrations VALUES(?)", (migration.name,))
    return connection


class SimulatorTelegram:
    """Keeps each chat in memory instead of calling Telegram."""

    def __init__(self):
        self.chats = {}
        self.toasts = []
        self.ids = count(time.time_ns() // 1_000_000)

    def add(self, chat_id, text, markup, side="bot", message_id=None):
        message_id = message_id or next(self.ids)
        buttons = (markup or {}).get("inline_keyboard", [])
        self.chats.setdefault(chat_id, []).append(
            {"id": message_id, "side": side, "text": text, "buttons": buttons})
        return message_id

    async def send_message(self, chat_id, text, markup):
        self.add(chat_id, text, markup)

    async def send_photo(self, chat_id, file_id, caption, markup):
        self.add(chat_id, "🖼 [تصویر رسید آزمایشی]\n" + caption, markup)

    async def edit_message(self, chat_id, message_id, text, markup):
        for item in self.chats.get(chat_id, []):
            if item["id"] == message_id:
                item.update(text=text, buttons=(markup or {}).get("inline_keyboard", []))
                return
        self.add(chat_id, text, markup)

    async def answer_callback(self, query_id, text, show_alert):
        if text:
            self.toasts.append(text)

    async def delete_message(self, chat_id, message_id):
        self.chats[chat_id] = [m for m in self.chats.get(chat_id, []) if m["id"] != message_id]

    async def download_text_file(self, file_id):
        raise ValueError("File upload is not simulated")


PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>شبیه‌ساز ربات</title>
<style>
body{margin:0;font-family:Tahoma,sans-serif;background:#0f1621;color:#eee}
main{max-width:520px;margin:auto;padding:12px 16px 90px}
button,input{font:inherit;border:0;border-radius:8px;padding:8px 12px;background:#22303f;color:#eee}
button{cursor:pointer}
.on{background:#2b7de9}
.msg{white-space:pre-wrap;overflow-wrap:anywhere;background:#1b2735;border-radius:12px;padding:10px;margin:8px 0 8px 48px}
.me{background:#2b5278;margin:8px 48px 8px 0}
.row{display:flex;gap:4px;margin-top:4px}.row button{flex:1;background:#2c4258}
form{position:fixed;bottom:0;left:0;right:0;display:flex;gap:6px;padding:10px 16px;background:#17212b}
textarea{flex:1;font:inherit;border:0;border-radius:8px;padding:8px;background:#22303f;color:#eee;resize:none}
</style>
<main><p><button id="u2000">👤 مشتری</button> <button id="u1000">🔐 ادمین</button></p><div id="log"></div></main>
<form id="f"><textarea id="t" rows="1" placeholder="پیام… (مثلاً /start)"></textarea>
<button>ارسال</button><button type="button" id="p">📷 رسید</button></form>
<script>
let user=2000;
const $=id=>document.getElementById(id);
function safe(html){
  const out=document.createDocumentFragment();
  (function walk(from,to){for(const n of from.childNodes){
    if(n.nodeType===3) to.append(n.textContent);
    else if(['B','I','CODE','BLOCKQUOTE'].includes(n.nodeName)){const e=document.createElement(n.nodeName);walk(n,e);to.append(e)}
    else walk(n,to)}})(new DOMParser().parseFromString(html,'text/html').body,out);
  return out;
}
async function call(body){
  const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user,...body})});
  if(!r.ok){alert('خطا: '+await r.text());return}
  const data=await r.json(), log=$('log'); log.textContent='';
  for(const m of data.messages){
    const box=document.createElement('div'); box.className='msg'+(m.side==='me'?' me':''); box.append(safe(m.text));
    for(const row of m.buttons){
      const line=document.createElement('div'); line.className='row';
      for(const b of row){const e=document.createElement('button');e.textContent=b.text;
        e.onclick=()=>b.copy_text?navigator.clipboard.writeText(b.copy_text.text):b.url?window.open(b.url):call({data:b.callback_data,message_id:m.id});line.append(e)}
      box.append(line)}
    log.append(box)}
  for(const id of [1000,2000]) $('u'+id).className=id===user?'on':'';
  if(data.toasts.length) alert(data.toasts.join('\\n'));
  scrollTo(0,document.body.scrollHeight);
}
for(const id of [1000,2000]) $('u'+id).onclick=()=>{user=id;call({})};
$('f').onsubmit=e=>{e.preventDefault();const text=$('t').value.trim();if(text){$('t').value='';call({text})}};
$('t').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('f').requestSubmit()}};
$('p').onclick=()=>call({photo:true});
call({});
</script></html>"""


def simulate(port):
    connection = open_database()
    store = Store(SQLiteStoreAdapter(connection))
    settings = settings_from_env(SimpleNamespace(**SIMULATOR_ENV), NativeAESGCM())
    telegram = SimulatorTelegram()

    def act(body):
        user = body["user"]
        if user not in (ADMIN, CUSTOMER):
            raise ValueError("Unknown user")
        message_id = next(telegram.ids)
        sender = {"id": user}
        chat = {"id": user, "type": "private"}
        if "data" in body:
            update = {"update_id": message_id, "callback_query": {
                "id": str(message_id), "from": sender, "data": body["data"],
                "message": {"chat": chat, "message_id": body.get("message_id")}}}
        elif "text" in body or "photo" in body:
            message = {"message_id": message_id, "from": sender, "chat": chat}
            if body.get("photo"):
                message["photo"] = [{"file_id": f"dev-receipt-{message_id}"}]
                shown = "🖼 [تصویر رسید آزمایشی]"
            else:
                message["text"] = body["text"]
                shown = body["text"].replace("&", "&amp;").replace("<", "&lt;")
            telegram.add(user, shown, None, "me", message_id)
            update = {"update_id": message_id, "message": message}
        else:
            return
        asyncio.run(process_update(update, store, telegram, settings))

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, content_type, content):
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def local(self):
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.local() or self.path != "/":
                return self.reply(404, "text/plain", b"Not Found")
            self.reply(200, "text/html", PAGE.encode())

        def do_POST(self):
            # JSON-only and Host-checked, so other web pages cannot drive the bot.
            if (not self.local() or self.path != "/api"
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(404, "text/plain", b"Not Found")
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                telegram.toasts.clear()
                act(body)
            except Exception as error:
                import traceback
                traceback.print_exc()
                return self.reply(500, "text/plain", f"{type(error).__name__}: {error}".encode())
            result = {"messages": telegram.chats.get(body["user"], []), "toasts": telegram.toasts}
            self.reply(200, "application/json", json.dumps(result, ensure_ascii=False).encode())

        def log_message(self, *args):
            pass

    print(f"Simulator: http://127.0.0.1:{port}  (Ctrl+C to stop)", flush=True)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


def read_dev_vars():
    path = ROOT / ".dev.vars"
    if not path.is_file():
        raise SystemExit("Copy .dev.vars.example to .dev.vars and fill in your TEST bot first.")
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator and not key.lstrip().startswith("#"):
            values[key.strip()] = value.strip().strip('"')
    return values


async def poll_test_bot(allow_production=False):
    env = SimpleNamespace(**read_dev_vars())
    telegram = TelegramAPI(env.TELEGRAM_BOT_TOKEN, fetch)
    bot = (await telegram.call("getMe", {}))["result"]
    if bot["username"].casefold() == EXPECTED_BOT.casefold() and not allow_production:
        raise SystemExit("That is the original production bot. Use your own test bot.")
    if (await telegram.call("getWebhookInfo", {}))["result"].get("url"):
        raise SystemExit("This bot has a webhook, so it may be live. Use a separate test bot.")
    env.BOT_USERNAME = bot["username"]
    settings = settings_from_env(env, NativeAESGCM(), fetch)
    # Kept apart from the simulator's fake users and orders.
    store = Store(SQLiteStoreAdapter(open_database(DATABASE.with_name("dev-bot.sqlite3"))))
    print(f"@{bot['username']} is receiving updates. Ctrl+C to stop.", flush=True)
    offset = None
    job, next_job = None, 0.0
    while True:
        # Usage warnings run beside polling so a slow panel never delays replies.
        if time.monotonic() >= next_job and (job is None or job.done()):
            next_job = time.monotonic() + MAINTENANCE_SECONDS
            job = asyncio.create_task(run_maintenance(store, telegram, settings))
        arguments = {"timeout": 25, "limit": 20, "allowed_updates": ALLOWED_UPDATES}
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
            # Telegram forgets an update once it is read, so keep a local copy.
            with DATABASE.with_name("dev-bot-updates.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(update, ensure_ascii=False) + "\n")
            try:
                await process_update(update, store, telegram, settings)
            except Exception:
                import traceback
                traceback.print_exc()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bot", action="store_true", help="Poll Telegram with your own test bot")
    parser.add_argument("--allow-production", action="store_true",
                        help="With --bot: serve the original bot from an EMPTY local database")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")
    try:
        if args.bot:
            asyncio.run(poll_test_bot(args.allow_production))
        else:
            simulate(args.port)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
