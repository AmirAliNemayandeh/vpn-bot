"""Card-to-card orders, admin inventory, and post-approval delivery."""

from dataclasses import dataclass
from html import escape
from uuid import uuid4

from bot import callback_query, private_command, private_message, reply_text
from inventory import MAX_FILE_BYTES, parse_links
from menu import (
    BACK_MENU,
    BACK_PLANS,
    BUY_MENU,
    MAIN_MENU,
    PLAN_CATEGORIES,
    REMOVE_KEYBOARD,
    TRIAL_ROW,
    button,
    main_menu_for,
    with_app,
    admin_receipt_caption,
    confirm_review_actions,
    order_summary,
    payment_instructions,
    delivery_text,
    delivery_actions,
    plan_actions,
    plan_details,
    plans_menu,
    review_actions,
    stock_list_menu,
    stock_menu,
)
from vault import Vault
from buyer import buyer_callback, buyer_command, show_orders
from menu import buyer_order_actions
from support import support_home, support_callback, support_message, unmatched_text
from admin import admin_callback, admin_command, admin_home, admin_orders_page, admin_tickets_page
from ui_state import leave_input_mode
from access import admin_ids_from_env, normalize_admin_ids
from admin_notify import notify_admins
from purchases import purchase_callback,purchase_message
from custom_plans import custom_plan_callback,custom_plan_message
from receipts import process_receipt,receipt_callback
from chat_ui import render_callback
from screen import ScreenTelegram
from order_names import order_ref,order_label,panel_usernames
from menu import stock_exit_markup, toman, fa
from wallet import wallet_callback, wallet_amount_message, wallet_photo, show_wallet, show_referrals
from renewals import renewal_callback,renewal_photo
from accounting import accounting_callback, accounting_message
from trial import trial_callback, trial_contact
from shop_settings import apply_overrides
from fraud import check_photo
from delivery_card import send_delivery
import hashlib
import trial_service
import home
from user_names import remember
from account import account_callback
from reseller import owner_callback, reseller_callback
from web_admin import panel_command, password_typed, web_callback
from addons import addon_callback
from ratings import rating_callback
from guides import guide_callback, home_screen
from gifts import gift_callback, gift_message
import wallet_renew
import discounts
from discounts import code_callback, code_message
from user_profile import is_blocked
from pasarguard import PasarGuardAPI, PasarGuardError
import re


@dataclass(frozen=True)
class Settings:
    admin_id: int
    card_number: str
    card_holder: str
    vault: Vault | None = None
    additional_admin_ids: tuple[int, ...] = ()
    bot_username: str | None = None
    panel: PasarGuardAPI | None = None
    cost_per_gb: int = 2000
    clean_chat: bool = False
    trial_mb: int = 0
    miniapp_url: str | None = None
    sales_open: bool = True
    notice: str = ''
    service_status: str = 'ok'
    fetcher: object = None
    panel_pepper: str = ''

    @property
    def trial_enabled(self):
        return self.panel is not None and self.trial_mb > 0

    @property
    def admin_ids(self):
        return normalize_admin_ids((self.admin_id,) + self.additional_admin_ids)

    def is_admin(self, user_id):
        return type(user_id) is int and user_id in self.admin_ids


def settings_from_env(env, vault_backend=None, fetcher=None) -> Settings:
    admin_ids = admin_ids_from_env(env)
    card_number = str(env.CARD_NUMBER).replace(" ", "")
    card_holder = str(env.CARD_HOLDER).strip()
    if not card_number.isascii() or not card_number.isdecimal() or len(card_number) != 16:
        raise ValueError("CARD_NUMBER must contain 16 digits")
    if not card_holder or len(card_holder) > 100:
        raise ValueError("CARD_HOLDER is invalid")
    return Settings(admin_ids[0], card_number, card_holder,
                    Vault(str(env.INVENTORY_MASTER_KEY), vault_backend), admin_ids[1:],
                    str(getattr(env, "BOT_USERNAME", "")).lstrip("@") or None,
                    panel_from_env(env, fetcher),
                    int(str(getattr(env, "COST_PER_GB", "") or 2000)),
                    str(getattr(env, "CLEAN_CHAT", "1")) != "0",
                    int(str(getattr(env, "TRIAL_MB", "") or 200)),
                    miniapp_url_from_env(env), fetcher=fetcher,
                    panel_pepper=hashlib.sha256(b'panel:' + str(env.INVENTORY_MASTER_KEY).encode()).hexdigest())


def miniapp_url_from_env(env):
    url = str(getattr(env, "MINIAPP_URL", "") or "").strip()
    return url if url.startswith("https://") else None


def panel_from_env(env, fetcher):
    url = str(getattr(env, "PASARGUARD_URL", "") or "").strip()
    if not url or fetcher is None:
        return None
    groups = str(getattr(env, "PASARGUARD_GROUP_IDS", "") or "").split(",")
    return PasarGuardAPI(url, str(getattr(env, "PASARGUARD_API_KEY", "")).strip(),
                         [int(g) for g in groups if g.strip()], fetcher)


