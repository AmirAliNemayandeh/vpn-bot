"""Edit navigational bot messages; retain new messages for receipts and decisions."""


async def render(chat_id, message_id, text, markup, telegram):
    if message_id is not None:
        try:
            await telegram.edit_message(chat_id,message_id,text,markup)
            return
        except Exception:
            # A deleted/old bot message cannot block navigation or order access.
            pass
    await telegram.send_message(chat_id,text,markup)


async def render_callback(callback,text,markup,telegram):
    await render(callback.chat_id,callback.message_id,text,markup,telegram)
