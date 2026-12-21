"""Explicit support input modes, ownership checks, and durable send claims."""
from html import escape
from uuid import uuid4
from buyer import valid_order, valid_page
from menu import BACK_MENU, button, page_buttons
from admin_notify import notify_admins
from ui_state import leave_input_mode
from order_names import order_ref,order_label


def valid_ticket(value):
    return isinstance(value, str) and len(value) == 16 and all(c in '0123456789ABCDEF' for c in value)


SUPPORT_MENU = {'inline_keyboard': [[button('✉️ سؤال عمومی', 'sup:new')],
    [button('پشتیبانی یک سفارش', 'mine:0')], [button('تیکت‌های من', 'sup:list:0')],
    [button('خروج از حالت پشتیبانی', 'sup:cancel')], [button('↩️ منو', 'menu:home')]]}


async def begin_support(user_id, order_id, store, telegram):
    if order_id is not None:
        order = await store.find_order(order_id,user_id)
        if order is None or order['buyer_id'] != user_id:
            await telegram.send_message(user_id, 'سفارش در دسترس نیست.', SUPPORT_MENU)
            return
        order_id=order['id']
    await leave_input_mode(user_id,store,telegram)
    await store.set_interaction(user_id, 'support_new', uuid4().hex[:16].upper(), order_id)
    await telegram.send_message(user_id, '✉️ حالت پشتیبانی فعال شد. یک پیام متنی (تا ۳۰۰۰ نویسه) یا عکس با توضیح کوتاه بفرستید. '
                               'عکس بعدی پشتیبانی است، نه رسید پرداخت. /support cancel برای خروج.', SUPPORT_MENU)


async def show_ticket(user_id, ticket_id, page, store, telegram, admin=False):
    ticket = await store.get_ticket(ticket_id) if valid_ticket(ticket_id) else None
    if ticket is None or (not admin and ticket['buyer_id'] != user_id):
        await telegram.send_message(user_id, 'تیکت در دسترس نیست.', BACK_MENU)
        return
    messages = await store.ticket_messages(ticket_id, page)
    linked=await store.get_order(ticket['order_id']) if ticket['order_id'] else None
    order_text=escape(order_label(linked))+' · '+order_ref(linked) if linked else 'عمومی'
    text = (f"✦ <b>تیکت {ticket_id}</b> · {'باز' if ticket['status']=='open' else 'بسته'}\n"
            f"کاربر: <code>{ticket['buyer_id']}</code>\nخرید: {order_text}\n")
    for row in messages[:5]:
        state = {'queued':'در صف','sending':'نیازمند بررسی ارسال','sent':'ارسال شد','needs_review':'نیازمند بررسی ارسال'}[row['delivery_state']]
        text += (f"\n{'مدیر' if row['direction']=='admin' else 'خریدار'} · {row['sender_id']} · "
                 f"{escape(str(row['created_at']))} UTC · {state}\n{escape(row['body'][:600])}"
                 + ('\n[عکس پشتیبانی]' if row['photo_file_id'] else '') + '\n')
    prefix = f"adm:ticket:{ticket_id}" if admin else f"sup:view:{ticket_id}"
    rows = page_buttons(prefix, page, len(messages)>5)
    if ticket['status'] == 'open':
        if admin:
            rows += [[button('پاسخ به تیکت', f'adm:reply:{ticket_id}')],
                     [button('بستن تیکت', f'adm:close:{ticket_id}', 'danger')]]
        else:
            rows += [[button('پیام تکمیلی', f'sup:follow:{ticket_id}')]]
    if admin:
        for row in messages[:5]:
            if row['delivery_state'] in ('sending','needs_review'):
                rows += [[button(f"بررسی دریافت {row['id'][:8]}", f"adm:reconcile:{row['id']}")]]
    rows += [[button('↩️ مدیریت' if admin else '↩️ پشتیبانی', 'adm:home' if admin else 'menu:support')]]
    await telegram.send_message(user_id, text, {'inline_keyboard': rows})


