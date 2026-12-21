import sqlite3
import asyncio
import secrets
from base64 import urlsafe_b64encode
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from vault import Vault


ROOT = Path(__file__).resolve().parents[1]


class Statement:
    def __init__(self, connection, query, args=()):
        self.connection = connection
        self.query = query
        self.args = args

    def bind(self, *args):
        return Statement(self.connection, self.query, args)

    async def run(self):
        before = self.connection.total_changes
        cursor = self.connection.execute(self.query, self.args)
        rows = [dict(row) for row in cursor.fetchall()] if cursor.description else []
        return SimpleNamespace(meta=SimpleNamespace(changes=self.connection.total_changes-before), results=rows)

    async def first(self):
        row = self.connection.execute(self.query, self.args).fetchone()
        return dict(row) if row is not None else None


class FakeD1:
    def __init__(self):
        self.connection = sqlite3.connect(":memory:", isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        for name in sorted(path.name for path in (ROOT / 'migrations').glob('*.sql')):
            self.connection.executescript((ROOT / "migrations" / name).read_text(encoding="utf-8"))

    def prepare(self, query):
        return Statement(self.connection, query)

    async def batch(self, statements):
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            results = [await statement.run() for statement in statements]
            self.connection.execute("COMMIT")
            return results
        except Exception:
            self.connection.execute("ROLLBACK")
            raise

    def count_orders(self):
        return self.connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0]


class FakeTelegram:
    def __init__(self):
        self.messages = []
        self.photos = []
        self.answers = []
        self.deleted = []
        self.files = {}
        self.edits = []

    async def send_message(self, chat_id, text, markup):
        await asyncio.sleep(0)
        self.messages.append((chat_id, text, markup))

    async def send_photo(self, chat_id, file_id, caption, markup):
        await asyncio.sleep(0)
        self.photos.append((chat_id, file_id, caption, markup))

    async def edit_message(self,chat_id,message_id,text,markup):
        self.edits.append((chat_id,message_id,text,markup))

    async def answer_callback(self, query_id, text, alert):
        self.answers.append((query_id, text, alert))

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))

    async def download_text_file(self, file_id):
        return self.files[file_id]


class FakeAESGCM:
    @staticmethod
    def random_bytes(length):
        return secrets.token_bytes(length)

    @staticmethod
    async def encrypt(key, nonce, aad, plaintext):
        return AESGCM(key).encrypt(nonce, plaintext, aad)

    @staticmethod
    async def decrypt(key, nonce, aad, ciphertext):
        return AESGCM(key).decrypt(nonce, ciphertext, aad)


def fake_vault():
    return Vault(urlsafe_b64encode(b"\x01" * 32).decode("ascii").rstrip("="), FakeAESGCM())


async def add_fake_stock(store, vault, plan_id, link="vless://unique@example.invalid"):
    item_id = uuid4().hex
    sealed = await vault.seal(link, item_id, plan_id)
    return await store.add_stock(plan_id, 999, [(item_id, sealed)])


def message(text=None, user_id=42, chat_type="private", message_id=10, photo=None, document=None):
    body = {
        "message_id": message_id,
        "chat": {"id": user_id, "type": chat_type},
        "from": {"id": user_id},
    }
    if text is not None:
        body["text"] = text
    if photo is not None:
        body["photo"] = [{"file_id": photo}]
    if document is not None:
        body["document"] = document
    return {"update_id": message_id, "message": body}


def callback(data, user_id=42, chat_type="private", query_id="query-1",message_id=None):
    return {
        "callback_query": {
            "id": query_id,
            "from": {"id": user_id},
            "message": {"chat": {"id": user_id, "type": chat_type},'message_id':message_id},
            "data": data,
        }
    }
