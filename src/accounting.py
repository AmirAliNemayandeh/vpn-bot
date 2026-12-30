"""Admin-only accounting screens: income, costs, profit split and settlements."""
from html import escape

from buyer import valid_order, valid_page
from menu import button, fa, fa_time, page_buttons, toman as money
from ui_state import leave_input_mode

SYNC_LIMIT = 40  # Keeps one Worker request under its subrequest limit.
KINDS = {'expense': 'هزینه', 'settlement': 'تسویه با شریک'}
BACK = {'inline_keyboard': [[button('↩️ حساب‌کتاب', 'acc:home')]]}


def parse_entry(value):
    """'250,000 خرید سرور' -> (250000, 'خرید سرور')."""
    if not isinstance(value, str):
        return None
    value = value.strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789'))
    parts = value.split(maxsplit=1)
    if not parts:
        return None
    number = parts[0].replace(',', '').replace('٬', '')
    if not number.isascii() or not number.isdecimal() or not 0 < int(number) <= 10_000_000_000:
        return None
    title = parts[1].strip() if len(parts) == 2 else ''
    return int(number), title[:200]


async def show_accounting(user_id, store, telegram, settings):
    r = await store.accounting_report(settings.cost_per_gb)
    # Money arrives on the owner's card, so settlements are what the partner receives.
    mine, theirs = r['profit'] - r['partner_share'], r['partner_share']
    owner = user_id == settings.admin_id
    my_share, other_share = (mine, theirs) if owner else (theirs, mine)
    settled = 'تسویه‌شده با شریک' if owner else 'تسویه‌شده با شما'
    waiting = 'منتظر تسویه' if owner else 'منتظر تسویه برای شما'
    lines = [
        '📊 <b>حساب‌کتاب (از ابتدا تا الان)</b>',
        '',
        '<blockquote>'
        f"💰 <b>درآمد (واریز به کارت): {money(r['income'])}</b>",
        f"• خرید: {money(r['order_income'])}",
        f"• تمدید: {money(r['renewal_income'])}",
        f"• شارژ کیف پول: {money(r['topup_income'])}</blockquote>",
        '<blockquote>'
        f"📡 هزینهٔ ترافیک: {money(r['traffic_cost'])}",
        f"   {fa(r['used_bytes'] / 1024 ** 3, ',.2f')} گیگ × {fa(settings.cost_per_gb)} · {fa(r['clients'])} کانفیگ",
        f"🧾 هزینه‌های دیگر: {money(r['expenses'])}</blockquote>",
        '<blockquote>'
        f"📈 <b>سود: {money(r['profit'])}</b>",
        f"👤 سهم من (۵۰٪): {money(my_share)}",
        f"🤝 سهم شریک (۵۰٪): {money(other_share)}",
        f"✅ {settled}: {money(r['settled'])}",
        f"⏳ <b>{waiting}: {money(r['pending'])}</b></blockquote>",
    ]
    if r['pending'] < 0:
        lines.append('⚠️ منفی یعنی بیشتر از سهم شریک پرداخت شده است.')
    if r['wallet_unspent']:
        lines.append(f"\n👛 موجودی خرج‌نشدهٔ کیف پول مشتری‌ها (داخل درآمد است): {money(r['wallet_unspent'])}")
    if settings.panel is None:
        lines.append('\n⚠️ پنل وصل نیست؛ هزینهٔ ترافیک حساب نمی‌شود.')
    elif r['clients']:
        lines.append(f"\nقدیمی‌ترین به‌روزرسانی مصرف: {fa_time(r['oldest_sync']) if r['oldest_sync'] else 'هنوز انجام نشده'}")
    rows = [[button('➕ ثبت هزینه', 'acc:add:expense'), button('🤝 ثبت تسویه', 'acc:add:settlement', 'success')],
            [button('📜 تاریخچه', 'acc:list:0')]]
    if settings.panel is not None:
        rows.append([button('🔄 به‌روزرسانی مصرف از پنل', 'acc:sync')])
    rows.append([button('↩️ مدیریت', 'adm:home')])
    await telegram.send_message(user_id, '\n'.join(lines), {'inline_keyboard': rows})


