"""Every customer's file: notes, tags, the next follow-up and one timeline of all that happened."""
import re

from admin_api import rows

STAGES = ('new', 'contacted', 'interested', 'lost')
SOLD = "('approved','delivery_started','delivered')"


async def save(store, user_id, stage, note, tags=None, follow_up=None):
    """Tags and the follow-up date stay as they were when not given."""
    note = str(note or '').strip()
    if stage not in STAGES or len(note) > 1000:
        raise ValueError('bad note')
    if tags is not None:
        tags = ','.join(dict.fromkeys(t.strip() for t in str(tags).replace('،', ',').split(',') if t.strip()))
        if len(tags) > 200:
            raise ValueError('bad tags')
    if follow_up and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(follow_up)):
        raise ValueError('bad date')
    old = await rows(store, 'SELECT tags,follow_up FROM crm_notes WHERE user_id=?', int(user_id))
    tags = tags if tags is not None else old[0]['tags'] if old else ''
    follow_up = follow_up if follow_up is not None else old[0]['follow_up'] if old else None
    await store.db.prepare(
        'INSERT INTO crm_notes(user_id,stage,note,tags,follow_up) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET '
        'stage=excluded.stage,note=excluded.note,tags=excluded.tags,follow_up=excluded.follow_up,updated_at=CURRENT_TIMESTAMP'
    ).bind(int(user_id), stage, note, tags, follow_up or None).run()
    return {'ok': True}


async def customers(store):
    """Everyone who bought, tried or was written about."""
    found = await rows(store,
        "WITH people(id) AS (SELECT buyer_id FROM orders UNION SELECT user_id FROM trial_accounts UNION SELECT user_id FROM crm_notes),"
        f"paid AS (SELECT buyer_id,COUNT(*) AS n,SUM(amount_toman) AS spent,MAX(created_at) AS last FROM orders WHERE status IN {SOLD} GROUP BY buyer_id) "
        "SELECT p.id AS user,COALESCE(NULLIF(n.name,''),'@'||NULLIF(n.username,''),'کاربر '||p.id) AS who,"
        "COALESCE(d.n,0) AS orders,COALESCE(d.spent,0) AS spent,d.last AS last_order,"
        "COALESCE(c.stage,'new') AS stage,COALESCE(c.note,'') AS note,COALESCE(c.tags,'') AS tags,c.follow_up,"
        "c.follow_up<=date('now','+3 hours','+30 minutes') AS due,"
        "d.last<datetime('now','-45 days') AS quiet "
        "FROM people p LEFT JOIN user_names n ON n.user_id=p.id LEFT JOIN paid d ON d.buyer_id=p.id "
        "LEFT JOIN crm_notes c ON c.user_id=p.id ORDER BY due DESC NULLS LAST,spent DESC LIMIT 600")
    return {'customers': found}


async def file(store, user_id):
    user_id = int(user_id)
    note = await rows(store, 'SELECT stage,note,tags,follow_up FROM crm_notes WHERE user_id=?', user_id)
    events = await rows(store,
        "SELECT * FROM ("
        "SELECT 'order' AS kind,created_at AS at,plan_name AS title,amount_toman AS amount,"
        "CASE WHEN cancelled_at IS NOT NULL THEN 'cancelled' ELSE status END AS state FROM orders WHERE buyer_id=? "
        "UNION ALL SELECT 'renewal',created_at,'تمدید',amount_toman,status FROM renewals WHERE buyer_id=? "
        "UNION ALL SELECT 'topup',created_at,'شارژ کیف پول',amount_toman,status FROM wallet_topups WHERE user_id=? AND status<>'draft' "
        "UNION ALL SELECT 'message',m.created_at,substr(m.body,1,160),NULL,m.direction FROM support_messages m "
        "JOIN support_tickets t ON t.id=m.ticket_id WHERE t.buyer_id=? "
        "UNION ALL SELECT 'revoke',created_at,reason,refund_toman,'' FROM revocations WHERE user_id=? "
        "UNION ALL SELECT 'trial',created_at,'اکانت تست',NULL,'' FROM trial_accounts WHERE user_id=? "
        "UNION ALL SELECT 'rating',updated_at,'امتیاز اتصال',stars,'' FROM ratings WHERE user_id=?"
        ") ORDER BY at DESC LIMIT 60", *[user_id] * 7)
    return {'crm': note[0] if note else {'stage': 'new', 'note': '', 'tags': '', 'follow_up': None}, 'events': events}
