// Jarvis HQ v2 - live ops office. Canvas only, no external assets. Data: GET /api/live every 5 s (real state, read-only).
// Rooms: Exec suite + meeting (Jarvis, Yamen, Maryam) · Keepa radar · Publishing (TG/TT/IG) · Video & render (RTX 4070 + Vault).
// Live scenarios are driven ONLY by real changes in /api/live (new Keepa scan, posted deal, mega deal, render start/stop, ...).
"use strict";
const cv = document.getElementById("hq"), ctx = cv.getContext("2d");
const $ = (id) => document.getElementById(id);
const DPR = () => Math.min(window.devicePixelRatio || 1, 2.5);
const COL = { gold: "#f5c542", cyan: "#22d3ee", pink: "#f472b6", violet: "#a78bfa", orange: "#fb923c", green: "#34d399",
  red: "#f87171", tg: "#2aabee", text: "#e8eefb", muted: "#8796b5" };

// ------------------------------------------------------------------ layout (fills the screen: no empty bands)
let VW = 1, VH = 1, W = 760, H = 1200, Z = 1, L = null;
function layout() {
  const r = cv.getBoundingClientRect();
  VW = Math.max(1, r.width); VH = Math.max(1, r.height);
  cv.width = Math.round(VW * DPR()); cv.height = Math.round(VH * DPR());
  const portrait = VH >= VW * 0.9;
  const pad = 14, g = 58;
  const R = {};
  if (portrait) {
    W = Math.max(520, Math.min(760, VW * 1.45)); H = W * VH / VW; Z = VW / W;
    const avail = H - 2 * pad - 2 * g, hA = avail * 0.29, hB = avail * 0.33, hC = avail - hA - hB, sp = 44;
    const half = (W - 2 * pad - sp) / 2;
    R.exec = { x: pad, y: pad, w: W - 2 * pad, h: hA };
    R.keepa = { x: W - pad - half, y: pad + hA + g, w: half, h: hB };     // RTL: Keepa on the right
    R.pub = { x: pad, y: pad + hA + g, w: half, h: hB };
    R.render = { x: pad, y: pad + hA + g + hB + g, w: W - 2 * pad, h: hC };
    const c1 = pad + hA + g / 2, c2 = pad + hA + g + hB + g / 2;
    L = { portrait, pad, g, rooms: R, cor: [{ y: c1, x0: pad, x1: W - pad }, { y: c2, x0: pad, x1: W - pad }], spine: { x: W / 2, y0: c1, y1: c2 } };
    R.exec.doors = [{ c: 0, x: W / 2 }]; R.render.doors = [{ c: 1, x: W / 2 }];
    R.keepa.doors = [{ c: 0, x: R.keepa.x + R.keepa.w / 2 }, { c: 1, x: R.keepa.x + R.keepa.w / 2 }];
    R.pub.doors = [{ c: 0, x: R.pub.x + R.pub.w / 2 }, { c: 1, x: R.pub.x + R.pub.w / 2 }];
  } else {
    H = 760; W = Math.max(1100, Math.min(2000, H * VW / VH)); H = W * VH / VW; Z = VW / W;
    const avail = H - 2 * pad - g, hT = avail * 0.57, hR = avail - hT, gx = 26, cw = (W - 2 * pad - 2 * gx) / 3;
    R.exec = { x: W - pad - cw, y: pad, w: cw, h: hT };
    R.keepa = { x: W - pad - 2 * cw - gx, y: pad, w: cw, h: hT };
    R.pub = { x: pad, y: pad, w: cw, h: hT };
    R.render = { x: pad, y: pad + hT + g, w: W - 2 * pad, h: hR };
    L = { portrait, pad, g, rooms: R, cor: [{ y: pad + hT + g / 2, x0: pad, x1: W - pad }], spine: null };
    for (const k of ["exec", "keepa", "pub"]) R[k].doors = [{ c: 0, x: R[k].x + R[k].w / 2 }];
    R.render.doors = [{ c: 0, x: R.exec.x + R.exec.w / 2 }, { c: 0, x: R.keepa.x + R.keepa.w / 2 }, { c: 0, x: R.pub.x + R.pub.w / 2 }];
  }
  for (const k in R) Object.assign(R[k], { id: k, cx: R[k].x + R[k].w / 2, cy: R[k].y + R[k].h / 2 });
  for (const b of BOTS) { const s = spot(b.room, b.at); b.x = s.x; b.y = s.y; b.path = []; }
}
// named spots inside rooms (fractions of the room) - furniture is drawn at the same fractions
const SPOTS = {
  exec: { jarvis: [0.80, 0.56], yamen: [0.50, 0.80], maryam: [0.14, 0.86], meet1: [0.36, 0.66], meet2: [0.64, 0.66], meet3: [0.42, 0.58], visit: [0.62, 0.40], lounge: [0.30, 0.42] },
  keepa: { console: [0.50, 0.86], visit: [0.28, 0.86], rack: [0.10, 0.88] },
  pub: { tg: [0.80, 0.86], tt: [0.50, 0.86], ig: [0.20, 0.86], edit: [0.26, 0.44], visit: [0.66, 0.50] },
  render: { rack: [0.86, 0.62], mon: [0.52, 0.60], mon2: [0.38, 0.60], vault: [0.14, 0.62], sofa: [0.66, 0.84], visit: [0.50, 0.84] },
};
function spot(room, name) {
  const r = L.rooms[room], f = (SPOTS[room] || {})[name] || [0.5, 0.6];
  return { x: r.x + r.w * f[0], y: r.y + r.h * f[1] };
}
function edgeY(room, c) { const r = L.rooms[room], cy = L.cor[c].y; return cy < r.y ? r.y + 6 : r.y + r.h - 6; }

// ------------------------------------------------------------------ robots
const BOTS = [
  { id: "jarvis", name: "JARVIS", ar: "جارفيس · المدير التنفيذي", color: COL.gold, room: "exec", at: "jarvis", home: ["exec", "jarvis"], kind: "boss" },
  { id: "yamen", name: "YAMEN", ar: "يامن · الإمبراطور", color: "#ffd76a", room: "exec", at: "yamen", home: ["exec", "yamen"], kind: "king" },
  { id: "maryam", name: "MARYAM", ar: "مريم · مديرة التصميم", color: COL.pink, room: "exec", at: "maryam", home: ["exec", "maryam"], kind: "designer" },
  { id: "dealo", name: "KEEPA", ar: "روبوت الصفقات · رادار Keepa", color: COL.cyan, room: "keepa", at: "console", home: ["keepa", "console"], kind: "scout" },
  { id: "pub", name: "PUB", ar: "روبوت النشر · TG / TT / IG", color: COL.tg, room: "pub", at: "tg", home: ["pub", "tg"], kind: "pub" },
  { id: "motion", name: "MOTION", ar: "روبوت المونتاج", color: COL.violet, room: "pub", at: "edit", home: ["pub", "edit"], kind: "editor" },
  { id: "forge", name: "FORGE", ar: "روبوت الرندر · RTX 4070", color: COL.orange, room: "render", at: "rack", home: ["render", "rack"], kind: "forge" },
  { id: "bob", name: "BOB", ar: "بوب · الحارس والإصلاح الذاتي", color: COL.green, room: "render", at: "sofa", home: ["render", "sofa"], kind: "guard" },
].map((b, i) => Object.assign(b, { x: 0, y: 0, path: [], tasks: [], bubble: null, face: 1, phase: i * 1.7, walk: 0, blinkAt: 2 + i, idleAt: 6 + i * 3 }));
const BOT = Object.fromEntries(BOTS.map((b) => [b.id, b]));

