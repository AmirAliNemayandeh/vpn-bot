"""Bind one photo to exactly one owned order; never guess among open orders."""
from menu import BACK_MENU, button, page_buttons, buyer_order_actions, admin_receipt_caption, review_actions, payment_instructions, payment_actions
from order_names import order_label,order_ref
from html import escape
from buyer import valid_order,valid_page
from admin_notify import notify_admins
from ui_state import leave_input_mode


async def notify_receipt(order,attached,store,telegram,settings):
    if order['status']=='pending_review' and order['admin_notified_at'] is None:
        sent=await notify_admins(f"receipt:{order['id']}:{order['receipt_message_id']}",store,telegram,settings,
            admin_receipt_caption(order),review_actions(order['id']),photo=order['receipt_file_id'])
        if sent:
            await store.mark_admin_notified(order['id'],order['receipt_message_id'])
    if attached:
        await telegram.send_message(order['buyer_id'],f"🧾 رسید خرید <b>{escape(order_label(order))}</b> · <code>{order_ref(order)}</code> ثبت شد.\n\nنتیجهٔ بررسی همین‌جا خبر داده می‌شود. اگر عکس اشتباه بود، «ارسال رسید» را بزنید.",buyer_order_actions(order))


async def receipt_choices(user_id,upload,page,store,telegram):
    orders=await store.awaiting_receipts(user_id,page)
    rows=[[button(f"{order_label(row)} · {order_ref(row)}",f"rcpt:{upload['token']}:{row['id']}")] for row in orders[:5]]
    rows+=page_buttons('rlist:'+upload['token'],page,len(orders)>5)
    rows+=[[button('↩️ سرویس‌های من','mine:0')]]
    text='🧾 <b>این رسید برای کدام خرید است؟</b>\nتا انتخاب نکنید، برای مدیر فرستاده نمی‌شود.' if orders else 'اینجا خریدی منتظر رسید نیست.'
    await telegram.send_message(user_id,text,{'inline_keyboard':rows})


async def process_receipt(message,store,telegram,settings):
    photos,message_id=message.get('photo'),message.get('message_id')
    if not isinstance(photos,list) or not photos or type(message_id) is not int or message_id<=0:
        return
    file_id=photos[-1].get('file_id') if isinstance(photos[-1],dict) else None
    if not isinstance(file_id,str) or not file_id:
        return
    user_id=message['from']['id']
    prior=await store.receipt_order(user_id,message_id)
    if prior:
        await notify_receipt(prior,False,store,telegram,settings)
        return
    upload,fresh=await store.save_receipt_upload(user_id,message_id,file_id)
    # Resume only an already bound target. Replayed photos must never use a newer
    # input mode or infer a newly created order.
    if not fresh and upload['selected_order_id']:
        order,attached=await store.attach_receipt(user_id,message_id,file_id,upload['selected_order_id'])
        if order:
            await notify_receipt(order,attached,store,telegram,settings)
        return
    if not fresh:
        return
    target=await store.get_receipt_input(user_id)
    waiting=await store.awaiting_receipts(user_id)
    if target is None and len(waiting)>1:
        await receipt_choices(user_id,upload,0,store,telegram)
        return
    if target is None and not waiting:
        await telegram.send_message(user_id,'سفارشی منتظر رسید ندارید. اول یک پلن انتخاب کنید؛ بعد از واریز، عکس رسید را بفرستید.',
            {'inline_keyboard':[[button('⚡ خرید اشتراک','menu:plans','primary')]]+BACK_MENU['inline_keyboard']})
        return
    order,attached=await store.attach_receipt(user_id,message_id,file_id,target['order_id'] if target else waiting[0]['id'])
    if order:
        await store.db.prepare('DELETE FROM receipt_inputs WHERE user_id=? AND order_id=?').bind(user_id,order['id']).run()
        await notify_receipt(order,attached,store,telegram,settings)
    else:
        await receipt_choices(user_id,upload,0,store,telegram)


async def receipt_callback(callback,store,telegram,settings):
    parts=callback.data.split(':')
    if parts[0] not in ('receipt','rcpt','rlist'):
        return False
    await telegram.answer_callback(callback.query_id,None,False)
    user_id=callback.user_id
    if len(parts)==3 and parts[:2]==['receipt','for'] and valid_order(parts[2]):
        if not await store.claim_support_input('receipt-select:'+callback.query_id):
            return True
        order=await store.get_order(parts[2])
        if order and order['buyer_id']==user_id and order['status'] in ('awaiting_receipt','pending_review') and not order['cancelled_at']:
            await leave_input_mode(user_id,store,telegram)
            if await store.set_receipt_input(user_id,order['id']):
                await telegram.send_message(user_id,payment_instructions(order,settings.card_number,settings.card_holder)+
                    '\n\n📷 عکس رسید را بفرستید؛ تصویر بعدی فقط برای همین خرید ثبت می‌شود.',payment_actions(order,settings.card_number))
                return True
        await telegram.send_message(user_id,'این خرید متعلق به شما نیست یا دیگر منتظر رسید نیست.',BACK_MENU)
    elif len(parts)==3 and parts[0] in ('rcpt','rlist'):
        upload=await store.get_receipt_upload(parts[1],user_id)
        if upload is None:
            await telegram.send_message(user_id,'رسید در دسترس نیست.',BACK_MENU)
        elif parts[0]=='rlist' and valid_page(parts[2]):
            await receipt_choices(user_id,upload,int(parts[2]),store,telegram)
        elif parts[0]=='rcpt' and valid_order(parts[2]):
            prior=await store.receipt_order(user_id,upload['message_id'])
            if prior:
                await notify_receipt(prior,False,store,telegram,settings)
            else:
                order,attached=await store.attach_receipt(user_id,upload['message_id'],upload['file_id'],parts[2])
                if order:
                    await notify_receipt(order,attached,store,telegram,settings)
                else:
                    await telegram.send_message(user_id,'این خرید در دسترس نیست یا رسید قبلاً ثبت شده؛ خرید درست را انتخاب کنید.',BACK_MENU)
        else:
            await telegram.send_message(user_id,'گزینهٔ رسید نامعتبر است.',BACK_MENU)
    else:
        await telegram.send_message(user_id,'گزینهٔ رسید نامعتبر است.',BACK_MENU)
    return True
