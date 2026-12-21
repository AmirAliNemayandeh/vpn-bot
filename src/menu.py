"""Persian Telegram inline menu and plan presentation."""

from html import escape
from access import is_admin
from order_names import order_ref,order_label


def button(text: str, data: str, style: str = "primary") -> dict:
    return {"text": text, "callback_data": data, "style": style}


MAIN_MENU = {
    "inline_keyboard": [
        [button("⚡ خرید اشتراک", "menu:plans")],
        [button("💎 اشتراک‌های من", "menu:mine")],
        [button("👥 زیرمجموعه‌گیری", "menu:referral"), button("👛 کیف پول", "menu:wallet")],
        [button("✧ راهنما", "menu:help", "success"), button("✦ پشتیبانی", "menu:support", "success")],
    ]
}

BACK_MENU = {"inline_keyboard": [[button("↩️ بازگشت به منو", "menu:home")]]}
BACK_PLANS = {"inline_keyboard": [[button("↩️ بازگشت به پلن‌ها", "menu:plans")]]}

PLAN_CATEGORIES = {
    "unlimited": "♾️ پلن‌های نامحدود",
    "volume": "📦 پلن‌های حجمی",
}
BUY_MENU = {"inline_keyboard": [
    [button(label, f"menu:{category}")] for category, label in PLAN_CATEGORIES.items()
] + [
    [button("🛠 پلن دلخواه", "menu:custom")],
    [button("↩️ منوی اصلی", "menu:home")],
]}

REMOVE_KEYBOARD = {'remove_keyboard': True}


def main_menu_for(user_id: int, admin_ids) -> dict:
    if not is_admin(user_id, admin_ids):
        return MAIN_MENU
    return {'inline_keyboard': MAIN_MENU['inline_keyboard'] + [
        [button('🔐 ادمین', 'adm:home')]
    ]}


def plan_actions(plan_id: int, can_order: bool = True, category: str = "plans") -> dict:
    return {
        "inline_keyboard": (
            [[button("💳 ثبت سفارش کارت‌به‌کارت", f"order:create:{plan_id}", "success")],
             [button("👛 خرید با کیف پول", f"order:wallet:{plan_id}", "success")]]
            if can_order else []
        ) + [[button("↩️ بازگشت به پلن‌ها", f"menu:{category}")]]
    }


def review_actions(order_id: str) -> dict:
    return {
        "inline_keyboard": [
            [button("✅ تأیید پرداخت", f"review:approve:{order_id}", "success")],
            [button("❌ رد رسید", f"review:reject:{order_id}", "danger")],
        ]
    }


def confirm_review_actions(order_id: str) -> dict:
    return {
        "inline_keyboard": [
            [button("✅ واریز را در بانک دیدم", f"review:confirm:{order_id}", "success")],
            [button("↩️ برگشت", f"review:back:{order_id}")],
        ]
    }


def plans_menu(plans: list[dict]) -> dict:
    rows = [
        [button(f"💠 {plan['name']} · {plan['price_toman']:,} تومان" +
                (" · ناموجود" if plan.get("available_count", 0) == 0 else ""), f"plan:{plan['id']}")]
        for plan in plans
    ]
    rows.append([button("↩️ نوع اشتراک", "menu:plans")])
    return {"inline_keyboard": rows}


def plan_volume(volume_gb: int, unlimited: bool = False) -> str:
    return "نامحدود" if unlimited else f"{volume_gb} گیگابایت"


def plan_details(plan: dict) -> str:
    volume = plan_volume(plan["volume_gb"], plan.get("category") == "unlimited")
    return (
        "💠 <b>جزئیات اشتراک</b>\n"
        "━━━━━━━━━━━━━━\n"
        f"✦ نام: <b>{escape(str(plan['name']))}</b>\n"
        f"⚡ حجم: <b>{volume}</b>\n"
        f"⌛ مدت: <b>{plan['duration_days']} روز</b>\n"
        f"💰 قیمت: <b>{plan['price_toman']:,} تومان</b>\n"
        "━━━━━━━━━━━━━━\n" +
        ("روش پرداخت را از دکمه‌های زیر انتخاب کنید." if plan.get("available_count", 0) > 0
         else "این پلن فعلاً موجود نیست و سفارش تازه پذیرفته نمی‌شود.")
    )


def payment_instructions(order: dict, card_number: str, card_holder: str) -> str:
    return (
        "💳 <b>سفارش کارت‌به‌کارت</b>\n"
        f"نام خرید: <b>{escape(order_label(order))}</b>\n"
        f"کد پیگیری: <code>{order_ref(order)}</code>\n"
        f"پلن: <b>{escape(str(order['plan_name']))}</b>\n"
        f"مبلغ: <b>{order['amount_toman']:,} تومان</b>\n"
        f"شماره کارت: <code>{escape(card_number)}</code>\n"
        f"به نام: <b>{escape(card_holder)}</b>\n\n"
        "پس از واریز، «ارسال رسید» را بزنید و <b>تصویر رسید</b> را بفرستید. "
        "پرداخت فقط پس از بررسی واقعی واریز توسط مدیر تأیید می‌شود."
    )