function routeTo(b, room, at) {
  const dst = spot(room, at), pts = [];
  if (b.room !== room) {
    const from = L.rooms[b.room], to = L.rooms[room];
    let best = null;
    for (const df of from.doors) for (const dt of to.doors) {
      const same = df.c === dt.c;
      const cost = Math.hypot(b.x - df.x, b.y - L.cor[df.c].y) + (same ? Math.abs(df.x - dt.x)
        : Math.abs(df.x - L.spine.x) + Math.abs(L.cor[0].y - L.cor[1].y) + Math.abs(L.spine.x - dt.x));
      if (!best || cost < best.cost) best = { df, dt, same, cost };
    }
    const { df, dt, same } = best;
    pts.push({ x: df.x, y: edgeY(b.room, df.c) }, { x: df.x, y: L.cor[df.c].y });
    if (!same) pts.push({ x: L.spine.x, y: L.cor[df.c].y }, { x: L.spine.x, y: L.cor[dt.c].y });
    pts.push({ x: dt.x, y: L.cor[dt.c].y }, { x: dt.x, y: edgeY(room, dt.c) });
  }
  pts.push(dst);
  b.path = pts; b.room = room; b.at = at;
}
// task queue: {go:[room,spot]} | {say:text, d:sec} | {wait:sec} | {fx:fn}
function plan(b, ...tasks) { b.tasks.push(...tasks); }
function say(b, text, d = 4.5) { b.bubble = { text, until: T + d, born: T }; }
function goHome(b) { return { go: b.home }; }

function stepBot(b, dt) {
  if (b.path.length) {
    const p = b.path[0], dx = p.x - b.x, dy = p.y - b.y, d = Math.hypot(dx, dy), v = 115 * dt;
    if (Math.abs(dx) > 0.5) b.face = dx > 0 ? 1 : -1;
    if (d <= v) { b.x = p.x; b.y = p.y; b.path.shift(); } else { b.x += dx / d * v; b.y += dy / d * v; }
    b.walk += dt * 10;
    return;
  }
  const t = b.tasks[0];
  if (!t) return idle(b);
  if (t.go) { b.tasks.shift(); routeTo(b, t.go[0], t.go[1]); return; }
  if (t.say !== undefined) { b.tasks.shift(); say(b, t.say, t.d || 4.5); return; }
  if (t.fx) { b.tasks.shift(); t.fx(); return; }
  if (t.wait !== undefined) { t.until = t.until || T + t.wait; if (T >= t.until) b.tasks.shift(); }
}
function idle(b) {
  if (T < b.idleAt) return;
  b.idleAt = T + 7 + Math.random() * 9;
  if (b.kind === "king") return;                                   // the Emperor stays at the head of the table
  const s = spot(b.home[0], b.home[1]), r = L.rooms[b.home[0]];
  if (b.room !== b.home[0]) return plan(b, goHome(b));
  const nx = Math.max(r.x + 24, Math.min(r.x + r.w - 24, s.x + (Math.random() - 0.5) * 60));
  const ny = Math.max(r.y + 50, Math.min(r.y + r.h - 18, s.y + (Math.random() - 0.5) * 22));
  b.path = [{ x: nx, y: ny }];
}

// ------------------------------------------------------------------ live data + scenarios (real changes only)
let D = null, prev = null, lastOk = 0, T = 0, FX = { radar: -9, tg: -9, exec: -9, execRed: false, renderOn: 0 };
async function poll() {
  try {
    const r = await fetch("/api/live", { cache: "no-store" });
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || "live");
    prev = D; D = j; lastOk = Date.now();
    header(); scenarios(prev, D);
    if (SHEET.open && SHEET.room) openRoom(SHEET.room, true);
  } catch (e) { header(true); }
}
function header(err) {
  const off = err || Date.now() - lastOk > 20000;
  $("live").classList.toggle("off", off); $("liveTxt").textContent = off ? "OFFLINE" : "LIVE";
  if (D) { $("nUp").textContent = D.up + "/" + D.total; $("counter").classList.toggle("warn", D.up < D.total); }
}
setInterval(() => { const d = new Date(); $("clock").textContent = d.toTimeString().slice(0, 5); }, 1000);

function hhmm(sec) { if (!sec) return "--:--"; return new Date(sec * 1000).toTimeString().slice(0, 5); }
function mmss(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); }
function nextScanIn() { return D && D.keepa.next_scan_at ? D.keepa.next_scan_at - Date.now() / 1000 : null; }

