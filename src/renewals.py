"""Card-to-card renewal requests; panel extension remains an explicit admin action."""
from html import escape

from admin_notify import notify_admins
from buyer import valid_order,valid_page
from menu import BACK_MENU,button,page_buttons,plan_volume
from order_names import order_label,order_ref
from ui_state import leave_input_mode


def renewal_identity(order,renewal):
    volume = plan_volume(renewal["volume_gb"], order.get("unlimited"))
    return (f'نام کانفیگ: <b>{escape(order_label(order))}</b>\n'
            f'شناسه خرید: <code>{order_ref(order)}</code>\n'
            f'شناسه درخواست: <code>{renewal["id"][:8]}</code>\n'
            f'آیدی خریدار: <code>{renewal["buyer_id"]}</code>\n'
            f'پلن: {escape(str(order["plan_name"]))}\n'
            f'تمدید: {volume} / {renewal["duration_days"]} روز\n'
            f'مبلغ: <b>{renewal["amount_toman"]:,} تومان</b>')


def renewal_card(renewal,order,settings):
    return (f'🔄 <b>درخواست تمدید {escape(order_label(order))}</b>\n'
            f'شناسه: <code>{renewal["id"][:8]}</code>\n'
            f'مبلغ: <b>{renewal["amount_toman"]:,} تومان</b>\n'
            f'شماره کارت: <code>{escape(settings.card_number)}</code>\n'
            f'به نام: <b>{escape(settings.card_holder)}</b>\n\n'
            'پس از واریز، «ارسال رسید» را بزنید و تصویر رسید را ارسال کنید. '
            'تأیید پرداخت و تمدید دستی سرویس توسط مدیر دو مرحلهٔ جدا هستند.')


def renewal_receipt_actions(renewal_id):
    return {'inline_keyboard':[[button('ارسال رسید',f'renew:receipt:{renewal_id}','success')],
                               [button('↩️ اشتراک‌های من','mine:0')]]}


async def renewal_admin_page(user_id,page,store,telegram):
    items=await store.renewal_admin_list(page)
    lines=[f'🔄 <b>درخواست‌های تمدید · صفحه {page+1}</b>']
    rows=[]
    labels={'awaiting_receipt':'در انتظار رسید','pending_review':'بررسی پرداخت',
            'payment_verified':'نیازمند تمدید دستی'}
    for item in items[:5]:
        order=await store.get_order(item['order_id'])
        lines.append(f'{escape(order_label(order))} · کاربر <code>{item["buyer_id"]}</code> · '
                     f'{item["amount_toman"]:,} تومان · {labels[item["status"]]}')
        rows.append([button(f'{order_label(order)[:20]} · {item["id"][:8]}',f'renew:admin:view:{item["id"]}')])
    if not items:
        lines.append('درخواست بازی وجود ندارد.')
    rows+=page_buttons('renew:admin:list',page,len(items)>5)
    rows.append([button('↩️ ادمین','adm:home')])
    await telegram.send_message(user_id,'\n'.join(lines),{'inline_keyboard':rows})


