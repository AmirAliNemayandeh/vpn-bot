"""Explicit support input modes, ownership checks, and durable send claims."""
import secrets
from html import escape
from uuid import uuid4
from buyer import valid_order, valid_page
import intents
from menu import BACK_MENU, button, fa, fa_time, page_buttons
from admin_notify import notify_admins
from ui_state import leave_input_mode
from order_names import order_ref,order_label
from faq import FAQ

LIMIT = 10  # Buyer messages per ten minutes.
LIMIT_TEXT = '⏳ پیام‌های قبلی شما رسیده‌اند. برای پیام بعدی چند دقیقه صبر کنید.'


def valid_ticket(value):
    return isinstance(value, str) and len(value) == 16 and all(c in '0123456789ABCDEF' for c in value)


SUPPORT_MENU = {'inline_keyboard': [
    [button(FAQ['connect'][0], 'sup:faq:connect'), button(FAQ['slow'][0], 'sup:faq:slow')],
    [button(FAQ['paid'][0], 'sup:faq:paid')],
    [button('📦 دربارهٔ سفارش', 'mine:0'), button('🗂 گفتگوهای من', 'sup:list:0')],
    [button('↩️ منوی اصلی', 'menu:home')]]}
WRITE_MENU = {'inline_keyboard': [[button('✍️ نوشتن پیام', 'sup:new', 'primary')]] + SUPPORT_MENU['inline_keyboard']}


async def open_ticket(user_id, store):
    return await store.db.prepare(
        "SELECT * FROM support_tickets WHERE buyer_id=? AND status='open' ORDER BY created_at DESC,rowid DESC LIMIT 1"
    ).bind(user_id).first()


async def too_many(user_id, store):
    row = await store.db.prepare(
        "SELECT COUNT(*) AS n FROM support_messages WHERE sender_id=? AND direction='buyer' "
        "AND created_at>datetime('now','-10 minutes')"
    ).bind(user_id).first()
    return row['n'] >= LIMIT


async def support_home(user_id, store, telegram):
    """One tap to support: the next message simply reaches the admin."""
    await leave_input_mode(user_id, store, telegram)
    if await store.awaiting_receipts(user_id):
        # Their next photo is probably a payment receipt, so do not capture it unasked.
        await telegram.send_message(user_id, '🎧 <b>پشتیبانی</b>\n\nیکی از پاسخ‌های آماده را ببینید یا «نوشتن پیام» را بزنید.\n\n<blockquote>سفارشی منتظر رسید دارید؛ عکسی که الان بفرستید رسید پرداخت حساب می‌شود.</blockquote>', WRITE_MENU)
        return
    ticket = await open_ticket(user_id, store)
    if ticket:
        await store.set_interaction(user_id, 'support_followup', ticket['id'])
    else:
        await store.set_interaction(user_id, 'support_new', uuid4().hex[:16].upper())
    await telegram.send_message(user_id, '🎧 <b>پشتیبانی</b>\n\n✍️ سؤالتان را همین‌جا بنویسید یا عکس بفرستید؛ پاسخ در همین چت می‌آید.\n\n'
                               '👇 شاید جوابتان اینجا باشد:', SUPPORT_MENU)


async def begin_support(user_id, order_id, store, telegram):
    if order_id is not None:
        order = await store.find_order(order_id,user_id)
        if order is None or order['buyer_id'] != user_id:
            await telegram.send_message(user_id, 'سفارش در دسترس نیست.', SUPPORT_MENU)
            return
        order_id=order['id']
    await leave_input_mode(user_id,store,telegram)
    await store.set_interaction(user_id, 'support_new', uuid4().hex[:16].upper(), order_id)
    await telegram.send_message(user_id, '✍️ <b>پیامتان را بنویسید</b>\n\nمتن یا عکس با توضیح کوتاه بفرستید.\n\n'
                               '<blockquote>عکس این بخش برای پشتیبانی است، نه رسید پرداخت.</blockquote>',
                               {'inline_keyboard': [[button('↩️ منوی اصلی', 'menu:home')]]})


