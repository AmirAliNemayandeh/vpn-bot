"""One to five stars after connecting; a low score reaches the owners."""
from alerts import report
from menu import button, fa

ROW = [button(f'{fa(n)} ⭐️', f'rate:{n}') for n in range(1, 6)]


async def save(store, telegram, settings, user_id, stars):
    if stars not in (1, 2, 3, 4, 5):
        return False
    await store.db.prepare('INSERT INTO ratings(user_id,stars) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET '
                           'stars=excluded.stars,updated_at=CURRENT_TIMESTAMP').bind(user_id, stars).run()
    if stars <= 3:
        await report(store, telegram, settings, f'rating:{user_id}',
                     f'کاربر <code>{user_id}</code> به اتصال امتیاز {fa(stars)} از ۵ داد.')
    return True


async def summary(store):
    row = await store.db.prepare('SELECT COUNT(*) AS n,COALESCE(AVG(stars),0) AS average FROM ratings').bind().first()
    return {'count': row['n'], 'average': round(row['average'], 1)}


async def rating_callback(callback, store, telegram, settings):
    if not callback.data.startswith('rate:'):
        return False
    stars = callback.data[5:]
    await telegram.answer_callback(callback.query_id, None, False)
    if stars not in ('1', '2', '3', '4', '5') or not await save(store, telegram, settings, callback.user_id, int(stars)):
        return True
    if int(stars) <= 3:
        await telegram.send_message(callback.user_id, 'متأسفیم که راضی نبودید. بگویید مشکل چیست تا درستش کنیم.',
                                    {'inline_keyboard': [[button('🎧 پیام به پشتیبانی', 'menu:support', 'primary')],
                                                         [button('↩️ منوی اصلی', 'menu:home')]]})
    else:
        await telegram.send_message(callback.user_id, '💛 ممنون از امتیازتان!',
                                    {'inline_keyboard': [[button('↩️ منوی اصلی', 'menu:home')]]})
    return True
