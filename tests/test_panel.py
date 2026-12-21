from datetime import datetime, timezone

import pytest

from panel import GIB, PanelAPI, PanelError, make_trial_client


class Reply:
    def __init__(self, body, status=200):
        self.body = body
        self.status = status

    async def json(self):
        return self.body


def client_reply(trial, inbound_id):
    return {"success": True, "obj": {
        "client": {"email": trial.email, "id": trial.client_id,
                   "subId": trial.sub_id, "totalGB": trial.total_bytes,
                   "expiryTime": trial.expiry_ms,
                   "password": "PRIVATE_CONFIGURATION"},
        "inboundIds": [inbound_id], "externalLinks": ["PRIVATE_LINK"],
    }}


@pytest.mark.asyncio
async def test_list_inbounds_projects_only_public_fields_and_never_follows_redirects():
    calls = []

    async def fetch(url, **options):
        calls.append((url, options))
        return Reply({"success": True, "obj": [
            {"id": 3, "remark": "Trial", "protocol": "vless", "enable": True,
             "settings": "PRIVATE_CLIENTS", "clientStats": "PRIVATE_STATS"},
        ]})

    api = PanelAPI("https://panel.example.invalid:8443/secret/", "API_TOKEN", fetch)
    assert await api.list_inbounds() == [
        {"id": 3, "name": "Trial", "protocol": "vless", "enabled": True}]
    assert calls[0][0] == "https://panel.example.invalid:8443/secret/panel/api/inbounds/list/slim"
    assert calls[0][1]["redirect"] == "manual"
    assert calls[0][1]["headers"]["Authorization"] == "Bearer API_TOKEN"


@pytest.mark.asyncio
async def test_tls_failure_reports_safe_code_only():
    async def fetch(url, **options):
        raise OSError("certificate verify failed at " + url + " with PRIVATE_TOKEN")

    api = PanelAPI("https://panel.example.invalid/private-path", "PRIVATE_TOKEN", fetch)
    with pytest.raises(PanelError) as error:
        await api.list_inbounds()
    assert str(error.value) == "tls_error"


@pytest.mark.asyncio
async def test_scope_denial_is_identified_without_exposing_panel_response():
    async def fetch(url, **options):
        return Reply({"success": False,
                      "msg": "this API token is not permitted to access this endpoint"},
                     status=403)

    api = PanelAPI("https://panel.example.invalid/private-path", "TOKEN", fetch)
    with pytest.raises(PanelError) as error:
        await api.list_inbounds()
    assert str(error.value) == "token_scope_denied"


def test_trial_unique_and_units():
    now = datetime(2026, 10, 5, tzinfo=timezone.utc)
    first = make_trial_client(now=now)
    second = make_trial_client(now=now)
    assert first.email != second.email and first.client_id != second.client_id
    assert first.total_bytes == GIB
    assert first.expiry_ms == int(datetime(2026, 10, 6, tzinfo=timezone.utc).timestamp() * 1000)


def test_worker_rejects_direct_ip_panel_target():
    with pytest.raises(PanelError, match="worker_ip_target_unsupported"):
        PanelAPI("https://192.0.2.10:8443/secret", "TOKEN", None)


@pytest.mark.asyncio
async def test_create_once_reads_back_and_retry_does_not_post_again():
    trial = make_trial_client(now=datetime(2026, 10, 5, tzinfo=timezone.utc))
    calls = []
    stored = False

    async def fetch(url, **options):
        nonlocal stored
        calls.append((url, options))
        if url.endswith("/panel/api/clients/get/" + trial.email.replace("@", "%40")):
            return Reply(client_reply(trial, 7) if stored else {"success": False, "obj": None})
        assert url.endswith("/panel/api/clients/add")
        assert options["method"] == "POST"
        import json
        payload = json.loads(options["body"])
        assert payload["inboundIds"] == [7]
        assert payload["client"]["totalGB"] == GIB
        assert payload["client"]["expiryTime"] == trial.expiry_ms
        stored = True
        return Reply({"success": True})

    api = PanelAPI("https://panel.example.invalid/secret", "TOKEN", fetch)
    assert (await api.create_client_once(trial, 7))["total_bytes"] == GIB
    assert (await api.create_client_once(trial, 7))["expiry_ms"] == trial.expiry_ms
    assert sum(url.endswith("/panel/api/clients/add") for url, _ in calls) == 1


@pytest.mark.asyncio
async def test_lost_create_response_readback_prevents_second_post():
    trial = make_trial_client()
    calls = []
    stored = False

    async def fetch(url, **options):
        nonlocal stored
        calls.append(url)
        if "/get/" in url:
            return Reply(client_reply(trial, 9) if stored else {"success": False, "obj": None})
        stored = True
        raise OSError("connection reset at https://panel.example.invalid/private")

    api = PanelAPI("https://panel.example.invalid/private", "TOKEN", fetch)
    assert (await api.create_client_once(trial, 9))["email"] == trial.email
    assert sum(url.endswith("/panel/api/clients/add") for url in calls) == 1


@pytest.mark.asyncio
async def test_create_readback_mismatch_fails_and_links_are_not_exposed_by_client():
    trial = make_trial_client()

    async def fetch(url, **options):
        if "/get/" in url:
            body = client_reply(trial, 5)
            body["obj"]["client"]["totalGB"] = 0
            return Reply(body)
        raise AssertionError("Should not create a second client")

    api = PanelAPI("https://panel.example.invalid/private", "TOKEN", fetch)
    with pytest.raises(PanelError, match="client_readback_mismatch"):
        await api.create_client_once(trial, 5)


@pytest.mark.asyncio
async def test_get_subscription_links_returns_link_values_only_to_caller():
    async def fetch(url, **options):
        assert url.endswith("/panel/api/clients/subLinks/ABC123")
        return Reply({"success": True, "obj": ["vless://PRIVATE"]})

    api = PanelAPI("https://panel.example.invalid/private", "TOKEN", fetch)
    assert len(await api.get_subscription_links("ABC123")) == 1
