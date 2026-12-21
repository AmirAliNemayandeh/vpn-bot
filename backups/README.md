# نسخهٔ پشتیبان کامل vpn-bot

فایل `vpn-bot-full.tar.gpg` یک نسخهٔ رمزگذاری‌شده از پوشهٔ کاری پروژه است. کد، مستندات، تنظیمات محلی، پایگاه‌های دادهٔ بازیابی و فایل‌های تولیدشده در بسته قرار دارند. تاریخچهٔ Git در خود مخزن در دسترس است.

## بازیابی

در یک پوشهٔ خصوصی و خالی، با GnuPG و tar دستورهای زیر را اجرا کنید. در دستور اول، مسیر فایل دانلودشده را وارد کنید. GnuPG گذرواژه را درخواست می‌کند.

```powershell
gpg --output vpn-bot-full.tar --decrypt "PATH_TO_DOWNLOADED/vpn-bot-full.tar.gpg"
tar -xf vpn-bot-full.tar
Remove-Item -LiteralPath vpn-bot-full.tar
```

گذرواژه در رایانهٔ سازندهٔ بسته، در مسیر `%LOCALAPPDATA%\vpn-bot-backup\vpn-bot-full-passphrase.txt` ذخیره شده است. برای بازیابی در دستگاه دیگر، گذرواژه باید جداگانه در دسترس باشد. فایل `.private/inventory-key.dpapi` به حساب ویندوزی که آن را ایجاد کرده وابسته است. برای اجرای پروژه روی دستگاه دیگر، وابستگی‌ها را طبق README اصلی نصب کنید.
