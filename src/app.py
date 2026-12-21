"""Cloudflare Python Worker HTTP adapter."""

from hmac import compare_digest
from urllib.parse import urlparse

from workers import Response, fetch

from bot import valid_webhook_secret
from panel import PanelAPI, PanelError
from service import process_update, settings_from_env
from store import Store
from telegram_api import TelegramAPI
from menu_setup import configure_from_grant


class Telegram(TelegramAPI):
    def __init__(self, token: str):
        super().__init__(token, fetch)


async def handle_request(request, env):
    path = urlparse(request.url).path
    if path == '/admin/menu-config':
        if request.method != 'POST':
            return Response('Method Not Allowed', status=405)
        try:
            code, report = await configure_from_grant(request, env, Telegram(str(env.TELEGRAM_BOT_TOKEN)))
        except Exception:
            return Response.json({'error': 'menu_setup_failed'}, status=503)
        return Response.json(report, status=code)
    if path == "/admin/panel-probe":
        if request.method != "POST":
            return Response("Method Not Allowed", status=405)
        try:
            key = str(env.PANEL_PROBE_KEY).strip()
            supplied = request.headers.get("X-Panel-Probe-Key")
        except Exception:
            return Response.json({"error": "probe_unavailable"}, status=503)
        if not key or not isinstance(supplied, str) or not compare_digest(supplied, key):
            return Response("Forbidden", status=403)
        try:
            panel = PanelAPI(str(env.PANEL_BASE_URL), str(env.PANEL_API_TOKEN), fetch)
            inbounds = await panel.list_inbounds()
        except PanelError as error:
            return Response.json({"error": error.code}, status=502)
        except Exception:
            return Response.json({"error": "probe_failed"}, status=502)
        return Response.json({"inbounds": inbounds})
    if path == "/health":
        if request.method != "GET":
            return Response("Method Not Allowed", status=405)
        try:
            for table in ("users", "plans", "orders", "inventory_items", "admin_stock_input",
                          "order_events", "support_tickets", "support_messages", "interaction_state",
                          "stock_alert_state", "support_input_actions", "menu_setup_jobs",
                          "admin_notifications", "purchase_drafts", "purchase_inputs", "custom_plan_inputs",
                          "purchase_submissions", "receipt_inputs", "receipt_uploads", "stock_uploads",
                          "wallet_accounts", "wallet_transactions", "wallet_topups", "wallet_amount_inputs",
                          "wallet_receipt_inputs", "renewals", "renewal_receipt_inputs", "payment_receipt_history"):
                await env.DB.prepare(f"SELECT 1 FROM {table} LIMIT 1").run()
        except Exception:
            return Response.json({"status": "unavailable"}, status=503)
        return Response.json({"status": "ok"})

    if path != "/webhook":
        return Response("Not Found", status=404)
    if request.method != "POST":
        return Response("Method Not Allowed", status=405)
    try:
        expected_secret = str(env.WEBHOOK_SECRET)
        bot_token = str(env.TELEGRAM_BOT_TOKEN)
    except Exception:
        return Response("Service Unavailable", status=503)
    provided_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    if not valid_webhook_secret(provided_secret, expected_secret):
        return Response("Forbidden", status=403)
    try:
        settings = settings_from_env(env)
    except Exception:
        return Response("Service Unavailable", status=503)
    try:
        update = await request.json()
    except Exception:
        return Response("Bad Request", status=400)
    try:
        await process_update(update, Store(env.DB), Telegram(bot_token), settings)
    except ValueError:
        return Response("Bad Request", status=400)
    except Exception:
        # Telegram retries non-2xx webhook responses. Never include secrets or updates.
        return Response("Service Unavailable", status=503)
    return Response.json({"ok": True})
