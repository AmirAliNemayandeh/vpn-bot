"""The owner's full report and the follow-up of test accounts."""
from admin_api import rows

SOLD = "('approved','delivery_started','delivered')"
GIB = 1024 ** 3


async def report(store, settings, days):
    days = int(days or 30)
    if days not in (7, 30, 90, 3650):
        raise ValueError('bad range')
    since = f'-{days} days'

    async def one(query, *args):
        return (await rows(store, query, *args))[0]

    sales = await one(
        "SELECT COUNT(*) AS orders,COALESCE(SUM(amount_toman),0) AS total,COALESCE(AVG(amount_toman),0) AS average,"
        "COALESCE(SUM(CASE WHEN payment_method='card' THEN amount_toman END),0) AS card,"
        "COALESCE(SUM(CASE WHEN payment_method='wallet' THEN amount_toman END),0) AS wallet,"
        "COUNT(DISTINCT buyer_id) AS buyers,"
        "COUNT(DISTINCT CASE WHEN EXISTS (SELECT 1 FROM orders p WHERE p.buyer_id=orders.buyer_id AND p.status IN " + SOLD +
        " AND p.created_at<datetime('now',?)) THEN buyer_id END) AS returning_buyers "
        f"FROM orders WHERE status IN {SOLD} AND created_at>=datetime('now',?)", since, since)
    money = await one(
        "SELECT (SELECT COALESCE(SUM(amount_toman),0) FROM renewals WHERE status IN ('payment_verified','completed') "
        "AND created_at>=datetime('now',?)) AS renewals,"
        "(SELECT COUNT(*) FROM renewals WHERE status IN ('payment_verified','completed') AND created_at>=datetime('now',?)) AS renewal_count,"
        "(SELECT COALESCE(SUM(amount_toman),0) FROM wallet_topups WHERE status='approved' AND created_at>=datetime('now',?)) AS topups,"
        "(SELECT COALESCE(SUM(amount_toman),0) FROM accounting_entries WHERE kind='expense' AND voided_at IS NULL "
        "AND created_at>=datetime('now',?)) AS expenses,"
        "(SELECT COALESCE(SUM(off_toman),0) FROM order_discounts) AS discounts,"
        "(SELECT COALESCE(SUM(refund_toman),0) FROM revocations WHERE restored_at IS NULL AND created_at>=datetime('now',?)) AS refunds",
        since, since, since, since, since)
    people = await one(
        "SELECT (SELECT COUNT(*) FROM users) AS users,"
        "(SELECT COUNT(*) FROM users WHERE created_at>=datetime('now',?)) AS new_users,"
        f"(SELECT COUNT(DISTINCT buyer_id) FROM orders WHERE status IN {SOLD}) AS customers,"
        "(SELECT COUNT(*) FROM users WHERE referred_by IS NOT NULL) AS invited,"
        "(SELECT COUNT(*) FROM blocked_users) AS blocked,"
        "(SELECT COALESCE(SUM(balance_toman),0) FROM wallet_accounts) AS wallet_balance,"
        "(SELECT COUNT(*) FROM resellers) AS resellers,"
        "(SELECT COUNT(*) FROM trial_accounts) AS trials,"
        "(SELECT COUNT(*) FROM trial_accounts WHERE used_bytes>0) AS trials_used,"
        f"(SELECT COUNT(*) FROM trial_accounts t WHERE EXISTS (SELECT 1 FROM orders o WHERE o.buyer_id=t.user_id AND o.status IN {SOLD})) AS trials_bought,"
        "(SELECT COUNT(*) FROM support_tickets WHERE created_at>=datetime('now',?)) AS tickets,"
        "(SELECT COUNT(*) FROM support_tickets WHERE status='open') AS open_tickets,"
        "(SELECT COUNT(*) FROM ratings) AS ratings,"
        "(SELECT AVG(stars) FROM ratings) AS stars", since, since)
    previous = None
    if days < 3650:  # The same number of days right before this range.
        before = (f'-{2 * days} days', since)
        previous = await one(
            f"SELECT (SELECT COUNT(*) FROM orders WHERE status IN {SOLD} AND created_at>=datetime('now',?) AND created_at<datetime('now',?)) AS orders,"
            f"(SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE status IN {SOLD} AND created_at>=datetime('now',?) AND created_at<datetime('now',?)) AS total,"
            f"(SELECT COUNT(DISTINCT buyer_id) FROM orders WHERE status IN {SOLD} AND created_at>=datetime('now',?) AND created_at<datetime('now',?)) AS buyers,"
            "(SELECT COUNT(*) FROM users WHERE created_at>=datetime('now',?) AND created_at<datetime('now',?)) AS new_users", *before * 4)
    accounting = await store.accounting_report(settings.cost_per_gb)
    margins = await rows(store,
        "SELECT o.plan_name AS name,COUNT(*) AS n,SUM(o.amount_toman) AS total,COALESCE(SUM(c.used_bytes),0) AS used "
        f"FROM orders o LEFT JOIN panel_clients c ON c.order_id=o.id WHERE o.status IN {SOLD} "
        "AND o.created_at>=datetime('now',?) GROUP BY o.plan_name ORDER BY total DESC LIMIT 12", since)
    for plan in margins:
        plan['cost'] = plan.pop('used') * settings.cost_per_gb // GIB
        plan['profit'] = plan['total'] - plan['cost']
    # Money in and out by day for the last seven months, counted as the accounting totals are.
    ledger = await rows(store,
        "SELECT day,SUM(income) AS income,SUM(expense) AS expense,SUM(settled) AS settled FROM ("
        f"SELECT date(created_at) AS day,amount_toman AS income,0 AS expense,0 AS settled FROM orders WHERE payment_method='card' AND status IN {SOLD} "
        "UNION ALL SELECT date(created_at),amount_toman,0,0 FROM renewals WHERE status IN ('payment_verified','completed') AND NOT EXISTS "
        "(SELECT 1 FROM wallet_transactions w WHERE w.kind='purchase' AND w.source_id='renew:'||renewals.id) "
        "UNION ALL SELECT date(created_at),amount_toman,0,0 FROM wallet_topups WHERE status='approved' "
        "UNION ALL SELECT date(created_at),kept_toman,0,0 FROM revocations WHERE restored_at IS NULL "
        "UNION ALL SELECT date(created_at),0,amount_toman,0 FROM accounting_entries WHERE kind='expense' AND voided_at IS NULL "
        "UNION ALL SELECT date(created_at),0,0,amount_toman FROM accounting_entries WHERE kind='settlement' AND voided_at IS NULL"
        ") WHERE day>=date('now','-215 days') GROUP BY day")
    return {
        'days': days, 'previous': previous, 'margins': margins, 'ledger': ledger, 'sales': sales, 'money': money, 'people': people,
        'all_time': {key: accounting[key] for key in ('income', 'traffic_cost', 'expenses', 'profit', 'partner_share', 'settled', 'pending')}
        | {'traffic_gb': round(accounting['used_bytes'] / GIB, 1)},
        'statuses': await rows(store, "SELECT CASE WHEN cancelled_at IS NOT NULL THEN 'cancelled' ELSE status END AS status,COUNT(*) AS n "
                               "FROM orders WHERE created_at>=datetime('now',?) GROUP BY 1 ORDER BY n DESC", since),
        'plans': await rows(store, f"SELECT plan_name AS name,COUNT(*) AS n,SUM(amount_toman) AS total FROM orders WHERE status IN {SOLD} "
                            "AND created_at>=datetime('now',?) GROUP BY plan_name ORDER BY total DESC LIMIT 12", since),
        'top': await rows(store, "SELECT o.buyer_id AS user,COALESCE(NULLIF(n.name,''),'@'||NULLIF(n.username,''),'کاربر '||o.buyer_id) AS name,"
                          "COUNT(*) AS n,SUM(o.amount_toman) AS total FROM orders o LEFT JOIN user_names n ON n.user_id=o.buyer_id "
                          f"WHERE o.status IN {SOLD} AND o.created_at>=datetime('now',?) GROUP BY o.buyer_id ORDER BY total DESC LIMIT 10", since),
        'daily': await rows(store, f"SELECT date(created_at) AS day,COUNT(*) AS n,SUM(amount_toman) AS total FROM orders WHERE status IN {SOLD} "
                            "AND created_at>=datetime('now',?) GROUP BY 1 ORDER BY 1 DESC LIMIT 92", since),
    }


