import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

from fakes import FakeD1, callback, message


class FakeResponse:
    def __init__(self, body="", status=200):
        self.body = body
        self.status = status

    @staticmethod
    def json(data, status=200):
        return FakeResponse(data, status)


class FakeRequest:
    def __init__(self, path, method="GET", secret=None, body=None, probe_key=None):
        self.url = "http://localhost" + path
        self.method = method
        self.headers = {}
        if secret is not None:
            self.headers["X-Telegram-Bot-Api-Secret-Token"] = secret
        if probe_key is not None:
            self.headers["X-Panel-Probe-Key"] = probe_key
        self.body = body
        self.read = False

    async def json(self):
        self.read = True
        if self.body == "invalid":
            raise ValueError("invalid JSON")
        return self.body


@pytest.fixture
def app(monkeypatch):
    calls = []

    async def fake_fetch(url, **kwargs):
        calls.append((url.rsplit("/", 1)[-1], json.loads(kwargs["body"])))

        class TelegramResponse:
            status = 200

            async def json(self):
                return {"ok": True}

        return TelegramResponse()

    module = types.ModuleType("workers")
    module.Response = FakeResponse
    module.fetch = fake_fetch
    monkeypatch.setitem(sys.modules, "workers", module)
    spec = importlib.util.spec_from_file_location(
        "app_under_test", Path(__file__).resolve().parents[1] / "src" / "app.py"
    )
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded, calls


def environment():
    return types.SimpleNamespace(
        DB=FakeD1(),
        WEBHOOK_SECRET="secret",
        TELEGRAM_BOT_TOKEN="dummy-token",
        CARD_NUMBER="0" * 16,
        CARD_HOLDER="نام آزمایشی",
        ADMIN_ID="999",
        INVENTORY_MASTER_KEY="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        PANEL_BASE_URL="https://panel.example.invalid/private-path",
        PANEL_API_TOKEN="TEST_API_TOKEN",
        PANEL_PROBE_KEY="TEST_PROBE_KEY",
    )


@pytest.mark.asyncio
async def test_health_and_webhook_header_before_body(app):
    worker, calls = app
    env = environment()
    assert (await worker.handle_request(FakeRequest("/health"), env)).body == {"status": "ok", "push": False, "monitor": False}
    request = FakeRequest("/webhook", "POST", "wrong", message("/start"))
    assert (await worker.handle_request(request, env)).status == 403
    assert not request.read and not calls
    assert (await worker.handle_request(FakeRequest("/webhook", "POST", "secret", "invalid"), env)).status == 400
    assert (await worker.handle_request(FakeRequest("/unknown"), env)).status == 404


@pytest.mark.asyncio
async def test_menu_setup_requires_one_use_grant_and_never_reads_update_body(app):
    worker,calls=app
    env=environment()
    request=FakeRequest('/admin/menu-config','POST',body='invalid')
    response=await worker.handle_request(request,env)
    assert response.status==403 and not request.read and not calls
    request.headers['X-Menu-Setup-Token']='A'*43
    assert (await worker.handle_request(request,env)).status==403
    assert not request.read and not calls
    assert (await worker.handle_request(FakeRequest('/admin/menu-config'),env)).status==405


@pytest.mark.asyncio
async def test_start_keeps_menu_registration_out_of_regular_webhooks(app):
    worker,calls=app
    env=environment()
    update=message('/start')
    request=FakeRequest('/webhook','POST','secret',update)
    assert (await worker.handle_request(request,env)).status==200
    assert all(method in ('sendMessage','deleteMessage') for method,_ in calls)
    assert calls[0][1]['reply_markup']=={'remove_keyboard':True}
    assert 'inline_keyboard' in calls[1][1]['reply_markup']


@pytest.mark.asyncio
async def test_worker_loads_second_admin_and_rejects_invalid_configuration(app):
    from menu import REMOVE_KEYBOARD, main_menu_for
    worker,calls=app
    env=environment()
    env.ADMIN_IDS='888'
    request=FakeRequest('/webhook','POST','secret',message('/start',user_id=888))
    assert (await worker.handle_request(request,env)).status==200
    assert calls[0][1]['reply_markup']==REMOVE_KEYBOARD
    assert calls[1][1]['reply_markup']==main_menu_for(888,(999,888))
    request=FakeRequest('/webhook','POST','secret',message('🔐 ادمین',user_id=888,message_id=11))
    assert (await worker.handle_request(request,env)).status==200
    assert any('adm:list:review:0' in str(payload.get('reply_markup')) for _,payload in calls)
    assert not any('keyboard' in payload.get('reply_markup',{}) for _,payload in calls)
    assert all(method in ('sendMessage','deleteMessage') for method,_ in calls)
    before=len(calls)
    env.ADMIN_IDS='@fake_user'
    request=FakeRequest('/webhook','POST','secret',message('/start'))
    assert (await worker.handle_request(request,env)).status==503
    assert not request.read and len(calls)==before