async def provision_order(order_id, store, settings):
    """Create the panel user for an approved order and reserve its link; None if not possible."""
    order = await store.get_order(order_id)
    if (order is None or order["status"] != "approved"
            or order["fulfillment_status"] not in ("none", "awaiting_inventory")):
        return None
    try:
        renewed = await trial_service.upgrade(order, store, settings)
        if renewed:
            username, user = renewed
        else:
            for username in panel_usernames(order):
                try:
                    user = await settings.panel.create_user(
                        username, order["volume_gb"], order["duration_days"], bool(order["unlimited"]), order_id)
                    break
                except PasarGuardError as error:
                    if error.code != "name_taken":
                        raise
            else:
                raise PasarGuardError("name_taken")
        item_id = uuid4().hex
        sealed = await settings.vault.seal(user.subscription_url, item_id, order["plan_id"])
        if not await store.attach_panel_link(order_id, username, item_id, sealed,
                                             order["reviewed_by"] or settings.admin_id):
            return None
        if renewed:
            await trial_service.keep_name(order_id, store)
    except Exception:
        await store.mark_panel_waiting(order_id)
        return None
    return await store.db.prepare(
        "SELECT id,plan_id,fingerprint,nonce_b64,ciphertext_b64 FROM inventory_items WHERE id=?"
    ).bind(item_id).first()


def numeric_suffix(data: str, prefix: str) -> int | None:
    value = data[len(prefix):]
    return int(value) if len(value) <= 15 and value.isascii() and value.isdecimal() else None


def order_suffix(data: str, prefix: str) -> str | None:
    value = data[len(prefix):]
    return value if len(value) == 32 and all(ch in "0123456789ABCDEF" for ch in value) else None


async def show_stock_menu(admin_id: int, store, telegram) -> None:
    text, markup = stock_menu(await store.stock_counts())
    await telegram.send_message(admin_id, text, markup)


async def check_stock_alert(plan_id, store, telegram, settings, plan=None):
    claim_id = uuid4().hex
    # Alerts must not interrupt a claimed service delivery. The dashboard is the
    # durable fallback when the notification's result is uncertain.
    if settings.panel is not None:
        return
    try:
        plan = plan or await store.get_plan(plan_id)
        if plan is not None and plan['category'] == 'custom':
            return
        if not await store.claim_stock_alert(plan_id, claim_id):
            return
        sent = await notify_admins('stock-alert:'+claim_id, store, telegram, settings,
            f"⚠️ موجودی آمادهٔ پلن {plan_id} کم شد: {plan['available_count'] if plan else 0}. خلاصه را در بخش ادمین ببینید.")
        await store.finish_stock_alert(plan_id,claim_id,sent)
    except Exception:
        return


async def notify_inventory_issue(order_id: str, store, telegram, settings: Settings) -> None:
    order=await store.get_order(order_id)
    try:
        await store.mark_inventory_issue(order_id)
    finally:
        await notify_admins(
            'inventory-issue:'+order_id, store, telegram, settings,
            f"⚠️ ارسال لینک خرید <code>{order_ref(order)}</code> نامعلوم است. همان لینک رزرو مانده؛ "
            "پیش از هر اقدام، گفت‌وگوی خریدار را بررسی کنید. ارسال خودکار تکرار نمی‌شود.",
            None,
        )


async def fulfill_approved(order_id: str, store, telegram, settings: Settings) -> None:
    if settings.vault is None:
        raise RuntimeError("Inventory vault unavailable")
    if settings.panel is not None:
        item = await provision_order(order_id, store, settings)
    else:
        item, _ = await store.reserve_inventory(order_id)
    order = await store.get_order(order_id)
    plan = await store.get_plan(order['plan_id']) if order else None
    custom = plan is not None and plan['category'] == 'custom'
    if order is not None:
        await check_stock_alert(order['plan_id'],store,telegram,settings,plan)
    if item is None:
        if order is not None and order["status"] == "approved" and order["fulfillment_status"] == "awaiting_inventory":
            if await store.mark_inventory_wait_notified(order_id, "admin"):
                try:
                    plan_label = escape(order['plan_name']) if custom else f"پلن {order['plan_id']}"
                    stock_action = {"inline_keyboard": [[button("افزودن لینک سرویس", f"stock:add:{order['plan_id']}")]]}
                    text = (
                        f"⚠️ خرید تأییدشدهٔ <code>{order_ref(order)}</code> برای {plan_label} "
                        "در انتظار موجودی است. لینک مشتری جداگانه اضافه کنید یا از /deliver برای نجات دستی استفاده کنید.")
                    markup = stock_action if custom else None
                    if settings.panel is not None:
                        text = (f"⚠️ ساخت خودکار کانفیگ خرید <code>{order_ref(order)}</code> در پنل ناموفق بود. "
                                "پنل را بررسی کنید و دوباره تلاش کنید.")
                        markup = {"inline_keyboard": [[button("🔁 تلاش دوباره", f"review:confirm:{order_id}")]]}
                    await notify_admins(
                    'inventory-wait:'+order_id, store, telegram, settings,
                    text,
                    markup,
                    )
                except Exception:
                    pass
            if await store.mark_inventory_wait_notified(order_id, "buyer"):
                try:
                    update = ("سرویس دلخواه در حال آماده‌سازی است و لینک آن در همین گفتگو ارسال می‌شود."
                              if custom or settings.panel is not None
                              else "این پلن اکنون موجودی آماده ندارد؛ سفارش شما در انتظار موجودی است.")
                    await telegram.send_message(
                    order["buyer_id"],
                    f"✅ <b>پرداخت خرید {escape(order_label(order))} تأیید شد</b> · <code>{order_ref(order)}</code>\n"
                    f"{update}", None,
                    )
                except Exception:
                    pass
        return
    try:
        link = await settings.vault.open(item)
    except Exception:
        await notify_inventory_issue(order_id, store, telegram, settings)
        return
    try:
        await send_delivery(telegram, order["buyer_id"], order, link, settings.miniapp_url)
    except Exception:
        await notify_inventory_issue(order_id, store, telegram, settings)
        return
    try:
        if not await store.mark_inventory_delivered(order_id):
            raise RuntimeError("Inventory delivery state could not be recorded")
    except Exception:
        await notify_inventory_issue(order_id, store, telegram, settings)
        return
    await notify_admins(
        'inventory-delivered:'+order_id, store, telegram, settings,
        f"✅ لینک موجودی برای خرید <code>{order_ref(order)}</code> به خریدار ارسال و تحویل ثبت شد.",
        None,
    )


