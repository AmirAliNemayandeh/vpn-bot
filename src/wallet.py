"""Private referral and wallet conversations."""
import re
from html import escape
from urllib.parse import quote

from admin_notify import notify_admins
from buyer import valid_page, valid_order
from menu import BACK_MENU, button, copy_button, fa, page_buttons, toman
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


_usernames={}


async def referral_link(user_id,telegram,settings):
    """The customer's own invite link, or None while the bot's username is unknown."""
    username=settings.bot_username or _usernames.get('bot')
    if not username:
        result=await telegram.call('getMe',{})
        info=result.get('result') if isinstance(result,dict) else None
        username=info.get('username') if isinstance(info,dict) else None
    if not isinstance(username,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',username):
        return None
    if not settings.bot_username:
        _usernames['bot']=username
    return f'https://t.me/{username}?start=r{user_id}'


async def show_wallet(user_id,store,telegram):
    await store.insert_user(user_id)
    balance=await store.wallet_balance(user_id)
    open_item=await store.open_topup(user_id)
    rows=[]
    head=f'👛 <b>کیف پول</b>\n\n<blockquote>موجودی: <b>{toman(balance)}</b></blockquote>\n\n'
    if open_item:
        status={'draft':'منتظر تأیید مبلغ','awaiting_receipt':'منتظر عکس رسید','pending_review':'رسید در حال بررسی'}[open_item['status']]
        text=head+f'🕓 شارژ در جریان: <b>{toman(open_item["amount_toman"])}</b>\nوضعیت: {status}'
        if open_item['status']=='draft':
            rows.append([button('✅ تأیید مبلغ',f'wallet:confirm:{open_item["id"]}','success'),
                         button('✏️ تغییر مبلغ',f'wallet:cancel:{open_item["id"]}')])
        elif open_item['status'] in ('awaiting_receipt','pending_review'):
            rows.append([button('ارسال رسید',f'wallet:receipt:{open_item["id"]}','success')])
    else:
        text=head+'با موجودی کیف پول، سرویس بدون فرستادن رسید خریده می‌شود. جایزهٔ دعوت دوستان هم همین‌جا می‌آید.'
        rows.append([button('➕ افزایش موجودی','wallet:add','success')])
    rows += [[button('⚡ خرید اشتراک','menu:plans'),button('🎁 دریافت جایزه','menu:referral')],[button('↩️ منوی اصلی','menu:home')]]
    await telegram.send_message(user_id,text,{'inline_keyboard':rows})


async def show_referrals(user_id,store,telegram,settings,page=0):
    await store.insert_user(user_id)
    link=await referral_link(user_id,telegram,settings)
    if not link:
        await telegram.send_message(user_id,'لینک دعوت الان در دسترس نیست؛ کمی بعد دوباره امتحان کنید.',BACK_MENU)
        return
    total=await store.referral_total(user_id)
    members=await store.referral_stats(user_id,page)
    lines=['🎁 <b>دعوت دوستان (دریافت جایزه)</b>\n',
           '<b>۲۰٪</b> از هر خرید و تمدید دوستانتان به کیف پول شما می‌آید؛ خودکار و بعد از تحویل سرویس.\n',
           f'<blockquote>👥 دوستان دعوت‌شده: <b>{fa(total["members"])} نفر</b>\n'
           f'💰 جایزهٔ دریافت‌شده: <b>{toman(total["earned_toman"])}</b></blockquote>\n',
           f'🔗 <b>لینک اختصاصی شما</b> (با لمس کپی می‌شود)\n<code>{escape(link)}</code>']
    if members:
        lines.append('\n<b>دوستان شما</b>'+(f' · صفحهٔ {fa(page+1)}' if page else ''))
        lines+=[f'<code>{r["telegram_user_id"]}</code>  {toman(r["earned_toman"])}' for r in members[:10]]
    share=f'https://t.me/share/url?url={quote(link,safe="")}&text={quote("با این لینک وارد بات AF VPN شو:")}'
    rows=[[{'text':'📨 فرستادن برای دوستان','url':share,'style':'primary'}],
          [copy_button('📋 کپی لینک',link),button('👛 کیف پول','menu:wallet')]]
    rows+=page_buttons('ref',page,len(members)>10)
    rows.append([button('↩️ منوی اصلی','menu:home')])
    await telegram.send_message(user_id,'\n'.join(lines),{'inline_keyboard':rows})


def topup_actions(topup_id):
    return {'inline_keyboard':[[button('ارسال رسید',f'wallet:receipt:{topup_id}','success')],
                               [button('↩️ کیف پول','menu:wallet')]]}


def topup_card_actions(topup,settings):
    """While the card is on screen, the next photo is already the receipt; copying comes first."""
    return {'inline_keyboard':[[copy_button('📋 کپی کارت',settings.card_number),
                                copy_button('📋 کپی مبلغ',str(topup['amount_toman']))],
                               [button('↩️ کیف پول','menu:wallet')]]}


def topup_card_text(topup,settings):
    return (f'💳 <b>شارژ کیف پول</b>\n\n<blockquote>💰 مبلغ: <b>{toman(topup["amount_toman"])}</b>\n'
            f'🏦 شماره کارت:\n<code>{escape(settings.card_number)}</code>\n'
            f'👤 به نام: <b>{escape(settings.card_holder)}</b></blockquote>\n\n'
            '<b>۱.</b> همین مبلغ را واریز کنید.\n'
            '<b>۲.</b> 📷 عکس رسید را بفرستید.\n'
            '<b>۳.</b> بعد از تأیید مدیر، موجودی اضافه می‌شود.')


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
        await telegram.send_message(user_id,'➕ <b>افزایش موجودی</b>\n\nمبلغ را به تومان و فقط با عدد بفرستید. مثلاً <code>200000</code>',BACK_MENU)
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
            await telegram.send_message(user_id,topup_card_text(topup,settings),topup_card_actions(topup,settings))
        else:
            await telegram.send_message(user_id,'این درخواست شارژ در دسترس نیست.',BACK_MENU)
        return True
    if len(parts)==3 and parts[1]=='cancel' and valid_order(parts[2]):
        cancelled=await store.cancel_topup_draft(parts[2],user_id)
        if cancelled:
            await telegram.send_message(user_id,'مبلغ قبلی لغو شد؛ می‌توانید مبلغ تازه وارد کنید.',
                                        {'inline_keyboard':[[button('➕ مبلغ جدید','wallet:add','success')],[button('↩️ کیف پول','menu:wallet')]]})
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
            lines=[f'🧾 <b>شارژهای منتظر بررسی · صفحهٔ {fa(page+1)}</b>']
            rows=[]
            for item in items[:10]:
                lines.append(f'<code>{item["id"][:8]}</code> · کاربر <code>{item["user_id"]}</code> · {toman(item["amount_toman"])}')
                rows.append([button(f'رسید {item["id"][:8]}',f'wallet:admin:view:{item["id"]}')])
            if not items:
                lines.append('موردی وجود ندارد.')
            rows+=page_buttons('wallet:admin:list',page,len(items)>10)
            rows.append([button('↩️ مدیریت','adm:home')])
            await telegram.send_message(user_id,'\n'.join(lines),{'inline_keyboard':rows})
            return True
        if len(parts)==4 and valid_order(parts[3]) and parts[2] in ('view','approve','confirm','reject','back'):
            topup=await store.get_topup(parts[3])
            if not topup or topup['status']!='pending_review':
                await telegram.send_message(user_id,'این شارژ دیگر منتظر بررسی نیست.',BACK_MENU)
                return True
            if parts[2] in ('view','back'):
                await telegram.send_photo(user_id,topup['receipt_file_id'],
                    f'🧾 شارژ کیف پول\nکاربر: <code>{topup["user_id"]}</code>\nمبلغ: {toman(topup["amount_toman"])}\n'
                    'پیش از تأیید، واریز را در بانک بررسی کنید.',
                    {'inline_keyboard':[[button('✅ تأیید',f'wallet:admin:approve:{topup["id"]}','success')],
                                        [button('❌ رد',f'wallet:admin:reject:{topup["id"]}','danger')]]})
                return True
            if parts[2]=='approve':
                await store.prompt_topup_approval(topup['id'])
                await telegram.send_message(user_id,
                    f'آیا واریز واقعی {toman(topup["amount_toman"])} برای کاربر <code>{topup["user_id"]}</code> را در بانک دیده‌اید؟',
                    {'inline_keyboard':[[button('✅ واریز را در بانک دیدم',f'wallet:admin:confirm:{topup["id"]}','success')],
                                        [button('↩️ برگشت',f'wallet:admin:back:{topup["id"]}')]]})
                return True
            decision='approved' if parts[2]=='confirm' else 'rejected'
            topup,changed=await store.review_topup(topup['id'],user_id,decision)
            if changed:
                if decision=='approved':
                    await telegram.send_message(topup['user_id'],
                        f'✅ شارژ <b>{toman(topup["amount_toman"])}</b> به کیف پول شما اضافه شد.',
                        {'inline_keyboard':[[button('⚡ خرید اشتراک','menu:plans','primary'),button('👛 کیف پول','menu:wallet')]]})
                else:
                    await telegram.send_message(topup['user_id'],'❌ <b>رسید شارژ کیف پول رد شد</b>\nاگر واریز کرده‌اید، به پشتیبانی پیام دهید.',
                        {'inline_keyboard':[[button('🎧 پشتیبانی','menu:support','primary')],[button('↩️ منوی اصلی','menu:home')]]})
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
        await telegram.send_message(user_id,'این مبلغ خوانده نشد. فقط عدد و به تومان بفرستید؛ مثلاً <code>200000</code>',BACK_MENU)
        return True
    topup=await store.save_topup_amount(user_id,message_id,amount)
    if topup:
        await telegram.send_message(user_id,f'مبلغ شارژ: <b>{toman(amount)}</b>\nاگر درست است تأیید کنید تا شماره کارت را ببینید.',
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
            f'🧾 <b>رسید شارژ کیف پول</b>\nکاربر: <code>{user_id}</code>\nمبلغ: <b>{toman(topup["amount_toman"])}</b>\n'
            'تصویر رسید به‌تنهایی اثبات واریز نیست؛ تراکنش را در بانک بررسی کنید.',
            {'inline_keyboard':[[button('✅ تأیید',f'wallet:admin:approve:{topup["id"]}','success')],
                                [button('❌ رد',f'wallet:admin:reject:{topup["id"]}','danger')]]},photo=topup['receipt_file_id'])
        if attached:
            await telegram.send_message(user_id,'🧾 <b>رسید شارژ ثبت شد</b>\nنتیجهٔ بررسی همین‌جا خبر داده می‌شود. اگر عکس اشتباه بود، «ارسال رسید» را بزنید.',topup_actions(topup['id']))
    return True
