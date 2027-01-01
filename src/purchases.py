"""Name-before-purchase input, with source-bound, idempotent creation."""
from html import escape
import discounts
import reseller
from menu import button, BACK_PLANS, buyer_order_actions, payment_instructions, payment_actions, toman
from order_names import clean_name, clean_panel_name
from ui_state import leave_input_mode
from chat_ui import render,render_callback


def name_actions(draft_id):
    return {'inline_keyboard':[[button('✖️ انصراف از خرید',f'purchase:cancel:{draft_id}')]]}


async def purchase_callback(callback,store,telegram,settings):
    data=callback.data
    if data.startswith('purchase:cancel:'):
        await telegram.answer_callback(callback.query_id,None,False)
        removed=await store.clear_purchase_input(callback.user_id,data[16:])
        await render_callback(callback,'خرید لغو شد و چیزی ثبت نشد. هر وقت خواستید دوباره انتخاب کنید.' if removed else
            'این مرحله قبلاً تمام شده است.',BACK_PLANS,telegram)
        return True
    if data.startswith('buy:ok:'):
        await telegram.answer_callback(callback.query_id,None,False)
        draft=await store.purchase_draft(data[7:],callback.user_id)
        if draft is None:
            await render_callback(callback,'این خرید دیگر معتبر نیست؛ دوباره پلن را انتخاب کنید.',BACK_PLANS,telegram)
        else:
            await place(draft,store,telegram,settings)
        return True
    if data.startswith(('nm:','pay:')):
        await telegram.answer_callback(callback.query_id,None,False)
        action,order_id=data.split(':',1)
        order=await store.get_order(order_id)
        if not order or order['buyer_id']!=callback.user_id or order['status']!='awaiting_receipt' or order.get('cancelled_at'):
            await render_callback(callback,'این سفارش دیگر منتظر پرداخت نیست.',BACK_PLANS,telegram)
        elif action=='pay':
            await show_payment(callback.user_id,callback.message_id,order,telegram,settings)
        else:
            await leave_input_mode(callback.user_id,store,telegram)
            await store.set_purchase_input(callback.user_id,order_id)
            await render_callback(callback,'✏️ نام تازه را بفرستید؛ فقط حروف انگلیسی و عدد، حداکثر ۲۸ نویسه.',
                {'inline_keyboard':[[button('↩️ بدون تغییر',f'pay:{order_id}')]]},telegram)
        return True
    if not data.startswith(('order:create:','order:wallet:')):
        return False
    await telegram.answer_callback(callback.query_id,None,False)
    payment_method='wallet' if data.startswith('order:wallet:') else 'card'
    value=data[13:]
    if len(value)>15 or not value.isascii() or not value.isdecimal():
        await render_callback(callback,'پلن نامعتبر است.',BACK_PLANS,telegram)
        return True
    await start_purchase(callback,store,telegram,settings,int(value),payment_method)
    return True