async def show_entries(user_id, page, store, telegram):
    entries = await store.accounting_entries(page)
    lines = [f'📜 <b>هزینه‌ها و تسویه‌ها · صفحهٔ {fa(page + 1)}</b>']
    rows = []
    for entry in entries[:5]:
        voided = ' · <b>حذف‌شده</b>' if entry['voided_at'] else ''
        lines.append(f"\n<code>{entry['id'][:6]}</code> · {KINDS[entry['kind']]} · {money(entry['amount_toman'])}{voided}\n"
                     f"{escape(entry['title'])}\n{fa_time(entry['created_at'])} · ثبت: <code>{entry['created_by']}</code>")
        if not entry['voided_at']:
            rows.append([button(f"🗑 حذف {entry['id'][:6]}", f"acc:void:{entry['id']}", 'danger')])
    if not entries:
        lines.append('موردی ثبت نشده است.')
    rows += page_buttons('acc:list', page, len(entries) > 5)
    rows += BACK['inline_keyboard']
    await telegram.send_message(user_id, '\n'.join(lines), {'inline_keyboard': rows})


async def sync_usage(user_id, store, telegram, settings):
    clients = await store.panel_clients_to_sync(SYNC_LIMIT)
    failed = 0
    for client in clients:
        try:
            user = await settings.panel.get_user(client['username'])
            await store.save_panel_usage(client['order_id'], user.used_bytes)
        except Exception:
            failed += 1
    note = f'مصرف {len(clients) - failed} کانفیگ به‌روز شد.'
    if failed:
        note += f' خواندن {failed} مورد ناموفق بود.'
    if len(clients) == SYNC_LIMIT:
        note += ' برای بقیه دوباره دکمه را بزنید.'
    await telegram.send_message(user_id, note, BACK)


async def accounting_callback(callback, store, telegram, settings):
    data = callback.data
    if not data.startswith('acc:'):
        return False
    if not settings.is_admin(callback.user_id):
        await telegram.answer_callback(callback.query_id, 'این بخش فقط برای مدیر است.', True)
        return True
    await telegram.answer_callback(callback.query_id, None, False)
    if not await store.claim_support_input('nav:c:' + callback.query_id + ':' + data):
        return True
    user_id, parts = callback.user_id, data.split(':')
    await leave_input_mode(user_id, store, telegram)
    if data == 'acc:home':
        await show_accounting(user_id, store, telegram, settings)
    elif len(parts) == 3 and parts[1] == 'add' and parts[2] in KINDS:
        await store.set_accounting_input(user_id, parts[2])
        example = '250000 خرید سرور' if parts[2] == 'expense' else '500000 کارت‌به‌کارت دی'
        note = ('\nهزینهٔ ترافیک خودکار حساب می‌شود؛ اینجا واردش نکنید تا دوبار کم نشود.'
                if parts[2] == 'expense' and settings.panel is not None else '')
        await telegram.send_message(user_id,
            f"<b>ثبت {KINDS[parts[2]]}</b>\nمبلغ به تومان و بعد توضیح را بفرستید. مثال:\n<code>{example}</code>{note}", BACK)
    elif len(parts) == 3 and parts[1] == 'list' and valid_page(parts[2]):
        await show_entries(user_id, int(parts[2]), store, telegram)
    elif len(parts) == 3 and parts[1] == 'void' and valid_order(parts[2]):
        done = await store.void_accounting_entry(parts[2], user_id)
        await telegram.send_message(user_id, 'مورد حذف شد و در تاریخچه می‌ماند.' if done else
                                    'این مورد قبلاً حذف شده است.', BACK)
    elif data == 'acc:sync' and settings.panel is not None:
        await sync_usage(user_id, store, telegram, settings)
    else:
        await telegram.send_message(user_id, 'گزینهٔ نامعتبر است.', BACK)
    return True


async def accounting_message(message, store, telegram, settings):
    user_id, message_id = message['from']['id'], message.get('message_id')
    if not settings.is_admin(user_id) or type(message_id) is not int or message_id <= 0:
        return False
    if await store.accounting_source(user_id, message_id):
        return True
    state = await store.get_accounting_input(user_id)
    text = message.get('text')
    if state is None or not isinstance(text, str) or text.startswith('/'):
        return False
    entry = parse_entry(text)
    if entry is None:
        await telegram.send_message(user_id, 'اول مبلغ را به‌صورت عدد و بعد توضیح را بفرستید.', BACK)
        return True
    amount, title = entry
    await store.add_accounting_entry(user_id, message_id, state['kind'], amount, title or KINDS[state['kind']])
    await telegram.send_message(user_id, f"✅ {KINDS[state['kind']]} {money(amount)} ثبت شد.", BACK)
    return True
