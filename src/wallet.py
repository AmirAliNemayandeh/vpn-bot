"""Private referral and wallet conversations."""
import re
from html import escape

from admin_notify import notify_admins
from buyer import valid_page, valid_order
from menu import BACK_MENU, button, page_buttons
from ui_state import leave_input_mode


def parse_amount(value):
    if not isinstance(value,str):
        return None
    value=value.strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789'))
    value=value.replace(',','').replace('٬','').replace(' ','')
    if not value or not value.isascii() or not value.isdecimal():
        return None
    amount=int(value)
    return amount if 1<=amount<=1_000_000_000 else None


async def show_wallet(user_id,store,telegram):
    await store.insert_user(user_id)
    balance=await store.wallet_balance(user_id)
    open_item=await store.open_topup(user_id)
    rows=[[button('➕ افزایش موجودی','wallet:add','success')]]
    if open_item:
        status={'draft':'در انتظار تأیید مبلغ','awaiting_receipt':'در انتظار رسید','pending_review':'در انتظار بررسی مدیر'}[open_item['status']]
        text=f'👛 <b>کیف پول</b>\nموجودی: <b>{balance:,} تومان</b>\n\nشارژ باز: {open_item["amount_toman"]:,} تومان · {status}'
        if open_item['status']=='draft':
            rows.insert(0,[button('✅ تأیید مبلغ شارژ',f'wallet:confirm:{open_item["id"]}')])
            rows.insert(1,[button('لغو و ورود مبلغ جدید',f'wallet:cancel:{open_item["id"]}','danger')])
        elif open_item['status'] in ('awaiting_receipt','pending_review'):
            rows.insert(0,[button('ارسال رسید',f'wallet:receipt:{open_item["id"]}')])
    else:
        text=f'👛 <b>کیف پول</b>\nموجودی: <b>{balance:,} تومان</b>\n\nبرای شارژ، مبلغ را به تومان وارد کنید. پس از تأیید مبلغ، شماره کارت نمایش داده می‌شود.'
    rows += [[button('⚡ خرید اشتراک','menu:plans')],[button('↩️ منو','menu:home')]]
    await telegram.send_message(user_id,text,{'inline_keyboard':rows})


