"""Store panel credentials as Cloudflare Secrets and probe from the Worker.

Run interactively in your own PowerShell. Inputs never become command arguments
or files. The panel API itself is contacted only by the deployed Worker.
"""

import argparse
import getpass
import json
import re
import secrets
import sys
from ipaddress import ip_address
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from setup_live import run_pywrangler


ROOT = Path(__file__).resolve().parents[1]


def _https_url(value: str, *, allow_path: bool) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise RuntimeError("Invalid HTTPS URL") from None
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or
            (port is not None and not 1 <= port <= 65535) or
            (not allow_path and parsed.path not in ("", "/"))):
        raise RuntimeError("Invalid HTTPS URL")
    if allow_path:
        try:
            ip_address(parsed.hostname)
        except ValueError:
            pass
        else:
            raise RuntimeError("Panel URL must use a DNS hostname for Cloudflare Workers")
    return value.rstrip("/")


def _worker_url() -> str:
    try:
        report = json.loads((ROOT / "setup-report.json").read_text(encoding="utf-8"))
        return _https_url(report["worker_url"], allow_path=False)
    except Exception:
        raise RuntimeError("Worker URL missing: run scripts/setup_live.py first") from None


def _probe(worker_url: str, key: str) -> list[dict]:
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, msg, headers, newurl):
            return None

    request = Request(worker_url + "/admin/panel-probe",
                      data=b"", method="POST",
                      headers={"X-Panel-Probe-Key": key,
                               "Content-Type": "application/json",
                               "User-Agent": "Mozilla/5.0 (Worker panel probe)"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            body = json.load(response)
    except HTTPError as error:
        status = error.code
        try:
            body = json.load(error)
            code = body.get("error", "http_error")
            if not isinstance(code, str) or not re.fullmatch(
                r"(?:http_[1-5][0-9][0-9]|invalid_panel_url|invalid_api_token|"
                r"tls_error|timeout|connection_error|request_error|invalid_json|"
                r"invalid_response|inbound_list_failed|probe_failed|token_scope_denied|"
                r"worker_ip_target_unsupported|"
                r"edge_403|html_403|api_403)", code
            ):
                code = "http_error"
        except Exception:
            code = "http_error"
        raise RuntimeError(f"Worker panel probe failed (Worker HTTP {status}; {code})") from None
    except Exception:
        raise RuntimeError("Worker panel probe request failed") from None
    rows = body.get("inbounds") if isinstance(body, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) and
        set(row) == {"id", "name", "protocol", "enabled"} for row in rows):
        raise RuntimeError("Worker panel probe returned an unexpected response")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reprobe", action="store_true",
                      help="Retest using already stored panel secrets")
    mode.add_argument("--update-url", action="store_true",
                      help="Replace only the panel URL and retest with the stored API token")
    args = parser.parse_args()
    worker_url = _worker_url()
    if not args.reprobe:
        print("Enter the full HTTPS panel URL. Input is hidden.")
        panel_url = _https_url(getpass.getpass("PANEL_BASE_URL: ").strip(), allow_path=True)
        if not args.update_url:
            print("Enter the 3x-ui API token. Input is hidden.")
            token = getpass.getpass("PANEL_API_TOKEN: ").strip()
            if not token or "\r" in token or "\n" in token:
                raise RuntimeError("Invalid API token")
        run_pywrangler("secret", "put", "PANEL_BASE_URL", secret=panel_url)
        print("Panel URL secret stored.")
        if not args.update_url:
            run_pywrangler("secret", "put", "PANEL_API_TOKEN", secret=token)
            print("Panel API token secret stored.")
    key = secrets.token_urlsafe(32)
    run_pywrangler("secret", "put", "PANEL_PROBE_KEY", secret=key)
    print("Probe key secret stored.")
    run_pywrangler("deploy")
    print("Worker deployed. Checking panel connection from the Worker...")
    inbounds = _probe(worker_url, key)
    print("Read-only panel probe passed. Inbounds (ID, name, type, enabled):")
    for row in inbounds:
        print(f"{row['id']} | {row['name']} | {row['protocol']} | {row['enabled']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
