"""The owner's web panel: one self-contained page, data only through textContent."""

import json

HEADERS = {
    'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
    'Cache-Control': 'no-store',
    'Service-Worker-Allowed': '/panel',
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
    'X-Robots-Tag': 'noindex, nofollow',
}

STYLE = r"""
:root{color-scheme:light;
--ground:#e6eceb;--panel:#fbfdfc;--sunk:#eef3f2;--hair:#d2dcda;--edge:#7b9192;--ink:#0e2226;--soft:#4a6064;
--line:#00756c;--on-line:#fff;--wash:#d5e9e5;--wait:#c98200;--wait-ink:#7f4f00;--wait-wash:#fbecc9;
--stop:#b41f43;--stop-fill:#b41f43;--stop-wash:#f8e0e5;--rest:#82979a;
--rail:#0f2b31;--rail-ink:#e2efed;--rail-soft:#9db6b7;--rail-on:#1d444b;--rail-line:#4fd6c3;
--lift:0 1px 2px #0e222614,0 18px 50px -18px #0e222655;--r:14px}
:root[data-theme=dark]{color-scheme:dark;
--ground:#0b171b;--panel:#12242a;--sunk:#0d1b20;--hair:#24393f;--edge:#66838a;--ink:#e9f3f1;--soft:#a1b7b8;
--line:#45cdbb;--on-line:#04211e;--wash:#163b3c;--wait:#f2b441;--wait-ink:#f5c667;--wait-wash:#372d16;
--stop:#ff8da0;--stop-fill:#c5304f;--stop-wash:#3d1f29;--rest:#55706f;
--rail:#081216;--rail-on:#16323a;--lift:0 1px 2px #0006,0 24px 60px -20px #000c}
*{box-sizing:border-box;margin:0}
[hidden]{display:none!important}
html{-webkit-text-size-adjust:100%;}
body{background:var(--ground);color:var(--ink);font:400 15px/1.75 Vazirmatn,"Segoe UI",Tahoma,sans-serif;min-height:100dvh}
button,input,textarea{font:inherit;color:inherit}
h1,h2,h3{font-weight:700;line-height:1.4;text-wrap:balance}
ul,ol{list-style:none;padding:0}
svg.i{width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
:focus-visible{outline:3px solid var(--line);outline-offset:2px;border-radius:8px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.soft{color:var(--soft)}.small{font-size:13px}.grow{flex:1;min-width:0}
.ltr{direction:ltr;unicode-bidi:isolate;overflow-wrap:anywhere}
.big{font-family:Lalezar,Vazirmatn,Tahoma,sans-serif;font-weight:400;line-height:1.25}

/* buttons */
.b{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:6px 16px;border:1px solid var(--hair);border-radius:10px;background:var(--panel);cursor:pointer;font-weight:500;white-space:nowrap;transition:background .15s,border-color .15s}
.b:hover{border-color:var(--edge);background:var(--sunk)}
.b:active{transform:translateY(1px)}
.b.main{background:var(--line);border-color:var(--line);color:var(--on-line);font-weight:600}
.b.main:hover{background:color-mix(in srgb,var(--line) 88%,var(--ink))}
.b.danger{color:var(--stop);border-color:color-mix(in srgb,var(--stop) 45%,transparent)}
.b.danger:hover{background:var(--stop-wash)}
.b.danger.main{background:var(--stop-fill);border-color:var(--stop-fill);color:#fff}
.b.danger.main:hover{background:color-mix(in srgb,var(--stop-fill) 88%,#000)}
.b.bare{border-color:transparent;background:none}.b.bare:hover{background:color-mix(in srgb,var(--ink) 8%,transparent)}
.b.icon{width:42px;min-height:42px;padding:0}
.b.sm{min-height:34px;padding:2px 12px;font-size:14px}
.b[aria-busy=true]{opacity:.6;cursor:progress}
.b[aria-busy=true] svg.i{animation:spin .8s linear infinite}
@keyframes spin{to{rotate:360deg}}
.name{border:0;background:none;padding:0;font-weight:600;text-align:start;cursor:pointer;overflow-wrap:anywhere}
.name:hover{color:var(--line);text-decoration:underline;text-underline-offset:5px}
.acts{display:flex;gap:8px;flex-wrap:wrap}
.copy{display:inline-flex;gap:6px;align-items:center;border:0;background:none;padding:2px 4px;cursor:pointer;color:inherit;border-radius:6px;max-width:100%;text-align:start}
.copy svg{width:15px;height:15px;color:var(--soft)}.copy:hover svg{color:var(--line)}

/* shell */
.shell{display:grid;grid-template-columns:236px minmax(0,1fr);min-height:100dvh}
.rail{background:var(--rail);color:var(--rail-ink);position:sticky;top:0;height:100dvh;display:flex;flex-direction:column;padding:18px 12px 12px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--rail-on) transparent}
.rail :focus-visible{outline-color:var(--rail-line)}
.mark{display:flex;align-items:center;gap:10px;padding:0 8px 14px;font-size:25px;direction:ltr;justify-content:flex-end}
.mark svg{width:40px;height:30px;color:var(--rail-line);flex:none}
.rail h2{font-size:12px;font-weight:500;color:var(--rail-soft);padding:12px 12px 4px}
.go{display:flex;align-items:center;gap:12px;width:100%;min-height:40px;padding:6px 12px;border:0;border-radius:10px;background:none;color:var(--rail-soft);cursor:pointer;text-align:start;position:relative}
.go:hover{background:color-mix(in srgb,var(--rail-on) 60%,transparent);color:var(--rail-ink)}
.go[aria-current]{background:var(--rail-on);color:#fff;font-weight:600}
.go[aria-current] svg{color:var(--rail-line)}
.pin{margin-inline-start:auto;min-width:22px;height:22px;padding:0 6px;border-radius:11px;background:#f2b441;color:#2b1c00;font-size:13px;font-weight:700;line-height:22px;text-align:center}
.rail .foot{margin-top:auto;padding-top:12px}
.page{min-width:0;padding:0 28px 56px}
.top{display:flex;align-items:center;gap:8px;padding:19px 0 16px;position:sticky;top:-1px;z-index:3;background:linear-gradient(var(--ground) 82%,transparent)}
.top h1{font-size:30px;font-weight:400}
.find{margin-inline-start:auto;display:flex;align-items:center;gap:10px;min-height:42px;width:min(340px,34vw);padding:0 14px;border:1px solid var(--hair);border-radius:10px;background:var(--panel);color:var(--soft);cursor:pointer}
.find:hover{border-color:var(--edge)}
.find kbd{margin-inline-start:auto;font:inherit;font-size:12px;border:1px solid var(--hair);border-radius:5px;padding:0 6px;direction:ltr}
.view{display:grid;gap:16px;grid-template-columns:minmax(0,1fr);transition:opacity .2s}
.top,.view{max-width:1680px}
.view.stale{opacity:.55}
.tabs{display:none}

/* surfaces */
.panel{background:var(--panel);border:1px solid var(--hair);border-radius:var(--r);padding:18px 20px;min-width:0}
.panel>header{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px;min-height:34px}
.panel>header h2{font-size:16px;margin-inline-end:auto}
.cols{display:grid;gap:16px;grid-template-columns:repeat(12,minmax(0,1fr));align-items:stretch}
.cols>.view{align-content:start}
.c12{grid-column:1/-1}.c5{grid-column:span 5}.c7{grid-column:span 7}.c6{grid-column:span 6}.c4{grid-column:span 4}.c8{grid-column:span 8}
.bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.bar .box{flex:1 1 260px;max-width:460px}
.chips{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;padding:4px;margin:-4px}
.chip{flex:none;min-height:36px;padding:2px 14px;border-radius:18px;border:1px solid var(--hair);background:var(--panel);cursor:pointer;color:var(--soft)}
.chip:hover{border-color:var(--edge)}
.chip[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:var(--panel);font-weight:600}

/* state marks: filled = done, ring = on the way, bar = ended */
.st{display:inline-flex;align-items:center;gap:8px;font-size:14px;white-space:nowrap}
.st::before{content:"";width:11px;height:11px;border-radius:50%;flex:none;border:3px solid var(--c);box-sizing:border-box}
.ok{--c:var(--line)}.go-on{--c:var(--line)}.wait{--c:var(--wait)}.stop{--c:var(--stop)}.idle{--c:var(--rest)}
.st.ok::before{background:var(--c)}
.st.stop::before,.st.idle.end::before{border-radius:2px;height:4px;width:12px;border:0;background:var(--c)}

/* the line */
.line{display:flex}
.line li{flex:1 1 0;min-width:0;position:relative;text-align:center}
.line li+li::before{content:"";position:absolute;inset-inline-start:-50%;width:100%;top:var(--y);height:6px;margin-top:-3px;background:var(--seg,var(--line))}
.line .dot{position:relative;z-index:1;display:block;margin-inline:auto;width:var(--d);height:var(--d);border-radius:50%;border:calc(var(--d)*.22) solid var(--c,var(--line));background:var(--panel)}
.line.hero{--y:72px;--d:30px;padding:2px 0}
.line.hero button{width:100%;border:0;background:none;cursor:pointer;padding:0 4px 8px;border-radius:12px}
.line.hero button:hover .lab{text-decoration:underline;text-underline-offset:5px}
.line.hero .n{display:block;font-size:40px;height:57px;line-height:57px}
.line.hero .lab{display:block;margin-top:10px;font-weight:600}
.line.hero .sub{display:block;color:var(--soft);font-size:13px;line-height:1.5}
.line.hero .wait .dot{background:var(--wait)}
.line.draw li+li::before{animation:draw .35s cubic-bezier(.3,0,.2,1) backwards;animation-delay:calc(var(--i)*.22s)}
@keyframes draw{from{clip-path:inset(0 0 0 100%)}to{clip-path:inset(0)}}
.line.trip{--y:10px;--d:20px;font-size:13px;--c:var(--line)}
.line.trip li.todo{--c:var(--rest);--seg:var(--rest);color:var(--soft)}
.line.trip li.now .dot{background:var(--c)}
.line.trip li.end{--c:var(--stop);--seg:var(--stop);color:var(--stop);font-weight:600}
.line.trip .dot{margin-bottom:6px}
.line.trip li+li::before{height:4px;margin-top:-2px}

/* rows */
.rows>li,.rows>.it{display:flex;gap:12px;align-items:center;padding:12px 0;border-top:1px solid var(--hair);min-width:0}
.rows>:first-child{border-top:0;padding-top:2px}.rows>:last-child{padding-bottom:2px}
.rows .acts{flex-wrap:nowrap}
.rows b{font-weight:600}
.amt{font-weight:700;white-space:nowrap}
.badge{width:38px;height:38px;border-radius:10px;display:grid;place-items:center;flex:none;background:var(--wash);color:var(--line)}
.badge.wait{background:var(--wait-wash);color:var(--wait-ink)}
.badge.stop{background:var(--stop-wash);color:var(--stop)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:14px 16px}
.facts dt{color:var(--soft);font-size:13px}.facts dd{font-weight:700;font-size:18px;line-height:1.5}
.kv{display:grid;gap:0}
.kv>div{display:flex;gap:14px;align-items:baseline;padding:8px 0;border-top:1px solid var(--hair)}.kv>div:first-child{border:0}
.kv dt{color:var(--soft);flex:none}.kv dd{margin-inline-start:auto;text-align:end;min-width:0;overflow-wrap:anywhere}
.kv .sum{font-weight:700;border-top:2px solid var(--ink)}.kv .sum dt{color:var(--ink)}

/* lists: a table when there is room, cards when there is not */
.lister{container-type:inline-size}
.lister table{width:100%;border-collapse:collapse}
.lister th{text-align:start;font-weight:500;font-size:13px;color:var(--soft);padding:4px 10px 10px;white-space:nowrap}
.lister td{padding:11px 10px;border-top:1px solid var(--hair);vertical-align:middle}
.lister :is(th,td):first-child{padding-inline-start:2px}.lister :is(th,td):last-child{padding-inline-end:2px}
.lister td.num{white-space:nowrap}
.lister .acts{flex-wrap:nowrap;justify-content:flex-end}
.lister tr.open{cursor:pointer}.lister tbody tr.open:hover{background:var(--sunk)}
@container (max-width:859px){
.lister table,.lister tbody{display:block}.lister thead{display:none}
.lister tbody{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr));gap:12px}
.lister tr{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px 12px;align-content:start;padding:14px;border:1px solid var(--hair);border-radius:12px;background:var(--sunk)}
.lister td,.lister :is(td):first-child,.lister :is(td):last-child{display:block;padding:0;border:0;min-width:0;overflow-wrap:anywhere}
.lister td[data-h]::before{content:attr(data-h);display:block;color:var(--soft);font-size:12px;line-height:1.5}
.lister td.main,.lister td.state{grid-row:1;padding-bottom:4px}.lister td.main{font-size:16px}
.lister td.state{justify-self:end;grid-column:2}.lister td.main{grid-column:1}
.lister td.main::before,.lister td.state::before,.lister td.act::before{display:none}
.lister td.extra{display:none}
.lister td.act,.lister td.wide{grid-column:1/-1}.lister td.none{display:none}
.lister td.act .acts{justify-content:stretch}.lister td.act .acts>.b{flex:1}
}
.more{display:flex;justify-content:center;gap:10px;align-items:center;margin-top:16px}

/* chart */
.figure{font-size:38px}
.fig{display:flex;gap:6px 14px;align-items:baseline;flex-wrap:wrap}
.c7>.chart{height:100%;display:flex;flex-direction:column}.chart>div{flex:1;display:flex;flex-direction:column}
.plot{flex:1;min-height:214px;max-height:420px;display:grid;grid-template-columns:auto minmax(0,1fr);direction:ltr;margin-top:14px;gap:0 8px;position:relative;border-radius:8px}
.ticks{position:relative;margin-bottom:24px;min-width:62px;font-size:12px;color:var(--soft)}
.ticks span{position:absolute;right:0;transform:translateY(50%);white-space:nowrap;direction:rtl;line-height:1}
.field{min-width:0;display:flex;flex-direction:column}
.cols30{flex:1;position:relative;display:flex}
.cols30 hr{position:absolute;inset-inline:0;border:0;border-top:1px solid var(--hair);height:0}
.cols30 .col{flex:1;position:relative;height:100%}
.cols30 .col i{position:absolute;bottom:0;left:50%;translate:-50%;width:min(24px,calc(100% - 2px));background:var(--line);border-radius:4px 4px 0 0}
.cols30 .col.on{background:color-mix(in srgb,var(--ink) 8%,transparent)}
.days{position:relative;height:24px;font-size:12px;color:var(--soft)}
.days span{position:absolute;top:6px;transform:translateX(-50%);white-space:nowrap;direction:rtl;line-height:1.4}
.days span:first-child{transform:none}.days span:last-child{transform:translateX(-100%)}
.tip{position:absolute;z-index:2;top:-8px;transform:translate(-50%,-100%);background:var(--ink);color:var(--panel);border-radius:8px;padding:6px 12px;pointer-events:none;direction:rtl;font-size:13px;white-space:nowrap;line-height:1.6}
.tip b{display:block;font-size:15px}
.seg{display:inline-flex;border:1px solid var(--hair);border-radius:10px;padding:3px;background:var(--sunk)}
.seg button{border:0;background:none;border-radius:7px;min-height:30px;padding:0 12px;cursor:pointer;color:var(--soft)}
.seg button[aria-pressed=true]{background:var(--panel);color:var(--ink);font-weight:600;box-shadow:0 1px 3px #0003}
.split{display:flex;gap:2px;height:14px;margin:12px 0 10px}
.split i{border-radius:4px;min-width:4px;background:var(--c)}
.key::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--c);margin-inline-end:8px}
.meter{height:8px;border-radius:4px;background:var(--wash);overflow:hidden;margin:8px 0}
.meter i{display:block;height:100%;border-radius:4px;background:var(--line)}
.meter.wait{background:var(--wait-wash)}.meter.wait i{background:var(--wait)}
.meter.stop{background:var(--stop-wash)}.meter.stop i{background:var(--stop)}
.rank li{padding:8px 0}.rank .meter{margin:4px 0 0;background:var(--sunk)}
.rank .t{display:flex;gap:12px;justify-content:space-between}

/* forms */
.field2{display:block;border:0;padding:0;min-width:0}
.field2>.lb,.field2>legend{display:block;font-weight:600;font-size:14px;margin-bottom:6px;padding:0}
.in,.box{width:100%;min-height:44px;padding:8px 14px;border:1px solid var(--edge);border-radius:10px;background:var(--panel)}
textarea.in{resize:vertical;line-height:1.8;min-height:96px;display:block}
.in::placeholder,.box input::placeholder{color:var(--soft);opacity:1}
.in:focus-visible,.box:focus-within{outline:3px solid color-mix(in srgb,var(--line) 45%,transparent);outline-offset:0;border-color:var(--line);border-radius:10px}
.box{display:flex;align-items:center;gap:10px;color:var(--soft)}
.box input{flex:1;min-width:0;border:0;background:none;outline:0;color:var(--ink);height:28px}
.box input::-webkit-search-cancel-button{display:none}
.hint{font-size:13px;color:var(--soft);margin-top:4px;min-height:1.6em}
.hint:empty{display:none}
.opts{display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(110px,1fr))}
.opts.tall{grid-template-columns:1fr}
.opt{display:flex;gap:10px;align-items:center;min-height:44px;padding:8px 14px;border:1px solid var(--edge);border-radius:10px;cursor:pointer}
.opt:hover{background:var(--sunk)}
.opt small{display:block;color:var(--soft);font-size:13px;line-height:1.6}
.opt input{accent-color:var(--line);width:18px;height:18px;flex:none;margin:0}
.opt:has(:checked){border-color:var(--line);background:var(--wash);box-shadow:inset 0 0 0 1px var(--line)}
.opt:has(:focus-visible){outline:3px solid var(--line);outline-offset:2px}
.quick{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.quick button{border:1px dashed var(--edge);background:none;border-radius:16px;padding:2px 12px;min-height:32px;cursor:pointer;font-size:13px;color:var(--soft)}
.quick button:hover{color:var(--ink);border-style:solid}
.err{background:var(--stop-wash);color:var(--stop);border-radius:10px;padding:10px 14px;font-weight:500}
.err:empty{display:none}
.sw{width:46px;height:28px;border-radius:14px;border:0;background:var(--rest);padding:3px;cursor:pointer;flex:none;transition:background .2s;position:relative}
.sw::after{content:"";display:block;width:22px;height:22px;border-radius:50%;background:#fff;transition:transform .2s;box-shadow:0 1px 3px #0005}
.sw::before{content:"";position:absolute;inset:-8px}
.sw[aria-checked=true]{background:var(--line)}.sw[aria-checked=true]::after{transform:translateX(-18px)}
.sw[aria-busy=true]{opacity:.5}

/* dialogs */
dialog{border:0;padding:0;color:inherit;background:var(--panel);max-width:none;max-height:none;overflow:hidden}
dialog:modal{overscroll-behavior:contain}
dialog::backdrop{background:#04121699;overflow:hidden;overscroll-behavior:contain;animation:fade .2s}
@keyframes fade{from{opacity:0}}
dialog[open]{display:flex;flex-direction:column}
.dh{display:flex;gap:12px;align-items:center;padding:14px 20px;border-bottom:1px solid var(--hair);flex:none}
.dh h1{font-size:18px;overflow-wrap:anywhere}
.db{padding:20px;overflow-y:auto;overscroll-behavior:contain;display:grid;gap:18px;align-content:start;grid-template-columns:minmax(0,1fr);flex:1;min-height:0}
.df{display:flex;gap:8px;flex-wrap:wrap;padding:12px 20px calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--hair);flex:none}
.df:empty{display:none}.df .main{flex:1 1 auto}
.drawer{width:min(600px,100vw);height:100dvh;margin:0;margin-inline-start:auto;animation:in-side .28s cubic-bezier(.2,.8,.2,1)}
@keyframes in-side{from{transform:translateX(-40px);opacity:0}}
.modal{width:min(480px,calc(100vw - 32px));max-height:min(760px,calc(100dvh - 32px));margin:auto;border-radius:18px;box-shadow:var(--lift);animation:in-up .22s cubic-bezier(.2,.8,.2,1)}
@keyframes in-up{from{transform:translateY(16px);opacity:0}}
.modal form{display:contents}
dialog.wide{width:min(960px,calc(100vw - 32px));height:min(760px,calc(100dvh - 32px))}
.sec h2{font-size:15px;margin-bottom:8px}
.sec+.sec{border-top:1px solid var(--hair);padding-top:16px}
.head{display:grid;gap:4px}.head .figure{font-size:34px}

/* receipt desk */
.desk{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:20px;align-content:stretch}
.shot{background:var(--sunk);border-radius:12px;display:grid;place-items:center;overflow:auto;min-height:260px;max-height:100%;position:relative}
.shot button[aria-label]{border:0;background:none;padding:0;cursor:zoom-in;display:block;position:absolute;inset:0;width:100%;height:100%}
.shot img{display:block;width:100%;height:100%;object-fit:contain}
.shot.zoom{place-items:start}.shot.zoom button[aria-label]{cursor:zoom-out;position:static;width:auto;height:auto}.shot.zoom img{width:auto;height:auto;max-width:none;min-width:160%}
.df .check{flex:1 0 100%}.df>.err{flex:1 0 100%}
.kv .b{min-height:34px}
.check{display:flex;gap:12px;align-items:center;padding:11px 14px;border:1px solid var(--edge);border-radius:12px;cursor:pointer;font-weight:600}
.check input{width:22px;height:22px;accent-color:var(--line);flex:none;margin:0}
.check:has(:checked){background:var(--wash);border-color:var(--line)}
.check.miss{border-color:var(--stop);background:var(--stop-wash)}

/* chat */
.talk{display:grid;gap:10px;align-content:start}
.say{max-width:84%;justify-self:start;background:var(--sunk);border:1px solid var(--hair);border-radius:4px 16px 16px 16px;padding:10px 14px}
.say.me{justify-self:end;background:var(--wash);border-color:transparent;border-radius:16px 4px 16px 16px}
.say p{white-space:pre-wrap;overflow-wrap:anywhere}
.say time{display:block;font-size:12px;color:var(--soft)}
.df.write{display:grid;gap:10px}.df.write textarea{min-height:64px}

/* plans */
.tariff{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(230px,1fr))}
.plan{border:1px solid var(--hair);border-radius:12px;padding:14px 16px;background:var(--sunk);display:grid;gap:8px;align-content:space-between}
.plan.off{background:none;border-style:dashed}.plan.off .figure,.plan.off .amt{color:var(--soft)}
.plan .t{display:flex;align-items:flex-start;gap:10px}
.plan .figure{font-size:30px}
.plan .e{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px}
.note{display:flex;gap:10px;align-items:flex-start;padding:12px 14px;border-radius:10px;background:var(--wait-wash);color:var(--wait-ink);font-weight:500}
.note.bad{background:var(--stop-wash);color:var(--stop)}
.cardno{background:var(--rail);color:#e9f3f1;border-radius:14px;padding:18px 20px;max-width:360px;display:grid;gap:18px;margin-bottom:14px}
.cardno .ltr{font-size:clamp(17px,5vw,22px);letter-spacing:.06em;font-weight:600}
.bubble{background:var(--wash);border-radius:16px 4px 16px 16px;padding:12px 16px;white-space:pre-wrap;overflow-wrap:anywhere;max-height:300px;overflow:auto}

/* palette */
.pal{width:min(620px,calc(100vw - 32px));margin:10vh auto auto;max-height:70dvh;border-radius:18px;box-shadow:var(--lift);animation:in-up .18s}
.pal .box{border:0;border-bottom:1px solid var(--hair);border-radius:0;min-height:60px;padding:0 20px;outline:0!important;flex:none}
.pal .list{overflow-y:auto;padding:8px;overscroll-behavior:contain}
.pal .list h2{font-size:12px;font-weight:500;color:var(--soft);padding:10px 12px 4px}
.pal [role=option]{display:flex;gap:12px;align-items:center;padding:8px 12px;min-height:44px;border-radius:10px;cursor:pointer}
.pal [aria-selected=true]{background:var(--wash)}
.pal [role=option] svg{color:var(--soft)}

/* states */
.none2{text-align:center;padding:28px 12px;color:var(--soft);display:grid;gap:10px;justify-items:center}
.none2 b{color:var(--ink);font-size:16px}
.skel{border-radius:var(--r);background:linear-gradient(90deg,var(--panel) 25%,var(--sunk) 50%,var(--panel) 75%);background-size:300% 100%;animation:sk 1.4s linear infinite;border:1px solid var(--hair)}
@keyframes sk{from{background-position:150% 0}to{background-position:-150% 0}}
.toast{position:fixed;inset:auto auto calc(24px + env(safe-area-inset-bottom)) 50%;transform:translateX(-50%);margin:0;border:0;background:var(--ink);color:var(--panel);border-radius:12px;padding:10px 18px;max-width:min(520px,calc(100vw - 32px));width:max-content;font-weight:500;box-shadow:var(--lift);display:flex;gap:10px;align-items:center}
.toast.bad{background:var(--stop-fill);color:#fff}

/* sign in */
.login{min-height:100dvh;display:grid;place-items:center;padding:24px;background:var(--rail);color:var(--rail-ink)}
.login>div{width:min(420px,100%);display:grid;gap:22px;text-align:center}
.login h1{font-size:38px;font-weight:400}
.login .soft{color:var(--rail-soft)}
.login .line{--y:13px;--d:26px;--line:var(--rail-line);--panel:var(--rail);margin:8px 0}
.login .line .dot{margin-bottom:8px}
.login .line li.todo{--c:#54757a;--seg:#54757a}
.login .b.main{background:var(--rail-line);border-color:var(--rail-line);color:#04211e;min-height:52px;font-size:17px}
.login :focus-visible{outline-color:#fff}

/* tablet: a narrow rail with names under the icons */
@media(max-width:1099px){
.shell{grid-template-columns:92px minmax(0,1fr)}
.rail{padding:14px 8px}.mark{justify-content:center;padding:0 0 10px}.mark span,.rail h2{display:none}
.go{flex-direction:column;gap:2px;padding:7px 2px;font-size:11.5px;line-height:1.5;text-align:center;min-height:52px}
.pin{position:absolute;top:2px;inset-inline-end:10px;margin:0;min-width:20px;height:20px;line-height:20px;font-size:12px}
.page{padding:0 20px 40px}
.c5,.c7,.c6,.c4,.c8{grid-column:1/-1}}
/* phone: everything important within reach of the thumb */
@media(max-width:699px){
.shell{display:block}.rail{display:none}
.page{padding:0 14px calc(92px + env(safe-area-inset-bottom))}
.top{padding:10px 0 12px}.top h1{font-size:26px}
.find{width:44px;min-height:44px;padding:0;justify-content:center}.find span,.find kbd,.top .hide{display:none}
.tabs{display:grid;grid-template-columns:repeat(5,1fr);position:fixed;inset:auto 0 0;z-index:4;background:var(--rail);padding:6px 6px calc(6px + env(safe-area-inset-bottom))}
.tabs :focus-visible{outline-color:var(--rail-line)}
.panel{padding:16px 14px}.view{gap:12px}
.in,.box input{font-size:16px}
.bar .box{max-width:none;flex-basis:180px}.bar>.b:not(.mini){flex:1}
.chips{margin-inline:-14px;padding-inline:14px}
.b{min-height:44px}.b.sm{min-height:40px}.quick button,.seg button{min-height:38px}
.line.hero{--y:60px;--d:26px}.line.hero .n{font-size:32px;height:47px;line-height:47px}
.line.hero .lab{font-size:13px;line-height:1.5}.line.hero .sub{display:none}
.figure{font-size:32px}.ticks{min-width:52px;font-size:11px}
dialog:is(.drawer,.modal,.wide){width:100vw;height:fit-content;max-height:94dvh;margin:auto 0 0;border-radius:20px 20px 0 0;animation:in-up .25s cubic-bezier(.2,.8,.2,1)}
dialog:is(.drawer,.wide){height:94dvh}
.pal{width:100vw;margin:0;max-height:100dvh;height:100dvh;border-radius:0}.pal [role=option]{min-height:52px}
.dh{padding:10px 16px}.db{padding:16px}.df{padding:10px 16px calc(10px + env(safe-area-inset-bottom))}.df>.b{flex:1 1 auto}
.desk{grid-template-columns:minmax(0,1fr);grid-template-rows:auto auto;gap:14px}
.shot{max-height:none;min-height:240px}.desk>.shot{height:max(240px,36dvh)}
.write .quick{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:0 -16px;padding:2px 16px}.write .quick button{flex:none}
.write .acts>.main{flex:1}
.toast{inset:calc(12px + env(safe-area-inset-top)) auto auto 50%}
.rows.brk>li{display:grid;grid-template-columns:38px minmax(0,1fr) auto;gap:4px 12px}.rows.brk>li>.badge,.rows.brk>li>.grow{grid-row:1/3}.rows.brk>li>.grow{align-self:center}.rows.brk>li>.amt{grid-area:1/3;text-align:end}.rows.brk>li>.acts{grid-area:2/3;justify-content:flex-end}.rows.brk>li>.acts:nth-child(3){grid-row:1/3;align-self:center}
.panel:has(>div>.lister){background:none;border:0;padding:0}.mini{width:48px;padding:0;font-size:0;gap:0}
.tariff{grid-template-columns:1fr 1fr}.plan{padding:12px}.plan .figure{font-size:25px}}
@media(max-width:339px){.tariff{grid-template-columns:1fr}}
.menu{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.menu .go{flex-direction:column;justify-content:center;text-align:center;gap:6px;background:var(--sunk);color:var(--ink);min-height:84px;padding:10px 4px;font-size:13px;line-height:1.5}
.menu .go svg{color:var(--line);width:24px;height:24px}.menu .go[aria-current]{background:var(--wash);color:var(--ink)}
.menu .pin{position:absolute;top:8px;inset-inline-end:8px;margin:0}
@media(hover:none){.b:hover{background:var(--panel)}.b.main:hover{background:var(--line)}.b.danger.main:hover{background:var(--stop-fill)}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after,::backdrop{animation-duration:.01ms!important;animation-delay:0s!important;animation-iteration-count:1!important;transition:none!important}}
.signin{display:flex;flex-direction:column;gap:10px;width:min(320px,100%);margin:18px auto}.signin .in{text-align:center;font-size:16px}
.funnel{list-style:none;margin:0;padding:0;display:grid;gap:10px}.funnel li{display:grid;grid-template-columns:72px 1fr 40px;gap:10px;align-items:center}.funnel li>div{height:22px;border-radius:7px;background:var(--sunk);overflow:hidden}.funnel i{display:block;height:100%;border-radius:7px;background:var(--line);transition:width .5s}.funnel li>b{text-align:end}
.dues{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin-top:12px}.due{background:var(--sunk);border-radius:14px;padding:14px;display:flex;flex-direction:column;gap:6px;border-inline-start:3px solid var(--line)}.due.wait{border-inline-start-color:var(--wait)}.due.stop{border-inline-start-color:var(--stop)}.due header{display:flex;gap:10px;align-items:flex-start}.due .grow{flex:1;min-width:0}.due .meter{margin:2px 0}.due .acts{margin-top:auto;padding-top:4px}
.deltas{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:16px}.deltas b{font-size:20px;display:block}.delta{font-size:13px;font-weight:700;color:var(--soft)}.delta.up{color:var(--line)}.delta.down{color:var(--stop)}.pair{display:grid;gap:3px;margin:6px 0}.pair i{display:block;height:7px;border-radius:4px;background:var(--line);min-width:3px}.pair i.old{background:var(--soft);opacity:.4}
.time-line{list-style:none;margin:0;padding:0}.time-line li{display:flex;gap:12px;align-items:flex-start;padding:8px 0;position:relative}.time-line li:not(:last-child)::before{content:'';position:absolute;inset-inline-start:18px;top:46px;bottom:-6px;width:2px;background:var(--wash)}.time-line .grow{flex:1;min-width:0;overflow-wrap:anywhere}
.beacon{display:flex;flex-wrap:wrap;align-items:center;gap:16px;padding:20px;border-radius:18px;background:var(--sunk);margin-bottom:14px}.beacon .grow{flex:1;min-width:160px}.beacon>i{width:18px;height:18px;border-radius:50%;background:var(--soft)}.beacon.ok>i{background:var(--line);animation:beat 2s infinite}.beacon.wait>i{background:var(--wait)}.beacon.stop>i{background:var(--stop);animation:beat 1s infinite}.beacon.stop{background:var(--stop-wash)}
@keyframes beat{50%{opacity:.35}}@media(prefers-reduced-motion:reduce){.beacon>i{animation:none!important}}
.uptime{display:flex;gap:2px;height:34px;direction:ltr}.uptime i{flex:1;border-radius:3px;background:var(--wash)}.uptime i.ok{background:var(--line)}.uptime i.stop{background:var(--stop)}.acts.between{justify-content:space-between;direction:ltr}
.steps{margin:0;padding-inline-start:20px;display:grid;gap:8px}
.bars{display:flex;gap:10px;height:170px;align-items:stretch;direction:rtl}.bars>div{flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;min-width:0}.bars .pairs{flex:1;width:100%;display:flex;gap:4px;align-items:flex-end;justify-content:center}.bars i{display:block;width:40%;max-width:26px;border-radius:6px 6px 2px 2px;background:var(--line)}.bars i.out{background:var(--stop)}
@media print{.rail,.tabs,.top button,.noprint,.toast{display:none!important}.shell{display:block}body{background:#fff;color:#000}.panel{break-inside:avoid;box-shadow:none}}
@media(forced-colors:active){.meter i,.cols30 i,.split i,.line .dot,.st::before{forced-color-adjust:none}}
"""

