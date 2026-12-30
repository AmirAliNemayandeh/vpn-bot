"""One clean screen per private chat: the bot's reply is always the last message."""

# Never replaced: the customer's config and money confirmations.
KEEP = ('🎉', '✅ شارژ')


class ScreenTelegram:
    def __init__(self, telegram, store, chat_id, tapped=None):
        self.telegram, self.store, self.chat_id = telegram, store, chat_id
        self.tapped = tapped  # The message whose button was pressed.
        self.responded = False
        self._replaced = False

    def __getattr__(self, name):
        return getattr(self.telegram, name)

    async def edit_message(self, chat_id, message_id, text, markup):
        await self.telegram.edit_message(chat_id, message_id, text, markup)
        self.responded = self.responded or chat_id == self.chat_id

    async def _replace_tapped(self, text, markup):
        """Turn the tapped screen into the next one, so menus change in place without a flicker."""
        tapped, self.tapped = self.tapped, None
        if (tapped is None or self._replaced or text.startswith(KEEP) or 'inline_keyboard' not in (markup or {})
                or not await self.store.db.prepare('SELECT 1 AS found FROM chat_screens WHERE chat_id=? AND message_id=?')
                .bind(self.chat_id, tapped).first()):
            return None
        try:
            await self.telegram.edit_message(self.chat_id, tapped, text, markup)
        except Exception:
            return None  # A photo or an old message: send a new one instead.
        self.responded = True
        try:
            await self._track(tapped)
        except Exception:
            pass
        return tapped

    async def send_message(self, chat_id, text, markup):
        if chat_id == self.chat_id:
            edited = await self._replace_tapped(text, markup)
            if edited is not None:
                return edited
        message_id = await self.telegram.send_message(chat_id, text, markup)
        if chat_id != self.chat_id:
            return message_id
        self.responded = True
        if type(message_id) is int and not text.startswith(KEEP):
            try:
                await self._track(message_id)
            except Exception:
                pass  # Tidying must never turn a delivered message into a failure.
        return message_id

    async def _track(self, message_id):
        if not self._replaced:
            self._replaced = True
            old = (await self.store.db.prepare(
                'SELECT message_id FROM chat_screens WHERE chat_id=?').bind(self.chat_id).run())
            for row in _rows(old):
                if row['message_id'] == message_id:
                    continue
                try:
                    await self.telegram.delete_message(self.chat_id, row['message_id'])
                except Exception:
                    pass  # Already gone, or older than Telegram allows.
            await self.store.db.prepare('DELETE FROM chat_screens WHERE chat_id=?').bind(self.chat_id).run()
        await self.store.db.prepare(
            'INSERT OR IGNORE INTO chat_screens(chat_id,message_id) VALUES(?,?)').bind(self.chat_id, message_id).run()


def _rows(result):
    rows = getattr(result, 'results', result)
    if isinstance(rows, dict):
        rows = rows.get('results', [])
    return [row if isinstance(row, dict) else row.to_py() for row in rows]
