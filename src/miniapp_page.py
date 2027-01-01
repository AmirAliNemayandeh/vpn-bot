"""The Mini App's single page. All dynamic text is set with textContent."""
import json

from guides import APPS, FIXES, PLATFORMS


# Telegram Web shows Mini Apps in a frame, so framing is limited rather than forbidden.
HEADERS = {
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
    'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline' https://telegram.org https://cdnjs.cloudflare.com; "
        "style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; "
        "connect-src 'self'; frame-ancestors https://web.telegram.org https://*.telegram.org; base-uri 'none'; form-action 'none'",
}

PAGE = r"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>AF VPN</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;700;900&display=swap">
<style>
/* Lapis, turquoise and saffron: the colours of Iranian tilework. Flat colour only; the tile is the one ornament. */
:root{color-scheme:dark;--bg:#0b1330;--card:#141e44;--sunk:#0e1737;--line:#28356b;--text:#eef2ff;--muted:#a3b0da;
 --lapis:#3d66e6;--tile:#1c3896;--turq:#2fc6c2;--ok:#4bd3cd;--warn:#f7bd4b;--bad:#ff8fa1;--saffron:#f6b63a;--off:#33416f}
:root.light{color-scheme:light;--bg:#edf1f8;--card:#fff;--sunk:#e3e9f4;--line:#d3dcec;--text:#0f1b3d;--muted:#55628a;
 --lapis:#1f45b5;--tile:#1f45b5;--turq:#12a09f;--ok:#0a7577;--warn:#8a5700;--bad:#bb2745;--saffron:#f4ae2b;--off:#a9b5cf}
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
[hidden]{display:none!important}
html{background:var(--bg);-webkit-text-size-adjust:100%}
body{background:var(--bg);color:var(--text);font:400 15px/1.75 Vazirmatn,system-ui,"Segoe UI",Tahoma,sans-serif;min-height:100vh;overflow-wrap:anywhere}
body.locked{overflow:hidden}
button,input,textarea,select{font:inherit;color:inherit}
ul,ol{list-style:none}
:focus-visible{outline:2px solid var(--lapis);outline-offset:2px}
.wrap{max-width:720px;margin:0 auto;padding:calc(12px + var(--tg-content-safe-area-inset-top,0px) + var(--tg-safe-area-inset-top,0px)) 16px calc(100px + env(safe-area-inset-bottom))}
.wrap.docked{padding-bottom:calc(184px + env(safe-area-inset-bottom))}

/* type and layout helpers */
h1{font-size:17px;font-weight:900;line-height:1.5}
h2{font-size:15px;font-weight:700;margin:26px 0 10px}
.muted{color:var(--muted);font-size:13px;line-height:1.7}
.strong{font-weight:700}.sum{font-weight:900;font-size:18px;white-space:nowrap}
.unit{font-size:.68em;font-weight:500;margin-inline-start:.3em;opacity:.85}
.row{display:flex;align-items:center;gap:12px}
.grow{flex:1;min-width:0}.clip{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.stack{display:grid;gap:12px;grid-template-columns:minmax(0,1fr)}
.ic{width:22px;height:22px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.card{background:var(--card);border-radius:18px;padding:16px;min-width:0}
.list{background:var(--card);border-radius:18px;overflow:hidden}
.list>*{padding:13px 16px;min-height:58px}.list>*+*{border-top:1px solid var(--line)}
#view.enter{animation:fade .18s}
@keyframes fade{from{opacity:0}}@keyframes rise{from{transform:translateY(32px)}}@keyframes spin{to{transform:rotate(1turn)}}

/* header */
header{display:flex;align-items:center;gap:10px;margin-bottom:18px;min-height:46px}
.logo{width:46px;height:46px;flex:none;position:relative;display:grid;place-items:center;color:#fff}
.logo::before,.logo::after{content:"";position:absolute;inset:7px;background:var(--lapis);border-radius:4px}
.logo::after{transform:rotate(45deg)}.logo .ic{position:relative;z-index:1;width:20px;height:20px;fill:currentColor;stroke:none}
.purse{display:flex;align-items:center;gap:7px;min-height:44px;padding:0 12px;border:0;border-radius:12px;background:var(--card);font-weight:700;font-size:13px;white-space:nowrap;cursor:pointer}
.purse .ic{width:19px;height:19px;color:var(--muted)}

/* buttons */
.b{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:46px;padding:8px 16px;border:0;border-radius:12px;background:var(--sunk);font-weight:700;font-size:14px;line-height:1.4;cursor:pointer;transition:transform .1s,opacity .15s}
.b:active{transform:scale(.97)}.b:disabled{opacity:.5;cursor:default}
.b .ic{width:19px;height:19px}
.b.main{background:var(--lapis);color:#fff}.b.gold{background:var(--saffron);color:#2a1a00}
.b.bad{color:var(--bad)}.b.danger{background:#bb2745;color:#fff}
.b.icon{padding:0;width:46px;flex:none}.tile .b.icon{background:#0b1b5780;color:#fff}
.b[aria-busy=true]>*{visibility:hidden}.b[aria-busy=true]{position:relative;color:transparent}
.b[aria-busy=true]::after{content:"";position:absolute;width:18px;height:18px;border-radius:50%;border:2px solid var(--muted);border-top-color:transparent;animation:spin .7s linear infinite}
.b.main[aria-busy=true]::after,.b.danger[aria-busy=true]::after{border-color:#fff;border-top-color:transparent}
.actions{display:flex;gap:8px;margin-top:14px}.actions .b:not(.icon){flex:1;min-width:0}

/* the tile: lapis ground with an eight-point-star lattice */
.tile{color:#fff;border-radius:18px;padding:18px;background:var(--tile) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='64' height='64' fill='none' stroke='%23fff' stroke-opacity='.085' stroke-width='1.2'%3E%3Cpath d='M18 18h28v28H18zM32 12.2 51.8 32 32 51.8 12.2 32zM32 12.2V0M32 51.8V64M12.2 32H0M51.8 32H64M18 18 0 0M46 18 64 0M18 46 0 64M46 46l18 18'/%3E%3C/svg%3E") 0 0/64px}
.tile .muted{color:#d3defd}
.tile.off{background-color:#46527a}
.service{border-radius:18px;background:var(--card);overflow:hidden}
.service .tile{border-radius:0}.service .actions.more{padding-top:0}.service .auto{padding:8px 16px;border-top:1px solid var(--line)}.service .actions{margin:0;padding:12px}
.pill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;border-radius:8px;padding:2px 9px;background:var(--sunk);white-space:nowrap;line-height:1.9}
.pill::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--dot,var(--muted))}
.tile .pill{background:#0b1b57a6;color:#fff}
.figures{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;margin:16px 0 10px}
.figures b{display:block;font-size:34px;font-weight:900;line-height:1.25}.figures b.word{font-size:25px;line-height:1.7}
.figures div+div b{font-size:21px;line-height:1.5}

/* the meter: the same block bar the bot draws in chat */
.meter{display:flex;gap:3px;height:10px}
.meter i{flex:1;border-radius:3px;background:var(--line)}.meter i.on{background:var(--turq)}
.tile .meter i{background:#ffffff2e}.tile .meter i.on{background:#5fe3dd}.tile .meter.low i.on{background:#ffc557}

/* shop */
.seg{display:flex;gap:3px;background:var(--sunk);border-radius:14px;padding:3px}
.seg button{flex:1;min-height:44px;padding:4px;border:0;border-radius:11px;background:transparent;color:var(--muted);font-weight:700;font-size:14px;cursor:pointer;white-space:nowrap}
.seg button.on{background:var(--card);color:var(--text);box-shadow:0 1px 3px #0b133024}
:root:not(.light) .seg button.on{background:var(--line)}
.plans{display:grid;gap:8px;margin-top:14px}
.plan{display:flex;align-items:center;gap:14px;width:100%;min-height:72px;padding:12px 16px;border:0;border-radius:16px;background:var(--card);text-align:start;cursor:pointer;box-shadow:inset 0 0 0 1px transparent;transition:box-shadow .12s}
.plan.on{box-shadow:inset 0 0 0 2px var(--lapis)}
.plan .name{font-weight:900;font-size:18px;line-height:1.5}.plan .meter{height:7px;max-width:190px;margin-top:5px}
.plan .who{width:42px;height:42px;border-radius:12px;background:var(--sunk);display:grid;place-items:center;flex:none;color:var(--muted)}
.plan.on .who{background:var(--lapis);color:#fff}
.radio{width:22px;height:22px;border-radius:50%;border:2px solid var(--off);flex:none;position:relative}
.on>.radio{border:7px solid var(--lapis)}
.note{margin:12px 2px 0}
.trial{display:flex;align-items:center;gap:12px;margin-bottom:14px}
.trial>.ic{color:var(--warn);width:26px;height:26px}
.notice{display:flex;gap:10px;align-items:flex-start;background:var(--card);border-radius:14px;padding:12px 14px;margin-bottom:12px;font-size:14px;border-inline-start:4px solid var(--saffron)}
.notice .ic{color:var(--warn);margin-top:2px}
.amount{display:flex;align-items:center;justify-content:space-between;gap:10px}
.amount label{flex:1;text-align:center;margin:0;color:var(--muted);font-size:13px}
.amount input{display:block;width:100%;height:64px;margin:0;padding:0;border:0;background:transparent;text-align:center;font-size:48px;font-weight:900;color:var(--text)}
.amount input:focus-visible{outline:0;box-shadow:0 2px var(--lapis)}
input.range{-webkit-appearance:none;appearance:none;display:block;width:100%;height:44px;margin:4px 0 0;padding:0;border:0;background:transparent;cursor:pointer}
input.range::-webkit-slider-runnable-track{height:10px;border-radius:5px;background:linear-gradient(to left,var(--turq) var(--at),var(--line) var(--at))}
input.range::-moz-range-track{height:10px;border-radius:5px;background:linear-gradient(to left,var(--turq) var(--at),var(--line) var(--at))}
input.range::-webkit-slider-thumb{-webkit-appearance:none;width:28px;height:28px;margin-top:-9px;border-radius:9px;background:var(--lapis);border:3px solid #fff;box-shadow:0 1px 5px #0b133059}
input.range::-moz-range-thumb{width:22px;height:22px;border-radius:9px;background:var(--lapis);border:3px solid #fff;box-shadow:0 1px 5px #0b133059}
.ends{display:flex;justify-content:space-between}
.field-name{font-weight:700;font-size:14px;margin:18px 0 8px}

/* bottom bars */
.bottom{position:fixed;z-index:3;inset-inline:0;bottom:0;background:var(--card);border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
.bottom>*{max-width:720px;margin:0 auto}
.dock{display:flex;align-items:center;gap:12px;padding:11px 16px;border-bottom:1px solid var(--line)}
.dock .b{flex:none;min-width:min(46%,220px);min-height:50px;font-size:15px}
nav{display:flex;padding:5px 6px}
nav button{flex:1;min-width:0;min-height:54px;border:0;background:transparent;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:11.5px;font-weight:500;line-height:1.6;color:var(--muted);cursor:pointer;position:relative;border-radius:12px}
nav button.on{color:var(--text);font-weight:700}
nav .ic{width:24px;height:24px}nav button.on .ic{color:#fff;background:var(--lapis);border-radius:9px;width:44px;height:28px;padding:3px 0}
nav button:not(.on) .ic{height:28px}
.dot{display:inline-block;min-width:19px;border-radius:10px;background:#bb2745;color:#fff;font-size:11px;font-weight:700;line-height:19px;text-align:center;padding:0 5px}
nav .dot{position:absolute;top:2px;inset-inline-start:calc(50% + 14px)}

/* referral */
.reward{display:flex;align-items:center;gap:16px}
.reward .percent{font-size:58px;font-weight:900;line-height:1.1;color:var(--saffron);flex:none}
.link{direction:ltr;text-align:left;background:#0b1b5780;border-radius:12px;padding:11px 13px;margin-top:16px;font-size:13px;user-select:all;-webkit-user-select:all}
.pair{display:grid;grid-template-columns:1fr 1fr;background:var(--card);border-radius:18px;margin-top:12px}
.pair>div{padding:14px 16px;min-width:0}.pair>div+div{border-inline-start:1px solid var(--line)}
.pair b{display:block;font-size:21px;font-weight:900;line-height:1.6}
.steps{counter-reset:s}.steps li{counter-increment:s;display:flex;gap:12px;align-items:flex-start;padding:7px 0}
.steps li::before{content:counter(s,persian);width:28px;height:28px;flex:none;border-radius:9px;background:var(--sunk);font-weight:900;font-size:14px;display:grid;place-items:center;line-height:1}

/* sheets and forms */
.back{position:fixed;inset:0;z-index:5;background:#050a1fa6;display:flex;align-items:flex-end;justify-content:center;animation:fade .15s}
.sheet{background:var(--card);border-radius:22px 22px 0 0;width:min(520px,100%);max-height:90vh;overflow:auto;overscroll-behavior:contain;padding:14px 16px calc(18px + env(safe-area-inset-bottom));animation:rise .2s ease-out}
.sheet>.row{margin-bottom:8px}.sheet .b.icon{margin-inline-end:-6px;background:transparent;color:var(--muted)}
@media(min-width:640px){.back{align-items:center}.sheet{border-radius:22px;padding:18px 22px 22px}}
label{display:block;margin-top:14px;font-size:13px;font-weight:500;color:var(--muted)}
input,textarea,select{width:100%;margin-top:5px;background:var(--sunk);border:1px solid var(--line);border-radius:12px;padding:10px 13px;font-size:16px;min-height:48px;color:var(--text)}
textarea{resize:vertical;display:block}
.hint{display:block;min-height:22px;font-size:13px;color:var(--ok)}
.switch{width:52px;height:44px;padding:0;border:0;background:transparent;position:relative;flex:none;cursor:pointer}
.switch::before{content:"";position:absolute;inset:7px 0;border-radius:15px;background:var(--off)}
.switch::after{content:"";position:absolute;top:10px;right:3px;width:24px;height:24px;border-radius:50%;background:#fff;transition:transform .18s}
.switch.on::before{background:var(--turq)}.switch.on::after{transform:translateX(-22px)}
.qr{background:#fff;padding:14px;border-radius:14px;width:max-content;margin:10px auto 14px}
img.receipt{display:block;width:100%;border-radius:14px;margin-top:8px}

/* chat */
.chat{display:flex;flex-direction:column;gap:8px;max-height:46vh;overflow:auto;overscroll-behavior:contain}
.bubble{padding:9px 13px;border-radius:14px 14px 14px 4px;background:var(--sunk);max-width:86%;white-space:pre-wrap;align-self:flex-end}
.bubble.me{background:var(--lapis);color:#fff;align-self:flex-start;border-radius:14px 14px 4px 14px}
.bubble small{display:block;font-size:11px;opacity:.8;line-height:1.6}
.composer{display:flex;gap:8px;align-items:flex-end;margin-top:14px}.composer textarea{margin:0;resize:none}
details>summary{display:flex;align-items:center;justify-content:space-between;gap:10px;cursor:pointer;font-weight:500;min-height:32px;list-style:none}
summary::-webkit-details-marker{display:none}summary .ic{width:18px;height:18px;color:var(--muted);transition:transform .15s}
details[open] summary .ic{transform:rotate(-90deg)}
.list>details>summary{margin:-13px -16px;padding:13px 16px;min-height:58px}
.list>details[open]>summary{margin-bottom:0}
.tips li{position:relative;padding:3px 16px 3px 0;color:var(--muted);font-size:14px}
.tips li::before{content:"";position:absolute;right:0;top:14px;width:6px;height:6px;border-radius:2px;background:var(--turq)}

/* states */
.empty{text-align:center;padding:34px 18px}.empty>.ic{width:40px;height:40px;color:var(--muted);stroke-width:1.4;margin-bottom:8px}
.empty .strong{font-size:17px}.empty .actions{justify-content:center;flex-wrap:wrap}.empty .actions .b{flex:0 1 200px}
.skel{border-radius:18px;background:var(--card);height:190px;margin-bottom:12px;animation:pulse 1.1s ease-in-out infinite alternate}
.skel+.skel{height:76px}@keyframes pulse{to{opacity:.5}}
.toast{position:fixed;z-index:9;left:50%;transform:translateX(-50%);bottom:calc(92px + env(safe-area-inset-bottom));width:max-content;max-width:calc(100% - 32px);background:var(--text);color:var(--bg);border-radius:12px;padding:10px 18px;font-weight:700;font-size:14px;text-align:center;animation:fade .15s}

/* management */
.subnav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-bottom:18px}
.subnav button{position:relative;display:flex;align-items:center;justify-content:center;gap:6px;min-height:46px;padding:0 4px;border:0;border-radius:13px;background:var(--card);color:var(--muted);font-weight:700;font-size:13px;white-space:nowrap;cursor:pointer}
.subnav .ic{width:18px;height:18px}.subnav button.on{background:var(--lapis);color:#fff}
.subnav .dot{position:absolute;top:-4px;inset-inline-end:-2px}
.quick{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-top:12px}
.quick .b{flex-direction:column;gap:4px;min-height:72px;background:var(--card);font-size:12.5px}.quick .b .ic{width:24px;height:24px;color:var(--lapis)}
:root:not(.light) .quick .b .ic{color:var(--turq)}
.kpi{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:14px}.kpi>div{background:#0b1b5780;border-radius:12px;padding:10px 12px}
.kpi b{display:block;font-size:19px;font-weight:900}.hero b.big{display:block;font-size:32px;font-weight:900;line-height:1.5}
.levels{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:6px;margin-top:12px}.levels>div{background:var(--sunk);border-radius:12px;padding:8px 10px;border:2px solid transparent}
.levels>div.on{border-color:var(--saffron)}.levels b{display:block;font-size:13px}.levels span{font-size:11.5px}
.guide .apps{display:grid;grid-template-columns:1fr 1fr;gap:8px}.guide .apps button{display:flex;flex-direction:column;align-items:center;gap:2px;min-height:60px;justify-content:center;border:2px solid transparent;border-radius:14px;background:var(--sunk);color:inherit;font:inherit}
.guide .apps button.on{border-color:var(--saffron)}.guide .apps span{font-size:11.5px}.guide h2{margin:4px 0}.guide .card{min-height:190px}
.progress{display:flex;gap:4px;margin-bottom:8px}.progress i{flex:1;height:6px;border-radius:6px;background:var(--sunk)}.progress i.on{background:var(--saffron)}
.press{display:flex;align-items:center;gap:12px;width:100%;border:0;background:transparent;text-align:start;cursor:pointer;padding:0}
.press>.ic{width:18px;height:18px;color:var(--muted)}
.todo{display:flex;align-items:center;gap:12px;width:100%;border:0;border-radius:14px;background:var(--saffron);color:#2a1a00;padding:12px 16px;min-height:56px;font-weight:700;text-align:start;cursor:pointer;margin-bottom:8px}
.stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1px;background:var(--line);border-radius:18px;overflow:hidden}
.stats>div{background:var(--card);padding:12px 16px}.stats b{display:block;font-size:19px;font-weight:900;line-height:1.6}
.ledger>div{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:50px}
.ledger b{white-space:nowrap}.ledger .total{font-size:17px;background:var(--sunk)}
.bars{display:flex;align-items:flex-end;gap:4px;height:112px;direction:ltr;margin:12px 0 4px}
.bars button{flex:1;height:100%;min-width:0;border:0;background:transparent;display:flex;align-items:flex-end;cursor:pointer}
.bars i{width:100%;border-radius:4px;background:var(--line)}.bars .has i{background:var(--turq)}.bars .on i{background:var(--lapis)}
.ends.ltr{direction:ltr}
.off-plan .grow{opacity:.55}
@media(min-width:600px){.subnav{grid-template-columns:repeat(5,minmax(0,1fr))}.stats{grid-template-columns:repeat(3,minmax(0,1fr))}
 .stack.two{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:350px){.wrap{padding-inline:12px}.purse{padding:0 9px;font-size:12px}.plan{padding:12px;gap:10px}.dock{padding-inline:12px}
 .reward .percent{font-size:46px}.figures b{font-size:29px}.actions{gap:6px}.service .b{padding-inline:8px}.plan .who{display:none}.pair b{font-size:18px}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition:none!important}}
/* ---------- the glow layer: depth, motion and touch feedback on every screen ---------- */
:root{--bg:#070d24;--card:#111a3d;--sunk:#0c1430;--line:#24306a;--lapis:#4a72f0;--shade:0 10px 28px #02061a59}
:root.light{--bg:#eef2fa;--card:#fff;--sunk:#e6ebf7;--line:#d5ddf0;--lapis:#2449bd;--shade:0 8px 22px #1b2a5e14}
body::before{content:"";position:fixed;inset:0 0 auto;height:420px;z-index:-1;pointer-events:none;background:radial-gradient(60% 65% at 50% 0,color-mix(in srgb,var(--lapis) 34%,transparent),transparent 76%)}
.card,.list,.pair,.stats,.service,.plan,.notice{border:1px solid var(--line);box-shadow:var(--shade)}
.card,.list,.service,.pair,.stats{border-radius:22px}.tile{border-radius:22px}.service .tile{border-radius:0}
.stats{box-shadow:var(--shade)}.plan{border-width:2px;border-radius:18px;transition:border-color .2s,transform .15s}
.plan.on{border-color:var(--saffron);box-shadow:var(--shade)}.plan.on .radio{border-color:var(--saffron)}
.plan:active,.quick .b:active,.shortcuts button:active,.subnav button:active{transform:scale(.96)}
.b{border-radius:15px;position:relative;overflow:hidden}
.b.main{background:linear-gradient(120deg,var(--lapis),#2a49c4);box-shadow:0 8px 20px color-mix(in srgb,var(--lapis) 38%,transparent)}
.b.gold{box-shadow:0 8px 20px #f6b63a40}.sheet .b.icon,.actions .b.icon{box-shadow:none}
.b.main::before,.b.gold::before{content:"";position:absolute;inset:0;background:linear-gradient(105deg,transparent 40%,#ffffff38 50%,transparent 60%);transform:translateX(120%);animation:sheen 4.5s ease-in-out infinite}
@keyframes sheen{0%,70%{transform:translateX(120%)}100%{transform:translateX(-120%)}}
.wrap{padding-bottom:calc(116px + env(safe-area-inset-bottom))}.wrap.docked{padding-bottom:calc(204px + env(safe-area-inset-bottom))}
.bottom{inset-inline:10px;bottom:calc(8px + env(safe-area-inset-bottom));padding:0;max-width:700px;margin:0 auto;border:1px solid var(--line);border-radius:24px;overflow:hidden;background:color-mix(in srgb,var(--card) 88%,transparent);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);box-shadow:0 14px 34px #02061a66}
nav{position:relative}
nav::before{content:"";position:absolute;top:6px;bottom:6px;right:calc(6px + var(--i,0) * (100% - 12px) / var(--n,4));width:calc((100% - 12px) / var(--n,4));border-radius:18px;background:color-mix(in srgb,var(--lapis) 22%,transparent);transition:right .35s cubic-bezier(.3,1.4,.5,1)}
nav button.on .ic{background:none;color:var(--saffron);width:26px;transform:translateY(-1px) scale(1.12)}nav .ic{transition:transform .25s}
.toast{bottom:calc(108px + env(safe-area-inset-bottom));border-radius:30px;animation:pop .3s cubic-bezier(.3,1.5,.5,1)}
@keyframes pop{from{opacity:0;transform:translate(-50%,16px) scale(.9)}}
.logo::before,.logo::after{background:linear-gradient(145deg,var(--lapis),var(--turq));border-radius:7px}
.purse{border:1px solid var(--line);border-radius:30px;box-shadow:var(--shade)}
h2{display:flex;align-items:center;gap:8px}h2::before{content:"";width:4px;height:16px;border-radius:4px;background:linear-gradient(var(--saffron),var(--turq))}h2:empty{display:none}.sheet h2::before,.guide h2::before{display:none}
.back{backdrop-filter:blur(5px);-webkit-backdrop-filter:blur(5px)}
.sheet{border:1px solid var(--line);animation:rise .35s cubic-bezier(.2,1.15,.4,1)}
.sheet::before{content:"";display:block;width:42px;height:4px;border-radius:4px;background:var(--line);margin:-4px auto 10px}
input,textarea,select{border-radius:15px;transition:border-color .2s,box-shadow .2s}
input:focus,textarea:focus,select:focus{border-color:var(--lapis);box-shadow:0 0 0 3px color-mix(in srgb,var(--lapis) 28%,transparent);outline:0}
.amount input:focus,input.range:focus{box-shadow:none}
.seg{border:1px solid var(--line);border-radius:17px}.seg button{border-radius:13px;transition:background .2s,color .2s}.seg button.on{box-shadow:0 4px 12px #02061a40}
.subnav button{border:1px solid var(--line);border-radius:16px}.subnav button.on{border-color:transparent;background:linear-gradient(145deg,var(--lapis),#2a49c4);box-shadow:0 8px 18px color-mix(in srgb,var(--lapis) 35%,transparent)}
.quick .b{border:1px solid var(--line);border-radius:20px;box-shadow:var(--shade)}
.meter i{transform-origin:bottom}.fresh .meter i.on{animation:grow .5s ease backwards}@keyframes grow{from{transform:scaleY(.2);opacity:0}}
.meter i:nth-child(2){animation-delay:.03s}.meter i:nth-child(3){animation-delay:.06s}.meter i:nth-child(4){animation-delay:.09s}.meter i:nth-child(5){animation-delay:.12s}.meter i:nth-child(6){animation-delay:.15s}.meter i:nth-child(7){animation-delay:.18s}.meter i:nth-child(8){animation-delay:.21s}.meter i:nth-child(9){animation-delay:.24s}.meter i:nth-child(10){animation-delay:.27s}.meter i:nth-child(11){animation-delay:.3s}.meter i:nth-child(12){animation-delay:.33s}
.bars i{transform-origin:bottom}.fresh .bars i{animation:grow .6s ease backwards}
#view.fresh>*{animation:up .45s cubic-bezier(.2,.8,.3,1) backwards}
#view.fresh>:nth-child(2){animation-delay:.06s}#view.fresh>:nth-child(3){animation-delay:.12s}#view.fresh>:nth-child(4){animation-delay:.18s}#view.fresh>:nth-child(5){animation-delay:.24s}#view.fresh>:nth-child(n+6){animation-delay:.3s}
@keyframes up{from{opacity:0;transform:translateY(14px)}}
.stars{display:flex;justify-content:center;gap:6px;direction:ltr}.stars button{width:52px;height:58px;border:1px solid var(--line);border-radius:16px;background:var(--sunk);font-size:28px;color:var(--saffron);cursor:pointer;transition:transform .15s}
.stars button:hover{transform:translateY(-4px) scale(1.08)}
.shortcuts{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-bottom:14px}
.shortcuts button{display:flex;flex-direction:column;align-items:center;gap:6px;padding:10px 2px;border:1px solid var(--line);border-radius:20px;background:var(--card);box-shadow:var(--shade);font-size:12px;font-weight:700;cursor:pointer;transition:transform .15s}
.shortcuts i{width:40px;height:40px;border-radius:14px;display:grid;place-items:center;color:#fff;background:linear-gradient(145deg,var(--c1),var(--c2))}
.ring{width:66px;height:66px;flex:none;border-radius:50%;display:grid;place-items:center;font-size:13px;font-weight:900;background:radial-gradient(closest-side,#16286f 76%,transparent 78%),conic-gradient(var(--tone,#5fe3dd) var(--p),#ffffff26 0)}
.figures .ring b{font-size:13px;line-height:1}
.empty>.ic{width:66px;height:66px;padding:15px;border-radius:24px;color:#fff;background:linear-gradient(145deg,var(--lapis),var(--turq));animation:float 3.2s ease-in-out infinite}
@keyframes float{50%{transform:translateY(-6px)}}
.skel{background:linear-gradient(100deg,var(--card) 30%,var(--line) 50%,var(--card) 70%) 0 0/250% 100%;animation:shimmer 1.3s linear infinite}
@keyframes shimmer{to{background-position:-250% 0}}
</style>
</head>
<body>
<div class="wrap" id="wrap">
<header><div class="logo" id="logo"></div><div class="grow"><h1>AF VPN</h1><div class="muted clip" id="hello"></div></div><div id="purse"></div></header>
<main id="view" aria-busy="true"><div class="skel"></div><div class="skel"></div></main>
</div>
<div class="bottom" id="bottom" hidden><div id="dock"></div><nav id="tabs" aria-label="بخش‌ها"></nav></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js" defer></script>
<script>
const $ = id => document.getElementById(id), view = $('view');
// Without Telegram's script the page still explains itself instead of staying blank.
const tg = window.Telegram?.WebApp || {initData: '', ready() {}, expand() {}, close() {}};
const can = version => !!tg.isVersionAtLeast?.(version);
tg.ready(); tg.expand();
function theme() {
  const light = tg.colorScheme ? tg.colorScheme === 'light' : matchMedia('(prefers-color-scheme: light)').matches;
  document.documentElement.classList.toggle('light', light);
  const bg = light ? '#eef2fa' : '#070d24', bar = light ? '#ffffff' : '#111a3d';
  try { tg.setHeaderColor(bg); tg.setBackgroundColor(bg); if (can('7.10')) tg.setBottomBarColor(bar); } catch (e) {}
}
theme(); tg.onEvent?.('themeChanged', theme);

const STATUS = {on_hold: ['آمادهٔ اولین اتصال', '#ffc557'], active: ['فعال', '#5fe3dd'], limited: ['حجم تمام شده', '#ff8fa1'],
  expired: ['زمان تمام شده', '#ff8fa1'], disabled: ['غیرفعال', '#c5cde6']};
const WAITING = {awaiting_receipt: 'منتظر عکس رسید شما', pending_review: 'رسید در حال بررسی', approved: 'در حال آماده‌سازی', delivery_started: 'در حال آماده‌سازی'};
const ICONS = {
  bolt: 'M13 2 4 14h7l-1 8 9-12h-7z', card: 'M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM7 10h5M7 14h10',
  shop: 'M5 8h14l-1 12H6zM8.5 8a3.5 3.5 0 0 1 7 0', chat: 'M5 5h14a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-8l-5 4v-4H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z',
  gift: 'M5 12h14v8H5zM4 8h16v4H4zM12 8v12M12 8C8 8 7 6.5 7.5 5S11 4 12 8c1-4 4-4.5 4.5-3S16 8 12 8',
  admin: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4', wallet: 'M4 7a2 2 0 0 1 2-2h11v3M4 7v10a2 2 0 0 0 2 2h13a1 1 0 0 0 1-1V9a1 1 0 0 0-1-1H5a1 1 0 0 1-1-1zM16 13.5h.01',
  copy: 'M9 9h11v11H9zM15 9V4H4v11h5', qr: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2.5v2.5H14zM20 14v2M20 19.5V20h-3.5M14 20h.01',
  close: 'M6 6l12 12M18 6 6 18', next: 'M14 6l-6 6 6 6', plus: 'M12 5v14M5 12h14', minus: 'M5 12h14', clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5V12l3 2',
  user: 'M12 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM5 20c.3-3.7 3-5.5 7-5.5s6.7 1.8 7 5.5',
  users: 'M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c.3-3.7 2.7-5.5 6.5-5.5s6.2 1.8 6.5 5.5M15.5 4.7a3.5 3.5 0 0 1 0 6.6M18 15c2.2.7 3.4 2.3 3.5 5',
  endless: 'M7.5 8.5c-4.7 0-4.7 7 0 7 4 0 5-7 9-7 4.7 0 4.7 7 0 7-4 0-5-7-9-7z', info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 7.8h.01',
  home: 'M4 11 12 4l8 7M6 10v10h12V10', receipt: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6', tag: 'M3 12V4h8l10 10-8 8zM7.5 8.5h.01',
  box: 'M12 3 4 7v10l8 4 8-4V7zM4 7l8 4 8-4M12 11v10', chart: 'M5 20V11M12 20V4M19 20v-6', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M18.7 5.3l-2.1 2.1M7.4 16.6l-2.1 2.1',
  star: 'M12 3l2.7 5.6 6.1.8-4.5 4.2 1.2 6-5.5-3-5.5 3 1.2-6L3.2 9.4l6.1-.8z',
  send: 'M20 4 3 11l6.5 2.5L12 20zM9.5 13.5 20 4', check: 'M5 12.5l4.5 4.5L19 7', warn: 'M12 4 2.5 20h19zM12 10v4.5M12 17.3h.01'};
const num = (v, d = 0) => Number(v || 0).toLocaleString('fa-IR', {maximumFractionDigits: d});
const money = v => num(v) + ' تومان';
const latin = v => String(v ?? '').replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[,٬\s]/g, '');
const date = v => { const d = new Date(String(v).replace(' ', 'T') + 'Z'); return isNaN(d) ? '' : d.toLocaleString('fa-IR', {month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit'}); };
let data, admin, tab = null, section = 'dash';

/* ---------- building blocks ---------- */
function el(name, cls, text) {
  const node = document.createElement(name);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}
function add(parent, ...children) { parent.append(...children.filter(Boolean)); return parent; }
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('class', 'ic'); svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', ICONS[name]); svg.append(path); return svg;
}
function tap(node, run) {
  node.type = 'button';
  node.onclick = async () => {
    if (node.getAttribute('aria-busy') === 'true') return;
    tg.HapticFeedback?.impactOccurred('light');
    const work = run(node);
    if (!(work instanceof Promise)) return;
    node.setAttribute('aria-busy', 'true');
    try { await work; } finally { node.removeAttribute('aria-busy'); }
  };
  return node;
}
/* btn('متن', fn, 'main', 'copy'): an icon-only button passes its label through `title`. */
function btn(text, run, cls, glyph) { return add(tap(el('button', 'b ' + (cls || '')), run), glyph && icon(glyph), el('span', '', text)); }
function iconBtn(title, glyph, run) { const b = add(tap(el('button', 'b icon'), run), icon(glyph)); b.title = title; b.setAttribute('aria-label', title); return b; }
/* A number with its unit set smaller: ۱۲۰٬۰۰۰ تومان */
function figure(tag, cls, value, unit) { return add(el(tag, cls, value), el('span', 'unit', unit)); }
const toman = (v, cls = 'sum', tag = 'span') => figure(tag, cls, num(v), 'تومان');
function toast(text, bad) {
  document.querySelector('.toast')?.remove();
  const node = el('div', 'toast', text);
  node.setAttribute('role', bad ? 'alert' : 'status');
  document.body.append(node);
  tg.HapticFeedback?.notificationOccurred(bad ? 'error' : 'success');
  setTimeout(() => node.remove(), bad ? 4000 : 2200);
}
const sheets = [];
function sheet(title, ...children) {
  const back = el('div', 'back'), box = el('div', 'sheet'), from = document.activeElement;
  const close = () => {
    const at = sheets.indexOf(close);
    if (at < 0) return;
    sheets.splice(at, 1); back.remove(); document.body.classList.toggle('locked', sheets.length > 0); backButton();
    from?.focus?.({preventScroll: true});
  };
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', title); box.tabIndex = -1;
  add(box, add(el('div', 'row'), el('h1', 'grow', title), iconBtn('بستن', 'close', close)), ...children);
  back.onclick = e => { if (e.target === back) close(); };
  back.append(box); document.body.append(back); document.body.classList.add('locked');
  sheets.push(close); backButton(); box.focus({preventScroll: true});
  return close;
}
addEventListener('keydown', e => { if (e.key === 'Escape') sheets.at(-1)?.(); });
function backButton() { if (can('6.1')) tg.BackButton[sheets.length || (tab && tab !== 'services') ? 'show' : 'hide'](); }
if (can('6.1')) tg.BackButton.onClick(() => sheets.length ? sheets.at(-1)() : go('services'));
/* `run` answers false when the change failed; the sheet then stays open with what was typed. */
function confirmSheet(title, text, label, run, cls) {
  const actions = el('div', 'actions');
  const close = sheet(title, el('p', 'muted', text), actions);
  actions.append(btn(label, async () => { if (await run() !== false) close(); }, cls || 'main'), btn('انصراف', () => close()));
}
function field(label, value, type) {
  const input = el(type === 'area' ? 'textarea' : 'input'), box = add(el('label', '', label), input);
  if (type === 'number' || type === 'money') input.inputMode = 'numeric';
  if (type === 'area') input.rows = 3;
  input.value = value ?? '';
  if (type === 'money') {
    const hint = el('span', 'hint'), paint = () => { const v = latin(input.value); hint.textContent = v && !isNaN(v) ? money(v) : ''; };
    input.addEventListener('input', paint); paint(); box.append(hint);
  }
  return [box, input];
}
function toggle(title, on, change) {
  const b = tap(el('button', 'switch' + (on ? ' on' : '')), () => change(!on));
  b.setAttribute('role', 'switch'); b.setAttribute('aria-checked', on); b.setAttribute('aria-label', title);
  return b;
}
function meter(fraction, low, blocks = 12) {
  const box = el('div', 'meter' + (low ? ' low' : '')), on = fraction > 0 ? Math.max(1, Math.round(Math.min(1, fraction) * blocks)) : 0;
  box.setAttribute('aria-hidden', 'true');
  for (let i = 0; i < blocks; i++) box.append(el('i', i < on ? 'on' : ''));
  return box;
}
function empty(glyph, title, text, ...buttons) {
  return add(el('section', 'card empty'), icon(glyph), el('div', 'strong', title), text && el('p', 'muted', text),
    buttons.length && add(el('div', 'actions'), ...buttons));
}
async function copy(text, done) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) {
    const box = el('textarea'); box.value = text; box.style.cssText = 'position:fixed;opacity:0';
    (document.querySelector('.sheet') || document.body).append(box); box.select();
    const ok = document.execCommand('copy'); box.remove();
    if (!ok) return toast('کپی نشد؛ متن را نگه دارید و دستی کپی کنید', true);
  }
  toast(done);
}

/* ---------- server ---------- */
async function api(path, body) {
  const response = await fetch('/app/api/' + path, {method: body ? 'POST' : 'GET',
    headers: {'X-Init-Data': tg.initData, 'Content-Type': 'application/json'}, body: body && JSON.stringify(body)});
  if (!response.ok) {
    const error = new Error(response.status);
    error.code = (await response.json().catch(() => ({}))).error;
    throw error;
  }
  return response.json();
}
const why = e => ({401: 'نشست شما تمام شده؛ این صفحه را ببندید و دوباره از بات باز کنید', 400: 'پذیرفته نشد؛ مقدارها را بررسی کنید',
  429: 'چند پیام پشت سر هم فرستادید؛ چند دقیقه صبر کنید'})[e.message] || 'اتصال برقرار نشد؛ دوباره امتحان کنید';
/* Buying, renewing and paying continue in the bot chat. */
async function chat(action, id, extra) {
  try { await api('action', {action, id, ...extra}); toast('ادامه در چت بات'); tg.close(); }
  catch (e) { toast(why(e), true); }
}
async function act(payload, done) {
  let ok = true;
  try { await api('admin', payload); if (done) toast(done); }
  catch (e) { ok = false; toast(why(e), true); }
  await refresh();
  return ok;
}
async function refresh() {
  try {
    const fresh = await api('data');
    if (fresh.admin) admin = await api('admin', {op: 'overview'});
    data = fresh;
    show(tab || (data.services.length || data.waiting.length ? 'services' : data.admin ? 'admin' : 'shop'));
  } catch (e) {
    if (data) return toast(why(e), true);
    const gone = e.message === '401' || !tg.initData;
    view.replaceChildren(empty('warn', gone ? 'این صفحه را از داخل بات باز کنید' : 'اطلاعات نیامد',
      gone ? 'ورود شما فقط از داخل تلگرام تأیید می‌شود. به بات برگردید و دکمهٔ پنل کاربری را بزنید.' : 'اینترنت یا فیلترشکن را بررسی کنید و دوباره امتحان کنید.',
      !gone && btn('تلاش دوباره', refresh, 'main')));
  }
}

/* ---------- checkout ---------- */
const SHOP_ERRORS = {closed: 'فروش فعلاً بسته است', bad_name: 'نام را با حروف انگلیسی و عدد بنویسید، تا ۲۸ نویسه', name_taken: 'این نام را قبلاً استفاده کرده‌اید',
  too_many: 'چند سفارش پرداخت‌نشده دارید؛ اول آن‌ها را پرداخت یا لغو کنید', low_balance: 'موجودی کیف پول کافی نیست', unavailable: 'این پلن الان در دسترس نیست',
  bad_image: 'یک عکس معمولی انتخاب کنید', too_large: 'عکس خیلی بزرگ است', not_waiting: 'رسید این سفارش قبلاً ثبت شده است', not_recorded: 'رسید ثبت نشد؛ عکس را در چت بات بفرستید',
  bad_code: 'کد تخفیف معتبر نیست'};
const shopWhy = e => SHOP_ERRORS[e.code] || why(e);
async function shrink(file) {
  const picture = await createImageBitmap(file), scale = Math.min(1, 1280 / Math.max(picture.width, picture.height));
  const canvas = el('canvas'); canvas.width = Math.round(picture.width * scale); canvas.height = Math.round(picture.height * scale);
  canvas.getContext('2d').drawImage(picture, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', .85);
}
function copyRow(label, shown, value, done) {
  const text = el('bdi', 'strong', shown); text.dir = 'ltr';
  return add(el('div', 'row'), add(el('div', 'grow'), el('div', 'muted', label), text), iconBtn('کپی ' + label, 'copy', () => copy(value, done)));
}
function payStep(order) {
  const box = el('div', 'stack'), choose = el('input'); choose.type = 'file'; choose.accept = 'image/*'; choose.hidden = true;
  const close = sheet('پرداخت ' + order.name, box, choose);
  const pick = btn('انتخاب عکس رسید و ارسال', () => choose.click(), 'main');
  choose.onchange = async () => {
    const file = choose.files[0]; if (!file) return;
    pick.disabled = true; toast('در حال ارسال رسید…');
    try {
      await api('receipt', {id: order.id, image: await shrink(file)});
      close(); await refresh(); go('services');
      sheet('رسید رسید ✓', el('p', 'muted', 'بعد از بررسی پرداخت، لینک و کد QR سرویس در چت بات برایتان فرستاده می‌شود و همین‌جا هم دیده می‌شود.'));
    } catch (e) { pick.disabled = false; choose.value = ''; toast(shopWhy(e), true); }
  };
  box.append(el('p', 'muted', 'مبلغ را کارت‌به‌کارت کنید و عکس رسید را بفرستید.'),
    copyRow('مبلغ', money(order.amount), String(order.amount), 'مبلغ کپی شد'),
    copyRow('شماره کارت', data.card.number, data.card.number, 'شماره کارت کپی شد'),
    add(el('div'), el('div', 'muted', 'به نام'), el('div', 'strong', data.card.holder)), pick);
}
function checkout(choice, title, price) {
  const [nameBox, name] = field('یک نام برای سرویس (انگلیسی)', ''), [codeBox, code] = field('کد تخفیف (اختیاری)', '');
  const priceRow = add(el('div', 'row'), el('span', 'muted grow', 'قیمت'), toman(price)), result = el('p', 'muted');
  const member = data.club?.level ? Math.floor(price * data.club.level.percent / 100) : 0;
  const showPrice = off => { const cut = Math.max(off || 0, member);
    priceRow.replaceChildren(el('span', 'muted grow', cut && cut === member ? `قیمت با سطح ${data.club.level.name}` : 'قیمت'), ...(cut ? [el('s', 'muted', num(price)), toman(price - cut)] : [toman(price)])); };
  const apply = btn('اعمال کد', async () => {
    if (!code.value.trim()) return code.focus();
    try {
      const r = await api('code', {...choice, code: code.value});
      showPrice(r.ok ? r.off : 0); result.textContent = r.ok ? `کد اعمال شد؛ ${money(r.off)} کم شد.` : r.reason;
    } catch (e) { toast(shopWhy(e), true); }
  });
  code.addEventListener('input', () => { showPrice(0); result.textContent = ''; });
  name.placeholder = 'ali_home'; name.dir = code.dir = 'ltr'; name.maxLength = 28; code.maxLength = 24;
  let method = 'card';
  const ways = el('div', 'seg'), paint = () => ways.replaceChildren(...[['card', 'کارت‌به‌کارت'], ['wallet', 'کیف پول']].map(([key, label]) =>
    segButton(label, key === method, () => { method = key; paint(); })));
  paint();
  const go_ = btn('ثبت سفارش', async () => {
    if (!name.value.trim()) return name.focus();
    try {
      const order = await api('buy', {...choice, name: name.value, code: code.value, method});
      close(); await refresh();
      if (order.method === 'card') payStep(order);
      else { go('services'); toast('خرید انجام شد؛ سرویس در چت بات هم فرستاده شد'); }
    } catch (e) { toast(shopWhy(e), true); }
  }, 'main');
  showPrice(0);
  const close = sheet(title, priceRow, nameBox, codeBox, add(el('div', 'actions'), apply), result,
    data.reseller ? el('p', 'muted', `🤝 تخفیف نماینده ${num(data.reseller)}٪ روی پرداخت از کیف پول`) : null, el('div', 'field-name', 'روش پرداخت'), ways, el('p', 'muted', 'موجودی کیف پول: ' + money(data.wallet)), add(el('div', 'actions'), go_));
}

/* ---------- services ---------- */
function notices() {
  const line = (glyph, text) => add(el('div', 'notice'), icon(glyph), el('div', 'grow', text));
  const banner = {degraded: 'بعضی سرورها اختلال دارند. در حال رفع است؛ تیکت لازم نیست.', down: 'سرویس موقتاً قطع است. در حال رفع است؛ تیکت لازم نیست.'}[data.status];
  return [banner && line('clock', banner), data.notice && line('info', data.notice), !data.sales_open && line('clock', 'فروش موقتاً بسته است. سرویس‌های فعلی شما کار می‌کنند.')];
}
const GUIDE = /*GUIDE*/;
const openLink = url => tg.openLink ? tg.openLink(url) : window.open(url, '_blank', 'noopener');
function connectHelp() {
  let os = /android/i.test(navigator.userAgent) ? 'android' : /windows/i.test(navigator.userAgent) ? 'windows' : tg.platform === 'ios' || /iphone|ipad|mac os/i.test(navigator.userAgent) ? 'ios' : 'android';
  const first = () => Object.keys(GUIDE.apps).find(k => GUIDE.apps[k].os === os);
  let key = first(), step = 0, fixing = false;
  const body = el('div', 'stack guide');
  const close = sheet('آموزش اتصال', body);
  const pick = (items, current, run, cls) => add(el('div', cls), ...items.map(([value, ...kids]) => {
    const b = add(tap(el('button', value === current ? 'on' : ''), () => { run(value); draw(); }), ...kids);
    b.setAttribute('aria-pressed', value === current); return b; }));
  function draw() {
    const app = GUIDE.apps[key], last = app.steps.length - 1, now = app.steps[step];
    const head = [pick(Object.entries(GUIDE.platforms).map(([k, t]) => [k, el('span', '', t)]), os, v => { os = v; key = first(); step = 0; fixing = false; }, 'seg'),
      pick(Object.entries(GUIDE.apps).filter(([, a]) => a.os === os).map(([k, a], i) => [k, el('b', '', a.name), el('span', 'muted', i ? a.note : '⭐️ پیشنهادی')]),
        key, v => { key = v; step = 0; fixing = false; }, 'apps')];
    let card, nav;
    if (fixing) {
      card = add(el('section', 'card'), el('h2', '', 'وصل نمی‌شوید؟ به ترتیب امتحان کنید'), add(el('ol', 'steps'), ...GUIDE.fixes.map(t => el('li', '', t))));
      nav = add(el('div', 'actions'), btn('برگشت به آموزش', () => { fixing = false; draw(); }), btn('پیام به پشتیبانی', () => { close(); go('support'); }, 'main', 'chat'));
    } else {
      const bar = add(el('div', 'progress'), ...app.steps.map((_, i) => el('i', i <= step ? 'on' : '')));
      card = add(el('section', 'card'), bar, el('div', 'muted', `گام ${num(step + 1)} از ${num(app.steps.length)}`), el('h2', '', now.title), el('p', '', now.text),
        now.kind === 'install' && add(el('div', 'actions'), btn(`دانلود ${app.name}`, () => openLink(app.store), 'main', 'bolt')),
        now.kind === 'copy' && add(el('div', 'stack'), ...data.services.filter(s => s.link).slice(0, 3).map(s => btn(`کپی لینک ${s.name}`, () => copy(s.link, 'لینک کپی شد'), 'main', 'copy'))));
      card.setAttribute('aria-live', 'polite');
      nav = add(el('div', 'actions'), step > 0 && btn('قبلی', () => { step--; draw(); }),
        step < last ? btn('گام بعدی', () => { step++; draw(); }, 'main') : btn('وصل نشد', () => { fixing = true; draw(); }),
        step === last && btn('وصل شدم ✓', () => { close(); toast('عالی! اتصال‌تان برقرار است'); askRating(); }, 'main'));
    }
    body.replaceChildren(...head, card, nav);
  }
  draw();
}
function serviceCard(s) {
  const live = s.live, over = live && ['limited', 'expired', 'disabled'].includes(live.status);
  const [word, color] = live ? STATUS[live.status] || ['نامشخص', '#c5cde6'] : ['آمار در دسترس نیست', '#c5cde6'];
  const pill = el('span', 'pill', word); pill.style.setProperty('--dot', color);
  const tile = add(el('div', 'tile' + (over ? ' off' : '')),
    add(el('div', 'row'), add(el('div', 'grow'), el('h1', 'clip', s.name), el('div', 'muted', 'کد ' + s.ref)), pill));
  let low = false;
  if (live) {
    const left = Math.max(0, live.total - live.used), part = live.total ? left / live.total : 1;
    low = !!live.total && part < .2;
    const volume = live.total ? add(el('div'), figure('b', '', num(left, 1), 'گیگ'), el('span', 'muted', `مانده از ${num(live.total, 1)} گیگ`))
      : add(el('div'), el('b', 'word', 'نامحدود'), el('span', 'muted', `${num(live.used, 1)} گیگ مصرف شده`));
    const time = live.status === 'on_hold' ? add(el('div'), el('b', '', 'از اولین اتصال'), el('span', 'muted', 'زمان شروع می‌شود'))
      : live.days !== null && add(el('div'), figure('b', '', num(Math.ceil(live.days)), 'روز'), el('span', 'muted', 'زمان مانده'));
    const ring = live.total ? el('div', 'ring', `${num(Math.round(part * 100))}٪`) : null;
    if (ring) { ring.style.setProperty('--p', Math.round(part * 100) + '%'); if (low) ring.style.setProperty('--tone', '#ffc557'); ring.title = 'حجم باقی‌مانده'; }
    add(tile, add(el('div', 'figures'), volume, time, ring), live.total ? meter(part, low) : null);
    low = low || over || (live.days !== null && live.days <= 3 && live.status !== 'on_hold');
  } else tile.append(el('p', 'muted', 'سرویس شما برقرار است؛ آمار مصرف را کمی بعد دوباره ببینید.'));
  const renew = btn('تمدید', () => chat('renew', s.id), low ? 'main' : ''); renew.disabled = !data.sales_open;
  const link = s.link && btn('کپی لینک', () => copy(s.link, 'لینک کپی شد'), low ? '' : 'main', 'copy');
  const qr = s.link && iconBtn('نمایش کد QR', 'qr', () => {
    const holder = el('div', 'qr');
    sheet(s.name, holder, el('p', 'muted', 'این کد را با برنامهٔ اتصال اسکن کنید. آن را فقط به کسی نشان دهید که اجازهٔ استفاده دارد.'));
    if (window.QRCode) new QRCode(holder, {text: s.link, width: 220, height: 220});
    else holder.replaceWith(el('p', '', 'کد ساخته نشد؛ لینک را کپی کنید.'));
  });
  const auto = add(el('div', 'row auto'), add(el('div', 'grow'), el('div', 'strong', 'تمدید خودکار'), el('div', 'muted', 'از موجودی کیف پول')),
    toggle('تمدید خودکار ' + s.name, !!s.auto, async on => {
      try { await api('autorenew', {id: s.id, on}); toast(on ? 'تمدید خودکار روشن شد' : 'تمدید خودکار خاموش شد'); await refresh(); } catch (e) { toast(why(e), true); }
    }));
  const extra = add(el('div', 'actions more'),
    data.addons && live && live.total && ['active', 'limited', 'on_hold'].includes(live.status) && btn('حجم اضافه', () => moreVolume(s), '', 'plus'),
    s.connect && btn('اتصال با یک لمس', () => tg.openLink ? tg.openLink(s.connect) : window.open(s.connect, '_blank', 'noopener'), '', 'bolt'),
    data.gift_on && btn('هدیه به دوست', () => confirmSheet('هدیه دادن ' + s.name, 'یک لینک یک‌بارمصرف ساخته می‌شود؛ هر کس آن را باز کند سرویس مال او می‌شود. لینک اتصال عوض نمی‌شود، پس بعدش از آن استفاده نکنید.', 'ساخت لینک هدیه', () => giveAway(s)), '', 'gift'));
  return add(el('section', 'service'), tile, add(el('div', 'actions'), ...(low ? [renew, link, qr] : [link, renew, qr])), extra.childElementCount ? extra : null, auto);
}
async function giveAway(s) {
  try {
    const {link} = await api('gift', {id: s.id});
    setTimeout(() => sheet('لینک هدیه آماده است', el('p', 'muted', 'این لینک را فقط برای همان دوستتان بفرستید.'), el('div', 'card link', link),
      add(el('div', 'actions'), btn('کپی لینک هدیه', () => copy(link, 'لینک کپی شد'), 'main', 'copy'))), 50);
  } catch (e) { toast(e.code === 'gift' ? 'این سرویس الان قابل هدیه دادن نیست' : why(e), true); return false; }
}
function moreVolume(s) {
  const body = el('div', 'stack'), key = Date.now() + '-' + Math.random().toString(36).slice(2, 8);
  const close = sheet('حجم اضافه برای ' + s.name, el('p', 'muted', `فوری از کیف پول کم می‌شود. موجودی: ${money(data.wallet)}`), body);
  body.append(...data.addons.map(([gb, cost]) => btn(`${num(gb)} گیگ · ${money(cost)}`, () => {
    if (data.wallet < cost) { close(); toast('موجودی کیف پول کافی نیست', true); return go('rewards'); }
    close();
    confirmSheet('خرید حجم اضافه', `${num(gb)} گیگ به قیمت ${money(cost)} از کیف پول خریده شود؟`, 'بله، بخر', async () => {
      try { const r = await api('addon', {id: s.id, gb, key}); toast(r.reason); await refresh(); }
      catch (e) { toast(e.code === 'addon' ? 'حجم اضافه نشد؛ مبلغی کم نشده است' : why(e), true); }
    });
  })));
}
function askRating() {
  const stars = el('div', 'stars');
  const close = sheet('از اتصال راضی هستید؟', el('p', 'muted', 'امتیاز شما کمک می‌کند سرویس بهتر شود.'), stars);
  for (let n = 1; n <= 5; n++) {
    const b = add(tap(el('button'), async () => {
      try { await api('rate', {stars: n}); close(); toast(n > 3 ? 'ممنون از امتیازتان 💛' : 'ثبت شد؛ مشکل را برای ما بنویسید'); if (n <= 3) go('support'); }
      catch (e) { toast(why(e), true); }
    }), el('span', '', '★'));
    b.setAttribute('aria-label', `${num(n)} ستاره`); stars.append(b);
  }
}
function waitingRow(o) {
  return add(el('div', 'row'), icon('clock'), add(el('div', 'grow'), el('div', 'strong clip', o.name), el('div', 'muted', WAITING[o.status] || 'در حال پیگیری')),
    toman(o.amount, 'strong'), o.status === 'awaiting_receipt' && btn('پرداخت', () => payStep(o), 'main'));
}
function shortcuts() {
  const items = [['خرید', 'shop', '#4a72f0', '#2a49c4', () => go('shop')], ['آموزش اتصال', 'bolt', '#2fc6c2', '#0a7f86', connectHelp],
    [data.club ? 'باشگاه' : 'جایزه', 'gift', '#f6b63a', '#d9791a', () => go('rewards')], ['پشتیبانی', 'chat', '#a46cf0', '#6a3fc4', () => go('support')]];
  return add(el('div', 'shortcuts'), ...items.map(([title, glyph, c1, c2, run]) => {
    const mark = add(el('i'), icon(glyph)); mark.style.setProperty('--c1', c1); mark.style.setProperty('--c2', c2);
    return add(tap(el('button'), run), mark, el('span', '', title));
  }));
}
function services() {
  const out = [...notices(), shortcuts()];
  if (data.waiting.length) out.push(add(el('section', 'list'), ...data.waiting.map(waitingRow)),
    add(el('div', 'actions'), btn('پیگیری سفارش در چت', () => chat('mine'))), el('h2', '', data.services.length ? 'سرویس‌های شما' : ''));
  if (data.test) out.push(add(el('section', 'card trial'), icon('bolt'), add(el('div', 'grow'), el('div', 'strong clip', data.test), el('div', 'muted', 'اکانت تست: مصرف، لینک، نام و تمدید')), btn('مدیریت', () => chat('mytrial'))));
  if (data.services.length) out.push(add(el('div', 'stack'), ...data.services.map(serviceCard)));
  else if (!data.test) out.push(empty('card', 'هنوز سرویس فعالی ندارید', data.waiting.length ? 'بعد از تأیید پرداخت، سرویس همین‌جا ظاهر می‌شود.' : 'یک پلن انتخاب کنید؛ لینک اتصال بعد از تأیید پرداخت می‌رسد.',
    btn('دیدن پلن‌ها', () => go('shop'), 'main'), data.trial && btn('اکانت تست رایگان', () => chat('trial'))));
  return out;
}

/* ---------- shop: choose first, then one button ---------- */
let shelf = 'volume', wantedGb = 25, wantedMonths = 1;
const picked = {};
const DAYS = days => days % 30 === 0 ? `${num(days / 30)} ماهه` : `${num(days)} روزه`;
const customPrice = () => Math.floor(wantedGb * data.gb_price * (wantedMonths + 2) / 3);
const onShelf = () => data.plans.filter(p => shelf === 'volume' ? p.category !== 'unlimited' : p.category === 'unlimited');
const seats = p => { const parts = p.name.split(' · '); return parts.slice(1).join(' · ') || parts[0]; };
const chosen = plans => plans.find(p => p.id === picked[shelf]) || plans[0];
const same = plans => new Set(plans.map(p => p.days)).size === 1;
function planRow(p, plans) {
  const on = p === chosen(plans), row = el('button', 'plan' + (on ? ' on' : '')), wide = shelf === 'unlimited';
  const most = Math.max(...plans.map(x => x.volume));
  const text = wide ? add(el('span', 'grow'), el('div', 'strong', seats(p)), el('div', 'muted', same(plans) ? 'حجم نامحدود' : 'حجم نامحدود، ' + DAYS(p.days)))
    : add(el('span', 'grow'), add(figure('div', 'name', num(p.volume), 'گیگ')), meter(p.volume / most, false, 10));
  add(row, el('span', 'radio'), wide && add(el('span', 'who'), icon(seats(p).includes('بدون') ? 'endless' : seats(p).includes('دو') ? 'users' : 'user')), text, toman(p.price));
  row.setAttribute('role', 'radio'); row.setAttribute('aria-checked', on);
  return tap(row, () => { picked[shelf] = p.id; show('shop'); });
}
function builder() {
  const amount = el('input'), slider = el('input', 'range');
  amount.inputMode = 'numeric'; amount.maxLength = 4; amount.setAttribute('aria-label', 'حجم به گیگابایت');
  slider.type = 'range'; slider.min = 5; slider.max = 200; slider.step = 5; slider.setAttribute('aria-label', 'حجم');
  const paint = typing => {
    if (!typing) amount.value = num(wantedGb);
    slider.value = wantedGb; slider.style.setProperty('--at', (Math.min(200, Math.max(5, wantedGb)) - 5) / 195 * 100 + '%');
    dock();
  };
  const set = (value, typing) => { wantedGb = Math.min(1000, Math.max(1, value || 1)); paint(typing); };
  slider.oninput = () => { set(+slider.value); tg.HapticFeedback?.selectionChanged(); };
  amount.oninput = () => set(parseInt(latin(amount.value), 10), true);
  amount.onchange = () => paint(); amount.onfocus = () => amount.select();
  const months = add(el('div', 'seg'), ...[1, 2, 4].map(m => segButton(`${num(m)} ماهه`, m === wantedMonths, () => { wantedMonths = m; show('shop'); })));
  requestAnimationFrame(() => paint());
  return add(el('section', 'card'), add(el('div', 'amount'), iconBtn('۵ گیگ کمتر', 'minus', () => set(wantedGb - 5)),
      add(el('label'), amount, el('span', '', 'گیگابایت برای کل مدت')), iconBtn('۵ گیگ بیشتر', 'plus', () => set(wantedGb + 5))),
    slider, add(el('div', 'ends muted'), el('span', '', num(5)), el('span', '', num(200))), el('div', 'field-name', 'مدت'), months);
}
function segButton(title, on, run) { const b = tap(el('button', on ? 'on' : '', title), run); b.setAttribute('aria-pressed', on); return b; }
function shop() {
  const out = [...notices()];
  if (data.trial) out.push(add(el('section', 'card trial'), icon('gift'), add(el('div', 'grow'), el('div', 'strong', 'اول رایگان امتحان کنید'), el('div', 'muted', 'اکانت تست یک‌روزه')),
    btn('دریافت', () => chat('trial'))));
  out.push(add(el('div', 'seg'), ...[['volume', 'حجمی'], ['unlimited', 'نامحدود'], ['custom', 'دلخواه']].map(([key, title]) =>
    segButton(title, key === shelf, () => { shelf = key; show('shop'); }))));
  if (shelf === 'custom') return [...out, add(el('div', 'plans'), builder()), el('p', 'muted note', 'عدد را هم می‌توانید مستقیم بنویسید، تا ۱٬۰۰۰ گیگ.')];
  const plans = onShelf();
  if (!plans.length) return [...out, add(el('div', 'plans'), empty('shop', 'فعلاً پلنی در این دسته نیست', 'پلن دلخواه را خودتان بسازید.',
    btn('ساخت پلن دلخواه', () => { shelf = 'custom'; show('shop'); }, 'main')))];
  const list = add(el('div', 'plans'), ...plans.map(p => planRow(p, plans)));
  list.setAttribute('role', 'radiogroup'); list.setAttribute('aria-label', 'پلن‌ها');
  return [...out, list, el('p', 'muted note', `${same(plans) ? 'همهٔ پلن‌ها ' + DAYS(plans[0].days) + ' هستند. ' : ''}زمان از اولین اتصال حساب می‌شود.`)];
}
function dock() {
  const box = $('dock'), on = tab === 'shop' && (shelf === 'custom' || onShelf().length);
  $('wrap').classList.toggle('docked', !!on);
  if (!on) { box.className = ''; box.replaceChildren(); return; }
  const custom = shelf === 'custom', plan = custom ? null : chosen(onShelf());
  const title = custom ? `${num(wantedGb)} گیگ، ${num(wantedMonths)} ماهه` : shelf === 'volume' ? `${num(plan.volume)} گیگ، ${DAYS(plan.days)}` : seats(plan);
  const next = btn('ادامه و پرداخت', () => custom
    ? checkout({volume: wantedGb, months: wantedMonths}, title, customPrice())
    : checkout({plan_id: plan.id}, title, plan.price), 'main');
  next.disabled = !data.sales_open;
  box.className = 'dock';
  box.replaceChildren(add(el('div', 'grow'), el('div', 'muted clip', title), toman(custom ? customPrice() : plan.price)), next);
}

/* ---------- referral and wallet ---------- */
function clubCard() {
  const c = data.club;
  if (!c) return null;
  const out = add(el('section', 'card'), add(el('div', 'row'), icon('star'), add(el('div', 'grow'), el('div', 'strong', c.level ? `${c.level.medal} سطح ${c.level.name}` : 'باشگاه مشتریان'),
    el('div', 'muted', c.level ? `${num(c.level.percent)}٪ تخفیف همیشگی روی خرید و تمدید` : 'با خرید بیشتر، تخفیف همیشگی بگیرید'))));
  if (c.next) out.append(meter(c.spent / c.next.from, false, 14), el('p', 'muted', `${money(c.next.from - c.spent)} خرید دیگر تا ${c.next.medal} ${c.next.name} (${num(c.next.percent)}٪ تخفیف)`));
  out.append(add(el('div', 'levels'), ...c.levels.map(t => add(el('div', c.level && t.from === c.level.from ? 'on' : ''), el('b', '', t.medal + ' ' + t.name), el('span', 'muted', `${num(t.percent)}٪ از ${num(t.from)}`)))));
  return out;
}
function weeklyRow() {
  if (data.weekly === null) return null;
  return add(el('section', 'card row'), add(el('div', 'grow'), el('div', 'strong', 'گزارش هفتگی مصرف'), el('div', 'muted', 'فقط وقتی از سرویس استفاده کرده باشید')),
    toggle('گزارش هفتگی', data.weekly, async on => { try { await api('weekly', {on}); await refresh(); } catch (e) { toast(why(e), true); } }));
}
function rewards() {
  const r = data.referral, sample = data.plans.filter(p => p.category !== 'unlimited').at(-1);
  const hero = add(el('section', 'tile'), add(el('div', 'reward'), el('div', 'percent', '۲۰٪'),
    add(el('div', 'grow'), el('h1', '', 'دعوت دوستان (دریافت جایزه)'), el('div', 'muted', 'از هر خرید و تمدید دوستانتان، ۲۰٪ مبلغ به کیف پول شما می‌آید.'))));
  if (r.link) hero.append(el('div', 'link', r.link), add(el('div', 'actions'),
    btn('فرستادن برای دوستان', () => {
      const url = 'https://t.me/share/url?url=' + encodeURIComponent(r.link) + '&text=' + encodeURIComponent('با این لینک وارد بات AF VPN شو:');
      tg.openTelegramLink ? tg.openTelegramLink(url) : window.open(url, '_blank', 'noopener');
    }, 'gold', 'send'), iconBtn('کپی لینک دعوت', 'copy', () => copy(r.link, 'لینک دعوت کپی شد'))));
  else hero.append(el('p', 'muted', 'لینک دعوت الان در دسترس نیست؛ کمی بعد دوباره باز کنید.'));
  const balance = add(el('section', 'card row'), icon('wallet'), add(el('div', 'grow'), el('div', 'muted', 'موجودی کیف پول'), toman(data.wallet)),
    btn('افزایش موجودی', () => chat('wallet')));
  return [clubCard(), hero, add(el('section', 'pair'), add(el('div'), el('span', 'muted', 'دوستان دعوت‌شده'), figure('b', '', num(r.members), 'نفر')),
      add(el('div'), el('span', 'muted', 'جایزهٔ دریافت‌شده'), toman(r.earned, '', 'b'))),
    el('h2', '', 'جایزه چطور می‌رسد؟'), add(el('section', 'card'), add(el('ol', 'steps'),
      el('li', '', 'لینک را برای دوستتان بفرستید تا با آن وارد بات شود.'), el('li', '', 'دوستتان سرویس می‌خرد یا تمدید می‌کند.'),
      el('li', '', 'بعد از تحویل، ۲۰٪ مبلغ خودکار به کیف پول شما اضافه می‌شود.')),
      sample && el('p', 'muted', `نمونه: از خرید ${num(sample.volume)} گیگ، ${money(Math.floor(sample.price / 5))} به شما می‌رسد.`)),
    el('h2', '', 'کیف پول'), balance, el('p', 'muted note', 'با موجودی کیف پول می‌توانید سرویس بخرید؛ در مرحلهٔ پرداخت، «کیف پول» را انتخاب کنید.'),
    data.weekly !== null && el('h2', '', 'تنظیمات من'), weeklyRow()];
}

/* ---------- support ---------- */
let thread = null, draft = '';
async function loadThread() {
  const before = JSON.stringify(thread);
  try { thread = await api('support'); } catch (e) { thread = thread || {messages: [], faq: [], failed: true}; }
  // Redrawing only when something changed keeps an opened answer open.
  if (tab === 'support' && JSON.stringify(thread) !== before) show('support');
}
const bubble = (m, mine) => add(el('div', 'bubble' + (mine ? ' me' : ''), (m.photo ? '[عکس، در چت بات] ' : '') + m.body), el('small', '', date(m.created_at)));
function support() {
  if (!thread) { loadThread(); return [el('div', 'skel'), el('div', 'skel')]; }
  if (thread.failed) return [empty('warn', 'گفتگو باز نشد', 'اتصال اینترنت را بررسی کنید.', btn('تلاش دوباره', async () => { thread = null; await loadThread(); }, 'main'))];
  const faq = add(el('section', 'list'), ...thread.faq.map(f => add(el('details'), add(el('summary'), el('span', '', f.title.replace(/^[^\u0600-\u06FF]+/, '')), icon('next')),
    add(el('ul', 'tips'), ...f.steps.map(step => el('li', '', step))))));
  const chatBox = el('div', 'chat');
  chatBox.append(...(thread.messages.length ? thread.messages.map(m => bubble(m, m.direction === 'buyer'))
    : [el('p', 'muted', 'سؤالتان را بنویسید. پاسخ همین‌جا و در چت بات می‌آید.')]));
  requestAnimationFrame(() => chatBox.scrollTop = chatBox.scrollHeight);
  const input = el('textarea'); input.rows = 2; input.maxLength = 3000; input.placeholder = 'پیام شما'; input.setAttribute('aria-label', 'پیام شما');
  input.value = draft; input.oninput = () => draft = input.value;
  const send = iconBtn('فرستادن پیام', 'send', async () => {
    if (!draft.trim()) return input.focus();
    try { thread = {...thread, ...await api('support', {text: draft})}; draft = ''; toast('پیام رسید'); show('support'); }
    catch (e) { toast(why(e), true); }
  });
  send.classList.add('main');
  return [el('h2', '', 'پاسخ‌های سریع'), faq, el('h2', '', 'گفتگو با پشتیبانی'),
    add(el('section', 'card'), chatBox, add(el('div', 'composer'), input, send))];
}
// New answers appear while the page is open, without disturbing someone who is typing.
setInterval(() => { if (tab === 'support' && thread && !document.hidden && document.activeElement?.tagName !== 'TEXTAREA') loadThread(); }, 15000);

/* ---------- owners ---------- */
const stat = (label, value) => add(el('div'), el('span', 'muted', label), value instanceof Node ? value : el('b', '', value));
function chart() {
  const totals = {}, bars = el('div', 'bars'), head = el('div', 'row');
  data.finance.days.forEach(d => totals[d.day] = d.total);
  const max = Math.max(1, ...data.finance.days.map(d => d.total)), day = i => new Date(Date.now() - i * 864e5);
  const label = d => d.toLocaleDateString('fa-IR', {month: 'long', day: 'numeric', timeZone: 'UTC'});
  const pick = (d, value, node) => {
    bars.querySelector('.on')?.classList.remove('on'); node.classList.add('on');
    head.replaceChildren(el('span', 'muted grow', label(d)), toman(value));
  };
  for (let i = 13; i >= 0; i--) {
    const d = day(i), value = totals[d.toISOString().slice(0, 10)] || 0, node = tap(el('button', value ? 'has' : ''), () => pick(d, value, node)), fill = el('i');
    fill.style.height = Math.max(3, value / max * 100) + '%'; node.append(fill);
    node.setAttribute('aria-label', `${label(d)}: ${money(value)}`); bars.append(node);
    if (!i) pick(d, value, node);
  }
  return add(el('section', 'card'), head, bars, add(el('div', 'ends ltr muted'), el('span', '', label(day(13))), el('span', '', label(day(0)))));
}
function switchRow(title, hint, on, key) {
  const set = value => act({op: 'set', key, value}, `${title} ${value ? 'روشن' : 'خاموش'} شد`);
  return add(el('div', 'row'), add(el('div', 'grow'), el('div', 'strong', title), el('div', 'muted', hint)),
    toggle(title, on, value => key === 'sales_open' && !value
      ? confirmSheet('بستن فروش', 'خرید، تمدید و شارژ کیف پول برای همهٔ مشتری‌ها بسته می‌شود. سرویس‌های فعلی کار می‌کنند.', 'فروش را ببند', () => set(false), 'danger') : set(value)));
}
const unanswered = () => admin.tickets.filter(t => t.direction !== 'admin').length;
function statusPicker(current) {
  return add(el('div', 'actions'), ...[['ok', '🟢 عادی'], ['degraded', '🟡 اختلال'], ['down', '🔴 قطع']].map(([value, label]) =>
    btn(label, () => act({op: 'set', key: 'service_status', value}, 'وضعیت سرویس ثبت شد'), value === current ? 'main' : '')));
}
function goSection(key) { section = key; show('admin'); scrollTo(0, 0); }
function dashboard() {
  const c = admin.counts, s = admin.settings, f = data.finance;
  const today = f.days.find(d => d.day === new Date().toISOString().slice(0, 10))?.total || 0;
  const job = (count, text, key) => count ? add(tap(el('button', 'todo'), () => goSection(key)), el('span', 'grow', `${num(count)} ${text}`), icon('next')) : null;
  const small = (label, value) => add(el('div'), el('span', 'muted', label), value);
  const hero = add(el('section', 'tile hero'), el('div', 'muted', 'فروش کارتی امروز'), figure('b', 'big', num(today), 'تومان'),
    el('div', 'muted', `${num(c.today)} خرید امروز`), add(el('div', 'kpi'), small('سود تا امروز', toman(f.profit, '', 'b')), small('سهم من', toman(f.mine, '', 'b'))));
  const quick = (label, glyph, run) => btn(label, run, '', glyph);
  return [job(admin.receipts.length, 'رسید منتظر بررسی', 'receipts'), job(admin.todo.length, 'تحویل ناتمام', 'receipts'), job(unanswered(), 'تیکت منتظر پاسخ', 'tickets'), hero,
    add(el('div', 'quick'), quick('کد تخفیف', 'tag', () => { goSection('codes'); addCode(); }), quick('پیام همگانی', 'send', () => goSection('send')), quick('پلن تازه', 'plus', () => editPlan())),
    el('h2', '', 'وضعیت سرویس (مشتری‌ها می‌بینند)'), statusPicker(s.service_status),
    el('h2', '', 'فروشگاه'), add(el('div', 'list'), switchRow('فروش', s.sales_open ? 'مشتری‌ها می‌توانند خرید کنند' : 'خرید و تمدید بسته است', s.sales_open, 'sales_open'),
      switchRow('اکانت تست', `${num(s.trial_mb)} مگابایت، یک‌روزه`, s.trial_on, 'trial_on')),
    el('h2', '', 'نگاه کلی'), add(el('div', 'stats'), stat('کاربران', num(c.users)), stat('سرویس تحویل‌شده', num(c.services)), stat('اکانت تست داده‌شده', num(c.trials)),
      admin.rating && stat('امتیاز اتصال', admin.rating.count ? `${num(admin.rating.average, 1)} از ۵ (${num(admin.rating.count)} نفر)` : 'هنوز نظری نیست'),
      stat('منتظر تسویه', toman(f.pending, '', 'b'))),
    el('h2', '', 'فروش کارتی ۱۴ روز اخیر'), chart()];
}
function decide(item, decision) {
  const run = () => act({op: 'decide', kind: item.kind, id: item.id, decision}, decision === 'approve' ? 'پرداخت تأیید شد' : 'رسید رد شد');
  if (decision === 'approve') confirmSheet('تأیید پرداخت', `آیا واریز ${money(item.amount)} را در حساب بانکی دیده‌اید؟ تصویر رسید به‌تنهایی کافی نیست.`, 'بله، واریز را دیدم', run);
  else confirmSheet('رد رسید', 'رسید رد می‌شود و به مشتری خبر داده می‌شود.', 'رد رسید', run, 'danger');
}
async function showReceipt(item) {
  try {
    const result = await api('admin', {op: 'receipt', kind: item.kind, id: item.id});
    const img = el('img', 'receipt'); img.src = result.image; img.alt = 'رسید';
    sheet('رسید ' + money(item.amount), img);
  } catch (e) { toast('تصویر رسید باز نشد', true); }
}
const who = item => (item.name ? item.name + '، ' : '') + 'کاربر ' + item.user;
function receipts() {
  if (!admin.receipts.length && !admin.todo.length) return [empty('check', 'چیزی منتظر بررسی نیست', 'رسید تازه همین‌جا و در چت بات خبر داده می‌شود.')];
  const out = [];
  if (admin.receipts.length) out.push(el('h2', '', 'رسیدهای منتظر بررسی'), add(el('div', 'stack two'), ...admin.receipts.map(item =>
    add(el('section', 'card'), add(el('div', 'row'), el('div', 'grow strong clip', item.title), toman(item.amount)),
      el('div', 'muted', who(item)), el('div', 'muted', date(item.created_at)),
      add(el('div', 'actions'), btn('دیدن رسید', () => showReceipt(item))),
      add(el('div', 'actions'), btn('تأیید', () => decide(item, 'approve'), 'main'), btn('رد', () => decide(item, 'reject'), 'bad'))))));
  if (admin.todo.length) out.push(el('h2', '', 'تحویل‌های ناتمام'), add(el('div', 'stack two'), ...admin.todo.map(item => {
    const actions = el('div', 'actions');
    if (item.kind === 'delivery') actions.append(btn('تحویل دوباره', () => act({op: 'deliver', id: item.id}, 'درخواست تحویل فرستاده شد'), 'main'));
    else actions.append(btn('تمدید خودکار', () => act({op: 'renewal_retry', id: item.id}, 'درخواست تمدید فرستاده شد'), 'main'),
      btn('دستی تمدید کردم', () => confirmSheet('تمدید دستی', 'آیا حجم و زمان را واقعاً در پنل افزایش داده‌اید؟', 'بله، تمدید کردم', () => act({op: 'renewal_done', id: item.id}, 'تمدید ثبت شد'))));
    return add(el('section', 'card'), el('div', 'strong', item.title), el('div', 'muted', who(item)), actions);
  })));
  return out;
}
function editPlan(plan) {
  const p = plan || {id: null, name: '', price: '', days: 30, volume: 10, category: 'volume', active: 1};
  const [nameBox, name] = field('نام', p.name), [priceBox, price] = field('قیمت (تومان)', p.price, 'money');
  const [daysBox, days] = field('مدت (روز)', p.days, 'number'), [volumeBox, volume] = field('حجم (گیگ)', p.volume, 'number');
  const select = el('select');
  for (const [value, title] of [['volume', 'حجمی'], ['unlimited', 'نامحدود'], ['legacy', 'سایر']]) {
    const option = el('option', '', title); option.value = value; select.append(option);
  }
  select.value = p.category; select.onchange = () => volumeBox.hidden = select.value === 'unlimited'; select.onchange();
  const actions = el('div', 'actions');
  const close = sheet(plan ? 'ویرایش پلن' : 'پلن تازه', nameBox, add(el('label', '', 'نوع'), select), priceBox, daysBox, volumeBox, actions);
  actions.append(btn('ذخیره', async () => {
    if (await act({op: 'plan', plan: {id: p.id, name: name.value, price: latin(price.value), days: latin(days.value), volume: latin(volume.value),
      category: select.value, active: !!p.active}}, 'پلن ذخیره شد')) close();
  }, 'main'));
}
const offer = c => c.fixed_toman ? `${money(c.fixed_toman)} تخفیف` : `${num(c.percent)}٪ تخفیف` + (c.cap_toman ? ` تا ${money(c.cap_toman)}` : '');
function codeCard(c) {
  const rules = [c.min_toman && `خرید از ${money(c.min_toman)}`, c.first_only && 'فقط اولین خرید', c.expires_at && 'تا ' + date(c.expires_at)].filter(Boolean);
  const link = admin.bot_link && `${admin.bot_link}?start=code_${c.code}`;
  return add(el('section', 'card' + (c.active ? '' : ' off-plan')),
    add(el('div', 'row'), add(el('div', 'grow'), el('div', 'strong', c.code), el('div', 'muted', offer(c))),
      toggle(c.code, !!c.active, on => act({op: 'code_state', code: c.code, on}, on ? 'کد روشن شد' : 'کد خاموش شد'))),
    rules.length ? el('div', 'muted', rules.join('، ')) : null, meter(c.used / c.max_uses, false, 10),
    el('div', 'muted', `${num(c.used)} از ${num(c.max_uses)} استفاده، فروش ${money(c.sales)}، تخفیف داده‌شده ${money(c.given)}`),
    !!c.active && add(el('div', 'actions'),
      link && btn('کپی لینک کد', () => copy(link, 'لینک کپی شد'), '', 'copy'),
      btn('اعلام به مشتری‌ها', () => {
        message = `🎁 ${offer(c)} با کد ${c.code}` + (link ? `\n${link}` : ''); section = 'send'; show('admin'); scrollTo(0, 0);
      }, '', 'send')));
}
function addCode() {
  let kind = 'percent', first = false;
  const [codeBox, code] = field('کد (خالی بگذارید تا خودکار ساخته شود)', ''), [valueBox, value] = field('درصد تخفیف', 20, 'number');
  const [capBox, cap] = field('سقف تخفیف به تومان (۰ یعنی بدون سقف)', 0, 'money'), [minBox, min] = field('حداقل مبلغ خرید (۰ یعنی آزاد)', 0, 'money');
  const [usesBox, uses] = field('حداکثر تعداد استفاده', 50, 'number'), [daysBox, days] = field('مهلت به روز (۰ یعنی بدون مهلت)', 7, 'number');
  const kinds = el('div', 'seg'), paint = () => {
    kinds.replaceChildren(...[['percent', 'درصدی'], ['fixed', 'مبلغ ثابت']].map(([key, label]) => segButton(label, key === kind, () => {
      kind = key; value.value = key === 'percent' ? 20 : 20000; paint();
    })));
    valueBox.firstChild.textContent = kind === 'percent' ? 'درصد تخفیف (تا ۹۰)' : 'مبلغ تخفیف به تومان';
    capBox.hidden = kind !== 'percent';
  };
  paint();
  const firstRow = el('div', 'row'), paintFirst = () => firstRow.replaceChildren(add(el('div', 'grow'), el('div', 'strong', 'فقط اولین خرید'), el('div', 'muted', 'برای جذب مشتری تازه')),
    toggle('فقط اولین خرید', first, on => { first = on; paintFirst(); }));
  paintFirst();
  const actions = el('div', 'actions'), close = sheet('کد تخفیف تازه', codeBox, kinds, valueBox, capBox, minBox, usesBox, daysBox, firstRow, actions);
  code.dir = 'ltr'; code.maxLength = 24;
  actions.append(btn('ساخت کد', async () => {
    const amount = latin(value.value);
    if (await act({op: 'code_save', code: code.value, percent: kind === 'percent' ? amount : 0, fixed_toman: kind === 'fixed' ? amount : 0,
      cap_toman: kind === 'percent' ? latin(cap.value) : 0, min_toman: latin(min.value), first_only: first, max_uses: latin(uses.value), days: latin(days.value)}, 'کد ساخته شد')) close();
  }, 'main'));
}
function plans() {
  const row = p => add(el('div', 'row' + (p.active ? '' : ' off-plan')),
    add(tap(el('button', 'press grow'), () => editPlan(p)), add(el('span', 'grow'),
      el('div', 'strong', p.category === 'unlimited' ? seats(p) : p.category === 'volume' ? num(p.volume) + ' گیگ' : p.name),
      el('div', 'muted', `${money(p.price)}، ${DAYS(p.days)}`)), icon('next')),
    toggle(p.name, !!p.active, value => act({op: 'plan', plan: {...p, active: value}}, value ? 'پلن روشن شد' : 'پلن خاموش شد')));
  const live = admin.plans.filter(p => p.active), off = admin.plans.filter(p => !p.active);
  const group = (title, list) => list.length ? [el('h2', '', title), add(el('div', 'list'), ...list.map(row))] : [];
  return [btn('پلن تازه', () => editPlan(), 'main', 'plus'),
    ...group('حجمی', live.filter(p => p.category !== 'unlimited')), ...group('نامحدود', live.filter(p => p.category === 'unlimited')),
    !live.length && empty('shop', 'هیچ پلنی روشن نیست', 'مشتری‌ها فقط پلن دلخواه را می‌بینند.'), ...group('خاموش', off)];
}
function codes() {
  return [btn('کد تازه', addCode, 'main', 'plus'), el('h2', '', 'کدهای تخفیف'),
    admin.codes.length ? add(el('div', 'stack two'), ...admin.codes.map(codeCard)) : empty('tag', 'هنوز کدی نساخته‌اید', 'با یک کد تخفیف، مشتری تازه بیاورید یا قدیمی‌ها را برگردانید.')];
}
function editSetting(key, title, value, type) {
  const [box, input] = field(title, value, type), actions = el('div', 'actions');
  const close = sheet(title, box, actions);
  actions.append(btn('ذخیره', async () => { if (await act({op: 'set', key, value: type === 'number' || type === 'money' ? latin(input.value) : input.value}, title + ' ذخیره شد')) close(); }, 'main'));
}
function settings() {
  const s = admin.settings;
  const item = (key, title, value, shown, type) => add(el('div', 'row'),
    add(tap(el('button', 'press grow'), () => editSetting(key, title, value, type)), add(el('span', 'grow'), el('div', 'muted', title), el('div', 'strong', shown)), icon('next')));
  const card = el('bdi', '', s.card_number.replace(/(\d{4})(?=\d)/g, '$1 ')); card.dir = 'ltr';
  const cardRow = item('card_number', 'شماره کارت', s.card_number, ''); cardRow.querySelector('.strong').append(card);
  return [el('h2', '', 'دریافت وجه'), add(el('div', 'list'), cardRow, item('card_holder', 'نام صاحب کارت', s.card_holder, s.card_holder)),
    el('h2', '', 'فروش'), add(el('div', 'list'), switchRow('فروش', 'خرید، تمدید و شارژ کیف پول', s.sales_open, 'sales_open'),
      item('notice', 'اطلاعیهٔ بالای منو', s.notice, s.notice || 'بدون اطلاعیه', 'area'),
      item('custom_gb_price', 'قیمت هر گیگ پلن دلخواه', s.custom_gb_price, money(s.custom_gb_price), 'money'),
      item('cost_per_gb', 'هزینهٔ خرید هر گیگ', s.cost_per_gb, money(s.cost_per_gb), 'money')),
    el('h2', '', 'اکانت تست'), add(el('div', 'list'), switchRow('اکانت تست', s.panel ? 'هر کاربر یک بار' : 'پنل وصل نیست', s.trial_on, 'trial_on'),
      item('trial_mb', 'حجم اکانت تست', s.trial_mb, num(s.trial_mb) + ' مگابایت', 'number')),
    admin.log.length && el('h2', '', 'آخرین تغییرات'), admin.log.length && add(el('div', 'list'), ...admin.log.map(l =>
      add(el('div'), el('div', '', l.detail), el('div', 'muted', `${date(l.created_at)}، مدیر ${l.admin_id}`))))];
}
function addEntry(kind) {
  const [amountBox, amount] = field('مبلغ (تومان)', '', 'money'), [titleBox, title] = field('توضیح', ''), actions = el('div', 'actions');
  const label = kind === 'expense' ? 'ثبت هزینه' : 'ثبت تسویه', close = sheet(label, amountBox, titleBox, actions);
  actions.append(btn(label, async () => { if (await act({op: 'entry', kind, amount: latin(amount.value), title: title.value}, kind === 'expense' ? 'هزینه ثبت شد' : 'تسویه ثبت شد')) close(); }, 'main'));
}
function finance() {
  const f = data.finance, line = (label, value, cls) => add(el('div', cls || ''), el('span', '', label), toman(value, '', 'b'));
  return [el('h2', '', 'سود تا امروز'), add(el('section', 'list ledger'), line('درآمد', f.income), line('هزینهٔ ترافیک', -f.traffic), line('هزینه‌های دیگر', -f.expenses), line('سود', f.profit, 'total')),
    el('h2', '', 'تسویه با شریک'), add(el('section', 'list ledger'), line('تسویه‌شده', f.settled), line('منتظر تسویه', f.pending, 'total')),
    add(el('div', 'actions'), btn('ثبت هزینه', () => addEntry('expense')), btn('ثبت تسویه', () => addEntry('settlement'), 'main')),
    el('h2', '', 'فروش کارتی ۱۴ روز اخیر'), chart(), el('h2', '', 'آخرین ثبت‌ها'),
    admin.entries.length ? add(el('div', 'list'), ...admin.entries.map(e => add(el('div', 'row'),
      add(el('div', 'grow'), el('div', 'strong clip', e.title), el('div', 'muted', `${e.kind === 'expense' ? 'هزینه' : 'تسویه'}، ${money(e.amount)}، ${date(e.created_at)}`)),
      btn('ابطال', () => confirmSheet('ابطال ثبت', `${e.title}، ${money(e.amount)}`, 'ابطال ثبت', () => act({op: 'void', id: e.id}, 'ثبت باطل شد'), 'danger'), 'bad'))))
      : empty('wallet', 'هنوز چیزی ثبت نشده', 'هزینه‌ها و تسویه‌ها اینجا فهرست می‌شوند.')];
}
async function openTicket(t) {
  let messages;
  try { messages = (await api('admin', {op: 'ticket', id: t.id})).messages; }
  catch (e) { return toast(why(e), true); }
  const [box, input] = field('پاسخ', '', 'area'), actions = el('div', 'actions'), log = add(el('div', 'chat'), ...messages.map(m => bubble(m, m.direction === 'admin')));
  const close = sheet('کاربر ' + t.user, log, box, actions);
  log.scrollTop = log.scrollHeight;
  actions.append(btn('ارسال پاسخ', async () => { if (!input.value.trim()) return input.focus(); if (await act({op: 'reply', id: t.id, text: input.value}, 'پاسخ ارسال شد')) close(); }, 'main'),
    btn('پایان گفتگو', async () => { if (await act({op: 'close', id: t.id}, 'گفتگو بسته شد')) close(); }, 'bad'));
}
function tickets() {
  if (!admin.tickets.length) return [empty('chat', 'تیکت بازی نیست', 'پیام مشتری‌ها اینجا می‌آید.')];
  const rows = [...admin.tickets].sort((a, b) => (a.direction === 'admin') - (b.direction === 'admin'));
  return [add(el('div', 'list'), ...rows.map(t => {
    const pill = el('span', 'pill', t.direction === 'admin' ? 'پاسخ داده شده' : 'منتظر پاسخ'); pill.style.setProperty('--dot', t.direction === 'admin' ? 'var(--turq)' : 'var(--saffron)');
    return add(el('div', 'row'), add(el('div', 'grow'), el('div', 'strong', 'کاربر ' + t.user), el('div', 'muted clip', t.last || ''), pill), btn('باز کردن', () => openTicket(t)));
  }))];
}
let people = null, term = '', outbox = null, message = '', segment = 'all';
async function loadPeople() {
  try { people = (await api('admin', {op: 'users', term})).users; } catch (e) { people = []; toast(why(e), true); }
  if (tab === 'admin' && section === 'users') show('admin');
}
async function openUser(id) {
  let u;
  try { u = await api('admin', {op: 'user', id}); } catch (e) { return toast(why(e), true); }
  const body = el('div', 'stack');
  const close = sheet(personName(u), body);
  const paint = () => {
    const [giftBox, gift] = field('هدیه به کیف پول (تومان)', '', 'money');
    body.replaceChildren(el('bdi', 'muted', u.username ? `@${u.username} · ${u.id}` : String(u.id)), add(el('div', 'stats'), stat('کیف پول', toman(u.balance, '', 'b')), stat('خرید موفق', num(u.purchases)), stat('دعوت‌شده', num(u.invited))),
      ...(u.owner ? resellerBox(u, paint) : []), giftBox, btn('دادن هدیه', async () => {
        try { u = await api('admin', {op: 'gift', id: u.id, amount: latin(gift.value)}); toast('هدیه ثبت شد'); paint(); } catch (e) { toast(why(e), true); }
      }, 'main'),
      btn(u.blocked ? 'رفع مسدودی' : 'مسدود کردن', () => confirmSheet(u.blocked ? 'رفع مسدودی' : 'مسدود کردن کاربر',
        u.blocked ? 'کاربر دوباره می‌تواند از بات استفاده کند.' : 'کاربر دیگر نمی‌تواند از بات و مینی‌اپ استفاده کند.', 'تأیید',
        async () => { try { u = await api('admin', {op: 'block', id: u.id, blocked: !u.blocked}); paint(); } catch (e) { toast(why(e), true); return false; } }, 'danger'), 'bad'),
      u.orders.length ? add(el('div', 'list'), ...u.orders.map(o => add(el('div'), el('div', 'strong', o.name),
        el('div', 'muted', `${money(o.amount)}، ${WAITING[o.status] || ({delivered: 'تحویل شده', rejected: 'رد شده', cancelled: 'لغو شده'})[o.status] || o.status}، ${date(o.created_at)}`))))
        : el('p', 'muted', 'هنوز خریدی ندارد.'));
  };
  paint();
}
function resellerBox(u, paint) {
  const [box, input] = field('تخفیف نمایندگی (٪، صفر یعنی نماینده نیست)', u.reseller || 0, 'number');
  return [box, btn(u.reseller ? 'ذخیرهٔ تخفیف نماینده' : 'نماینده کردن', async () => {
    try { u.reseller = (await api('admin', {op: 'reseller', id: u.id, percent: Number(latin(input.value)) || 0})).percent; toast('ثبت شد'); paint(); }
    catch (e) { toast(why(e), true); }
  })];
}
const personName = u => u.name || (u.username ? '@' + u.username : 'کاربر ' + u.id);
function users() {
  const [box, input] = field('اسم، یوزرنیم، آیدی، کد سفارش یا نام سرویس', term);
  input.onkeydown = e => { if (e.key === 'Enter') { term = input.value; people = null; show('admin'); } };
  const search = btn('جستجو', () => { term = input.value; people = null; show('admin'); }, 'main');
  if (!people) { loadPeople(); return [box, add(el('div', 'actions'), search), el('div', 'skel')]; }
  return [box, add(el('div', 'actions'), search), el('h2', '', term ? 'نتیجه' : 'تازه‌ترین کاربران'),
    people.length ? add(el('div', 'list'), ...people.map(u => add(el('div', 'row'), add(el('div', 'grow'), el('div', 'strong clip', personName(u)),
      el('bdi', 'muted', u.username ? `@${u.username} · ${u.id}` : String(u.id)),
      el('div', 'muted', `${num(u.purchases)} خرید، کیف پول ${money(u.balance)}${u.blocked ? '، مسدود' : ''}`)), btn('دیدن', () => openUser(u.id)))))
      : empty('users', 'کاربری پیدا نشد')];
}
async function loadOutbox() {
  try { outbox = await api('admin', {op: 'broadcasts'}); } catch (e) { outbox = {segments: [], recent: []}; toast(why(e), true); }
  if (tab === 'admin' && section === 'send') show('admin');
}
function announce() {
  if (!outbox) { loadOutbox(); return [el('div', 'skel')]; }
  const select = el('select');
  for (const s of outbox.segments) { const o = el('option', '', `${s.title} (${num(s.size)} نفر)`); o.value = s.key; select.append(o); }
  select.value = segment; select.onchange = () => segment = select.value;
  const [box, input] = field('متن پیام', message, 'area'); input.maxLength = 1000; input.oninput = () => message = input.value;
  return [add(el('label', '', 'گیرندگان'), select), box, add(el('div', 'actions'), btn('ارسال پیام', () => {
      if (!message.trim()) return input.focus();
      const size = outbox.segments.find(s => s.key === segment)?.size || 0;
      confirmSheet('ارسال پیام همگانی', `این پیام برای ${num(size)} نفر فرستاده می‌شود و قابل برگشت نیست.`, 'بفرست', async () => {
        try { outbox = await api('admin', {op: 'broadcast', segment, text: message}); message = ''; toast('در صف ارسال قرار گرفت'); show('admin'); }
        catch (e) { toast(why(e), true); return false; }
      });
    }, 'main')),
    outbox.recent.length && el('h2', '', 'پیام‌های اخیر'), outbox.recent.length && add(el('div', 'list'), ...outbox.recent.map(b =>
      add(el('div'), el('div', 'clip', b.body), el('div', 'muted', `${num(b.sent)} از ${num(b.total)} فرستاده شد${b.failed ? `، ${num(b.failed)} ناموفق` : ''}، ${date(b.created_at)}`))))];
}
const DAYS_OF_WEEK = [[5, 'شنبه'], [6, 'یکشنبه'], [0, 'دوشنبه'], [1, 'سه‌شنبه'], [2, 'چهارشنبه'], [3, 'پنج‌شنبه'], [4, 'جمعه']];
const saveGrowth = (settings, done) => act({op: 'growth', settings}, done || 'ذخیره شد');
function editNumbers(title, note, fields, done) {
  const boxes = fields.map(([key, label, value, type]) => [key, ...field(label, value, type || 'number')]), actions = el('div', 'actions');
  const close = sheet(title, el('p', 'muted', note), ...boxes.map(b => b[1]), actions);
  actions.append(btn('ذخیره', async () => { if (await saveGrowth(Object.fromEntries(boxes.map(([key, , input]) => [key, latin(input.value)])), done)) close(); }, 'main'));
}
function editTier(tiers, index) {
  const t = index < 0 ? {name: '', from: '', percent: 5} : tiers[index];
  const [nameBox, name] = field('نام سطح', t.name), [fromBox, from] = field('از مجموع خرید (تومان)', t.from, 'money'), [percentBox, percent] = field('درصد تخفیف (تا ۵۰)', t.percent, 'number');
  const actions = el('div', 'actions'), close = sheet(index < 0 ? 'سطح تازه' : 'ویرایش سطح', nameBox, fromBox, percentBox, actions);
  const rest = tiers.filter((_, i) => i !== index);
  actions.append(btn('ذخیره', async () => { if (await saveGrowth({tiers: [...rest, {name: name.value, from: latin(from.value), percent: latin(percent.value)}]}, 'سطح ذخیره شد')) close(); }, 'main'),
    index >= 0 && btn('حذف', async () => { if (await saveGrowth({tiers: rest}, 'سطح حذف شد')) close(); }, 'bad'));
}
function growth() {
  const g = admin.growth;
  const onOff = (title, hint, key) => add(el('div', 'row'), add(el('div', 'grow'), el('div', 'strong', title), el('div', 'muted', hint)),
    toggle(title, g[key], on => saveGrowth({[key]: on}, `${title} ${on ? 'روشن' : 'خاموش'} شد`)));
  const open = (title, value, run) => add(el('div', 'row'), add(tap(el('button', 'press grow'), run), add(el('span', 'grow'), el('div', 'muted', title), el('div', 'strong', value)), icon('next')));
  const day = DAYS_OF_WEEK.find(d => d[0] === g.weekly_day)[1];
  return [el('h2', '', 'باشگاه مشتریان'), add(el('div', 'list'), onOff('باشگاه', 'تخفیف همیشگی بر اساس مجموع خرید', 'club_on'),
      ...g.tiers.map((t, i) => open(`${['🥉', '🥈', '🥇', '💎', '👑'][i]} ${t.name} · ${num(g.sizes[i] || 0)} نفر`, `${num(t.percent)}٪ تخفیف از ${money(t.from)}`, () => editTier(g.tiers, i)))),
    g.tiers.length < 5 && add(el('div', 'actions'), btn('سطح تازه', () => editTier(g.tiers, -1), '', 'plus')),
    el('p', 'muted note', 'تخفیف سطح و کد تخفیف جمع نمی‌شوند؛ هر کدام بیشتر بود اعمال می‌شود.'),
    el('h2', '', 'تخفیف خودکار برای نخریده‌ها'), add(el('div', 'list'), onOff('تخفیف برگشت', 'کد شخصی برای کسی که تست گرفت و نخرید', 'comeback_on'),
      open('تنظیم پیشنهاد', `${num(g.comeback_percent)}٪، ${num(g.comeback_delay)} ساعت بعد از تست، مهلت ${num(g.comeback_valid)} ساعت`, () => editNumbers('تخفیف برگشت', 'ساعت‌ها از زمان گرفتن تست حساب می‌شوند.',
        [['comeback_percent', 'درصد تخفیف', g.comeback_percent], ['comeback_delay', 'چند ساعت بعد از تست', g.comeback_delay], ['comeback_valid', 'مهلت کد (ساعت)', g.comeback_valid]]))),
    el('h2', '', 'گزارش هفتگی و هدیه'), add(el('div', 'list'), onOff('گزارش هفتگی', 'فقط به کسی که مصرف داشته؛ مشتری می‌تواند خاموشش کند', 'weekly_on'),
      open('روز ارسال', day, () => {
        const actions = el('div', 'stack'), close = sheet('روز ارسال گزارش', actions);
        actions.append(...DAYS_OF_WEEK.map(([key, title]) => btn(title, async () => { if (await saveGrowth({weekly_day: key})) close(); }, key === g.weekly_day ? 'main' : '')));
      }), onOff('هدیه دادن سرویس', 'مشتری سرویسش را با لینک به دوستش می‌دهد', 'gift_on'),
      onOff('فروش حجم اضافه', 'فوری از کیف پول، به قیمت هر گیگ دلخواه؛ قبل از روشن کردن یک بار خودتان امتحان کنید', 'addon_on'))];
}
let resellerData = null;
async function loadResellers() {
  try { resellerData = await api('admin', {op: 'resellers'}); } catch (e) { resellerData = {resellers: []}; toast(why(e), true); }
  if (tab === 'admin' && section === 'resellers') show('admin');
}
function reloadResellers() { resellerData = null; if (section === 'resellers') show('admin'); }
async function savePercent(id, percent) {
  try { await api('admin', {op: 'reseller', id, percent}); toast(percent ? 'تخفیف ثبت شد' : 'نمایندگی لغو شد'); reloadResellers(); return true; }
  catch (e) { toast(why(e), true); return false; }
}
function addReseller() {
  const [idBox, id] = field('آیدی عددی کاربر (باید یک بار بات را زده باشد)', '', 'number');
  const [pBox, percent] = field('درصد تخفیف (۱ تا ۵۰)', 15, 'number');
  const close = sheet('نمایندهٔ تازه', idBox, pBox, add(el('div', 'actions'), btn('ثبت', async () => {
    if (await savePercent(Number(latin(id.value)), Number(latin(percent.value)))) close();
  }, 'main')));
}
async function openReseller(id) {
  let r;
  try { r = await api('admin', {op: 'reseller_detail', id}); } catch (e) { return toast(why(e), true); }
  const body = el('div', 'stack'), close = sheet(personName(r), body);
  const states = o => WAITING[o.status] || ({delivered: 'تحویل شده', rejected: 'رد شده', cancelled: 'لغو شده'})[o.status] || o.status;
  const edit = [];
  if (resellerData?.owner) {
    const [pBox, percent] = field('درصد تخفیف', r.percent, 'number');
    const [gBox, gift] = field('شارژ کیف پول نماینده (تومان)', '', 'money');
    edit.push(pBox, btn('ذخیرهٔ درصد', async () => { if (await savePercent(id, Number(latin(percent.value)))) close(); }, 'main'),
      gBox, btn('شارژ کیف پول', () => confirmSheet('شارژ کیف پول', `${gift.value} تومان به کیف پول ${personName(r)} اضافه شود؟`, 'اضافه کن', async () => {
        try { await api('admin', {op: 'gift', id, amount: latin(gift.value)}); toast('شارژ شد'); close(); reloadResellers(); }
        catch (e) { toast(why(e), true); return false; }
      })),
      btn('لغو نمایندگی', () => confirmSheet('لغو نمایندگی', 'تخفیف او برداشته می‌شود؛ سرویس‌ها و کیف پولش می‌ماند.', 'لغو کن',
        async () => { if (await savePercent(id, 0)) close(); else return false; }, 'danger'), 'bad'));
  }
  body.replaceChildren(el('bdi', 'muted', r.username ? `@${r.username} · ${r.id}` : String(r.id)),
    add(el('div', 'stats'), stat('کیف پول', toman(r.balance, '', 'b')), stat('تخفیف', num(r.percent) + '٪'),
      stat('فروش این ماه', toman(r.month_total, '', 'b')), stat('سرویس این ماه', num(r.month_count)),
      stat('کل خرید', toman(r.total, '', 'b')), stat('تخفیف داده‌شده', toman(r.discounted, '', 'b'))),
    ...edit, el('h2', '', 'سفارش‌ها'),
    r.orders.length ? add(el('div', 'list'), ...r.orders.map(o => add(el('div'), el('div', 'strong', o.name || '—'),
      el('div', 'muted', `${o.plan}، ${money(o.amount)}، ${states(o)}، ${date(o.created_at)}`)))) : el('p', 'muted', 'هنوز سفارشی ندارد.'));
}
function resellers() {
  if (!resellerData) { loadResellers(); return [el('div', 'skel')]; }
  const list = resellerData.resellers, sum = key => list.reduce((n, r) => n + r[key], 0);
  return [add(el('div', 'stats'), stat('نمایندگان', num(list.length)), stat('فروش این ماه', toman(sum('month_total'), '', 'b')),
      stat('سرویس این ماه', num(sum('month_count'))), stat('تخفیف داده‌شده', toman(sum('discounted'), '', 'b'))),
    resellerData.owner ? add(el('div', 'actions'), btn('نمایندهٔ تازه', addReseller, 'main', 'plus')) : null,
    list.length ? add(el('div', 'list'), ...list.map(r => add(el('div', 'row'), add(tap(el('button', 'press grow'), () => openReseller(r.id)),
      add(el('span', 'grow'), el('div', 'strong clip', `${personName(r)} · ${num(r.percent)}٪`),
        el('div', 'muted', `${num(r.month_count)} سرویس این ماه · کیف پول ${money(r.balance)}`)), icon('next')))))
      : empty('users', 'هنوز نماینده‌ای ندارید')];
}
const SECTIONS = {dash: ['داشبورد', dashboard, 'home'], receipts: ['رسیدها', receipts, 'receipt'], tickets: ['تیکت‌ها', tickets, 'chat'],
  users: ['کاربران', users, 'users'], resellers: ['نمایندگان', resellers, 'users'], plans: ['پلن‌ها', plans, 'box'], codes: ['تخفیف‌ها', codes, 'tag'], finance: ['مالی', finance, 'chart'],
  send: ['پیام همگانی', announce, 'send'], growth: ['باشگاه', growth, 'star'], settings: ['تنظیمات', settings, 'gear']};
function manage() {
  const nav = el('div', 'subnav');
  if (section === 'growth' && !admin.growth) section = 'dash';
  for (const [key, [title]] of Object.entries(SECTIONS)) {
    if (key === 'growth' && !admin.growth) continue;
    const b = segButton('', key === section, () => { section = key; show('admin'); });
    b.append(icon(SECTIONS[key][2]), el('span', '', title));
    const count = key === 'receipts' ? admin.receipts.length + admin.todo.length : key === 'tickets' ? unanswered() : 0;
    if (count) b.append(el('span', 'dot', num(count)));
    nav.append(b);
  }
  return [nav, ...SECTIONS[section][1]()];
}

/* ---------- frame ---------- */
const PAGES = {services: ['سرویس‌ها', 'card', services], shop: ['خرید', 'shop', shop], rewards: ['جایزه', 'gift', rewards],
  support: ['پشتیبانی', 'chat', support], admin: ['مدیریت', 'admin', manage]};
function go(name) { show(name); scrollTo(0, 0); }
const PERSIAN_NUMBER = /^[۰-۹٬٫]+$/;
let screen = '';
function countUp() {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  for (const node of view.querySelectorAll('.figures>div>b, .kpi b, .stats b, .hero b.big, .pair b')) {
    const text = node.firstChild;
    if (!text || text.nodeType !== 3 || !PERSIAN_NUMBER.test(text.data)) continue;
    const final = text.data, target = Number(latin(final).replace('٫', '.')), places = final.includes('٫') ? 1 : 0, start = performance.now();
    if (!target) continue;
    const frame = now => { const t = Math.min(1, (now - start) / 600);
      text.data = t < 1 ? num(target * (1 - (1 - t) ** 3), places) : final; if (t < 1) requestAnimationFrame(frame); };
    requestAnimationFrame(frame);
  }
}
function show(name) {
  tab = name;
  $('tabs').replaceChildren(...Object.entries(PAGES).filter(([key]) => key !== 'admin' || data.admin).map(([key, [title, glyph]]) => {
    const b = add(tap(el('button', key === tab ? 'on' : ''), () => go(key)), icon(glyph), el('span', '', key === 'rewards' && data.club ? 'باشگاه' : title));
    if (key === tab) b.setAttribute('aria-current', 'page');
    const count = key === 'admin' && admin ? admin.receipts.length + admin.todo.length + unanswered() : 0;
    if (count) b.append(el('span', 'dot', num(count)));
    return b;
  }));
  const purse = add(tap(el('button', 'purse'), () => go('rewards')), icon('wallet'), el('span', '', money(data.wallet)));
  purse.setAttribute('aria-label', 'کیف پول: ' + money(data.wallet));
  $('purse').replaceChildren(...(tab === 'admin' ? [] : [purse])); $('bottom').hidden = false;
  $('hello').textContent = tab === 'admin' ? 'پنل مدیریت' : greeting;
  view.removeAttribute('aria-busy');
  view.replaceChildren(...PAGES[tab][2]().filter(Boolean));
  const shown = Object.keys(PAGES).filter(key => key !== 'admin' || data.admin);
  $('tabs').style.setProperty('--n', shown.length); $('tabs').style.setProperty('--i', shown.indexOf(tab));
  const at = [tab, tab === 'admin' ? section + !!admin : tab === 'shop' ? shelf : !!thread].join();
  view.classList.toggle('fresh', at !== screen);
  if (at !== screen) { screen = at; countUp(); }
  dock(); backButton();
}
addEventListener('click', e => { if (e.target.closest?.('button')) tg.HapticFeedback?.selectionChanged(); }, true);
$('logo').append(icon('bolt'));
const first = tg.initDataUnsafe?.user?.first_name;
const greeting = first ? `سلام ${first}` : 'پنل کاربری';
refresh();
</script>
</body>
</html>
"""

PAGE = PAGE.replace('/*GUIDE*/', json.dumps({'platforms': PLATFORMS, 'apps': APPS, 'fixes': FIXES}, ensure_ascii=False))
