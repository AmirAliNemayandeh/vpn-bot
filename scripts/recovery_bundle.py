"""Create and verify a portable, passphrase-encrypted recovery bundle.

The bundle contains the existing inventory key and a D1 SQL export. Secrets
enter only through DPAPI/hidden prompts and are never written as plaintext by
this program except the short-lived Wrangler SQL export in .private/.
"""

import argparse
import base64
import getpass
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / ".private"
DPAPI_FILE = PRIVATE / "inventory-key.dpapi"
FORMAT = "telegram-vpn-recovery-v1"
DATABASE = "telegram-vpn-bot-python"
MAX_BUNDLE_BYTES = 100 * 1024 * 1024
SCRYPT_N = 1 << 15


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _valid_key(key: str) -> bool:
    try:
        return len(_unb64(key)) == 32 and re.fullmatch(r"[A-Za-z0-9_-]{43}", key) is not None
    except Exception:
        return False


def read_dpapi_key(blob: str) -> str:
    """Decrypt under the current Windows account, keeping plaintext in pipes/memory."""
    if sys.platform != "win32":
        raise RuntimeError("DPAPI recovery requires the original Windows account")
    script = (
        "$encrypted = [Console]::In.ReadToEnd().Trim(); "
        "$secure = ConvertTo-SecureString -String $encrypted; "
        "$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure); "
        "try { [Console]::Out.Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)) } "
        "finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }"
    )
    try:
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
            input=blob, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30, check=False,
        )
    except Exception:
        raise RuntimeError("Local DPAPI backup could not be read") from None
    key = result.stdout.strip()
    if result.returncode != 0 or not _valid_key(key):
        raise RuntimeError("Local DPAPI backup could not be read")
    return key


def validate_sql(sql: bytes) -> None:
    if not sql or len(sql) > MAX_BUNDLE_BYTES:
        raise RuntimeError("D1 export is empty or too large")
    try:
        connection = sqlite3.connect(":memory:")
        connection.set_authorizer(
            lambda action, *_: sqlite3.SQLITE_DENY
            if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH)
            else sqlite3.SQLITE_OK
        )
        connection.executescript(sql.decode("utf-8-sig"))
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"users", "plans", "orders", "inventory_items", "admin_stock_input"}.issubset(tables):
            raise ValueError("Missing tables")
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Invalid SQLite data")
    except Exception:
        raise RuntimeError("D1 export did not pass an in-memory restore check") from None
    finally:
        try:
            connection.close()
        except UnboundLocalError:
            pass


def _derive(passphrase: str, salt: bytes) -> bytes:
    if not passphrase:
        raise RuntimeError("Passphrase is required")
    return Scrypt(salt=salt, length=32, n=SCRYPT_N, r=8, p=1).derive(
        passphrase.encode("utf-8"))


def encrypt_bundle(key: str, sql: bytes, passphrase: str) -> bytes:
    if not _valid_key(key):
        raise RuntimeError("Inventory key backup is invalid")
    validate_sql(sql)
    salt, nonce = os.urandom(16), os.urandom(12)
    plaintext = json.dumps({"inventory_key": key, "d1_sql": _b64(sql)},
                           separators=(",", ":")).encode("utf-8")
    ciphertext = AESGCM(_derive(passphrase, salt)).encrypt(
        nonce, plaintext, FORMAT.encode("ascii"))
    return (json.dumps({"format": FORMAT, "kdf": "scrypt", "n": SCRYPT_N,
                        "r": 8, "p": 1, "salt": _b64(salt), "nonce": _b64(nonce),
                        "ciphertext": _b64(ciphertext)}, separators=(",", ":")) + "\n").encode("ascii")


def decrypt_bundle(bundle: bytes, passphrase: str) -> tuple[str, bytes]:
    try:
        if len(bundle) > MAX_BUNDLE_BYTES * 2:
            raise ValueError()
        item = json.loads(bundle)
        if (item["format"] != FORMAT or item["kdf"] != "scrypt" or
                item["n"] != SCRYPT_N or item["r"] != 8 or item["p"] != 1):
            raise ValueError()
        salt, nonce = _unb64(item["salt"]), _unb64(item["nonce"])
        if len(salt) != 16 or len(nonce) != 12:
            raise ValueError()
        plain = AESGCM(_derive(passphrase, salt)).decrypt(
            nonce, _unb64(item["ciphertext"]), FORMAT.encode("ascii"))
        payload = json.loads(plain)
        key, sql = payload["inventory_key"], _unb64(payload["d1_sql"])
        if not _valid_key(key):
            raise ValueError()
        validate_sql(sql)
        return key, sql
    except Exception:
        raise RuntimeError("Recovery bundle verification failed") from None