SCRIPT = r"""
/* ---------- small tools ---------- */
const $ = s => document.querySelector(s);
const el = (tag, props, ...kids) => {
  const n = document.createElement(tag);
  if (typeof props === 'string') { if (props) n.className = props; }
  else for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on')) n[k] = v;
    else if (k.startsWith('--')) n.style.setProperty(k, v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  n.append(...kids.flat(3).filter(k => k !== null && k !== undefined && k !== false && k !== ''));
  return n;
};
const svg = (cls, box, ...paths) => {
  const n = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  n.setAttribute('viewBox', box); n.setAttribute('class', cls); n.setAttribute('aria-hidden', 'true');
  for (const attrs of paths) { const p = document.createElementNS(n.namespaceURI, attrs.r ? 'circle' : 'path'); for (const [k, v] of Object.entries(attrs)) p.setAttribute(k, v); n.append(p); }
  return n;
};
const ICONS = {
  home: 'M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z', receipt: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6', list: 'M5 6h14M5 12h14M5 18h9',
  users: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c.5-4 3-6 6.5-6s6 2 6.5 6M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.5c2 .8 3.2 2.6 3.5 5.5',
  chat: 'M4 5h16v11H10l-5 4v-4H4z', money: 'M4 19v-8M9.5 19V5M15 19v-6M20.5 19V9', plan: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9',
  code: 'M4 4h8l8 8-8 8-8-8zM8.5 8.5h.01', partner: 'M12 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM5 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 8v4M5 16v-4h14v4',
  send: 'M20 4L3 11l6 3 3 6zM9 14l11-10', spark: 'M12 3l2.5 6 6.5.5-5 4.2 1.6 6.3-5.6-3.5L6.400 20 8 13.700 3 9.500 9.500 9z', gear: 'M4 7h9M18 7h2M4 17h2M11 17h9M15.500 4.500v5M8.500 14.500v5',
  log: 'M12 7v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', more: 'M4 6h7v5H4zM13 6h7v5h-7zM4 14h7v5H4zM13 14h7v5h-7z', search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4',
  refresh: 'M20 12a8 8 0 1 1-2.500-5.800M20 3v5h-5', moon: 'M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500z', sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.500 1.500M17.500 17.500L19 19M5 19l1.500-1.500M17.500 6.500L19 5',
  x: 'M6 6l12 12M18 6L6 18', copy: 'M9 9h11v11H9zM5 15H4V4h11v1', plus: 'M12 5v14M5 12h14', out: 'M10 4H5v16h5M14 8l-4 4 4 4M10 12h10', ban: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM6 6l12 12',
  undo: 'M4 9h10a5 5 0 0 1 0 10H8M4 9l4-4M4 9l4 4', check: 'M5 13l4 4L19 7', pen: 'M4 20h4L19 9l-4-4L4 16z', down: 'M12 4v11M7 11l5 5 5-5M5 20h14', bolt: 'M13 3L5 14h6l-1 7 8-11h-6z',
  next: 'M14 6l-6 6 6 6', prev: 'M10 6l6 6-6 6', wallet: 'M4 7h16v12H4zM4 7l11-3v3M16 13h.01', eye: 'M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12zM12 14.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z',
};
const icon = name => svg('i', '0 0 24 24', {d: ICONS[name]});
const logo = () => svg('', '0 0 40 30', {d: 'M8 22C18 22 16 8 32 8', fill: 'none', stroke: 'currentColor', 'stroke-width': 5}, {cx: 7, cy: 22, r: 4.5, fill: '#0f2b31', stroke: 'currentColor', 'stroke-width': 4}, {cx: 32, cy: 8, r: 4.5, fill: '#f2b441', stroke: 'currentColor', 'stroke-width': 0});
const still = () => matchMedia('(prefers-reduced-motion:reduce)').matches;
const act = (node, run) => { node.type = 'button'; node.onclick = async e => {
  if (node.ariaBusy === 'true') return; node.setAttribute('aria-busy', 'true');
  try { await run(e); } catch (error) { toast(error.message, true); } finally { node.removeAttribute('aria-busy'); } }; return node; };
const btn = (text, run, cls, ic) => act(el('button', 'b ' + (cls || ''), ic ? icon(ic) : null, text), run);
const iconBtn = (label, ic, run, cls) => { const b = btn('', run, 'icon ' + (cls || ''), ic); b.setAttribute('aria-label', label); b.title = label; return b; };
const num = (v, d = 0) => Number(v || 0).toLocaleString('fa-IR', {maximumFractionDigits: d});
const money = v => num(v) + ' تومان';
const short = v => Math.abs(v) >= 1e9 ? num(v / 1e9, 1) + ' میلیارد' : Math.abs(v) >= 1e6 ? num(v / 1e6, 1) + ' میلیون' : Math.abs(v) >= 1e3 ? num(v / 1e3) + ' هزار' : num(v);
const latin = s => String(s).replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[,٬\s]/g, '');
const when = v => new Date(String(v).replace(' ', 'T') + (/Z|[+-]\d\d:?\d\d$/.test(String(v)) ? '' : 'Z'));
const date = v => v ? when(v).toLocaleString('fa-IR', {dateStyle: 'short', timeStyle: 'short'}) : '—';
const rel = new Intl.RelativeTimeFormat('fa', {numeric: 'auto'});
const ago = v => {
  if (!v) return '—';
  const s = (when(v) - Date.now()) / 1000, a = Math.abs(s);
  return el('time', {title: date(v)}, a < 60 ? 'همین الان' : a < 3600 ? rel.format(Math.round(s / 60), 'minute') : a < 86400 ? rel.format(Math.round(s / 3600), 'hour') : a < 6048e2 ? rel.format(Math.round(s / 86400), 'day') : when(v).toLocaleDateString('fa-IR'));
};
const copy = (text, shown) => act(el('button', {class: 'copy', 'aria-label': 'کپی ' + text}, el('span', 'ltr', shown || String(text)), icon('copy')), async () => { await navigator.clipboard.writeText(String(text)); toast('کپی شد'); });
/* label, tone; the shape of the mark repeats what the colour says */
const STATE = {awaiting_receipt: ['منتظر رسید', 'idle'], pending_review: ['در حال بررسی', 'wait'], approved: ['تأیید شده، تحویل نشده', 'go-on'], delivery_started: ['تحویل ناتمام', 'wait'],
  delivered: ['تحویل شده', 'ok'], rejected: ['رد شده', 'stop'], cancelled: ['لغو شده', 'idle end'], revoked: ['لغو توسط شما', 'stop'], payment_verified: ['پرداخت تأیید شده', 'go-on'], completed: ['انجام شده', 'ok'],
  active: ['فعال', 'ok'], disabled: ['قطع', 'stop'], limited: ['حجم تمام شده', 'wait'], expired: ['منقضی شده', 'stop'], on_hold: ['منتظر اولین اتصال', 'go-on']};
const stateOf = o => o.revoked ? 'revoked' : o.cancelled_at ? 'cancelled' : o.status;
const mark = (text, tone) => el('span', 'st ' + tone, text);
const tag = key => mark(...(STATE[key] || [String(key), 'idle']));
const WHY = {bad_request: 'انجام نشد. ورودی درست نیست یا این کار قبلاً انجام شده است.', unavailable: 'سرور در دسترس نیست. کمی بعد دوباره امتحان کنید.', unauthorized: 'نشست شما تمام شده است.'};

/* ---------- talking to the server ---------- */
let session = localStorage.getItem('panel') || '';
const topDialog = () => [...document.querySelectorAll('dialog[open]')].pop();
function toast(text, bad) {
  const slot = bad && topDialog()?.querySelector('.err');  // An error belongs next to the form that caused it.
  if (slot) { slot.textContent = text; slot.scrollIntoView({block: 'nearest'}); return; }
  document.querySelectorAll('.toast').forEach(t => t.remove());
  const t = el('div', {class: 'toast' + (bad ? ' bad' : ''), role: bad ? 'alert' : 'status', popover: 'manual'}, icon(bad ? 'ban' : 'check'), text);
  document.body.append(t); t.showPopover?.(); setTimeout(() => t.remove(), bad ? 6000 : 3500);
}
async function call(path, body) {
  let r;
  try { r = await fetch('/panel/api/' + path, {method: 'POST', headers: {'X-Panel-Session': session, 'Content-Type': 'application/json'}, body: JSON.stringify(body || {})}); }
  catch (e) { throw new Error('ارتباط برقرار نشد. اینترنت را بررسی کنید.'); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path === 'op') signOut(WHY.unauthorized + ' دوباره وارد شوید.');
  if (!r.ok) throw new Error(data.reason || WHY[data.error] || 'خطای سرور. دوباره امتحان کنید.');
  return data;
}
const op = (name, extra) => call('op', Object.assign({op: name}, extra));
async function run(name, extra, done) {
  try { const r = await op(name, extra); if (done) toast(done); return r; } catch (e) { toast(e.message, true); return null; }
}

/* ---------- dialogs ---------- */
let uid = 0;
const sweep = all => document.querySelectorAll(all ? 'dialog' : 'dialog:not([open])').forEach(d => d.remove());
function sheet(kind, title) {
  sweep();
  const id = 't' + ++uid, head = el('h1', {id}, title), body = el('div', 'db'), foot = el('div', 'df');
  const root = el('dialog', {class: kind, 'aria-labelledby': id});
  const s = {root, body, foot, dirty: false, title: t => { head.textContent = t; }, close: () => { if (root.open) root.close(); root.remove(); },
    fill: (...nodes) => { const y = body.scrollTop; body.replaceChildren(...nodes.flat(3).filter(Boolean)); body.scrollTop = y; }, actions: (...nodes) => foot.replaceChildren(...nodes.flat(3).filter(Boolean))};
  root.append(el('div', 'dh', el('div', 'grow', head), iconBtn('بستن', 'x', () => s.close(), 'bare')), body, foot);
  let warned = false, pressed = false;
  const outside = e => { const r = root.getBoundingClientRect(); return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom; };
  root.addEventListener('cancel', e => { if (e.target === root && s.dirty && !warned) { e.preventDefault(); warned = true; toast('نوشته‌تان ثبت نشده است. برای بستن، دوباره بزنید.', true); } });
  root.addEventListener('close', () => root.remove());
  root.addEventListener('pointerdown', e => { pressed = e.target === root && outside(e); });
  root.addEventListener('pointerup', e => { if (pressed && e.target === root && outside(e) && !s.dirty) s.close(); });
  root.addEventListener('input', () => { s.dirty = true; });
  document.body.append(root); root.showModal();
  return s;
}
const loading = (...heights) => heights.map(h => { const n = el('div', {class: 'skel', 'aria-hidden': 'true'}); n.style.height = h + 'px'; return n; });
function field(f) {
  const id = 'f' + ++uid, hint = el('p', {class: 'hint', id: id + 'h'}, f.hint);
  if (f.type === 'choice') {
    const node = el('fieldset', 'field2', el('legend', '', f.label), el('div', 'opts' + (f.tall ? ' tall' : ''), f.options.map(([v, text, more]) => {
      const radio = el('input', {type: 'radio', name: id, value: v}); radio.checked = String(v) === String(f.value);
      return el('label', 'opt', radio, el('span', 'grow', text, more ? el('small', '', more) : null));
    })), hint);
    return {node, get value() { return node.querySelector('input:checked')?.value ?? ''; }};
  }
  const area = f.type === 'area', digits = ['number', 'money'].includes(f.type);
  const input = el(area ? 'textarea' : 'input', {id, class: 'in' + (digits ? ' ltr' : ''), placeholder: f.ph, maxlength: f.max, inputmode: digits ? 'numeric' : null, rows: area ? 3 : null, autocomplete: 'off', 'aria-describedby': id + 'h'});
  input.value = f.value ?? '';
  const tell = () => { const v = latin(input.value); hint.textContent = f.type === 'money' && /^\d+$/.test(v) ? money(v) : f.max && area ? `${num(input.value.length)} از ${num(f.max)}${f.hint ? '؛ ' + f.hint : ''}` : f.hint || ''; };
  input.addEventListener('input', tell); tell();
  const quick = f.quick ? el('div', 'quick', f.quick.map(text => act(el('button', '', text), () => { input.value = text; input.dispatchEvent(new Event('input', {bubbles: true})); input.focus(); }))) : null;
  return {input, node: el('div', 'field2', el('label', {class: 'lb', for: id}, f.label), input, hint, quick), get value() { return input.value; }, set value(v) { input.value = v; tell(); }};
}
function ask(title, specs, action, {yes = 'ذخیره', danger, note} = {}) {
  const s = sheet('modal', title), made = Object.fromEntries(specs.map(f => [f.key, field(f)]));
  const values = () => Object.fromEntries(Object.entries(made).map(([k, f]) => [k, f.value]));
  const show = () => { const v = values(); specs.forEach(f => { if (f.show) made[f.key].node.hidden = !f.show(v); }); };
  const submit = btn(yes, async () => { s.root.querySelector('.err').textContent = ''; if (await action(values()) !== false) s.close(); }, 'main' + (danger ? ' danger' : ''));
  const form = el('form', {novalidate: true}, s.body, s.foot);
  form.onsubmit = e => { e.preventDefault(); submit.click(); };
  form.addEventListener('change', show); show();
  s.root.append(form);
  const go = el('button', {type: 'submit', hidden: true});
  s.fill(note ? el('p', danger ? 'note bad' : 'soft', note) : null, ...Object.values(made).map(f => f.node), el('p', {class: 'err', role: 'alert'}), go);
  const back = btn('انصراف', () => s.close());
  s.actions(submit, back);
  (Object.values(made).find(f => f.input)?.input || (danger ? back : submit)).focus();
  return s;
}
const confirmBox = (title, note, yes, action, danger) => ask(title, [], action, {yes, danger, note});

/* ---------- shell ---------- */
const PAGES = {dash: ['home', 'داشبورد', 'امروز'], receipts: ['receipt', 'رسیدها', 'امروز'], tickets: ['chat', 'تیکت‌ها', 'امروز'],
  orders: ['list', 'سفارش‌ها', 'فروش'], users: ['users', 'کاربران', 'فروش'], trials: ['bolt', 'تست‌ها', 'فروش'], expiring: ['spark', 'در حال انقضا', 'فروش'], crm: ['users', 'CRM مشتری‌ها', 'فروش'], plans: ['plan', 'پلن‌ها', 'فروش'], codes: ['code', 'تخفیف‌ها', 'فروش'], resellers: ['partner', 'نمایندگان', 'فروش'],
  finance: ['money', 'مالی', 'رشد و پول'], report: ['log', 'گزارش کامل', 'رشد و پول'], send: ['send', 'پیام همگانی', 'رشد و پول'], growth: ['spark', 'باشگاه', 'رشد و پول'],
  health: ['bolt', 'وضعیت سرور', 'سیستم'], settings: ['gear', 'تنظیمات', 'سیستم'], log: ['log', 'فعالیت‌ها', 'سیستم']};
const TABS = ['dash', 'receipts', 'orders', 'tickets'];
let page = 'dash', over = null, overAt = 0, turn = 0;
const filters = {status: '', term: '', page: 0, users: ''};
const waiting = key => !over ? 0 : key === 'receipts' ? over.receipts.length : key === 'tickets' ? over.tickets.filter(t => t.direction !== 'admin').length : key === 'dash' ? over.todo.length : 0;
/* Many plans are named only by their size. */
const planName = name => /^\d+$/.test(name || '') ? 'پلن ' + num(name) : name || '—';
const who = id => over?.names?.[id] || 'کاربر ' + id;

function theme(next) {
  if (next) localStorage.setItem('theme', next);
  const saved = localStorage.getItem('theme') || (localStorage.getItem('light') ? 'light' : '');
  const dark = saved ? saved === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches;
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.querySelectorAll('.theme').forEach(b => { b.replaceChildren(icon(dark ? 'sun' : 'moon'), ...(b.dataset.text ? [dark ? 'تم روشن' : 'تم تیره'] : [])); });
  return dark;
}
const flipTheme = () => theme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
const themeBtn = (cls, text) => { const b = act(el('button', {class: 'theme ' + cls, 'data-text': text ? '1' : null, 'aria-label': 'عوض کردن تم روشن و تیره'}), flipTheme); return b; };
const leave = () => confirmBox('خروج از پنل', 'همهٔ دستگاه‌ها از پنل خارج می‌شوند.', 'خروج از همه', async () => { if (!await run('logout')) return false; signOut(); }, true);
const goBtn = (key, done) => { const [ic, title] = PAGES[key], n = waiting(key); return act(el('button', {class: 'go', 'aria-current': key === page ? 'page' : null}, icon(ic), el('span', '', title), n ? el('span', 'pin', num(n), el('span', 'sr', ' مورد منتظر')) : null), () => { done?.(); go(key); }); };
function paintNav() {
  if (!$('.shell')) return;
  const groups = [...new Set(Object.values(PAGES).map(p => p[2]))];
  const top = $('.rail').scrollTop;
  $('.rail').replaceChildren(el('div', 'mark big', el('span', '', 'AF VPN'), logo()), ...groups.flatMap(g => [el('h2', '', g), ...Object.keys(PAGES).filter(k => PAGES[k][2] === g).map(k => goBtn(k))]),
    el('div', 'foot', act(el('button', 'go', icon('out'), el('span', '', 'خروج')), leave)));
  $('.rail').scrollTop = top;
  const rest = !TABS.includes(page);
  $('.tabs').replaceChildren(...TABS.map(k => goBtn(k)), act(el('button', {class: 'go', 'aria-current': rest ? 'page' : null, 'aria-haspopup': 'dialog'}, icon('more'), el('span', '', rest ? PAGES[page][1] : 'بیشتر')), menu));
  const total = waiting('receipts') + waiting('tickets');
  document.title = (total ? `(${num(total)}) ` : '') + PAGES[page][1] + ' | AF VPN';
}
function menu() {
  const s = sheet('modal', 'همهٔ بخش‌ها');
  s.fill(el('nav', 'menu', Object.keys(PAGES).filter(k => !TABS.includes(k)).map(k => goBtn(k, s.close))));
  s.actions(themeBtn('b', true), btn('خروج', () => { s.close(); leave(); }, 'danger', 'out')); theme();
}
function mount() {
  if ($('.shell')) return;
  $('#app').replaceChildren(el('div', 'shell', el('nav', {class: 'rail', 'aria-label': 'بخش‌ها'}),
    el('main', 'page', el('div', 'top', el('h1', 'big'), act(el('button', {class: 'find', 'aria-label': 'جستجوی سریع'}, icon('search'), el('span', '', 'جستجو یا رفتن به…'), el('kbd', '', 'Ctrl K')), palette),
      iconBtn('تازه‌سازی', 'refresh', () => refresh(), 'bare'), themeBtn('b icon bare hide')), el('div', {class: 'view', 'aria-live': 'off'})),
    el('nav', {class: 'tabs', 'aria-label': 'بخش‌های اصلی'})));
  theme();
}
async function load(key, force) {
  const full = ['dash', 'finance'].includes(key), light = ['orders', 'users', 'resellers', 'send', 'report', 'trials', 'expiring', 'crm', 'health'].includes(key);
  if (!force && over && Date.now() - overAt < 30000 && (!full || over.days)) return;
  const wait = op(full ? 'dashboard' : 'overview').then(r => { over = r; overAt = Date.now(); paintNav(); });
  if (light) wait.catch(() => {}); else await wait;
}
async function go(key, {push = true, quiet = false, force = false} = {}) {
  const mine = ++turn; page = key; mount();
  if (push && location.hash !== '#' + key) history.pushState(null, '', '#' + key);
  $('.top h1').textContent = PAGES[key][1]; paintNav();
  const view = $('.view'); view.setAttribute('aria-busy', 'true');
  if (quiet) view.classList.add('stale'); else { view.replaceChildren(...loading(150, 300)); scrollTo(0, 0); }
  let nodes;
  try { await load(key, force); nodes = [await VIEWS[key]()].flat(); }
  catch (e) {
    if (quiet && mine === turn) { view.classList.remove('stale'); return toast(e.message, true); }
    nodes = [el('section', 'panel', empty('این بخش باز نشد', e.message, btn('دوباره امتحان کن', () => go(key, {push: false, force: true}), 'main', 'refresh')))];
  }
  if (mine !== turn || !session) return;
  const focus = document.activeElement?.dataset?.f;
  view.replaceChildren(...nodes.filter(Boolean)); view.classList.remove('stale'); view.removeAttribute('aria-busy');
  if (focus) view.querySelector(`[data-f="${focus}"]`)?.focus();
  paintNav();
}
const refresh = () => go(page, {push: false, quiet: true, force: true});
function signOut(message) { session = ''; over = null; localStorage.removeItem('panel'); login(message); }
function login(message) {
  const user = el('input', {type: 'text', autocomplete: 'username', value: 'owner', hidden: true});
  const pass = el('input', {type: 'password', class: 'in ltr', autocomplete: 'current-password', 'aria-label': 'رمز پنل', placeholder: 'رمز پنل'});
  const err = el('p', {class: 'err', role: 'alert'});
  const enterBtn = el('button', {type: 'submit', class: 'b main'}, 'ورود');
  const form = el('form', {class: 'signin'}, user, pass, enterBtn, err);
  form.onsubmit = async e => {
    e.preventDefault(); if (!pass.value || enterBtn.disabled) return; enterBtn.disabled = true; err.textContent = '';
    try { session = (await call('login', {password: pass.value, agent: navigator.userAgent})).session; localStorage.setItem('panel', session); await arrive(); }
    catch (error) { err.textContent = error.message; pass.select(); }
    finally { enterBtn.disabled = false; }
  };
  turn++; sweep(true); document.title = 'پنل مدیریت AF VPN';
  $('#app').replaceChildren(el('main', 'login', el('div', '', el('h1', 'big', 'پنل AF VPN'), el('p', 'soft', message || 'رمز پنل را وارد کنید.'), form,
    el('p', 'soft small', 'رمز را در بات با فرستادن /panel تنظیم یا عوض کنید.'))));
  pass.focus();
}
const installed = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
/* ---------- a tapped notification ---------- */
const openKey = url => new URLSearchParams(new URL(url, location.origin).hash.slice(1)).get('open');
let pending = openKey(location.href);
if (pending) history.replaceState(null, '', location.pathname);
async function arrive() {
  const target = pending; pending = null;
  if (!target) return go(hashPage(), {push: false});
  const [kind, id] = target.split(':'), gone = () => toast('این مورد قبلاً رسیدگی شده است');
  sweep(true);
  if (['order', 'topup', 'renewal'].includes(kind)) {
    await go('receipts', {force: true});
    const i = (over?.receipts || []).findIndex(x => x.kind === kind && x.id === id);
    if (i >= 0) review(over.receipts, i); else if (kind === 'order') openOrder(id); else gone();
  } else if (kind === 'ticket') {
    await go('tickets', {force: true});
    const t = (over?.tickets || []).find(x => x.id === id);
    if (t) openTicket(t); else gone();
  } else if (kind === 'detail') { await go('orders', {force: true}); openOrder(id); }
  else await go('dash', {force: true});
}
navigator.serviceWorker?.addEventListener('message', e => { if (!e.data?.open) return; pending = openKey(e.data.open) || 'dash'; if (session) arrive(); });

/* ---------- app and notifications ---------- */
const canPush = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/panel/sw.js', {scope: '/panel'}).catch(() => {});
const keyBytes = key => Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
async function pushOn() {
  if (await Notification.requestPermission() !== 'granted') return toast('اجازهٔ اعلان داده نشد. از تنظیمات گوشی روشنش کنید.', true);
  const worker = await navigator.serviceWorker.ready, {key} = await op('push_key');
  const old = await worker.pushManager.getSubscription(); if (old) await old.unsubscribe();
  const sub = await worker.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: keyBytes(key)});
  await op('push_on', {endpoint: sub.endpoint});
  const {sent} = await op('push_test'); toast(sent ? 'اعلان روشن شد؛ یک اعلان آزمایشی فرستاده شد' : 'ثبت شد، ولی اعلان آزمایشی فرستاده نشد', !sent);
}
function appPanel() {
  const apple = /iPhone|iPad/.test(navigator.userAgent);
  const help = apple ? 'در Safari همین صفحه را باز کنید، دکمهٔ اشتراک‌گذاری و بعد «Add to Home Screen» را بزنید. اعلان را از داخل آن آیکن روشن کنید.'
    : 'از منوی مرورگر «Install app» یا «Add to Home screen» را بزنید.';
  return panel('اپ و اعلان‌ها', null, el('ul', 'rows',
    installed() ? null : el('li', '', el('div', 'grow', el('b', '', 'نصب روی گوشی'), el('p', 'soft small', help))),
    el('li', '', el('div', 'grow', el('b', '', 'اعلان سفارش تازه'), el('p', 'soft small', canPush() ? 'رسید تازه، فروش از کیف پول و پیام پشتیبانی' : apple ? 'روی آیفون فقط بعد از نصب روی صفحهٔ اصلی (iOS 16.4 به بالا) کار می‌کند.' : 'این مرورگر اعلان را پشتیبانی نمی‌کند.')),
      canPush() ? btn(Notification.permission === 'granted' ? 'وصل کردن دوباره' : 'روشن کردن', pushOn, 'sm main') : null)));
}

/* ---------- shared pieces ---------- */
const panel = (title, tools, ...kids) => el('section', 'panel', title || tools ? el('header', '', title ? el('h2', '', title) : null, tools) : null, ...kids);
const sec = (title, ...kids) => el('section', 'sec', el('h2', '', title), ...kids);
const empty = (title, text, action) => el('div', 'none2', el('b', '', title), text ? el('p', '', text) : null, action);
const facts = pairs => el('dl', 'facts', pairs.map(([k, v]) => el('div', '', el('dt', '', k), el('dd', '', v))));
const kv = pairs => el('dl', 'kv', pairs.filter(Boolean).map(([k, v, cls]) => el('div', cls || '', el('dt', '', k), el('dd', '', v))));
const meter = (part, whole, tone) => { const i = el('i'); i.style.width = Math.max(0, Math.min(100, whole ? part / whole * 100 : 0)) + '%'; return el('div', 'meter ' + (tone || ''), i); };
const exportBtn = what => { const b = btn('خروجی CSV', async () => {
  const r = await run('export', {what}); if (!r) return;
  const a = el('a', {href: URL.createObjectURL(new Blob([r.csv], {type: 'text/csv'})), download: r.name}); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}, 'mini', 'down'); b.setAttribute('aria-label', 'خروجی CSV'); return b; };
/* cols: [heading, item => content, kind]; kind main and state lead the card on small screens */
function list(cols, items, open) {
  return el('div', 'lister', el('table', '', el('thead', '', el('tr', '', cols.map(c => el('th', {scope: 'col'}, c[0] || el('span', 'sr', 'کارها'))))), el('tbody', '', items.map(item => {
    const tr = el('tr', open ? 'open' : '', cols.map(([h, cell, kind]) => {
      const inner = cell(item), td = el('td', {class: (kind || '') + (inner === '' ? ' none' : ''), 'data-h': h || null}, kind === 'main' && open ? act(el('button', 'name', inner), () => open(item)) : inner); return td; }));
    if (open) tr.onclick = e => { if (!e.target.closest('button,a,input') && !String(getSelection())) open(item); };
    return tr;
  }))));
}
function sw(key, title, on, change, more) {
  const b = act(el('button', {class: 'sw', role: 'switch', 'aria-checked': String(!!on), 'aria-label': title, 'data-f': key}), () => change(!on));
  return el('li', '', el('div', 'grow', el('b', '', title), more ? el('p', 'soft small', more) : null), b);
}
function search(value, label, onterm) {
  const input = el('input', {type: 'search', placeholder: label, 'aria-label': label, enterkeyhint: 'search'}); input.value = value;
  let timer; const fire = () => { clearTimeout(timer); onterm(input.value.trim()); };
  input.oninput = () => { clearTimeout(timer); timer = setTimeout(fire, 450); };
  input.onkeydown = e => { if (e.key === 'Enter') fire(); };
  return el('div', 'box', icon('search'), input);
}
/* A region that reloads alone, so the search box above it keeps the focus. */
function region(fetcher) {
  const box = el('div'); let seq = 0;
  const reload = async () => { const mine = ++seq; if (box.firstChild) box.style.opacity = .5; else box.append(...loading(260));
    let out; try { out = await fetcher(); } catch (e) { out = empty('نتیجه نیامد', e.message, btn('دوباره امتحان کن', reload, '', 'refresh')); }
    if (mine === seq) { box.replaceChildren(...[out].flat().filter(Boolean)); box.style.opacity = ''; } };
  return [box, reload];
}

/* ---------- receipts ---------- */
const shots = new Map();
async function shotInto(box, kind, id) {
  box.className = 'shot'; box.replaceChildren(el('p', 'soft', 'رسید در حال بارگیری است…'));
  const key = kind + id, mine = box.dataset.now = key;
  try {
    if (!shots.has(key)) shots.set(key, (await op('receipt', {kind, id})).image);
    if (box.dataset.now !== mine) return;
    const img = el('img', {alt: 'تصویر رسید پرداخت', src: shots.get(key)});
    img.onerror = () => box.replaceChildren(el('p', 'soft', 'تصویر رسید خوانده نشد؛ در بات ببینید.'));
    box.replaceChildren(act(el('button', {'aria-label': 'بزرگ و کوچک کردن رسید'}, img), () => box.classList.toggle('zoom')));
  } catch (e) { if (box.dataset.now === mine) box.replaceChildren(empty('رسید باز نشد', e.message, btn('دوباره', () => shotInto(box, kind, id), 'sm', 'refresh'))); }
}
/* One desk for every receipt: see the picture, compare the amount, decide, next. */
function review(items, start, changed) {
  let queue = [...items], at = start || 0;
  const s = sheet('modal wide', 'بررسی رسید'), box = el('div', 'shot'), step = n => () => { at = (at + n + queue.length) % queue.length; draw(); };
  const turn_ = el('div', 'acts', iconBtn('رسید قبلی', 'prev', step(-1), 'bare'), iconBtn('رسید بعدی', 'next', step(1), 'bare')); s.root.querySelector('.dh .b').before(turn_);
  const decided = async () => { queue.splice(at, 1); at = Math.min(at, queue.length - 1); if (queue.length) draw(); else s.close(); (changed || refresh)(); };
  const draw = () => {
    const x = queue[at], tick = el('input', {type: 'checkbox'}), check = el('label', 'check', tick, el('span', '', 'این مبلغ را در حساب بانکی دیدم'));
    tick.onchange = () => { check.classList.remove('miss'); s.root.querySelector('.err').textContent = ''; };
    s.title(queue.length > 1 ? `رسید ${num(at + 1)} از ${num(queue.length)}` : 'بررسی رسید');
    s.body.className = 'db desk';
    s.fill(box, el('div', 'talk', el('div', 'head', el('span', 'soft', 'باید واریز شده باشد'), el('span', 'big figure', money(x.amount))),
      kv([['مشتری', btn(x.who || who(x.user), () => openUser(x.user), 'sm')], ['بابت', planName(x.title)], x.name ? ['نام سرویس', x.name] : null, ['زمان ارسال', ago(x.created_at)]])));
    s.actions(check, el('p', {class: 'err', role: 'alert'}), btn('تأیید پرداخت', async () => {
        if (!tick.checked) { check.classList.add('miss'); tick.focus(); return toast('اول واریز را در بانک ببینید و تیک بزنید.', true); }
        if (await run('decide', {kind: x.kind, id: x.id, decision: 'approve'}, 'پرداخت تأیید شد')) await decided();
      }, 'main', 'check'),
      btn('رد رسید', () => confirmBox('رد رسید', `رسید ${money(x.amount)} رد می‌شود و به مشتری خبر می‌رسد.`, 'رد رسید', async () => {
        if (!await run('decide', {kind: x.kind, id: x.id, decision: 'reject'}, 'رسید رد شد')) return false; await decided(); }, true), 'danger', 'x'));
    turn_.hidden = queue.length < 2;
    shotInto(box, x.kind, x.id);
    s.dirty = false;
  };
  draw();
}
const receiptRow = (x, i, all) => el('li', '', el('span', 'badge wait', icon(x.kind === 'topup' ? 'wallet' : x.kind === 'renewal' ? 'refresh' : 'receipt')),
  el('div', 'grow', el('b', '', who(x.user)), el('p', 'soft small', planName(x.title), x.name ? ` (${x.name})` : '', '، ', ago(x.created_at))), el('span', 'amt', money(x.amount)), el('div', 'acts', btn('بررسی', () => review(all, i), 'main sm')));
const todoRow = t => el('li', '', el('span', 'badge stop', icon('bolt')), el('div', 'grow', el('b', '', t.name || t.title), el('p', 'soft small', `${t.kind === 'delivery' ? 'تحویل' : 'تمدید'} ناتمام، ${who(t.user)}`)),
  el('div', 'acts', t.kind === 'delivery' ? btn('باز کردن', () => openOrder(t.id), 'sm') : btn('تلاش دوباره', async () => { if (await run('renewal_retry', {id: t.id}, 'انجام شد')) refresh(); }, 'sm')));
const ticketRow = t => el('li', '', el('span', 'badge', icon('chat')), el('div', 'grow', el('b', '', who(t.user)), el('p', 'soft small', (t.last || 'عکس').slice(0, 70))), el('div', 'acts', btn('پاسخ', () => openTicket(t), 'sm')));

/* ---------- one order ---------- */
const EVENT = {created: 'ثبت سفارش', state_changed: 'تغییر وضعیت', cancelled: 'لغو', migration_snapshot: 'وضعیت اولیه'};
const MODE = {wallet: 'برگشت به کیف پول', returned: 'برگشت به کارت مشتری', never: 'پولی واریز نشده بود', none: 'بدون برگشت پول'};
const ORDER_COLS = [['سرویس', o => o.name && o.name !== o.plan ? o.name : planName(o.plan), 'main'], ['وضعیت', o => tag(stateOf(o)), 'state'], ['کد', o => el('span', 'ltr', o.code || o.id.slice(0, 8))], ['مشتری', o => o.buyer], ['پلن', o => planName(o.plan), 'extra'],
  ['مبلغ', o => money(o.amount), 'num'], ['پرداخت', o => o.method === 'wallet' ? 'کیف پول' : 'کارت', 'extra'], ['زمان', o => ago(o.created_at)]];
function trip(o, state) {
  const steps = o.payment_method === 'wallet' ? ['ثبت', 'پرداخت', 'تحویل'] : ['ثبت', 'رسید', 'تأیید', 'تحویل'], last = steps.length - 1;
  const ended = ['rejected', 'cancelled', 'revoked'].includes(state);
  const done = state === 'revoked' || state === 'delivered' ? last : ['approved', 'delivery_started'].includes(state) ? last - 1 : state === 'awaiting_receipt' || state === 'cancelled' ? 0 : 1;
  const shown = ended ? [...steps.slice(0, done + 1), state === 'rejected' ? 'رد شد' : 'لغو شد'] : steps;
  return el('ol', {class: 'line trip', 'aria-label': 'مسیر سفارش'}, shown.map((t, i) => el('li', ended && i === shown.length - 1 ? 'end' : i > done ? 'todo' : i === done ? 'now' : '', el('span', 'dot'), t)));
}
function openOrder(id) {
  const s = sheet('drawer', 'سفارش'), box = el('div', 'shot'); box.hidden = true;
  const again = async () => { refresh(); await fill(); };
  const fill = async () => {
    let r; try { r = await op('order', {id}); } catch (e) { s.actions(); return s.fill(empty('سفارش باز نشد', e.message, btn('دوباره امتحان کن', fill, 'main', 'refresh'))); }
    const o = r.order, revoked = r.revocations.find(x => !x.restored_at), state = revoked ? 'revoked' : stateOf(o), paid = ['approved', 'delivery_started', 'delivered'].includes(o.status), live = r.live;
    s.title(planName(o.display_name || o.plan_name));
    const usage = live && live.limit ? live.used / live.limit : 0;
    s.fill(el('div', 'head', el('span', 'big figure', money(o.amount_toman)), el('div', 'acts', tag(state), copy(o.public_code || o.id))), trip(o, state),
      kv([['مشتری', btn(r.buyer.name, () => { s.close(); openUser(o.buyer_id); }, 'sm')], ['پلن', planName(o.plan_name)], ['پرداخت', o.payment_method === 'wallet' ? 'کیف پول' : 'کارت‌به‌کارت'], ['زمان ثبت', date(o.created_at)]]),
      box,
      live ? sec('سرویس روی سرور', tag(live.status), live.limit ? meter(live.used, live.limit, usage > .95 ? 'stop' : usage > .8 ? 'wait' : '') : null,
        kv([['مصرف', `${num(live.used / 1073741824, 2)} از ${live.limit ? num(live.limit / 1073741824, 1) + ' گیگ' : 'نامحدود'}`], ['انقضا', live.expire ? date(live.expire) : 'از اولین اتصال'], ['نام روی پنل', copy(r.username)]]))
        : r.username ? sec('سرویس روی سرور', el('p', 'soft', 'اطلاعات زندهٔ این سرویس الان از سرور نیامد.'), copy(r.username)) : null,
      r.link ? sec('لینک اشتراک', copy(r.link)) : null,
      r.revocations.length ? sec('سابقهٔ لغو', el('ul', 'rows', r.revocations.map(x => el('li', '', el('div', 'grow', el('b', '', x.reason), el('p', 'soft small', MODE[x.mode], x.refund_toman ? `، ${money(x.refund_toman)}` : '', `، ${date(x.created_at)}`)), x.restored_at ? mark('برگردانده شد', 'ok') : null)))) : null,
      r.renewals.length ? sec('تمدیدها', el('ul', 'rows', r.renewals.map(x => el('li', '', el('b', 'grow', money(x.amount)), tag(x.status), el('span', 'soft small', ago(x.created_at)))))) : null,
      sec('خط زمانی', el('ul', 'rows', r.events.map(x => el('li', '', el('span', 'grow', EVENT[x.event] || x.event), x.status ? tag(x.status) : null, el('span', 'soft small', date(x.created_at)))))));
    s.actions(
      revoked ? btn('برگرداندن سفارش', () => confirmBox('برگرداندن سفارش', 'سرویس دوباره روی سرور روشن می‌شود. اگر پول به کیف پول برگشته بود، دوباره کم می‌شود.', 'برگرداندن سفارش',
        async () => { if (!await run('restore', {id}, 'سفارش برگشت')) return false; again(); }), 'main', 'undo') : null,
      o.status === 'pending_review' ? btn('بررسی رسید', () => review([{kind: 'order', id, user: o.buyer_id, who: r.buyer.name, amount: o.amount_toman, title: o.plan_name, name: o.display_name, created_at: o.created_at}], 0, again), 'main', 'receipt') : null,
      o.status === 'approved' ? btn('تلاش دوبارهٔ تحویل', async () => { if (await run('deliver', {id}, 'تحویل دوباره انجام شد')) again(); }, 'main', 'bolt') : null,
      r.receipt && o.status !== 'pending_review' ? btn('دیدن رسید', () => { box.hidden = !box.hidden; if (!box.hidden) { shotInto(box, 'order', id); box.scrollIntoView({block: 'nearest', behavior: still() ? 'auto' : 'smooth'}); } }, '', 'eye') : null,
      btn('پیام به مشتری', () => messageDialog(o.buyer_id, r.buyer.name), '', 'chat'),
      paid ? btn('لغو سفارش', () => revokeDialog(o, r.buyer.name, again), 'danger', 'ban') : null);
  };
  s.fill(loading(70, 60, 180, 160)); fill();
}
/* Two steps on purpose: what you chose, then exactly what will happen. */
function revokeDialog(o, buyer, done) {
  const s = sheet('modal', 'لغو سفارش'), name = planName(o.display_name || o.plan_name), byCard = o.payment_method === 'card';
  const reason = field({label: 'علت (برای مشتری فرستاده می‌شود)', type: 'area', max: 500, quick: ['واریز شما در حساب دیده نشد.', 'رسید ارسالی درست نبود.', 'به درخواست خودتان لغو شد.']});
  const mode = field({label: 'پول مشتری چه می‌شود؟', type: 'choice', value: 'wallet', tall: true, options: [['wallet', MODE.wallet, 'پول همین الان به کیف پول مشتری اضافه می‌شود.'],
    ...(byCard ? [['returned', MODE.returned, 'خودتان کارت‌به‌کارت کرده‌اید؛ اینجا فقط ثبت می‌شود.'], ['never', MODE.never, 'رسید اشتباه بوده؛ مبلغ از درآمد کم می‌شود.']] : []), ['none', MODE.none, 'پول نزد فروشگاه می‌ماند.']]});
  const refund = field({label: 'مبلغ برگشتی (تومان)', type: 'money', value: o.amount_toman});
  const err = el('p', {class: 'err', role: 'alert'}), backs = () => ['wallet', 'returned'].includes(mode.value);
  const show = () => { refund.node.hidden = !backs(); }; mode.node.addEventListener('change', show); show();
  const first = () => { s.fill(el('p', 'soft', `«${name}»، ${money(o.amount_toman)}، ${buyer}`), reason.node, mode.node, refund.node, err); s.actions(btn('ادامه', second, 'main'), btn('انصراف', () => s.close())); s.body.scrollTop = 0; reason.input.focus(); };
  const second = () => {
    const n = reason.value.trim().length, amount = latin(refund.value); err.textContent = '';
    if (n < 3) { err.textContent = 'علت لغو را بنویسید (دست‌کم ۳ نویسه).'; return reason.input.focus(); }
    if (backs() && (!/^\d+$/.test(amount) || Number(amount) > o.amount_toman)) { err.textContent = `مبلغ برگشتی باید بین صفر و ${money(o.amount_toman)} باشد.`; return refund.input.focus(); }
    const back = btn('برگشت و اصلاح', first);
    s.fill(el('p', 'note bad', icon('ban'), 'با زدن دکمهٔ قرمز، این کارها همین الان انجام می‌شود:'),
      kv([['سرویس', `«${name}» روی سرور قطع می‌شود`], ['پول', backs() ? `${money(amount)}، ${MODE[mode.value]}` : MODE[mode.value]], ['پیام به ' + buyer, reason.value.trim()]]), el('p', 'soft small', 'اگر اشتباه شد، از صفحهٔ همین سفارش برمی‌گردد.'), err);
    s.actions(btn('لغو و قطع سرویس', async () => { err.textContent = '';
      if (!await run('revoke', {id: o.id, reason: reason.value, mode: mode.value, refund: latin(refund.value)}, 'سفارش لغو شد و به مشتری خبر رفت')) return; s.close(); done(); }, 'main danger', 'ban'), back);
    back.focus();
  };
  first();
}
const messageDialog = (id, name) => ask(name ? 'پیام به ' + name : 'پیام به مشتری', [{key: 'text', label: 'متن پیام', type: 'area', max: 2000, hint: 'از طرف پشتیبانی در تلگرام می‌رسد'}], async v => !!await run('message', {id, text: v.text}, 'پیام فرستاده شد'), {yes: 'فرستادن پیام'});

/* ---------- one customer ---------- */
const userName = u => u.name || (u.username ? '@' + u.username : 'کاربر ' + u.id);
const signed = v => Number(latin(v)) || 0;
function openUser(id) {
  const s = sheet('drawer', 'کاربر');
  const again = async () => { refresh(); await fill(); };
  const all = term => { sweep(true); Object.assign(filters, {term: String(term), status: '', page: 0}); return go('orders'); };
  const fill = async () => {
    let u, f; try { [u, f] = await Promise.all([op('user', {id}), op('crm_file', {id})]); } catch (e) { s.actions(); return s.fill(empty('کاربر باز نشد', e.message, btn('دوباره امتحان کن', fill, 'main', 'refresh'))); }
    s.title(userName(u));
    s.fill(u.blocked ? el('p', 'note bad', icon('ban'), 'این کاربر مسدود است و نمی‌تواند از بات استفاده کند.') : null,
      el('div', 'head', el('span', 'soft', 'موجودی کیف پول'), el('span', 'big figure', money(u.balance)), el('div', 'acts', copy(u.id), u.username ? copy('@' + u.username) : null)),
      facts([['خرید موفق', num(u.purchases)], ['دعوت‌شده', num(u.invited)], ['نمایندگی', u.reseller ? num(u.reseller) + '٪ تخفیف' : 'ندارد'], ['عضویت', ago(u.created_at)], ['اکانت تست', u.trial_at ? ago(u.trial_at) : 'نگرفته']]),
      el('div', 'acts', btn(u.reseller ? 'تغییر نمایندگی' : 'نماینده کردن', () => percentDialog(id, u.reseller, again), '', 'partner'),
        btn(u.blocked ? 'رفع مسدودی' : 'مسدود کردن', () => confirmBox(u.blocked ? 'رفع مسدودی' : 'مسدود کردن کاربر', u.blocked ? 'دوباره می‌تواند از بات استفاده کند.' : 'دیگر نمی‌تواند از بات استفاده کند.', u.blocked ? 'رفع مسدودی' : 'مسدود کردن',
          async () => { if (!await run('block', {id, blocked: !u.blocked}, u.blocked ? 'مسدودی برداشته شد' : 'کاربر مسدود شد')) return false; again(); }, !u.blocked), u.blocked ? '' : 'danger', 'ban')),
      sec('سفارش‌های اخیر', u.orders.length ? [el('ul', 'rows', u.orders.map(o => el('li', '', el('div', 'grow', act(el('button', 'name', o.name), async () => {
          const found = await run('orders', {status: '', term: o.ref, page: 0}); if (!found) return; if (found.orders.length === 1) openOrder(found.orders[0].id); else all(o.ref); }),
          el('p', 'soft small', money(o.amount), '، ', ago(o.created_at))), tag(o.status)))), el('div', 'more', btn('همهٔ سفارش‌های این کاربر', () => all(id), '', 'list'))] : empty('هنوز سفارشی ندارد')),
      crmBox(id, f.crm, again), sec('خط زمانی', timeline(f.events)));
    s.actions(btn('پیام', () => messageDialog(id, userName(u)), 'main', 'chat'), btn('تغییر کیف پول', () => ask('تغییر کیف پول', [
        {key: 'way', label: `موجودی الان ${money(u.balance)}`, type: 'choice', value: '1', options: [['1', 'اضافه شود'], ['-1', 'کم شود']]},
        {key: 'amount', label: 'مبلغ (تومان)', type: 'money'}, {key: 'reason', label: 'علت (برای مشتری)', max: 300}], async v => {
      if (!await run('wallet_adjust', {id, amount: Math.abs(signed(v.amount)) * Number(v.way), reason: v.reason}, 'کیف پول تغییر کرد')) return false; again(); }, {yes: 'ثبت تغییر'}), '', 'wallet'));
  };
  s.fill(loading(110, 90, 220)); fill();
}
const percentDialog = (id, now, done) => ask('نمایندگی فروش', [{key: 'percent', label: 'درصد تخفیف خرید از کیف پول', value: now || 15, type: 'number', hint: 'صفر یعنی نمایندگی برداشته شود'}], async v => {
  if (!await run('reseller', {id, percent: Number(latin(v.percent)) || 0}, 'نمایندگی ثبت شد')) return false; done(); });

/* ---------- one conversation ---------- */
const drafts = new Map();
function openTicket(t) {
  const s = sheet('drawer', who(t.user));
  const text = el('textarea', {class: 'in', rows: 2, 'aria-label': 'پاسخ شما', placeholder: 'پاسخ را بنویسید…', maxlength: 3000}); text.value = drafts.get(t.id) || '';
  text.addEventListener('input', e => { drafts.set(t.id, text.value); e.stopPropagation(); });  // The draft is kept, so closing loses nothing.
  const fill = async () => {
    let r; try { r = await op('ticket', {id: t.id}); } catch (e) { return s.fill(empty('گفتگو باز نشد', e.message, btn('دوباره امتحان کن', fill, 'main', 'refresh'))); }
    s.fill(el('div', 'talk', r.messages.map(m => el('div', 'say' + (m.direction === 'admin' ? ' me' : ''), el('span', 'sr', m.direction === 'admin' ? 'شما: ' : 'مشتری: '), m.body ? el('p', '', m.body) : null, m.photo ? el('p', 'soft small', 'عکس فرستاده؛ در بات ببینید.') : null, el('time', '', date(m.created_at))))), el('p', {class: 'err', role: 'alert'}));
    s.body.scrollTop = s.body.scrollHeight;
  };
  const send = btn('فرستادن', async () => {
    if (!text.value.trim()) return text.focus();
    if (await run('reply', {id: t.id, text: text.value}, 'پاسخ فرستاده شد')) { drafts.delete(t.id); text.value = ''; refresh(); await fill(); } }, 'main', 'send');
  text.onkeydown = e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send.click(); } };
  const put = line => { text.value = text.value ? text.value + '\n' + line : line; drafts.set(t.id, text.value); text.focus(); };
  const ready = el('div', 'quick'), showReady = lines => ready.replaceChildren(...lines.map(q => act(el('button', '', q), () => put(q))), btn('ویرایش پاسخ‌ها', () => editReplies(lines, showReady), 'sm'));
  op('prefs').then(x => showReady(x.replies)).catch(() => {});
  s.foot.className = 'df write';
  s.actions(text, ready,
    el('div', 'acts', send, btn('مشتری', () => openUser(t.user), '', 'users'), btn('بستن گفتگو', () => confirmBox('بستن گفتگو', 'این تیکت از فهرست باز بیرون می‌رود.', 'بستن گفتگو', async () => { if (!await run('close', {id: t.id}, 'گفتگو بسته شد')) return false; s.close(); refresh(); }), 'danger')));
  s.fill(loading(70, 70)); fill(); if (matchMedia('(hover:hover)').matches) text.focus();
}

/* ---------- charts ---------- */
let span = 30;
function sales(days) {
  const byDay = Object.fromEntries(days.map(d => [d.day, d]));
  const series = [...Array(30)].map((_, i) => { const day = new Date(Date.now() - (29 - i) * 864e5).toISOString().slice(0, 10); return {day, total: byDay[day]?.total || 0, n: byDay[day]?.n || 0}; });
  const sum = rows => rows.reduce((a, d) => a + d.total, 0), box = el('div');
  const label = (d, long) => new Date(d).toLocaleDateString('fa-IR', long ? {weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC'} : {day: 'numeric', month: 'short', timeZone: 'UTC'});
  const draw = () => {
    const rows = series.slice(-span), total = sum(rows), before = span === 7 ? sum(series.slice(-14, -7)) : 0, count = rows.reduce((a, d) => a + d.n, 0);
    const top = Math.max(1, ...rows.map(d => d.total)), unit = 10 ** Math.floor(Math.log10(top / 3)), step = [1, 2, 2.5, 5, 10].map(m => m * unit).find(x => x * 3 >= top) || unit * 10, high = step * Math.ceil(top / step);
    const tip = el('div', {class: 'tip', 'aria-live': 'polite'}); tip.hidden = true;
    const cols = rows.map(d => { const bar = el('i'); bar.style.height = d.total / high * 100 + '%'; if (!d.total) bar.hidden = true; return el('div', 'col', bar); });
    const field_ = el('div', 'field'), plot = el('div', {class: 'plot', tabindex: 0, role: 'group', 'aria-label': `نمودار فروش ${num(span)} روز؛ با کلیدهای چپ و راست روزها را ببینید`});
    let at = -1;
    const pick = i => {
      cols[at]?.classList.remove('on'); at = i; tip.hidden = i < 0; if (i < 0) return;
      const d = rows[i]; cols[i].classList.add('on'); tip.replaceChildren(el('b', '', money(d.total)), `${label(d.day, true)}، ${num(d.n)} فروش`);
      const w = plot.clientWidth, x = cols[i].offsetLeft + cols[i].offsetWidth / 2 + field_.offsetLeft, half = tip.offsetWidth / 2; tip.style.left = Math.max(half, Math.min(w - half, x)) + 'px';
    };
    cols.forEach((c, i) => { c.onpointerenter = () => pick(i); });
    plot.onpointerleave = () => pick(-1); plot.onblur = () => pick(-1);
    plot.onkeydown = e => { const m = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (m) { e.preventDefault(); pick(Math.max(0, Math.min(rows.length - 1, at < 0 ? rows.length - 1 : at + m))); } };
    const ticks = []; for (let v = 0; v <= high + 1; v += step) ticks.push(v);
    const at_ = (node, v) => { node.style.bottom = v / high * 100 + '%'; return node; };
    const marks = span === 7 ? [0, 1, 2, 3, 4, 5, 6] : innerWidth < 700 ? [0, 10, 19, 29] : [0, 6, 12, 18, 24, 29];
    field_.append(el('div', 'cols30', ticks.map(v => at_(el('hr'), v)), cols), el('div', 'days', marks.map(i => { const t = el('span', '', i === rows.length - 1 ? 'امروز' : label(rows[i].day)); t.style.left = (i === 0 ? 0 : i === rows.length - 1 ? 100 : (i + .5) / rows.length * 100) + '%'; return t; })));
    plot.append(el('div', 'ticks', ticks.map(v => at_(el('span', '', short(v)), v))), field_, tip);
    const change = before ? Math.round((total - before) / before * 100) : null;
    box.replaceChildren(el('div', 'fig', el('span', 'big figure', money(total)), el('span', 'soft', `${num(count)} سفارش`, change === null ? '' : `، ${num(Math.abs(change))}٪ ${change < 0 ? 'کمتر' : 'بیشتر'} از هفتهٔ قبل`)),
      total ? plot : empty('در این بازه فروشی نبوده است'));
  };
  const seg = el('div', {class: 'seg', role: 'group', 'aria-label': 'بازه'}, [[7, '۷ روز'], [30, '۳۰ روز']].map(([n, t]) => act(el('button', {'aria-pressed': String(span === n)}, t), e => { span = n; seg.childNodes.forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget || b.textContent === t))); draw(); })));
  draw();
  const out = panel('فروش', seg, box); out.classList.add('chart'); return out;
}
function statement(f, full) {
  const parts = [['سود خالص', f.profit, 'var(--line)'], ['هزینهٔ ترافیک', f.traffic_cost, 'var(--soft)'], ['هزینه‌های دیگر', f.expenses, 'var(--rest)']];
  const key = (t, c) => el('span', {class: 'key', '--c': c}, t);
  const split = el('div', {class: 'split', role: 'img', 'aria-label': 'سهم سود و هزینه از درآمد'}, parts.map(([, v, c]) => { if (v <= 0) return null; const i = el('i', {'--c': c}); i.style.flexGrow = v; return i; }));
  return [el('div', 'fig', el('span', 'big figure', money(f.income)), el('span', 'soft', 'درآمد تا امروز')), f.income > 0 && f.profit >= 0 ? split : null,
    kv([full && ['فروش با کارت', money(f.order_income)], full && ['تمدیدها', money(f.renewal_income)], full && ['شارژ کیف پول', money(f.topup_income)], full && ['مانده از سفارش‌های لغوشده', money(f.revoked_income)],
      [key(`هزینهٔ ترافیک (${num(f.used_bytes / 1073741824, 1)} گیگ)`, parts[1][2]), money(f.traffic_cost)], [key('هزینه‌های دیگر', parts[2][2]), money(f.expenses)], [key('سود خالص', parts[0][2]), money(f.profit), 'sum']])];
}
const settle = f => [meter(f.settled, f.partner_share), kv([['سهم هر شریک', money(f.partner_share)], ['تسویه‌شده', money(f.settled)], ['منتظر تسویه', money(f.pending), 'sum']])];

/* ---------- pages ---------- */
let seen = false;
const filterGo = status => { Object.assign(filters, {status, term: '', page: 0}); go('orders'); };
const toman = v => Number(latin(v)) || 0;
const VIEWS = {
  trials: () => trialsView(),
  expiring: () => expiringView(),
  crm: () => crmView(),
  health: () => healthView(),
  report: () => reportView(),
  dash: async () => {
    const o = over, today = o.days.find(d => d.day === new Date().toISOString().slice(0, 10)), talk = o.tickets.filter(t => t.direction !== 'admin');
    const stops = [['بدون رسید', o.extra.unpaid, 'سفارش ثبت کرده‌اند', () => filterGo('awaiting_receipt'), 'idle'], ['منتظر تأیید', o.receipts.length, 'رسید فرستاده‌اند', () => o.receipts.length ? review(o.receipts, 0) : go('receipts'), o.receipts.length ? 'wait' : ''],
      ['منتظر تحویل', o.todo.length, 'پرداخت شده، نرسیده', () => filterGo('approved'), o.todo.length ? 'wait' : ''], ['تحویل‌شده', o.counts.services, 'سرویس تا امروز', () => filterGo('delivered'), '']];
    const jobs = [...o.receipts.map(receiptRow), ...o.todo.map(todoRow), ...talk.map(ticketRow)];
    const best = Math.max(1, ...o.top.map(t => t.total)), drawn = seen; seen = true;  // The line draws itself once, not on every refresh.
    return [panel(null, null, el('ol', {class: 'line hero' + (drawn ? '' : ' draw'), 'aria-label': 'مسیر سفارش‌ها'}, stops.map(([t, n, sub, run_, tone], i) => el('li', {class: tone, '--i': i}, act(el('button', '', el('span', 'n big', num(n)), el('span', 'dot'), el('span', 'lab', t), el('span', 'sub', sub)), run_))))),
      el('div', 'cols', el('div', 'c5', panel(jobs.length ? `${num(jobs.length)} کار منتظر شما` : 'کارهای امروز', null, jobs.length ? el('ul', 'rows brk', jobs.slice(0, 8)) : empty('همه‌چیز رسیدگی شده است', 'رسید، تحویل یا تیکت بی‌پاسخی ندارید.'),
          jobs.length > 8 ? el('p', 'soft small', `و ${num(jobs.length - 8)} مورد دیگر در «رسیدها» و «تیکت‌ها»`) : null)), el('div', 'c7', sales(o.days))),
      el('div', 'cols', el('div', 'c7', panel('پول', btn('جزئیات', () => go('finance'), 'sm'), ...statement(o.report))),
        el('div', 'c5', panel('پرفروش‌ترین پلن‌ها در ۳۰ روز', null, o.top.length ? el('ul', 'rank', o.top.map(t => el('li', '', el('div', 't', el('b', '', planName(t.name)), el('span', 'soft', `${num(t.n)} فروش، ${short(t.total)}`)), meter(t.total, best)))) : empty('هنوز فروشی نیست')))),
      panel('مشتری‌ها', null, facts([['سفارش امروز', num(today?.n)], ['فروش امروز', short(today?.total) + ' تومان'], ['مشتری', num(o.extra.customers)], ['همهٔ کاربران', num(o.counts.users)], ['کاربر تازه (۷ روز)', num(o.extra.new_users)],
        ['اکانت تست', num(o.counts.trials)], ['امتیاز اتصال', o.rating.count ? `${num(o.rating.average, 1)} از ۵ (${num(o.rating.count)})` : 'بدون نظر'], ['لغو توسط شما', num(o.extra.revoked)]]))];
  },
  receipts: async () => {
    const t = await op('topups'), rows = over.receipts;
    return [panel('منتظر بررسی', null, rows.length ? el('ul', 'rows brk', rows.map(receiptRow)) : empty('رسیدی منتظر نیست', 'رسید تازه همین‌جا و در تلگرام به شما می‌رسد.')),
      panel('شارژهای کیف پول', null, t.topups.length ? list([['کاربر', x => x.buyer, 'main'], ['وضعیت', x => tag(x.status === 'approved' ? 'completed' : x.status), 'state'], ['مبلغ', x => money(x.amount), 'num'], ['زمان', x => ago(x.created_at)],
        ['', x => x.status === 'approved' ? el('div', 'acts', btn('لغو شارژ', () => ask('لغو شارژ', [{key: 'reason', label: 'علت (برای مشتری)', type: 'area', max: 500}], async v => { if (!await run('topup_revoke', {id: x.id, reason: v.reason}, 'شارژ لغو شد')) return false; refresh(); },
          {yes: 'لغو شارژ', danger: true, note: `${money(x.amount)} از کیف پول ${x.buyer} کم می‌شود.`}), 'danger sm')) : '', 'act']], t.topups, x => openUser(x.user)) : empty('هنوز شارژی ثبت نشده است'))];
  },
  tickets: async () => {
    const rows = [...over.tickets].sort((a, b) => (a.direction === 'admin') - (b.direction === 'admin'));
    return panel('گفتگوهای باز', null, rows.length ? list([['مشتری', t => who(t.user), 'main'], ['وضعیت', t => t.direction === 'admin' ? mark('پاسخ داده‌اید', 'ok') : mark('منتظر پاسخ شما', 'wait'), 'state'], ['آخرین پیام', t => (t.last || 'عکس').slice(0, 90), 'wide'], ['شروع گفتگو', t => ago(t.created_at)]], rows, openTicket)
      : empty('تیکت بازی ندارید', 'پیام‌های تازهٔ مشتری‌ها اینجا دیده می‌شود.'));
  },
  orders: async () => {
    const STATUS = [['', 'همه'], ['paid', 'پرداخت‌شده'], ['pending_review', 'منتظر بررسی'], ['approved', 'تحویل‌نشده'], ['delivered', 'تحویل‌شده'], ['awaiting_receipt', 'بدون رسید'], ['revoked', 'لغوشده توسط شما'], ['rejected', 'ردشده']];
    const [box, reload] = region(async () => {
      const r = await op('orders', {status: filters.status, term: filters.term, page: filters.page}), move = d => () => { filters.page += d; scrollTo(0, 0); return reload(); };
      return [r.orders.length ? list(ORDER_COLS, r.orders, o => openOrder(o.id)) : empty('سفارشی پیدا نشد', filters.term || filters.status ? 'جستجو یا فیلتر را عوض کنید.' : '', filters.term || filters.status ? btn('پاک کردن فیلترها', () => filterGo('')) : null),
        filters.page || r.more ? el('div', 'more', filters.page ? btn('قبلی', move(-1), '', 'prev') : null, el('span', 'soft', 'صفحهٔ ' + num(filters.page + 1)), r.more ? btn('بعدی', move(1), '', 'next') : null) : null];
    });
    const chips = el('div', {class: 'chips', role: 'group', 'aria-label': 'وضعیت سفارش'}, STATUS.map(([key, title]) => act(el('button', {class: 'chip', 'aria-pressed': String(key === filters.status)}, title), () => {
      filters.status = key; filters.page = 0; chips.childNodes.forEach((c, i) => c.setAttribute('aria-pressed', String(STATUS[i][0] === key))); return reload(); })));
    await reload();
    return [el('div', 'bar', search(filters.term, 'کد، نام سرویس، مشتری یا آیدی…', v => { if (v === filters.term) return; filters.term = v; filters.page = 0; reload(); }), exportBtn('orders')), chips, panel(null, null, box)];
  },
  users: async () => {
    const [box, reload] = region(async () => {
      const r = await op('users', {term: filters.users});
      return [el('p', 'soft small', filters.users ? `${num(r.users.length)} نتیجه` : 'تازه‌ترین کاربران'), r.users.length ? list([['کاربر', userName, 'main'], ['وضعیت', u => u.blocked ? mark('مسدود', 'stop') : mark('فعال', 'ok'), 'state'], ['آیدی', u => el('span', 'ltr', u.id)], ['کیف پول', u => money(u.balance), 'num'], ['خرید موفق', u => num(u.purchases), 'num'], ['عضویت', u => ago(u.created_at)]], r.users, u => openUser(u.id))
        : empty('کاربری پیدا نشد', 'با اسم، یوزرنیم، آیدی عددی یا کد سفارش جستجو کنید.')];
    });
    await reload();
    return [el('div', 'bar', search(filters.users, 'اسم، یوزرنیم، آیدی، کد سفارش…', v => { if (v === filters.users) return; filters.users = v; reload(); }), exportBtn('users')), panel(null, null, box)];
  },
  finance: async () => {
    const f = over.report;
    return [el('div', 'bar', btn('ثبت هزینه', () => entry('expense'), 'main', 'plus'), btn('ثبت تسویه', () => entry('settlement'), '', 'plus'), exportBtn('finance')),
      el('div', 'cols', el('div', 'c7', panel('درآمد و هزینه', null, ...statement(f, true))), el('div', 'c5 view', panel('سهم شریک‌ها', null, ...settle(f)), panel('بدهی به مشتری‌ها', null, facts([['موجودی کیف پول‌ها', money(f.wallet_unspent)], ['سرویس روی سرور', num(f.clients)]])))),
      panel('ثبت‌های مالی', null, over.entries.length ? list([['شرح', e => e.title, 'main'], ['نوع', e => e.kind === 'expense' ? mark('هزینه', 'wait') : mark('تسویه', 'ok'), 'state'], ['مبلغ', e => money(e.amount), 'num'], ['زمان', e => ago(e.created_at)],
        ['', e => el('div', 'acts', btn('ابطال', () => confirmBox('ابطال ثبت مالی', `«${e.title}»، ${money(e.amount)} از حساب‌ها بیرون می‌رود.`, 'ابطال', async () => { if (!await run('void', {id: e.id}, 'ثبت باطل شد')) return false; refresh(); }, true), 'danger sm')), 'act']], over.entries) : empty('هنوز هزینه یا تسویه‌ای ثبت نکرده‌اید'))];
  },
  plans: async () => {
    const names = {volume: 'حجمی', unlimited: 'نامحدود', legacy: 'قدیمی'}, groups = Object.keys(names).filter(c => over.plans.some(p => p.category === c));
    const tile = p => el('article', 'plan' + (p.active ? '' : ' off'), el('div', 't', el('span', 'big figure grow', p.category === 'unlimited' ? 'نامحدود' : num(p.volume) + ' گیگ'),
        act(el('button', {class: 'sw', role: 'switch', 'aria-checked': String(!!p.active), 'aria-label': 'فروش ' + p.name, 'data-f': 'plan' + p.id}), () => savePlan({...p, active: !p.active}, p.active ? 'پلن خاموش شد' : 'پلن روشن شد'))),
      el('div', '', p.category !== 'unlimited' && new RegExp(`^${p.volume}\\D{0,12}$`).test(latin(p.name)) ? null : el('b', '', planName(p.name)), el('p', 'soft small', `${num(p.days)} روزه`, p.category === 'unlimited' ? '' : `، گیگی ${money(p.price / p.volume)}`)), el('div', 'e', el('span', 'amt', money(p.price)), btn('ویرایش', () => editPlan(p), 'sm')));
    return [el('div', 'bar', btn('پلن تازه', () => editPlan({}), 'main', 'plus'), el('span', 'soft', `${num(over.plans.filter(p => p.active).length)} پلن در حال فروش`)),
      ...(groups.length ? groups.map(c => panel(names[c], null, el('div', 'tariff', over.plans.filter(p => p.category === c).map(tile)))) : [panel(null, null, empty('هنوز پلنی ندارید', 'اولین پلن را بسازید تا فروش شروع شود.'))])];
  },
  codes: async () => [el('div', 'bar', btn('کد تازه', addCode, 'main', 'plus')), panel(null, null, over.codes.length ? list([['کد', c => copy(c.code), 'main'],
      ['وضعیت', c => c.active ? (c.expires_at && when(c.expires_at) < Date.now() ? mark('تمام شده', 'idle end') : mark('روشن', 'ok')) : mark('خاموش', 'idle end'), 'state'], ['تخفیف', c => c.fixed_toman ? money(c.fixed_toman) : num(c.percent) + '٪'],
      ['استفاده', c => el('div', '', `${num(c.used)} از ${num(c.max_uses)}`, meter(c.used, c.max_uses))], ['فروش', c => money(c.sales), 'num'], ['تخفیف داده‌شده', c => money(c.given), 'num'], ['مهلت', c => c.expires_at ? date(c.expires_at) : 'همیشه'],
      ['', c => el('div', 'acts', btn(c.active ? 'خاموش کردن' : 'روشن کردن', async () => { if (await run('code_state', {code: c.code, on: !c.active}, c.active ? 'کد خاموش شد' : 'کد روشن شد')) refresh(); }, c.active ? 'danger sm' : 'sm')), 'act']], over.codes)
      : empty('کد تخفیفی ندارید', 'با یک کد، مشتری‌های قدیمی را برگردانید.'))],
  resellers: async () => {
    const r = await op('resellers');
    return [el('div', 'bar', btn('نمایندهٔ تازه', () => ask('نمایندهٔ تازه', [{key: 'id', label: 'آیدی عددی کاربر', type: 'number', hint: 'باید قبلاً بات را باز کرده باشد'}, {key: 'percent', label: 'درصد تخفیف', value: 15, type: 'number'}], async v => {
        if (!await run('reseller', {id: Number(latin(v.id)), percent: Number(latin(v.percent))}, 'نماینده ثبت شد')) return false; refresh(); }, {yes: 'ثبت نماینده'}), 'main', 'plus')),
      panel(null, null, r.resellers.length ? list([['نماینده', x => x.name || (x.username ? '@' + x.username : 'کاربر ' + x.id), 'main'], ['تخفیف', x => mark(num(x.percent) + '٪ تخفیف', 'ok'), 'state'], ['کیف پول', x => money(x.balance), 'num'], ['سرویس این ماه', x => num(x.month_count), 'num'],
        ['فروش این ماه', x => money(x.month_total), 'num'], ['کل فروش', x => money(x.total), 'num'], ['تخفیف داده‌شده', x => money(x.discounted), 'num']], r.resellers, x => openUser(x.id)) : empty('هنوز نماینده‌ای ندارید', 'نماینده با تخفیف ثابت از کیف پول خودش خرید می‌کند.'))];
  },
  send: async () => {
    const r = await op('broadcasts'), size = key => r.segments.find(x => x.key === key)?.size || 0;
    const seg = field({label: 'به چه کسانی؟', type: 'choice', value: r.segments[0]?.key, options: r.segments.map(x => [x.key, x.title, num(x.size) + ' نفر'])}), text = field({label: 'متن پیام', type: 'area', max: 1000, value: drafts.get('send')}); text.input.rows = 6;
    const shown = el('p', ''), draw = () => { drafts.set('send', text.value); shown.textContent = text.value || 'متن پیام اینجا دیده می‌شود.'; }; text.input.addEventListener('input', draw); draw();
    const fire = btn('فرستادن', () => {
      if (!text.value.trim()) return text.input.focus();
      const title = r.segments.find(x => x.key === seg.value)?.title;
      confirmBox('فرستادن پیام همگانی', `این پیام برای ${num(size(seg.value))} نفر (${title}) می‌رود و برنمی‌گردد.`, 'فرستادن پیام', async () => { if (!await run('broadcast', {segment: seg.value, text: text.value}, 'پیام در صف ارسال است')) return false; drafts.delete('send'); refresh(); });
    }, 'main', 'send');
    return [el('div', 'cols', el('div', 'c7', panel('پیام تازه', null, el('div', 'view', seg.node, text.node, el('div', 'acts', fire)))), el('div', 'c5', panel('در تلگرام این‌طور می‌رسد', null, el('div', 'bubble', el('b', '', '📣 اطلاعیه'), el('br'), el('br'), shown)))),
      panel('ارسال‌های اخیر', null, r.recent.length ? el('ul', 'rows', r.recent.map(x => el('li', '', el('div', 'grow', el('b', '', String(x.body || '').slice(0, 110)), meter(x.sent, x.total), el('p', 'soft small', `${num(x.sent)} از ${num(x.total)} رسید`, x.failed ? `، ${num(x.failed)} ناموفق` : '', '، ', ago(x.created_at)))))) : empty('هنوز پیامی نفرستاده‌اید'))];
  },
  growth: async () => {
    const g = over.growth, save = settings => run('growth', {settings}, 'ذخیره شد').then(r => { if (r) refresh(); return !!r; });
    const flip = (key, title, more) => sw(key, title, g[key], on => save({[key]: on}), more), most = Math.max(1, ...g.sizes);
    const tier = i => ask('سطح ' + g.tiers[i].name, [{key: 'name', label: 'نام', value: g.tiers[i].name, max: 30}, {key: 'from', label: 'از مجموع خرید (تومان)', value: g.tiers[i].from, type: 'money'}, {key: 'percent', label: 'درصد تخفیف', value: g.tiers[i].percent, type: 'number', hint: 'بین ۱ تا ۵۰'}],
      v => save({tiers: g.tiers.map((t, n) => n === i ? {name: v.name, from: Number(latin(v.from)), percent: Number(latin(v.percent))} : t)}));
    return el('div', 'cols', el('div', 'c6', panel('روشن و خاموش', null, el('ul', 'rows', flip('club_on', 'باشگاه مشتریان', 'هر چه بیشتر خریده باشند، تخفیف بیشتر'), flip('comeback_on', 'تخفیف برگشت', `${num(g.comeback_percent)}٪ برای کسی که تست گرفته و نخریده`), flip('weekly_on', 'گزارش هفتگی', 'خلاصهٔ هفته در تلگرام شما'), flip('gift_on', 'هدیه دادن سرویس'), flip('addon_on', 'فروش حجم اضافه')))),
      el('div', 'c6 view', panel('سطح‌های باشگاه', null, el('ul', 'rows', g.tiers.map((t, i) => el('li', '', el('div', 'grow', el('b', '', t.name), el('p', 'soft small', `از ${money(t.from)}، ${num(t.percent)}٪ تخفیف، ${num(g.sizes[i])} عضو`), meter(g.sizes[i], most)), btn('ویرایش', () => tier(i), 'sm'))))),
        panel('زمان‌بندی تخفیف برگشت', btn('تنظیم', () => ask('تخفیف برگشت', [['comeback_percent', 'درصد تخفیف'], ['comeback_delay', 'چند ساعت بعد از تست'], ['comeback_valid', 'مهلت استفاده (ساعت)']].map(([key, label]) => ({key, label, value: g[key], type: 'number'})),
          v => save(Object.fromEntries(Object.entries(v).map(([k, x]) => [k, Number(latin(x))])))), 'sm'), facts([['تخفیف', num(g.comeback_percent) + '٪'], ['بعد از تست', num(g.comeback_delay) + ' ساعت'], ['مهلت', num(g.comeback_valid) + ' ساعت']]))));
  },
  settings: async () => {
    const s = over.settings, states = {ok: ['عادی', 'ok'], degraded: ['اختلال', 'wait'], down: ['قطع', 'stop']};
    const item = (key, title, shown, spec = {}, note) => el('li', '', el('div', 'grow', el('p', 'soft small', title), el('b', '', shown)), btn('تغییر', () => ask(title, [{key: 'value', label: title, value: s[key], ...spec}], async v => { if (!await run('set', {key, value: v.value}, 'ذخیره شد')) return false; refresh(); }, {note}), 'sm'));
    const flip = (key, title, on, more) => sw(key, title, on, next => { confirmBox(title, next ? `${title} روشن شود؟` : `${title} برای مشتری‌ها خاموش شود؟`, next ? 'روشن کردن' : 'خاموش کردن', async () => { if (!await run('set', {key, value: next}, next ? 'روشن شد' : 'خاموش شد')) return false; refresh(); }, !next); }, more);
    const warn = 'پول مشتری‌ها به این کارت می‌رود. با تغییر آن، به همهٔ مدیرها خبر داده می‌شود.';
    return el('div', 'cols', el('div', 'c12', appPanel()), ...await securityPanels(), el('div', 'c6', panel('فروشگاه', null, el('ul', 'rows', flip('sales_open', 'فروش', s.sales_open, s.sales_open ? 'مشتری‌ها می‌توانند بخرند' : 'خرید تازه بسته است'),
        item('service_status', 'وضعیت سرویس (مشتری می‌بیند)', mark(...(states[s.service_status] || states.ok)), {type: 'choice', options: Object.entries(states).map(([k, [t]]) => [k, t])}), item('notice', 'اطلاعیهٔ بالای منو', s.notice || 'ندارد', {type: 'area', max: 300, hint: 'خالی یعنی بدون اطلاعیه'}), item('custom_gb_price', 'قیمت هر گیگ دلخواه', money(s.custom_gb_price), {type: 'money'})))),
      el('div', 'c6 view', panel('دریافت پول', null, el('div', 'cardno', el('span', 'ltr', String(s.card_number || '').replace(/(\d{4})(?=\d)/g, '$1 ')), el('span', '', s.card_holder || '—')),
          el('ul', 'rows', item('card_number', 'شماره کارت', el('span', 'ltr', s.card_number), {type: 'number'}, warn), item('card_holder', 'نام صاحب کارت', s.card_holder || 'ندارد', {max: 100}, warn))),
        panel('تست و هزینه', null, el('ul', 'rows', flip('trial_on', 'اکانت تست', s.trial_on), item('trial_mb', 'حجم تست (مگابایت)', num(s.trial_mb), {type: 'number'}), item('cost_per_gb', 'هزینهٔ هر گیگ برای شما', money(s.cost_per_gb), {type: 'money'}), el('li', '', el('span', 'grow', 'اتصال به پنل سرور'), s.panel ? mark('وصل', 'ok') : mark('وصل نیست', 'stop'))))));
  },
  log: async () => panel('آخرین کارهای مدیریتی', null, over.log.length ? el('ul', 'rows', over.log.map(l => el('li', '', el('div', 'grow', el('b', '', l.detail), el('p', 'soft small', who(l.admin_id))), el('span', 'soft small', ago(l.created_at))))) : empty('هنوز کاری ثبت نشده است')),
};
const entry = kind => { const title = kind === 'expense' ? 'ثبت هزینه' : 'ثبت تسویه'; return ask(title, [{key: 'amount', label: 'مبلغ (تومان)', type: 'money'}, {key: 'title', label: 'شرح', max: 200, ph: kind === 'expense' ? 'مثلاً اجارهٔ سرور' : 'مثلاً پرداخت به شریک'}], async v => {
  if (!await run('entry', {kind, amount: latin(v.amount), title: v.title}, 'ثبت شد')) return false; refresh(); }, {yes: title}); };
async function savePlan(p, done) {
  const ok = await run('plan', {plan: {id: p.id, name: p.name, category: p.category, price: latin(p.price), volume: latin(p.volume), days: latin(p.days), active: p.active}}, done || 'پلن ذخیره شد'); if (ok) refresh(); return !!ok;
}
const editPlan = p => ask(p.id ? 'ویرایش پلن' : 'پلن تازه', [{key: 'name', label: 'نام', value: p.name, max: 60}, {key: 'category', label: 'دسته', value: p.category || 'volume', type: 'choice', options: [['volume', 'حجمی'], ['unlimited', 'نامحدود'], ['legacy', 'قدیمی']]},
  {key: 'volume', label: 'حجم (گیگ)', value: p.volume, type: 'number', show: v => v.category !== 'unlimited'}, {key: 'days', label: 'مدت (روز)', value: p.days || 30, type: 'number'}, {key: 'price', label: 'قیمت (تومان)', value: p.price, type: 'money'},
  {key: 'active', label: 'فروش', value: p.active === 0 ? '0' : '1', type: 'choice', options: [['1', 'روشن'], ['0', 'خاموش']]}], v => savePlan({id: p.id, ...v, active: v.active === '1'}), {yes: 'ذخیرهٔ پلن'});
const addCode = () => ask('کد تخفیف تازه', [{key: 'code', label: 'کد', hint: 'خالی بگذارید تا خودکار ساخته شود'}, {key: 'kind', label: 'نوع تخفیف', value: 'percent', type: 'choice', options: [['percent', 'درصدی'], ['fixed', 'مبلغ ثابت']]},
  {key: 'percent', label: 'درصد', value: 10, type: 'number', show: v => v.kind === 'percent'}, {key: 'cap_toman', label: 'سقف تخفیف (تومان)', type: 'money', hint: 'خالی یعنی بدون سقف', show: v => v.kind === 'percent'}, {key: 'fixed_toman', label: 'مبلغ تخفیف (تومان)', type: 'money', show: v => v.kind === 'fixed'},
  {key: 'min_toman', label: 'حداقل خرید (تومان)', type: 'money', hint: 'خالی یعنی بدون حداقل'}, {key: 'max_uses', label: 'چند بار قابل استفاده', value: 100, type: 'number'}, {key: 'days', label: 'مهلت (روز)', value: 30, type: 'number', hint: 'صفر یعنی همیشه'},
  {key: 'first_only', label: 'برای چه خریدی؟', value: '0', type: 'choice', options: [['0', 'همهٔ خریدها'], ['1', 'فقط خرید اول']]}], async ({kind, ...v}) => {
  const data = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, k === 'code' ? x : toman(x)])); data.first_only = v.first_only === '1';
  if (kind === 'fixed') { data.percent = 0; data.cap_toman = 0; } else data.fixed_toman = 0;
  const r = await run('code_save', data); if (!r) return false; toast(`کد ${r.code} ساخته شد`); refresh(); }, {yes: 'ساختن کد'});

/* ---------- test accounts and their follow-up ---------- */
const STAGE = {new: ['پیگیری نشده', 'idle'], contacted: ['پیام داده‌ام', 'go-on'], interested: ['علاقه‌مند', 'wait'], lost: ['منصرف', 'stop']};
const trialState = t => t.orders ? ['خرید کرده', 'ok'] : t.unpaid ? ['سفارش پرداخت‌نشده', 'wait'] : t.used > 0 ? ['تست کرده، نخریده', 'go-on'] : ['هنوز وصل نشده', 'idle'];
const mb = v => v >= 1073741824 ? num(v / 1073741824, 2) + ' گیگ' : num(v / 1048576) + ' مگ';
const TRIAL_FILTERS = [['', 'همه', () => true], ['hot', 'تست کرده، نخریده', t => !t.orders && t.used > 0], ['cold', 'وصل نشده', t => !t.orders && !t.used],
  ['unpaid', 'پرداخت‌نشده', t => t.unpaid && !t.orders], ['bought', 'خریدار', t => t.orders > 0]];
let trialFilter = '';
async function trialsView() {
  const all = (await op('trials')).trials, count = f => all.filter(f).length, bought = count(t => t.orders > 0);
  const table = el('div'), draw = () => {
    const rows = all.filter(TRIAL_FILTERS.find(f => f[0] === trialFilter)[2]);
    table.replaceChildren(rows.length ? list([['مشتری', t => t.who, 'main'], ['وضعیت', t => mark(...trialState(t)), 'state'], ['پیگیری', t => mark(...(STAGE[t.stage] || STAGE.new))], ['کد تخفیف', t => offerState(t) ? mark(...offerState(t)) : '—'],
      ['مصرف تست', t => mb(t.used), 'num'], ['خرید', t => t.orders ? money(t.spent) : '—', 'num'], ['گرفته شده', t => ago(t.created_at)], ['یادداشت', t => t.note.slice(0, 50) || '—', 'extra']], rows, t => openTrial(t))
      : empty('کسی در این دسته نیست'));
  };
  const chips = el('div', 'acts', TRIAL_FILTERS.map(([key, title, f]) => btn(`${title} (${num(count(f))})`, () => { trialFilter = key; chips.querySelectorAll('button').forEach(b => b.classList.toggle('main', b.dataset.k === key)); draw(); }, 'sm' + (key === trialFilter ? ' main' : ''))));
  [...chips.children].forEach((b, i) => { b.dataset.k = TRIAL_FILTERS[i][0]; });
  draw();
  const g = over.growth;
  const auto = panel('پیگیری خودکار', btn('تنظیم', () => comebackSettings(), 'sm'),
    el('ul', 'rows', sw('comeback_on', 'ارسال خودکار کد اختصاصی', g.comeback_on, async on => { const r = await run('growth', {settings: {comeback_on: on}}, on ? 'روشن شد' : 'خاموش شد'); if (r) refresh(); return !!r; },
      `${num(g.comeback_delay)} ساعت بعد از تست، ${num(g.comeback_percent)}٪ تخفیف، مهلت ${num(g.comeback_valid)} ساعت`)));
  const steps = [['تست گرفته', all.length], ['وصل شده', count(t => t.used > 0)], ['کد گرفته', count(t => t.offer)], ['خریده', bought]];
  const funnel = panel('قیف فروش', el('b', '', `نرخ تبدیل ${num(all.length ? bought / all.length * 100 : 0)}٪`),
    el('ol', 'funnel', steps.map(([title, n]) => { const bar = el('i'); bar.style.width = (all.length ? Math.max(3, n / all.length * 100) : 3) + '%'; return el('li', '', el('span', '', title), el('div', '', bar), el('b', '', num(n))); })));
  return [el('div', 'cols', el('div', 'c6', funnel), el('div', 'c6 view', auto)), panel('تست‌ها', null, chips, table)];
}
const comebackSettings = () => ask('تخفیف پیگیری تست', [['comeback_percent', 'درصد تخفیف'], ['comeback_delay', 'چند ساعت بعد از تست'], ['comeback_valid', 'مهلت استفاده (ساعت)']].map(([key, label]) => ({key, label, value: over.growth[key], type: 'number'})),
  async v => { const r = await run('growth', {settings: Object.fromEntries(Object.entries(v).map(([k, x]) => [k, Number(latin(x))]))}, 'ذخیره شد'); if (r) refresh(); return !!r; });
const offerState = t => !t.offer ? null : t.offer_used ? ['کد استفاده شد', 'ok'] : new Date(t.offer_until.replace(' ', 'T') + 'Z') > new Date() ? [`کد ${num(t.offer)}٪ فعال`, 'wait'] : ['کد منقضی شد', 'idle'];
const NOT_SENT = {gone: 'دیگر لازم نیست', blocked: 'مسدود است', recent: 'به‌تازگی فرستاده شده', unreachable: 'پیام نرسید (شاید بات را بسته)', bought: 'خرید کرده است'};
async function send(name, extra) {
  const r = await run(name, extra);
  if (r) toast(r.ok ? 'فرستاده شد' : NOT_SENT[r.why] || 'فرستاده نشد');
  return r;
}
const offerAsk = (title, action, percent, required, note) => ask(title, [{key: 'percent', label: required ? 'درصد تخفیف' : 'درصد تخفیف (۰ یعنی فقط یادآوری)', value: percent, type: 'number'}, {key: 'hours', label: 'مهلت کد (ساعت)', value: 48, type: 'number'}],
  v => action(Number(latin(v.percent)), Number(latin(v.hours))), {yes: 'فرستادن', note});

/* ---------- services about to end ---------- */
const ENDING = [['', 'همه', () => true], ['ended', 'قطع شده', s => s.status !== 'active'], ['soon', 'تا ۳ روز', s => s.status === 'active' && s.days != null && s.days <= 3],
  ['week', 'تا یک هفته', s => s.status === 'active' && s.days != null && s.days > 3 && s.days <= 7], ['volume', 'حجم رو به پایان', s => s.status === 'active' && s.limit_bytes && s.used >= s.limit_bytes * .8]];
let endingFilter = '';
const ending = s => s.status === 'limited' ? ['حجم تمام شده', 'stop'] : s.status === 'expired' ? ['زمان تمام شده', 'stop']
  : s.days != null && s.days <= 3 ? [s.days < 1 ? 'کمتر از یک روز' : `${num(Math.ceil(s.days))} روز مانده`, 'wait'] : s.days != null && s.days <= 7 ? [`${num(Math.ceil(s.days))} روز مانده`, 'go-on'] : ['حجم رو به پایان', 'wait'];
const nudgedLately = s => s.nudged_at && new Date() - new Date(s.nudged_at.replace(' ', 'T') + 'Z') < 12 * 3600e3;
async function expiringView() {
  const r = await op('expiring'), all = r.services, open = all.filter(s => !s.renewing && !nudgedLately(s)), board = el('div');
  const card = s => {
    const [text, tone] = ending(s), share = s.limit_bytes ? s.used / s.limit_bytes : 0;
    return el('article', 'due ' + tone,
      el('header', '', el('div', 'grow', el('b', '', s.who), el('p', 'soft small', `${s.display_name || planName(s.plan)}، ${money(s.price)}`)), mark(text, tone)),
      s.limit_bytes ? meter(s.used, s.limit_bytes, share >= 1 ? 'stop' : share >= .8 ? 'wait' : '') : null,
      el('p', 'soft small', `${mb(s.used)} از ${s.limit_bytes ? mb(s.limit_bytes) : 'نامحدود'}` + (s.nudged_at ? `؛ یادآوری ${ago(s.nudged_at)}` : '')),
      el('div', 'acts', s.renewing ? mark('تمدید در جریان است', 'ok') : nudgedLately(s) ? mark('یادآوری شد', 'ok') : [
        btn('یادآوری', async () => { if (await send('nudge', {id: s.id})) refresh(); }, 'sm main', 'send'),
        btn('با تخفیف', () => offerAsk('یادآوری با تخفیف', async (percent, hours) => { const ok = await send('nudge', {id: s.id, percent, hours}); if (ok) refresh(); return !!ok; }, 10, false), 'sm')],
        btn('پرونده', () => openUser(s.user), 'sm')));
  };
  const draw = () => { const rows = all.filter(ENDING.find(f => f[0] === endingFilter)[2]); board.replaceChildren(rows.length ? el('div', 'dues', rows.map(card)) : empty('چیزی در این دسته نیست', 'سرویس‌هایی که تا یک هفته تمام می‌شوند اینجا می‌آیند.')); };
  const chips = el('div', 'acts', ENDING.map(([key, title, f]) => { const b = btn(`${title} (${num(all.filter(f).length)})`, () => { endingFilter = key; chips.querySelectorAll('button').forEach(x => x.classList.toggle('main', x === b)); draw(); }, 'sm' + (key === endingFilter ? ' main' : '')); return b; }));
  const everyone = (percent, hours) => { let sent = 0; return (async () => {
    for (const s of open.filter(ENDING.find(f => f[0] === endingFilter)[2])) { const done = await run('nudge', {id: s.id, percent, hours}); if (!done) break; if (done.ok) sent++; }
    toast(`${num(sent)} یادآوری فرستاده شد`); refresh(); return true; })(); };
  draw();
  return [panel('فرصت تمدید', open.length ? btn('یادآوری به همهٔ این دسته', () => { const n = open.filter(ENDING.find(f => f[0] === endingFilter)[2]).length; if (!n) return toast('کسی برای یادآوری نیست');
      offerAsk('یادآوری گروهی', everyone, 0, false, `برای ${num(n)} سرویسِ همین دسته فرستاده می‌شود و برنمی‌گردد.`); }, 'sm', 'send') : null,
      facts([['سرویس نیازمند تمدید', num(all.length)], ['قطع شده', num(all.filter(ENDING[1][2]).length)], ['درآمد در دسترس', money(all.reduce((t, s) => t + s.price, 0))], ['منتظر یادآوری', num(open.length)]]),
      !r.connected ? el('p', 'note bad', 'پنل پاسارگاد وصل نیست.') : r.unread ? el('p', 'soft small', `وضعیت ${num(r.unread)} سرویس هنوز از سرور خوانده نشده؛ هر نیم ساعت چند تا کامل می‌شود.`) : null),
    panel('سرویس‌ها', null, chips, board)];
}
function openTrial(t) {
  const s = sheet('drawer', t.who), live = el('div');
  const stage = field({label: 'مرحلهٔ پیگیری', type: 'choice', value: t.stage, options: Object.entries(STAGE).map(([k, [label]]) => [k, label])});
  const note = field({label: 'یادداشت خصوصی شما', type: 'area', max: 1000, value: t.note});
  s.fill(el('div', 'acts', mark(...trialState(t)), copy(String(t.user))), kv([['نام سرویس', t.service || 'اکانت تست'], ['گرفته شده', date(t.created_at)], ['مصرف', mb(t.used)], ['خرید', t.orders ? `${num(t.orders)} سفارش، ${money(t.spent)}` : 'ندارد'],
    ['تمدید روی همین لینک', t.renewed ? 'بله' : 'خیر']]), live, stage.node, note.node, el('p', {class: 'err', role: 'alert'}));
  s.actions(btn('ذخیرهٔ پیگیری', async () => { if (await run('crm_save', {id: t.user, stage: stage.value, note: note.value}, 'ذخیره شد')) { t.stage = stage.value; t.note = note.value; s.dirty = false; s.close(); refresh(); } }, 'main', 'check'),
    btn('پیام', () => messageDialog(t.user, t.who), '', 'chat'), t.orders ? null : btn('کد تخفیف', () => offerAsk('فرستادن کد اختصاصی', async (percent, hours) => { const r = await send('trial_offer', {id: t.user, percent, hours}); if (r?.ok) { s.close(); refresh(); } return !!r; }, over.growth.comeback_percent, true), '', 'spark'), btn('پروندهٔ مشتری', () => { s.close(); openUser(t.user); }, '', 'users'));
  op('trial_live', {id: t.user}).then(r => live.replaceChildren(r.live ? sec('وضعیت روی سرور', tag(r.live.status), r.live.limit ? meter(r.live.used, r.live.limit) : null,
    kv([['مصرف زنده', `${mb(r.live.used)} از ${r.live.limit ? mb(r.live.limit) : 'نامحدود'}`], ['انقضا', r.live.expire ? date(r.live.expire) : 'از اولین اتصال']]), copy(r.link, 'کپی لینک تست')) : el('p', 'soft small', 'وضعیت زنده از سرور نیامد.'))).catch(() => {});
}

/* ---------- the full report ---------- */
let range = 30;
const ranges = [[7, '۷ روز'], [30, '۳۰ روز'], [90, '۹۰ روز'], [3650, 'از ابتدا']];
async function reportView() {
  const r = await op('report', {days: range}), s = r.sales, m = r.money, p = r.people, a = r.all_time;
  const pct = (x, y) => num(y ? x / y * 100 : 0) + '٪', most = Math.max(1, ...r.plans.map(x => x.total));
  const csv = () => {
    const lines = [['بخش', 'عنوان', 'مقدار']];
    for (const [title, data] of [['فروش', s], ['پول', m], ['کاربران', p], ['کل دوره', a]]) for (const [k, v] of Object.entries(data)) lines.push([title, k, v ?? 0]);
    r.plans.forEach(x => lines.push(['پلن', x.name, x.total])); r.daily.forEach(x => lines.push(['روز', x.day, x.total]));
    const safe = v => { const t = String(v); return '"' + (/^[=+\-@]/.test(t) && isNaN(t) ? "'" + t : t).replace(/"/g, '""') + '"'; };
    const link = el('a', {href: URL.createObjectURL(new Blob(['\ufeff' + lines.map(l => l.map(safe).join(',')).join('\r\n')], {type: 'text/csv'})), download: `report-${range}.csv`});
    link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  const picker = el('div', 'acts noprint', ranges.map(([d, title]) => btn(title, () => { range = d; return refresh(); }, 'sm' + (d === range ? ' main' : ''))), btn('خروجی CSV', csv, 'sm', 'down'), btn('چاپ / PDF', () => print(), 'sm'));
  return [picker, r.previous ? compare(r) : null, ...profitPanels(r),
    panel('فروش این بازه', null, facts([['فروش سفارش‌ها', money(s.total)], ['تعداد', num(s.orders)], ['میانگین هر سفارش', money(Math.round(s.average))], ['کارت‌به‌کارت', money(s.card)], ['از کیف پول', money(s.wallet)],
      ['تمدیدها', `${money(m.renewals)} (${num(m.renewal_count)})`], ['شارژ کیف پول', money(m.topups)], ['هزینه‌ها', money(m.expenses)], ['برگشت به مشتری', money(m.refunds)], ['خریدار', num(s.buyers)], ['خریدار قدیمیِ برگشته', `${num(s.returning_buyers)} (${pct(s.returning_buyers, s.buyers)})`]])),
    panel('سود و زیان (از ابتدا)', null, facts([['درآمد', money(a.income)], ['هزینهٔ ترافیک', money(a.traffic_cost)], ['ترافیک مصرفی', num(a.traffic_gb, 1) + ' گیگ'], ['هزینه‌های دیگر', money(a.expenses)], ['سود خالص', money(a.profit)], ['حاشیهٔ سود', pct(a.profit, a.income)],
      ['سهم هر شریک', money(a.partner_share)], ['تسویه‌شده', money(a.settled)], ['منتظر تسویه', money(a.pending)], ['تخفیف داده‌شده', money(m.discounts)], ['موجودی کیف پول مشتری‌ها', money(p.wallet_balance)]])),
    panel('کاربران و پشتیبانی', null, facts([['همهٔ کاربران', num(p.users)], ['تازه در این بازه', num(p.new_users)], ['مشتری (خرید کرده)', `${num(p.customers)} (${pct(p.customers, p.users)})`], ['با دعوت آمده', num(p.invited)], ['نماینده', num(p.resellers)], ['مسدود', num(p.blocked)],
      ['تست گرفته', num(p.trials)], ['تست را وصل کرده', `${num(p.trials_used)} (${pct(p.trials_used, p.trials)})`], ['تست → خرید', `${num(p.trials_bought)} (${pct(p.trials_bought, p.trials)})`], ['تیکت این بازه', num(p.tickets)], ['تیکت باز', num(p.open_tickets)], ['امتیاز اتصال', p.ratings ? `${num(p.stars, 1)} از ۵ (${num(p.ratings)} نظر)` : '—']])),
    el('div', 'cols', el('div', 'c6', panel('فروش هر پلن', null, r.plans.length ? el('ul', 'rows', r.plans.map(x => el('li', '', el('div', 'grow', el('b', '', planName(x.name)), el('p', 'soft small', `${num(x.n)} سفارش، ${money(x.total)}`), meter(x.total, most))))) : empty('فروشی در این بازه نیست'))),
      el('div', 'c6 view', panel('بهترین مشتری‌ها', null, r.top.length ? list([['مشتری', x => x.name, 'main'], ['سفارش', x => num(x.n), 'num'], ['مبلغ', x => money(x.total), 'num']], r.top, x => openUser(x.user)) : empty('خریداری در این بازه نیست')),
        panel('سفارش‌ها بر اساس وضعیت', null, r.statuses.length ? el('ul', 'rows', r.statuses.map(x => el('li', '', el('span', 'grow', tag(x.status)), el('b', '', num(x.n))))) : empty('سفارشی نیست')))),
    panel('روز به روز', null, r.daily.length ? list([['روز', x => new Date(x.day).toLocaleDateString('fa-IR'), 'main'], ['تعداد', x => num(x.n), 'num'], ['فروش', x => money(x.total), 'num']], r.daily) : empty('فروشی در این بازه نیست'))];
}

/* ---------- this range against the one before ---------- */
function compare(r) {
  const p = r.previous, items = [['فروش', r.sales.total, p.total, money], ['سفارش', r.sales.orders, p.orders, num], ['خریدار', r.sales.buyers, p.buyers, num], ['کاربر تازه', r.people.new_users, p.new_users, num]];
  return panel('در برابر بازهٔ قبل', null, el('div', 'deltas', items.map(([title, now, before, show]) => {
    const change = before ? Math.round((now - before) / before * 100) : null, tone = now > before ? 'up' : now < before ? 'down' : '';
    const most = Math.max(now, before, 1), bar = (v, cls) => { const i = el('i', cls || ''); i.style.width = v / most * 100 + '%'; return i; };
    return el('div', '', el('p', 'soft small', title), el('b', '', show(now)), el('span', 'delta ' + tone, change == null ? (now ? 'تازه' : '—') : `${change > 0 ? '▲' : change < 0 ? '▼' : ''} ${num(Math.abs(change))}٪`),
      el('div', 'pair', bar(now), bar(before, 'old')), el('p', 'soft small', `قبل: ${show(before)}`));
  })));
}

/* ---------- a customer's file ---------- */
const dayText = d => d ? new Date(d + 'T12:00:00').toLocaleDateString('fa-IR') : '—';
const inDays = n => { const d = new Date(Date.now() + n * 86400e3); return d.toLocaleDateString('en-CA'); };
function crmBox(id, c, done) {
  const stage = field({label: 'مرحله', type: 'choice', value: c.stage, options: Object.entries(STAGE).map(([k, [label]]) => [k, label])});
  const tags = field({label: 'برچسب‌ها (با ویرگول جدا کنید)', value: (c.tags || '').split(',').join('، '), max: 200, quick: ['ویژه', 'همکار', 'پرمصرف']});
  const note = field({label: 'یادداشت خصوصی شما', type: 'area', max: 1000, value: c.note});
  let follow = c.follow_up || '';
  const shown = el('b', '', dayText(follow)), pick = (label, value) => btn(label, () => { follow = value; shown.textContent = dayText(follow); }, 'sm');
  return sec('پیگیری', stage.node, tags.node, note.node, el('p', 'soft small', 'پیگیری بعدی: ', shown), el('div', 'acts', pick('فردا', inDays(1)), pick('۳ روز دیگر', inDays(3)), pick('هفتهٔ بعد', inDays(7)), pick('بدون تاریخ', '')),
    el('div', 'acts', btn('ذخیرهٔ پیگیری', async () => { if (await run('crm_save', {id, stage: stage.value, note: note.value, tags: tags.value, follow_up: follow}, 'ذخیره شد')) done(); }, 'main', 'check')));
}
const LINE_KIND = {order: ['receipt', 'خرید'], renewal: ['refresh', 'تمدید'], topup: ['wallet', 'کیف پول'], message: ['chat', 'پیام'], revoke: ['ban', 'لغو سفارش'], trial: ['bolt', 'تست'], rating: ['spark', 'امتیاز']};
const timeline = events => events.length ? el('ol', 'time-line', events.map(e => {
  const [ic, kind] = LINE_KIND[e.kind] || ['list', e.kind];
  const title = e.kind === 'message' ? (e.state === 'admin' ? 'پاسخ شما: ' : 'مشتری: ') + (e.title || 'عکس') : e.kind === 'order' ? `${kind} ${planName(e.title)}` : e.kind === 'rating' ? `${kind}: ${num(e.amount)} از ۵` : e.kind === 'revoke' ? `${kind}: ${e.title}` : e.title;
  return el('li', '', el('span', 'badge', icon(ic)), el('div', 'grow', el('p', '', title), el('p', 'soft small', ago(e.at), e.amount && e.kind !== 'rating' ? '، ' + money(e.amount) : '')), ['order', 'renewal', 'topup'].includes(e.kind) ? tag(e.state) : null);
})) : empty('هنوز رویدادی نیست');

/* ---------- everyone, for follow-up ---------- */
const CRM_FILTERS = [['', 'همه', () => true], ['due', 'پیگیری امروز', c => c.due], ['vip', 'خوش‌خرید', c => c.orders >= 3 || c.spent >= 1000000], ['quiet', '۴۵ روز بی‌خبر', c => c.quiet], ['interested', 'علاقه‌مند', c => c.stage === 'interested'], ['none', 'بدون خرید', c => !c.orders]];
let crmFilter = '', crmTag = '';
async function crmView() {
  const all = (await op('crm')).customers, board = el('div'), tags = [...new Set(all.flatMap(c => c.tags ? c.tags.split(',') : []))];
  const draw = () => {
    const rows = all.filter(CRM_FILTERS.find(f => f[0] === crmFilter)[2]).filter(c => !crmTag || c.tags.split(',').includes(crmTag));
    board.replaceChildren(rows.length ? list([['مشتری', c => c.who, 'main'], ['مرحله', c => mark(...(STAGE[c.stage] || STAGE.new)), 'state'], ['پیگیری بعدی', c => c.due ? mark(dayText(c.follow_up), 'wait') : dayText(c.follow_up)], ['خرید', c => num(c.orders), 'num'], ['جمع خرید', c => money(c.spent), 'num'],
      ['آخرین خرید', c => ago(c.last_order)], ['برچسب', c => c.tags ? c.tags.split(',').join('، ') : '—', 'extra'], ['یادداشت', c => c.note.slice(0, 40) || '—', 'extra']], rows, c => openUser(c.user)) : empty('کسی در این دسته نیست'));
  };
  const group = (items, current, set) => { const box = el('div', 'acts', items.map(([key, title]) => { const b = btn(title, () => { set(key); box.querySelectorAll('button').forEach(x => x.classList.toggle('main', x === b)); draw(); }, 'sm' + (key === current ? ' main' : '')); return b; })); return box; };
  if (!tags.includes(crmTag)) crmTag = '';
  draw();
  return [panel('خلاصه', null, facts([['مشتری‌ها', num(all.length)], ['پیگیری امروز', num(all.filter(CRM_FILTERS[1][2]).length)], ['خوش‌خرید', num(all.filter(CRM_FILTERS[2][2]).length)], ['بی‌خبر', num(all.filter(CRM_FILTERS[3][2]).length)]])),
    panel('مشتری‌ها', null, group(CRM_FILTERS.map(([k, t, f]) => [k, `${t} (${num(all.filter(f).length)})`]), crmFilter, k => crmFilter = k),
      tags.length ? group([['', 'همهٔ برچسب‌ها'], ...tags.map(t => [t, '#' + t])], crmTag, k => crmTag = k) : null, board)];
}

/* ---------- the server, live ---------- */
const nodeState = {connected: ['وصل', 'ok'], connecting: ['در حال اتصال', 'wait'], error: ['خطا', 'stop'], disabled: ['خاموش', 'idle'], limited: ['محدود', 'wait']};
const incidentName = key => key === 'panel' ? 'پنل سرور' : 'نود ' + key.slice(5);
const lasted = (a, b) => { const m = Math.max(1, Math.round(((b ? when(b) : new Date()) - when(a)) / 60000)); return m < 60 ? `${num(m)} دقیقه` : `${num(m / 60, 1)} ساعت`; };
let healthTimer = null;
async function healthView(given) {
  const r = given || await op('health'), s = r.state, fresh = s && Date.now() - when(s.checked_at) < 15 * 60000;
  const open = r.incidents.filter(i => !i.ended_at);
  clearTimeout(healthTimer); healthTimer = setTimeout(() => { if (page === 'health' && !document.hidden && !$('dialog[open]')) refresh(); }, 60000);
  const tone = !s || !fresh ? 'idle' : !s.ok ? 'stop' : open.length ? 'wait' : 'ok';
  const title = !r.connected ? 'پنل وصل نیست' : !s ? 'هنوز چک نشده' : !fresh ? 'اطلاعات قدیمی است' : !s.ok ? s.reason : open.length ? 'بخشی از سرور قطع است' : 'همه چیز وصل است';
  const bars = el('div', 'uptime', Array.from({length: 48}, (_, n) => { const b = r.bars.find(x => x.slot === 47 - n), i = el('i', !b ? '' : b.ok ? 'ok' : 'stop'); i.title = !b ? 'بدون داده' : `${b.ok ? 'وصل' : 'قطعی'}، ${num(b.ms)} میلی‌ثانیه`; return i; }));
  const sys = s?.system || {}, gb = v => num(v / 1073741824, 1) + ' گیگ';
  const figures = [['پاسخ پنل', s ? num(s.ms) + ' میلی‌ثانیه' : '—'], ['کاربر آنلاین', sys.online_users], ['کاربر فعال', sys.active_users], ['پردازنده', sys.cpu_usage == null ? null : num(sys.cpu_usage) + '٪'],
    ['حافظه', sys.mem_total ? `${gb(sys.mem_used)} از ${gb(sys.mem_total)}` : null], ['ترافیک کل', sys.incoming_bandwidth == null ? null : gb(Number(sys.incoming_bandwidth) + Number(sys.outgoing_bandwidth || 0))]]
    .filter(([, v]) => v != null).map(([k, v]) => [k, typeof v === 'number' ? num(v) : v]);
  return [el('section', 'beacon ' + tone, el('i'), el('div', 'grow', el('h2', '', title), el('p', 'soft small', s ? ['آخرین چک ', ago(s.checked_at), '؛ هر ۵ دقیقه یک بار'] : 'هر ۵ دقیقه خودکار چک می‌شود.')),
      btn('همین حالا چک کن', async () => { const now = await run('health_now'); if (now) { const nodes = await healthView(now); if (page === 'health') $('.view').replaceChildren(...nodes); } }, 'sm main', 'refresh')),
    panel('۲۴ ساعت گذشته', el('b', '', r.checks ? `دسترسی ${num(r.good / r.checks * 100, 2)}٪` : ''), bars, el('div', 'acts between', el('span', 'soft small', '۲۴ ساعت پیش'), el('span', 'soft small', 'اکنون'))),
    figures.length ? panel('سرور', null, facts(figures)) : null,
    panel('نودها', null, s?.nodes?.length ? el('ul', 'rows', s.nodes.map(n => el('li', '', el('div', 'grow', el('b', '', n.name), n.message ? el('p', 'soft small', n.message) : null), mark(...(nodeState[n.status] || [n.status, 'idle'])))))
      : el('p', 'soft', 'کلید API اجازهٔ دیدن نودها را نمی‌دهد یا نودی نیست. در دسترس بودن خود پنل همچنان چک می‌شود.')),
    panel('قطعی‌ها', null, r.incidents.length ? el('ul', 'rows', r.incidents.map(i => el('li', '', el('div', 'grow', el('b', '', incidentName(i.key)), el('p', 'soft small', i.reason, '، ', ago(i.started_at))), mark(i.ended_at ? `${lasted(i.started_at, i.ended_at)} قطع بود` : `${lasted(i.started_at)} است قطع است`, i.ended_at ? 'idle' : 'stop'))))
      : empty('قطعی ثبت نشده است', 'وقتی پنل یا نودی قطع شود، در تلگرام و روی گوشی خبر می‌دهیم.'))];
}

/* ---------- devices, notices and ready answers ---------- */
const deviceName = a => [(/iPhone/.test(a) ? 'آیفون' : /iPad/.test(a) ? 'آیپد' : /Android/.test(a) ? 'اندروید' : /Windows/.test(a) ? 'ویندوز' : /Mac/.test(a) ? 'مک' : 'دستگاه ناشناس'),
  (/Edg\//.test(a) ? 'Edge' : /Firefox/.test(a) ? 'Firefox' : /Chrome|CriOS/.test(a) ? 'Chrome' : /Safari/.test(a) ? 'Safari' : '')].filter(Boolean).join('، ');
const NOTICE = [['orders', 'سفارش و رسید تازه'], ['support', 'پیام پشتیبانی'], ['nightly', 'خلاصهٔ شبانه'], ['health', 'قطعی سرور', 'پیام تلگرام قطعی همیشه می‌رود']];
async function securityPanels() {
  const [d, prefs] = await Promise.all([op('devices'), op('prefs')]);
  return [el('div', 'c6', panel('دستگاه‌های واردشده', null, el('ul', 'rows', d.devices.map(x => el('li', '', el('div', 'grow', el('b', '', deviceName(x.agent)), el('p', 'soft small', 'ورود ', ago(x.since))),
      x.here ? mark('همین دستگاه', 'ok') : btn('خارج کن', () => confirmBox('خارج کردن دستگاه', `${deviceName(x.agent)} از پنل خارج می‌شود. اعلان دستگاه‌های دیگر را دوباره روشن کنید.`, 'خارج کن', async () => { if (!await run('device_out', {id: x.id}, 'خارج شد')) return false; refresh(); }, true), 'sm danger')))))),
    el('div', 'c6', panel('کدام اعلان‌ها بیاید', null, el('ul', 'rows', NOTICE.map(([key, title, more]) => sw('notice_' + key, title, prefs.notices[key], async on => { const r = await run('notice_set', {key, on}, on ? 'روشن شد' : 'خاموش شد'); if (r) refresh(); return !!r; }, more)))))];
}
const editReplies = (lines, done) => ask('پاسخ‌های آماده', [{key: 'text', label: 'هر خط یک پاسخ (تا ۱۲ خط)', type: 'area', value: lines.join('\n'), max: 2000}], async v => {
  const r = await run('replies_set', {replies: v.text.split('\n')}, 'ذخیره شد'); if (!r) return false; done(r.replies); });

/* ---------- profit per plan and monthly settlement ---------- */
const monthOf = day => new Date(day + 'T12:00:00').toLocaleDateString('fa-IR', {year: 'numeric', month: 'long'});
function profitPanels(r) {
  const months = new Map();
  for (const d of [...r.ledger].sort((a, b) => b.day.localeCompare(a.day))) {
    const key = monthOf(d.day), m = months.get(key) || {name: key, income: 0, expense: 0, settled: 0};
    m.income += d.income; m.expense += d.expense; m.settled += d.settled; months.set(key, m);
  }
  const rows = [...months.values()].slice(0, 6), most = Math.max(1, ...rows.map(m => m.income));
  const chart = el('div', 'bars', [...rows].reverse().map(m => { const col = (v, cls) => { const i = el('i', cls || ''); i.style.height = Math.max(2, v / most * 100) + '%'; return i; };
    const box = el('div', '', el('div', 'pairs', col(m.income), col(m.expense, 'out')), el('span', 'soft small', m.name.split(' ').pop())); box.title = `${m.name}: درآمد ${money(m.income)}، هزینه ${money(m.expense)}`; return box; }));
  return [panel('شش ماه اخیر', el('span', 'soft small', 'سبز درآمد، قرمز هزینه'), rows.length ? chart : empty('هنوز داده‌ای نیست')),
    panel('تسویه با شریک، ماه به ماه', null, rows.length ? [list([['ماه', m => m.name, 'main'], ['درآمد', m => money(m.income), 'num'], ['هزینه', m => money(m.expense), 'num'], ['سهم هر شریک', m => money(Math.floor((m.income - m.expense) / 2)), 'num'], ['تسویه‌شده', m => money(m.settled), 'num']], rows),
      el('p', 'soft small', 'سهم ماهانه پیش از هزینهٔ ترافیک است؛ عدد دقیق کل دوره در «سود و زیان» بالاست.')] : empty('هنوز داده‌ای نیست')),
    panel('سود هر پلن در این بازه', null, r.margins.length ? list([['پلن', x => planName(x.name), 'main'], ['تعداد', x => num(x.n), 'num'], ['فروش', x => money(x.total), 'num'], ['هزینهٔ ترافیک', x => money(x.cost), 'num'], ['سود', x => money(x.profit), 'num'], ['حاشیه', x => num(x.total ? x.profit / x.total * 100 : 0) + '٪', 'num']], r.margins) : empty('فروشی در این بازه نیست'))];
}

/* ---------- quick search ---------- */
function palette() {
  sweep(); if ($('.pal')) return;
  const id = 'p' + ++uid, input = el('input', {type: 'text', role: 'combobox', 'aria-expanded': 'true', 'aria-controls': id, 'aria-autocomplete': 'list', 'aria-label': 'جستجوی سریع', placeholder: 'نام، کد، آیدی یا یک بخش…', autocomplete: 'off', enterkeyhint: 'go'});
  const box = el('div', {class: 'list', id, role: 'listbox', 'aria-label': 'نتیجه‌ها'}), root = el('dialog', {class: 'pal', 'aria-label': 'جستجوی سریع'}, el('div', 'box', icon('search'), input, iconBtn('بستن', 'x', () => root.close(), 'bare')), box);
  const jump = action => () => { root.close(); action(); };
  const fixed = [...Object.entries(PAGES).map(([k, [ic, t]]) => [ic, t, '', () => go(k)]), ['plus', 'پلن تازه', 'کار', () => editPlan({})], ['plus', 'کد تخفیف تازه', 'کار', addCode], ['plus', 'ثبت هزینه', 'کار', () => entry('expense')], ['plus', 'ثبت تسویه', 'کار', () => entry('settlement')], ['moon', 'عوض کردن تم', 'کار', flipTheme], ['out', 'خروج از پنل', 'کار', leave]];
  let at = 0, seq = 0, timer;
  const options = () => [...box.querySelectorAll('[role=option]')];
  const pick = i => { const all = options(); at = all.length ? (i + all.length) % all.length : 0; all.forEach((o, n) => o.setAttribute('aria-selected', String(n === at))); if (all[at]) { input.setAttribute('aria-activedescendant', all[at].id); all[at].scrollIntoView({block: 'nearest'}); } else input.removeAttribute('aria-activedescendant'); };
  const row = ([ic, title, more, action]) => { const o = el('div', {role: 'option', id: 'o' + ++uid}, icon(ic), el('span', 'grow', title), more ? el('span', 'soft small', more) : null); o.onclick = jump(action); o.onpointermove = () => { const i = options().indexOf(o); if (i !== at) pick(i); }; return o; };
  const group = (title, rows) => rows.length ? [el('h2', {role: 'presentation'}, title), ...rows.map(row)] : [];
  const draw = (term, found, status) => { const match = fixed.filter(f => f[1].includes(term)); box.replaceChildren(...group('سفارش‌ها', found?.orders || []), ...group('کاربران', found?.users || []), ...group(term ? 'بخش‌ها و کارها' : 'رفتن به', match),
    ...group('جستجوی کامل', term ? [['list', `همهٔ سفارش‌های «${term}»`, '', () => { Object.assign(filters, {term, status: '', page: 0}); go('orders'); }], ['users', `همهٔ کاربران «${term}»`, '', () => { filters.users = term; go('users'); }]] : []), ...(status ? [el('p', {class: 'soft small none2', role: 'status'}, status)] : [])); pick(0); };
  input.oninput = () => {
    const term = input.value.trim(), mine = ++seq; clearTimeout(timer); draw(term, null, term.length > 1 ? 'در حال جستجو…' : ''); if (term.length < 2) return;
    timer = setTimeout(async () => {
      const [a, b] = await Promise.allSettled([op('orders', {status: '', term, page: 0}), op('users', {term})]); if (mine !== seq || !root.open) return;
      const orders = (a.value?.orders || []).slice(0, 5).map(o => ['receipt', `${o.name || o.plan}، ${o.buyer}`, STATE[stateOf(o)]?.[0], () => openOrder(o.id)]), users = (b.value?.users || []).slice(0, 4).map(u => ['users', userName(u), money(u.balance), () => openUser(u.id)]);
      draw(term, {orders, users}, a.reason || b.reason ? 'بخشی از نتیجه‌ها نیامد؛ دوباره امتحان کنید.' : orders.length + users.length ? '' : 'سفارش یا کاربری با این عبارت نیست.');
    }, 350);
  };
  input.onkeydown = e => { if (e.key === 'ArrowDown') { e.preventDefault(); pick(at + 1); } else if (e.key === 'ArrowUp') { e.preventDefault(); pick(at - 1); } else if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); options()[at]?.click(); } };
  root.onclose = () => { clearTimeout(timer); root.remove(); }; let down = false; root.onpointerdown = e => { down = e.target === root; }; root.onclick = e => { if (e.target === root && down) root.close(); };
  document.body.append(root); draw(''); root.showModal(); input.focus();
}

/* ---------- start ---------- */
const hashPage = () => PAGES[location.hash.slice(1)] ? location.hash.slice(1) : 'dash';
addEventListener('keydown', e => { if (session && (e.ctrlKey || e.metaKey) && e.code === 'KeyK') { e.preventDefault(); if (!topDialog()) palette(); } });
addEventListener('popstate', () => { if (!session) return; sweep(true); go(hashPage(), {push: false}); });
document.addEventListener('visibilitychange', () => { if (!document.hidden && session && Date.now() - overAt > 120000 && !topDialog() && ['dash', 'receipts', 'tickets'].includes(page)) refresh(); });
matchMedia('(prefers-color-scheme:dark)').addEventListener('change', () => theme());
theme();
if (session) arrive(); else login();
"""