async def process_stock_callback(callback, store, telegram, settings: Settings) -> None:
    if not settings.is_admin(callback.user_id):
        await telegram.answer_callback(callback.query_id, "این بخش فقط برای مدیر است.", True)
        return
    admin_id = callback.user_id
    data = callback.data
    await telegram.answer_callback(callback.query_id, None, False)
    if data.startswith('stock:exit:'):
        removed=await store.exit_stock(admin_id,data[11:])
        await telegram.send_message(admin_id,'از افزودن موجودی خارج شدید؛ لینک‌های ثبت‌شده حفظ شدند.' if removed else
            'این مرحله قبلاً تمام شده است؛ ورودی جدید شما حفظ شد.',BACK_MENU)
        return
    if data == "stock:home":
        if not await store.claim_support_input('nav:c:'+callback.query_id+':'+data):
            return
        await leave_input_mode(admin_id, store, telegram)
        await show_stock_menu(admin_id, store, telegram)
        return
    if data == "stock:issues":
        issues = await store.inventory_issues()
        text = "⚠️ <b>ارسال‌های نیازمند بررسی</b>\n" + (
            "\n".join(f"{escape(order_label(row))} · <code>{order_ref(row)}</code> · پلن {row['plan_id']} · خریدار {row['buyer_id']}"
                      for row in issues) if issues else "موردی وجود ندارد."
        )
        await telegram.send_message(admin_id, text, None)
        return
    parts = data.split(":")
    if len(parts) == 3 and parts[1] == "add" and parts[2].isascii() and parts[2].isdecimal():
        if not await store.claim_support_input('stock-begin:c:'+callback.query_id+':'+data):
            return
        plan_id = int(parts[2])
        if await store.get_plan(plan_id) is not None:
            await leave_input_mode(admin_id,store,telegram)
        if not await store.set_stock_input(admin_id, plan_id):
            await telegram.send_message(admin_id, "پلن نامعتبر است.", None)
            return
        await store.clear_interaction(admin_id)
        plan = await store.get_plan(plan_id)
        await telegram.send_message(
            admin_id,
            f"➕ <b>افزودن موجودی {escape(str(plan['name']))}</b>\n"
            "هر لینک را در یک خط بفرستید، یا فایل UTF-8 با پسوند .txt ارسال کنید. "
            "بعد از هر پیام می‌توانید لینک بعدی را بفرستید یا دکمهٔ خروج را بزنید.\n\n"
            "پیش از افزودن هر لینک، در 3x-ui برای <b>مشتری جداگانه</b> حجم درست و "
            "<b>Start After First Use</b> را با مدت همین پلن تنظیم کنید. "
            "بات بدون API پنل نمی‌تواند این تنظیم یا زمان اولین استفاده را تأیید کند.",
            stock_exit_markup((await store.get_stock_input(admin_id))['session_id']),
        )
        return
    if len(parts) == 4 and parts[1] == "list" and parts[2].isascii() and parts[2].isdecimal() and parts[3].isascii() and parts[3].isdecimal():
        plan_id, page = int(parts[2]), int(parts[3])
        if page > 100000 or await store.get_plan(plan_id) is None:
            await telegram.send_message(admin_id, "درخواست نامعتبر است.", None)
            return
        if not await store.claim_support_input('nav:c:'+callback.query_id+':'+data):
            return
        await leave_input_mode(admin_id, store, telegram)
        text, markup = stock_list_menu(plan_id, await store.list_available_stock(plan_id, page * 10), page)
        await telegram.send_message(admin_id, text, markup)
        return
    if len(parts) == 4 and parts[1] == "disable" and parts[2].isascii() and parts[2].isdecimal():
        plan_id, item_id = int(parts[2]), parts[3]
        if len(item_id) != 32 or any(ch not in "0123456789abcdef" for ch in item_id):
            await telegram.send_message(admin_id, "شناسهٔ ردیف نامعتبر است.", None)
            return
        disabled = await store.disable_stock(item_id, plan_id, admin_id)
        if disabled:
            await check_stock_alert(plan_id,store,telegram,settings)
        await telegram.send_message(
            admin_id,
            "ردیف آماده غیرفعال شد." if disabled else "این ردیف دیگر آمادهٔ فروش نیست.",
            None,
        )
        return
    await telegram.send_message(admin_id, "گزینهٔ موجودی نامعتبر است.", None)


