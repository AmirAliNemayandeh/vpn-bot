"""Create the inventory AES key once and store it as a Cloudflare Secret.

On Windows, an encrypted DPAPI recovery copy is kept locally, tied to this
Windows account. Plaintext never appears in a command argument or output.
"""

import re
import secrets
import subprocess
import sys
from pathlib import Path

from setup_live import run_pywrangler


ROOT = Path(__file__).resolve().parents[1]
BACKUP = ROOT / ".private" / "inventory-key.dpapi"


def secret_exists() -> bool:
    try:
        result = subprocess.run(
            ["uv", "run", "pywrangler", "secret", "list"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, check=False,
        )
    except Exception:
        raise RuntimeError("Could not check Cloudflare Secrets") from None
    if result.returncode != 0:
        raise RuntimeError("Could not check Cloudflare Secrets")
    return re.search(r'"name"\s*:\s*"INVENTORY_MASTER_KEY"', result.stdout) is not None


def dpapi_backup(key: str) -> None:
    if sys.platform != "win32":
        raise RuntimeError("Automatic key backup requires Windows; configure a key from a password manager")
    if BACKUP.exists():
        raise RuntimeError("Encrypted inventory key backup already exists; refusing key rotation")
    script = (
        "$value = [Console]::In.ReadLine(); "
        "$secure = ConvertTo-SecureString -String $value -AsPlainText -Force; "
        "ConvertFrom-SecureString -SecureString $secure"
    )
    try:
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
            input=key + "\n", capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30, check=False,
        )
    except Exception:
        raise RuntimeError("Could not create encrypted key backup") from None
    value = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"[0-9a-fA-F]{100,}", value):
        raise RuntimeError(
            f"Could not create encrypted key backup (exit {result.returncode}, "
            f"output length {len(value)}, diagnostic length {len(result.stderr)})"
        )
    BACKUP.parent.mkdir(exist_ok=True)
    BACKUP.write_text(value + "\n", encoding="ascii")


def main() -> int:
    if secret_exists():
        print("Inventory key already exists in Cloudflare Secrets; no change made.")
        return 0
    key = secrets.token_urlsafe(32)
    dpapi_backup(key)
    run_pywrangler("secret", "put", "INVENTORY_MASTER_KEY", secret=key)
    print("Inventory key stored as a Cloudflare Secret. Encrypted local recovery copy saved under .private/.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