async def start_purchase(callback,store,telegram,settings,plan_id,payment_method,custom_token=None,back='menu:plans'):
    plan=await store.get_plan(plan_id)
    if plan is None or (plan['category']=='custom') != (custom_token is not None):
        await render_callback(callback,'این پلن برای خرید در دسترس نیست.',BACK_PLANS,telegram)
        return
    if payment_method=='wallet':
        prior_draft=await store.db.prepare(
            'SELECT id FROM purchase_drafts WHERE source_callback_id=? AND buyer_id=?'
        ).bind(callback.query_id,callback.user_id).first()
        if not prior_draft:
            balance=await store.wallet_balance(callback.user_id)
            price=await discounts.payable(store,callback.user_id,plan['price_toman'],True)
            if balance<price:
                await render_callback(callback,
                    f"👛 <b>موجودی کافی نیست</b>\n\n<blockquote>قیمت پلن: {toman(price)}\nموجودی شما: {toman(balance)}\n"
                    f"کمبود: <b>{toman(price-balance)}</b></blockquote>",
                    {'inline_keyboard':[[button('➕ افزایش موجودی','menu:wallet','success')],[button('↩️ بازگشت',back)]]},telegram)
                return
    draft,created=await store.new_purchase_draft(callback.user_id,plan_id,callback.query_id,
                                               callback.message_id,payment_method,custom_token)
    if draft is None:
        if custom_token is None:
            await render_callback(callback,'این پلن فعال نیست یا موجودی آماده ندارد؛ سفارش تازه پذیرفته نمی‌شود.',BACK_PLANS,telegram)
        return
    if not created:
        return
    if store.auto_provision and await reseller.percent_of(store,callback.user_id):
        if custom_token is None:  # A reseller names each service after their customer.
            await leave_input_mode(callback.user_id,store,telegram)
            await store.set_purchase_input(callback.user_id,draft['id'])
        await render_callback(callback,'✏️ <b>نام مشتری را بفرستید</b>\n\nفقط حروف انگلیسی و عدد، حداکثر ۲۸ نویسه. '
            'مثلاً <code>reza_home</code>',name_actions(draft['id']),telegram)
        return
    if store.auto_provision:  # The panel needs no name from the customer; they may change it later.
        if custom_token is None:
            await leave_input_mode(callback.user_id,store,telegram)
        if payment_method=='card':
            await place(draft,store,telegram,settings)
        else:
            price=await discounts.payable(store,callback.user_id,plan['price_toman'],True)
            await render_callback(callback,
                f"👛 <b>پرداخت از کیف پول</b>\n\n<blockquote>{escape(str(plan['name']))}\nمبلغ: <b>{toman(price)}</b>\n"
                f"موجودی: {toman(await store.wallet_balance(callback.user_id))}</blockquote>",
                {'inline_keyboard':[[button('✅ بله، بخر',f"buy:ok:{draft['id']}",'success')],[button('↩️ انصراف',back)]]},telegram)
        return
    if custom_token is None:
        await leave_input_mode(callback.user_id,store,telegram)
        await store.set_purchase_input(callback.user_id,draft['id'])
    await render_callback(callback,'✏️ <b>یک نام برای سرویس</b>\n\n'
        'یک نام فارسی یا انگلیسی بفرستید تا سرویس را با آن بشناسید؛ مثلاً «اینترنت خانه».\n\n'
        '<blockquote>۲ تا ۴۰ نویسه، بدون علامت‌های خاص و متفاوت با خریدهای قبلی شما.</blockquote>',
        name_actions(draft['id']),telegram)


async def purchase_message(message,store,telegram,settings):
    user_id,message_id=message['from']['id'],message.get('message_id')
    if type(message_id) is not int or message_id<=0:
        return False
    prior=await store.purchase_submission(user_id,message_id)
    state=await store.get_purchase_input(user_id)
    if prior is None and state is None:
        return False
    text=message.get('text')
    if isinstance(text,str) and text.startswith('/'):
        return False
    if prior is None:
        order=await store.get_order(state['draft_id'])
        if order is not None and order['status']=='awaiting_receipt' and not order.get('cancelled_at') and settings.panel:
            return await rename(user_id,text,order,store,telegram,settings)
    if prior is None:
        if not settings.sales_open:
            await telegram.send_message(user_id,'⏸ فروش موقتاً بسته است.',name_actions(state['draft_id']))
            return True
        try:
            name,key=(clean_panel_name if settings.panel else clean_name)(text)
        except ValueError:
            await telegram.send_message(user_id,'نام را فقط با حروف انگلیسی و عدد بفرستید (حداکثر ۲۸ نویسه).' if settings.panel else
                'نام نامعتبر است؛ ۲ تا ۴۰ نویسه از حروف، عدد، فاصله، زیرخط یا خط تیره بفرستید.',name_actions(state['draft_id']))
            return True
        if await store.db.prepare('SELECT id FROM orders WHERE buyer_id=? AND display_name_key=?').bind(user_id,key).first():
            await telegram.send_message(user_id,'این نام قبلاً در خریدهای شما استفاده شده؛ نام دیگری انتخاب کنید.',name_actions(state['draft_id']))
            return True
        prior=await store.save_purchase_submission(user_id,message_id,state['draft_id'],name,key)
        if prior is None:
            return True
    draft=await store.purchase_draft(prior['draft_id'],user_id)
    if draft is None:
        return True
    existing=await store.get_order(draft['id'])
    # Old naming messages never create a purchase after leaving/replacing that mode.
    if existing is None and (state is None or state['draft_id']!=draft['id']):
        return True
    await store.insert_user(user_id)
    if existing is None:
        unpaid=await store.db.prepare("SELECT COUNT(*) AS n FROM orders WHERE buyer_id=? AND status='awaiting_receipt' AND cancelled_at IS NULL").bind(user_id).first()
        if unpaid['n']>=10:
            await store.clear_purchase_input(user_id,draft['id'])
            await telegram.send_message(user_id,'چند سفارش پرداخت‌نشده دارید. اول از «سرویس‌های من» پرداخت یا لغوشان کنید.',{'inline_keyboard':[[button('💎 سرویس‌های من','menu:mine','primary')]]})
            return True
    order,_=await store.create_order(draft['id'],user_id,draft['plan_id'],draft['source_callback_id'],
        prior['display_name'],prior['name_key'],draft['public_code'],draft['payment_method'])
    if order is None:
        if await store.claim_support_input(f'purchase-failed:{user_id}:{message_id}'):
            await telegram.send_message(user_id,'ثبت خرید انجام نشد؛ موجودی کیف پول یا موجودی پلن را بررسی کنید، یا نام دیگری بفرستید.',name_actions(draft['id']))
        return True
    await store.clear_purchase_input(user_id,draft['id'])
    if order['payment_method']=='wallet':
        from service import fulfill_approved
        await fulfill_approved(order['id'],store,telegram,settings)
        if await store.claim_support_input('purchase-render:'+order['id']):
            await render(user_id,draft['bot_message_id'],
                f"✅ <b>خرید با کیف پول انجام شد</b>\n{toman(order['amount_toman'])} از موجودی شما کم شد.",
                buyer_order_actions(await store.get_order(order['id'])),telegram)
    elif await store.claim_support_input('purchase-render:'+order['id']):
        await render(user_id,draft['bot_message_id'],
            payment_instructions(order,settings.card_number,settings.card_holder),payment_actions(order,settings.card_number),telegram)
    return True