async def show_referrals(user_id,store,telegram,settings,page=0):
    await store.insert_user(user_id)
    username=settings.bot_username
    if not username:
        result=await telegram.call('getMe',{})
        info=result.get('result') if isinstance(result,dict) else None
        username=info.get('username') if isinstance(info,dict) else None
    if not isinstance(username,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',username):
        await telegram.send_message(user_id,'لینک دعوت بات اکنون در دسترس نیست؛ بعداً دوباره تلاش کنید.',BACK_MENU)
        return
    total=await store.referral_total(user_id)
    members=await store.referral_stats(user_id,page)
    link=f'https://t.me/{username}?start=r{user_id}'
    lines=['👥 <b>زیرمجموعه‌گیری</b>',
           f'لینک دعوت اختصاصی شما:\n<a href="{escape(link)}">باز کردن لینک دعوت</a>\n<code>{escape(link)}</code>',
           f'زیرمجموعه‌ها: {total["members"]} نفر',
           f'پورسانت دریافت‌شده: {total["earned_toman"]:,} تومان',
           'از هر خرید موفق زیرمجموعه، ۲۰٪ مبلغ خرید پس از تحویل سرویس به کیف پول شما افزوده می‌شود.',
           f'\n<b>زیرمجموعه‌ها · صفحه {page+1}</b>']
    lines += [f'<code>{r["telegram_user_id"]}</code> · سود: {r["earned_toman"]:,} تومان' for r in members[:10]] or ['هنوز زیرمجموعه‌ای ندارید.']
    rows=page_buttons('ref',page,len(members)>10)
    rows.append([button('↩️ منو','menu:home')])
    await telegram.send_message(user_id,'\n'.join(lines),{'inline_keyboard':rows})


def topup_actions(topup_id):
    return {'inline_keyboard':[[button('ارسال رسید',f'wallet:receipt:{topup_id}','success')],
                               [button('↩️ کیف پول','menu:wallet')]]}


def topup_card_text(topup,settings):
    return (f'💳 <b>شارژ کیف پول</b>\nمبلغ: <b>{topup["amount_toman"]:,} تومان</b>\n'
            f'شماره کارت: <code>{escape(settings.card_number)}</code>\n'
            f'به نام: <b>{escape(settings.card_holder)}</b>\n\n'
            'پس از واریز، «ارسال رسید» را بزنید و تصویر رسید را بفرستید. مبلغ فقط پس از بررسی و تأیید مدیر به کیف پول افزوده می‌شود.')


async def wallet_callback(callback,store,telegram,settings):
    data=callback.data
    if data=='menu:wallet':
        await telegram.answer_callback(callback.query_id,None,False)
        await leave_input_mode(callback.user_id,store,telegram)
        await show_wallet(callback.user_id,store,telegram)
        return True
    if data=='menu:referral' or data.startswith('ref:'):
        await telegram.answer_callback(callback.query_id,None,False)
        page=0 if data=='menu:referral' else (int(data[4:]) if valid_page(data[4:]) else None)
        if page is not None:
            await show_referrals(callback.user_id,store,telegram,settings,page)
        return True
    if not data.startswith('wallet:'):
        return False
    await telegram.answer_callback(callback.query_id,None,False)
    user_id=callback.user_id
    if data=='wallet:add':
        await store.insert_user(user_id)
        opened=await store.open_topup(user_id)
        if opened:
            await show_wallet(user_id,store,telegram)
            return True
        if not await store.claim_support_input('wallet-add:'+callback.query_id):
            return True
        await leave_input_mode(user_id,store,telegram)
        await store.begin_wallet_amount(user_id)
        await telegram.send_message(user_id,'مبلغ شارژ را به تومان، فقط به صورت عدد، بفرستید (حداکثر ۱٬۰۰۰٬۰۰۰٬۰۰۰ تومان).',BACK_MENU)
        return True
    parts=data.split(':')
    if len(parts)==3 and parts[1] in ('confirm','receipt') and valid_order(parts[2]):
        candidate=await store.get_topup(parts[2])
        allowed=('draft','awaiting_receipt') if parts[1]=='confirm' else ('awaiting_receipt','pending_review')
        if candidate and candidate['user_id']==user_id and candidate['status'] in allowed:
            if parts[1]=='receipt' and not await store.claim_support_input('wallet-receipt:'+callback.query_id):
                return True
            await leave_input_mode(user_id,store,telegram)
            topup=(await store.confirm_topup(parts[2],user_id) if parts[1]=='confirm'
                   else await store.select_topup_receipt(parts[2],user_id))
        else:
            topup=None
        if topup and topup['status'] in ('awaiting_receipt','pending_review'):
            await telegram.send_message(user_id,topup_card_text(topup,settings)+
                                        '\n\n📷 عکس رسید را بفرستید؛ تصویر بعدی برای همین شارژ ثبت می‌شود.',topup_actions(topup['id']))
        else:
            await telegram.send_message(user_id,'این درخواست شارژ در دسترس نیست.',BACK_MENU)
        return True
    if len(parts)==3 and parts[1]=='cancel' and valid_order(parts[2]):
        cancelled=await store.cancel_topup_draft(parts[2],user_id)
        if cancelled:
            await telegram.send_message(user_id,'مبلغ قبلی لغو شد؛ می‌توانید مبلغ تازه وارد کنید.',
                                        {'inline_keyboard':[[button('➕ مبلغ جدید','wallet:add')]]})
        else:
            await show_wallet(user_id,store,telegram)
        return True
    if len(parts)>=3 and parts[1]=='admin':
        if not settings.is_admin(user_id):
            await telegram.send_message(user_id,'این بخش فقط برای مدیر است.',BACK_MENU)
            return True
        if len(parts)==4 and parts[2]=='list' and valid_page(parts[3]):
            page=int(parts[3])
            items=await store.pending_topups(page)
            lines=[f'🧾 <b>شارژهای منتظر بررسی · صفحه {page+1}</b>']
            rows=[]
            for item in items[:10]:
                lines.append(f'<code>{item["id"][:8]}</code> · کاربر <code>{item["user_id"]}</code> · {item["amount_toman"]:,} تومان')
                rows.append([button(f'رسید {item["id"][:8]}',f'wallet:admin:view:{item["id"]}')])
            if not items:
                lines.append('موردی وجود ندارد.')
            rows+=page_buttons('wallet:admin:list',page,len(items)>10)
            rows.append([button('↩️ ادمین','adm:home')])
            await telegram.send_message(user_id,'\n'.join(lines),{'inline_keyboard':rows})
            return True
        if len(parts)==4 and valid_order(parts[3]) and parts[2] in ('view','approve','confirm','reject','back'):
            topup=await store.get_topup(parts[3])
            if not topup or topup['status']!='pending_review':
                await telegram.send_message(user_id,'این شارژ دیگر منتظر بررسی نیست.',BACK_MENU)
                return True
            if parts[2] in ('view','back'):
                await telegram.send_photo(user_id,topup['receipt_file_id'],
                    f'🧾 شارژ کیف پول\nکاربر: <code>{topup["user_id"]}</code>\nمبلغ: {topup["amount_toman"]:,} تومان\n'
                    'پیش از تأیید، واریز را در بانک بررسی کنید.',
                    {'inline_keyboard':[[button('✅ تأیید',f'wallet:admin:approve:{topup["id"]}','success')],
                                        [button('❌ رد',f'wallet:admin:reject:{topup["id"]}','danger')]]})
                return True
            if parts[2]=='approve':
                await store.prompt_topup_approval(topup['id'])
                await telegram.send_message(user_id,
                    f'آیا واریز واقعی {topup["amount_toman"]:,} تومان برای کاربر <code>{topup["user_id"]}</code> را در بانک دیده‌اید؟',
                    {'inline_keyboard':[[button('✅ واریز را در بانک دیدم',f'wallet:admin:confirm:{topup["id"]}','success')],
                                        [button('↩️ برگشت',f'wallet:admin:back:{topup["id"]}')]]})
                return True
            decision='approved' if parts[2]=='confirm' else 'rejected'
            topup,changed=await store.review_topup(topup['id'],user_id,decision)
            if changed:
                if decision=='approved':
                    await telegram.send_message(topup['user_id'],
                        f'✅ شارژ {topup["amount_toman"]:,} تومانی تأیید شد و به کیف پول شما اضافه شد.',BACK_MENU)
                else:
                    await telegram.send_message(topup['user_id'],'❌ رسید شارژ کیف پول رد شد؛ برای پیگیری با پشتیبانی تماس بگیرید.',BACK_MENU)
            await telegram.send_message(user_id,'شارژ تأیید شد.' if changed and decision=='approved' else
                                        'رسید رد شد.' if changed else 'این شارژ قبلاً بررسی شده است.',BACK_MENU)
            return True
    await telegram.send_message(user_id,'گزینهٔ کیف پول نامعتبر است.',BACK_MENU)
    return True


async def wallet_amount_message(message,store,telegram):
    user_id=message['from']['id']
    message_id=message.get('message_id')
    if type(message_id) is not int:
        return False
    prior=await store.db.prepare('SELECT * FROM wallet_topups WHERE user_id=? AND source_message_id=?').bind(user_id,message_id).first()
    state=await store.wallet_amount_input(user_id)
    if not prior and not state:
        return False
    value=message.get('text')
    if isinstance(value,str) and value.startswith('/'):
        return False
    if prior:
        return True
    amount=parse_amount(value)
    if amount is None:
        await telegram.send_message(user_id,'مبلغ معتبر به تومان وارد کنید؛ عددی بین ۱ تا ۱٬۰۰۰٬۰۰۰٬۰۰۰.',BACK_MENU)
        return True
    topup=await store.save_topup_amount(user_id,message_id,amount)
    if topup:
        await telegram.send_message(user_id,f'مبلغ شارژ: <b>{amount:,} تومان</b>\nاگر درست است، تأیید کنید تا شماره کارت نمایش داده شود.',
            {'inline_keyboard':[[button('✅ تأیید مبلغ',f'wallet:confirm:{topup["id"]}','success')],
                                [button('↩️ کیف پول','menu:wallet')]]})
    else:
        await show_wallet(user_id,store,telegram)
    return True


async def wallet_photo(message,store,telegram,settings):
    user_id=message['from']['id']
    message_id=message.get('message_id')
    photos=message.get('photo')
    if type(message_id) is not int or not isinstance(photos,list) or not photos:
        return False
    file_id=photos[-1].get('file_id') if isinstance(photos[-1],dict) else None
    if not isinstance(file_id,str) or not file_id:
        return False
    prior=await store.topup_receipt_source(user_id,message_id)
    selected=await store.db.prepare('SELECT topup_id FROM wallet_receipt_inputs WHERE user_id=?').bind(user_id).first()
    if not prior and not selected:
        return False
    topup,attached=(prior,False) if prior else await store.attach_topup_receipt(user_id,message_id,file_id)
    if topup and topup['status']=='pending_review':
        await notify_admins(f"wallet-topup:{topup['id']}:{topup['receipt_message_id']}",store,telegram,settings,
            f'🧾 <b>رسید شارژ کیف پول</b>\nکاربر: <code>{user_id}</code>\nمبلغ: <b>{topup["amount_toman"]:,} تومان</b>\n'
            'تصویر رسید به‌تنهایی اثبات واریز نیست؛ تراکنش را در بانک بررسی کنید.',
            {'inline_keyboard':[[button('✅ تأیید',f'wallet:admin:approve:{topup["id"]}','success')],
                                [button('❌ رد',f'wallet:admin:reject:{topup["id"]}','danger')]]},photo=topup['receipt_file_id'])
        if attached:
            await telegram.send_message(user_id,'🧾 رسید شارژ ثبت شد و در انتظار بررسی مدیر است.\nبرای فرستادن عکس جدید، «ارسال رسید» را بزنید.',topup_actions(topup['id']))
    return True
