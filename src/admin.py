"""Numeric-admin private controls. Lists never contain credentials or receipts."""
from html import escape
from buyer import valid_order, valid_page
from menu import button, fa, fa_time, page_buttons, order_summary, review_actions, STATUS_TEXT, REMOVE_KEYBOARD
from support import show_ticket, valid_ticket
from ui_state import leave_input_mode
from order_names import order_ref,order_label

LABELS = {'review':'در انتظار بررسی','waiting':'در انتظار موجودی','issues':'نیازمند بررسی ارسال'}


async def admin_orders_page(user_id, category, page, store, telegram):
    orders = await store.admin_orders(category, page)
    text = f'🧾 <b>{LABELS[category]}</b>{f' · صفحهٔ {fa(page+1)}' if page else ''}\n\n' + (
        '\n\n'.join(order_summary(row)+f"\nخریدار: {row['buyer_id']}" for row in orders[:5])
        or 'موردی وجود ندارد.'
    )
    rows = [[button(f"{order_label(row)[:25]} · {order_ref(row)}", f"adm:order:{row['id']}:0")] for row in orders[:5]]
    rows += page_buttons(f'adm:list:{category}', page, len(orders)>5)
    rows += [[button('↩️ مدیریت', 'adm:home')]]
    await telegram.send_message(user_id, text, {'inline_keyboard': rows})


async def admin_tickets_page(user_id, page, store, telegram):
    tickets = await store.admin_tickets(page)
    text = f'💬 <b>تیکت‌های باز</b>' + (f' · صفحهٔ {fa(page+1)}' if page else '') + ('\n' if tickets else '\n\nتیکت بازی نیست.')
    rows = []
    for ticket in tickets[:5]:
        linked=await store.get_order(ticket['order_id']) if ticket['order_id'] else None
        related=escape(order_label(linked))+' · '+order_ref(linked) if linked else 'عمومی'
        text += (f"\nکاربر <code>{ticket['buyer_id']}</code> · {related}\nکد <code>{ticket['id']}</code>"
                 + (f" · ⚠️ ارسال نامعلوم: {fa(ticket['issues'])}" if ticket['issues'] else '') + '\n')
        rows.append([button(f"کاربر {ticket['buyer_id']} · {ticket['id'][:4]}", f"adm:ticket:{ticket['id']}:0")])
    rows += page_buttons('adm:tickets', page, len(tickets)>5)
    rows += [[button('↩️ مدیریت', 'adm:home')]]
    await telegram.send_message(user_id, text, {'inline_keyboard': rows})


async def admin_home(user_id, store, telegram, typed=False, owner=False):
    if typed:  # Reached by text, perhaps from an old bottom keyboard.
        await telegram.send_message(user_id, '🔐 مدیریت', REMOVE_KEYBOARD)
    counts = await store.admin_counts()

    def queue(label, key, data, style='primary'):  # Colour appears only where something is waiting.
        waiting = counts[key]
        return button(f'{label} · {fa(waiting)}' if waiting else label, data, style if waiting else None)

    rows = [[queue('🧾 بررسی پرداخت‌ها', 'review', 'adm:list:review:0')],
            [button('🔄 تمدیدها', 'renew:admin:list:0'), button('👛 شارژ کیف پول', 'wallet:admin:list:0')],
            [queue('💬 تیکت‌ها', 'tickets', 'adm:tickets:0'), button('📊 حساب‌کتاب', 'acc:home')],
            [queue('⏳ منتظر تحویل', 'waiting', 'adm:list:waiting:0', 'danger'),
             queue('⚠️ ارسال نامعلوم', 'issues', 'adm:list:issues:0', 'danger')],
            [button('📦 موجودی', 'stock:home'), button('📖 راهنمای مدیر', 'adm:guide')],
            [button('🤝 نمایندگان', 'rs:all')],
            [button('↩️ منوی اصلی', 'menu:home')]]
    if owner:
        rows.insert(-1, [button('🖥 پنل وب (فقط شما)', 'web:link')])
    text = '🔐 <b>مدیریت</b>\n\nبخش‌های رنگی کار منتظر بررسی دارند.'
    if counts['support_issues']:
        text += f"\n⚠️ پیام پشتیبانی نیازمند بررسی: {counts['support_issues']}"
    issues = await store.stock_alert_issues()
    if issues:
        text += '\nاعلان موجودی با نتیجهٔ نامعلوم برای پلن‌ها: '+', '.join(str(r['plan_id']) for r in issues)
    notification_issues = await store.admin_notification_issues(user_id)
    if notification_issues:
        text += f'\nاعلان‌های این مدیر با نتیجهٔ نامعلوم: {notification_issues}'
    await telegram.send_message(user_id,text,{'inline_keyboard':rows})


