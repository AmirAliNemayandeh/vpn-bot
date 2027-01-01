"""Step by step connection guides, one source for the bot, the Mini App and the connect page."""
from menu import button, fa
from ratings import ROW

PLATFORMS = {'android': '🤖 اندروید', 'ios': '🍏 آیفون', 'windows': '💻 ویندوز'}
TITLE = '📖 <b>راهنمای خرید و اتصال</b>'
ASK_ALLOW = 'اگر گوشی اجازهٔ ساخت VPN خواست، «{}» را بزنید.'


def _step(title, text, kind=''):
    return {'title': title, 'text': text, 'kind': kind}


def _install(app, store):
    return _step('نصب برنامه', f'برنامهٔ {app} را از {store} نصب کنید.', 'install')


COPY = _step('کپی لینک سرویس', 'لینک اتصال سرویس‌تان را کپی کنید. لینک را کامل و بدون تغییر نگه دارید.', 'copy')

# The first app of each platform is the recommended one.
APPS = {
    'hiddify': {'name': 'Hiddify', 'os': 'android', 'note': 'ساده‌ترین، مناسب شروع',
                'store': 'https://play.google.com/store/apps/details?id=app.hiddify.com', 'steps': [
        _install('Hiddify', 'Google Play'), COPY,
        _step('افزودن پروفایل', 'Hiddify را باز کنید و دکمهٔ «New profile» (علامت مثبت) را بزنید.'),
        _step('وارد کردن لینک', '«Add from clipboard» را انتخاب کنید. نام سرویس روی صفحه ظاهر می‌شود.'),
        _step('اتصال', 'دکمهٔ بزرگ وسط صفحه را بزنید. ' + ASK_ALLOW.format('OK'))]},
    'v2rayng': {'name': 'v2rayNG', 'os': 'android', 'note': 'سبک و پرکاربرد',
                'store': 'https://play.google.com/store/apps/details?id=com.v2ray.ang', 'steps': [
        _install('v2rayNG', 'Google Play'), COPY,
        _step('باز کردن اشتراک‌ها', 'منوی ☰ را باز کنید، «Subscription group setting» را بزنید و بعد علامت + را.'),
        _step('ذخیرهٔ لینک', 'در Remarks بنویسید AF VPN، لینک را در کادر URL جای‌گذاری کنید و تیک ✓ را بزنید.'),
        _step('دریافت سرورها', 'به صفحهٔ اصلی برگردید و از منوی ⋮ گزینهٔ «Update subscription» را بزنید.'),
        _step('اتصال', 'یک سرور را انتخاب کنید و دکمهٔ گرد پایین صفحه را بزنید. ' + ASK_ALLOW.format('OK'))]},
    'streisand': {'name': 'Streisand', 'os': 'ios', 'note': 'ساده و پایدار',
                  'store': 'https://apps.apple.com/app/streisand/id6450534064', 'steps': [
        _install('Streisand', 'App Store'), COPY,
        _step('افزودن لینک', 'Streisand را باز کنید و علامت + بالای صفحه را بزنید.'),
        _step('وارد کردن لینک', '«Add from Clipboard» را بزنید. اگر آیفون پرسید، «Allow Paste» را انتخاب کنید.'),
        _step('اتصال', 'یک سرور را انتخاب کنید و دکمهٔ اتصال را بزنید. ' + ASK_ALLOW.format('Allow'))]},
    'v2box': {'name': 'V2Box', 'os': 'ios', 'note': 'جایگزین مطمئن',
              'store': 'https://apps.apple.com/app/v2box-v2ray-client/id6446814690', 'steps': [
        _install('V2Box', 'App Store'), COPY,
        _step('بخش کانفیگ‌ها', 'V2Box را باز کنید، از پایین صفحه «Configs» و بعد علامت + را بزنید.'),
        _step('ذخیرهٔ لینک', '«Add Subscription» را انتخاب کنید، نام را AF VPN بگذارید، لینک را در URL جای‌گذاری و تأیید کنید.'),
        _step('اتصال', 'یک سرور را انتخاب کنید و از بخش Home دکمهٔ اتصال را بزنید. ' + ASK_ALLOW.format('Allow'))]},
    'hiddifywin': {'name': 'Hiddify', 'os': 'windows', 'note': 'ساده‌ترین، مناسب شروع',
                   'store': 'https://github.com/hiddify/hiddify-app/releases/latest', 'steps': [
        _step('نصب برنامه', 'از صفحهٔ دانلود، فایل نصب ویندوز (Windows Setup) را بگیرید و نصب کنید.', 'install'), COPY,
        _step('افزودن پروفایل', 'Hiddify را باز کنید و دکمهٔ «New profile» (علامت مثبت) را بزنید.'),
        _step('وارد کردن لینک', '«Add from clipboard» را انتخاب کنید.'),
        _step('اتصال', 'دکمهٔ بزرگ وسط پنجره را بزنید و اگر ویندوز اجازه خواست، تأیید کنید.')]},
    'v2rayn': {'name': 'v2rayN', 'os': 'windows', 'note': 'برای کاربران حرفه‌ای‌تر',
               'store': 'https://github.com/2dust/v2rayN/releases/latest', 'steps': [
        _step('دانلود برنامه', 'از صفحهٔ دانلود، فایل zip ویندوز را بگیرید، از حالت فشرده خارج کنید و v2rayN را اجرا کنید.', 'install'), COPY,
        _step('افزودن اشتراک', 'از منوی بالا «Subscription Group» و بعد تنظیمات گروه اشتراک را باز کنید و «Add» را بزنید.'),
        _step('ذخیرهٔ لینک', 'در Remarks بنویسید AF VPN، لینک را در کادر Url جای‌گذاری کنید و تأیید بزنید.'),
        _step('دریافت سرورها', 'از منوی «Subscription Group» گزینهٔ «Update subscription» را بزنید.'),
        _step('اتصال', 'روی یک سرور کلیک کنید و Enter بزنید؛ سپس پایین پنجره «Set system proxy» را انتخاب کنید.')]},
}

