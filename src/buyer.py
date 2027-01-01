"""Private buyer history and cancellation, never containing service credentials."""
from menu import connect_url
import trial_service
from menu import BACK_MENU, buyer_orders_menu, buyer_order_actions, button, fa, order_summary, copy_button
from order_names import order_ref,order_label
from html import escape
from inventory import client_uuid_from_link
from usage import bar, usage_card


def valid_order(value):
    return isinstance(value, str) and len(value) == 32 and all(c in '0123456789ABCDEF' for c in value)


def valid_page(value):
    return value.isascii() and value.isdecimal() and len(value) <= 6 and int(value) <= 100000


async def _standing(store, orders):
    """A card per delivered service from the last panel reading, so the list needs no live calls."""
    from maintenance import days_left  # maintenance imports this module indirectly.
    ids = [row['id'] for row in orders if row.get('status') == 'delivered']
    if not ids:
        return ''
    found = await store.db.prepare(
        'SELECT order_id,status,expire,limit_bytes,current_bytes FROM panel_clients '
        f"WHERE status IS NOT NULL AND order_id IN ({','.join('?' * len(ids))})").bind(*ids).run()
    states = {row['order_id']: row for row in found.results}
    cards = []
    for row in orders:
        state = states.get(row['id'])
        if not state:
            continue
        if state['status'] in ('limited', 'expired'):
            line = '🔴 ' + ('حجم تمام شده' if state['status'] == 'limited' else 'زمان تمام شده') + '؛ تمدید کنید'
        elif state['status'] == 'on_hold':
            line = '🕓 منتظر اولین اتصال'
        else:
            parts = []
            if state['limit_bytes']:
                left = max(0, state['limit_bytes'] - state['current_bytes'])
                parts.append(f"{bar(left / state['limit_bytes'], 8)} {fa(left / 1024 ** 3, ',.1f')} گیگ")
            else:
                parts.append('♾️ نامحدود')
            days = days_left(state['expire'])
            if days is not None and days >= 0:
                parts.append('کمتر از ۱ روز' if days < 1 else f'{fa(int(days))} روز')
            line = ' · '.join(parts)
        cards.append(f'<b>{escape(order_label(row))}</b>\n{line}')
    return ('\n\n<blockquote>' + '\n\n'.join(cards) + '</blockquote>') if cards else ''


async def show_orders(user_id, page, store, telegram):
    orders = await store.buyer_orders(user_id, page)
    text, markup = buyer_orders_menu(orders, page, await trial_service.find(store, user_id) if page == 0 else None)
    text += await _standing(store, orders[:5])
    await telegram.send_message(user_id, text, markup)


async def show_order(user_id, order_id, store, telegram, settings=None):
    order = await store.find_order(order_id,user_id)
    if order is None or order['buyer_id'] != user_id:
        await telegram.send_message(user_id, 'سفارش در دسترس نیست.', BACK_MENU)
        return
    if order['status']=='delivered':
        live=await usage_card(order,store,settings)
        text=(f'💎 <b>سرویس {escape(order_label(order))}</b> · <code>{order_ref(order)}</code>\n\n'
              + ('آمار مصرف الان در دسترس نیست؛ کمی بعد دوباره امتحان کنید.' if settings is not None and settings.panel is not None else
                 'حجم باقی‌مانده و زمان سرویس را در برنامهٔ اتصال ببینید؛ اینجا در دسترس نیست.'))
        if live:
            text=live
        renewal=await store.latest_renewal(order['id'])
        if renewal:
            label={'awaiting_receipt':'منتظر عکس رسید','pending_review':'رسید در حال بررسی',
                   'payment_verified':'پرداخت تأیید شد؛ مدیر تمدید را انجام می‌دهد',
                   'completed':'انجام شد','rejected':'رسید رد شد'}[renewal['status']]
            text+=f'\n🔄 آخرین تمدید: <b>{label}</b>'
        markup=buyer_order_actions(order)
        if settings is not None and settings.panel is not None:
            markup['inline_keyboard'].insert(1,[button('📊 به‌روزرسانی مصرف',f'ord:{order["id"]}')])
        if renewal and renewal['status'] in ('awaiting_receipt','pending_review'):
            markup['inline_keyboard'].insert(0,[button('ارسال رسید',f'renew:receipt:{renewal["id"]}','success')])
        await telegram.send_message(user_id,text,markup)
    else:
        await telegram.send_message(user_id,order_summary(order),buyer_order_actions(order))


async def show_config(user_id,order_id,store,telegram,settings):
    order=await store.get_order(order_id) if valid_order(order_id) else None
    if not order or order['buyer_id']!=user_id or order['status']!='delivered':
        await telegram.send_message(user_id,'لینک این سرویس در دسترس نیست.',BACK_MENU)
        return
    item=await store.delivered_item(order['id'],user_id)
    if item is None or settings is None or settings.vault is None:
        await telegram.send_message(user_id,'لینک این سرویس در بات ذخیره نشده است؛ به پشتیبانی پیام دهید.',BACK_MENU)
        return
    try:
        link=await settings.vault.open(item)
    except Exception:
        await telegram.send_message(user_id,'لینک الان باز نشد؛ کمی بعد دوباره امتحان کنید یا به پشتیبانی پیام دهید.',BACK_MENU)
        return
    client_id=client_uuid_from_link(link)
    identity=f'شناسه کلاینت (UUID): <code>{client_id}</code>\n' if client_id else ''
    rows=[[dict(copy_button('📋 کپی لینک',link),style='success')]] if len(link)<=256 else []
    connect=connect_url(settings.miniapp_url,link)
    if connect:
        rows.insert(0,[{'text':'⚡ اتصال با یک لمس','url':connect}])
    rows.append([button('📖 راهنمای اتصال','menu:help'),button('↩️ سرویس',f'ord:{order["id"]}')])
    await telegram.send_message(user_id,f'🔗 <b>لینک اتصال {escape(order_label(order))}</b>\n{identity}\n<code>{escape(link)}</code>\n\n'
                                'این لینک مخصوص شماست؛ آن را به دیگران ندهید.',{'inline_keyboard':rows})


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
        await telegram.send_message(user_id, f'✖️ <b>لغو سفارش</b>\n\nسفارش <b>{escape(order_label(order))}</b> · <code>{order_ref(order)}</code> لغو شود؟ اگر پول را واریز کرده‌اید، لغو نکنید و عکس رسید را بفرستید.',
                                    {'inline_keyboard': [[button('بله، لغو شود', f'cancel:yes:{order_id}', 'danger'),
                                                          button('↩️ نه، برگرد', f'ord:{order_id}')]]})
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
        await show_order(callback.user_id, data[4:], store, telegram, settings)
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
