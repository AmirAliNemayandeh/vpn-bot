"""The delivery message: a QR picture, the service details, the link and a thank-you."""
import qr
from menu import connect_url, delivery_actions, delivery_text

CAPTION_LIMIT = 1024  # Telegram's limit for a photo caption.
THANKS = '\n\n💙 <b>ممنون از خریدتان</b>'


async def send_delivery(telegram, chat_id, order, link, miniapp_url=None):
    """Falls back to plain text, so a picture problem never blocks a delivery."""
    text = delivery_text(order, link) + THANKS
    markup = delivery_actions(order, link, connect_url(miniapp_url, link))
    send_photo = getattr(telegram, 'send_photo_bytes', None)
    try:
        picture = qr.png(link) if send_photo else None
    except ValueError:  # A link too long for a QR code.
        picture = None
    if picture is None:
        return await telegram.send_message(chat_id, text, markup)
    fits = len(text) <= CAPTION_LIMIT
    try:
        sent = await send_photo(chat_id, picture, text if fits else '🎉 <b>سرویس شما آماده است</b>\nکد زیر را اسکن کنید.',
                                markup if fits else None)
    except Exception as error:
        # Only a definite rejection is safe to replace; otherwise the picture may have arrived.
        if getattr(error, 'status', None) != 400:
            raise
        return await telegram.send_message(chat_id, text, markup)
    if not fits:
        return await telegram.send_message(chat_id, text, markup)
    return sent