async def renewal_callback(callback,store,telegram,settings):
    data=callback.data
    if not data.startswith('renew:'):
        return False
    await telegram.answer_callback(callback.query_id,None,False)
    user_id=callback.user_id
    parts=data.split(':')
    if len(parts)==3 and parts[1] in ('ask','create') and valid_order(parts[2]):
        order=await store.get_order(parts[2])
        if not order or order['buyer_id']!=user_id or order['status']!='delivered':
            await telegram.send_message(user_id,'این اشتراک برای تمدید در دسترس نیست.',BACK_MENU)
            return True
        plan=await store.get_plan(order['plan_id'])
        if not plan:
            await telegram.send_message(user_id,'پلن این اشتراک فعلاً برای تمدید فعال نیست؛ با پشتیبانی تماس بگیرید.',BACK_MENU)
            return True
        if parts[1]=='ask':
            volume = plan_volume(plan["volume_gb"], plan["category"] == "unlimited")
            await telegram.send_message(user_id,
                f'🔄 تمدید <b>{escape(order_label(order))}</b> · <code>{order_ref(order)}</code>\n'
                f'{volume} / {plan["duration_days"]} روز · <b>{plan["price_toman"]:,} تومان</b>\n'
                'پس از ثبت درخواست، اطلاعات واریز نمایش داده می‌شود. افزایش حجم و زمان بعد از '
                'تأیید پرداخت، به‌صورت دستی توسط مدیر انجام می‌شود.',
                {'inline_keyboard':[[button('✅ ثبت درخواست تمدید',f'renew:create:{order["id"]}','success')],
                                    [button('↩️ اشتراک',f'ord:{order["id"]}')]]})
            return True
        renewal,created=await store.create_renewal(order['id'],user_id,callback.query_id)
        if not renewal:
            await telegram.send_message(user_id,'ثبت درخواست تمدید انجام نشد؛ دوباره تلاش کنید.',BACK_MENU)
            return True
        if created:
            await notify_admins('renewal-request:'+renewal['id'],store,telegram,settings,
                '🔄 <b>درخواست تمدید جدید</b>\n'+renewal_identity(order,renewal)+
                '\n\nپس از دریافت رسید، واریز واقعی را در بانک بررسی کنید.',
                {'inline_keyboard':[[button('مشاهده درخواست',f'renew:admin:view:{renewal["id"]}')]]})
        if renewal['status']=='awaiting_receipt':
            await leave_input_mode(user_id,store,telegram)
            await store.select_renewal_receipt(renewal['id'],user_id)
            await telegram.send_message(user_id,renewal_card(renewal,order,settings)+
                                        '\n\n📷 تصویر بعدی برای همین تمدید ثبت می‌شود.',
                                        renewal_receipt_actions(renewal['id']))
        else:
            await telegram.send_message(user_id,'این درخواست قبلاً ثبت شده است؛ وضعیت آن را در اشتراک‌های من ببینید.',BACK_MENU)
        return True
    if len(parts)==3 and parts[1]=='receipt' and valid_order(parts[2]):
        candidate=await store.get_renewal(parts[2])
        if candidate and candidate['buyer_id']==user_id and candidate['status'] in ('awaiting_receipt','pending_review'):
            if not await store.claim_support_input('renewal-receipt:'+callback.query_id):
                return True
            await leave_input_mode(user_id,store,telegram)
            renewal=await store.select_renewal_receipt(parts[2],user_id)
        else:
            renewal=None
        if renewal:
            order=await store.get_order(renewal['order_id'])
            await telegram.send_message(user_id,renewal_card(renewal,order,settings)+
                                        '\n\n📷 عکس رسید را بفرستید؛ تصویر بعدی فقط برای همین تمدید ثبت می‌شود.',
                                        renewal_receipt_actions(renewal['id']))
        else:
            await telegram.send_message(user_id,'این درخواست تمدید در دسترس نیست.',BACK_MENU)
        return True
    if len(parts)>=3 and parts[1]=='admin':
        if not settings.is_admin(user_id):
            await telegram.send_message(user_id,'این بخش فقط برای مدیر است.',BACK_MENU)
            return True
        if len(parts)==4 and parts[2]=='list' and valid_page(parts[3]):
            await renewal_admin_page(user_id,int(parts[3]),store,telegram)
            return True
        if len(parts)==4 and parts[2] in ('view','approve','confirm','reject','done','finish') and valid_order(parts[3]):
            renewal=await store.get_renewal(parts[3])
            if not renewal:
                await telegram.send_message(user_id,'درخواست تمدید پیدا نشد.',BACK_MENU)
                return True
            order=await store.get_order(renewal['order_id'])
            identity=renewal_identity(order,renewal)
            action=parts[2]
            if action=='view':
                status={'awaiting_receipt':'در انتظار رسید','pending_review':'در انتظار بررسی پرداخت',
                        'payment_verified':'پرداخت تأیید شده؛ نیازمند تمدید دستی',
                        'completed':'تمدید انجام شده','rejected':'رسید رد شده'}[renewal['status']]
                rows=[]
                if renewal['status']=='pending_review':
                    rows=[[button('🧾 مشاهده رسید',f'renew:admin:approve:{renewal["id"]}')],
                          [button('❌ رد رسید',f'renew:admin:reject:{renewal["id"]}','danger')]]
                elif renewal['status']=='payment_verified':
                    rows=[[button('✅ تمدید دستی انجام شد',f'renew:admin:done:{renewal["id"]}','success')]]
                rows.append([button('↩️ درخواست‌ها','renew:admin:list:0')])
                await telegram.send_message(user_id,'🔄 <b>درخواست تمدید</b>\n'+identity+f'\nوضعیت: {status}',
                                            {'inline_keyboard':rows})
                return True
            if action in ('approve','confirm','reject') and renewal['status']!='pending_review':
                await telegram.send_message(user_id,'این رسید دیگر منتظر بررسی نیست.',BACK_MENU)
                return True
            if action=='approve':
                await store.prompt_renewal_payment(renewal['id'])
                await telegram.send_photo(user_id,renewal['receipt_file_id'],
                    '🧾 <b>رسید تمدید</b>\n'+identity+'\n\nصرف تصویر رسید کافی نیست؛ واریز را در بانک بررسی کنید.',
                    {'inline_keyboard':[[button('✅ واریز را در بانک دیدم',f'renew:admin:confirm:{renewal["id"]}','success')],
                                        [button('❌ رد رسید',f'renew:admin:reject:{renewal["id"]}','danger')]]})
                return True
            if action in ('confirm','reject'):
                decision='payment_verified' if action=='confirm' else 'rejected'
                renewal,changed=await store.review_renewal_payment(renewal['id'],user_id,decision)
                if changed and decision=='payment_verified':
                    await telegram.send_message(renewal['buyer_id'],
                        f'✅ پرداخت تمدید <b>{escape(order_label(order))}</b> تأیید شد. '
                        'مدیر حجم و زمان سرویس را در پنل به‌صورت دستی تمدید می‌کند.',BACK_MENU)
                    await notify_admins('renewal-manual:'+renewal['id'],store,telegram,settings,
                        '⚠️ <b>تمدید دستی سرویس لازم است</b>\n'+identity+
                        '\n\nپس از افزایش واقعی حجم و زمان همین سرویس در پنل، دکمهٔ تکمیل را بزنید.',
                        {'inline_keyboard':[[button('✅ تمدید دستی انجام شد',f'renew:admin:done:{renewal["id"]}','success')]]})
                elif changed:
                    await telegram.send_message(renewal['buyer_id'],
                        f'❌ رسید تمدید <b>{escape(order_label(order))}</b> رد شد؛ برای پیگیری به پشتیبانی پیام دهید.',BACK_MENU)
                await telegram.send_message(user_id,'پرداخت تأیید شد؛ تمدید دستی باقی مانده است.' if changed and decision=='payment_verified'
                                            else 'رسید رد شد.' if changed else 'این رسید قبلاً بررسی شده است.',BACK_MENU)
                return True
            if action in ('done','finish'):
                if renewal['status']!='payment_verified':
                    await telegram.send_message(user_id,'پرداخت این تمدید تأیید نشده یا قبلاً تکمیل شده است.',BACK_MENU)
                    return True
                if action=='done':
                    await store.prompt_renewal_completion(renewal['id'])
                    await telegram.send_message(user_id,
                        'آیا حجم و زمان همین سرویس را واقعاً در پنل افزایش داده‌اید؟\n'+identity,
                        {'inline_keyboard':[[button('✅ بله، در پنل تمدید کردم',f'renew:admin:finish:{renewal["id"]}','success')],
                                            [button('↩️ بازگشت',f'renew:admin:view:{renewal["id"]}')]]})
                    return True
                renewal,changed=await store.complete_renewal(renewal['id'],user_id)
                if changed:
                    await telegram.send_message(renewal['buyer_id'],
                        f'✅ تمدید سرویس <b>{escape(order_label(order))}</b> توسط مدیر انجام شد. '
                        'وضعیت واقعی حجم و زمان را در برنامه یا پنل بررسی کنید.',BACK_MENU)
                await telegram.send_message(user_id,'تمدید ثبت شد.' if changed else 'این تمدید قبلاً ثبت شده است.',BACK_MENU)
                return True
    await telegram.send_message(user_id,'گزینهٔ تمدید نامعتبر است.',BACK_MENU)
    return True


