"""Privately configure Cloudflare secrets and the Telegram webhook.

Run this in your own interactive terminal. Secret values are read without echo,
kept only in process memory, and never placed in shell arguments or files.
"""

import argparse
import getpass
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
TOKEN_RE = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")
SECRET_RE = re.compile(r"^[A-Za-z0-9_-]{32,256}$")


def telegram_api(token: str, method: str, data: dict | None = None) -> dict:
    payload = None if data is None else json.dumps(data).encode("utf-8")
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="GET" if data is None else "POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as error:
        # An HTTP status is safe to report; the exception URL contains the token.
        raise RuntimeError(f"Telegram API call {method} failed (HTTP {error.code})") from None
    except Exception as error:
        # urllib exceptions can contain the request URL, which embeds the token.
        raise RuntimeError(f"Telegram API call {method} failed ({type(error).__name__})") from None
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError(f"Telegram API call {method} failed")
    return result


def run_pywrangler(*arguments: str, secret: str | None = None) -> None:
    try:
        result = subprocess.run(
            ["uv", "run", "pywrangler", *arguments],
            cwd=ROOT,
            input=None if secret is None else secret + "\n",
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=240,
            check=False,
        )
    except Exception:
        raise RuntimeError(f"pywrangler {' '.join(arguments[:2])} failed") from None
    if result.returncode != 0:
        # Suppress CLI output so unexpected diagnostics cannot reveal a secret.
        raise RuntimeError(f"pywrangler {' '.join(arguments[:2])} failed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker-url", required=True)
    parser.add_argument(
        "--webhook-only",
        action="store_true",
        help="Verify the deployed Worker and register the webhook again without changing Cloudflare secrets",
    )
    args = parser.parse_args()
    parsed = urlparse(args.worker_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path not in ("", "/"):
        parser.error("--worker-url must be the HTTPS Worker base URL")
    worker_url = args.worker_url.rstrip("/")
    webhook_url = worker_url + "/webhook"

    print("Enter the BotFather token. Input is hidden.")
    for attempt in range(3):
        token = getpass.getpass("Bot token: ").strip().strip("\"'")
        if token.lower().startswith("bot") and TOKEN_RE.fullmatch(token[3:]):
            token = token[3:]
        if TOKEN_RE.fullmatch(token):
            break
        if attempt < 2:
            print("Invalid format. Paste only the BotFather token (digits:characters).")
    else:
        raise RuntimeError("Bot token format is invalid")
    bot = telegram_api(token, "getMe").get("result", {})
    print(f"Verified bot: @{bot.get('username', 'unknown')}")
    print("Enter a unique 32-256 character webhook secret (letters, digits, _ or -).")
    for attempt in range(3):
        secret = getpass.getpass("WEBHOOK_SECRET: ").strip().strip("\"'")
        if SECRET_RE.fullmatch(secret):
            break
        if attempt < 2:
            print("Invalid format. Use 32-256 letters, digits, _ or -.")
    else:
        raise RuntimeError("WEBHOOK_SECRET format is invalid")
    if not args.webhook_only:
        run_pywrangler("secret", "put", "TELEGRAM_BOT_TOKEN", secret=token)
        print("Cloudflare bot token secret stored.")
        run_pywrangler("secret", "put", "WEBHOOK_SECRET", secret=secret)
        print("Cloudflare webhook secret stored.")
        run_pywrangler("deploy")
        print("Final Worker deployed.")

    health_request = Request(
        worker_url + "/health",
        headers={"User-Agent": "Mozilla/5.0 (Worker health check)"},
        method="GET",
    )
    for attempt in range(5):
        try:
            with urlopen(health_request, timeout=20) as response:
                health = json.load(response) if response.status == 200 else None
        except Exception:
            health = None
        if health == {"status": "ok"}:
            break
        if attempt < 4:
            time.sleep(3)
    else:
        raise RuntimeError("Worker health check failed")
    print("Remote /health passed.")

    telegram_api(
        token,
        "setWebhook",
        {
            "url": webhook_url,
            "secret_token": secret,
            "allowed_updates": ["message", "callback_query"],
        },
    )
    info = telegram_api(token, "getWebhookInfo").get("result", {})
    if info.get("url") != webhook_url:
        raise RuntimeError("Webhook URL verification failed")
    allowed_updates = info.get("allowed_updates", [])
    if not {"message", "callback_query"}.issubset(set(allowed_updates)):
        raise RuntimeError("Webhook update types verification failed")
    report = {
        "worker_url": worker_url,
        "webhook_url": webhook_url,
        "bot_username": bot.get("username"),
        "webhook_registered": True,
        "allowed_updates": allowed_updates,
        "pending_update_count": info.get("pending_update_count"),
    }
    (ROOT / "setup-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Webhook registered and verified. Send /start and /myid to the bot in a private chat.")
    print(f"Worker: {worker_url}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