def export_d1() -> bytes:
    PRIVATE.mkdir(exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="d1-export-", suffix=".sql", dir=PRIVATE)
    os.close(fd)
    try:
        result = subprocess.run(
            ["uv", "run", "pywrangler", "d1", "export", DATABASE, "--remote",
             "--skip-confirmation", "--output", path],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=240, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError("D1 export failed")
        sql = Path(path).read_bytes()
        validate_sql(sql)
        return sql
    except subprocess.TimeoutExpired:
        raise RuntimeError("D1 export timed out") from None
    finally:
        Path(path).unlink(missing_ok=True)


def _new_passphrase() -> str:
    print("Enter a unique, password-manager-generated passphrase (at least 24 characters). Input is hidden.")
    first = getpass.getpass("Recovery passphrase: ")
    second = getpass.getpass("Repeat passphrase: ")
    if len(first) < 24 or first != second:
        raise RuntimeError("Passphrase is too short or entries differ")
    return first


def create(output: Path) -> None:
    if output.exists():
        raise RuntimeError("Output already exists; refusing to overwrite a backup")
    if not DPAPI_FILE.is_file():
        raise RuntimeError("Local DPAPI backup is missing")
    key = read_dpapi_key(DPAPI_FILE.read_text(encoding="ascii"))
    passphrase = _new_passphrase()
    sql = export_d1()
    data = encrypt_bundle(key, sql, passphrase)
    decrypt_bundle(data, passphrase)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(data)
    print(f"Encrypted recovery bundle created and verified: {output}")
    print("Copy this file off this device. Keep the passphrase separately in a password manager.")


def verify(path: Path) -> None:
    if not path.is_file():
        raise RuntimeError("Recovery bundle file was not found")
    passphrase = getpass.getpass("Recovery passphrase: ")
    decrypt_bundle(path.read_bytes(), passphrase)
    print("Recovery bundle passed decryption and in-memory D1 restore checks.")


def restore_secret(path: Path) -> None:
    """Use only after loss of the original Worker Secret; never rotate it here."""
    if not path.is_file():
        raise RuntimeError("Recovery bundle file was not found")
    try:
        listed = subprocess.run(
            ["uv", "run", "pywrangler", "secret", "list"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, check=False,
        )
    except Exception:
        raise RuntimeError("Could not check Cloudflare Secrets") from None
    if listed.returncode != 0:
        raise RuntimeError("Could not check Cloudflare Secrets")
    if re.search(r'"name"\s*:\s*"INVENTORY_MASTER_KEY"', listed.stdout):
        raise RuntimeError("Inventory Secret already exists; refusing to replace it")
    passphrase = getpass.getpass("Recovery passphrase: ")
    key, _ = decrypt_bundle(path.read_bytes(), passphrase)
    try:
        result = subprocess.run(
            ["uv", "run", "pywrangler", "secret", "put", "INVENTORY_MASTER_KEY"],
            cwd=ROOT, input=key + "\n", text=True, encoding="utf-8",
            errors="replace", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=240, check=False,
        )
    except Exception:
        raise RuntimeError("Inventory Secret restore failed") from None
    if result.returncode != 0:
        raise RuntimeError("Inventory Secret restore failed")
    print("Inventory Secret restored. No key value was displayed.")


def extract_sql(path: Path, output: Path) -> None:
    """Recovery only: write a temporary SQL file for importing into a NEW D1."""
    if not path.is_file() or output.exists():
        raise RuntimeError("Bundle is missing or SQL output already exists")
    if not output.resolve().is_relative_to(PRIVATE.resolve()):
        raise RuntimeError("Plaintext SQL must stay inside the ignored .private directory")
    passphrase = getpass.getpass("Recovery passphrase: ")
    _, sql = decrypt_bundle(path.read_bytes(), passphrase)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(sql)
    print(f"Temporary D1 SQL written: {output}")
    print("Import only into a new empty D1, then delete this plaintext SQL file.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Portable encrypted key and D1 recovery bundle")
    actions = parser.add_subparsers(dest="action", required=True)
    create_cmd = actions.add_parser("create")
    create_cmd.add_argument("--output", type=Path)
    verify_cmd = actions.add_parser("verify")
    verify_cmd.add_argument("--file", type=Path, required=True)
    restore_cmd = actions.add_parser("restore-secret")
    restore_cmd.add_argument("--file", type=Path, required=True)
    extract_cmd = actions.add_parser("extract-sql")
    extract_cmd.add_argument("--file", type=Path, required=True)
    extract_cmd.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "create":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        create(args.output or (PRIVATE / f"recovery-{stamp}.json"))
    elif args.action == "verify":
        verify(args.file)
    elif args.action == "restore-secret":
        restore_secret(args.file)
    else:
        extract_sql(args.file, args.output)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