async def process_stock_upload(message: dict, store, telegram, settings: Settings, plan_id: int) -> None:
    admin_id = message['from']['id']
    if not settings.is_admin(admin_id):
        return
    pending=await store.get_stock_input(admin_id)
    markup=stock_exit_markup(pending['session_id']) if pending else BACK_MENU
    source_id=message.get('message_id')
    if pending is None or type(source_id) is not int or source_id<=0:
        return
    if not await store.claim_stock_upload(admin_id,source_id,plan_id,pending['session_id']):
        return
    try:
        document = message.get("document")
        if isinstance(document, dict):
            name = document.get("file_name")
            size = document.get("file_size")
            file_id = document.get("file_id")
            if (not isinstance(name, str) or not name.lower().endswith(".txt") or
                    type(size) is not int or not 0 < size <= MAX_FILE_BYTES or
                    not isinstance(file_id, str) or not file_id):
                raise ValueError("Inventory file must be a small .txt file")
            content = await telegram.download_text_file(file_id)
        else:
            content = message.get("text")
        links = parse_links(content)
        if settings.vault is None:
            raise RuntimeError("Inventory vault unavailable")
        sealed = []
        for link in links:
            item_id = uuid4().hex
            sealed.append((item_id, await settings.vault.seal(link, item_id, plan_id)))
        added, duplicate = await store.add_stock(plan_id, admin_id, sealed)
        await check_stock_alert(plan_id,store,telegram,settings)
        # A new submission (including duplicate links) can resume approved orders
        # after a prior interruption; replaying an old source never reroutes it.
        for waiting in await store.waiting_orders(plan_id):
            await fulfill_approved(waiting["id"], store, telegram, settings)
    except (ValueError, UnicodeError):
        await telegram.send_message(admin_id, "ورودی نامعتبر است: فقط ۱ تا ۵۰ لینک غیرخالی و یکتا، هر کدام در یک خط، یا فایل UTF-8 کوچک .txt بفرستید.", markup)
        return
    except Exception:
        await telegram.send_message(admin_id,'پردازش کامل نشد؛ شمارش موجودی و سفارش‌های منتظر را بررسی کنید. این پیام خودکار تکرار نمی‌شود. می‌توانید ورودی تازه بفرستید یا خارج شوید.',markup)
        return
    finally:
        message_id = message.get("message_id")
        if type(message_id) is int:
            try:
                await telegram.delete_message(admin_id, message_id)
            except Exception:
                pass
    await telegram.send_message(admin_id, f"موجودی ثبت شد: {added} لینک تازه؛ {duplicate} لینک تکراری رد شد.\nلینک بعدی را بفرستید یا «خروج» را بزنید. متن لینک‌ها نمایش داده نمی‌شود.", markup)


async def process_review(callback, store, telegram, settings: Settings) -> None:
    if not settings.is_admin(callback.user_id):
        await telegram.answer_callback(callback.query_id, "این گزینه فقط برای مدیر است.", True)
        return
    admin_id = callback.user_id
    parts = callback.data.split(":", 2)
    if len(parts) != 3 or parts[1] not in ("approve", "confirm", "reject", "back"):
        await telegram.answer_callback(callback.query_id, "گزینهٔ نامعتبر است.", True)
        return
    order_id = order_suffix(callback.data, f"review:{parts[1]}:")
    if order_id is None:
        await telegram.answer_callback(callback.query_id, "شناسهٔ سفارش نامعتبر است.", True)
        return
    await telegram.answer_callback(callback.query_id, None, False)
    order = await store.get_order(order_id)
    if order is None or order["status"] != "pending_review":
        if order is not None and order["status"] == "approved" and parts[1] == "confirm":
            await fulfill_approved(order_id, store, telegram, settings)
            return
        await telegram.send_message(admin_id, "این سفارش دیگر در انتظار بررسی نیست.", None)
        return
    if parts[1] == "approve":
        await store.prompt_approval(order_id)
        await telegram.send_message(
            admin_id,
            "⚠️ <b>تأیید نهایی پرداخت</b>\n\nآیا واریز این سفارش را در حساب بانکی دیده‌اید؟ صرف تصویر رسید کافی نیست.",
            confirm_review_actions(order_id),
        )
        return
    if parts[1] == "back":
        await telegram.send_message(admin_id, "پس از بررسی حساب بانکی، دربارهٔ رسید تصمیم بگیرید.", review_actions(order_id))
        return
    decision = "approved" if parts[1] == "confirm" else "rejected"
    order, changed = await store.review_order(order_id, admin_id, decision)
    if not changed:
        if decision == "approved" and order is not None and order["status"] == "approved":
            await fulfill_approved(order_id, store, telegram, settings)
            return
        await telegram.send_message(admin_id, "این سفارش قبلاً بررسی شده است.", None)
        return
    if decision == "approved":
        await fulfill_approved(order_id, store, telegram, settings)
    else:
        await telegram.send_message(order["buyer_id"], f"❌ <b>رسید خرید {escape(order_label(order))} رد شد</b> · <code>{order_ref(order)}</code>\n"
                                    "اگر واریز کرده‌اید، به پشتیبانی پیام دهید تا بررسی شود.",
                                    {"inline_keyboard": [[button("🎧 پشتیبانی این سفارش", f"sup:order:{order_id}", "primary")],
                                                         [button("↩️ منوی اصلی", "menu:home")]]})
        await telegram.send_message(admin_id, f"رسید خرید <code>{order_ref(order)}</code> رد شد.", None)


