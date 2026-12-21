"""Private buyer history and cancellation, never containing service credentials."""
from menu import BACK_MENU, buyer_orders_menu, buyer_order_actions, button, order_summary
from order_names import order_ref,order_label
from html import escape
from inventory import client_uuid_from_link


def valid_order(value):
    return isinstance(value, str) and len(value) == 32 and all(c in '0123456789ABCDEF' for c in value)


def valid_page(value):
    return value.isascii() and value.isdecimal() and len(value) <= 6 and int(value) <= 100000


async def show_orders(user_id, page, store, telegram):
    text, markup = buyer_orders_menu(await store.buyer_orders(user_id, page), page)
    await telegram.send_message(user_id, text, markup)


async def show_order(user_id, order_id, store, telegram):
    order = await store.find_order(order_id,user_id)
    if order is None or order['buyer_id'] != user_id:
        await telegram.send_message(user_id, 'سفارش در دسترس نیست.', BACK_MENU)
        return
    if order['status']=='delivered':
        text=(f'💎 <b>اشتراک {escape(order_label(order))}</b>\n'
              f'شناسه پیگیری: <code>{order_ref(order)}</code>\n'
              'حجم باقی‌مانده: <b>فعلاً قابل خواندن نیست</b>\n'
              'زمان باقی‌مانده: <b>فعلاً قابل خواندن نیست</b>\n'
              'آخرین اتصال: <b>فعلاً قابل خواندن نیست</b>\n'
              'وضعیت سرویس: اطلاعات لحظه‌ای پس از اتصال امن پنل نمایش داده می‌شود.')
        renewal=await store.latest_renewal(order['id'])
        if renewal:
            label={'awaiting_receipt':'در انتظار رسید تمدید','pending_review':'رسید تمدید در انتظار بررسی',
                   'payment_verified':'پرداخت تأیید شده؛ تمدید دستی در انتظار مدیر',
                   'completed':'تمدید توسط مدیر ثبت شد','rejected':'رسید تمدید رد شد'}[renewal['status']]
            text+=f'\nتمدید اخیر: <b>{label}</b>'
        markup=buyer_order_actions(order)
        if renewal and renewal['status'] in ('awaiting_receipt','pending_review'):
            markup['inline_keyboard'].insert(0,[button('ارسال رسید',f'renew:receipt:{renewal["id"]}','success')])
        await telegram.send_message(user_id,text,markup)
    else:
        await telegram.send_message(user_id,order_summary(order),buyer_order_actions(order))


async def show_config(user_id,order_id,store,telegram,settings):
    order=await store.get_order(order_id) if valid_order(order_id) else None
    if not order or order['buyer_id']!=user_id or order['status']!='delivered':
        await telegram.send_message(user_id,'لینک این اشتراک در دسترس نیست.',BACK_MENU)
        return
    item=await store.delivered_item(order['id'],user_id)
    if item is None or settings is None or settings.vault is None:
        await telegram.send_message(user_id,'لینک این اشتراک در بات ذخیره نشده است؛ از پشتیبانی پیگیری کنید.',BACK_MENU)
        return
    try:
        link=await settings.vault.open(item)
    except Exception:
        await telegram.send_message(user_id,'خواندن لینک اکنون ممکن نیست؛ از پشتیبانی پیگیری کنید.',BACK_MENU)
        return
    client_id=client_uuid_from_link(link)
    identity=f'شناسه کلاینت (UUID): <code>{client_id}</code>\n' if client_id else ''
    await telegram.send_message(user_id,f'🔗 <b>لینک کانفیگ {escape(order_label(order))}</b>\n{identity}\n<code>{escape(link)}</code>',
                                {'inline_keyboard':[[button('↩️ اشتراک',f'ord:{order["id"]}')]]})


async def cancel(user_id, order_id, confirmed, store, telegram):
    order=await store.find_order(order_id,user_id)
    if order is None:
        await telegram.send_message(user_id, 'سفارش در دسترس نیست.', BACK_MENU)
        return
    order_id=order['id']
    if confirmed:
        ok = await store.cancel_order(order_id, user_id)
        await telegram.send_message(user_id, 'سفارش لغو شد؛ می‌توانید سفارش تازه ثبت کنید.' if ok else
                                    'لغو انجام نشد؛ فقط سفارش خودتان پیش از ارسال رسید قابل لغو است.', BACK_MENU)
    elif await store.prompt_cancel(order_id, user_id):
        await telegram.send_message(user_id, f'آیا خرید <b>{escape(order_label(order))}</b> · <code>{order_ref(order)}</code> را لغو می‌کنید؟',
                                    {'inline_keyboard': [[button('بله، لغو شود', f'cancel:yes:{order_id}', 'danger')],
                                                         [button('بازگشت', f'ord:{order_id}')]]})
    else:
        await telegram.send_message(user_id, 'لغو فقط پیش از ارسال رسید برای سفارش خودتان ممکن است.', BACK_MENU)


async def buyer_callback(callback, store, telegram, settings=None):
    data = callback.data
    if not (data == 'menu:mine' or data.startswith(('mine:', 'ord:', 'cancel:', 'cfg:'))):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    if data == 'menu:mine':
        await show_orders(callback.user_id, 0, store, telegram)
    elif data.startswith('mine:') and valid_page(data[5:]):
        await show_orders(callback.user_id, int(data[5:]), store, telegram)
    elif data.startswith('ord:'):
        await show_order(callback.user_id, data[4:], store, telegram)
    elif data.startswith('cfg:'):
        await show_config(callback.user_id,data[4:],store,telegram,settings)
    elif data.startswith(('cancel:ask:', 'cancel:yes:')):
        await cancel(callback.user_id, data[11:], data.startswith('cancel:yes:'), store, telegram)
    else:
        await telegram.send_message(callback.user_id, 'درخواست نامعتبر است.', BACK_MENU)
    return True


async def buyer_command(message, store, telegram):
    parts = (message.get('text') or '').split(maxsplit=1)
    if not parts or parts[0] not in ('/orders', '/order', '/cancel'):
        return False
    user_id = message['from']['id']
    if parts[0] == '/orders' and len(parts) == 1:
        await show_orders(user_id, 0, store, telegram)
    elif len(parts) == 2 and parts[0] == '/order':
        await show_order(user_id, parts[1], store, telegram)
    elif len(parts) == 2 and parts[0] == '/cancel':
        await cancel(user_id, parts[1], False, store, telegram)
    else:
        await telegram.send_message(user_id, 'دستورها: /orders، /order شناسه، /cancel شناسه', BACK_MENU)
    return True
