"""Settings edited in the Mini App override the deployed environment values."""
from dataclasses import replace

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _number(low, high):
    def check(value):
        text = str(value).translate(DIGITS).replace(",", "").strip()
        if not text.isascii() or not text.isdecimal() or not low <= int(text) <= high:
            raise ValueError("number out of range")
        return str(int(text))
    return check


def _flag(value):
    return "1" if value in (True, "1", 1) else "0"


def _card(value):
    text = str(value).translate(DIGITS).replace(" ", "").replace("-", "")
    if not text.isascii() or not text.isdecimal() or len(text) != 16:
        raise ValueError("card number must be 16 digits")
    return text


def _text(limit, required=False):
    def check(value):
        text = str(value).strip()
        if len(text) > limit or (required and not text):
            raise ValueError("invalid text")
        return text
    return check


CHECKS = {
    "sales_open": _flag,
    "trial_on": _flag,
    "card_number": _card,
    "card_holder": _text(100, True),
    "notice": _text(300),
    "service_status": lambda value: value if value in ("ok", "degraded", "down") else "ok",
    "trial_mb": _number(50, 10240),
    "cost_per_gb": _number(0, 1_000_000),
    "custom_gb_price": _number(100, 1_000_000),
}


async def stored_settings(store):
    result = await store.db.prepare("SELECT key,value FROM app_settings").bind().run()
    return {row["key"]: row["value"] for row in result.results}


async def apply_overrides(settings, store):
    values = await stored_settings(store)
    if "custom_gb_price" in values:
        store.custom_gb_price = int(values["custom_gb_price"])
    changes = {}
    if "card_number" in values:
        changes["card_number"] = values["card_number"]
    if "card_holder" in values:
        changes["card_holder"] = values["card_holder"]
    if "notice" in values:
        changes["notice"] = values["notice"]
    if "service_status" in values:
        changes["service_status"] = values["service_status"]
    if "cost_per_gb" in values:
        changes["cost_per_gb"] = int(values["cost_per_gb"])
    if "sales_open" in values:
        changes["sales_open"] = values["sales_open"] == "1"
    if "trial_mb" in values:
        changes["trial_mb"] = int(values["trial_mb"])
    if values.get("trial_on") == "0":
        changes["trial_mb"] = 0
    return replace(settings, **changes) if changes else settings


async def save_setting(store, admin_id, key, value):
    if key not in CHECKS:
        raise ValueError("unknown setting")
    value = CHECKS[key](value)
    await store.db.prepare(
        "INSERT INTO app_settings(key,value,updated_by) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET "
        "value=excluded.value,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP"
    ).bind(key, value, admin_id).run()
    return value
