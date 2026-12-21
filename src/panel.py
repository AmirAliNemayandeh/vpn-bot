"""Narrow 3x-ui v3.9.0 API client. Never expose raw panel responses or URLs."""

from dataclasses import dataclass
from datetime import datetime, timezone
from ipaddress import ip_address
from urllib.parse import quote, urlsplit
from uuid import uuid4


GIB = 1024 ** 3


class PanelError(Exception):
    """A safe, fixed-code error suitable for a diagnostic response."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _safe_base_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise PanelError("invalid_panel_url") from None
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or
            (port is not None and not 1 <= port <= 65535)):
        raise PanelError("invalid_panel_url")
    try:
        ip_address(parsed.hostname)
    except ValueError:
        pass
    else:
        # Cloudflare Workers fetch() cannot make subrequests to an IP URL.
        raise PanelError("worker_ip_target_unsupported")
    return value.rstrip("/")


def _connection_error(error: Exception) -> PanelError:
    # Exception text can contain the secret URL. Inspect it, but never copy it.
    detail = str(error).lower()
    if any(word in detail for word in ("certificate", "ssl", "tls", "handshake")):
        return PanelError("tls_error")
    if "timeout" in detail or "timed out" in detail:
        return PanelError("timeout")
    if any(word in detail for word in ("refused", "unreachable", "connect", "network", "dns")):
        return PanelError("connection_error")
    return PanelError("request_error")


@dataclass(frozen=True)
class TrialClient:
    email: str
    client_id: str
    sub_id: str
    total_bytes: int
    expiry_ms: int


def make_trial_client(*, quota_gib: int = 1, hours: int = 24,
                      now: datetime | None = None) -> TrialClient:
    if not 1 <= quota_gib <= 10 or not 1 <= hours <= 168:
        raise ValueError("Invalid trial limits")
    from datetime import timedelta
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("Trial time must include a timezone")
    unique = uuid4()
    return TrialClient(
        email=f"trial-{unique.hex}@example.invalid",
        client_id=str(unique),
        sub_id=uuid4().hex,
        total_bytes=quota_gib * GIB,
        expiry_ms=int((moment + timedelta(hours=hours)).timestamp() * 1000),
    )


class PanelAPI:
    def __init__(self, base_url: str, token: str, fetcher):
        self._base_url = _safe_base_url(base_url)
        if not isinstance(token, str) or not token.strip() or "\n" in token or "\r" in token:
            raise PanelError("invalid_api_token")
        self._token = token.strip()
        self._fetch = fetcher

    async def _request(self, method: str, path: str, payload: dict | None = None):
        import json

        headers = {"Authorization": "Bearer " + self._token,
                   "Accept": "application/json"}
        # A redirect must never forward the bearer token to another origin.
        options = {"method": method, "headers": headers, "redirect": "manual"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
            options["body"] = json.dumps(payload, separators=(",", ":"))
        try:
            response = await self._fetch(self._base_url + path, **options)
        except Exception as error:
            raise _connection_error(error) from None
        status = getattr(response, "status", None)
        if status == 403:
            # 3x-ui v3.9.0 uses this exact error for a valid, limited-scope
            # token. Inspect only that fixed marker; never propagate the body.
            try:
                denied = await response.json()
                if (isinstance(denied, dict) and denied.get("success") is False and
                        denied.get("msg") == "this API token is not permitted to access this endpoint"):
                    raise PanelError("token_scope_denied")
            except PanelError:
                raise
            except Exception:
                pass
            try:
                content_type = (response.headers.get("Content-Type") or "").lower()
                server = (response.headers.get("Server") or "").lower()
            except Exception:
                content_type = server = ""
            if "cloudflare" in server and "text/html" in content_type:
                raise PanelError("edge_403")
            if "text/html" in content_type:
                raise PanelError("html_403")
            if "application/json" in content_type:
                raise PanelError("api_403")
        if type(status) is not int or status < 200 or status >= 300:
            raise PanelError(f"http_{status}" if type(status) is int and 100 <= status <= 599 else "http_error")
        try:
            data = await response.json()
        except Exception:
            raise PanelError("invalid_json") from None
        if not isinstance(data, dict) or type(data.get("success")) is not bool:
            raise PanelError("invalid_response")
        return data

    async def list_inbounds(self) -> list[dict]:
        data = await self._request("GET", "/panel/api/inbounds/list/slim")
        if data["success"] is not True or not isinstance(data.get("obj"), list):
            raise PanelError("inbound_list_failed")
        result = []
        for row in data["obj"]:
            if not isinstance(row, dict):
                raise PanelError("invalid_response")
            inbound_id = row.get("id")
            name = row.get("remark")
            protocol = row.get("protocol")
            enabled = row.get("enable")
            if (type(inbound_id) is not int or inbound_id <= 0 or
                    not isinstance(name, str) or not isinstance(protocol, str) or
                    type(enabled) is not bool):
                raise PanelError("invalid_response")
            result.append({"id": inbound_id, "name": name[:100],
                           "protocol": protocol[:30], "enabled": enabled})
        return result

    async def get_client(self, email: str) -> dict | None:
        if not isinstance(email, str) or not email or "/" in email:
            raise ValueError("Invalid client email")
        data = await self._request("GET", "/panel/api/clients/get/" + quote(email, safe=""))
        if data["success"] is False:
            if data.get("obj") is None:
                return None
            raise PanelError("client_lookup_failed")
        obj = data.get("obj")
        if not isinstance(obj, dict) or not isinstance(obj.get("client"), dict):
            raise PanelError("invalid_response")
        client = obj["client"]
        if client.get("email") != email:
            raise PanelError("client_mismatch")
        return {
            "email": email,
            "id": client.get("id"),
            "sub_id": client.get("subId"),
            "total_bytes": client.get("totalGB"),
            "expiry_ms": client.get("expiryTime"),
            "inbound_ids": obj.get("inboundIds"),
        }

    async def create_client_once(self, trial: TrialClient, inbound_id: int) -> dict:
        if type(inbound_id) is not int or inbound_id <= 0:
            raise ValueError("Invalid inbound ID")
        existing = await self.get_client(trial.email)
        if existing is not None:
            return self._verify_trial(existing, trial, inbound_id)
        client = {"email": trial.email, "id": trial.client_id,
                  "subId": trial.sub_id, "totalGB": trial.total_bytes,
                  "expiryTime": trial.expiry_ms, "enable": True}
        try:
            created = await self._request("POST", "/panel/api/clients/add",
                                          {"client": client, "inboundIds": [inbound_id]})
            if created["success"] is not True:
                raise PanelError("client_create_failed")
        except PanelError:
            # A lost response can hide a successful write. Read back, never retry POST.
            existing = await self.get_client(trial.email)
            if existing is None:
                raise PanelError("client_create_uncertain") from None
            return self._verify_trial(existing, trial, inbound_id)
        existing = await self.get_client(trial.email)
        if existing is None:
            raise PanelError("client_readback_missing")
        return self._verify_trial(existing, trial, inbound_id)

    @staticmethod
    def _verify_trial(actual: dict, expected: TrialClient, inbound_id: int) -> dict:
        if (actual["email"] != expected.email or actual["id"] != expected.client_id or
                actual["sub_id"] != expected.sub_id or
                actual["total_bytes"] != expected.total_bytes or
                actual["expiry_ms"] != expected.expiry_ms or
                actual["inbound_ids"] != [inbound_id]):
            raise PanelError("client_readback_mismatch")
        return actual

    async def get_subscription_links(self, sub_id: str) -> list[str]:
        if not isinstance(sub_id, str) or not sub_id.isascii() or not sub_id.isalnum():
            raise ValueError("Invalid subscription ID")
        data = await self._request("GET", "/panel/api/clients/subLinks/" + sub_id)
        if data["success"] is not True or not isinstance(data.get("obj"), list):
            raise PanelError("subscription_links_failed")
        links = data["obj"]
        if not all(isinstance(link, str) and link for link in links):
            raise PanelError("invalid_response")
        return links
