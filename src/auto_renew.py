"""Extend a panel service after its renewal payment is verified."""
from datetime import datetime, timedelta, timezone

GIB = 1024 ** 3


async def extend_service(renewal, store, settings):
    """True once the panel holds the new limits. Safe to call again after a failure."""
    if settings.panel is None:
        return False
    client = await store.panel_client(renewal['order_id'])
    if not client:
        return False
    try:
        user = await settings.panel.get_user(client['username'])
        if user.status == 'disabled':
            return False
        # The goal is stored first, so a retry never adds the volume or days twice.
        if not await store.renewal_target(renewal['id']):
            order = await store.get_order(renewal['order_id'])
            seconds = renewal['duration_days'] * 86400
            limit = 0 if order.get('unlimited') or not user.limit_bytes else user.limit_bytes + renewal['volume_gb'] * GIB
            expire = hold = None
            if user.status == 'on_hold':
                hold = user.hold_seconds + seconds
            elif user.expire:
                end = datetime.fromisoformat(user.expire.replace('Z', '+00:00'))
                if end.tzinfo is None:
                    end = end.replace(tzinfo=timezone.utc)
                expire = (max(end, datetime.now(timezone.utc)) + timedelta(seconds=seconds)).strftime('%Y-%m-%dT%H:%M:%SZ')
            await store.save_renewal_target(renewal['id'], limit, expire, hold)
        target = await store.renewal_target(renewal['id'])
        if target['applied_at']:
            return True
        changes = {'data_limit': target['limit_bytes']}
        if target['hold_seconds']:
            changes['on_hold_expire_duration'] = target['hold_seconds']
        if target['expire']:
            changes['expire'] = target['expire']
        if user.status in ('limited', 'expired'):
            changes['status'] = 'active'
        await settings.panel.modify_user(client['username'], changes)
        await store.mark_renewal_applied(renewal['id'])
        return True
    except Exception as error:
        print('automatic renewal failed:', type(error).__name__, error)
        return False
