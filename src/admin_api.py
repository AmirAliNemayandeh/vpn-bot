"""Owner tools behind the Mini App's signed-in API. Callers must already be checked as admins."""
import base64
import time
import club
import reseller
import ratings
from user_names import fill_missing
from discounts import list_codes, save_code, set_active
from wallet import referral_link
from broadcast import create_broadcast, deliver, progress, segment_sizes
from user_profile import gift_wallet, search_users, set_blocked, user_profile
from html import escape
from uuid import uuid4

from shop_settings import DIGITS, apply_overrides, save_setting, stored_settings
from support import send_support_row
from ui_state import leave_input_mode

GIB = 1024 ** 3
SETTING_NAMES = {"sales_open": "فروش", "trial_on": "اکانت تست", "card_number": "شماره کارت", "card_holder": "نام صاحب کارت",
                 "notice": "اطلاعیه", "trial_mb": "حجم اکانت تست", "cost_per_gb": "هزینهٔ هر گیگ", "custom_gb_price": "قیمت هر گیگ دلخواه", "service_status": "وضعیت سرویس"}


async def rows(store, query, *args):
    result = await store.db.prepare(query).bind(*args).run()
    return [dict(row) for row in result.results]


async def log(store, admin_id, detail):
    await store.db.prepare("INSERT INTO admin_log(admin_id,detail) VALUES(?,?)").bind(admin_id, detail[:300]).run()


def _unique_source():
    # Chat messages have positive ids, so panel entries use negative ones.
    return -int(time.time() * 1000)


def _amount(value, low=1, high=10_000_000_000):
    text = str(value).translate(DIGITS).replace(",", "").strip()
    if not text.isascii() or not text.isdecimal() or not low <= int(text) <= high:
        raise ValueError("invalid number")
    return int(text)


async def overview(admin_id, store, settings):
    stored = await stored_settings(store)
    counts = (await rows(store,
        "SELECT (SELECT COUNT(*) FROM users) AS users,"
        "(SELECT COUNT(*) FROM orders WHERE status='delivered') AS services,"
        "(SELECT COUNT(*) FROM orders WHERE created_at>=date('now') AND status NOT IN ('awaiting_receipt','rejected')) AS today,"
        "(SELECT COUNT(*) FROM trial_accounts) AS trials"))[0]
    receipts = await rows(store,
        "SELECT 'order' AS kind,id,buyer_id AS user,amount_toman AS amount,plan_name AS title,display_name AS name,created_at "
        "FROM orders WHERE status='pending_review' UNION ALL "
        "SELECT 'topup',id,user_id,amount_toman,'شارژ کیف پول',NULL,created_at FROM wallet_topups WHERE status='pending_review' UNION ALL "
        "SELECT 'renewal',r.id,r.buyer_id,r.amount_toman,'تمدید '||o.plan_name,o.display_name,r.created_at "
        "FROM renewals r JOIN orders o ON o.id=r.order_id WHERE r.status='pending_review' "
        "ORDER BY created_at LIMIT 30")
    todo = await rows(store,
        "SELECT 'delivery' AS kind,id,buyer_id AS user,plan_name AS title,display_name AS name FROM orders "
        "WHERE status='approved' AND cancelled_at IS NULL UNION ALL "
        "SELECT 'renewal',r.id,r.buyer_id,'تمدید '||o.plan_name,o.display_name FROM renewals r "
        "JOIN orders o ON o.id=r.order_id WHERE r.status='payment_verified' LIMIT 30")
    return {"codes": await list_codes(store), 
        "counts": counts,
        "receipts": receipts,
        "todo": todo,
        "tickets": await rows(store,
            "SELECT t.id,t.buyer_id AS user,t.created_at,"
            "(SELECT body FROM support_messages m WHERE m.ticket_id=t.id ORDER BY created_at DESC,rowid DESC LIMIT 1) AS last,"
            "(SELECT direction FROM support_messages m WHERE m.ticket_id=t.id ORDER BY created_at DESC,rowid DESC LIMIT 1) AS direction "
            "FROM support_tickets t WHERE t.status='open' ORDER BY t.created_at LIMIT 30"),
        "plans": await rows(store,
            "SELECT id,name,price_toman AS price,duration_days AS days,volume_gb AS volume,category,active "
            "FROM plans WHERE category!='custom' ORDER BY active DESC,category,volume_gb,id"),
        "settings": {
            "sales_open": settings.sales_open,
            "trial_on": settings.trial_mb > 0,
            "trial_mb": settings.trial_mb or int(stored.get("trial_mb", 200)),
            "card_number": settings.card_number,
            "card_holder": settings.card_holder,
            "notice": settings.notice,
            "service_status": settings.service_status,
            "cost_per_gb": settings.cost_per_gb,
            "custom_gb_price": int(stored.get("custom_gb_price", 6000)),
            "panel": settings.panel is not None,
        },
        "entries": await rows(store,
            "SELECT id,kind,amount_toman AS amount,title,created_at FROM accounting_entries "
            "WHERE voided_at IS NULL ORDER BY created_at DESC,rowid DESC LIMIT 20"),
        "log": await rows(store, "SELECT admin_id,detail,created_at FROM admin_log ORDER BY id DESC LIMIT 15"),
    }