@pytest.mark.asyncio
async def test_panel_probe_requires_key_and_returns_only_projected_inbounds(app):
    worker, _ = app
    env = environment()
    request = FakeRequest("/admin/panel-probe", "POST", body="invalid")
    assert (await worker.handle_request(request, env)).status == 403
    assert not request.read

    class FakePanel:
        def __init__(self, base_url, token, fetcher):
            assert base_url == env.PANEL_BASE_URL
            assert token == env.PANEL_API_TOKEN

        async def list_inbounds(self):
            return [{"id": 5, "name": "Trial", "protocol": "vless", "enabled": True}]

    worker.PanelAPI = FakePanel
    response = await worker.handle_request(
        FakeRequest("/admin/panel-probe", "POST", probe_key="TEST_PROBE_KEY"), env)
    assert response.status == 200
    assert response.body == {"inbounds": [
        {"id": 5, "name": "Trial", "protocol": "vless", "enabled": True}]}


@pytest.mark.asyncio
async def test_http_order_receipt_admin_review_and_delivery(app):
    worker, calls = app
    env = environment()
    env.DB.connection.execute(
        "INSERT INTO inventory_items (id, plan_id, fingerprint, nonce_b64, ciphertext_b64, created_by) "
        "VALUES (?, 25, ?, ?, ?, 999)",
        ("a" * 32, "b" * 64, "dummy", "dummy"),
    )

    async def post(body):
        return await worker.handle_request(FakeRequest("/webhook", "POST", "secret", body), env)

    assert (await post(callback("order:create:25", query_id="order-callback"))).status == 200
    assert (await post(message("خرید تست", message_id=20))).status == 200
    order = env.DB.connection.execute("SELECT * FROM orders").fetchone()
    assert order["status"] == "awaiting_receipt"
    assert (await post(message(user_id=42, message_id=30, photo="photo-id"))).status == 200
    assert any(method == "sendPhoto" and payload["chat_id"] == 999 for method, payload in calls)
    env.DB.connection.execute("UPDATE inventory_items SET status = 'disabled' WHERE plan_id = 25")
    assert (await post(callback(f"review:approve:{order['id']}", user_id=999))).status == 200
    assert (await post(callback(f"review:confirm:{order['id']}", user_id=999))).status == 200
    assert env.DB.connection.execute("SELECT status FROM orders").fetchone()[0] == "approved"
    assert (await post(message(f"/deliver {order['id']} vpn://example", user_id=999, message_id=50))).status == 200
    assert env.DB.connection.execute("SELECT status FROM orders").fetchone()[0] == "delivered"
    assert sum(method == "sendMessage" and "vpn://example" in payload["text"] for method, payload in calls) == 1


@pytest.mark.asyncio
async def test_telegram_edit_not_modified_is_noop_and_other_errors_are_sanitized(app):
    worker,_=app
    response_data={'ok':False,'description':'Bad Request: message is not modified'}
    class ApiResponse:
        status=400
        async def json(self):
            return response_data
    async def fake_fetch(*args,**kwargs):
        return ApiResponse()
    worker.fetch=fake_fetch
    telegram=worker.Telegram('synthetic-token')
    await telegram.edit_message(42,500,'same message',{'inline_keyboard':[]})
    response_data['description']='synthetic confidential response'
    with pytest.raises(RuntimeError,match='^Telegram API call failed$'):
        await telegram.edit_message(42,500,'updated message',{'inline_keyboard':[]})


@pytest.mark.asyncio
async def test_http_plan_detail_edits_callback_message(app):
    worker,calls=app
    env=environment()
    request=FakeRequest('/webhook','POST','secret',callback('plan:25',message_id=500))
    assert (await worker.handle_request(request,env)).status==200
    payload=[data for method,data in calls if method=='editMessageText'][0]
    assert payload['message_id']==500 and payload['chat_id']==42 and payload['parse_mode']=='HTML'
    assert not any(method=='deleteMessage' for method,_ in calls)