function dealScenario(deal, ch) {
  const k = BOT.dealo, p = BOT.pub, where = ch === "public" ? "📢 @BlitzYDeals (60–79%)" : "👨‍👩‍👧 قناة العائلة (88%+)";
  plan(k, { go: ["pub", "visit"] }, { say: "📣 " + deal.title + "  −" + deal.pct + "%", d: 5 },
    { fx: () => { FX.tg = T; FX.ch = ch; plan(p, { say: "✅ نُشر على " + where + " · cyberlume4-21", d: 4.5 }); } }, { wait: 4.5 }, goHome(k));
}
function chans() { return (D && D.keepa.channels) || { public: { today: 0, last: [] }, family: { today: 0, last: [] } }; }
function scenarios(a, b) {
  if (!b) return;
  const sb = b.keepa.last_scan, ok = (x) => x && x.at;
  if (!a) {                                                       // first load: greet with the real numbers
    plan(BOT.jarvis, { say: "أهلاً يا معلم 👋 الأنظمة " + b.up + "/" + b.total + " شغّالة", d: 5 });
    const n = nextScanIn();
    if (n != null) plan(BOT.dealo, { wait: 1.2 }, { say: "🛰️ آخر فحص " + hhmm(sb && sb.at) + " · الجاي بعد " + mmss(n), d: 5 });
    if (b.render.busy) renderStart(b);
    return;
  }
  const sa = a.keepa.last_scan;
  if (ok(sb) && (!ok(sa) || sb.at > sa.at)) {                     // a NEW Keepa scan just ran (every 6 min)
    FX.radar = T;
    plan(BOT.dealo, { say: sb.error ? "⚠️ Keepa: " + sb.error : "🛰️ فحص Keepa: " + sb.fetched + " عرض · " + sb.new + " جديد", d: 4.5 }, { wait: 1.2 });
  }
  for (const ch of ["family", "public"]) {                      // a deal really went out on this channel
    const ca = ((a.keepa.channels || {})[ch] || { last: [] }).last[0], cb = ((b.keepa.channels || {})[ch] || { last: [] }).last[0];
    if (cb && (!ca || cb.at > ca.at)) dealScenario(cb, ch);
  }
  const ma = (a.keepa.megas[0] || {}).at || 0, mb = b.keepa.megas[0];
  if (mb && mb.at > ma) { FX.exec = T; FX.execRed = true; plan(BOT.jarvis, { say: "🚨 صفقة خيالية −" + mb.pct + "% · نبّهت يامن", d: 5 });
    plan(BOT.yamen, { wait: 1.5 }, { say: "😎 ممتاز!", d: 3 }); }
  if (!a.render.busy && b.render.busy) renderStart(b);
  if (a.render.busy && !b.render.busy) renderStop(b);
  const ra = (a.render.reels[0] || {}).at || 0, rb = b.render.reels[0];
  if (rb && rb.at > ra) plan(BOT.pub, { say: "🎞️ ريل جديد وصل عالتيليغرام: " + rb.title, d: 5 });
  const ca = (a.publish.cards[0] || {}).at || 0, cb = b.publish.cards[0];
  if (cb && cb.at > ca) plan(BOT.pub, { wait: 0.5 }, { say: "📲 كرت فيديو جديد بانتظار موافقتك", d: 4.5 });
  const downA = new Set(a.services.filter((s) => !s.up).map((s) => s.id));
  for (const s of b.services) if (!s.up && !downA.has(s.id)) {
    plan(BOT.bob, { go: ["exec", "visit"] }, { say: "⚠️ " + s.label + " واقف · عم صلّحه", d: 5 }, { wait: 3 }, goHome(BOT.bob));
  }
  for (const s of b.services) if (s.up && downA.has(s.id)) plan(BOT.bob, { say: "✅ " + s.label + " رجع اشتغل", d: 4 });
}
function renderStart(b) {
  FX.renderOn = T;
  const label = b.render.jobs.title || b.render.lock || "فيديو جديد";
  plan(BOT.motion, { go: ["render", "mon"] }, { say: "🎬 رندر: " + label, d: 5 });
  plan(BOT.forge, { go: ["render", "rack"] }, { say: "🔥 RTX 4070 شغّال", d: 4 });
}
function renderStop() {
  plan(BOT.motion, { say: "✅ الفيديو صار بالـ Vault", d: 4.5 }, { wait: 4 }, goHome(BOT.motion));
}
// ambient errands that only show real numbers
setInterval(() => {
  if (!D || !L) return;
  const pick = Math.floor(Math.random() * 5), tok = D.keepa.tokens;
  if (pick === 0 && !BOT.jarvis.tasks.length) plan(BOT.jarvis, { go: ["keepa", "visit"] }, { say: "📊 توكنات Keepa: " + (tok ? tok.left : "?") + " · اليوم " + D.keepa.posted_today + " منشور", d: 4.5 }, { wait: 4 }, goHome(BOT.jarvis));
  else if (pick === 1 && !BOT.bob.tasks.length) plan(BOT.bob, { go: ["keepa", "visit"] }, { wait: 1 }, { go: ["exec", "visit"] }, { say: "🛡️ دورية: " + D.up + "/" + D.total + " سليم", d: 3.5 }, { wait: 3 }, goHome(BOT.bob));
  else if (pick === 2 && !BOT.dealo.tasks.length) { const n = nextScanIn(); if (n != null) plan(BOT.dealo, { say: "⏱️ فحص Keepa الجاي بعد " + mmss(n), d: 4 }); }
  else if (pick === 3 && !BOT.maryam.tasks.length) plan(BOT.maryam, { go: ["pub", "visit"] }, { say: "🎨 عم راجع تصميم الكوفرات", d: 4 }, { wait: 3.5 }, goHome(BOT.maryam));
  else if (pick === 4 && !BOT.pub.tasks.length) plan(BOT.pub, { say: "📣 القناة: " + D.keepa.posted_today + " صفقة اليوم · TT/IG يدوي (" + D.publish.pending + " بانتظارك)", d: 4.5 });
}, 14000);