async def support_callback(callback, store, telegram):
    data, user_id = callback.data, callback.user_id
    if not (data == 'menu:support' or data.startswith('sup:')):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    parts = data.split(':')
    if data == 'menu:support':
        await telegram.send_message(user_id, '✦ <b>پشتیبانی</b>\nبرای سؤال عمومی یا سفارش مشخص تیکت ثبت کنید. '
                                   'پاسخ مدیر در همین چت می‌آید.', SUPPORT_MENU)
    elif data == 'sup:cancel':
        await store.clear_interaction(user_id)
        await telegram.send_message(user_id, 'حالت پشتیبانی لغو شد. عکس بعدی فقط در صورت سفارش منتظر رسید، رسید پرداخت است.', BACK_MENU)
    elif data == 'sup:new' or (len(parts)==3 and parts[:2]==['sup','order']):
        if await store.claim_support_input('c:'+callback.query_id):
            await begin_support(user_id, None if data=='sup:new' else parts[2], store, telegram)
    elif len(parts)==3 and parts[:2]==['sup','list'] and valid_page(parts[2]):
        page = int(parts[2])
        tickets = await store.buyer_tickets(user_id, page)
        rows = [[button(f"{t['id']} · {'باز' if t['status']=='open' else 'بسته'}", f"sup:view:{t['id']}:0")] for t in tickets[:5]]
        rows += page_buttons('sup:list', page, len(tickets)>5)
        rows += [[button('↩️ پشتیبانی', 'menu:support')]]
        await telegram.send_message(user_id, f'تیکت‌های من · صفحه {page+1}', {'inline_keyboard': rows})
    elif len(parts)==4 and parts[:2]==['sup','view'] and valid_page(parts[3]):
        await show_ticket(user_id, parts[2], int(parts[3]), store, telegram)
    elif len(parts)==3 and parts[:2]==['sup','follow'] and valid_ticket(parts[2]):
        ticket = await store.get_ticket(parts[2])
        if ticket and ticket['buyer_id']==user_id and ticket['status']=='open':
            if await store.claim_support_input('c:'+callback.query_id):
                await leave_input_mode(user_id,store,telegram)
                await store.set_interaction(user_id, 'support_followup', ticket['id'])
                await telegram.send_message(user_id, 'متن یا عکس تکمیلی را بفرستید. /support cancel برای خروج.', SUPPORT_MENU)
        else:
            await telegram.send_message(user_id, 'تیکت در دسترس نیست یا بسته شده.', SUPPORT_MENU)
    else:
        await telegram.send_message(user_id, 'گزینهٔ نامعتبر است.', SUPPORT_MENU)
    return True


async def send_support_row(row, store, telegram, settings):
    ticket = await store.get_ticket(row['ticket_id'])
    is_admin = row['direction']=='admin'
    recipient = ticket['buyer_id']
    linked=await store.get_order(ticket['order_id']) if ticket['order_id'] else None
    order_text=escape(order_label(linked))+' · '+order_ref(linked) if linked else 'عمومی'
    prefix = (f"✦ <b>{'پاسخ مدیر' if is_admin else 'پیام پشتیبانی'}</b>\n"
              f"پیگیری: <code>{ticket['id']}</code>\nکاربر: <code>{ticket['buyer_id']}</code>\n"
              f"خرید: {order_text}\n\n")
    markup = {'inline_keyboard': [[button('مشاهده تیکت', f"{'sup:view' if is_admin else 'adm:ticket'}:{ticket['id']}:0")]]}
    if await store.claim_support_send(row['id']):
        try:
            if not is_admin:
                success = await notify_admins('support:'+row['id'], store, telegram, settings,
                    prefix+escape(row['body']), markup, photo=row['photo_file_id'])
                if not success:
                    raise RuntimeError('Administrative notification needs review')
            elif row['photo_file_id']:
                await telegram.send_photo(recipient, row['photo_file_id'], prefix+escape(row['body']), markup)
            else:
                await telegram.send_message(recipient, prefix+escape(row['body']), markup)
        except Exception:
            await store.finish_support_send(row['id'], False)
        else:
            await store.finish_support_send(row['id'], True)
    # Separate durable acknowledgement means a webhook replay cannot acknowledge twice.
    if await store.claim_support_send(row['id'], ack=True):
        fresh = await store.support_source(row['sender_id'], row['source_message_id'])
        text = f"پیگیری: <code>{ticket['id']}</code>. "
        if fresh['delivery_state'] == 'sent':
            text += 'پاسخ ارسال شد.' if is_admin else 'پیام پشتیبانی ثبت شد؛ پاسخ مدیر در همین چت می‌آید.'
        else:
            text += 'ارسال نیازمند بررسی مدیر است؛ ارسال خودکار تکرار نمی‌شود.'
        try:
            await telegram.send_message(row['sender_id'], text, BACK_MENU)
        except Exception:
            await store.finish_support_send(row['id'], False, ack=True)
        else:
            await store.finish_support_send(row['id'], True, ack=True)