async def receipt_image(kind, item_id, store, telegram):
    table = {"order": "orders", "topup": "wallet_topups", "renewal": "renewals"}[kind]
    found = await rows(store, f"SELECT receipt_file_id AS file FROM {table} WHERE id=?", item_id)
    if not found or not found[0]["file"]:
        raise ValueError("no receipt")
    content = await telegram.download_photo(found[0]["file"])
    return {"image": "data:image/jpeg;base64," + base64.b64encode(content).decode()}


async def _press(admin_id, data, store, telegram, settings):
    """Run the same button the bot offers, so both places share one set of rules."""
    from service import process_update
    await process_update({"callback_query": {
        "id": "app-" + uuid4().hex, "data": data, "from": {"id": admin_id},
        "message": {"chat": {"id": admin_id, "type": "private"}}}}, store, telegram, settings)


async def decide(admin_id, kind, item_id, decision, store, telegram, settings):
    approve = decision == "approve"
    if decision not in ("approve", "reject"):
        raise ValueError("invalid decision")
    if kind == "order":
        if approve:
            await store.prompt_approval(item_id)
        await _press(admin_id, f"review:{'confirm' if approve else 'reject'}:{item_id}", store, telegram, settings)
        current = await store.get_order(item_id)
    elif kind == "topup":
        if approve:
            await store.prompt_topup_approval(item_id)
        await _press(admin_id, f"wallet:admin:{'confirm' if approve else 'reject'}:{item_id}", store, telegram, settings)
        current = await store.get_topup(item_id)
    elif kind == "renewal":
        if approve:
            await store.prompt_renewal_payment(item_id)
        await _press(admin_id, f"renew:admin:{'confirm' if approve else 'reject'}:{item_id}", store, telegram, settings)
        current = await store.get_renewal(item_id)
    else:
        raise ValueError("unknown kind")
    if current is None or current["status"] == "pending_review":
        raise ValueError("not decided")
    await log(store, admin_id, f"{'تأیید' if approve else 'رد'} رسید {item_id[:8]}")


async def save_plan(admin_id, plan, store):
    name = str(plan.get("name", "")).strip()
    category = plan.get("category")
    if not name or len(name) > 60 or category not in ("volume", "unlimited", "legacy"):
        raise ValueError("invalid plan")
    price = _amount(plan.get("price"), 1, 1_000_000_000)
    days = _amount(plan.get("days"), 1, 3650)
    volume = 1 if category == "unlimited" else _amount(plan.get("volume"), 1, 100_000)
    active = 1 if plan.get("active") else 0
    plan_id = plan.get("id")
    if plan_id is None:
        # Ids below the custom range, so bot buttons stay short and unambiguous.
        plan_id = (await rows(store, "SELECT COALESCE(MAX(id),0)+1 AS id FROM plans WHERE id<1000000000"))[0]["id"]
        await store.db.prepare(
            "INSERT INTO plans(id,name,price_toman,duration_days,volume_gb,category,active) VALUES(?,?,?,?,?,?,?)"
        ).bind(plan_id, name, price, days, volume, category, active).run()
    else:
        result = await store.db.prepare(
            "UPDATE plans SET name=?,price_toman=?,duration_days=?,volume_gb=?,category=?,active=? "
            "WHERE id=? AND category!='custom'"
        ).bind(name, price, days, volume, category, active, _amount(plan_id)).run()
        if not result.meta.changes:
            raise ValueError("plan not found")
    await log(store, admin_id, f"پلن «{name}»: {price:,} تومان، {'فعال' if active else 'خاموش'}")


