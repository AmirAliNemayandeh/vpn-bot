# بالا نگه‌داشتن ۲۴ ساعته

بات، مینی‌اپ، هشدارها و بکاپ روزانه همه با یک دستور اجرا می‌شوند: `python -m scripts.server`

## روی سرور (پیشنهادی)
1. یک سرور کوچک خارج از ایران (۱ هسته و ۱ گیگ رم کافی است) با Docker.
2. پوشهٔ پروژه را روی سرور بگذارید و کنار آن فایل `bot.env` بسازید (همان متغیرهای `.dev.vars`، بدون گیومه).
3. `docker build -t vpnbot .`
4. `docker run -d --name vpnbot --restart always --env-file bot.env -p 127.0.0.1:8080:8080 -v vpnbot-data:/data vpnbot`
5. برای مینی‌اپ یک دامنه با HTTPS جلوی پورت 8080 بگذارید (مثلاً Caddy: `reverse_proxy 127.0.0.1:8080`)
   و `MINIAPP_URL=https://دامنه/app` را در `bot.env` بنویسید و کانتینر را دوباره بسازید.

## نکته‌ها
- `INVENTORY_MASTER_KEY` را یک مقدار تصادفی واقعی بگذارید و جای امن نگه دارید:
  `python -c "import secrets,base64;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"`
  اگر عوض شود، لینک‌های ذخیره‌شده دیگر باز نمی‌شوند.
- بات را هم‌زمان در دو جا اجرا نکنید.
- بکاپ دیتابیس هر روز در چت مالک (`ADMIN_ID`) فرستاده می‌شود.

## رایگان با Cloudflare Workers
1. یک بار، بستهٔ Worker را کنار پروژه نصب کنید (`pywrangler` در مسیر دارای فاصله کار نمی‌کند):
   `uv pip install --target python_modules --python .venv/Scripts/python.exe "workers-runtime-sdk==1.9.7"`
2. `npx wrangler d1 create <نام>` و گذاشتن `database_id` در `wrangler.toml`
3. `npx wrangler d1 migrations apply DB --remote`
4. ثبت تنظیمات مخفی با `npx wrangler secret bulk`، سپس `npx wrangler deploy`
5. تنظیم وب‌هوک روی `/webhook` با `WEBHOOK_SECRET` (اول بات لپ‌تاپ را خاموش کنید).

آزمایش محلی با تلگرام و پنل ساختگی: همهٔ دکمه‌ها بدون خطا جواب دادند.
سقف ۱۰ میلی‌ثانیه پردازشِ پلن رایگان فقط روی خود Cloudflare معلوم می‌شود.
بکاپ روزانه در چت فقط در حالت سرور است.

## Owner panel and support in the Mini App

- Owners (`ADMIN_ID`, `ADMIN_IDS`) get a «مدیریت» tab: receipts, plans, settings (card number, sales, trial, notice), money and tickets. Changes need the app to have been opened within the last 6 hours.
- Settings changed there live in `app_settings` and override the Worker secrets.
- Customers chat with support from the «پشتیبانی» tab or by writing to the bot.
- A photo that was sent before raises a warning to the owners; still verify every transfer in the bank.