def pay_actions(order,settings):
    markup=payment_actions(order,settings.card_number)
    if settings.panel:
        markup['inline_keyboard'].insert(1,[button('✏️ تغییر نام سرویس',f"nm:{order['id']}")])
    return markup


async def show_payment(user_id,message_id,order,telegram,settings):
    await render(user_id,message_id,payment_instructions(order,settings.card_number,settings.card_holder),
                 pay_actions(order,settings),telegram)


async def rename(user_id,text,order,store,telegram,settings):
    try:
        name,key=clean_panel_name(text)
    except ValueError:
        await telegram.send_message(user_id,'نام را فقط با حروف انگلیسی و عدد بفرستید (حداکثر ۲۸ نویسه).',name_actions(order['id']))
        return True
    changed=await store.db.prepare(
        'UPDATE OR IGNORE orders SET display_name=?,display_name_key=? WHERE id=? AND buyer_id=? '
        'AND NOT EXISTS (SELECT 1 FROM orders WHERE buyer_id=? AND display_name_key=?)'
    ).bind(name,key,order['id'],user_id,user_id,key).run()
    if not changed.meta.changes:
        await telegram.send_message(user_id,'این نام قبلاً استفاده شده؛ نام دیگری بفرستید.',name_actions(order['id']))
        return True
    await store.clear_purchase_input(user_id,order['id'])
    order=await store.get_order(order['id'])
    await telegram.send_message(user_id,payment_instructions(order,settings.card_number,settings.card_holder),
                                pay_actions(order,settings))
    return True


async def place(draft,store,telegram,settings):
    """Create the order of a panel shop, under an automatic name."""
    user_id=draft['buyer_id']
    await store.insert_user(user_id)
    existing=await store.get_order(draft['id'])
    if existing is None:
        unpaid=await store.db.prepare("SELECT COUNT(*) AS n FROM orders WHERE buyer_id=? AND status='awaiting_receipt' AND cancelled_at IS NULL").bind(user_id).first()
        if unpaid['n']>=10:
            await render(user_id,draft['bot_message_id'],'چند سفارش پرداخت‌نشده دارید. اول از «سرویس‌هایم» پرداخت یا لغوشان کنید.',
                {'inline_keyboard':[[button('📦 سرویس‌هایم','menu:mine','primary')]]},telegram)
            return
        name='af-'+draft['id'][:6].lower()
        existing,_=await store.create_order(draft['id'],user_id,draft['plan_id'],draft['source_callback_id'],
            name,name,draft['public_code'],draft['payment_method'])
        if existing is None:
            await render(user_id,draft['bot_message_id'],'ثبت خرید انجام نشد؛ موجودی کیف پول یا پلن را بررسی کنید.',BACK_PLANS,telegram)
            return
    await store.clear_purchase_input(user_id,draft['id'])
    if not await store.claim_support_input('purchase-render:'+existing['id']):
        return
    if existing['payment_method']=='wallet':
        from service import fulfill_approved
        await fulfill_approved(existing['id'],store,telegram,settings)
        await render(user_id,draft['bot_message_id'],
            f"✅ <b>خرید با کیف پول انجام شد</b>\n{toman(existing['amount_toman'])} از موجودی شما کم شد.",
            buyer_order_actions(await store.get_order(existing['id'])),telegram)
    else:
        await show_payment(user_id,draft['bot_message_id'],existing,telegram,settings)