STATUS_TEXT = {
    "awaiting_receipt": "در انتظار تصویر رسید",
    "pending_review": "در انتظار بررسی مدیر",
    "approved": "پرداخت تأیید شده؛ در انتظار تحویل",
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
        status = "لغو شده پیش از رسید"
    return (
        "💎 <b>سفارش</b>\n"
        f"نام خرید: <b>{escape(order_label(order))}</b>\n"
        f"شناسه: <code>{order_ref(order)}</code>\n"
        f"پلن: {escape(str(order['plan_name']))}\n"
        f"مبلغ: {order['amount_toman']:,} تومان\n"
        f"زمان (UTC): {escape(str(order['created_at']))}\n"
        f"وضعیت: <b>{status}</b>"
    )


HELP_TEXT = (
    "✧ <b>راهنمای خرید</b>\n\n"
    "۱. پلن دارای موجودی را انتخاب و یک نام برای خریدتان بفرستید؛ نام و کد کوتاه برای پیگیری ذخیره می‌شوند. مبلغ همان سفارش را به کارت اعلام‌شده واریز کنید.\n"
    "۲. «ارسال رسید این خرید» را بزنید و تصویر را بفرستید. می‌توانید چند خرید باز داشته باشید؛ اگر چند خرید منتظر رسید باشند، بات بدون انتخاب شما رسید را به هیچ‌کدام نسبت نمی‌دهد. هر خرید یک رسید می‌پذیرد.\n"
    "۳. مدیر واریز واقعی را در حساب بانکی بررسی می‌کند. تحویل فقط پس از تأیید نهایی مدیر انجام می‌شود. "
    "زمان انتظار به زمان بررسی مدیر وابسته است و زمان قطعی تضمین نمی‌شود.\n"
    "۴. وضعیت را در «اشتراک‌های من» ببینید؛ اگر موجودی تمام شود، سفارش تأییدشده در انتظار موجودی می‌ماند.\n\n"
    "لغو فقط پیش از ارسال رسید و با تأیید دوباره ممکن است. برای سؤال یا مشکل از «پشتیبانی» استفاده کنید.\n\n"
    "مدت سرویس از اولین استفاده آغاز می‌شود <b>در صورت تنظیم درست Start After First Use در پنل</b>. "
    "بات زمان اولین استفاده، تاریخ انقضای واقعی و حجم مصرف‌شده را نمی‌بیند. "
    "لینک سرویس تحویل‌شده را می‌توانید از جزئیات همان اشتراک دوباره دریافت کنید. "
    "برای تمدید، از جزئیات اشتراک درخواست بدهید، رسید بفرستید و منتظر تأیید پرداخت و تمدید دستی مدیر بمانید. "
    "حجم و زمان باقی‌مانده و آخرین اتصال تا زمان راه‌اندازی اتصال امن پنل قابل نمایش نیستند."
)


def page_buttons(prefix: str, page: int, more: bool) -> list:
    nav = []
    if page:
        nav.append(button("◀️ قبلی", f"{prefix}:{page - 1}"))
    if more:
        nav.append(button("بعدی ▶️", f"{prefix}:{page + 1}"))
    return [nav] if nav else []


def buyer_orders_menu(orders: list, page: int) -> tuple:
    shown = orders[:5]
    text = f"💎 <b>اشتراک‌های من · صفحه {page + 1}</b>\n\n" + (
        "برای دیدن جزئیات، نام اشتراک را انتخاب کنید." if shown else "هنوز اشتراکی ثبت نکرده‌اید."
    )
    rows = [[button(f"{order_label(row)[:25]} · {order_ref(row)}", f"ord:{row['id']}")] for row in shown]
    rows += page_buttons("mine", page, len(orders) > 5)
    rows += [[button("↩️ منو", "menu:home")]]
    return text, {"inline_keyboard": rows}


def buyer_order_actions(order: dict) -> dict:
    rows = [[button("✦ پشتیبانی این سفارش", f"sup:order:{order['id']}")]]
    if order['status']=='delivered':
        rows.insert(0,[button('🔗 لینک کانفیگ',f"cfg:{order['id']}")])
        rows.insert(1,[button('🔄 تمدید اشتراک',f"renew:ask:{order['id']}",'success')])
    if order['status'] in ('awaiting_receipt', 'pending_review') and not order.get('cancelled_at'):
        rows.insert(0,[button('ارسال رسید',f"receipt:for:{order['id']}",'success')])
    if order['status'] == 'awaiting_receipt' and not order.get('cancelled_at') and not order.get('receipt_file_id'):
        rows.append([button("لغو سفارش", f"cancel:ask:{order['id']}", "danger")])
    rows.append([button("↩️ سفارش‌ها", "mine:0")])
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
        nav.append(button("◀️ قبلی", f"stock:list:{plan_id}:{page - 1}"))
    if len(items) > 10:
        nav.append(button("بعدی ▶️", f"stock:list:{plan_id}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([button("↩️ موجودی", "stock:home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def admin_receipt_caption(order: dict) -> str:
    volume = plan_volume(order["volume_gb"], order.get("unlimited"))
    return (
        "🧾 <b>رسید سفارش</b>\n"
        f"نام خرید: <b>{escape(order_label(order))}</b>\n"
        f"شناسه: <code>{order_ref(order)}</code>\n"
        f"کاربر: <code>{order['buyer_id']}</code>\n"
        f"پلن: {escape(str(order['plan_name']))}\n"
        f"مبلغ: <b>{order['amount_toman']:,} تومان</b>\n"
        f"حجم / مدت: {volume} / {order['duration_days']} روز\n"
        f"زمان سفارش (UTC): {escape(str(order['created_at']))}\n\n"
        "⚠️ تصویر رسید به‌تنهایی اثبات واریز نیست. پیش از تأیید، تراکنش را در حساب بانکی بررسی کنید."
    )


def stock_exit_markup(session_id):
    return {'inline_keyboard':[[button('🚪 خروج از افزودن موجودی',f'stock:exit:{session_id}','danger')]]}