async def process_callback(callback, store, telegram, settings: Settings) -> None:
    if not callback.is_private:
        await telegram.answer_callback(callback.query_id, "این منو فقط در چت خصوصی بات کار می‌کند.", True)
        return
    if callback.data is None:
        await telegram.answer_callback(callback.query_id, "گزینهٔ نامعتبر است.", True)
        return
    if not settings.sales_open and callback.data.startswith(SALE_PREFIXES):
        await telegram.answer_callback(callback.query_id, CLOSED_TEXT, True)
        return
    if await wallet_callback(callback,store,telegram,settings):
        return
    if callback.data.startswith('auto:') and await wallet_renew.callback(callback, store, telegram, settings):
        return
    if await addon_callback(callback, store, telegram, settings):
        return
    if await rating_callback(callback, store, telegram, settings):
        return
    if await guide_callback(callback, store, telegram):
        return
    if await web_callback(callback, store, telegram, settings):
        return
    if await trial_service.callback(callback, store, telegram, settings):
        return
    if await owner_callback(callback, store, telegram, settings):
        return
    if await reseller_callback(callback, store, telegram, settings):
        return
    if await account_callback(callback, store, telegram, settings):
        return
    if await gift_callback(callback, store, telegram, settings):
        return
    if await code_callback(callback, store, telegram):
        return
    if await trial_callback(callback,store,telegram,settings):
        return
    if await renewal_callback(callback,store,telegram,settings):
        return
    if await accounting_callback(callback,store,telegram,settings):
        return
    if await custom_plan_callback(callback,store,telegram,settings):
        return
    root_targets = {'menu:home': 'home', 'menu:plans': 'buy', 'menu:mine': 'orders',
                    'menu:help': 'help', 'menu:support': 'support',
                    **{f'menu:{category}': category for category in PLAN_CATEGORIES}}
    if callback.data in root_targets:
        await telegram.answer_callback(callback.query_id, None, False)
        if await store.claim_support_input('nav:c:'+callback.query_id+':'+callback.data):
            await leave_input_mode(callback.user_id, store, telegram,
                                   REMOVE_KEYBOARD)
            await show_navigation(callback.user_id, root_targets[callback.data], store, telegram, settings, source_callback=callback)
        return
    if await purchase_callback(callback,store,telegram,settings):
        return
    if await receipt_callback(callback,store,telegram,settings):
        return
    if await buyer_callback(callback, store, telegram, settings):
        return
    if await support_callback(callback, store, telegram):
        return
    if await admin_callback(callback, store, telegram, settings):
        return
    if callback.data.startswith("stock:"):
        await process_stock_callback(callback, store, telegram, settings)
        return
    if callback.data.startswith("review:"):
        await process_review(callback, store, telegram, settings)
        return
    if callback.data.startswith('again:'):
        await telegram.answer_callback(callback.query_id, None, False)
        order = await store.get_order(callback.data[6:])
        if not order or order['buyer_id'] != callback.user_id:
            await render_callback(callback, 'سرویس در دسترس نیست.', BACK_PLANS, telegram)
            return
        plan = await store.get_plan(order['plan_id'])
        if plan is None or plan['category'] == 'custom':
            await render_callback(callback, 'همان پلن دیگر در فهرست نیست؛ از فروشگاه انتخاب کنید.', BUY_MENU, telegram)
            return
        menu = plan_actions(plan['id'], plan['available_count'] > 0 or settings.panel is not None,
                            plan['category'] if plan['category'] in PLAN_CATEGORIES else 'plans')
        await render_callback(callback, '🔁 <b>خرید دوباره</b>\n\n' + plan_details(plan)
                              + await discounts.price_line(store, callback.user_id, plan['price_toman']), menu, telegram)
        return
    if callback.data.startswith("plan:"):
        plan_id = numeric_suffix(callback.data, "plan:")
        await telegram.answer_callback(callback.query_id, None, False)
        plan = await store.get_plan(plan_id) if plan_id is not None else None
        if plan is None or plan["category"] == "custom":
            await render_callback(callback, "این پلن پیدا نشد یا دیگر فعال نیست.", BACK_PLANS,telegram)
        else:
            category = plan["category"] if plan["category"] in PLAN_CATEGORIES else "plans"
            await render_callback(callback, plan_details(plan)
                                  + await discounts.price_line(store, callback.user_id, plan['price_toman']),
                                  plan_actions(plan_id, plan["available_count"] > 0, category), telegram)
        return
    await telegram.answer_callback(callback.query_id, "گزینهٔ نامعتبر است.", True)


