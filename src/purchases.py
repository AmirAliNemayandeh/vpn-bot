"""Name-before-purchase input, with source-bound, idempotent creation."""
from html import escape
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
    if not data.startswith(('order:create:','order:wallet:')):
        return False
    await telegram.answer_callback(callback.query_id,None,False)
    payment_method='wallet' if data.startswith('order:wallet:') else 'card'
    value=data[13:]
    if len(value)>15 or not value.isascii() or not value.isdecimal():
        await render_callback(callback,'پلن نامعتبر است.',BACK_PLANS,telegram)
        return True
    await start_purchase(callback,store,telegram,int(value),payment_method)
    return True


async def start_purchase(callback,store,telegram,plan_id,payment_method,custom_token=None,back='menu:plans'):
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
            if balance<plan['price_toman']:
                await render_callback(callback,
                    f"👛 <b>موجودی کافی نیست</b>\n\n<blockquote>قیمت پلن: {toman(plan['price_toman'])}\nموجودی شما: {toman(balance)}\n"
                    f"کمبود: <b>{toman(plan['price_toman']-balance)}</b></blockquote>",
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
    if custom_token is None:
        await leave_input_mode(callback.user_id,store,telegram)
        await store.set_purchase_input(callback.user_id,draft['id'])
    if store.auto_provision:
        await render_callback(callback,'✏️ <b>یک نام برای سرویس</b>\n\n'
            'یک نام انگلیسی بفرستید تا سرویس را با آن بشناسید. مثلاً <code>ali_home</code>\n\n'
            '<blockquote>فقط حروف انگلیسی و عدد، حداکثر ۲۸ نویسه. اگر نام تکراری باشد چند نویسه به آن اضافه می‌شود.</blockquote>',
            name_actions(draft['id']),telegram)
        return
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
