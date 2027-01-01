"""Watches the VPN panel and its nodes every few minutes and tells the owner when something stops."""
import json
import time
from datetime import datetime, timezone
from html import escape

import preferences
import web_push
from admin_api import rows
from shop_settings import apply_overrides

STRIKES = 2  # One slow answer is not an outage.
PANEL = 'panel'


async def probe(settings):
    """(ok, reason, milliseconds, system figures, nodes); figures and nodes only if the key may read them."""
    started = time.monotonic()
    try:
        status, data = await settings.panel._call('GET', '/api/system')
    except Exception:
        return False, 'پنل جواب نمی‌دهد', int((time.monotonic() - started) * 1000), {}, []
    ms = int((time.monotonic() - started) * 1000)
    if status >= 500:
        return False, f'پنل خطای {status} می‌دهد', ms, {}, []
    if status == 401:
        return False, 'کلید API پنل رد شد', ms, {}, []
    wanted = ('version', 'cpu_usage', 'cpu_cores', 'mem_used', 'mem_total', 'online_users', 'active_users', 'total_user',
              'incoming_bandwidth', 'outgoing_bandwidth')
    system = {k: data[k] for k in wanted if k in data} if isinstance(data, dict) else {}
    nodes = []
    try:
        status, data = await settings.panel._call('GET', '/api/nodes')
        found = data.get('nodes') if isinstance(data, dict) else data
        if status == 200 and isinstance(found, list):
            nodes = [{'name': str(n.get('name'))[:60], 'status': str(n.get('status') or ''),
                      'message': str(n.get('message') or '')[:160]} for n in found if isinstance(n, dict)]
    except Exception:
        pass
    return True, '', ms, system, nodes


def _minutes(since):
    return max(1, int((datetime.now(timezone.utc).replace(tzinfo=None) - datetime.fromisoformat(since)).total_seconds() // 60))


async def _tell(store, telegram, settings, title, body):
    try:
        await telegram.send_message(settings.admin_id, f'{title}\n{escape(body)}', None)
    except Exception as error:
        print('health message failed:', type(error).__name__)
    if not (await preferences.notices(store))['health']:
        return
    try:
        await web_push.send(store, settings, title, body, 'health')
    except Exception as error:
        print('health push failed:', type(error).__name__)


def _label(key):
    return 'پنل سرور' if key == PANEL else f'نود {key[5:]}'


async def check(store, telegram, settings):
    if settings.panel is None:
        return False
    ok, reason, ms, system, nodes = await probe(settings)
    before = await rows(store, 'SELECT strikes,detail FROM health_state WHERE id=1')
    strikes = json.loads(before[0]['strikes']) if before else {}
    seen = {PANEL: '' if ok else reason}
    if ok:  # With the panel silent, nothing is known about its nodes.
        for node in nodes:
            seen[f"node:{node['name']}"] = (node['message'] or 'قطع است') if node['status'] in ('error', 'connecting') else ''
    else:
        nodes = json.loads(before[0]['detail']).get('nodes', []) if before else []
    open_now = {row['key']: row for row in await rows(store, 'SELECT id,key,started_at FROM incidents WHERE ended_at IS NULL')}
    for key, problem in seen.items():
        strikes[key] = strikes.get(key, 0) + 1 if problem else 0
        if problem and strikes[key] >= STRIKES and key not in open_now:
            added = await store.db.prepare('INSERT OR IGNORE INTO incidents(key,reason) VALUES(?,?)').bind(key, problem).run()
            if added.meta.changes:
                await _tell(store, telegram, settings, f'🔴 {_label(key)} قطع شد', problem)
        elif not problem and key in open_now:
            closed = await store.db.prepare("UPDATE incidents SET ended_at=CURRENT_TIMESTAMP WHERE id=? AND ended_at IS NULL"
                                            ).bind(open_now[key]['id']).run()
            if closed.meta.changes:
                await _tell(store, telegram, settings, f'🟢 {_label(key)} وصل شد',
                            f"بعد از حدود {_minutes(open_now[key]['started_at'])} دقیقه.")
    await store.db.batch([
        store.db.prepare(
            'INSERT INTO health_state(id,checked_at,ok,detail,strikes) VALUES(1,CURRENT_TIMESTAMP,?,?,?) ON CONFLICT(id) DO UPDATE '
            'SET checked_at=excluded.checked_at,ok=excluded.ok,detail=excluded.detail,strikes=excluded.strikes'
        ).bind(int(ok), json.dumps({'reason': reason, 'ms': ms, 'system': system, 'nodes': nodes}, ensure_ascii=False),
               json.dumps(strikes, ensure_ascii=False)),
        store.db.prepare('INSERT INTO health_checks(ok,ms) VALUES(?,?)').bind(int(ok), ms),
        store.db.prepare("DELETE FROM health_checks WHERE at<datetime('now','-2 days')"),
    ])
    return ok


async def run_health(store, telegram, settings):
    await check(store, telegram, await apply_overrides(settings, store))


async def status(store, settings):
    state = await rows(store, 'SELECT checked_at,ok,detail FROM health_state WHERE id=1')
    # One bar per half hour of the last day.
    bars = await rows(store,
        "SELECT CAST((julianday('now')-julianday(at))*48 AS INTEGER) AS slot,MIN(ok) AS ok,AVG(ms) AS ms FROM health_checks "
        "WHERE at>datetime('now','-1 day') GROUP BY slot")
    totals = (await rows(store, "SELECT COUNT(*) AS n,COALESCE(SUM(ok),0) AS good FROM health_checks "
                                "WHERE at>datetime('now','-1 day')"))[0]
    return {'connected': settings.panel is not None,
            'state': {'checked_at': state[0]['checked_at'], 'ok': bool(state[0]['ok']), **json.loads(state[0]['detail'])} if state else None,
            'bars': bars, 'checks': totals['n'], 'good': totals['good'],
            'incidents': await rows(store, 'SELECT key,reason,started_at,ended_at FROM incidents ORDER BY id DESC LIMIT 30')}