async def process_delivery(message: dict, store, telegram, settings: Settings) -> None:
    admin_id = message["from"]["id"]
    if not settings.is_admin(admin_id):
        await telegram.send_message(admin_id, "این دستور فقط برای مدیر مجاز است.", None)
        return
    parts = message["text"].split(maxsplit=2)
    message_id = message.get("message_id")
    if len(parts) != 3 or not parts[2].strip() or type(message_id) is not int or message_id <= 0:
        await telegram.send_message(admin_id, "ساختار درست: /deliver شناسه‌سفارش متن‌سرویس", None)
        return
    target=await store.find_order(parts[1])
    if target is None:
        await telegram.send_message(admin_id,'خرید پیدا نشد؛ کد پیگیری را از فهرست سفارش‌ها بردارید.',None)
        return
    order_id, service_text = target['id'], parts[2].strip()
    if len(service_text) > 3000:
        await telegram.send_message(admin_id, "متن سرویس بیش از حد طولانی است.", None)
        return
    order, claimed = await store.claim_delivery(order_id, admin_id, message_id)
    if not claimed:
        await telegram.send_message(admin_id, "این سفارش تأیید نشده یا تحویل آن قبلاً آغاز شده است. هیچ پیامی دوباره ارسال نشد.", None)
        return
    # State is claimed before sending. A webhook retry cannot resend the service.
    await telegram.send_message(
        order["buyer_id"],
        f"📦 <b>سرویس {escape(order_label(order))}</b> · <code>{order_ref(order)}</code>\n\n{escape(service_text)}",
        None,
    )
    if not await store.mark_delivered(order_id, admin_id, message_id):
        raise RuntimeError("Delivery status could not be recorded")
    await telegram.send_message(admin_id, f"✅ سرویس خرید <code>{order_ref(order)}</code> تحویل شد.", None)


BUYER_SHORTCUTS = {
    '🏠 منوی اصلی': 'home', '⚡ خرید اشتراک': 'buy', '💎 اشتراک‌های من': 'orders',
    '👥 زیرمجموعه‌گیری': 'referral', '🎁 دعوت دوستان (دریافت جایزه)': 'referral', '👛 کیف پول': 'wallet', '/referral': 'referral', '/wallet': 'wallet',
    '✦ پشتیبانی': 'support', '✧ راهنما': 'help', '/buy': 'buy', '/help': 'help', '/orders': 'orders',
}
ADMIN_SHORTCUTS = {
    '🔐 ادمین': 'admin', 'ادمین': 'admin',
    '🔐 مدیریت': 'admin', '📦 مدیریت موجودی': 'stock', '📦 موجودی': 'stock',
    '🧾 بررسی پرداخت‌ها': 'review', '⏳ سفارش‌های منتظر موجودی': 'waiting',
    '⚠️ ارسال‌های نیازمند بررسی': 'issues', '✉️ تیکت‌های باز': 'tickets',
    '/admin': 'admin', '/stock': 'stock', '/review': 'review', '/waiting': 'waiting',
    '/issues': 'issues', '/tickets': 'tickets',
}


async def show_navigation(user_id, target, store, telegram, settings, welcome=False,source_callback=None):
    if target == 'home':
        notes = []
        banner = home.BANNERS.get(settings.service_status)
        if banner:
            notes.append(banner)
        if settings.notice:
            notes.append(f'📣 {escape(settings.notice)}')
        if not settings.sales_open:
            notes.append(CLOSED_TEXT)
        trial = settings.trial_enabled and not await store.has_trial(user_id)
        text, menu = await home.screen(user_id, store, settings, trial, '\n\n'.join(notes))
        if not source_callback:  # A typed command may still have an old reply keyboard under it.
            await telegram.send_message(user_id, '👋', REMOVE_KEYBOARD)
        await telegram.send_message(user_id, text, menu)
    elif target == 'buy':
        menu = BUY_MENU
        if settings.trial_enabled and not await store.has_trial(user_id):
            menu = {'inline_keyboard': BUY_MENU['inline_keyboard'][:-1] + [TRIAL_ROW] + BUY_MENU['inline_keyboard'][-1:]}
        if source_callback:
            await render_callback(source_callback, SHOP_TEXT, menu, telegram)
        else:
            await telegram.send_message(user_id, SHOP_TEXT, menu)
    elif target in PLAN_CATEGORIES:
        plans = await store.list_plans(target)
        text = f"<b>{PLAN_CATEGORIES[target]}</b>\n\n" + PLAN_NOTES[target]
        await render_callback(source_callback, text, plans_menu(plans), telegram)
    elif target == 'orders':
        await show_orders(user_id, 0, store, telegram)
    elif target == 'wallet':
        await show_wallet(user_id,store,telegram)
    elif target == 'referral':
        await show_referrals(user_id,store,telegram,settings)
    elif target == 'support':
        await support_home(user_id, store, telegram)
    elif target == 'help':
        await telegram.send_message(user_id, *home_screen())
    elif target == 'admin':
        await admin_home(user_id, store, telegram, typed=source_callback is None, owner=user_id == settings.admin_id)
    elif target == 'stock':
        await show_stock_menu(user_id, store, telegram)
    elif target in ('review', 'waiting', 'issues'):
        await admin_orders_page(user_id, target, 0, store, telegram)
    elif target == 'tickets':
        await admin_tickets_page(user_id, 0, store, telegram)


