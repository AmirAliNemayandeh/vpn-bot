"""Persian Telegram inline menu and plan presentation."""

from urllib.parse import quote
from datetime import datetime, timedelta
from html import escape
from access import is_admin
from order_names import order_ref,order_label


FA_DIGITS = str.maketrans("0123456789,.", "۰۱۲۳۴۵۶۷۸۹٬٫")
MONTH_NAMES = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")


def fa(value, spec: str = ",") -> str:
    """A number for reading: ۱۲۰٬۰۰۰. Card numbers and codes stay in Latin digits for copying."""
    return format(value, spec).translate(FA_DIGITS)


def toman(value: int) -> str:
    return f"{'−' if value < 0 else ''}{fa(abs(value))} تومان"


def _year_length(year: int) -> int:
    return 366 if year % 33 in (1, 5, 9, 13, 17, 22, 26, 30) else 365


def fa_time(value) -> str:
    """A stored UTC time on the Iranian calendar and clock: ۹ دی، ۲۳:۴۵."""
    try:
        moment = datetime.fromisoformat(str(value)[:19]) + timedelta(hours=3, minutes=30)
    except ValueError:
        return str(value)
    year, days = 1400, (moment.date() - datetime(2021, 3, 21).date()).days
    while days < 0:
        year -= 1
        days += _year_length(year)
    while days >= _year_length(year):
        days -= _year_length(year)
        year += 1
    month, day = (days // 31, days % 31) if days < 186 else (6 + (days - 186) // 30, (days - 186) % 30)
    return f"{day + 1} {MONTH_NAMES[month]}، {moment:%H:%M}".translate(FA_DIGITS)


def button(text: str, data: str, style: str | None = None) -> dict:
    """Buttons are neutral; colour marks only the main action of a screen."""
    item = {"text": text, "callback_data": data}
    return dict(item, style=style) if style else item


MAIN_MENU = {
    "inline_keyboard": [
        [button("🛒 خرید سرویس", "menu:plans", "primary")],
        [button("📦 سرویس‌هایم", "menu:mine"), button("👤 حساب من", "me:show")],
        [button("📖 راهنما", "menu:help"), button("🎧 پشتیبانی", "menu:support")],
    ]
}

BACK_MENU = {"inline_keyboard": [[button("↩️ منوی اصلی", "menu:home")]]}
BACK_PLANS = {"inline_keyboard": [[button("↩️ فروشگاه", "menu:plans")]]}

PLAN_CATEGORIES = {
    "unlimited": "♾️ پلن‌های نامحدود",
    "volume": "📦 پلن‌های حجمی",
}
BUY_MENU = {"inline_keyboard": [
    [button("📦 حجمی", "menu:volume"), button("♾️ نامحدود", "menu:unlimited")],
    [button("🛠 ساخت پلن دلخواه", "menu:custom")],
    [button("🎟 کد تخفیف دارم", "dc:ask")],
    [button("↩️ منوی اصلی", "menu:home")],
]}

REMOVE_KEYBOARD = {'remove_keyboard': True}


TRIAL_ROW = [button('🎁 اکانت تست رایگان', 'trial:get', 'success')]


def with_trial(menu: dict, trial: bool) -> dict:
    """The free trial comes right after the first row, so buying stays the main action."""
    rows = menu['inline_keyboard']
    return {'inline_keyboard': rows[:1] + [TRIAL_ROW] + rows[1:]} if trial else menu


def with_app(menu: dict, url: str | None) -> dict:
    if not url:
        return menu
    return {'inline_keyboard': [[{'text': '🚀 پنل کاربری', 'web_app': {'url': url}}]] + menu['inline_keyboard']}


def main_menu_for(user_id: int, admin_ids, trial: bool = False) -> dict:
    if not is_admin(user_id, admin_ids):
        return with_trial(MAIN_MENU, trial)
    return with_trial({'inline_keyboard': MAIN_MENU['inline_keyboard'] + [
        [button('🔐 مدیریت', 'adm:home')]
    ]}, trial)


def plan_actions(plan_id: int, can_order: bool = True, category: str = "plans") -> dict:
    return {
        "inline_keyboard": (
            [[button("💳 کارت‌به‌کارت", f"order:create:{plan_id}", "success"),
              button("👛 کیف پول", f"order:wallet:{plan_id}")]]
            if can_order else []
        ) + [[button("↩️ پلن‌های دیگر", f"menu:{category}")]]
    }


def review_actions(order_id: str) -> dict:
    return {
        "inline_keyboard": [
            [button("✅ تأیید پرداخت", f"review:approve:{order_id}", "success"),
             button("❌ رد رسید", f"review:reject:{order_id}", "danger")],
        ]
    }


def confirm_review_actions(order_id: str) -> dict:
    return {
        "inline_keyboard": [
            [button("✅ واریز را در بانک دیدم", f"review:confirm:{order_id}", "success")],
            [button("↩️ برگشت", f"review:back:{order_id}")],
        ]
    }


def plan_labels(plans: list[dict]) -> list[str]:
    """Names that fit a phone button: «تک‌کاربره» instead of «نامحدود ۱ ماهه · تک‌کاربره»."""
    names = [str(plan["name"]) for plan in plans]
    short = [name.split(" · ", 1)[-1] for name in names]
    same_length = len({plan["duration_days"] for plan in plans}) == 1
    return short if same_length and len(set(short)) == len(short) else names


def plans_menu(plans: list[dict]) -> dict:
    rows = [
        [button(f"{label}  |  {toman(plan['price_toman'])}" +
                (" (ناموجود)" if plan.get("available_count", 0) == 0 else ""), f"plan:{plan['id']}")]
        for plan, label in zip(plans, plan_labels(plans))
    ]
    rows.append([button("↩️ فروشگاه", "menu:plans")])
    return {"inline_keyboard": rows}


def plan_volume(volume_gb: int, unlimited: bool = False) -> str:
    return "نامحدود" if unlimited else f"{fa(volume_gb)} گیگابایت"


def plan_details(plan: dict) -> str:
    volume = plan_volume(plan["volume_gb"], plan.get("category") == "unlimited")
    return (
        f"⚡ <b>{escape(str(plan['name']))}</b>\n\n"
        "<blockquote>"
        f"📦 حجم: <b>{volume}</b>\n"
        f"⏳ مدت: <b>{fa(plan['duration_days'])} روز</b> از اولین اتصال\n"
        f"💰 قیمت: <b>{toman(plan['price_toman'])}</b>"
        "</blockquote>\n\n" +
        ("👇 چطور پرداخت می‌کنید؟" if plan.get("available_count", 0) > 0
         else "⛔️ این پلن فعلاً موجود نیست و سفارش تازه پذیرفته نمی‌شود.")
    )


def payment_instructions(order: dict, card_number: str, card_holder: str) -> str:
    # Written without spaces: right-to-left text would show space-separated groups in reverse order.
    return (
        "💳 <b>پرداخت کارت‌به‌کارت</b>\n\n"
        "<blockquote>"
        f"💰 مبلغ: <b>{toman(order['amount_toman'])}</b>\n"
        f"🏦 شماره کارت:\n<code>{escape(card_number)}</code>\n"
        f"👤 به نام: <b>{escape(card_holder)}</b>"
        "</blockquote>\n\n"
        "<b>۱.</b> همین مبلغ را به کارت بالا واریز کنید.\n"
        "<b>۲.</b> عکس رسید را همین‌جا بفرستید.\n"
        "<b>۳.</b> بعد از تأیید، لینک اتصال در همین چت می‌رسد.\n\n"
        f"🏷 <b>{escape(order_label(order))}</b> · {escape(str(order['plan_name']))} · <code>{order_ref(order)}</code>"
    )


def copy_button(text: str, value: str) -> dict:
    return {"text": text, "copy_text": {"text": value}}


def payment_actions(order: dict, card_number: str) -> dict:
    copies = [copy_button("📋 کپی کارت", card_number),
              copy_button("📋 کپی مبلغ", str(order["amount_toman"]))]
    # The next photo is matched to the open order (the bot asks if there are several).
    rows = [row for row in buyer_order_actions(order)["inline_keyboard"]
            if not row[0].get("callback_data", "").startswith("receipt:")]
    return {"inline_keyboard": [copies] + rows}


def delivery_text(order: dict, link: str) -> str:
    volume = plan_volume(order["volume_gb"], order.get("unlimited"))
    return (
        "🎉 <b>سرویس شما آماده است</b>\n\n"
        f"<blockquote>🏷 نام: <b>{escape(order_label(order))}</b> · <code>{order_ref(order)}</code>\n"
        f"📦 حجم: <b>{volume}</b>\n⏳ مدت: <b>{fa(order['duration_days'])} روز</b> از اولین اتصال</blockquote>\n\n"
        f"🔗 <b>لینک اتصال</b> (با لمس کپی می‌شود)\n<code>{escape(link)}</code>\n\n"
        "<b>۱.</b> لینک را کپی کنید.\n"
        "<b>۲.</b> در برنامهٔ اتصال، «افزودن اشتراک» یا + را بزنید.\n"
        "<b>۳.</b> یک سرور انتخاب کنید و وصل شوید."
    )


def connect_url(miniapp_url, link: str):
    """The one-tap page for this subscription link, or None."""
    if not miniapp_url or not miniapp_url.endswith('/app') or not link.startswith(('https://', 'http://')):
        return None
    url = miniapp_url[:-4] + '/connect#' + quote(link, safe='')
    return url if len(url) <= 2000 else None


def delivery_actions(order: dict, link: str, connect: str | None = None) -> dict:
    rows = []
    if len(link) <= 256:  # Telegram's limit for a copy button.
        rows.append([dict(copy_button("📋 کپی لینک", link), style="success")])
    last = [button("📊 وضعیت مصرف", f"ord:{order['id']}")]
    if link.startswith("https://"):
        last.append({"text": "🌐 صفحهٔ سرویس", "url": link})
    rows.append(last)
    if connect:
        rows.insert(0, [{"text": "⚡ اتصال با یک لمس", "url": connect}])
    return {"inline_keyboard": rows}


STATUS_TEXT = {
    "awaiting_receipt": "منتظر عکس رسید",
    "pending_review": "رسید در حال بررسی",
    "approved": "پرداخت تأیید شد؛ در حال آماده‌سازی",
    "rejected": "رسید رد شده است",
    "delivery_started": "تحویل در حال انجام است",
    "delivered": "تحویل داده شد",
}


def order_summary(order: dict) -> str:
    status = STATUS_TEXT[order["status"]]
    if order.get("fulfillment_status") == "awaiting_inventory":
        status = "پرداخت تأیید شده؛ در انتظار موجودی"
    elif order.get("fulfillment_status") == "needs_review":
        status = "ارسال لینک نیازمند بررسی مدیر"
    elif order["status"] == "delivery_started":
        status = "نیازمند بررسی ارسال؛ تحویل آغاز شده"
    if order.get("cancelled_at"):
        status = "لغو شده توسط فروشگاه" if order["status"] == "rejected" else "لغو شده پیش از رسید"
    return (
        f"🧾 <b>سفارش {escape(order_label(order))}</b>\n"
        f"وضعیت: <b>{status}</b>\n"
        "<blockquote>"
        f"پلن: {escape(str(order['plan_name']))}\n"
        f"مبلغ: {toman(order['amount_toman'])}\n"
        f"زمان: {escape(fa_time(order['created_at']))}\n"
        f"شناسه: <code>{order_ref(order)}</code>"
        "</blockquote>"
    )


def page_buttons(prefix: str, page: int, more: bool) -> list:
    nav = []
    if page:
        nav.append(button("▶️ قبلی", f"{prefix}:{page - 1}"))
    if more:
        nav.append(button("بعدی ◀️", f"{prefix}:{page + 1}"))
    return [nav] if nav else []


def buyer_orders_menu(orders: list, page: int, trial=None) -> tuple:
    shown = orders[:5]
    text = "💎 <b>سرویس‌های من</b>" + (f" · صفحهٔ {fa(page + 1)}" if page else "") + "\n\n" + (
        "برای دیدن مصرف، لینک اتصال یا تمدید، سرویس را انتخاب کنید.\n\n🟢 تحویل‌شده   🕓 در انتظار   ✖️ لغو یا رد شده"
        if shown else "برای دیدن یا تمدید اکانت تست، آن را انتخاب کنید." if trial
        else "هنوز سرویسی ندارید. یک پلن انتخاب کنید تا همین‌جا اضافه شود."
    )
    def mark(row):
        if row.get("cancelled_at"):
            return "✖️ "
        return {"delivered": "🟢 ", "rejected": "✖️ "}.get(row.get("status"), "🕓 ")

    rows = [[button(f"{mark(row)}{order_label(row)[:25]} · {order_ref(row)}", f"ord:{row['id']}")] for row in shown]
    if trial:
        rows.append([button(f"🧪 {(trial['name'] or 'اکانت تست')[:32]}", "tr:show")])
    rows += page_buttons("mine", page, len(orders) > 5)
    if not shown:
        rows.append([button("⚡ خرید اشتراک", "menu:plans", "primary")])
    rows += [[button("↩️ منوی اصلی", "menu:home")]]
    return text, {"inline_keyboard": rows}


def buyer_order_actions(order: dict) -> dict:
    rows = [[button("🎧 پشتیبانی این سفارش", f"sup:order:{order['id']}")]]
    if order['status']=='delivered':
        rows.insert(0,[button('🔗 لینک اتصال',f"cfg:{order['id']}"),
                       button('🔄 تمدید',f"renew:ask:{order['id']}",'success')])
        rows.insert(1,[button('➕ حجم اضافه',f"add:{order['id']}")])
        rows.insert(1,[button('🔁 تمدید خودکار',f"auto:show:{order['id']}"),
                       button('🎁 هدیه به دوست',f"gift:ask:{order['id']}")])
    if order['status'] in ('awaiting_receipt', 'pending_review') and not order.get('cancelled_at'):
        rows.insert(0,[button('ارسال رسید',f"receipt:for:{order['id']}",'success')])
    if order['status'] == 'awaiting_receipt' and not order.get('cancelled_at') and not order.get('receipt_file_id'):
        rows.append([button("لغو سفارش", f"cancel:ask:{order['id']}"), button("↩️ سرویس‌های من", "mine:0")])
    else:
        rows.append([button("↩️ سرویس‌های من", "mine:0")])
    return {"inline_keyboard": rows}


def stock_menu(counts: list[dict]) -> tuple[str, dict]:
    lines = ["🔐 <b>مدیریت موجودی</b>", "لینک‌ها در این فهرست نمایش داده نمی‌شوند."]
    rows = []
    for row in counts:
        lines.append(
            f"\n<b>{escape(str(row['name']))}</b> · آماده: {row['available']} | "
            f"اختصاص‌یافته: {row['assigned']} | تحویل‌شده: {row['delivered']}"
        )
        rows.append([button(f"➕ افزودن {row['name']}", f"stock:add:{row['id']}", "success"),
                     button("📋 آماده‌ها", f"stock:list:{row['id']}:0")])
    rows.append([button("⚠️ نیازمند بررسی", "stock:issues", "danger")])
    return "\n".join(lines), {"inline_keyboard": rows}


def stock_list_menu(plan_id: int, items: list[dict], page: int) -> tuple[str, dict]:
    shown = items[:10]
    lines = [f"📋 <b>لینک‌های آمادهٔ پلن {plan_id}</b>",
             "فقط شناسهٔ ردیف نمایش داده می‌شود؛ متن لینک پنهان است."]
    rows = []
    for item in shown:
        lines.append(f"<code>{item['id']}</code> · {escape(str(item['created_at']))} UTC")
        rows.append([button(f"⛔ غیرفعال کردن {item['id'][:8]}",
                            f"stock:disable:{plan_id}:{item['id']}", "danger")])
    if not shown:
        lines.append("موجودی آماده‌ای وجود ندارد.")
    nav = []
    if page > 0:
        nav.append(button("▶️ قبلی", f"stock:list:{plan_id}:{page - 1}"))
    if len(items) > 10:
        nav.append(button("بعدی ◀️", f"stock:list:{plan_id}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([button("↩️ موجودی", "stock:home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def admin_receipt_caption(order: dict) -> str:
    volume = plan_volume(order["volume_gb"], order.get("unlimited"))
    return (
        "🧾 <b>رسید سفارش</b>\n"
        f"مبلغ: <b>{toman(order['amount_toman'])}</b>\n"
        "<blockquote>"
        f"پلن: {escape(str(order['plan_name']))}\n"
        f"حجم و مدت: {volume}، {fa(order['duration_days'])} روز\n"
        f"نام خرید: <b>{escape(order_label(order))}</b>\n"
        f"کاربر: <code>{order['buyer_id']}</code>\n"
        f"شناسه: <code>{order_ref(order)}</code>\n"
        f"زمان: {escape(fa_time(order['created_at']))}"
        "</blockquote>\n"
        "⚠️ عکس رسید به‌تنهایی کافی نیست؛ پیش از تأیید، واریز را در حساب بانکی ببینید."
    )


def stock_exit_markup(session_id):
    return {'inline_keyboard':[[button('🚪 خروج از افزودن موجودی',f'stock:exit:{session_id}','danger')]]}
