"""Remember each customer's Telegram name and username."""


def _clean(person):
    name = ' '.join(str(person.get(key) or '') for key in ('first_name', 'last_name')).strip()
    return name[:80], str(person.get('username') or '')[:32]


async def remember(store, person):
    if not isinstance(person, dict) or type(person.get('id')) is not int or person.get('is_bot'):
        return
    name, username = _clean(person)
    if not name and not username:
        return
    await store.db.prepare(
        'INSERT INTO user_names(user_id,name,username) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET '
        'name=excluded.name,username=excluded.username,updated_at=CURRENT_TIMESTAMP '
        'WHERE name<>excluded.name OR username<>excluded.username'
    ).bind(person['id'], name, username).run()


async def fill_missing(store, telegram, people, limit=10):
    """Ask Telegram once for customers who have not written since names were stored."""
    for person in [p for p in people if not p['name'] and not p['username']][:limit]:
        try:
            chat = (await telegram.call('getChat', {'chat_id': person['id']}))['result']
            await remember(store, dict(chat, id=person['id']))
            person['name'], person['username'] = _clean(chat)
        except Exception as error:
            print('name lookup failed:', type(error).__name__)