async def renewal_photo(message,store,telegram,settings):
    user_id=message['from']['id']
    message_id=message.get('message_id')
    photos=message.get('photo')
    if type(message_id) is not int or not isinstance(photos,list) or not photos:
        return False
    file_id=photos[-1].get('file_id') if isinstance(photos[-1],dict) else None
    if not isinstance(file_id,str) or not file_id:
        return False
    prior=await store.renewal_receipt_source(user_id,message_id)
    selected=await store.db.prepare('SELECT renewal_id FROM renewal_receipt_inputs WHERE user_id=?').bind(user_id).first()
    if not prior and not selected:
        return False
    renewal,attached=(prior,False) if prior else await store.attach_renewal_receipt(user_id,message_id,file_id)
    if not renewal:
        await telegram.send_message(user_id,'این درخواست تمدید دیگر منتظر رسید نیست.',BACK_MENU)
        return True
    if renewal['status']!='pending_review':
        return True
    order=await store.get_order(renewal['order_id'])
    await notify_admins(f"renewal-receipt:{renewal['id']}:{renewal['receipt_message_id']}",store,telegram,settings,
        '🧾 <b>رسید تمدید</b>\n'+renewal_identity(order,renewal)+
        '\n\nتصویر رسید به‌تنهایی اثبات واریز نیست؛ تراکنش را در بانک بررسی کنید.',
        {'inline_keyboard':[[button('✅ بررسی پرداخت',f'renew:admin:approve:{renewal["id"]}','success')],
                            [button('❌ رد رسید',f'renew:admin:reject:{renewal["id"]}','danger')]]},
        photo=renewal['receipt_file_id'])
    if attached:
        await telegram.send_message(user_id,'🧾 رسید تمدید ثبت شد و در انتظار بررسی پرداخت است.\nبرای فرستادن عکس جدید، «ارسال رسید» را بزنید.',renewal_receipt_actions(renewal['id']))
    return True
