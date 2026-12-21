"""Transport-independent client for the Telegram Bot API."""

import json
import re

from inventory import MAX_FILE_BYTES


class TelegramAPIError(RuntimeError):
    def __init__(self, status):
        super().__init__("Telegram API call failed")
        self.status = status


class TelegramAPI:
    def __init__(self, token: str, fetcher):
        self.token = token
        self.fetch = fetcher

    async def call(self, method: str, data: dict) -> dict:
        response = await self.fetch(
            f"https://api.telegram.org/bot{self.token}/{method}",
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps(data, ensure_ascii=False),
        )
        result = await response.json()
        if response.status == 400 and isinstance(result, dict):
            description = str(result.get("description", "")).lower()
            if method == "editMessageText" and "message is not modified" in description:
                return {"ok": True, "result": None}
            if method == "answerCallbackQuery" and ("query is too old" in description or "query id is invalid" in description):
                return {"ok": True, "result": None}
        if response.status != 200 or not isinstance(result, dict) or result.get("ok") is not True:
            raise TelegramAPIError(response.status)
        return result

    async def send_message(self, chat_id: int, text: str, reply_markup: dict | None) -> None:
        data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup is not None:
            data["reply_markup"] = reply_markup
        await self.call("sendMessage", data)

    async def send_photo(self, chat_id: int, file_id: str, caption: str, reply_markup: dict) -> None:
        await self.call("sendPhoto", {
            "chat_id": chat_id,
            "photo": file_id,
            "caption": caption,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
        })

    async def edit_message(self,chat_id,message_id,text,reply_markup):
        await self.call('editMessageText',{'chat_id':chat_id,'message_id':message_id,
            'text':text,'parse_mode':'HTML','reply_markup':reply_markup})

    async def answer_callback(self, query_id: str, text: str | None, show_alert: bool) -> None:
        data = {"callback_query_id": query_id, "show_alert": show_alert}
        if text is not None:
            data["text"] = text
        await self.call("answerCallbackQuery", data)

    async def delete_message(self, chat_id: int, message_id: int) -> None:
        await self.call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

    async def download_text_file(self, file_id: str) -> str:
        result = await self.call("getFile", {"file_id": file_id})
        item = result.get("result")
        path = item.get("file_path") if isinstance(item, dict) else None
        if (not isinstance(path, str) or not re.fullmatch(r"[A-Za-z0-9_./-]{1,512}", path)
                or path.startswith("/") or ".." in path.split("/")):
            raise ValueError("Invalid Telegram file path")
        response = await self.fetch(
            f"https://api.telegram.org/file/bot{self.token}/{path}",
            redirect="manual",
        )
        if response.status != 200:
            raise RuntimeError("Telegram file download failed")
        content = await response.bytes()
        if len(content) > MAX_FILE_BYTES:
            raise ValueError("Inventory file is too large")
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError("Inventory file must be UTF-8") from None
