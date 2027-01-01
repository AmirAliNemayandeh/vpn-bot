"""Telegram input and quotes for custom subscriptions."""

import re
from uuid import uuid4

from chat_ui import render, render_callback
from menu import BACK_PLANS, button, fa, toman
from purchases import start_purchase
from ui_state import leave_input_mode


MONTHS = (1, 2, 4)
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
CUSTOM_PLAN_ID_START = 1_000_000_000
CUSTOM_PLAN_ID_STRIDE = 4  # Preserve IDs assigned before the three-month option was retired.
TOMAN_PER_GB = 6_000


def custom_price(volume_gb, months, per_gb=TOMAN_PER_GB):
    # Each additional month adds one third of the one-month price.
    return volume_gb * per_gb * (months + 2) // 3


def duration_menu(token, volume_gb, per_gb=TOMAN_PER_GB):
    rows = []
    for months in MONTHS:
        price = custom_price(volume_gb, months, per_gb)
        rows.append([button(f"{fa(months)} ماهه  |  {toman(price)}", f"custom:quote:{token}:{months}")])
    return {"inline_keyboard": rows + [
        [button("✏️ تغییر حجم", "menu:custom"), *BACK_PLANS["inline_keyboard"][0]],
    ]}


async def custom_plan_callback(callback, store, telegram, settings=None, *, allow_checkout=True):
    data = callback.data
    if data != "menu:custom" and not data.startswith("custom:"):
        return False
    user_id = callback.user_id
    if data == "menu:custom":
        await telegram.answer_callback(callback.query_id, None, False)
        if await store.claim_support_input(f"custom:start:{callback.query_id}"):
            await leave_input_mode(user_id, store, telegram)
            await store.start_custom_plan(user_id, uuid4().hex, callback.message_id)
            await render_callback(callback,
                "🛠 <b>پلن دلخواه</b> · مرحلهٔ ۱ از ۲\n\nچند گیگ می‌خواهید؟ فقط عدد بفرستید؛ مثلاً <b>۲۵</b>\n\n"
                f"<blockquote>هر گیگ یک‌ماهه: {toman(getattr(store, 'custom_gb_price', TOMAN_PER_GB))}\nحجم برای کل مدت حساب می‌شود.</blockquote>",
                BACK_PLANS, telegram)
        return True

    match = re.fullmatch(r"custom:(duration|quote|card|wallet):([0-9a-f]{32}):([1-4])", data)
    state = await store.custom_plan_input(user_id)
    if not match or not state or match[2] != state["token"] or state["volume_gb"] is None:
        await telegram.answer_callback(callback.query_id, "برای انتخاب دوباره، از منوی خرید وارد پلن دلخواه شوید.", True)
        return True
    await telegram.answer_callback(callback.query_id, None, False)

    action, token, months_text = match.groups()
    if not allow_checkout and action in ("card", "wallet"):
        await render_callback(callback, "ثبت سفارش فعلاً در دسترس نیست.", BACK_PLANS, telegram)
        return True
    volume = state["volume_gb"]
    months = int(months_text)
    if months not in MONTHS:
        await render_callback(callback, "مدت سه‌ماهه از فروش خارج شده است. مدت دیگری را انتخاب کنید.",
                              duration_menu(token, volume, getattr(store, 'custom_gb_price', TOMAN_PER_GB)), telegram)
        return True
    per_gb = getattr(store, 'custom_gb_price', TOMAN_PER_GB)
    price = custom_price(volume, months, per_gb)
    if action == "duration":
        await render_callback(callback, f"🛠 <b>پلن دلخواه</b> · مرحلهٔ ۲ از ۲\n\nحجم: <b>{fa(volume)} گیگابایت</b>\n\n👇 برای چه مدت؟",
                              duration_menu(token, volume, per_gb), telegram)
    elif action == "quote":
        payment_rows = [
            [button("💳 کارت‌به‌کارت", f"custom:card:{token}:{months}", "success"),
             button("👛 کیف پول", f"custom:wallet:{token}:{months}")],
        ] if allow_checkout else []
        note = ("👇 چطور پرداخت می‌کنید؟" if allow_checkout
                else "ثبت سفارش فعلاً در دسترس نیست.")
        await render_callback(callback,
            f"🛠 <b>پلن دلخواه</b>\n\n"
            f"<blockquote>📦 حجم کل: <b>{fa(volume)} گیگابایت</b>\n"
            f"⏳ مدت: <b>{fa(months)} ماه</b> از اولین اتصال\n"
            f"💰 قیمت: <b>{toman(price)}</b></blockquote>\n\n"
            f"{note}",
            {"inline_keyboard": [
                *payment_rows,
                [button("✏️ تغییر مدت", f"custom:duration:{token}:{months}"), *BACK_PLANS["inline_keyboard"][0]],
            ]}, telegram)
    else:
        # A distinct inventory bucket per combination keeps custom configurations
        # separate from fixed plans, including the discounted 15 GB plan.
        plan_id = CUSTOM_PLAN_ID_START + (volume - 1) * CUSTOM_PLAN_ID_STRIDE + months
        await store.ensure_custom_plan(plan_id, f"دلخواه · {fa(volume)} گیگابایت · {fa(months)} ماه",
                                       price, months * 30, volume)
        await start_purchase(callback, store, telegram, settings, plan_id, action, token,
                             back=f"custom:quote:{token}:{months}")
    return True


async def custom_plan_message(message, store, telegram):
    user_id, message_id = message["from"]["id"], message.get("message_id")
    if type(message_id) is not int or message_id <= 0:
        return False
    state = await store.custom_plan_input(user_id)
    if not state:
        return False
    text = message.get("text")
    value = text.strip() if isinstance(text, str) else ""
    if value.startswith("/"):
        return False
    if message_id <= (state["bot_message_id"] or 0):
        return True
    if state["volume_gb"] is not None:
        if await store.claim_support_input(f"custom-volume:{user_id}:{message_id}"):
            await telegram.send_message(user_id, "حجم ثبت شده است. مدت را انتخاب کنید یا «تغییر حجم» را بزنید.",
                                        duration_menu(state["token"], state["volume_gb"],
                                                      getattr(store, 'custom_gb_price', TOMAN_PER_GB)))
        return True
    value = value.translate(DIGITS)
    if not re.fullmatch(r"[0-9]{1,9}", value) or int(value) == 0:
        if await store.claim_support_input(f"custom-volume:{user_id}:{message_id}"):
            await telegram.send_message(user_id, "حجم را فقط با عدد و بزرگ‌تر از صفر بفرستید؛ مثلاً ۲۵",
                                        BACK_PLANS)
        return True
    volume = int(value)
    if await store.submit_custom_volume(user_id, state["token"], message_id, volume):
        await render(user_id, state["bot_message_id"],
                     f"🛠 <b>پلن دلخواه</b> · مرحلهٔ ۲ از ۲\n\nحجم: <b>{fa(volume)} گیگابایت</b>\n\n👇 برای چه مدت؟",
                     duration_menu(state["token"], volume, getattr(store, 'custom_gb_price', TOMAN_PER_GB)), telegram)
    else:
        await store.claim_support_input(f"custom-volume:{user_id}:{message_id}")
    return True