// ------------------------------------------------------------------ drawing helpers
function rr(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
function glow(c, b) { ctx.shadowColor = c; ctx.shadowBlur = b; }
function noGlow() { ctx.shadowBlur = 0; }
const AR = /[؀-ۿ]/;
function txt(s, x, y, o = {}) {
  ctx.font = (o.w || 600) + " " + (o.s || 13) + "px 'Segoe UI','Segoe UI Arabic',Tahoma,Arial,sans-serif";
  ctx.fillStyle = o.c || COL.text; ctx.textAlign = o.a || "center"; ctx.textBaseline = o.b || "middle";
  ctx.direction = AR.test(s) ? "rtl" : "ltr";
  if (o.max) { while (ctx.measureText(s).width > o.max && s.length > 3) s = s.slice(0, -2); }
  ctx.fillText(s, x, y); ctx.direction = "ltr";
}
function plant(x, y, s = 1) {
  ctx.fillStyle = "#3a2a1c"; rr(x - 7 * s, y, 14 * s, 11 * s, 3); ctx.fill();
  ctx.fillStyle = "#1f8a5b";
  for (const [dx, dy, r] of [[-5, -4, 7], [5, -5, 7], [0, -11, 8], [-2, -16, 5], [6, -13, 5]]) { ctx.beginPath(); ctx.arc(x + dx * s, y + dy * s, r * s, 0, 7); ctx.fill(); }
}
function lamp(x, y, c, k = 1) {
  const g = ctx.createRadialGradient(x, y, 2, x, y, 90 * k);
  g.addColorStop(0, c + "55"); g.addColorStop(1, c + "00"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, 90 * k, 0, 7); ctx.fill();
}
function screen(x, y, w, h, c, on = 1) {
  ctx.fillStyle = "#0a0f1d"; rr(x, y, w, h, 6); ctx.fill();
  ctx.strokeStyle = c; ctx.globalAlpha = 0.5 + 0.5 * on; ctx.lineWidth = 1.5; rr(x, y, w, h, 6); ctx.stroke(); ctx.globalAlpha = 1;
  const g = ctx.createLinearGradient(x, y, x, y + h); g.addColorStop(0, c + (on ? "33" : "11")); g.addColorStop(1, c + "05");
  ctx.fillStyle = g; rr(x + 2, y + 2, w - 4, h - 4, 5); ctx.fill();
}
function desk(x, y, w, h) {
  ctx.fillStyle = "#2a2036"; rr(x, y, w, h, 6); ctx.fill();
  ctx.fillStyle = "#3a2e4a"; rr(x, y, w, h * 0.35, 6); ctx.fill();
}

// ------------------------------------------------------------------ rooms
const ROOMDEF = {
  exec: { c: COL.gold, ar: "جناح الإدارة · الاجتماعات", en: "EXECUTIVE SUITE", ic: "👑" },
  keepa: { c: COL.cyan, ar: "رادار Keepa · صفقات أمازون", en: "KEEPA RADAR", ic: "🛰️" },
  pub: { c: COL.tg, ar: "مكتب النشر", en: "PUBLISHING · TG / TT / IG", ic: "📣" },
  render: { c: COL.orange, ar: "استوديو الفيديو والرندر", en: "RTX 4070 · HIGGSFIELD VAULT", ic: "🎬" },
};
function shell(r, d) {
  ctx.save();
  glow(d.c, 18); ctx.fillStyle = "#0b1122"; rr(r.x, r.y, r.w, r.h, 16); ctx.fill(); noGlow();
  const fg = ctx.createLinearGradient(r.x, r.y, r.x, r.y + r.h); fg.addColorStop(0, "#111a30"); fg.addColorStop(1, "#0a1020");
  ctx.fillStyle = fg; rr(r.x, r.y, r.w, r.h, 16); ctx.fill();
  ctx.save(); rr(r.x, r.y, r.w, r.h, 16); ctx.clip();
  ctx.strokeStyle = "rgba(255,255,255,.035)"; ctx.lineWidth = 1;
  for (let x = r.x; x < r.x + r.w; x += 28) { ctx.beginPath(); ctx.moveTo(x, r.y); ctx.lineTo(x, r.y + r.h); ctx.stroke(); }
  for (let y = r.y; y < r.y + r.h; y += 28) { ctx.beginPath(); ctx.moveTo(r.x, y); ctx.lineTo(r.x + r.w, y); ctx.stroke(); }
  lamp(r.x + r.w * 0.5, r.y + 10, d.c, Math.max(1, r.w / 300));
  ctx.restore();
  ctx.strokeStyle = d.c + "aa"; ctx.lineWidth = 2; rr(r.x + 1, r.y + 1, r.w - 2, r.h - 2, 15); ctx.stroke();
  // label plate (RTL, top right)
  ctx.font = "800 14px 'Segoe UI','Segoe UI Arabic',Tahoma"; const lw = Math.min(r.w - 24, ctx.measureText(d.ar).width + 54);
  ctx.fillStyle = "rgba(6,9,18,.85)"; rr(r.x + r.w - lw - 10, r.y + 9, lw, 26, 9); ctx.fill();
  ctx.strokeStyle = d.c + "88"; ctx.lineWidth = 1; rr(r.x + r.w - lw - 10, r.y + 9, lw, 26, 9); ctx.stroke();
  txt(d.ic, r.x + r.w - 24, r.y + 22, { s: 14 });
  txt(d.ar, r.x + r.w - 38, r.y + 22, { s: 13.5, w: 800, a: "right", max: lw - 40 });
  if (r.w - lw - 30 > 80) txt(d.en, r.x + 14, r.y + 22, { s: 10, w: 700, a: "left", c: d.c + "cc", max: r.w - lw - 30 });
  ctx.restore();
}
function drawExec(r) {
  const up = D ? D.up : 0, tot = D ? D.total : 12, flash = T - FX.exec < 3 ? (Math.sin(T * 14) > 0 ? 1 : 0.4) : 0;
  // status wall
  const sw = { x: r.x + 14, y: r.y + 44, w: r.w * 0.42, h: Math.min(r.h * 0.30, 90) };
  screen(sw.x, sw.y, sw.w, sw.h, flash && FX.execRed ? COL.red : COL.green, 1);
  txt("حالة المنظومة", sw.x + sw.w - 10, sw.y + 14, { s: 11, a: "right", c: COL.muted });
  txt(up + "/" + tot, sw.x + sw.w * 0.5, sw.y + sw.h * 0.52, { s: Math.min(30, sw.h * 0.42), w: 900, c: up === tot ? COL.green : COL.gold });
  txt(D ? (D.comms.up ? "comms ✓" : "comms ✗") + " · Keepa " + (D.keepa.mode === "keepa" ? "✓" : "–") + " · GPU " + (D.render.busy ? "🔥" : "idle") : "…",
    sw.x + sw.w / 2, sw.y + sw.h - 12, { s: 10.5, c: COL.muted, max: sw.w - 10 });
  // Jarvis desk + terminal
  const j = spot("exec", "jarvis"); screen(j.x - 30, j.y - 74, 60, 30, COL.gold, 0.6 + 0.4 * Math.sin(T * 2)); desk(j.x - 46, j.y - 42, 92, 20);
  // meeting table
  const m = { x: r.x + r.w * 0.5, y: r.y + r.h * 0.66 };
  ctx.fillStyle = "#3b2a1b"; ctx.beginPath(); ctx.ellipse(m.x, m.y, r.w * 0.17, r.h * 0.11, 0, 0, 7); ctx.fill();
  ctx.strokeStyle = "#f5c54255"; ctx.lineWidth = 2; ctx.stroke();
  txt("☕", m.x - 16, m.y, { s: 12 }); txt("📈", m.x + 14, m.y - 2, { s: 12 });
  // Emperor's chair
  const y = spot("exec", "yamen"); ctx.fillStyle = "#5a1d2a"; rr(y.x - 20, y.y - 4, 40, 26, 8); ctx.fill();
  ctx.strokeStyle = COL.gold; ctx.lineWidth = 1.5; rr(y.x - 20, y.y - 4, 40, 26, 8); ctx.stroke();
  // Maryam design board
  const mb = spot("exec", "maryam"); ctx.fillStyle = "#151b2e"; rr(mb.x - 30, mb.y - 82, 60, 40, 6); ctx.fill();
  ["#f472b6", "#22d3ee", "#f5c542", "#a78bfa"].forEach((c, i) => { ctx.fillStyle = c; rr(mb.x - 24 + i * 13, mb.y - 74, 10, 10, 3); ctx.fill(); });
  ctx.fillStyle = "#f472b6aa"; rr(mb.x - 24, mb.y - 58, 48 * (0.5 + 0.5 * Math.sin(T * 0.6)), 6, 3); ctx.fill();
  plant(r.x + 22, r.y + r.h - 18); plant(r.x + r.w - 22, r.y + r.h - 18);
}
function drawKeepa(r) {
  const cx = r.x + r.w * 0.29, cy = r.y + r.h * 0.38, R = Math.min(r.w * 0.21, r.h * 0.22);
  // radar
  ctx.save(); glow(COL.cyan, 14); ctx.strokeStyle = COL.cyan + "99"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.stroke(); noGlow();
  ctx.strokeStyle = COL.cyan + "33"; ctx.lineWidth = 1;
  for (const k of [0.33, 0.66]) { ctx.beginPath(); ctx.arc(cx, cy, R * k, 0, 7); ctx.stroke(); }
  ctx.beginPath(); ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy); ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R); ctx.stroke();
  const a = T * 1.6, sw = ctx.createConicGradient ? ctx.createConicGradient(a - 0.9, cx, cy) : null;
  if (sw) { sw.addColorStop(0, "rgba(34,211,238,0)"); sw.addColorStop(0.14, "rgba(34,211,238,.45)"); sw.addColorStop(0.15, "rgba(34,211,238,0)");
    ctx.fillStyle = sw; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill(); }
  (D ? D.keepa.last_deals.slice(0, 6) : []).forEach((d, i) => { const ang = i * 1.9 + 0.6, rad = R * (0.3 + (i % 3) * 0.22);
    ctx.fillStyle = (d.pct >= 90 ? COL.gold : COL.green); glow(ctx.fillStyle, 8); ctx.beginPath();
    ctx.arc(cx + Math.cos(ang) * rad, cy + Math.sin(ang) * rad, 3 + 1.5 * Math.sin(T * 3 + i), 0, 7); ctx.fill(); noGlow(); });
  const pulse = T - FX.radar;                                     // scan burst
  if (pulse < 2.2) { ctx.strokeStyle = "rgba(34,211,238," + (1 - pulse / 2.2) + ")"; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(cx, cy, R * (0.2 + pulse * 0.7), 0, 7); ctx.stroke(); }
  ctx.restore();
  // stats panel
  const px = r.x + r.w * 0.56, py = r.y + 46, pw = r.w * 0.40, ph = r.h * 0.48;
  screen(px, py, pw, ph, COL.cyan, 1);
  const k = D && D.keepa, n = nextScanIn(), tok = k && k.tokens, ls = k && k.last_scan;
  const rows = [["آخر فحص", ls ? hhmm(ls.at) : "--:--"], ["الجاي بعد", n == null ? "--" : mmss(n)],
    ["توكنات", tok ? tok.left + " (+" + tok.rate + "/د)" : "…"], ["اليوم", k ? k.posted_today + " منشور" : "…"], ["الفلتر", k ? k.min + "%+ · " + k.max_age_min + "د" : "…"]];
  const lh = (ph - 12) / rows.length;
  rows.forEach(([a, b], i) => { const yy = py + 8 + lh * (i + 0.5);
    txt(a, px + pw - 8, yy, { s: 10.5, a: "right", c: COL.muted }); txt(b, px + 8, yy, { s: 11.5, a: "left", w: 800, c: i === 1 ? COL.cyan : COL.text, max: pw * 0.55 }); });
  // last deal ticker
  const d0 = k && k.last_deals[0], ty = r.y + r.h * 0.64;
  ctx.fillStyle = "rgba(6,9,18,.8)"; rr(r.x + 12, ty, r.w - 24, 24, 8); ctx.fill();
  ctx.strokeStyle = COL.green + "66"; rr(r.x + 12, ty, r.w - 24, 24, 8); ctx.stroke();
  txt(d0 ? "آخر صفقة: −" + d0.pct + "% · " + d0.title : "بانتظار أول صفقة…", r.x + r.w - 20, ty + 12, { s: 11, a: "right", c: COL.green, max: r.w - 40 });
  // console + rack
  const c = spot("keepa", "console"); desk(c.x - 40, c.y - 42, 80, 18);
  // small server rack: always BELOW the "last deal" ticker (never covers its text), bottom-left corner of the room
  const rkTop = ty + 24 + 10, rkH = Math.max(24, Math.min(56, r.y + r.h - 12 - rkTop)), rkX = r.x + 18, leds = Math.max(2, Math.floor((rkH - 10) / 8));
  ctx.fillStyle = "#121a2e"; rr(rkX, rkTop, 28, rkH, 5); ctx.fill();
  for (let i = 0; i < leds; i++) { ctx.fillStyle = (Math.sin(T * 5 + i * 2) > 0.2) ? COL.cyan : "#1e3a4a"; ctx.fillRect(rkX + 6, rkTop + 6 + i * 8, 4, 3); ctx.fillStyle = (Math.sin(T * 7 + i) > 0.5) ? COL.green : "#1e3a2a"; ctx.fillRect(rkX + 17, rkTop + 6 + i * 8, 4, 3); }
}
function drawPub(r) {
  const on = T - FX.tg < 6;
  const desks = [["tg", "Telegram", COL.tg, D ? "اليوم " + D.keepa.posted_today : "…"], ["tt", "TikTok", "#ff2d55", D ? "يدوي · " + D.publish.pending : "…"],
    ["ig", "Instagram", "#e1306c", "يدوي"]];
  desks.forEach(([id, name, c, sub]) => {
    const s = spot("pub", id), w = Math.min(70, r.w * 0.27);
    const fl = id === "tg" && on ? (Math.sin(T * 12) > 0 ? 1 : 0.5) : 0.55;
    screen(s.x - w / 2 + 4, s.y - 82, w - 8, 36, c, fl);
    txt(name, s.x, s.y - 72, { s: 9.5, w: 800, c, max: w - 12 });
    txt(sub, s.x, s.y - 57, { s: 10, c: COL.text, max: w - 12 });
    desk(s.x - w / 2, s.y - 44, w, 16);
  });
  // ON AIR sign
  const ax = r.x + r.w * 0.44, ay = r.y + 44; ctx.fillStyle = on ? "#3a0d14" : "#1a1420"; rr(ax, ay, 66, 22, 6); ctx.fill();
  if (on) glow(COL.red, 14); txt("ON AIR", ax + 33, ay + 11, { s: 11, w: 900, c: on ? "#ff6b6b" : "#5a4a5a" }); noGlow();
  const e = spot("pub", "edit"); screen(e.x - 26, e.y - 70, 52, 26, COL.violet, 0.5 + 0.3 * Math.sin(T * 1.5)); desk(e.x - 30, e.y - 42, 60, 14);
  // channel board: public @BlitzYDeals (60-79 %) and the private family channel (88-100 %) side by side, live counts
  const C = chans(), bx = r.x + r.w * 0.44, bw = r.w * 0.53, by = r.y + 72, bh = 26;
  [["public", "@BlitzYDeals", "60–79%", COL.green], ["family", "العائلة", "88–100%", COL.gold]].forEach(([id, nm, rg, c], i) => {
    const y = by + i * (bh + 6), hot = on && FX.ch === id && Math.sin(T * 12) > 0;
    ctx.fillStyle = hot ? c + "33" : "rgba(6,9,18,.85)"; rr(bx, y, bw, bh, 7); ctx.fill();
    ctx.strokeStyle = c + "99"; ctx.lineWidth = 1.2; rr(bx, y, bw, bh, 7); ctx.stroke();
    txt(nm + " " + rg, bx + bw - 7, y + bh / 2, { s: 9.5, w: 800, a: "right", c, max: bw - 34 });
    txt(String((C[id] || {}).today || 0), bx + 9, y + bh / 2, { s: 12, w: 900, a: "left", c: COL.text });
  });
  plant(r.x + r.w - 20, r.y + r.h - 16, 0.9);
}
function drawRender(r) {
  const busy = D && D.render.busy, k = busy ? 1 : 0;
  // RTX rack
  const s = spot("render", "rack"), rw = Math.min(90, r.w * 0.16), rh = r.h * 0.48;
  if (busy) lamp(s.x, s.y - rh / 2, COL.orange, 1.3);
  ctx.fillStyle = "#121827"; rr(s.x - rw / 2, s.y - rh - 6, rw, rh, 8); ctx.fill();
  ctx.strokeStyle = busy ? COL.orange : "#2a3550"; ctx.lineWidth = 2; rr(s.x - rw / 2, s.y - rh - 6, rw, rh, 8); ctx.stroke();
  txt("RTX 4070", s.x, s.y - rh + 6, { s: 9.5, w: 900, c: busy ? COL.green : COL.muted });
  for (let i = 0; i < 3; i++) {
    const fx = s.x, fy = s.y - rh + 26 + i * (rh - 34) / 3 + 6, fr = Math.min(rw * 0.3, (rh - 34) / 7);
    ctx.strokeStyle = busy ? COL.orange : "#3a4560"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(fx, fy, fr, 0, 7); ctx.stroke();
    const ang = T * (busy ? 18 : 2) + i;
    for (let b = 0; b < 4; b++) { ctx.beginPath(); ctx.moveTo(fx, fy); ctx.lineTo(fx + Math.cos(ang + b * 1.57) * fr * 0.85, fy + Math.sin(ang + b * 1.57) * fr * 0.85); ctx.stroke(); }
  }
  // editing monitors (light up while rendering)
  const m = spot("render", "mon"), mw = Math.min(r.w * 0.40, 300);
  desk(m.x - mw / 2 - 30, m.y + 12, mw + 60, 20);
  for (let i = 0; i < 3; i++) {
    const x = m.x - mw / 2 + i * (mw / 3) + 4, w = mw / 3 - 8, y = m.y - 46;
    screen(x, y, w, 40, busy ? COL.orange : "#3a4560", busy ? 0.75 + 0.25 * Math.sin(T * 4 + i) : 0.2);
    if (busy) for (let t2 = 0; t2 < 3; t2++) { ctx.fillStyle = [COL.violet, COL.cyan, COL.orange][t2] + "cc"; rr(x + 5, y + 8 + t2 * 10, (w - 10) * (0.3 + 0.7 * ((Math.sin(T * 0.8 + t2 + i) + 1) / 2)), 5, 2); ctx.fill(); }
  }
  const jb = D && D.render.jobs;
  txt(busy ? "🎬 " + (jb && jb.title ? jb.title + (jb.progress != null ? " · " + Math.round(jb.progress) + "%" : "") : (D.render.lock || "رندر شغّال")) : "الاستوديو جاهز · بانتظار رندر",
    m.x, m.y - 58, { s: 11, c: busy ? COL.orange : COL.muted, max: mw + 40 });
  // Higgsfield vault shelf
  const v = spot("render", "vault"), vw = Math.min(110, r.w * 0.2), vh = r.h * 0.5;
  ctx.fillStyle = "#151c2e"; rr(v.x - vw / 2, v.y - vh - 4, vw, vh, 8); ctx.fill();
  ctx.strokeStyle = COL.violet + "88"; ctx.lineWidth = 1.5; rr(v.x - vw / 2, v.y - vh - 4, vw, vh, 8); ctx.stroke();
  const total = D ? D.render.vault_total : 0, today = D ? D.render.vault_today : 0;
  for (let i = 0; i < Math.min(18, total); i++) {
    const col = i % 6, row = Math.floor(i / 6), cxx = v.x - vw / 2 + 10 + col * ((vw - 20) / 6) + 5, cyy = v.y - vh + 26 + row * 20;
    ctx.fillStyle = i < today ? COL.gold : "#4b5577"; ctx.beginPath(); ctx.arc(cxx, cyy, 5, 0, 7); ctx.fill();
  }
  txt("Higgsfield_Vault", v.x, v.y - 26, { s: 9.5, w: 800, c: COL.violet, max: vw - 6 });
  txt("اليوم " + today + " · الكل " + total, v.y ? v.x : 0, v.y - 12, { s: 10, c: COL.text, max: vw - 6 });
  // sofa
  const so = spot("render", "sofa"); ctx.fillStyle = "#2b2140"; rr(so.x - 34, so.y + 4, 68, 18, 8); ctx.fill();
  plant(r.x + r.w * 0.30, r.y + r.h - 16, 0.9);
}
function corridors() {
  for (const c of L.cor) {
    ctx.fillStyle = "#0a0f1c"; rr(c.x0, c.y - 18, c.x1 - c.x0, 36, 12); ctx.fill();
    ctx.setLineDash([14, 12]); ctx.lineDashOffset = -T * 30; ctx.strokeStyle = "rgba(245,197,66,.35)"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(c.x0 + 12, c.y); ctx.lineTo(c.x1 - 12, c.y); ctx.stroke(); ctx.setLineDash([]);
    for (let x = c.x0 + 30; x < c.x1; x += 70) { ctx.fillStyle = "rgba(34,211,238," + (0.25 + 0.2 * Math.sin(T * 2 + x)) + ")"; ctx.beginPath(); ctx.arc(x, c.y - 14, 2, 0, 7); ctx.fill(); }
  }
  if (L.spine) { const s = L.spine; ctx.fillStyle = "#0a0f1c"; rr(s.x - 18, s.y0, 36, s.y1 - s.y0, 10); ctx.fill();
    ctx.setLineDash([10, 10]); ctx.lineDashOffset = -T * 30; ctx.strokeStyle = "rgba(245,197,66,.3)"; ctx.beginPath(); ctx.moveTo(s.x, s.y0); ctx.lineTo(s.x, s.y1); ctx.stroke(); ctx.setLineDash([]); }
  for (const k in L.rooms) for (const d of L.rooms[k].doors) {           // door light
    const y = edgeY(k, d.c), ey = L.cor[d.c].y < L.rooms[k].y ? L.rooms[k].y : L.rooms[k].y + L.rooms[k].h;
    ctx.fillStyle = ROOMDEF[k].c; glow(ROOMDEF[k].c, 10); rr(d.x - 16, ey - 2, 32, 4, 2); ctx.fill(); noGlow(); void y;
  }
}