async def process_shortcut(update, message: dict, store, telegram, settings: Settings) -> bool:
    """Route navigation before input modes; stale updates cannot clear a new mode."""
    user_id = message['from']['id']
    value = message.get('text')
    if not isinstance(value, str):
        return False
    value = value.strip()
    command = private_command(update)
    target = BUYER_SHORTCUTS.get(value) or ADMIN_SHORTCUTS.get(value)
    if command is not None:
        target = 'home' if command.name == '/start' else 'identity'
    if target is None:
        return False
    if value in ADMIN_SHORTCUTS and not settings.is_admin(user_id):
        await telegram.send_message(user_id, 'این بخش فقط برای مدیر است.', None)
        return True
    message_id = message.get('message_id')
    if type(message_id) is not int or message_id <= 0:
        return True
    if not await store.claim_support_input(f'nav:m:{user_id}:{message_id}'):
        return True
    if target == 'identity':
        await telegram.send_message(user_id, reply_text(command), REMOVE_KEYBOARD)
        return True
    await leave_input_mode(user_id, store, telegram, REMOVE_KEYBOARD)
    welcome = command is not None and command.name == '/start'
    if welcome:
        payload=value.split(maxsplit=1)
        match=re.fullmatch(r'r([1-9][0-9]{0,18})',payload[1]) if len(payload)==2 else None
        inviter=await store.register_referral(user_id,int(match.group(1)) if match else None)
        if inviter and await store.claim_referral_notice(user_id,inviter):
            try:
                await telegram.send_message(inviter,
                    f'🎁 <b>یک دوست تازه!</b>\nشناسهٔ <code>{user_id}</code> با لینک شما وارد بات شد. '
                    'از هر خرید و تمدیدش، ۲۰٪ به کیف پول شما می‌آید.',None)
            except Exception:
                pass
    await show_navigation(user_id, target, store, telegram, settings, welcome=welcome)
    return True


BLOCKED_TEXT = 'دسترسی شما به فروشگاه بسته شده است. برای پیگیری با پشتیبانی تماس بگیرید.'
SHOP_TEXT = ('🛍 <b>فروشگاه اشتراک</b>\n\n<blockquote>📦 <b>حجمی</b>: حجم مشخص، یک‌ماهه\n'
             '♾️ <b>نامحدود</b>: بدون سقف حجم، یک‌ماهه\n'
             '🛠 <b>دلخواه</b>: حجم و مدت را خودتان انتخاب می‌کنید</blockquote>\n\n👇 کدام برای شما مناسب است؟')
PLAN_NOTES = {'volume': 'یک‌ماهه؛ زمان از اولین اتصال حساب می‌شود.\n\n👇 چند گیگ می‌خواهید؟',
              'unlimited': 'یک‌ماهه؛ زمان از اولین اتصال حساب می‌شود.\n\n👇 چند نفر استفاده می‌کنند؟'}
CLOSED_TEXT = '⏸ فروش موقتاً بسته است. سرویس‌های فعلی شما کار می‌کنند؛ کمی بعد دوباره سر بزنید.'
SALE_PREFIXES = ('order:create:', 'order:wallet:', 'renew:create:', 'custom:card:', 'custom:wallet:', 'wallet:add', 'buy:ok:', 'again:')


async def process_update(update, store, telegram, settings: Settings) -> bool:
    settings = await apply_overrides(settings, store)
    pressed, typed = callback_query(update), private_message(update)
    sender = pressed.user_id if pressed is not None else typed['from']['id'] if typed else None
    if sender is not None and not settings.is_admin(sender) and await is_blocked(store, sender):
        if pressed is not None:
            await telegram.answer_callback(pressed.query_id, BLOCKED_TEXT, True)
        return True
    if sender is not None:
        await remember(store, (update.get('callback_query') or update.get('message') or {}).get('from'))
    if not settings.clean_chat:
        handled = await handle_update(update, store, telegram, settings)
        if private_message(update):
            await check_photo(private_message(update), store, telegram, settings)
        return handled
    callback, message = callback_query(update), private_message(update)
    actor = callback.user_id if callback is not None else message['from']['id'] if message else None
    screen = ScreenTelegram(telegram, store, actor, callback.message_id if callback is not None else None)
    handled = await handle_update(update, store, screen, settings)
    if message:
        await check_photo(message, store, telegram, settings)
    # Typed input is stored by now; receipt photos stay as the customer's proof.
    if (message and screen.responded and isinstance(message.get('text'), str) and type(message.get('message_id')) is int
            and not await store.support_source(actor, message['message_id'])):  # A conversation stays readable.
        try:
            await telegram.delete_message(actor, message['message_id'])
        except Exception:
            pass
    return handled