async def show_ticket(user_id, ticket_id, page, store, telegram, admin=False):
    ticket = await store.get_ticket(ticket_id) if valid_ticket(ticket_id) else None
    if ticket is None or (not admin and ticket['buyer_id'] != user_id):
        await telegram.send_message(user_id, 'تیکت در دسترس نیست.', BACK_MENU)
        return
    messages = await store.ticket_messages(ticket_id, page)
    linked=await store.get_order(ticket['order_id']) if ticket['order_id'] else None
    order_text=escape(order_label(linked))+' · '+order_ref(linked) if linked else 'عمومی'
    text = (f"💬 <b>گفتگوی پشتیبانی</b> · {'باز' if ticket['status']=='open' else 'بسته'}\n"
            + (f"کاربر: <code>{ticket['buyer_id']}</code>\n" if admin else '')
            + (f"دربارهٔ: {order_text}\n" if linked else '') + f"کد: <code>{ticket_id}</code>\n")
    for row in messages[:5]:
        state = {'queued':' · در صف','sending':' · ارسال نامعلوم','sent':'','needs_review':' · ارسال نامعلوم'}[row['delivery_state']]
        writer = 'مدیر' if row['direction']=='admin' else 'خریدار' if admin else 'شما'
        text += (f"\n<b>{writer}</b>" + (f" <code>{row['sender_id']}</code>" if admin else '') +
                 f" · {escape(fa_time(row['created_at']))}{state}\n<blockquote>{escape(row['body'][:600])}"
                 + ('\n[عکس]' if row['photo_file_id'] else '') + '</blockquote>\n')
    prefix = f"adm:ticket:{ticket_id}" if admin else f"sup:view:{ticket_id}"
    rows = page_buttons(prefix, page, len(messages)>5)
    if ticket['status'] == 'open':
        if admin:
            rows += [[button('✍️ پاسخ', f'adm:reply:{ticket_id}', 'primary'),
                      button('پایان گفتگو', f'adm:close:{ticket_id}', 'danger')]]
        else:
            rows += [[button('✍️ ادامهٔ گفتگو', f'sup:follow:{ticket_id}', 'primary')]]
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
        await support_home(user_id, store, telegram)
    elif len(parts)==3 and parts[1]=='faq' and parts[2] in FAQ:
        title, steps = FAQ[parts[2]]
        await telegram.send_message(user_id, f'<b>{title}</b>\n\n' + '\n'.join(f'• {step}' for step in steps),
            {'inline_keyboard': [[button('✍️ هنوز مشکل دارم', 'sup:new', 'success')],
                                 [button('↩️ پشتیبانی', 'menu:support')]]})
    elif data == 'sup:cancel':
        await store.clear_interaction(user_id)
        await telegram.send_message(user_id, 'نوشتن پیام لغو شد.', BACK_MENU)
    elif data == 'sup:new' or (len(parts)==3 and parts[:2]==['sup','order']):
        if await store.claim_support_input('c:'+callback.query_id):
            await begin_support(user_id, None if data=='sup:new' else parts[2], store, telegram)
    elif len(parts)==3 and parts[:2]==['sup','list'] and valid_page(parts[2]):
        page = int(parts[2])
        tickets = await store.buyer_tickets(user_id, page)
        rows = [[button(f"{'🟢' if t['status']=='open' else '⚪️'} {fa_time(t['created_at'])}", f"sup:view:{t['id']}:0")] for t in tickets[:5]]
        rows += page_buttons('sup:list', page, len(tickets)>5)
        rows += [[button('↩️ پشتیبانی', 'menu:support')]]
        await telegram.send_message(user_id, '🗂 <b>گفتگوهای من</b>' + (f' · صفحهٔ {fa(page+1)}' if page else '') + ('\n\n🟢 باز   ⚪️ بسته' if tickets else '\n\nهنوز گفتگویی ندارید.'), {'inline_keyboard': rows})
    elif len(parts)==4 and parts[:2]==['sup','view'] and valid_page(parts[3]):
        await show_ticket(user_id, parts[2], int(parts[3]), store, telegram)
    elif len(parts)==3 and parts[:2]==['sup','follow'] and valid_ticket(parts[2]):
        ticket = await store.get_ticket(parts[2])
        if ticket and ticket['buyer_id']==user_id and ticket['status']=='open':
            if await store.claim_support_input('c:'+callback.query_id):
                await leave_input_mode(user_id,store,telegram)
                await store.set_interaction(user_id, 'support_followup', ticket['id'])
                await telegram.send_message(user_id, '✍️ ادامهٔ پیامتان را بنویسید یا عکس بفرستید.',
                                            {'inline_keyboard': [[button('↩️ پشتیبانی', 'menu:support')]]})
        else:
            await telegram.send_message(user_id, 'این گفتگو بسته شده است. می‌توانید پیام تازه بنویسید.', WRITE_MENU)
    else:
        await telegram.send_message(user_id, 'گزینهٔ نامعتبر است.', SUPPORT_MENU)
    return True