// ------------------------------------------------------------------ robot drawing
function drawBot(b) {
  const moving = b.path.length > 0, bob = moving ? Math.abs(Math.sin(b.walk)) * -3 : Math.sin(T * 2.2 + b.phase) * 1.6;
  const x = b.x, y = b.y + bob, c = b.color;
  ctx.save();
  ctx.fillStyle = "rgba(0,0,0,.35)"; ctx.beginPath(); ctx.ellipse(b.x, b.y + 15, 13, 4, 0, 0, 7); ctx.fill();
  // arms
  const sw = moving ? Math.sin(b.walk) * 0.6 : Math.sin(T * 1.5 + b.phase) * 0.12;
  for (const side of [-1, 1]) { ctx.save(); ctx.translate(x + side * 12, y + 2); ctx.rotate(side * sw);
    ctx.fillStyle = c; rr(-2.5, 0, 5, 11, 2.5); ctx.fill(); ctx.restore(); }
  // body
  const g = ctx.createLinearGradient(x, y - 4, x, y + 14); g.addColorStop(0, c); g.addColorStop(1, shade(c, -0.35));
  ctx.fillStyle = g; rr(x - 10, y - 4, 20, 18, 7); ctx.fill();
  ctx.fillStyle = "rgba(255,255,255,.85)"; rr(x - 5, y + 1, 10, 7, 3); ctx.fill();
  ctx.fillStyle = (Math.sin(T * 4 + b.phase) > 0) ? c : "#ffffff"; ctx.beginPath(); ctx.arc(x, y + 4.5, 1.8, 0, 7); ctx.fill();
  // head
  ctx.fillStyle = "#0b1020"; rr(x - 13, y - 24, 26, 19, 8); ctx.fill();
  ctx.strokeStyle = c; ctx.lineWidth = 1.6; rr(x - 13, y - 24, 26, 19, 8); ctx.stroke();
  const blink = (T % 4.3) < 0.13, look = moving ? b.face * 2 : Math.sin(T * 0.7 + b.phase) * 1.5;
  ctx.fillStyle = c; glow(c, 8);
  for (const ex of [-5, 5]) { rr(x + ex - 2.5 + look, y - 17, 5, blink ? 1.2 : 6, 2); ctx.fill(); }
  noGlow();
  // antenna
  ctx.strokeStyle = c; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x, y - 24); ctx.lineTo(x, y - 30); ctx.stroke();
  ctx.fillStyle = (Math.sin(T * 3 + b.phase) > 0) ? c : "#ffffff"; glow(c, 10); ctx.beginPath(); ctx.arc(x, y - 31.5, 2.6, 0, 7); ctx.fill(); noGlow();
  // role details
  if (b.kind === "king") { ctx.fillStyle = COL.gold; ctx.beginPath(); ctx.moveTo(x - 10, y - 25); ctx.lineTo(x - 10, y - 33); ctx.lineTo(x - 5, y - 28);
    ctx.lineTo(x, y - 35); ctx.lineTo(x + 5, y - 28); ctx.lineTo(x + 10, y - 33); ctx.lineTo(x + 10, y - 25); ctx.closePath(); ctx.fill(); }
  if (b.kind === "designer") { ctx.fillStyle = COL.pink; ctx.beginPath(); ctx.ellipse(x - 9, y - 25, 6, 3.5, -0.4, 0, 7); ctx.fill(); }
  if (b.kind === "guard") { ctx.fillStyle = COL.green; ctx.beginPath(); ctx.moveTo(x - 4, y + 9); ctx.lineTo(x + 4, y + 9); ctx.lineTo(x, y + 14); ctx.fill(); }
  if (b.kind === "boss") { ctx.fillStyle = "#1a1408"; ctx.beginPath(); ctx.moveTo(x, y - 4); ctx.lineTo(x - 3, y + 6); ctx.lineTo(x, y + 12); ctx.lineTo(x + 3, y + 6); ctx.fill(); }
  // name tag
  ctx.font = "800 9px Consolas,monospace"; const tw = ctx.measureText(b.name).width + 10;
  ctx.fillStyle = "rgba(6,9,18,.85)"; rr(x - tw / 2, b.y + 19, tw, 13, 5); ctx.fill();
  txt(b.name, x, b.y + 25.5, { s: 9, w: 800, c });
  ctx.restore();
}
function shade(hex, k) { const n = parseInt(hex.slice(1), 16); let r = n >> 16, g = (n >> 8) & 255, b = n & 255;
  r = Math.round(r * (1 + k)); g = Math.round(g * (1 + k)); b = Math.round(b * (1 + k));
  return "rgb(" + [r, g, b].map((v) => Math.max(0, Math.min(255, v))).join(",") + ")"; }
