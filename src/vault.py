"""Encrypt inventory links before D1 storage, using a Cloudflare Secret key.

The Worker backend uses Web Crypto through Python Workers' JS FFI. Tests inject
an independent AES-GCM backend. Plaintext is never included in errors or logs.
"""

import base64
import hashlib
import hmac
from dataclasses import dataclass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@dataclass(frozen=True)
class SealedLink:
    fingerprint: str
    nonce_b64: str
    ciphertext_b64: str


class WorkerAESGCM:
    """Cloudflare's native AES-256-GCM, called from Python via Pyodide FFI."""

    @staticmethod
    def _array(value: bytes):
        from js import Uint8Array
        return Uint8Array.new(list(value))

    @staticmethod
    def random_bytes(length: int) -> bytes:
        from js import Uint8Array, crypto
        return bytes(crypto.getRandomValues(Uint8Array.new(length)).to_py())

    @classmethod
    async def _key(cls, raw: bytes, use: str):
        from js import crypto
        from pyodide.ffi import to_js
        return await crypto.subtle.importKey("raw", cls._array(raw), "AES-GCM", False, to_js([use]))

    @classmethod
    def _algorithm(cls, nonce: bytes, aad: bytes):
        from js import Object
        from pyodide.ffi import to_js
        return to_js({"name": "AES-GCM", "iv": cls._array(nonce),
                      "additionalData": cls._array(aad), "tagLength": 128},
                     dict_converter=Object.fromEntries)

    @classmethod
    async def encrypt(cls, key: bytes, nonce: bytes, aad: bytes, plaintext: bytes) -> bytes:
        from js import Uint8Array, crypto
        try:
            result = await crypto.subtle.encrypt(
                cls._algorithm(nonce, aad), await cls._key(key, "encrypt"), cls._array(plaintext))
            return bytes(Uint8Array.new(result).to_py())
        except Exception:
            raise RuntimeError("Inventory encryption failed") from None

    @classmethod
    async def decrypt(cls, key: bytes, nonce: bytes, aad: bytes, ciphertext: bytes) -> bytes:
        from js import Uint8Array, crypto
        try:
            result = await crypto.subtle.decrypt(
                cls._algorithm(nonce, aad), await cls._key(key, "decrypt"), cls._array(ciphertext))
            return bytes(Uint8Array.new(result).to_py())
        except Exception:
            raise RuntimeError("Inventory authentication failed") from None


class Vault:
    def __init__(self, master_key_b64: str, backend=None):
        try:
            master = _unb64(master_key_b64)
        except Exception:
            raise ValueError("INVENTORY_MASTER_KEY is invalid") from None
        if len(master) != 32:
            raise ValueError("INVENTORY_MASTER_KEY must encode 32 bytes")
        self._enc_key = hmac.new(master, b"inventory-encryption-v1", hashlib.sha256).digest()
        self._digest_key = hmac.new(master, b"inventory-dedup-v1", hashlib.sha256).digest()
        self._backend = backend or WorkerAESGCM()

    @staticmethod
    def _aad(item_id: str, plan_id: int) -> bytes:
        return f"inventory:v1:{item_id}:{plan_id}".encode("ascii")

    def fingerprint(self, link: str) -> str:
        return hmac.new(self._digest_key, link.encode("utf-8"), hashlib.sha256).hexdigest()

    async def seal(self, link: str, item_id: str, plan_id: int) -> SealedLink:
        nonce = self._backend.random_bytes(12)
        ciphertext = await self._backend.encrypt(
            self._enc_key, nonce, self._aad(item_id, plan_id), link.encode("utf-8"))
        return SealedLink(self.fingerprint(link), _b64(nonce), _b64(ciphertext))

    async def open(self, row: dict) -> str:
        try:
            plaintext = await self._backend.decrypt(
                self._enc_key, _unb64(row["nonce_b64"]),
                self._aad(row["id"], row["plan_id"]), _unb64(row["ciphertext_b64"]))
            link = plaintext.decode("utf-8")
            if not hmac.compare_digest(self.fingerprint(link), row["fingerprint"]):
                raise ValueError()
            return link
        except Exception:
            raise RuntimeError("Inventory authentication failed") from None
