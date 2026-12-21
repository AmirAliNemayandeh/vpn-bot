# vpn-bot

Telegram bot written in Python for Cloudflare Python Workers. It supports
`GET /health`, `/start`, `/myid`, and a Persian inline menu in private chats.
All actions use Persian inline buttons inside chat messages. The old keyboard
below the composer is removed; Telegram's Menu lists only `/start`. Configured
numeric admins have an inline admin entry with private management tools.
Customers can name and place multiple card-to-card orders, receive the exact amount and card
details, and upload a receipt photo, with an explicit button to send a replacement
before review. An authorized numeric Telegram admin
reviews the receipt against actual bank transactions, then may approve or
reject it. After final approval, the bot reserves one pre-made link for that
plan and sends it to the buyer. It never provisions a 3x-ui client. The
admin-only `/deliver` command remains available for legacy/manual rescue.
A separate 3x-ui API module is only for a read-only connection probe and
mock-tested trial-client operations; no order or delivery path calls it.

The buyer menu also includes a referral link and wallet. A newly joined user
can be attributed to one inviter through Telegram's `/start` deep link. The
inviter receives 20% of each referred buyer's delivered purchase in the wallet.
Wallet deposits use a buyer-entered amount, card transfer, receipt, and an
admin's bank-verified approval. A buyer can pay for a plan from wallet balance.
Delivered subscriptions appear first as a list of names. Owners can reopen
the original encrypted inventory link and request a card-to-card renewal.
Renewal receipts carry the buyer ID and chosen configuration name to admins.
After verifying the transfer, an admin extends that same client manually in
the panel and then confirms completion in the bot. The bot does not change
panel quotas or expiry on its own. Live remaining traffic, time, and last
connection stay unavailable until the panel has a secure API connection and
each delivered configuration can be matched to a panel client.

## Requirements

