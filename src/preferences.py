"""The owner's own switches: which notices reach the phone, and ready answers for support."""
import json

NOTICES = ('orders', 'support', 'nightly', 'health')
REPLIES = ('سلام، در حال بررسی هستیم.', 'لطفاً یک عکس از خطا بفرستید.', 'مشکل برطرف شد؛ دوباره امتحان کنید.')


async def _read(store, key):
    row = await store.db.prepare('SELECT value FROM app_settings WHERE key=?').bind(key).first()
    return json.loads(row['value']) if row else None


async def _write(store, admin_id, key, value):
    await store.db.prepare(
        "INSERT INTO app_settings(key,value,updated_by) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET "
        "value=excluded.value,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP"
    ).bind(key, json.dumps(value, ensure_ascii=False), admin_id).run()


async def notices(store):
    saved = await _read(store, 'notify') or {}
    return {key: saved.get(key, True) for key in NOTICES}


async def set_notice(store, admin_id, key, on):
    if key not in NOTICES or type(on) is not bool:
        raise ValueError('bad notice')
    value = dict(await notices(store), **{key: on})
    await _write(store, admin_id, 'notify', value)
    return value


async def replies(store):
    saved = await _read(store, 'replies')
    return list(REPLIES) if saved is None else saved


async def set_replies(store, admin_id, lines):
    if not isinstance(lines, list):
        raise ValueError('bad replies')
    lines = [str(line).strip() for line in lines if str(line).strip()]
    if len(lines) > 12 or any(len(line) > 300 for line in lines):
        raise ValueError('bad replies')
    await _write(store, admin_id, 'replies', lines)
    return lines
