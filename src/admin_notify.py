"""Send each administrative event once per configured administrator."""
import web_push


async def notify_admins(event_key, store, telegram, settings, text, markup=None, photo=None):
    complete = True
    for admin_id in settings.admin_ids:
        try:
            claimed = await store.claim_admin_notification(event_key, admin_id)
            if not claimed:
                state = await store.admin_notification_state(event_key, admin_id)
                complete = complete and state == 'sent'
                continue
            try:
                if photo:
                    await telegram.send_photo(admin_id, photo, text, markup)
                else:
                    await telegram.send_message(admin_id, text, markup)
            except Exception:
                await store.finish_admin_notification(event_key, admin_id, False)
                complete = False
            else:
                await store.finish_admin_notification(event_key, admin_id, True)
            if admin_id == settings.admin_id:  # Once, because the claim above was won once.
                try:
                    await web_push.event(event_key, store, settings)
                except Exception as error:
                    print('push failed:', type(error).__name__)
        except Exception:
            # Other admins still get their notifications. Dashboard is the fallback.
            complete = False
    return complete