FIXES = [
    'تاریخ و ساعت گوشی روی «خودکار» باشد.',
    'در برنامه، اشتراک را به‌روزرسانی (Update) کنید.',
    'سرور دیگری از فهرست را امتحان کنید.',
    'VPNهای دیگر را خاموش کنید و برنامه را یک بار ببندید و باز کنید.',
    'اینترنت را بین وای‌فای و دیتای موبایل عوض کنید.',
    'در «سرویس‌های من» ببینید حجم یا زمان تمام نشده باشد.',
]

BUYING = ('🛒 <b>روش خرید</b>\n\n<blockquote>۱. پلن را انتخاب کنید و یک نام بفرستید.\n'
          '۲. مبلغ را به کارت واریز کنید.\n۳. عکس رسید را همین‌جا بفرستید.\n'
          '۴. بعد از تأیید مدیر، لینک اتصال می‌رسد.</blockquote>\n\n'
          '• زمان سرویس از اولین اتصال حساب می‌شود.\n'
          '• تمدید و دریافت دوبارهٔ لینک در «سرویس‌های من» است.\n'
          '• لغو سفارش فقط پیش از فرستادن رسید ممکن است.')

BACK = [button('↩️ راهنما', 'gd:home')]


def home_screen():
    return (TITLE + '\n\nگوشی شما کدام است؟ آموزش را قدم‌به‌قدم جلو می‌رویم.',
            {'inline_keyboard': [[button(title, f'gd:os:{key}') for key, title in PLATFORMS.items()],
                                 [button('🔧 وصل نمی‌شوم', 'gd:fix'), button('🛒 روش خرید', 'gd:buy')],
                                 [button('↩️ منوی اصلی', 'menu:home')]]})


