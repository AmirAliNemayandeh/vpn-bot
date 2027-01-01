"""A typed sentence nobody asked for still leads somewhere useful."""
from menu import button

# Checked in this order: trouble first, so «تمدید کردم ولی وصل نمیشه» opens the fix.
INTENTS = (
    (('وصل نم', 'وصل نش', 'کار نم', 'قطع', 'فیلتر', 'کنده', 'کند شد'), 'connect'),
    (('تمدید',), 'renew'),
    (('کیف پول', 'موجودی', 'شارژ'), 'wallet'),
    (('تست', 'امتحان'), 'trial'),
    (('قیمت', 'خرید', 'بخرم', 'پلن', 'تعرفه', 'چنده', 'چند تومن'), 'buy'),
)


def match(text):
    text = text.replace('ي', 'ی').replace('ك', 'ک').replace('\u200c', ' ')
    return next((intent for words, intent in INTENTS if any(word in text for word in words)), None)


ANSWERS = {
    'connect': ('بیا با هم درستش کنیم 👇\nگوشی یا سیستم شما کدام است؟',
                [[button('🍎 آیفون', 'gd:os:ios'), button('🤖 اندروید', 'gd:os:android'),
                  button('🪟 ویندوز', 'gd:os:windows')], [button('🎧 پیام به پشتیبانی', 'sup:new')]]),
    'renew': ('سرویسی را که می‌خواهید تمدید کنید انتخاب کنید 👇', [[button('📦 سرویس‌هایم', 'menu:mine', 'primary')]]),
    'wallet': ('برای دیدن موجودی و شارژ 👇', [[button('👛 کیف پول', 'menu:wallet', 'primary')]]),
    'trial': ('اکانت تست رایگان، برای هر نفر یک بار 👇', [[button('🎁 گرفتن اکانت تست', 'trial:get', 'success')]]),
    'buy': ('پلن‌ها و قیمت‌ها اینجاست 👇', [[button('🛒 دیدن پلن‌ها', 'menu:plans', 'primary')]]),
}


async def answer(user_id, text, telegram, trial):
    intent = match(text)
    if intent is None or (intent == 'trial' and not trial):
        return False
    reply, rows = ANSWERS[intent]
    await telegram.send_message(user_id, reply, {'inline_keyboard': rows + [[button('↩️ منوی اصلی', 'menu:home')]]})
    return True
