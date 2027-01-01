"""Scheduled work beyond service health; one failure never stops the rest."""
from alerts import check, report
from broadcast import deliver
from comeback import send_offers
from weekly import send_weekly
from reminders import send_reminders, send_unpaid
from reports import nightly
from shop_settings import apply_overrides
from wallet_renew import renew_due


async def run_growth(store, telegram, settings):
    settings = await apply_overrides(settings, store)
    for job in (lambda: check(store, telegram, settings),
                lambda: renew_due(store, telegram, settings),
                lambda: nightly(store, telegram, settings),
                lambda: deliver(store, telegram),
                lambda: send_offers(store, telegram, settings),
                lambda: send_weekly(store, telegram, settings),
                lambda: send_reminders(store, telegram, settings),
                lambda: send_unpaid(store, telegram, settings)):
        try:
            await job()
        except Exception as error:
            print('scheduled job failed:', type(error).__name__, error)
            await report(store, telegram, settings, 'job', f'یکی از کارهای خودکار خطا داد (<code>{type(error).__name__}</code>).')
