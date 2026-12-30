"""Scheduled work beyond service health; one failure never stops the rest."""
from broadcast import deliver
from reminders import send_reminders
from reports import nightly
from shop_settings import apply_overrides
from wallet_renew import renew_due


async def run_growth(store, telegram, settings):
    settings = await apply_overrides(settings, store)
    for job in (lambda: renew_due(store, telegram, settings),
                lambda: nightly(store, telegram, settings),
                lambda: deliver(store, telegram),
                lambda: send_reminders(store, telegram, settings)):
        try:
            await job()
        except Exception as error:
            print('scheduled job failed:', type(error).__name__, error)
