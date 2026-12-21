"""Numeric private-chat administrators; usernames never grant access."""


def normalize_admin_ids(values):
    if type(values) is int:
        values = (values,)
    if not isinstance(values, (tuple, list, set, frozenset)) or not values:
        raise ValueError('Positive numeric administrator IDs required')
    if any(type(value) is not int or not 0 < value < 2**52 for value in values):
        raise ValueError('Positive numeric administrator IDs required')
    if len(values) > 10:
        raise ValueError('At most ten administrators are supported')
    return tuple(dict.fromkeys(values))


def admin_ids_from_env(env):
    primary = str(env.ADMIN_ID).strip()
    additional = str(getattr(env, 'ADMIN_IDS', '') or '').strip()
    parts = [primary] + (additional.split(',') if additional else [])
    if any(not item.strip().isascii() or not item.strip().isdecimal() for item in parts):
        raise ValueError('Positive numeric administrator IDs required')
    return normalize_admin_ids(tuple(int(item.strip()) for item in parts))


def is_admin(user_id, admin_ids):
    return type(user_id) is int and user_id in normalize_admin_ids(admin_ids)
