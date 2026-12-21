import secrets
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest

from scripts import recovery_bundle
from scripts.recovery_bundle import decrypt_bundle, encrypt_bundle, read_dpapi_key, validate_sql


ROOT = Path(__file__).resolve().parents[1]


def synthetic_export() -> bytes:
    connection = sqlite3.connect(":memory:")
    for name in ("0001_users.sql", "0002_plans.sql", "0003_orders.sql",
                 "0004_approval_prompt.sql", "0005_inventory.sql"):
        connection.executescript((ROOT / "migrations" / name).read_text(encoding="utf-8"))
    connection.execute("INSERT INTO users (telegram_user_id) VALUES (123)")
    sql = "\n".join(connection.iterdump()).encode("utf-8")
    connection.close()
    return sql


def test_synthetic_key_and_d1_export_restore_without_plaintext_in_bundle():
    key = secrets.token_urlsafe(32)
    sql = synthetic_export()
    passphrase = "synthetic-password-manager-passphrase-12345"
    data = encrypt_bundle(key, sql, passphrase)
    assert key.encode("ascii") not in data
    assert b"telegram_user_id" not in data
    restored_key, restored_sql = decrypt_bundle(data, passphrase)
    assert restored_key == key and restored_sql == sql
    validate_sql(restored_sql)


def test_create_refuses_overwrite_and_writes_only_ciphertext(tmp_path, monkeypatch, capsys):
    key = secrets.token_urlsafe(32)
    sql = synthetic_export()
    local_copy = tmp_path / "fake.dpapi"
    local_copy.write_text("synthetic dpapi blob", encoding="ascii")
    monkeypatch.setattr(recovery_bundle, "DPAPI_FILE", local_copy)
    monkeypatch.setattr(recovery_bundle, "read_dpapi_key", lambda _: key)
    monkeypatch.setattr(recovery_bundle, "export_d1", lambda: sql)
    monkeypatch.setattr(recovery_bundle, "_new_passphrase",
                        lambda: "synthetic-password-manager-passphrase-12345")
    output = tmp_path / "bundle.json"
    recovery_bundle.create(output)
    assert decrypt_bundle(output.read_bytes(), "synthetic-password-manager-passphrase-12345") == (key, sql)
    assert key not in capsys.readouterr().out
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        recovery_bundle.create(output)


def test_recovery_refuses_to_rotate_existing_secret_and_can_extract_fake_sql(tmp_path, monkeypatch):
    key = secrets.token_urlsafe(32)
    sql = synthetic_export()
    passphrase = "synthetic-password-manager-passphrase-12345"
    path = tmp_path / "bundle.json"
    path.write_bytes(encrypt_bundle(key, sql, passphrase))
    monkeypatch.setattr(recovery_bundle.subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=0, stdout='[{"name": "INVENTORY_MASTER_KEY"}]'))
    with pytest.raises(RuntimeError, match="refusing to replace"):
        recovery_bundle.restore_secret(path)
    monkeypatch.setattr(recovery_bundle.getpass, "getpass", lambda _: passphrase)
    monkeypatch.setattr(recovery_bundle, "PRIVATE", tmp_path)
    output = tmp_path / "restored.sql"
    recovery_bundle.extract_sql(path, output)
    assert output.read_bytes() == sql


def test_wrong_passphrase_or_tampering_fails_closed():
    data = encrypt_bundle(secrets.token_urlsafe(32), synthetic_export(),
                          "synthetic-password-manager-passphrase-12345")
    with pytest.raises(RuntimeError, match="verification failed"):
        decrypt_bundle(data, "incorrect-passphrase")
    corrupted = bytearray(data)
    position = corrupted.index(b"ciphertext") + 20
    corrupted[position] = ord("A") if corrupted[position] != ord("A") else ord("B")
    with pytest.raises(RuntimeError, match="verification failed"):
        decrypt_bundle(bytes(corrupted), "synthetic-password-manager-passphrase-12345")


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_synthetic_dpapi_copy_recovers_under_this_windows_account():
    fake_key = secrets.token_urlsafe(32)
    script = (
        "$value = [Console]::In.ReadLine(); "
        "$secure = ConvertTo-SecureString -String $value -AsPlainText -Force; "
        "ConvertFrom-SecureString -SecureString $secure"
    )
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
        input=fake_key + "\n", capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30, check=True,
    )
    assert read_dpapi_key(result.stdout) == fake_key
