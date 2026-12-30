"""Owner announcements to a chosen group, delivered a few at a time."""
from html import escape
from uuid import uuid4

BATCH = 15  # Workers allow a limited number of outgoing requests per run.
SEGMENTS = {
    'all': ('همهٔ کاربران', 'SELECT telegram_user_id AS id FROM users'),
    'buyers': ('خریداران', "SELECT telegram_user_id AS id FROM users u WHERE EXISTS "
               "(SELECT 1 FROM orders o WHERE o.buyer_id=u.telegram_user_id AND o.status='delivered')"),
    'no_purchase': ('بدون خرید', "SELECT telegram_user_id AS id FROM users u WHERE NOT EXISTS "
                    "(SELECT 1 FROM orders o WHERE o.buyer_id=u.telegram_user_id AND o.status='delivered')"),
    'trial_no_purchase': ('تست گرفته و نخریده', "SELECT user_id AS id FROM trial_accounts t WHERE NOT EXISTS "
                          "(SELECT 1 FROM orders o WHERE o.buyer_id=t.user_id AND o.status='delivered')"),
}


def _query(segment, settings):
    if segment not in SEGMENTS:
        raise ValueError('unknown segment')
    owners = ','.join(str(int(admin)) for admin in settings.admin_ids) or '0'
    return (f'SELECT id FROM ({SEGMENTS[segment][1]}) WHERE id NOT IN ({owners}) '
            'AND id NOT IN (SELECT user_id FROM blocked_users)')


async def segment_sizes(store, settings):
    sizes = []
    for key, (title, _) in SEGMENTS.items():
        row = await store.db.prepare(f'SELECT COUNT(*) AS n FROM ({_query(key, settings)})').first()
        sizes.append({'key': key, 'title': title, 'size': row['n']})
    return sizes


async def create_broadcast(store, admin_id, segment, text, settings):
    text = str(text or '').strip()
    if not 0 < len(text) <= 1000:
        raise ValueError('invalid text')
    query = _query(segment, settings)
    broadcast_id = uuid4().hex
    await store.db.batch([
        store.db.prepare('INSERT INTO broadcasts(id,admin_id,segment,body) VALUES(?,?,?,?)')
        .bind(broadcast_id, admin_id, segment, text),
        store.db.prepare(f'INSERT INTO broadcast_queue(broadcast_id,user_id) SELECT ?,id FROM ({query})')
        .bind(broadcast_id),
    ])
    return broadcast_id


async def progress(store):
    result = await store.db.prepare(
        "SELECT b.id,b.body,b.created_at,COUNT(q.user_id) AS total,"
        "COALESCE(SUM(q.status='sent'),0) AS sent,COALESCE(SUM(q.status='failed'),0) AS failed "
        "FROM broadcasts b LEFT JOIN broadcast_queue q ON q.broadcast_id=b.id "
        "GROUP BY b.id ORDER BY b.created_at DESC LIMIT 5"
    ).run()
    return [{key: row[key] for key in ('id', 'body', 'created_at', 'total', 'sent', 'failed')} for row in result.results]


async def deliver(store, telegram, limit=BATCH):
    result = await store.db.prepare(
        "SELECT q.broadcast_id,q.user_id,b.body FROM broadcast_queue q JOIN broadcasts b ON b.id=q.broadcast_id "
        "WHERE q.status='queued' ORDER BY b.created_at LIMIT ?"
    ).bind(limit).run()
    for row in list(result.results):
        # Claimed first: a crash may skip one person but never messages anyone twice.
        claimed = await store.db.prepare(
            "UPDATE broadcast_queue SET status='sent' WHERE broadcast_id=? AND user_id=? AND status='queued'"
        ).bind(row['broadcast_id'], row['user_id']).run()
        if not claimed.meta.changes:
            continue
        try:
            await telegram.send_message(row['user_id'], f'📣 <b>اطلاعیه</b>\n\n{escape(row["body"])}', None)
        except Exception:
            await store.db.prepare("UPDATE broadcast_queue SET status='failed' WHERE broadcast_id=? AND user_id=?"
                                   ).bind(row['broadcast_id'], row['user_id']).run()