- Python 3.13 or newer, Node.js, and [uv](https://docs.astral.sh/uv/getting-started/installation/).
- A Cloudflare account with Workers and D1 access.
- A Telegram bot token from BotFather. Enter it only in the hidden CLI prompt.
  Rotate a token if it has been exposed in chat or logs.

On Windows, install uv with the official PowerShell installer if needed:

```powershell
powershell -ExecutionPolicy Bypass -NoProfile -Command "irm https://astral.sh/uv/install.ps1 | iex"
```

## Local development

From this directory:

```powershell
uv sync
uv run pytest -q
uv run pywrangler dev --port 8787
```

The Worker needs local D1 tables for a successful `/health` check; webhook
handling also requires the configured secrets. For local smoke tests, copy `.dev.vars.example` to `.dev.vars` and replace
the placeholders with **dummy** values; `.dev.vars` is ignored by Git. The
webhook secret must use 32–256 letters, digits, `_`, or `-`. No real Telegram
token is needed for the local health and rejected-webhook tests. Initialize
local D1 with:

```powershell
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0001_users.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0002_plans.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0003_orders.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0004_approval_prompt.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0005_inventory.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0006_buyer_orders.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0007_support.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0008_admin_alerts.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0009_order_audit.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0010_menu_setup.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0011_admin_notifications.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0012_order_inputs.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0013_multiple_open_orders.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0014_referrals_wallet.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0015_renewals.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0016_receipt_history.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0017_subscription_catalog.sql
uv run pywrangler d1 execute telegram-vpn-bot-python --local --file=migrations/0018_retire_three_month_plans.sql
```

Then `GET http://127.0.0.1:8787/health` should return `{"status":"ok"}`.
`POST /webhook` requires the `X-Telegram-Bot-Api-Secret-Token` header. A missing
or incorrect value returns `403` before the request body is read.

## Run the bot outside Cloudflare Workers

The standby runs the existing Telegram handlers on a Windows or Linux host via
long polling. It needs outgoing HTTPS access to Telegram and Python with the
project's development dependencies. It does not expose a public endpoint.

```powershell
uv run python -m scripts.run_standby --take-over
```

The setup prompts hide credentials. On the original Windows account it reads
the inventory key from the existing DPAPI recovery copy. Other hosts accept
the same configuration through `TELEGRAM_BOT_TOKEN`, `ADMIN_ID`,
`ADMIN_IDS` (optional), `CARD_NUMBER`, `CARD_HOLDER` and
`INVENTORY_MASTER_KEY` in the host's secret configuration.

For the original webhook, the first run uses the installed, authorized
Wrangler client to export D1 into a private, persistent SQLite file. Before
removing the webhook, setup verifies the bot identity, catalog, database
integrity and the inventory key. Telegram keeps pending updates when the
webhook is removed. Start only one standby process for the bot.

For a new bot without a webhook, `uv run python -m scripts.run_standby --catalog-only`
starts just the price menus, including custom quotes. It prompts for the bot
token and does not accept or process purchases.

Keep the window and computer running while the standby is serving Telegram.
After the switch, the SQLite database contains any new orders, receipts and
wallet transactions. Stop the standby and reconcile its database with D1 before
switching back to the Worker. For a newly registered bot with no original
webhook, `--fresh-if-unregistered` creates a separate catalog database and
leaves the previous account records in D1.

## Cloudflare setup and deployment

The `wrangler.toml` file uses `python_workers` and a supported compatibility
date. The Worker name is `telegram-vpn-bot-python`; its URL is assigned by
Cloudflare on deployment.

1. Sign in if needed:

   ```powershell
   uv run pywrangler login --device
   uv run pywrangler whoami
   ```

   Open the verification URL printed by the first command, enter its temporary
   code, and approve the request in your Cloudflare account. If the code
   expires, rerun the login command for a new one.

2. This checkout already has a D1 database and `DB` binding configured in
   `wrangler.toml`. On a different Cloudflare account, create a database and
   replace `database_id` with the ID returned by Cloudflare:

   ```powershell
   uv run pywrangler d1 create telegram-vpn-bot-python
   ```

3. Apply the schema remotely:

   ```powershell
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0001_users.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0002_plans.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0003_orders.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0004_approval_prompt.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0005_inventory.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0006_buyer_orders.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0007_support.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0008_admin_alerts.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0009_order_audit.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0010_menu_setup.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0011_admin_notifications.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0012_order_inputs.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0013_multiple_open_orders.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0014_referrals_wallet.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0015_renewals.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0016_receipt_history.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0017_subscription_catalog.sql
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --file=migrations/0018_retire_three_month_plans.sql
   uv run pywrangler deploy
   ```

   For a fresh installation, apply these migrations once, in order, before the
   first deployment. On this existing live installation,
   `0001`–`0013` were applied on the existing live installation; do not rerun them.
   Apply any unapplied files from `0014` through `0018` once, in order, before deploying this Worker.
   The commands above describe a fresh installation. When upgrading an older
   installation that has only `0001`–`0005`, apply only new files.
   A legacy upgrade crossing `0009` must use the historical staged deployment
   sequence to avoid changing old conditional-write results while a previous
   Worker still runs. `0009` captures a safe current-state snapshot and
   activates decision audit triggers. Do not roll back to
   a Worker using `meta.changes == 1` while these triggers are active.
   `0005_inventory.sql` adds
   inventory and fulfillment state without deleting existing users or orders.
   Orders approved before this migration are marked `legacy_manual` and are
   not sent a newly added stock link automatically.

   An installation upgrading from `0011` needs only `0012`, deployment of the new
   Worker, then `0013`; see [the named-purchase release](docs/orders-enhancement-release.md).

4. Run local tests, then configure payment settings through the hidden prompt.
   Use the
   **numeric** Telegram ID from `/myid` for `ADMIN_ID`; a username is not
   accepted. `CARD_NUMBER` and `CARD_HOLDER` are Cloudflare Secrets and are
   never committed or embedded in Worker source.
   `BOT_USERNAME` is optional for referral links; without it, the bot reads
   its username from Telegram's `getMe` endpoint.

   ```powershell
   uv run python scripts/setup_payment.py
   ```

   Configure the bot Secrets and the Telegram webhook next. The command
   prompts for the BotFather token and `WEBHOOK_SECRET` without echo, checks
   the bot identity, stores both as Cloudflare Secrets, deploys the Worker,
   checks `/health`, calls `setWebhook`, and verifies `getWebhookInfo`.

   ```powershell
   uv run python scripts/setup_live.py --worker-url https://YOUR-WORKER-URL.workers.dev
   ```

   Never put real Secret values into command arguments, `.dev.vars`, source code,
   commits, screenshots, or chat. The script writes a sanitized local
   `setup-report.json` with no secret values; the file is ignored by Git.
   If Cloudflare Secrets are already stored and only webhook registration
   needs repeating, use the same command with `--webhook-only`.

5. Generate the inventory encryption key once, then deploy:

   ```powershell
   uv run python scripts/setup_inventory_key.py
   uv run pywrangler deploy
   ```

   The script uploads a random `INVENTORY_MASTER_KEY` as a Cloudflare Secret
   without printing it. On Windows, it keeps a DPAPI-encrypted recovery copy
   in the Git-ignored `.private` directory, bound to the current Windows user.
   Preserve this backup securely. Losing or rotating the key makes existing
   stock links in D1 unreadable. Do not run setup on another machine to
   replace an existing key.

6. Send `/start` and `/myid` directly to the bot in Telegram. `/start` shows
   the menu. Select a plan, tap "ثبت سفارش کارت‌به‌کارت", send a name for that
   purchase, then use "ارسال رسید" before sending its receipt photo.
   Each purchase displays its own name, short tracking code and price snapshot.
   The admin must start the bot first so
   it can send the receipt photo to the admin's private chat. The admin must
   verify the transfer in the bank account before pressing the final approval
   button. That final button records `approved`, reserves one link of the
   matching plan, sends it to the buyer, and records `delivered` only after
   Telegram reports success. Plan selection and receipt submission never send
   a service link. If stock becomes unavailable after the order was made, the
   approved order waits for stock and the admin is alerted.

   The legacy/manual rescue command is:

   ```text
   /deliver ORDER_ID service text
   ```

   It is restricted to configured numeric admins in their private chats and cannot
   deliver an order already assigned or delivered through stock. Keep the
   service text under 3,000 characters. Telegram itself carries this text;
   it is not stored in D1. An uncertain manual send stays claimed for review.
   Confirm one D1 user row exists:

   ```powershell
   uv run pywrangler d1 execute telegram-vpn-bot-python --remote --command="SELECT COUNT(*) AS user_count FROM users"
   ```

## Inline menus and the Telegram Menu button

The first menu release on 2026-10-06 passed 97 tests; its historical results
are in the [menu release report](docs/menu-release-2026-10-06.md). The latest
revision removes the bottom reply keyboard, keeps only `/start` in Telegram's
Menu for both roles and opens all controls inside chat messages. See the
[inline-menu report](docs/inline-menu-release-2026-10-06.md). Earlier
[multi-admin results](docs/multi-admin-release-2026-10-06.md) are historical.
Bank, VPN and first-use tests remain paused.

Press Telegram's **Start** button in a new bot chat. For an existing chat, open
**Menu → /start** once after this update; you do not need to type it. The bot
removes the previous reply keyboard with
[ReplyKeyboardRemove](https://core.telegram.org/bots/api#replykeyboardremove),
then shows buy, my orders, help and support as inline message buttons. There is
no permanent grid beneath the composer. The native **Menu** button opens and
closes the command chooser; selecting its sole `/start` entry reopens the full
inline menu. Telegram controls its placement and appearance; Bot API cannot
insert an arbitrary custom attachment-row button. There is no CSS or actual neon glow.
The bot sends no unsolicited welcome message before the user starts it.

Each configured admin gets one full-width **🔐 ادمین** inline button below the
public choices in the main-menu message. Press it for a short heading and
buttons for payment review, waiting-stock orders, uncertain deliveries, open
tickets, stock management and an optional admin guide. Default zero counts and
long instructions are not repeated in the heading; relevant nonzero warnings
remain visible. **🏠 منوی اصلی** restores the inline public choices and the
admin entry. Normal users never get the entry or administrative access.
Inline controls continue to handle plans, pagination, ticket actions and final
confirmations. Start/home/admin entry send a short message removing the legacy
keyboard and a second message with inline controls, because one message cannot
contain both reply removal and inline markup. Admin safety instructions are in
**✧ راهنمای مدیریت**; final bank confirmation still keeps its explicit warning.

| Public command | Action |
| --- | --- |
| `/start` | Remove the old bottom keyboard and open the inline main menu |
| `/buy` | Show plans; does not create an order |
| `/orders` | Show paginated owned orders |
| `/help` | Show purchase and payment guidance |
| `/support` | Start general support input; `/support ORDER_ID` links an owned order |
| `/myid` | Show numeric ID, remove the old keyboard; preserve the input mode |

Only `/start` is advertised in Menu; all commands in this table remain supported
when entered manually. Admin-only commands also include `/admin`, `/review`, `/waiting`, `/issues`,
`/tickets`, `/stock`, `/reply` and `/deliver`. `/reply` and `/deliver` require
their existing arguments and safeguards. Command visibility is not authorization:
text, commands and callbacks all still enforce private chat and membership in
the configured numeric admin IDs. Telegram usernames do not grant access.
All new dashboard aliases use the existing paginated sections.

`ADMIN_ID` remains the primary Cloudflare Secret for compatibility. Optional
`ADMIN_IDS` contains additional numeric IDs separated by commas; the primary
is always included. Invalid IDs fail closed. Both admins have the same existing
permissions; no in-chat privilege elevation is added. Each stock/reply input
belongs to the acting admin. Reviews, manual deliveries, ticket replies/closure
and stock changes record that admin's ID, not the primary ID.

To add a verified second admin without altering tokens, payment settings or the
inventory key, run this in your own PowerShell after they use `/myid` in the bot:

```powershell
uv run python scripts/setup_admins.py
```

Enter the additional numeric ID(s) in the hidden prompt. This replaces the
optional `ADMIN_IDS` list only; include every additional admin you wish to keep.
Then rerun `setup_menu.py` below. New admins must start the bot privately before
it can send them notifications. Do not infer numeric IDs from usernames.

Receipts, support requests, low-stock notices and fulfillment notices fan out
to both admins. Migration `0011_admin_notifications.sql` adds a per-event,
per-recipient send claim with no message body, receipt or link. An unknown send
stays flagged and is never blindly resent; one admin's failed notification
does not stop notification of the other. Dashboard shows that admin's count of
unknown notifications; the payment/ticket lists retain the underlying work.

Legacy reply-button text is still safely routed before stock/support input,
but no new reply keyboard is created. Navigation ends any
transient input mode with an explicit Persian notice, while keeping accepted
tickets, receipts, orders, stock and assigned links. Replayed navigation updates
cannot clear a newer input mode or add another support message. This applies to
home, buyer-menu and admin-list callbacks as well as legacy button text.

After applying the new migrations (including `0011_admin_notifications.sql`)
and deploying, configure the command menus:

```powershell
uv run python scripts/setup_menu.py --worker-url https://telegram-vpn-bot-python.telegram-vpn-bot-python.workers.dev
```

This uses the current Cloudflare login to create a ten-minute, single-use setup
grant. Only its SHA-256 verifier is stored in the new D1 table; its random token
is held in process memory and sent through stdin to curl and an HTTPS header.
The temporary verifier SQL file is removed, including on failure. No bot token,
webhook secret or inventory key is entered, read back or changed. The Worker
uses its existing Secrets to register and read back Telegram command scopes and
Menu buttons; it never returns the token or full API response.

Only `/start` is registered for all private chats and each configured admin chat,
with fallback and `fa` language variants. Previous expanded lists are replaced.
Default/group command lists are cleared in those two language variants. Menu
buttons open commands in the default and every admin chat. Configuration is explicit,
idempotent and absent from ordinary webhooks. It sends no Telegram messages and
does not change webhook settings. If setup is interrupted, a consumed grant is
not reused; rerun this safe command to obtain a fresh grant and reconcile menu
settings. An expired or invalid grant cannot call Telegram.

Migration `0010` adds only this maintenance table; previous business data and
the inventory key remain intact. Live panel/VPN/bank tests remain suspended.

The ready-link inventory does not observe usage, first traffic or actual expiry.
Reliable automatic usage display needs a trusted per-client source, such as
the panel's [client traffic API](https://github.com/MHSanaei/3x-ui/wiki/Configuration#inbounds-api),
plus a verified mapping from the order to its panel client. A stored link alone
does not measure usage. This revision adds no statistics connection or panel
calls, and displays no guessed consumption values.

## Behavior and safety

- Only private text messages and private-menu callbacks are processed. Group
  callbacks are answered with an alert but never disclose plan details. Every
  valid callback query is acknowledged through `answerCallbackQuery`.
- Telegram's native buttons have limited built-in colors rather than
  custom CSS or glow. The menu uses blue and green button styles, symbols, and
  a dark-themed text layout to suggest a neon look.
- The purchase menu offers unlimited, fixed-volume and custom plans.
  Migration `0017_subscription_catalog.sql` updates the fixed catalog in D1.
  Fixed-volume plans run for 30 days. The previous 25 GB plan stays available
  for existing subscriptions and links from older menus.
- For a custom plan, the buyer enters whole GB and chooses one, two or four months.
  The base price is 6,000 toman per GB, with one third of the base added for each
  additional month. Each month is 30 days. Paid orders wait for the admin to
  add a link configured for the chosen volume and duration.
- "اشتراک‌های من" lists five orders per page, including name, short tracking code, plan, price snapshot,
  UTC time and readable status. Detail views never resend delivered credentials.
  `/orders` and `/order ORDER_ID` offer the same private, owner-checked views.
- An order can be cancelled only before its receipt, with a second confirmation.
  `/cancel ORDER_ID` prompts that confirmation. Cancellation and receipt attachment
  use conditional writes; whichever wins prevents the other action. A replay of
  the original order callback never creates a replacement order.
- Migration `0006_buyer_orders.sql` adds cancellation fields and safe order events.
  Existing rows receive a `migration_snapshot`, not invented historical decisions.
  It rebuilds only the open-order index and does not delete orders or users.
- Help explains bank review, receipt submission and conditional first-use duration.
  The bot does not see usage, first traffic or actual panel expiry.
- Each order captures a price and plan snapshot from D1. Buyers may have multiple
  open purchases, even of the same plan, without waiting for payment approval.
  Stock availability is checked both at selection and at order creation; unpaid
  orders do not reserve links. Only final bank approval can reserve and deliver.
  Repeated callback IDs and receipt message IDs cannot create duplicate orders
  or attach one receipt twice.
- Order status progresses through `awaiting_receipt`, `pending_review`,
  `approved` or `rejected`, then `delivery_started` and `delivered`. D1 also
  records inventory fulfillment states (`awaiting_inventory`, `reserved`,
  `needs_review`, `delivered`, or `manual`), timestamps, and reviewing and
  delivering admin IDs.
- The admin's first approval tap only displays a bank-check warning. The
  second tap records approval and triggers stock delivery. The bot cannot
  verify a bank transfer, so the admin must inspect the actual account first.
- A photo receipt is reused by Telegram `file_id` and sent to the admin with
  order details. D1 stores only the Telegram file ID and message ID, not image
  bytes. The latest accepted photo is the active receipt. Until an admin decides,
  the buyer can press "ارسال رسید" to send a new photo for that same purchase,
  wallet deposit or renewal. Replacing a photo clears the previous approval prompt
  and notifies all admins once for the new photo. Historical message IDs remain
  bound to their original payment, so replayed photos cannot overwrite a new
  receipt or enter support. The buyer can target an order using
  "ارسال رسید". A photo with several waiting orders and no explicit target
  stays unassigned until the owner chooses from a paginated list. One photo message
  cannot be assigned to two orders. Support photos remain separate from receipts.

## Named purchases and message navigation

The changes are deployed. The complete suite passed 163 synthetic tests;
the live health/webhook checks and additive D1 verification are recorded in
[the release report](docs/orders-enhancement-release.md). Live bank, panel and
VPN checks remain suspended.

Before an order is created, the buyer sends a 2–40 character Persian or English
name containing letters, digits, spaces, `_`, `-` or Persian zero-width non-joiners.
Names are normalized and must be unique within that buyer's complete order history
(including cancelled orders). Another buyer may use the same name. The internal UUID
remains in D1 and callbacks; users and admins see a short code and the chosen name.
Previous orders keep their history and receive short codes without invented names.
`/order CODE`, `/cancel CODE`, `/support CODE`, `/admin order CODE` and `/deliver CODE text`
accept short codes; the buyer's `/order` and `/cancel` also accept the complete name.
The stored name is available for a future integration, but this release does not
rename any customer in 3x-ui or call its API.

The plan list, selected plan details, purchase naming prompt and payment instructions
replace the same bot message using Telegram's [editMessageText](https://core.telegram.org/bots/api#editmessagetext).
The back button restores the plan list in that message. If editing is unavailable,
a new message is sent. Receipt acknowledgements, decisions, deliveries and history
are kept as separate messages. Buyer messages are not deleted as part of navigation.
Existing secure deletion of submitted stock-link messages is retained.

For upgrades, apply `0012_order_inputs.sql` **first**, deploy the new Worker, then
apply `0013_multiple_open_orders.sql`. The first file adds durable input contexts,
names and tracking codes, keeping the old open-order constraint. A receipt guard
rejects ambiguous writes by older in-flight Workers. The second file removes only
the single-open-order unique index and adds a non-unique lookup index. Neither file
deletes users, orders or stock, changes encryption keys, or releases assigned links.
Do not roll back to code that guesses which order a receipt belongs to.
- `/start` uses `INSERT OR IGNORE`, so repeated requests do not duplicate the
  user row. `/myid` does not write to D1.
- The webhook checks the Telegram secret header before JSON parsing. It sends
  replies through Telegram's `sendMessage` API and returns non-2xx if storage
  or sending fails, allowing Telegram to retry. Errors never include the
  token, webhook secret, or update body.
- `/health` checks that the D1 user, plan, order and inventory tables are queryable. It returns `503`
  if D1 is unavailable and never exposes user data.

## Private support

The support menu accepts a general question or a ticket linked to an owned order.
`/support [ORDER_ID]` starts an explicit input mode; the next text or photo is
support, not a payment receipt. Photo captions are limited to 600 characters,
text to 3,000. `/support cancel` exits that mode. Each accepted message returns
an opaque tracking ID; `/ticket TICKET_ID` and the ticket menu show owned tickets.
Buyer identity is the numeric Telegram ID. User content is escaped for HTML.

Only the numeric admin can use `/reply TICKET_ID TEXT`. The response is delivered
in the buyer's original private chat. Telegram source message IDs are unique;
replayed support photos are recognized before receipt routing even after the
input mode ends. Each outgoing response and acknowledgement is claimed in D1
before sending. A timeout or interrupted send remains `sending`/`needs_review`,
is never blindly retried, and prevents another admin reply or ticket closure
until reconciled. Support messages and Telegram photo IDs are stored for ticket
history; image bytes are not stored. Migration `0007_support.sql` creates only
new tables and indexes.

## Admin dashboard and review

`/admin` is restricted to the configured numeric admins in their own private chats.
It shows pending bank review, approved orders waiting for stock, every started
or uncertain delivery, open tickets and stock management. Order and ticket
lists contain five rows per page; order history contains ten events per page.
`/admin order ORDER_ID` and `/admin ticket TICKET_ID` show safe details by ID.
Views never expose stock links, card settings, ciphertext or receipt images.
Order decisions continue to require the existing final bank confirmation.

An open ticket has Reply and Close buttons. Reply sets an explicit text/photo
input mode with the buyer ID and related order visible. Close is blocked while
a support message is queued or its delivery is uncertain. On an uncertain
message, use "بررسی دریافت" and confirm only after checking receipt with its
recipient. This records the reviewing admin and time and sends **no** copy.
If receipt cannot be established, leave the message flagged for review.

Low-stock alerts fire when available stock falls to two links or fewer. A D1
latch suppresses further alerts until a refill above two, or a refill after
zero stock, rearms it. Initial zero stock does not produce deployment spam.
An alert is claimed before the Telegram call; uncertain alerts are flagged in
the dashboard and never automatically resent. The admin and buyer waiting-stock
notices are also each claimed once. The waiting order remains visible even if
its notification is lost. Neither an uncertain delivery nor a support review
action releases or reassigns a reserved inventory link.

Migration `0008_admin_alerts.sql` creates notification/input latches and adds
support reconciliation fields. `0009_order_audit.sql` activates audit triggers.
Audit triggers are included in D1's
`meta.changes` ([Cloudflare API](https://developers.cloudflare.com/api/resources/d1/));
conditional order writes therefore check positive changes, rather than exactly
one. All conditional business updates still target at most one order.

There is no in-bot plan editor. Existing order price, volume and duration
snapshots remain unchanged. Any future plan editing must add confirmation and
explicit handling of stocked volume/duration before being enabled.

## Admin stock management

In the authorized admin's private chat, send `/stock`. Choose a plan and
"افزودن"; then send one link per line or a UTF-8 `.txt` file with one link per
line. Up to 50 links may be added at once. `/stock add 25` (or `50` / `100`)
starts the same input flow; `/stock cancel` cancels it. No real link is included
in this repository or its sample configuration. Only configured numeric admins
can use stock commands and callbacks. The menu shows available, assigned and
delivered counts per plan. "فهرست" shows opaque row IDs, never full links;
"غیرفعال" removes an available row from sale without deleting its history.
If you know an incorrect link but not its row ID, send `/stock disable LINK`
in that private chat with the exact link in place of `LINK`. The bot matches
its keyed fingerprint, disables it only while available, attempts to delete
your command message, and never repeats the link in its response.
Empty, malformed, duplicate and unknown-plan inputs are rejected. A duplicate
link is rejected even if its earlier row has been disabled or delivered.

The input mode remains open after each text/file upload, duplicate or invalid input.
Every result has an inline "🚪 خروج از افزودن موجودی" button. Send more links for the
same plan, or tap that button to exit; it never removes registered inventory.
Exit is bound to that admin's current input session: an old button cannot close a
new session or another admin's session. Navigation also exits transient input with
an explicit notice. Upload source IDs prevent a repeated webhook from becoming a
support message later. On an interrupted upload, inspect inventory counts and pending
orders before submitting a new message; the old source is never processed blindly again.

Each row must represent a **different 3x-ui customer**. Before adding a link,
create that customer's account manually in 3x-ui with the correct volume and
**Start After First Use** duration for its plan. For an unlimited plan, use
the user limit shown in its name. For a paid custom plan, use the add-link
button in the admin notification or order details. Verify
those settings yourself. The bot does not call the panel API during sales and
cannot verify panel settings or the first-use time. Buyer messages do not
claim a real calendar expiry date.

Links are treated as credentials: the Worker encrypts each with AES-256-GCM
using a key derived from `INVENTORY_MASTER_KEY`, with item and plan IDs as
authenticated data. D1 stores ciphertext, random nonce and a keyed HMAC
fingerprint for global duplicate detection, never plaintext. An atomic D1
batch conditionally claims the order and exactly one available row. A unique
order assignment and conditional status updates prevent duplicate callbacks,
parallel approvals and the manual rescue command from consuming another row.
Assigned and delivered rows remain for audit but disappear from the available
list. If a Telegram send or its result is uncertain, the same row remains
assigned and the order is marked `needs_review`; it is never retried
automatically. Use `/stock` → "موارد نیازمند بررسی" and reconcile with the
buyer's chat before any manual action.

Stock input travels through a private Telegram bot chat and is briefly visible
there; the bot attempts to delete the submitted message after processing.
Telegram may retain bot-chat messages or file copies, so prepare and upload
links only from the authorized admin account, protect that account, and remove
local plaintext `.txt` files after use. Do not paste links into chat with an
assistant, shell command arguments, logs or version control.

## Recovery before real sales

The original `.private/inventory-key.dpapi` copy can be opened only by this
Windows account on this device. Before adding a real link, make a **portable
encrypted recovery bundle** containing the current inventory key and a full
D1 SQL export. Run in your own interactive PowerShell from this directory:

```powershell
uv run python scripts/recovery_bundle.py create
```

Choose a unique passphrase generated by a password manager (at least 24
characters); the prompts hide it. The script reads the existing DPAPI copy,
exports remote D1, encrypts both with scrypt and AES-256-GCM, and verifies an
in-memory restore. It does **not** rotate or replace the Cloudflare Secret.
Wrangler requires a short-lived plaintext SQL export under the Git-ignored
`.private` directory; the script removes that file after encryption. Run it
only on a trusted device and keep its drive encrypted when possible. The final
`recovery-*.json` file is encrypted but contains everything needed to recover
stock, so copy it to a separate device or encrypted cloud storage and keep the
passphrase **separately**. Verify the copied file with:

```powershell
uv run python scripts/recovery_bundle.py verify --file "PATH_TO_COPIED_BUNDLE"
```

Do not paste the passphrase, key, SQL, links, or recovery file into a chat or
commit them. Refresh and copy the bundle after important stock or order
changes; an older export cannot recover newer transactions. Cloudflare D1
[Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/) is
also available for recent point-in-time recovery, subject to its retention
limit (7 days on Free, 30 days on Paid). It is not an off-device copy of the
inventory key or an indefinitely retained D1 backup.

If the device is lost, install the project on a trusted replacement, copy the
encrypted bundle there, and run `verify` first. Do **not** run
`setup_inventory_key.py`, which would create a different key. If the original
Cloudflare Secret is missing, `recovery_bundle.py restore-secret --file
"PATH_TO_COPIED_BUNDLE"` restores it from the encrypted bundle and refuses to
replace an existing Secret. To recover D1, first create a **new empty** D1
database, then use `recovery_bundle.py extract-sql --file
"PATH_TO_COPIED_BUNDLE" --output .private/restored-d1.sql` and import that SQL
into the new database with `pywrangler d1 execute NEW_DATABASE --remote
--file=.private/restored-d1.sql`. Delete the temporary SQL immediately after
import. Never import a full backup into the active production database without
an explicit restore plan: doing so could erase newer orders and allocations.

The controlled one-customer sale test and its non-sensitive evidence log are
in [docs/controlled-sale-runbook.md](docs/controlled-sale-runbook.md).
All live panel, VPN and bank steps are currently **suspended at the owner's
request**. Automated checks use synthetic data only. The portable real backup
is deferred; no new key is generated and no real recovery bundle is created.
The 2026-10-06 release passed 46 synthetic tests, applied additive migrations
and deployed successfully. Public `/health` and rejected-request smoke checks
passed using `curl.exe -4`; local `pywrangler dev` has a Windows runtime startup
failure also reproduced with a minimal Worker. The full evidence and pending
live tests are in [docs/feature-release-2026-10-06.md](docs/feature-release-2026-10-06.md).

## 3x-ui v3.9.0 connection trial

This phase does not alter orders, `/deliver`, or any buyer service. The
independent `src/panel.py` client follows the
[v3.9.0 OpenAPI definition](https://github.com/MHSanaei/3x-ui/blob/v3.9.0/frontend/public/openapi.json):
`GET /panel/api/inbounds/list/slim`, `POST /panel/api/clients/add`,
`GET /panel/api/clients/get/{email}`, and
`GET /panel/api/clients/subLinks/{subId}`. The last endpoint returns protocol
URLs; they are kept private and are never included in a report. The client
explicitly refuses redirects so its bearer token cannot be forwarded elsewhere.
TLS verification remains enabled.

To prepare the read-only connection test, create a dedicated API token in the
3x-ui panel's **Settings → Security → API Token** section. Treat it as an
administrator credential. In your own PowerShell, run:

```powershell
uv run python scripts/setup_panel.py
```

The script reads the full HTTPS panel URL, including any secret base path, and
API token through hidden prompts. It uploads `PANEL_BASE_URL`,
`PANEL_API_TOKEN`, and a random `PANEL_PROBE_KEY` to Cloudflare Secrets, deploys
the Worker, then asks the Worker to perform a read-only panel request. It prints
only inbound ID, name, protocol and enabled state. It never writes credentials
or the panel URL to disk, Git, logs, or a report. If the probe reports
`tls_error`, fix the panel certificate and hostname. If it reports a connection
or timeout error, check the externally reachable HTTPS port and firewall.
Never disable certificate validation.

Cloudflare Workers cannot send `fetch()` subrequests directly to an IP address.
Use a DNS hostname with an A/AAAA record for the panel and a TLS certificate
valid for that hostname. A DNS-only (unproxied) record can keep a custom HTTPS
port; a proxied hostname must use a [Cloudflare-supported HTTPS port](https://developers.cloudflare.com/fundamentals/reference/network-ports/).
The setup script rejects IP-only panel URLs before updating Secrets.
After assigning a hostname, run `uv run python scripts/setup_panel.py --update-url`
to replace just the URL Secret and repeat the Worker probe using the already
stored API token.

Trial client creation is implemented only as a library operation and tested
with fake API responses. A trial uses a unique UUID, a 1 GiB byte quota, and a
24-hour Unix-millisecond expiry. The library reads the client before and after
creation; if a write response is lost, it reads back instead of retrying the
POST. A live trial client will be created only after the read-only probe
succeeds and the administrator explicitly chooses an inbound and approves that
single trial. No order, webhook callback, or delivery path calls this module.

Cloudflare: [Python Workers](https://developers.cloudflare.com/workers/languages/python/),
[Python D1 binding](https://developers.cloudflare.com/d1/examples/query-d1-from-python-workers/),
[Secrets](https://developers.cloudflare.com/workers/configuration/secrets/).
Telegram: [setWebhook and secret token](https://core.telegram.org/bots/api#setwebhook),
[inline buttons and callback answers](https://core.telegram.org/bots/api#answercallbackquery).