function drawBubble(b) {
  if (!b.bubble || T > b.bubble.until) { b.bubble = null; return; }
  const age = T - b.bubble.born, out = b.bubble.until - T, a = Math.min(1, age * 5, out * 3);
  ctx.save(); ctx.globalAlpha = a;
  ctx.font = "700 12.5px 'Segoe UI','Segoe UI Arabic',Tahoma";
  const maxW = Math.min(250, W * 0.62);
  const words = b.bubble.text.split(" "), lines = [];
  let cur = "";
  for (const w of words) { const t2 = cur ? cur + " " + w : w; if (ctx.measureText(t2).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t2; }
  if (cur) lines.push(cur);
  const ls = lines.slice(0, 3), w = Math.max(...ls.map((l) => ctx.measureText(l).width)) + 20, h = ls.length * 17 + 12;
  let bx = b.x - w / 2, by = b.y - 46 - h + (1 - Math.min(1, age * 5)) * 8;
  bx = Math.max(6, Math.min(W - w - 6, bx)); by = Math.max(4, by);
  glow(b.color, 14); ctx.fillStyle = "rgba(10,15,30,.95)"; rr(bx, by, w, h, 10); ctx.fill(); noGlow();
  ctx.strokeStyle = b.color; ctx.lineWidth = 1.5; rr(bx, by, w, h, 10); ctx.stroke();
  ctx.fillStyle = "rgba(10,15,30,.95)"; ctx.beginPath(); ctx.moveTo(b.x - 6, by + h - 1); ctx.lineTo(b.x + 6, by + h - 1); ctx.lineTo(b.x, by + h + 7); ctx.fill();
  ls.forEach((l, i) => txt(l, bx + w / 2, by + 14 + i * 17, { s: 12.5, w: 700 }));
  ctx.restore();
}

// ------------------------------------------------------------------ frame
let last = performance.now();
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000); last = now; T += dt;
  if (!L) layout();
  for (const b of BOTS) stepBot(b, dt);
  ctx.setTransform(DPR() * Z, 0, 0, DPR() * Z, 0, 0);
  const bg = ctx.createLinearGradient(0, 0, 0, H); bg.addColorStop(0, "#070b17"); bg.addColorStop(1, "#05070f");
  ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
  corridors();
  for (const k of ["exec", "keepa", "pub", "render"]) { const r = L.rooms[k]; shell(r, ROOMDEF[k]);
    ({ exec: drawExec, keepa: drawKeepa, pub: drawPub, render: drawRender })[k](r); }
  const hr = new Date().getHours();                                // gentle night tint (22:00 - 06:00)
  if (hr >= 22 || hr < 6) { ctx.fillStyle = "rgba(10,20,60,.18)"; ctx.fillRect(0, 0, W, H); }
  [...BOTS].sort((a, b) => a.y - b.y).forEach(drawBot);
  BOTS.forEach(drawBubble);
  requestAnimationFrame(frame);
}
function navH() { document.body.style.setProperty("--navh", document.querySelector("nav").offsetHeight + "px"); L = null; }
window.addEventListener("resize", navH); navH();