async def send_support_row(row, store, telegram, settings):
    ticket = await store.get_ticket(row['ticket_id'])
    is_admin = row['direction']=='admin'
    recipient = ticket['buyer_id']
    linked=await store.get_order(ticket['order_id']) if ticket['order_id'] else None
    order_text=escape(order_label(linked))+' · '+order_ref(linked) if linked else 'عمومی'
    about = f"دربارهٔ: {order_text}\n" if linked else ''
    prefix = (f"💬 <b>پاسخ مدیر</b>\n{about}\n" if is_admin else
              f"💬 <b>پیام پشتیبانی</b>\nکاربر: <code>{ticket['buyer_id']}</code>\n{about}"
              f"کد: <code>{ticket['id']}</code>\n\n")
    markup = {'inline_keyboard': [[button('💬 دیدن گفتگو و پاسخ', f"{'sup:view' if is_admin else 'adm:ticket'}:{ticket['id']}:0")]]}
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
        if fresh['delivery_state'] == 'sent':
            text = 'پاسخ ارسال شد.' if is_admin else '✅ پیامتان رسید. پاسخ همین‌جا می‌آید؛ اگر چیز دیگری هست بنویسید.'
        else:
            text = 'رسیدن پیام قطعی نیست؛ مدیر بررسی می‌کند.'
        text += f"\nپیگیری: <code>{ticket['id']}</code>"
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
    if state['kind'] != 'admin_reply' and await too_many(user_id, store):
        await telegram.send_message(user_id, LIMIT_TEXT, BACK_MENU)
        return True
    row = await store.record_support(user_id, message_id, state, body, photo, uuid4().hex[:16].upper())
    if row:
        await send_support_row(row, store, telegram, settings)
    else:
        await telegram.send_message(user_id, 'پیام ثبت نشد؛ تیکت بسته یا ارسال قبلی نیازمند بررسی است.', BACK_MENU)
    return True


async def unmatched_text(message, store, telegram, settings):
    """Text nothing else expected: continue the open conversation, or point to the menu.

    Photos are never taken here, so a payment receipt cannot end up in support.
    """
    user_id = message['from']['id']
    text = message.get('text')
    if not isinstance(text, str) or not text.strip() or text.startswith('/') or settings.is_admin(user_id):
        return False
    ticket = await open_ticket(user_id, store)
    if ticket:
        await store.set_interaction(user_id, 'support_followup', ticket['id'])
        return await support_message(message, store, telegram, settings)
    trial = settings.trial_enabled and not await store.has_trial(user_id)
    if await intents.answer(user_id, text, telegram, trial):
        return True
    await telegram.send_message(user_id, 'این پیام برای کاری لازم نبود. اگر سؤال یا مشکلی دارید، پشتیبانی را بزنید.',
        {'inline_keyboard': [[button('🎧 پشتیبانی', 'menu:support', 'primary'), button('🏠 منوی اصلی', 'menu:home')]]})
    return True


async def app_thread(user_id, store):
    ticket = await open_ticket(user_id, store)
    if not ticket:
        return {'messages': []}
    result = await store.db.prepare(
        'SELECT direction,body,photo_file_id IS NOT NULL AS photo,created_at FROM support_messages '
        'WHERE ticket_id=? ORDER BY created_at,rowid LIMIT 100'
    ).bind(ticket['id']).run()
    return {'messages': [{'direction': r['direction'], 'body': r['body'], 'photo': r['photo'],
                          'created_at': r['created_at']} for r in result.results]}


async def app_send(user_id, text, store, telegram, settings):
    """A message typed in the Mini App; False when the sender is writing too fast."""
    text = str(text).strip()
    if not 0 < len(text) <= 3000:
        raise ValueError('invalid message')
    if await too_many(user_id, store):
        return False
    ticket = await open_ticket(user_id, store)
    await leave_input_mode(user_id, store, telegram)
    await store.set_interaction(user_id, 'support_followup' if ticket else 'support_new',
                                ticket['id'] if ticket else uuid4().hex[:16].upper())
    state = await store.get_interaction(user_id)
    # Negative ids cannot collide with the ids of real chat messages.
    row = await store.record_support(user_id, -secrets.randbits(48) - 1, state, text, None, uuid4().hex[:16].upper())
    await store.clear_interaction(user_id)
    if not row:
        raise ValueError('not recorded')
    # The app shows the message itself, so no chat acknowledgement is needed.
    if await store.claim_support_send(row['id'], ack=True):
        await store.finish_support_send(row['id'], True, ack=True)
    await send_support_row(row, store, telegram, settings)
    return True