MANIFEST = json.dumps({
    'name': 'پنل مدیریت AF VPN', 'short_name': 'AF پنل', 'start_url': '/panel', 'scope': '/panel', 'id': '/panel',
    'display': 'standalone', 'lang': 'fa', 'dir': 'rtl', 'background_color': '#0f2b31', 'theme_color': '#0f2b31',
    'icons': [{'src': f'/panel/icon-{size}.png', 'sizes': f'{size}x{size}', 'type': 'image/png'} for size in (180, 512)],
}, ensure_ascii=False)

# Nothing is cached: the panel always shows live data. The worker only shows notifications.
WORKER = r"""
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => e.waitUntil((async () => {
  let note = {title: 'AF VPN', body: 'خبر تازه در پنل'};
  try {
    const sub = await self.registration.pushManager.getSubscription();
    const r = await fetch('/panel/api/peek', {method: 'POST', body: JSON.stringify({endpoint: sub.endpoint})});
    if (r.ok) note = await r.json();
  } catch (error) { /* A push must always show something. */ }
  await self.registration.showNotification(note.title, {body: note.body, icon: '/panel/icon-180.png', dir: 'rtl', lang: 'fa', data: {url: note.url || '/panel'}});
})()));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || '/panel';
  e.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(all => {
    const open = all.find(c => new URL(c.url).pathname === '/panel');
    if (!open) return self.clients.openWindow(url);
    open.postMessage({open: url});
    return open.focus();
  }));
});
"""

PAGE = ('<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex">'
        '<title>پنل مدیریت AF VPN</title>'
        '<link rel="manifest" href="/panel/manifest.webmanifest"><link rel="apple-touch-icon" href="/panel/icon-180.png">'
        '<meta name="theme-color" content="#0f2b31"><meta name="apple-mobile-web-app-capable" content="yes">'
        '<meta name="apple-mobile-web-app-title" content="AF پنل">'
        # Loaded without blocking: where Google Fonts is slow, the page still opens at once in a system font.
        '<link rel="stylesheet" media="print" onload="this.media=\'all\'" '
        'href="https://fonts.googleapis.com/css2?family=Lalezar&family=Vazirmatn:wght@400;500;600;700&display=swap">'
        f'<style>{STYLE}</style></head><body><div id="app"></div><script>{SCRIPT}</script></body></html>')
