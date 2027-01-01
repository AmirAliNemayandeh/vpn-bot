"""Customer club levels and the settings of the automatic growth features; set by the main owner."""
import json

from menu import fa, toman

KEY = 'growth'
DEFAULTS = {
    'club_on': False,
    'tiers': [{'name': 'برنزی', 'from': 300_000, 'percent': 3}, {'name': 'نقره‌ای', 'from': 800_000, 'percent': 5},
              {'name': 'طلایی', 'from': 2_000_000, 'percent': 10}],
    'comeback_on': False, 'comeback_percent': 20, 'comeback_delay': 48, 'comeback_valid': 24,
    'weekly_on': True, 'weekly_day': 4,  # Monday is 0, so 4 is Friday.
    'gift_on': True,
    'addon_on': False,
}
MEDALS = ('🥉', '🥈', '🥇', '💎', '👑')
# A gifted service still counts for the person who paid for it.
SPENT = (
    "SELECT COALESCE((SELECT SUM(o.amount_toman) FROM orders o WHERE o.buyer_id=? "
    "AND o.status IN ('approved','delivery_started','delivered') "
    "AND o.id NOT IN (SELECT order_id FROM gifts WHERE to_user IS NOT NULL)),0) "
    "+ COALESCE((SELECT SUM(o.amount_toman) FROM gifts g JOIN orders o ON o.id=g.order_id "
    "WHERE g.from_user=? AND g.to_user IS NOT NULL),0) "
    "+ COALESCE((SELECT SUM(amount_toman) FROM renewals WHERE buyer_id=? "
    "AND status IN ('payment_verified','completed')),0) "
    "+ COALESCE((SELECT SUM(amount_toman) FROM volume_addons WHERE user_id=? AND status='done'),0) AS total"
)


async def config(store):
    row = await store.db.prepare('SELECT value FROM app_settings WHERE key=?').bind(KEY).first()
    try:
        saved = json.loads(row['value']) if row else {}
    except ValueError:
        saved = {}
    return {**DEFAULTS, **saved}


def _number(data, key, low, high):
    value = int(data[key])
    if not low <= value <= high:
        raise ValueError(f'{key} out of range')
    return value


async def save(store, admin_id, data):
    """Only the fields sent are changed."""
    current = await config(store)
    for key in ('club_on', 'comeback_on', 'weekly_on', 'gift_on', 'addon_on'):
        if key in data:
            current[key] = data[key] is True
    for key, low, high in (('comeback_percent', 1, 90), ('comeback_delay', 1, 240), ('comeback_valid', 1, 240),
                           ('weekly_day', 0, 6)):
        if key in data:
            current[key] = _number(data, key, low, high)
    if 'tiers' in data:
        tiers = [{'name': str(t['name']).strip()[:30], 'from': _number(t, 'from', 1, 1_000_000_000),
                  'percent': _number(t, 'percent', 1, 50)} for t in data['tiers']]
        if len(tiers) > len(MEDALS) or any(not t['name'] for t in tiers) or len({t['from'] for t in tiers}) != len(tiers):
            raise ValueError('bad tiers')
        current['tiers'] = sorted(tiers, key=lambda t: t['from'])
    await store.db.prepare(
        "INSERT INTO app_settings(key,value,updated_by) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET "
        "value=excluded.value,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP"
    ).bind(KEY, json.dumps(current, ensure_ascii=False), admin_id).run()
    return current


async def level_sizes(store, tiers):
    """How many buyers stand at each level, in one query however many buyers there are."""
    result = await store.db.prepare(
        "WITH paid(user,amount) AS ("
        "SELECT buyer_id,amount_toman FROM orders WHERE status IN ('approved','delivery_started','delivered') "
        "AND id NOT IN (SELECT order_id FROM gifts WHERE to_user IS NOT NULL) "
        "UNION ALL SELECT g.from_user,o.amount_toman FROM gifts g JOIN orders o ON o.id=g.order_id WHERE g.to_user IS NOT NULL "
        "UNION ALL SELECT buyer_id,amount_toman FROM renewals WHERE status IN ('payment_verified','completed') "
        "UNION ALL SELECT user_id,amount_toman FROM volume_addons WHERE status='done') "
        "SELECT SUM(amount) AS total FROM paid GROUP BY user"
    ).bind().run()
    sizes = [0] * (len(tiers) + 1)
    for row in result.results:
        sizes[sum(1 for t in tiers if row['total'] >= t['from'])] += 1
    return sizes[1:]


async def spent(store, user_id):
    row = await store.db.prepare(SPENT).bind(user_id, user_id, user_id, user_id).first()
    return row['total']


async def status(store, user_id):
    """The customer's level, the next one, and what they have paid so far; None while the club is off."""
    cfg = await config(store)
    if not cfg['club_on'] or not cfg['tiers']:
        return None
    total = await spent(store, user_id)
    levels = [dict(t, medal=MEDALS[i]) for i, t in enumerate(cfg['tiers'])]
    reached = [t for t in levels if total >= t['from']]
    ahead = [t for t in levels if total < t['from']]
    return {'spent': total, 'level': reached[-1] if reached else None, 'next': ahead[0] if ahead else None, 'levels': levels}


async def rule(store, user_id):
    """The club discount as a discount rule, or None."""
    state = await status(store, user_id)
    if not state or not state['level']:
        return None
    level = state['level']
    return {'code': '@club', 'label': f'{level["medal"]} سطح {level["name"]}', 'percent': level['percent'],
            'fixed_toman': 0, 'cap_toman': 0}


def text(state):
    """The club part of the account screen."""
    if state is None:
        return ''
    level, ahead = state['level'], state['next']
    lines = ['🏅 <b>باشگاه مشتریان</b>',
             f'سطح شما: <b>{level["medal"]} {level["name"]}</b> · {fa(level["percent"])}٪ تخفیف همیشگی' if level
             else 'هنوز سطحی ندارید.']
    if ahead:
        share = min(9, state['spent'] * 10 // ahead['from'])
        lines.append('▰' * share + '▱' * (10 - share))
        lines.append(f'<b>{toman(ahead["from"] - state["spent"])}</b> خرید دیگر تا {ahead["medal"]} {ahead["name"]} '
                     f'({fa(ahead["percent"])}٪ تخفیف)')
    else:
        lines.append('به بالاترین سطح رسیده‌اید 🎉')
    return '\n'.join(lines)