// ------------------------------------------------------------------ taps: robot -> bubble with its role, room -> live sheet
cv.addEventListener("click", (e) => {
  const r = cv.getBoundingClientRect(), wx = (e.clientX - r.left) / Z, wy = (e.clientY - r.top) / Z;
  const hit = BOTS.find((b) => Math.abs(b.x - wx) < 18 && wy > b.y - 36 && wy < b.y + 32);
  if (hit) return say(hit, hit.ar, 3.5);
  for (const k in L.rooms) { const m = L.rooms[k]; if (wx >= m.x && wx <= m.x + m.w && wy >= m.y && wy <= m.y + m.h) return openRoom(k); }
});
const SHEET = { open: false, room: null };
function sheet(open) { $("sheet").classList.toggle("open", open); $("scrim").classList.toggle("open", open || $("chat").classList.contains("open")); SHEET.open = open; if (!open) SHEET.room = null; }
function chatSheet(open) { $("chat").classList.toggle("open", open); $("scrim").classList.toggle("open", open || SHEET.open); if (open) setTimeout(() => $("askIn").focus(), 250); }
$("shX").onclick = () => sheet(false); $("chX").onclick = () => chatSheet(false);
$("scrim").onclick = () => { sheet(false); chatSheet(false); };
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const eur = (x) => x == null ? "" : x.toFixed(2).replace(".", ",") + " €";
function openRoom(k, refresh) {
  if (!D) return;
  const d = ROOMDEF[k]; SHEET.room = k;
  $("shIc").textContent = d.ic; $("shT").textContent = d.ar;
  let h = "";
  if (k === "keepa") {
    const q = D.keepa, ls = q.last_scan, n = nextScanIn(), t = q.tokens;
    h += `<dl class="kv"><dt>الوضع</dt><dd>${q.mode === "keepa" ? "Keepa API بس (الـ 23 مصدر موقّفين)" : esc(q.mode)}</dd>
      <dt>الفلتر</dt><dd>${q.min}%+ · آخر ${q.max_age_min} دقيقة · بلا DVD/CD · ${q.per_scan} بكل فحص</dd>
      <dt>آخر فحص</dt><dd>${ls ? hhmm(ls.at) + " · " + ls.fetched + " عرض · " + ls.match + " مطابق · " + ls.new + " جديد" : "–"}</dd>
      <dt>الفحص الجاي</dt><dd>${n == null ? "–" : "بعد " + mmss(n)} (كل ${Math.round(q.poll_s / 60)} دقايق)</dd>
      <dt>التوكنات</dt><dd>${t ? t.left + " · +" + t.rate + " بالدقيقة" : "…"}</dd>
      <dt>كود الشريك</dt><dd><span class="gold">${esc(q.tag)}</span> + «Anzeige»</dd>
      <dt>التوزيع</dt><dd>60–79% ← <b class="ok">@BlitzYDeals</b> · 88–100% ← <b class="gold">قناة العائلة</b> · 80–87% تتجاهل</dd>
      <dt>منع التكرار</dt><dd>${((q.channels || {}).state || {}).asins_total ?? "–"} منتج (ASIN) محفوظ للأبد · آخر فحص تجاهل ${((q.channels || {}).state || {}).duplicates_skipped ?? 0} مكرر</dd>
      <dt>التحقق الحي</dt><dd>${((q.channels || {}).state || {}).verifier === "paapi" ? "<b class='ok'>✓ Amazon PA-API (سعر حي رسمي)</b>" : "Keepa Buy Box · <span class='muted'>PA-API جاهز وبيشتغل لحاله أول ما تنحط المفاتيح</span>"}</dd>
      <dt>صيغة العامة</dt><dd>قصيرة ونظيفة: ألماني + إنجليزي، والرابط مع «(*Anzeige)» بس</dd></dl>` +
      [["public", "📢 القناة العامة @BlitzYDeals · 60–79% · 🔒 قصيرة وبدون أسماء", "ok"], ["family", "👨‍👩‍👧 قناة العائلة · 88–100% (+ تنبيه خاص 90%+)", "gold"]].map(([id, t, cls]) => {
        const c = (q.channels || {})[id] || { today: 0, last: [] };
        return `<div class="sec">${t} · اليوم <b class="${cls}">${c.today}</b></div>` +
          (c.last.map((x) => `<div class="item"><span class="tm">${hhmm(x.at)}</span><span class="pc ${cls}">−${x.pct}%</span><span>${esc(x.title)} <span class="muted">${eur(x.price)}</span></span></div>`).join("") || `<div class="muted">لسا ما نزل شي</div>`);
      }).join("") +
      (q.megas.length ? `<div class="sec">تنبيهات 90%+</div>` + q.megas.map((x) => `<div class="item"><span class="tm">${hhmm(x.at)}</span><span class="pc gold">−${x.pct}%</span><span>${esc(x.title)}</span></div>`).join("") : "");
  } else if (k === "render") {
    const r = D.render, j = r.jobs;
    h += `<dl class="kv"><dt>RTX 4070</dt><dd>${r.busy ? "<span class='gold'>🔥 شغّال</span> · " + esc(j.title || r.lock || "") + (j.progress != null ? " · " + Math.round(j.progress) + "%" : "") : "<span class='ok'>جاهز</span>"}</dd>
      <dt>طابور الرندر</dt><dd>${j.running} شغّال · ${j.queued} بالانتظار</dd>
      <dt>Higgsfield_Vault</dt><dd>اليوم ${r.vault_today} · الكل ${r.vault_total}</dd>
      <dt>آخر فيديو</dt><dd style="direction:ltr;text-align:right">${esc(r.last_video || "–")}</dd></dl>
      <div class="sec">آخر الريلز يلي وصلت عالتيليغرام</div>` +
      (r.reels.map((x) => `<div class="item"><span class="tm">${hhmm(x.at)}</span><span>${x.kind === "store" ? "🛍️" : "🏷️"} ${esc(x.title)}</span></div>`).join("") || `<div class="muted">ما في ريلز لسا</div>`);
  } else if (k === "pub") {
    const p = D.publish;
    const C = chans();
    h += `<dl class="kv"><dt>@BlitzYDeals</dt><dd>عامة · 60–79% · ${C.public.today} اليوم</dd><dt>قناة العائلة</dt><dd>خاصة · 88–100% · ${C.family.today} اليوم</dd>
      <dt>TikTok / Instagram</dt><dd>يدوي · ${p.pending} فيديو بانتظار موافقتك · ${p.approved} موافق عليه</dd>
      <dt>النشر الأوتوماتيك</dt><dd>${p.auto ? "شغّال" : "مطفي (تذكير 18:30 و21:00)"}</dd></dl>
      <div class="sec">آخر كروت الفيديو</div>` +
      (p.cards.map((x) => `<div class="item"><span class="tm">${hhmm(x.at)}</span><span style="direction:ltr">${esc(x.video)}</span></div>`).join("") || `<div class="muted">–</div>`);
  } else {
    h += `<dl class="kv"><dt>الأنظمة</dt><dd>${D.up}/${D.total} شغّالة</dd><dt>comms</dt><dd>${D.comms.up ? "<span class='ok'>شغّال</span> · " + Math.round((D.comms.uptime_s || 0) / 60) + " دقيقة" : "<span class='bad'>واقف</span>"}</dd></dl>
      <div class="sec">كل الخدمات</div><div class="svc">` +
      D.services.map((s) => `<div>${s.up ? "🟢" : "🔴"} ${esc(s.label)} <span class="muted">:${s.port}</span></div>`).join("") + `</div>
      <div class="sec">الفريق بهالجناح</div><div class="muted">جارفيس (المدير التنفيذي) · يامن (الإمبراطور) · مريم (مديرة التصميم). اكبس على أي روبوت ليعرّفك على حاله.</div>`;
  }
  $("shB").innerHTML = h;
  if (!refresh) sheet(true);
}
$("bKeepa").onclick = () => openRoom("keepa");
$("bAct").onclick = () => {
  if (!D) return;
  const ev = [];
  D.keepa.scans.forEach((s) => ev.push([s.at, "🛰️", "فحص Keepa: " + s.fetched + " عرض · " + s.new + " جديد" + (s.error ? " · ⚠️ " + s.error : "")]));
  D.keepa.last_deals.forEach((d) => ev.push([d.at, "📣", "نُشر −" + d.pct + "% · " + d.title]));
  D.keepa.megas.forEach((m) => ev.push([m.at, "🚨", "تنبيه خاص −" + m.pct + "% · " + m.title]));
  D.render.reels.forEach((r) => ev.push([r.at, "🎞️", "ريل: " + r.title]));
  D.publish.cards.forEach((c) => ev.push([c.at, "📲", "كرت فيديو: " + c.video]));
  ev.sort((a, b) => b[0] - a[0]);
  SHEET.room = null; $("shIc").textContent = "📊"; $("shT").textContent = "النشاط الحي";
  $("shB").innerHTML = ev.slice(0, 40).map(([t, i, s]) => `<div class="item"><span class="tm">${hhmm(t)}</span><span>${i} ${esc(s)}</span></div>`).join("") || "<div class='muted'>–</div>";
  sheet(true);
};
// chat (same /api/chat as the classic HQ; key from /api/key - trusted network only)
let KEY = null;
$("bChat").onclick = () => chatSheet(true);
$("askForm").onsubmit = async (e) => {
  e.preventDefault();
  const m = $("askIn").value.trim(); if (!m) return;
  $("askIn").value = "";
  const log = $("chatLog"), add = (cls, t) => { const d = document.createElement("div"); d.className = "msg " + cls; d.textContent = t; log.appendChild(d); d.scrollIntoView({ block: "end" }); return d; };
  add("me", m); const wait = add("ai", "…");
  plan(BOT.jarvis, { say: "💬 عم فكّر بأمرك…", d: 3 });
  try {
    if (!KEY) KEY = (await (await fetch("/api/key")).json()).key;
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": KEY }, body: JSON.stringify({ message: m }) });
    const j = await r.json(); wait.textContent = j.ok ? j.text : "خطأ: " + (j.error || r.status);
  } catch (err) { wait.textContent = "ما قدرت وصل لجارفيس: " + err.message; }
};
function toast(t) { const el = $("toast"); el.textContent = t; el.classList.add("show"); clearTimeout(toast.h); toast.h = setTimeout(() => el.classList.remove("show"), 3000); }
window.addEventListener("offline", () => toast("📴 انقطع الاتصال")); window.addEventListener("online", () => { toast("📶 رجع الاتصال"); poll(); });

poll(); setInterval(poll, 5000);
requestAnimationFrame(frame);