async def ticket(ticket_id, store):
    return {"messages": await rows(store,
        "SELECT direction,body,photo_file_id IS NOT NULL AS photo,created_at FROM support_messages "
        "WHERE ticket_id=? ORDER BY created_at,rowid LIMIT 100", ticket_id)}


async def reply_ticket(admin_id, ticket_id, text, store, telegram, settings):
    text = str(text).strip()
    found = await store.get_ticket(ticket_id)
    if not found or found["status"] != "open" or not 0 < len(text) <= 3000:
        raise ValueError("cannot reply")
    await leave_input_mode(admin_id, store, telegram)
    await store.set_interaction(admin_id, "admin_reply", ticket_id)
    state = await store.get_interaction(admin_id)
    row = await store.record_support(admin_id, _unique_source(), state, text, None, uuid4().hex[:16].upper())
    if not row:
        await store.clear_interaction(admin_id)
        raise ValueError("cannot reply")
    await send_support_row(row, store, telegram, settings)


async def handle_admin(admin_id, payload, store, telegram, settings):
    op = payload.get("op")
    if op == "overview":
        result = await overview(admin_id, store, settings)
        try:
            result["bot_link"] = (await referral_link(admin_id, telegram, settings)).split("?")[0]
        except Exception as error:
            print("bot link failed:", type(error).__name__)
            result["bot_link"] = None
        result["rating"] = await ratings.summary(store)
        if admin_id == settings.admin_id:
            cfg = await club.config(store)
            sizes = [0] * (len(cfg["tiers"]) + 1)
            # Level sizes are for the owner's eyes; a few hundred buyers is the scale here.
            for row in await rows(store, "SELECT DISTINCT buyer_id FROM orders WHERE status IN "
                                  "('approved','delivery_started','delivered') LIMIT 500"):
                total = await club.spent(store, row["buyer_id"])
                sizes[sum(1 for t in cfg["tiers"] if total >= t["from"])] += 1
            result["growth"] = dict(cfg, sizes=sizes[1:])
        return result
    if op == "growth":
        if admin_id != settings.admin_id:
            raise ValueError("owner only")
        await club.save(store, admin_id, payload.get("settings") or {})
        await log(store, admin_id, "تغییر تنظیمات باشگاه و خودکارها")
        return {"ok": True}
    if op == "code_save":
        code = await save_code(store, admin_id, payload)
        await log(store, admin_id, f"کد تخفیف {code}")
        return {"ok": True, "code": code}
    if op == "code_state":
        await set_active(store, payload.get("code"), payload.get("on") is True)
        await log(store, admin_id, f"{'روشن' if payload.get('on') is True else 'خاموش'} کردن کد تخفیف")
        return {"ok": True}
    if op == "users":
        people = await search_users(store, payload.get("term"))
        await fill_missing(store, telegram, people)
        return {"users": people}
    if op == "user":
        found = await user_profile(store, payload.get("id"))
        found["reseller"] = await reseller.percent_of(store, found["id"])
        found["owner"] = admin_id == settings.admin_id
        return found
    if op == "resellers":
        return {"resellers": await reseller.listing(store), "owner": admin_id == settings.admin_id}
    if op == "reseller_detail":
        return await reseller.detail(store, payload.get("id"))
    if op == "reseller":
        if admin_id != settings.admin_id:
            raise ValueError("owner only")
        user = (await user_profile(store, payload.get("id")))["id"]
        percent = await reseller.set_percent(store, user, payload.get("percent") or 0)
        await log(store, admin_id, f"نمایندگی {user}: {percent}٪")
        try:
            await telegram.send_message(user, f"🤝 شما نمایندهٔ فروش شدید؛ خرید از کیف پول {percent}٪ تخفیف دارد." if percent
                                        else "نمایندگی فروش شما غیرفعال شد.", None)
        except Exception as error:
            print("reseller notice failed:", type(error).__name__)
        return {"percent": percent}
    if op == "broadcasts":
        return {"segments": await segment_sizes(store, settings), "recent": await progress(store)}
    if op == "gift":
        amount = await gift_wallet(store, admin_id, payload.get("id"), payload.get("amount"))
        await log(store, admin_id, f"هدیهٔ {amount:,} تومان به {int(payload.get('id'))}")
        try:
            await telegram.send_message(int(payload.get("id")), f"🎁 <b>{amount:,} تومان هدیه</b> به کیف پول شما اضافه شد.", None)
        except Exception as error:
            print("gift notice failed:", type(error).__name__)
        return await user_profile(store, payload.get("id"))
    if op == "block":
        await set_blocked(store, admin_id, payload.get("id"), payload.get("blocked") is True, settings)
        await log(store, admin_id, f"{'مسدود' if payload.get('blocked') is True else 'رفع مسدودی'} {int(payload.get('id'))}")
        return await user_profile(store, payload.get("id"))
    if op == "broadcast":
        await create_broadcast(store, admin_id, payload.get("segment"), payload.get("text"), settings)
        await log(store, admin_id, "پیام همگانی")
        await deliver(store, telegram)
        return {"segments": await segment_sizes(store, settings), "recent": await progress(store)}
    if op == "receipt":
        return await receipt_image(payload.get("kind"), str(payload.get("id")), store, telegram)
    if op == "ticket":
        return await ticket(str(payload.get("id")), store)
    if op == "set":
        key = payload.get("key")
        value = await save_setting(store, admin_id, key, payload.get("value"))
        shown = ("روشن" if value == "1" else "خاموش") if key in ("sales_open", "trial_on") else (
            f"…{value[-4:]}" if key == "card_number" else value[:80] or "خالی")
        await log(store, admin_id, f"{SETTING_NAMES[key]}: {shown}")
        if key in ("card_number", "card_holder"):
            # Money goes to this card, so every owner hears about a change.
            fresh = await apply_overrides(settings, store)
            for other in fresh.admin_ids:
                try:
                    await telegram.send_message(other,
                        "⚠️ <b>کارت دریافت وجه تغییر کرد</b>\n"
                        f"<code>{escape(fresh.card_number)}</code>\n{escape(fresh.card_holder)}\n"
                        f"توسط <code>{admin_id}</code>", None)
                except Exception:
                    pass
    elif op == "plan":
        await save_plan(admin_id, payload.get("plan") or {}, store)
    elif op == "decide":
        await decide(admin_id, payload.get("kind"), str(payload.get("id")), payload.get("decision"),
                     store, telegram, settings)
    elif op == "deliver":
        await _press(admin_id, f"review:confirm:{payload.get('id')}", store, telegram, settings)
    elif op == "renewal_retry":
        await _press(admin_id, f"renew:admin:auto:{payload.get('id')}", store, telegram, settings)
    elif op == "renewal_done":
        renewal_id = str(payload.get("id"))
        await store.prompt_renewal_completion(renewal_id)
        await _press(admin_id, f"renew:admin:finish:{renewal_id}", store, telegram, settings)
    elif op == "reply":
        await reply_ticket(admin_id, str(payload.get("id")), payload.get("text"), store, telegram, settings)
    elif op == "close":
        if not await store.close_ticket(str(payload.get("id")), admin_id):
            raise ValueError("cannot close")
    elif op == "entry":
        kind, title = payload.get("kind"), str(payload.get("title", "")).strip()[:200]
        if kind not in ("expense", "settlement"):
            raise ValueError("invalid kind")
        amount = _amount(payload.get("amount"))
        await store.add_accounting_entry(admin_id, _unique_source(), kind, amount,
                                         title or ("هزینه" if kind == "expense" else "تسویه"))
        await log(store, admin_id, f"{'هزینه' if kind == 'expense' else 'تسویه'} {amount:,} تومان")
    elif op == "void":
        if not await store.void_accounting_entry(str(payload.get("id")), admin_id):
            raise ValueError("already void")
        await log(store, admin_id, "ابطال یک ثبت مالی")
    else:
        raise ValueError("unknown operation")
    return {"ok": True}