async def admin_order(user_id, order_id, page, store, telegram):
    order = await store.find_order(order_id)
    if not order:
        await telegram.send_message(user_id,'سفارش پیدا نشد.',None)
        return
    order_id=order['id']
    events = await store.order_history(order_id,page)
    text = order_summary(order) + f"\nخریدار: <code>{order['buyer_id']}</code>\n"
    for label,key in (('ثبت رسید','receipt_at'),('تصمیم مدیر','reviewed_at'),('تحویل','delivered_at'),('لغو','cancelled_at')):
        if order.get(key):
            text += f"{label}: {escape(fa_time(order[key]))}\n"
    if order.get('reviewed_by'):
        text += f"مدیر بررسی‌کننده: <code>{order['reviewed_by']}</code>\n"
    if order.get('delivered_by'):
        text += f"مدیر تحویل: <code>{order['delivered_by']}</code>\n"
    text += '\n<b>تاریخچهٔ وضعیت</b>\n'
    event_names={'created':'ثبت سفارش','cancelled':'لغو خریدار','migration_snapshot':'وضعیت هنگام مهاجرت','state_changed':'تغییر وضعیت'}
    fulfillment_names={'none':'بدون تخصیص','awaiting_inventory':'در انتظار موجودی','reserved':'رزرو لینک',
                       'needs_review':'بررسی ارسال','delivered':'تحویل موجودی','manual':'مسیر دستی','legacy_manual':'دستی قدیمی'}
    for event in events[:10]:
        text += (f"{escape(fa_time(event['created_at']))} · {event_names[event['event']]} · "
                 f"{STATUS_TEXT[event['status']]} / {fulfillment_names[event['fulfillment_status']]} · "
                 f"عامل: {event['actor_id'] if event['actor_id'] is not None else 'ثبت‌نشده'}\n")
    rows = page_buttons(f'adm:order:{order_id}',page,len(events)>10)
    if order['status']=='pending_review':
        rows += review_actions(order_id)['inline_keyboard']
    if order['status']=='approved' and order['fulfillment_status']=='awaiting_inventory':
        rows.append([button('🔁 تلاش دوباره برای تحویل',f"review:confirm:{order_id}",'success')])
        rows.append([button('افزودن لینک سرویس',f"stock:add:{order['plan_id']}")])
    rows += [[button('↩️ مدیریت','adm:home')]]
    await telegram.send_message(user_id,text,{'inline_keyboard':rows})