async def support_message(message, store, telegram, settings):
    user_id, message_id = message['from']['id'], message.get('message_id')
    if type(message_id) is not int or message_id<=0:
        return False
    replay = await store.support_source(user_id, message_id)
    if replay:
        await send_support_row(replay, store, telegram, settings)
        return True
    text = message.get('text') or ''
    parts = text.split(maxsplit=2)
    if parts and parts[0] in ('/support','/ticket','/reply'):
        if parts[0]=='/support':
            if len(parts)==2 and parts[1]=='cancel':
                await store.clear_interaction(user_id)
                await telegram.send_message(user_id, 'حالت پشتیبانی لغو شد.', BACK_MENU)
            elif len(parts)<=2:
                if await store.claim_support_input(f'm:{user_id}:{message_id}'):
                    await begin_support(user_id, parts[1] if len(parts)==2 else None, store, telegram)
            else:
                await telegram.send_message(user_id, 'ساختار: /support یا /support شناسه‌سفارش', SUPPORT_MENU)
            return True
        if parts[0]=='/ticket':
            await show_ticket(user_id, parts[1] if len(parts)==2 else '', 0, store, telegram)
            return True
        if not settings.is_admin(user_id):
            await telegram.send_message(user_id, 'این دستور فقط برای مدیر است.', BACK_MENU)
            return True
        if len(parts)!=3 or not valid_ticket(parts[1]):
            await telegram.send_message(user_id, 'ساختار: /reply شناسه‌تیکت متن‌پاسخ', BACK_MENU)
            return True
        ticket = await store.get_ticket(parts[1])
        if not ticket or ticket['status']!='open':
            await telegram.send_message(user_id, 'تیکت در دسترس نیست یا بسته شده.', BACK_MENU)
            return True
        await leave_input_mode(user_id,store,telegram)
        await store.set_interaction(user_id, 'admin_reply', parts[1])
        text = parts[2]
    if parts and parts[0] in ('/stock','/deliver','/admin'):
        return False
    state = await store.get_interaction(user_id)
    if not state:
        return False
    if state['kind']=='admin_reply' and not settings.is_admin(user_id):
        await store.clear_interaction(user_id)
        await telegram.send_message(user_id, 'این بخش فقط برای مدیر است.', BACK_MENU)
        return True
    # Commands don't become support body by accident.
    if text.startswith('/'):
        await telegram.send_message(user_id, 'ابتدا /support cancel را بفرستید یا پیام بدون دستور ارسال کنید.', SUPPORT_MENU)
        return True
    photos = message.get('photo')
    photo = photos[-1].get('file_id') if isinstance(photos,list) and photos and isinstance(photos[-1],dict) else None
    body = message.get('caption', '') if photo else text
    if not isinstance(body,str) or len(body)>(600 if photo else 3000) or (not photo and not body.strip()) or (photo and not isinstance(photo,str)):
        await telegram.send_message(user_id, 'متن یا عکس معتبر بفرستید؛ توضیح عکس حداکثر ۶۰۰ نویسه است.', SUPPORT_MENU)
        return True
    row = await store.record_support(user_id, message_id, state, body, photo, uuid4().hex[:16].upper())
    if row:
        await send_support_row(row, store, telegram, settings)
    else:
        await telegram.send_message(user_id, 'پیام ثبت نشد؛ تیکت بسته یا ارسال قبلی نیازمند بررسی است.', BACK_MENU)
    return True
