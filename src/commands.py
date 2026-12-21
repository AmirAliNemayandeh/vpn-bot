"""Telegram's slash-command menu for private buyer and admin chats."""
from access import normalize_admin_ids

BUYER_COMMANDS = [
    {"command": "start", "description": "نمایش منوی اصلی داخل چت"},
]

ADMIN_COMMANDS = BUYER_COMMANDS


def command_projection(result):
    if not isinstance(result, list):
        raise RuntimeError('Telegram command verification failed')
    return [{'command': row.get('command'), 'description': row.get('description')}
            for row in result if isinstance(row, dict)]


async def register_commands(telegram, admin_ids) -> dict:
    """Explicit, idempotent setup; never called by ordinary updates or /start."""
    admin_ids = normalize_admin_ids(admin_ids)
    settings = [
        ({'type': 'default'}, []),
        ({'type': 'all_group_chats'}, []),
        ({'type': 'all_chat_administrators'}, []),
        ({'type': 'all_private_chats'}, BUYER_COMMANDS),
    ] + [({'type': 'chat', 'chat_id': admin_id}, ADMIN_COMMANDS) for admin_id in admin_ids]
    for scope, expected in settings:
        for language in ('', 'fa'):
            payload = {'scope': scope, 'language_code': language}
            current = await telegram.call('getMyCommands', payload)
            if command_projection(current.get('result')) != expected:
                applied = await telegram.call('setMyCommands', {**payload, 'commands': expected})
                if applied.get('result') is not True:
                    raise RuntimeError('Telegram command registration failed')
                current = await telegram.call('getMyCommands', payload)
                if command_projection(current.get('result')) != expected:
                    raise RuntimeError('Telegram command verification failed')
    for scope in ({}, *({'chat_id': admin_id} for admin_id in admin_ids)):
        current = await telegram.call('getChatMenuButton', scope)
        if current.get('result') != {'type': 'commands'}:
            applied = await telegram.call('setChatMenuButton', {**scope, 'menu_button': {'type': 'commands'}})
            if applied.get('result') is not True:
                raise RuntimeError('Telegram menu button registration failed')
            current = await telegram.call('getChatMenuButton', scope)
            if current.get('result') != {'type': 'commands'}:
                raise RuntimeError('Telegram menu button verification failed')
    return {'commands_verified': True, 'menu_buttons_verified': True,
            'buyer_command_count': len(BUYER_COMMANDS), 'admin_command_count': len(ADMIN_COMMANDS),
            'admin_chat_count': len(admin_ids)}
