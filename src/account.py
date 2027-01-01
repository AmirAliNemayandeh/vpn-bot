"""The customer's own account screen: wallet, services, club level and preferences."""
import club
import reseller
import weekly
from menu import button, fa, toman


async def account_callback(callback, store, telegram, settings):
    if callback.data not in ('me:show', 'wr:on', 'wr:off'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    user_id = callback.user_id
    await store.insert_user(user_id)
    if callback.data != 'me:show':
        await weekly.set_wanted(store, user_id, callback.data == 'wr:on')
    cfg = await club.config(store)
    count = await store.db.prepare("SELECT COUNT(*) AS n FROM orders WHERE buyer_id=? AND status='delivered'"
                                   ).bind(user_id).first()
    text = (f'👤 <b>حساب من</b>\n\n<blockquote>💎 سرویس‌ها: <b>{fa(count["n"])}</b>\n'
            f'👛 کیف پول: <b>{toman(await store.wallet_balance(user_id))}</b></blockquote>')
    club_text = club.text(await club.status(store, user_id))
    if club_text:
        text += '\n\n' + club_text
    rows = [[button('💎 سرویس‌های من', 'menu:mine'), button('👛 کیف پول', 'menu:wallet')],
            [button('🎟 کد تخفیف', 'dc:ask'), button('🎁 دعوت دوستان', 'menu:referral')]]
    if cfg['weekly_on']:
        wanted = await weekly.wanted(store, user_id)
        rows.append([button('📊 گزارش هفتگی: روشن' if wanted else '📊 گزارش هفتگی: خاموش', 'wr:off' if wanted else 'wr:on')])
    if await reseller.percent_of(store, user_id):
        rows.insert(0, [button('🤝 پنل نماینده', 'rs:home', 'primary')])
    rows.append([button('↩️ منوی اصلی', 'menu:home')])
    await telegram.send_message(user_id, text, {'inline_keyboard': rows})
    return True
