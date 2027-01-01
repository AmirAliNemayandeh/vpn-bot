"""One-tap import into a client app on Android, iOS and Windows.

The subscription link travels after "#", which browsers never send to the server.
"""
import json

from guides import APPS, FIXES, PLATFORMS

HEADERS = {
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
    'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; "
                               "style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                               "base-uri 'none'; form-action 'none'",
}

PAGE = r"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="dark light">
<title>اتصال AF VPN</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;700;900&display=swap">
<style>
*{box-sizing:border-box;margin:0;padding:0}[hidden]{display:none!important}
:root{--bg:#070d24;--card:#111a3d;--sunk:#0c1430;--line:#24306a;--text:#eef2ff;--muted:#9fadd9;--lapis:#4a72f0;--turq:#2fd0c8;--saffron:#f6b63a}
@media(prefers-color-scheme:light){:root{--bg:#eef2fa;--card:#fff;--sunk:#e6ebf7;--line:#d5ddf0;--text:#0f1b3d;--muted:#52608c;--lapis:#2449bd;--turq:#0d9a98;--saffron:#e59a12}}
body{background:var(--bg);color:var(--text);font:400 15px/1.85 Vazirmatn,system-ui,"Segoe UI",Tahoma,sans-serif;min-height:100vh;overflow-wrap:anywhere;padding-bottom:40px}
body::before{content:"";position:fixed;inset:0 0 auto;height:380px;z-index:-1;background:radial-gradient(60% 70% at 50% 0,color-mix(in srgb,var(--lapis) 45%,transparent),transparent 75%)}
main{max-width:470px;margin:0 auto;padding:0 16px}
button,a{font:inherit;color:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent}
button{border:0;background:none}
:focus-visible{outline:2px solid var(--turq);outline-offset:3px}
.hero{text-align:center;padding:26px 0 8px}
.orb{position:relative;width:104px;height:104px;margin:0 auto 14px;display:grid;place-items:center}
.orb i{position:absolute;inset:0;border-radius:50%;border:2px solid var(--turq);opacity:0;animation:ring 3s ease-out infinite}
.orb i:nth-child(2){animation-delay:1s}.orb i:nth-child(3){animation-delay:2s}
@keyframes ring{0%{transform:scale(.7);opacity:.7}100%{transform:scale(1.35);opacity:0}}
.core{width:76px;height:76px;border-radius:26px;display:grid;place-items:center;background:linear-gradient(145deg,var(--lapis),#162a86);box-shadow:0 14px 34px color-mix(in srgb,var(--lapis) 55%,transparent);transition:background .4s}
.core svg{width:38px;height:38px;fill:none;stroke:#fff;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.done .core{background:linear-gradient(145deg,var(--turq),#0a6f74)}
h1{font-size:22px;font-weight:900}.hero p,.muted{color:var(--muted);font-size:13.5px}
.track{display:flex;margin:18px 0 6px}
.track div{flex:1;position:relative;text-align:center;font-size:12px;color:var(--muted)}
.track b{position:relative;z-index:1;width:30px;height:30px;margin:0 auto 4px;border-radius:50%;display:grid;place-items:center;background:var(--sunk);border:2px solid var(--line);font-size:13px;transition:.3s}
.track div+div::before{content:"";position:absolute;top:14px;right:-50%;width:100%;height:3px;background:var(--line);transition:.3s}
.track .on{color:var(--text)}.track .on b{border-color:var(--saffron);background:var(--saffron);color:#2a1a00}.track .on::before{background:var(--saffron)}
.seg{position:relative;display:grid;grid-template-columns:repeat(3,1fr);background:var(--sunk);border:1px solid var(--line);border-radius:16px;padding:4px;margin:16px 0 12px}
.seg button{position:relative;min-height:44px;border-radius:12px;color:var(--muted);font-weight:700}
.seg button.on{background:var(--card);color:var(--text);box-shadow:0 4px 14px rgba(0,0,0,.18)}
.apps{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.app{display:flex;flex-direction:column;align-items:center;gap:2px;padding:14px 8px 12px;border-radius:18px;background:var(--card);border:2px solid var(--line);transition:border-color .2s,transform .2s}
.app:active{transform:scale(.97)}.app.on{border-color:var(--saffron)}
.app em{width:42px;height:42px;border-radius:13px;display:grid;place-items:center;font-style:normal;font-weight:900;font-size:19px;color:#fff;background:linear-gradient(145deg,var(--lapis),var(--turq))}
.app b{font-size:15px}.app span{font-size:11.5px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:18px 16px;margin-top:12px;animation:up .3s ease both}
@keyframes up{from{opacity:0;transform:translateY(8px)}}
.b{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:52px;border-radius:15px;font-weight:700;text-decoration:none;background:var(--sunk);border:1px solid var(--line);margin-top:10px;text-align:center;transition:transform .15s}
.b:active{transform:scale(.98)}
.b.main{background:linear-gradient(120deg,var(--lapis),#2a49c4);border:0;color:#fff;box-shadow:0 10px 24px color-mix(in srgb,var(--lapis) 40%,transparent)}
.b.gold{background:var(--saffron);border:0;color:#2a1a00}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.help{border:1px dashed var(--saffron);border-radius:15px;padding:12px;margin-top:12px;font-size:13.5px}
h2{font-size:16px;font-weight:900}
.bar{display:flex;gap:4px;margin:12px 0 10px}.bar i{flex:1;height:6px;border-radius:6px;background:var(--sunk);transition:background .3s}.bar i.on{background:var(--turq)}
.step{min-height:112px}.step h3{font-size:15px}
details{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:0 16px;margin-top:12px}
summary{min-height:52px;display:flex;align-items:center;font-weight:700;cursor:pointer}
ol{padding:0 20px 14px 0;color:var(--muted);font-size:13.5px}
.link{direction:ltr;font-size:12px;color:var(--muted);text-align:center;margin-top:8px;user-select:all}
.toast{position:fixed;bottom:18px;left:50%;transform:translate(-50%,90px);opacity:0;background:var(--text);color:var(--bg);padding:8px 18px;border-radius:30px;font-weight:700;font-size:13.5px;transition:.3s;pointer-events:none;white-space:nowrap}
.toast.on{transform:translate(-50%,0);opacity:1}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body><main>
<header class="hero" id="hero">
<div class="orb"><i></i><i></i><i></i><div class="core"><svg viewBox="0 0 24 24" aria-hidden="true"><path id="glyph" d="M13 3 5 14h6l-1 7 8-11h-6z"/></svg></div></div>
<h1 id="title">اتصال با یک لمس</h1><p id="sub">دستگاه و برنامه را انتخاب کنید؛ بقیه‌اش با ما.</p>
</header>
<div id="none" hidden><div class="card">لینک سرویس پیدا نشد. این صفحه را از دکمهٔ «اتصال با یک لمس» داخل بات باز کنید.</div></div>
<div id="ok">
<div class="track" id="track"><div><b>۱</b>نصب</div><div><b>۲</b>افزودن</div><div><b>۳</b>اتصال</div></div>
<div class="seg" id="seg"></div>
<div class="apps" id="apps"></div>
<div id="panel"></div>
<div id="guide"></div>
<details><summary>🔧 وصل نمی‌شوم</summary><ol id="fixes"></ol></details>
<details><summary>📋 لینک سرویس</summary><button type="button" class="b" id="copy">کپی لینک</button><p class="link" id="shown"></p><p class="muted" style="padding:6px 0 14px">این لینک مخصوص شماست؛ آن را به کسی ندهید.</p></details>
</div>
</main>
<div class="toast" id="toast" role="status"></div>
<script>
const DATA = /*GUIDE*/;
const link = decodeURIComponent(location.hash.slice(1)), q = encodeURIComponent(link), name = 'AF-VPN', $ = id => document.getElementById(id);
// Apps without an entry here have no import link; the link is copied instead.
const OPEN = {hiddify: 'hiddify://import/' + link + '#' + name, hiddifywin: 'hiddify://import/' + link + '#' + name,
  v2rayng: 'v2rayng://install-sub?url=' + q + '&name=' + name, streisand: 'streisand://import/' + link + '#' + name,
  v2box: 'v2box://install-sub?url=' + q + '&name=' + name};
const fa = n => Number(n).toLocaleString('fa-IR');
function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
function add(n, ...kids) { n.append(...kids.filter(Boolean)); return n; }
function btn(cls, text, run) { const b = el('button', cls, text); b.type = 'button'; b.onclick = run; return b; }
function anchor(cls, text, href) { const a = el('a', cls, text); a.href = href; a.rel = 'noopener noreferrer'; return a; }
let os = /android/i.test(navigator.userAgent) ? 'android' : /windows/i.test(navigator.userAgent) ? 'windows' : /iphone|ipad|ipod|mac os/i.test(navigator.userAgent) ? 'ios' : 'android';
const first = () => Object.keys(DATA.apps).find(k => DATA.apps[k].os === os);
let key = first(), step = 0, reached = 0, timer;
function toast(text) { const t = $('toast'); t.textContent = text; t.classList.add('on'); clearTimeout(t.timer); t.timer = setTimeout(() => t.classList.remove('on'), 2200); }
async function copy() {
  try { await navigator.clipboard.writeText(link); toast('لینک کپی شد ✓'); }
  catch (e) { $('shown').textContent = link; $('shown').closest('details').open = true; toast('لینک را دستی کپی کنید'); }
}
function progress(n) {
  reached = Math.max(reached, n);
  [...$('track').children].forEach((d, i) => d.classList.toggle('on', i < reached));
}
function finish() {
  progress(3); $('hero').classList.add('done'); $('glyph').setAttribute('d', 'm5 12.5 4.500 4.500L19 7.500');
  $('title').textContent = 'وصل شدید 🎉'; $('sub').textContent = 'اگر روزی سرورها کار نکردند، اول اشتراک را در برنامه به‌روزرسانی کنید.';
  scrollTo({top: 0, behavior: 'smooth'});
}
function panel() {
  const app = DATA.apps[key], box = el('div', 'card'), help = el('div', 'help');
  help.hidden = true;
  add(help, el('div', '', 'برنامه باز نشد؟ اول نصبش کنید، یا لینک را کپی کنید و طبق آموزش پایین وارد کنید.'), btn('b', 'کپی لینک', copy));
  if (OPEN[key]) {
    const go = anchor('b main', `⚡ افزودن به ${app.name}`, OPEN[key]);
    go.onclick = () => { progress(2); clearTimeout(timer); timer = setTimeout(() => { if (!document.hidden) help.hidden = false; }, 2000); };
    add(box, go);
  } else add(box, btn('b main', '📋 کپی لینک و ادامه با آموزش', () => { copy(); progress(2); step = 2; guide(); $('guide').scrollIntoView({behavior: 'smooth'}); }));
  const store = anchor('b', `⬇️ دانلود ${app.name}`, app.store); store.onclick = () => progress(1);
  add(box, add(el('div', 'pair'), store, btn('b gold', '✅ وصل شدم', finish)), help);
  $('panel').replaceChildren(box);
}
function guide() {
  const app = DATA.apps[key], now = app.steps[step], last = app.steps.length - 1;
  const box = add(el('div', 'card'), el('h2', '', 'آموزش دستی، قدم‌به‌قدم'),
    add(el('div', 'bar'), ...app.steps.map((_, i) => el('i', i <= step ? 'on' : ''))),
    add(el('div', 'step'), el('div', 'muted', `گام ${fa(step + 1)} از ${fa(app.steps.length)}`), el('h3', '', now.title), el('p', 'muted', now.text),
      now.kind === 'copy' && btn('b', '📋 کپی لینک', copy)),
    add(el('div', 'pair'), btn('b', 'قبلی', () => { step = Math.max(0, step - 1); guide(); }),
      btn('b main', step < last ? 'گام بعدی' : 'تمام، وصل شدم', () => { if (step < last) { step++; guide(); } else finish(); })));
  box.style.animation = 'none'; box.setAttribute('aria-live', 'polite');
  $('guide').replaceChildren(box);
}
function draw() {
  $('seg').replaceChildren(...Object.entries(DATA.platforms).map(([k, title]) => {
    const b = btn(k === os ? 'on' : '', title, () => { os = k; key = first(); step = 0; draw(); });
    b.setAttribute('aria-pressed', k === os); return b; }));
  $('apps').replaceChildren(...Object.entries(DATA.apps).filter(([, a]) => a.os === os).map(([k, a], i) => {
    const b = add(btn('app' + (k === key ? ' on' : ''), undefined, () => { key = k; step = 0; draw(); }),
      el('em', '', a.name[0]), el('b', '', a.name), el('span', '', i ? a.note : '⭐️ پیشنهادی'));
    b.setAttribute('aria-pressed', k === key); return b; }));
  clearTimeout(timer); panel(); guide();
}
if (!/^https?:\/\//.test(link)) { $('ok').hidden = true; $('none').hidden = false; }
else {
  $('copy').onclick = copy;
  $('shown').textContent = link.slice(0, 28) + '…';
  $('fixes').replaceChildren(...DATA.fixes.map(t => el('li', '', t)));
  draw();
}
</script>
</body></html>
"""

PAGE = PAGE.replace('/*GUIDE*/', json.dumps({'platforms': PLATFORMS, 'apps': APPS, 'fixes': FIXES}, ensure_ascii=False))
