"""Transport-independent client for the Telegram Bot API."""

import json
import re
import secrets

from inventory import MAX_FILE_BYTES


class TelegramAPIError(RuntimeError):
    def __init__(self, status):
        super().__init__("Telegram API call failed")
        self.status = status


# Telegram's animated full-screen effects, chosen by how a private message starts.
EFFECTS = {
    "🌌": "5104841245755180586",  # fire: welcome
    "🎉": "5046509860389126442",  # confetti: config delivered
    "✅ شارژ": "5107584321108051014",  # thumbs up: wallet topped up
}


def _message_id(result):
    message = result.get("result")
    return message.get("message_id") if isinstance(message, dict) else None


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

    async def send_message(self, chat_id: int, text: str, reply_markup: dict | None) -> int | None:
        data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup is not None:
            data["reply_markup"] = reply_markup
        effect = next((value for start, value in EFFECTS.items() if text.startswith(start)), None)
        if effect:
            try:
                return _message_id(await self.call("sendMessage", dict(data, message_effect_id=effect)))
            except TelegramAPIError as error:
                if error.status != 400:  # Only a rejected effect is safe to resend.
                    raise
        return _message_id(await self.call("sendMessage", data))

    async def send_photo(self, chat_id: int, file_id: str, caption: str, reply_markup: dict) -> None:
        await self.call("sendPhoto", {
            "chat_id": chat_id,
            "photo": file_id,
            "caption": caption,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
        })

    async def send_photo_bytes(self, chat_id: int, content: bytes, caption: str,
                               reply_markup: dict | None, result: bool = False):
        """Upload a picture built or received in memory; returns its message id (or the whole message)."""
        boundary = "----photo" + secrets.token_hex(16)
        fields = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
        if reply_markup is not None:
            fields["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
        kind, suffix = ("png", "png") if content.startswith(b"\x89PNG") else ("jpeg", "jpg")
        body = "".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
                       for key, value in fields.items()).encode()
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="image.{suffix}"\r\n'
                 f'Content-Type: image/{kind}\r\n\r\n').encode() + content + f'\r\n--{boundary}--\r\n'.encode()
        try:
            from pyodide.ffi import to_js  # Workers need a JavaScript byte array.
            body = to_js(body)
        except ImportError:
            pass
        response = await self.fetch(f"https://api.telegram.org/bot{self.token}/sendPhoto", method="POST",
                                    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, body=body)
        data = await response.json()
        if response.status != 200 or not isinstance(data, dict) or data.get("ok") is not True:
            raise TelegramAPIError(response.status)
        return data["result"] if result else _message_id(data)

    async def send_document(self, chat_id: int, name: str, content: str, caption: str) -> None:
        """A text file built in memory; only UTF-8 text is supported."""
        boundary = "----doc" + secrets.token_hex(16)
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
                 for key, value in (("chat_id", chat_id), ("caption", caption))]
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
                     f'Content-Type: application/json\r\n\r\n{content}\r\n--{boundary}--\r\n')
        response = await self.fetch(f"https://api.telegram.org/bot{self.token}/sendDocument", method="POST",
                                    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                                    body="".join(parts))
        if response.status != 200:
            raise TelegramAPIError(response.status)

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

    async def _download(self, file_id: str) -> bytes:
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
        return await response.bytes()

    async def download_photo(self, file_id: str) -> bytes:
        content = await self._download(file_id)
        if len(content) > 2_000_000:
            raise ValueError("Photo is too large")
        return content

    async def download_text_file(self, file_id: str) -> str:
        content = await self._download(file_id)
        if len(content) > MAX_FILE_BYTES:
            raise ValueError("Inventory file is too large")
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError("Inventory file must be UTF-8") from None