async def admin_callback(callback, store, telegram, settings):
    if not callback.data.startswith('adm:'):
        return False
    if not settings.is_admin(callback.user_id):
        await telegram.answer_callback(callback.query_id,'این بخش فقط برای مدیر است.',True)
        return True
    await telegram.answer_callback(callback.query_id,None,False)
    user_id, parts = callback.user_id, callback.data.split(':')
    if parts[1] in ('home', 'list', 'order', 'tickets', 'ticket', 'guide'):
        if not await store.claim_support_input('nav:c:'+callback.query_id+':'+callback.data):
            return True
        await leave_input_mode(user_id, store, telegram)
    if callback.data=='adm:home':
        await admin_home(user_id,store,telegram,owner=user_id==settings.admin_id)
    elif callback.data=='adm:guide':
        await telegram.send_message(user_id,
            '📖 <b>راهنمای مدیریت</b>\n\n'
            'تأیید نهایی پرداخت فقط پس از مشاهدهٔ واریز واقعی در بانک مجاز است؛ تصویر رسید کافی نیست.\n'
            'ارسال نامعلوم را با خریدار بررسی کنید؛ لینک رزرو را آزاد یا دوباره ارسال نکنید.\n'
            'برای موجودی از بخش موجودی، برای پاسخ و بستن تیکت از تیکت‌های باز استفاده کنید.\n'
            'پیش از افزودن هر لینک، مشتری جداگانه، حجم و Start After First Use را در پنل تنظیم کنید.\n'
            'جزئیات: /admin order شناسه یا /admin ticket شناسه\n'
            'راه نجات دستی: /deliver شناسه‌سفارش متن‌سرویس؛ فقط سفارش تأییدشده و هنوز تخصیص‌نیافته.',
            {'inline_keyboard': [[button('↩️ مدیریت', 'adm:home')]]})
    elif len(parts)==4 and parts[1]=='list' and parts[2] in LABELS and valid_page(parts[3]):
        page,category=int(parts[3]),parts[2]
        await admin_orders_page(user_id, category, page, store, telegram)
    elif len(parts)==4 and parts[1]=='order' and valid_page(parts[3]):
        await admin_order(user_id,parts[2],int(parts[3]),store,telegram)
    elif len(parts)==3 and parts[1]=='tickets' and valid_page(parts[2]):
        page=int(parts[2])
        await admin_tickets_page(user_id, page, store, telegram)
    elif len(parts)==4 and parts[1]=='ticket' and valid_page(parts[3]):
        await show_ticket(user_id,parts[2],int(parts[3]),store,telegram,admin=True)
    elif len(parts)==3 and parts[1] in ('reply','close') and valid_ticket(parts[2]):
        ticket=await store.get_ticket(parts[2])
        if not ticket or ticket['status']!='open':
            await telegram.send_message(user_id,'تیکت باز پیدا نشد.',None)
        elif parts[1]=='reply':
            if await store.claim_support_input('c:'+callback.query_id):
                await leave_input_mode(user_id,store,telegram)
                await store.set_interaction(user_id,'admin_reply',ticket['id'])
                linked=await store.get_order(ticket['order_id']) if ticket['order_id'] else None
                await telegram.send_message(user_id,f"پاسخ برای کاربر <code>{ticket['buyer_id']}</code>، تیکت <code>{ticket['id']}</code>، خرید <code>{order_ref(linked) if linked else 'عمومی'}</code> را بنویسید. /support cancel برای خروج.",None)
        else:
            closed=await store.close_ticket(ticket['id'],user_id)
            await telegram.send_message(user_id,'تیکت بسته شد.' if closed else 'ارسال نامعلوم یا در صف را ابتدا بررسی کنید؛ تیکت بسته نشد.',None)
    elif len(parts)==3 and parts[1] in ('reconcile','seen') and valid_ticket(parts[2]):
        row=await store.get_support_row(parts[2])
        if row and row['delivery_state'] in ('sending','needs_review'):
            if parts[1]=='reconcile':
                await telegram.send_message(user_id,f"آیا دریافت پیام <code>{row['id']}</code> برای تیکت <code>{row['ticket_id']}</code> را با گیرنده بررسی کرده‌اید؟ این گزینه پیام را دوباره نمی‌فرستد.",
                    {'inline_keyboard':[[button('دریافت را بررسی و تأیید کردم',f"adm:seen:{row['id']}",'success')]]})
            elif await store.reconcile_support(row['id'],user_id):
                await telegram.send_message(user_id,'نتیجهٔ بررسی دریافت ثبت شد؛ هیچ پیام دوباره فرستاده نشد.',None)
        else:
            await telegram.send_message(user_id,'پیام نامعلوم پیدا نشد.',None)
    else:
        await telegram.send_message(user_id,'گزینهٔ نامعتبر است.',None)
    return True


async def admin_command(message,store,telegram,settings):
    parts=(message.get('text') or '').split()
    if not parts or parts[0]!='/admin':
        return False
    user_id=message['from']['id']
    if not settings.is_admin(user_id):
        await telegram.send_message(user_id,'این بخش فقط برای مدیر مجاز است.',None)
        return True
    await leave_input_mode(user_id, store, telegram)
    if len(parts)==1:
        await admin_home(user_id,store,telegram,owner=user_id==settings.admin_id)
    elif len(parts)==3 and parts[1]=='order':
        await admin_order(user_id,parts[2],0,store,telegram)
    elif len(parts)==3 and parts[1]=='ticket':
        await show_ticket(user_id,parts[2],0,store,telegram,admin=True)
    else:
        await telegram.send_message(user_id,'دستورها: /admin، /admin order شناسه، /admin ticket شناسه',None)
    return True