def platform_screen(os_key):
    apps = [(key, app) for key, app in APPS.items() if app['os'] == os_key]
    lines = [f'• <b>{app["name"]}</b>: {app["note"]}' + (' ⭐️ پیشنهادی' if i == 0 else '')
             for i, (_, app) in enumerate(apps)]
    return (f'{PLATFORMS[os_key]}\n\nیک برنامه را انتخاب کنید:\n' + '\n'.join(lines),
            {'inline_keyboard': [[button(('⭐️ ' if i == 0 else '') + app['name'], f'gd:s:{key}:0')]
                                 for i, (key, app) in enumerate(apps)] + [BACK]})


async def step_screen(key, index, user_id, store):
    app = APPS[key]
    steps, step = app['steps'], app['steps'][index]
    bar = '▰' * (index + 1) + '▱' * (len(steps) - index - 1)
    text = (f'📲 <b>{app["name"]}</b> · گام {fa(index + 1)} از {fa(len(steps))}\n{bar}\n\n'
            f'<b>{step["title"]}</b>\n<blockquote>{step["text"]}</blockquote>')
    rows = []
    if step['kind'] == 'install':
        rows.append([{'text': f'⬇️ دانلود {app["name"]}', 'url': app['store']}])
    if step['kind'] == 'copy':
        mine = (await store.db.prepare("SELECT id FROM orders WHERE buyer_id=? AND status='delivered' LIMIT 2"
                                       ).bind(user_id).run()).results
        rows.append([button('🔗 لینک سرویس من', f'cfg:{mine[0]["id"]}' if len(mine) == 1 else 'menu:mine', 'success')])
    if index == len(steps) - 1:
        rows.append([button('✅ وصل شدم', 'gd:ok', 'success'), button('❌ وصل نشد', 'gd:fix')])
    nav = []
    if index:
        nav.append(button('▶️ قبلی', f'gd:s:{key}:{index - 1}'))
    if index < len(steps) - 1:
        nav.append(button('بعدی ◀️', f'gd:s:{key}:{index + 1}', 'primary'))
    rows.append(nav)
    rows.append([button('↩️ برنامه‌ها', f'gd:os:{app["os"]}')])
    return text, {'inline_keyboard': rows}


async def guide_callback(callback, store, telegram):
    if not callback.data.startswith('gd:'):
        return False
    await telegram.answer_callback(callback.query_id, None, False)
    parts = callback.data.split(':')[1:]
    screen = home_screen()
    if parts == ['buy']:
        screen = BUYING, {'inline_keyboard': [[button('⚡ دیدن پلن‌ها', 'menu:plans', 'success')], BACK]}
    elif parts == ['ok']:
        screen = ('🎉 <b>عالی، وصل شدید!</b>\n\nاگر روزی سرورها کار نکردند، اول در برنامه اشتراک را به‌روزرسانی کنید.'
                  '\n\nاز اتصال راضی هستید؟',
                  {'inline_keyboard': [ROW, [button('💎 سرویس‌های من', 'menu:mine'), button('↩️ منوی اصلی', 'menu:home')]]})
    elif parts == ['fix']:
        screen = ('🔧 <b>وصل نمی‌شوید؟ این‌ها را به ترتیب امتحان کنید</b>\n\n<blockquote>'
                  + '\n'.join(f'{fa(i)}. {tip}' for i, tip in enumerate(FIXES, 1)) + '</blockquote>\n\nهنوز درست نشد؟ کنارتان هستیم.',
                  {'inline_keyboard': [[button('🎧 پیام به پشتیبانی', 'menu:support', 'primary')], BACK]})
    elif len(parts) == 2 and parts[0] == 'os' and parts[1] in PLATFORMS:
        screen = platform_screen(parts[1])
    elif len(parts) == 3 and parts[0] == 's' and parts[1] in APPS and parts[2] in map(str, range(len(APPS[parts[1]]['steps']))):
        screen = await step_screen(parts[1], int(parts[2]), callback.user_id, store)
    await telegram.send_message(callback.user_id, *screen)
    return True
