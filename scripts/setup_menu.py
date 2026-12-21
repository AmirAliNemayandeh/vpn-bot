"""Configure Telegram menus using the deployed Worker's existing Secrets.

Cloudflare OAuth authorizes creation of a ten-minute, single-use grant. Its
random token travels only in process memory/stdin and the HTTPS request header.
Neither the bot token nor webhook secret is read, replaced or entered again.
"""
import argparse
import hashlib
import json
import secrets
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

if __package__:
    from .setup_live import run_pywrangler
else:
    from setup_live import run_pywrangler

ROOT = Path(__file__).resolve().parents[1]


def worker_request(worker_url, token):
    curl = shutil.which('curl.exe') or shutil.which('curl')
    if not curl:
        raise RuntimeError('curl is required for secure menu setup')
    # Token is deliberately absent from argv, files and diagnostics.
    config = (f'url = "{worker_url}/admin/menu-config"\n'
              'request = "POST"\n'
              f'header = "X-Menu-Setup-Token: {token}"\n'
              'header = "Content-Type: application/json"\n'
              'data = "{}"\n')
    result = subprocess.run(
        [curl, '--ipv4', '--silent', '--show-error', '--connect-timeout', '10',
         '--max-time', '75', '--config', '-', '--write-out', '\n%{http_code}'],
        input=config, encoding='utf-8', errors='replace', capture_output=True,
        timeout=90, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError('Worker menu setup request failed; no credentials were changed')
    body, _, code = result.stdout.rpartition('\n')
    if code.strip() != '200':
        raise RuntimeError(f'Worker menu setup failed (HTTP {code.strip() if code.strip().isdigit() else "unknown"})')
    try:
        report = json.loads(body)
    except Exception:
        raise RuntimeError('Worker menu setup returned an invalid report') from None
    if report.get('commands_verified') is not True or report.get('menu_buttons_verified') is not True:
        raise RuntimeError('Telegram menu verification failed')
    return report


def setup(worker_url):
    parsed = urlparse(worker_url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment
            or any(ch in worker_url for ch in ('"', '\\', '\n', '\r'))):
        raise ValueError('Use the public HTTPS Worker base URL')
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode('ascii')).hexdigest()
    job_id = uuid4().hex
    private_dir = ROOT / '.private'
    private_dir.mkdir(exist_ok=True)
    sql_path = private_dir / f'menu-setup-{job_id}.sql'
    try:
        # File contains only a verifier, never the authorization token or bot token.
        sql_path.write_text(
            "INSERT INTO menu_setup_jobs(id,token_digest,expires_at) "
            f"VALUES('{job_id}','{digest}',unixepoch()+600);\n", encoding='utf-8')
        run_pywrangler('d1', 'execute', 'telegram-vpn-bot-python', '--remote', '--file', str(sql_path))
    finally:
        sql_path.unlink(missing_ok=True)
    report = worker_request(worker_url.rstrip('/'), token)
    print('Telegram command scopes and Menu buttons registered and verified.')
    print(f"Buyer commands: {report['buyer_command_count']}; admin commands: {report['admin_command_count']}.")
    if 'admin_chat_count' in report:
        print(f"Configured administrator chats verified: {report['admin_chat_count']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker-url', required=True)
    args = parser.parse_args()
    try:
        setup(args.worker_url)
    except Exception as error:
        # Never print arbitrary curl/subprocess/URL exceptions.
        print(str(error) if isinstance(error, (RuntimeError, ValueError)) else 'Menu setup failed safely.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
