"""Validation of admin-supplied, ready-to-deliver links."""

from urllib.parse import urlsplit
from html import escape
from uuid import UUID


SCHEMES = {"https", "vless", "vmess", "trojan", "ss", "hysteria", "hysteria2", "hy2", "tuic"}
MAX_LINKS = 50
MAX_FILE_BYTES = 65536


def client_uuid_from_link(link: str) -> str | None:
    """Read the client identifier from a complete VLESS URI, without guessing hosts or ports."""
    if not isinstance(link,str):
        return None
    try:
        parsed=urlsplit(link)
        if parsed.scheme.lower()!='vless' or not parsed.username:
            return None
        return str(UUID(parsed.username))
    except (ValueError,AttributeError):
        return None


def parse_links(value: str) -> list[str]:
    if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError("Inventory input is too large")
    lines = [line.strip() for line in value.splitlines()]
    if not lines or len(lines) > MAX_LINKS or any(not line for line in lines):
        raise ValueError("Inventory requires 1-50 nonempty links")
    for link in lines:
        # Telegram's HTML message has a 4096-character limit after entities are escaped.
        if len(escape(link)) > 3000 or any(ch.isspace() or ord(ch) < 32 for ch in link):
            raise ValueError("Invalid inventory link")
        parsed = urlsplit(link)
        if parsed.scheme.lower() not in SCHEMES or not parsed.netloc:
            raise ValueError("Invalid inventory link")
        if parsed.scheme.lower() == "https" and (not parsed.hostname or parsed.username or parsed.password):
            raise ValueError("Invalid inventory link")
    if len(set(lines)) != len(lines):
        raise ValueError("Duplicate inventory link")
    return lines