def latest(column):
    """A column of the newest personal code of the test's owner."""
    return (f"(SELECT {column} FROM code_owners k JOIN discount_codes d ON d.code=k.code WHERE k.user_id=t.user_id "
            "ORDER BY d.created_at DESC,d.rowid DESC LIMIT 1)")


async def trials(store):
    found = await rows(store,
        "SELECT t.user_id AS user,COALESCE(NULLIF(n.name,''),'@'||NULLIF(n.username,''),'کاربر '||t.user_id) AS who,"
        "COALESCE(n.username,'') AS username,t.name AS service,t.created_at,t.used_bytes AS used,t.synced_at,"
        "EXISTS (SELECT 1 FROM panel_clients p WHERE p.username=t.username) AS renewed,"
        f"(SELECT COUNT(*) FROM orders o WHERE o.buyer_id=t.user_id AND o.status IN {SOLD}) AS orders,"
        f"(SELECT COALESCE(SUM(amount_toman),0) FROM orders o WHERE o.buyer_id=t.user_id AND o.status IN {SOLD}) AS spent,"
        "EXISTS (SELECT 1 FROM orders o WHERE o.buyer_id=t.user_id AND o.status IN ('awaiting_receipt','pending_review') "
        "AND o.cancelled_at IS NULL) AS unpaid,"
        "COALESCE(c.stage,'new') AS stage,COALESCE(c.note,'') AS note,"
        f"{latest('d.percent')} AS offer,{latest('d.expires_at')} AS offer_until,"
        "EXISTS (SELECT 1 FROM order_discounts u JOIN code_owners k ON k.code=u.code WHERE k.user_id=t.user_id) AS offer_used "
        "FROM trial_accounts t LEFT JOIN user_names n ON n.user_id=t.user_id LEFT JOIN crm_notes c ON c.user_id=t.user_id "
        "ORDER BY t.created_at DESC LIMIT 500")
    return {'trials': found}


async def trial_live(store, settings, user_id):
    found = await rows(store, 'SELECT username FROM trial_accounts WHERE user_id=?', int(user_id))
    if not found:
        raise ValueError('no trial')
    if settings.panel is None:
        return {'live': None}
    try:
        user = await settings.panel.get_user(found[0]['username'])
    except Exception as error:
        print('panel read failed:', type(error).__name__)
        return {'live': None}
    return {'live': {'status': user.status, 'used': user.current_bytes, 'limit': user.limit_bytes, 'expire': user.expire},
            'link': user.subscription_url, 'username': found[0]['username']}
