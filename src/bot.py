"""Runtime-independent validation of Telegram updates."""

from dataclasses import dataclass
from hmac import compare_digest
from typing import Any


@dataclass(frozen=True)
class Command:
    name: str
    chat_id: int
    user_id: int


@dataclass(frozen=True)
class Callback:
    query_id: str
    data: str | None
    chat_id: int | None
    user_id: int | None
    message_id: int | None = None

    @property
    def is_private(self) -> bool:
        return self.chat_id is not None and self.chat_id == self.user_id


def valid_webhook_secret(provided: str | None, expected: str | None) -> bool:
    return bool(provided and expected) and compare_digest(provided, expected)


def private_message(update: Any) -> dict | None:
    """Accept messages only from their own private chat."""
    if not isinstance(update, dict):
        raise ValueError("Update must be a JSON object")
    message = update.get("message")
    if message is None:
        return None
    if not isinstance(message, dict):
        raise ValueError("Message must be an object")
    chat = message.get("chat")
    sender = message.get("from")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    if not isinstance(sender, dict):
        return None
    chat_id = chat.get("id")
    user_id = sender.get("id")
    if (
        type(chat_id) is not int
        or type(user_id) is not int
        or chat_id <= 0
        or user_id <= 0
        or chat_id != user_id
    ):
        return None
    return message


def private_command(update: Any) -> Command | None:
    """Return a supported command from a private message, if there is one."""
    message = private_message(update)
    if message is None:
        return None
    value = message.get("text")
    if not isinstance(value, str):
        return None
    parts = value.split(maxsplit=1)
    if not parts or parts[0] not in ("/start", "/myid"):
        return None
    user_id = message["from"]["id"]
    return Command(parts[0], user_id, user_id)


def callback_query(update: Any) -> Callback | None:
    if not isinstance(update, dict):
        raise ValueError("Update must be a JSON object")
    query = update.get("callback_query")
    if query is None:
        return None
    if not isinstance(query, dict):
        raise ValueError("Callback query must be an object")
    query_id = query.get("id")
    if not isinstance(query_id, str) or not query_id:
        raise ValueError("Callback query id is required")
    message = query.get("message")
    chat = message.get("chat") if isinstance(message, dict) else None
    sender = query.get("from")
    user_id = sender.get("id") if isinstance(sender, dict) else None
    chat_id = chat.get("id") if isinstance(chat, dict) else None
    private = isinstance(chat, dict) and chat.get("type") == "private"
    data = query.get("data")
    return Callback(
        query_id=query_id,
        data=data if isinstance(data, str) and len(data.encode("utf-8")) <= 64 else None,
        chat_id=chat_id if private and type(chat_id) is int and chat_id > 0 else None,
        user_id=user_id if type(user_id) is int and user_id > 0 else None,
        message_id=message.get('message_id') if isinstance(message,dict) and type(message.get('message_id')) is int and message['message_id']>0 else None,
    )


def reply_text(command: Command) -> str:
    if command.name == "/start":
        return "🌌 <b>به ربات خوش آمدید</b>\n\nاز منوی زیر گزینهٔ دلخواهتان را انتخاب کنید."
    return f"🆔 شناسهٔ تلگرام شما: <code>{command.user_id}</code>"