async def handle_update(update, store, telegram, settings: Settings) -> bool:
    store.auto_provision = settings.panel is not None
    callback = callback_query(update)
    if callback is not None:
        await process_callback(callback, store, telegram, settings)
        return True
    message = private_message(update)
    if message is None:
        return False
    if await password_typed(message, store, telegram, settings):
        return True
    if await trial_service.name_typed(message, store, telegram, settings):
        return True
    text = message.get("text")
    user_id = message['from']['id']
    message_id=message.get('message_id')
    if type(message_id) is int:
        history=await store.receipt_history_source(user_id,message_id)
        if history:
            handler={'order':process_receipt,'wallet':wallet_photo,'renewal':renewal_photo}[history['kind']]
            await handler(message,store,telegram,settings)
            return True
    if type(message_id) is int and await store.stock_upload_source(user_id,message_id):
        return True
    if type(message_id) is int and await store.purchase_submission(user_id,message_id):
        await purchase_message(message,store,telegram,settings)
        return True
    if type(message_id) is int and await store.custom_volume_seen(user_id,message_id):
        return True
    if type(message_id) is int and await store.receipt_upload_source(user_id,message_id):
        await process_receipt(message,store,telegram,settings)
        return True
    if type(message_id) is int and await store.topup_receipt_source(user_id,message_id):
        await wallet_photo(message,store,telegram,settings)
        return True
    if type(message_id) is int and await store.renewal_receipt_source(user_id,message_id):
        await renewal_photo(message,store,telegram,settings)
        return True
    if await trial_contact(message, store, telegram, settings):
        return True
    if await gift_message(message, store, telegram, settings):
        return True
    if await code_message(message, store, telegram):
        return True
    if text == '/panel' and user_id == settings.admin_id:
        await panel_command(user_id, store, telegram, settings)
        return True
    if await process_shortcut(update, message, store, telegram, settings):
        return True
    if await admin_command(message, store, telegram, settings):
        return True
    if await buyer_command(message, store, telegram):
        return True
    if await accounting_message(message, store, telegram, settings):
        return True
    if await support_message(message, store, telegram, settings):
        return True
    if await wallet_amount_message(message,store,telegram):
        return True
    if await custom_plan_message(message,store,telegram):
        return True
    if await purchase_message(message,store,telegram,settings):
        return True
    if isinstance(text, str) and text.split(maxsplit=1)[0:1] == ["/stock"]:
        if not settings.is_admin(user_id):
            await telegram.send_message(message["from"]["id"], "این بخش فقط برای مدیر است.", None)
            return True
        parts = text.split()
        if text.startswith("/stock disable "):
            try:
                links = parse_links(text[len("/stock disable "):])
                if len(links) != 1 or settings.vault is None:
                    raise ValueError("Invalid stock link")
                disabled = await store.disable_stock_by_fingerprint(
                    settings.vault.fingerprint(links[0]), user_id)
                if disabled:
                    for plan in await store.list_plans():
                        await check_stock_alert(plan['id'],store,telegram,settings)
            except ValueError:
                disabled = False
            finally:
                message_id = message.get("message_id")
                if type(message_id) is int:
                    try:
                        await telegram.delete_message(user_id, message_id)
                    except Exception:
                        pass
            await telegram.send_message(user_id,
                                        "لینک آماده غیرفعال شد." if disabled else "لینک آمادهٔ مطابق پیدا نشد یا ورودی نامعتبر است.",
                                        None)
        elif len(parts) == 1:
            await show_stock_menu(user_id, store, telegram)
        elif len(parts) == 2 and parts[1] == "cancel":
            await store.clear_stock_input(user_id)
            await telegram.send_message(user_id, "افزودن موجودی لغو شد.", None)
        elif len(parts) == 3 and parts[1] == "add" and parts[2].isascii() and parts[2].isdecimal():
            if not await store.claim_support_input(f'stock-begin:m:{user_id}:{message_id}'):
                return True
            if await store.get_plan(int(parts[2])) is not None:
                await leave_input_mode(user_id,store,telegram)
            if await store.set_stock_input(user_id, int(parts[2])):
                await store.clear_interaction(user_id)
                await telegram.send_message(
                    user_id,
                    "لینک‌ها را هر کدام در یک خط یا در فایل .txt بفرستید. /stock cancel برای لغو.\n\n"
                    "پیش از افزودن هر لینک، در 3x-ui برای مشتری جداگانه حجم درست و "
                    "Start After First Use را با مدت پلن تنظیم کنید. بات نمی‌تواند این تنظیم "
                    "یا زمان اولین استفاده را تأیید کند.",
                    stock_exit_markup((await store.get_stock_input(user_id))['session_id']),
                )
            else:
                await telegram.send_message(user_id, "پلن نامعتبر است.", None)
        else:
            await telegram.send_message(user_id, "دستورها: /stock، /stock add شناسه‌پلن، /stock disable لینک، /stock cancel", None)
        return True
    if isinstance(text, str) and text.split(maxsplit=1)[0:1] == ["/deliver"]:
        await process_delivery(message, store, telegram, settings)
        return True
    if settings.is_admin(user_id):
        pending = await store.get_stock_input(user_id)
        if pending is not None and ("document" in message or isinstance(text, str)):
            await process_stock_upload(message, store, telegram, settings, pending["plan_id"])
            return True
    if "photo" in message:
        if await renewal_photo(message,store,telegram,settings):
            return True
        if await wallet_photo(message,store,telegram,settings):
            return True
        awaiting_renewal=await store.db.prepare(
            "SELECT id FROM renewals WHERE buyer_id=? AND status='awaiting_receipt' LIMIT 1"
        ).bind(user_id).first()
        open_topup=await store.open_topup(user_id)
        selected_order_receipt=await store.get_receipt_input(user_id)
        if selected_order_receipt is None and (awaiting_renewal or (open_topup and open_topup['status']=='awaiting_receipt')):
            await telegram.send_message(user_id,
                'برای ثبت این تصویر، اول «ارسال رسید» را در همان خرید، تمدید یا شارژ کیف پول بزنید و عکس را دوباره بفرستید. '
                'این عکس هنوز ثبت نشده است.',BACK_MENU)
            return True
        await process_receipt(message, store, telegram, settings)
        return True
    return await unmatched_text(message, store, telegram, settings)
