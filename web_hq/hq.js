// Jarvis Pixel HQ - procedural pixel art, no external assets.
// Data: /events (SSE from web_hq/server.py). Open with ?demo=1 to fake activity without the server.
"use strict";
const cv = document.getElementById("hq");
const ctx = cv.getContext("2d");
ctx.imageSmoothingEnabled = false;
const W = 960, H = 860, P = 3;            // P = size of one art pixel
const C1 = 215, C2 = 432, C3 = 652, VX = 480;   // C3 = lower corridor (Motion & Script Studio)       // corridor centre lines, vertical connector
const DEMO = /[?&]demo=1/.test(location.search);

// ---------- camera: fit the whole office on any screen, pan with a finger/mouse, pinch / wheel to zoom ----------
const DPR = () => Math.min(window.devicePixelRatio || 1, 2.5);
const CAM = { x: 0, y: 0, z: 1, tx: null, ready: false };   // world px at the screen's top-left, css px per world px
let VW = 1, VH = 1;
function resize() {
  const r = cv.getBoundingClientRect();
  VW = Math.max(1, r.width); VH = Math.max(1, r.height);
  cv.width = Math.round(VW * DPR()); cv.height = Math.round(VH * DPR());
  if (!CAM.ready && VW > 50 && VH > 50) { fitView(true); CAM.ready = true; }   // a hidden / 0-size frame must not lock a tiny zoom
  clampCam();
}
function fitZoom() { return Math.min(VW / (W + 20), VH / (H + 20)); }
function viewFor(x0, y0, w, h, pad) {
  pad = pad == null ? 30 : pad;
  const z = Math.min(VW / (w + pad * 2), VH / (h + pad * 2), 3.2);
  return { z, x: x0 + w / 2 - VW / z / 2, y: y0 + h / 2 - VH / z / 2 };
}
function fitView(instant) {
  // landscape / desktop: whole office. Portrait phone: ~2.5 rooms wide (readable), centred on the main corridor; pan for the rest.
  const v = VH > VW * 1.2 ? (() => { const z = Math.min(VW / 520, VH / 400); return { z, x: 480 - VW / z / 2, y: 330 - VH / z / 2 }; })()
                          : (() => { const z = Math.max(VW / W, VH / H); return { z, x: W / 2 - VW / z / 2, y: H / 2 - VH / z / 2 }; })();
  if (instant) { Object.assign(CAM, v); CAM.tx = null; } else CAM.tx = v;
}
function clampCam() {
  const vw = VW / CAM.z, vh = VH / CAM.z, m = 140;
  CAM.x = vw > W ? (W - vw) / 2 : Math.max(-m, Math.min(W - vw + m, CAM.x));
  CAM.y = vh > H ? (H - vh) / 2 : Math.max(-m, Math.min(H - vh + m, CAM.y));
}
function camStep(dt) {
  if (!CAM.tx) return;
  const k = Math.min(1, dt * 7);
  CAM.x += (CAM.tx.x - CAM.x) * k; CAM.y += (CAM.tx.y - CAM.y) * k; CAM.z += (CAM.tx.z - CAM.z) * k;
  if (Math.abs(CAM.tx.z - CAM.z) < 0.002 && Math.abs(CAM.tx.x - CAM.x) < 0.4 && Math.abs(CAM.tx.y - CAM.y) < 0.4) {
    CAM.x = CAM.tx.x; CAM.y = CAM.tx.y; CAM.z = CAM.tx.z; CAM.tx = null;
  }
}
function zoomAt(sx, sy, f) {
  CAM.tx = null;
  const wx = sx / CAM.z + CAM.x, wy = sy / CAM.z + CAM.y;
  CAM.z = Math.max(fitZoom() * 0.85, Math.min(4, CAM.z * f));
  CAM.x = wx - sx / CAM.z; CAM.y = wy - sy / CAM.z; clampCam();
}
window.addEventListener("resize", resize);

// ---------- rooms ----------
const ROOMS = {
  ceo:  { x: 330, y: 30,  w: 300, h: 160, door: 480, side: "bottom", cor: C1, label: "CEO SUITE · JARVIS", floor: "wood" },
  edit: { x: 30,  y: 240, w: 210, h: 170, door: 135, side: "top", cor: C1, label: "EDITING BAY", floor: "studio" },
  pub:  { x: 250, y: 240, w: 210, h: 170, door: 355, side: "top", cor: C1, label: "PUBLISHING OFFICE", floor: "wood" },
  jobs: { x: 500, y: 240, w: 210, h: 170, door: 605, side: "top", cor: C1, label: "JOBS & DOCS", floor: "wood2" },
  hf:   { x: 720, y: 240, w: 210, h: 170, door: 825, side: "top", cor: C1, label: "HIGGSFIELD · GPU FORGE", floor: "neon" },
  meet: { x: 30,  y: 455, w: 430, h: 155, door: 245, side: "top", cor: C2, label: "MEETING ROOM", floor: "wood" },
  void: { x: 500, y: 455, w: 430, h: 155, door: 715, side: "top", cor: C2, label: "BOB · SENTRY CORE  |  SECURITY OPS", floor: "void" },
  studio: { x: 250, y: 695, w: 460, h: 135, door: 480, side: "top", cor: C3, label: "MOTION & SCRIPT STUDIO", floor: "motion" },
  arab: { x: 720, y: 695, w: 210, h: 135, door: 825, side: "top", cor: C3, label: "ARABIC SERIES STUDIO", floor: "arab" },
};

// ---------- agents ----------
const AG = [
  { id: "jarvis",     name: "JARVIS", room: "ceo",  desk: [480, 120], color: "#d4a531", big: true },
  { id: "clipper",    name: "CLIP",   room: "edit", desk: [135, 345], color: "#ff7a59" },
  { id: "publisher",  name: "PUB",    room: "pub",  desk: [355, 345], color: "#e1306c" },
  { id: "jobs",       name: "JOBS",   room: "jobs", desk: [560, 345], color: "#4cc38a" },
  { id: "docs",       name: "DOCS",   room: "jobs", desk: [655, 345], color: "#6aa8ff" },
  { id: "higgsfield", name: "HIGGS",  room: "hf",   desk: [770, 372], color: "#b57bff" },
  { id: "gpu",        name: "FORGE",  room: "hf",   desk: [870, 372], color: "#76b900" },
  { id: "sentry",     name: "BOB",    room: "void", desk: [628, 566], color: "#ff3b3b", noDesk: true },
  { id: "warden",     name: "WARD",   room: "void", desk: [860, 578], color: "#4cc3ff" },
  { id: "architect",  name: "ARCH",   room: "studio", desk: [395, 800], color: "#ffb020" },
  { id: "motion",     name: "MOTION", room: "studio", desk: [595, 800], color: "#3fe0d0" },
  { id: "arabic",     name: "SERIES", room: "arab",   desk: [790, 800], color: "#e8b04b" },
];
const AR = {   // Arabic cards in the activity drawer: icon, name, default role
  jarvis: ["👑", "جارفيس (العقل المركزي)", "يدير العمليات والذكاء الاصطناعي ويمرر المهام الثقيلة للـ GPU"],
  clipper: ["🎬", "المونتير (Clipper)", "يجهّز ريلز GTA 9:16"],
  publisher: ["📤", "الناشر (Publisher)", "بانتظار موعد الذروة القادم"],
  jobs: ["💼", "صياد الوظائف", "يدوّر على شغل طبخ بشتوتغارت"],
  docs: ["📄", "المستندات", "Anschreiben و Lebenslauf"],
  higgsfield: ["🎥", "الاستوديو (MPT)", "يصنع فيديوهات محلياً ومجاناً"],
  sentry: ["🌑", "بوب (Bob)", "فاحص الاستقرار ومصلح الأخطاء الذاتي (Auto-fixer / Debugger)"],
  warden: ["🗄️", "أمين الأرشيف (Data Vault)", "يحفظ الذاكرة والسجلات يومياً + يفحص سلامة الملفات"],
  architect: ["📐", "المهندس النصي (Script Architect)", "hook أول 3 ثواني + هيكل القصة (Qwen محلي)"],
  motion: ["🎞️", "مخرج الموشن (Motion Director)", "نص متحرك، إيقاع القص، شريط التقدم"],
  gpu: ["⚙️", "FORGE (Heavy Render / AI Video Specialist)", "طابور الريندر الثقيل عالـ RTX 4070 + مونتاج لقطات Higgsfield"],
  arabic: ["🎭", "استوديو المسلسلات العربية", "أجزاء درامية بصوت عربي (Higgsfield عبر المتصفح + RTX 4070) · بإشراف مريم"],
};
const LABEL = { jarvis: "Jarvis", clipper: "Clipper", publisher: "Publisher", jobs: "Job hunter", docs: "Docs", higgsfield: "Higgsfield", sentry: "Bob", security: "Security", warden: "Vault Logger", architect: "Script Architect", motion: "Motion Director", arabic: "Arabic Series", gpu: "FORGE" };
const CEO_SPOTS = [[420, 172], [540, 172], [380, 160], [580, 160], [460, 178], [500, 178]];
const SEATS = [[110, 522], [170, 522], [230, 522], [290, 522], [350, 522], [110, 600], [170, 600], [230, 600], [290, 600], [350, 600]];
const HEAD_SEAT = [425, 566];

const bots = {};
AG.forEach(a => {
  bots[a.id] = Object.assign({}, a, {
    x: a.desk[0], y: a.desk[1], path: [], mode: "desk", where: a.room, ev: { state: "idle", status: "", ts: 0 },
    since: performance.now(), bubble: "", bubbleUntil: 0, onArrive: null, wait: 0, walkT: 0, seat: null,
  });
});
const today = {};
const recent = [], errors = [];

// ---------- helpers ----------
const R = (x, y, w, h, c) => { ctx.fillStyle = c; ctx.fillRect(Math.round(x), Math.round(y), w, h); };
function rnd(seed) { let s = seed; return () => (s = (s * 9301 + 49297) % 233280) / 233280; }
function now() { return performance.now(); }
function fresh(ev) { return ev.ts && (Date.now() / 1000 - ev.ts) < 90; }

// ---------- static background ----------
const bg = document.createElement("canvas"); bg.width = W; bg.height = H;
function drawBackground() {
  const b = bg.getContext("2d"), r = rnd(7);
  const F = (x, y, w, h, c) => { b.fillStyle = c; b.fillRect(x, y, w, h); };
  F(0, 0, W, H, "#3d7a3a");                                       // grass
  for (let i = 0; i < 900; i++) F(r() * W | 0, r() * H | 0, 3, 3, r() > .5 ? "#468a41" : "#356d33");
  F(40, 40, 70, 40, "#2f6fb3"); F(46, 44, 58, 32, "#3c86d1"); F(52, 50, 20, 4, "#8fc3f2");   // pond
  [[860, 60], [250, 70], [700, 120], [900, 150], [60, 160], [180, 120]].forEach(([x, y]) => {   // trees
    F(x - 3, y + 6, 6, 12, "#5a3a22"); F(x - 15, y - 12, 30, 20, "#24572a"); F(x - 11, y - 18, 22, 10, "#2f6e34"); F(x - 7, y - 14, 6, 4, "#3f8a44");
  });
  for (let i = 0; i < 9; i++) { F(120 + i * 18, 168 - i * 4, 12, 7, "#9a9ea8"); F(121 + i * 18, 169 - i * 4, 10, 2, "#b6bac4"); }  // stone path to the lawn
  for (let i = 0; i < 6; i++) { F(640 + i * 18, 182 - (i % 2) * 3, 12, 7, "#9a9ea8"); F(641 + i * 18, 183 - (i % 2) * 3, 10, 2, "#b6bac4"); }  // path to the car
  // top-left street (SCOUT's path) joining the corridor
  F(20, 176, 298, 19, "#7d808a");
  for (let x = 20; x < 318; x += 12) F(x, 176, 1, 19, "#6c6f78");
  F(20, 176, 298, 2, "#9a9da6"); F(20, 185, 298, 1, "#6c6f78");
  F(30, 160, 3, 16, "#3a3f4a"); F(27, 156, 9, 5, "#ffe8a3");                      // street lamp
  // building slab + corridors
  F(20, 195, 920, 645, "#1d2230");
  [[C1 - 20, 40], [C2 - 17, 34], [C3 - 17, 34]].forEach(([y, h]) => {
    F(20, y, 920, h, "#2a3042");
    for (let x = 20; x < 940; x += 24) F(x, y, 1, h, "#252a3a");
    F(20, y, 920, 2, "#363d52"); F(20, y + h - 2, 920, 2, "#171b26");
  });
  F(VX - 18, C1, 36, C3 - C1, "#2a3042");
  // gold path
  b.fillStyle = "#d4a531";
  for (let x = 30; x < 930; x += 14) b.fillRect(x, C1 - 1, 8, 3), b.fillRect(x, C2 - 1, 8, 3), b.fillRect(x, C3 - 1, 8, 3);
  for (let y = 190; y < C3; y += 14) b.fillRect(VX - 1, y, 3, 8);
  // rooms
  Object.entries(ROOMS).forEach(([k, rm]) => room(b, k, rm, r));
  // CEO extras: skyline window + wall screen + carpet
  const c = ROOMS.ceo;
  F(c.x + 20, c.y + 2, 120, 22, "#0d1630");
  const rr = rnd(3);
  for (let i = 0; i < 12; i++) { const h = 6 + rr() * 14 | 0; F(c.x + 22 + i * 10, c.y + 24 - h, 8, h, "#1f2c52"); if (rr() > .4) F(c.x + 24 + i * 10, c.y + 26 - h, 2, 2, "#ffd76a"); }
  F(c.x + 46, c.y + 50, 208, 96, "#1d2a55"); F(c.x + 50, c.y + 54, 200, 88, "#22336a");          // carpet
  plant(b, c.x + 14, c.y + 40); plant(b, c.x + c.w - 22, c.y + 40);          // minimal: two plants in the CEO suite only
  F(c.x + 16, c.y + 60, 10, 50, "#5a3a22"); for (let i = 0; i < 5; i++) F(c.x + 18, c.y + 63 + i * 9, 6, 5, ["#c0392b", "#2980b9", "#27ae60", "#f39c12", "#8e44ad"][i]);
  // meeting table
  const m = ROOMS.meet;
  
  F(m.x + 300, m.y + 18, 90, 24, "#e9edf3"); F(m.x + 304, m.y + 22, 82, 16, "#fff");          // whiteboard
  b.fillStyle = "#c0392b"; b.fillRect(m.x + 310, m.y + 26, 30, 2); b.fillStyle = "#2980b9"; b.fillRect(m.x + 310, m.y + 31, 50, 2);
  // editing bay: big screens
  const e = ROOMS.edit;
  F(e.x + 20, e.y + 18, 70, 34, "#11131a"); F(e.x + 24, e.y + 22, 62, 26, "#1e3b5a"); F(e.x + 110, e.y + 18, 18, 34, "#11131a"); F(e.x + 113, e.y + 22, 12, 26, "#5a1e1e");
  F(e.x + 150, e.y + 130, 44, 20, "#3a2f5a");
  // publishing: platform tiles
  const p = ROOMS.pub;
  [["IG", "#e1306c"], ["TT", "#111"], ["YT", "#c4302b"], ["TG", "#2aa1da"]].forEach(([t, col], i) => {
    F(p.x + 20 + i * 34, p.y + 20, 28, 18, col); b.fillStyle = "#fff"; b.font = "bold 10px monospace"; b.fillText(t, p.x + 27 + i * 34, p.y + 33);
  });
  // jobs: filing cabinets + pinboard
  const j = ROOMS.jobs;
  F(j.x + 14, j.y + 20, 16, 40, "#6b7280"); F(j.x + 32, j.y + 20, 16, 40, "#6b7280"); for (let i = 0; i < 3; i++) F(j.x + 14, j.y + 32 + i * 12, 34, 1, "#4b5260");
  F(j.x + 120, j.y + 18, 70, 30, "#a0794f"); [[6, 4], [26, 8], [48, 3], [14, 16]].forEach(([x, y]) => F(j.x + 120 + x, j.y + 18 + y, 12, 9, "#fff7c2"));
  // higgsfield: camera rig + neon
  const hf = ROOMS.hf;
  F(hf.x + 20, hf.y + 20, 170, 3, "#b57bff");                                                 // neon strip (GPU screen is drawn live)
  F(hf.x + 186, hf.y + 60, 20, 30, "#15181f"); for (let i = 0; i < 4; i++) F(hf.x + 188, hf.y + 64 + i * 6, 16, 2, "#76b900");   // server rack
  // the void: stairs + lock
  const v = ROOMS.void;
  for (let i = 0; i < 5; i++) F(v.x + 14 + i * 6, v.y + 30 + i * 8, 40 - i * 6, 6, "#121218");
  // motion & script studio: storyboard wall (architect) + timeline screen (motion director)
  const s = ROOMS.studio;
  F(s.x + 16, s.y + 14, 150, 40, "#e9edf3");
  ["#ffb020", "#ff7a59", "#6aa8ff", "#b57bff"].forEach((col, i) => { F(s.x + 22 + i * 36, s.y + 19, 30, 22, "#fff"); F(s.x + 24 + i * 36, s.y + 21, 26, 12, col); F(s.x + 24 + i * 36, s.y + 35, 18, 2, "#8a93a6"); });
  b.fillStyle = "#11141c"; b.font = "bold 8px monospace"; b.fillText("HOOK  0-3s", s.x + 22, s.y + 51);
  F(s.x + 290, s.y + 14, 150, 40, "#11131a"); F(s.x + 294, s.y + 18, 142, 32, "#0e2a33");
  [[0, 40, "#3fe0d0"], [44, 30, "#ffb020"], [78, 50, "#e1306c"], [0, 60, "#6aa8ff"], [64, 70, "#3fe0d0"]].forEach(([x, w, col], i) => F(s.x + 298 + x, s.y + 22 + (i > 2 ? 12 : 0), w, 8, col));
  F(s.x + 350, s.y + 18, 2, 32, "#ff3b3b");                                                   // playhead
  F(s.x + 200, s.y + 96, 60, 26, "#2b2140"); F(s.x + 204, s.y + 100, 52, 18, "#3a2e55");         // couch
  // arabic series studio: arched windows, lanterns, carpet, clapperboard (status screen is drawn live)
  const ar = ROOMS.arab;
  [0, 1].forEach(i => { const x = ar.x + 14 + i * 34;
    F(x, ar.y + 22, 24, 30, "#1a2440"); F(x + 4, ar.y + 16, 16, 6, "#1a2440"); F(x + 8, ar.y + 13, 8, 3, "#1a2440");
    F(x + 11, ar.y + 22, 2, 30, "#c9a050"); F(x, ar.y + 36, 24, 2, "#c9a050"); });
  F(ar.x + 30, ar.y + 92, 80, 34, "#7a1f2a"); F(ar.x + 34, ar.y + 96, 72, 26, "#a2303c");
  for (let i = 0; i < 4; i++) F(ar.x + 40 + i * 17, ar.y + 104, 8, 8, "#e8b04b");
  F(ar.x + 186, ar.y + 100, 16, 12, "#111"); for (let i = 0; i < 4; i++) F(ar.x + 186 + i * 4, ar.y + 96, 2, 4, i % 2 ? "#fff" : "#111");
}
function plant(b, x, y) {
  b.fillStyle = "#7a4a2a"; b.fillRect(x, y + 10, 10, 8);
  b.fillStyle = "#2f7d3a"; b.fillRect(x - 2, y, 14, 11); b.fillStyle = "#3fa04c"; b.fillRect(x + 1, y + 2, 5, 4);
}
function room(b, key, rm, r) {
  const F = (x, y, w, h, c) => { b.fillStyle = c; b.fillRect(x, y, w, h); };
  const floors = {
    wood: ["#9a6a3c", "#8a5d33"], wood2: ["#a37444", "#8e6337"], studio: ["#262a38", "#20232f"],
    neon: ["#241a38", "#1d152e"], void: ["#050507", "#08080b"], motion: ["#1b2a3a", "#172433"], arab: ["#3a2418", "#311e14"],
  };
  const [f1, f2] = floors[rm.floor];
  F(rm.x, rm.y, rm.w, rm.h, f1);
  for (let y = rm.y; y < rm.y + rm.h; y += 8) {
    F(rm.x, y, rm.w, 1, f2);
    const off = ((y - rm.y) / 8) % 2 ? 0 : 24;
    if (rm.floor !== "void") for (let x = rm.x + off; x < rm.x + rm.w; x += 48) F(x, y, 1, 8, f2);
  }
  if (rm.floor === "void") {
    for (let i = 0; i < 40; i++) F(rm.x + r() * rm.w, rm.y + r() * rm.h, 1, 1, "#2a0d10");
    for (let x = rm.x; x < rm.x + rm.w; x += 16) F(x, rm.y, 1, rm.h, "#12121a");        // metal grid
    for (let y = rm.y; y < rm.y + rm.h; y += 16) F(rm.x, y, rm.w, 1, "#12121a");
  }
  const wall = rm.floor === "void" ? "#0e0e12" : "#3b4052", top = rm.floor === "void" ? "#18181f" : "#596079";
  F(rm.x - 6, rm.y - 6, rm.w + 12, 6, wall); F(rm.x - 6, rm.y - 12, rm.w + 12, 6, top);       // top wall (pseudo 3D)
  F(rm.x - 6, rm.y + rm.h, rm.w + 12, 6, wall);
  F(rm.x - 6, rm.y - 6, 6, rm.h + 12, wall); F(rm.x + rm.w, rm.y - 6, 6, rm.h + 12, wall);
  // door
  const dy = rm.side === "top" ? rm.y - 12 : rm.y + rm.h;
  const dh = rm.side === "top" ? 12 : 6;
  F(rm.door - 14, dy, 28, dh, rm.locked ? "#2a0d10" : f1);
  if (rm.locked) {                                                    // padlock
    F(rm.door - 5, dy - 12, 10, 8, "#c9a227"); F(rm.door - 3, dy - 16, 6, 5, "#000"); F(rm.door - 3, dy - 16, 1, 5, "#c9a227");
    F(rm.door + 2, dy - 16, 1, 5, "#c9a227"); F(rm.door - 3, dy - 17, 6, 1, "#c9a227"); F(rm.door - 1, dy - 9, 2, 3, "#000");
  }
  // label
  b.font = "bold 10px monospace";
  const tw = b.measureText(rm.label).width;
  const ly = rm.side === "top" ? rm.y - 26 : rm.y - 26;
  F(rm.x, ly, tw + 10, 13, rm.locked ? "#2a0d10" : "#11141c");
  b.fillStyle = rm.locked ? "#ff5a5a" : "#e9d9a6"; b.fillText(rm.label, rm.x + 5, ly + 10);
}

// ---------- sprites ----------
function bot(x, y, a, o) {
  // x,y = feet centre; 12 x 15 art pixels
  const ox = Math.round(x - 6 * P), oy = Math.round(y - 15 * P);
  const p = (ax, ay, w, h, c) => R(ox + ax * P, oy + ay * P, w * P, h * P, c);
  const t = now() / 1000;
  const blink = (t * 1000 + a.id.length * 700) % 3800 < 140;
  const glow = a.ev.state === "error" ? "#ff5a5a" : a.ev.state === "active" ? "#ffe066" : a.ev.state === "done" ? "#5dff9b" : a.color;
  const bob = o.walking ? (Math.floor(t * 8) % 2) : 0;
  p(5, 0 + bob, 2, 1, glow);                                // antenna light
  p(5.5, 1 + bob, 1, 1, "#4a505c");
  p(1, 2 + bob, 10, 6, "#2b2f36"); p(2, 3 + bob, 8, 4, "#dfe3ea");          // head
  p(3, 4 + bob, 6, 2, "#1b2330");
  if (!blink && !o.sleeping) { p(4, 4 + bob, 1, 1, a.id === "sentry" ? "#ff2a2a" : "#6ff3ff"); p(7, 4 + bob, 1, 1, a.id === "sentry" ? "#ff2a2a" : "#6ff3ff"); }
  else { p(4, 5 + bob, 1, .34, "#6ff3ff"); p(7, 5 + bob, 1, .34, "#6ff3ff"); }
  p(2, 8, 8, 5, "#2b2f36"); p(3, 8, 6, 4, a.id === "sentry" ? "#3a3f4a" : "#c9ced6"); p(5, 9, 2, 2, a.color);   // body
  const wx = (typeof WX !== "undefined" && a.id !== "sentry") ? WX.level : "";
  if (wx === "cool") {                                       // winter: jacket, scarf, beanie stripe
    p(2, 8, 8, 5, "#34507a"); p(3, 9, 6, 3, "#3f6296"); p(5, 9, 2, 2, a.color);
    p(2, 7.5, 8, 1.3, "#c0392b"); p(8, 8.5, 1.4, 3, "#c0392b");
  } else if (wx === "hot") {                                 // summer: light tank top
    p(3, 8, 6, 4, "#fff4c2"); p(4, 8, 4, 1, "#ffd35a"); p(5, 9.5, 2, 1.5, a.color);
  }
  const tap = o.typing ? Math.floor(t * (o.frantic ? 28 : 10)) % 2 : 0;    // frantic = whip typing
  p(1, 9 - tap, 1, 3, "#9aa1ab"); p(10, 9 - (o.typing ? 1 - tap : 0), 1, 3, "#9aa1ab");                // arms
  if (!o.sitting) {
    const st = o.walking ? Math.floor(t * 8) % 2 : 0;
    p(3, 13, 2, 2 - st * .67, "#555b64"); p(7, 13, 2, 2 - (1 - st) * .67 * (o.walking ? 1 : 0), "#555b64");
  }
  // name tag
  if (!o.noTag) nameTag(x, oy + bob * P, a);
  if (o.sleeping) { ctx.fillStyle = "#cfd6e6"; ctx.font = "bold 10px monospace"; const z = (t * 0.8) % 1; ctx.globalAlpha = 1 - z; ctx.fillText("z", x + 14 + z * 6, oy - 4 - z * 14); ctx.globalAlpha = 1; }
}

function nameTag(x, oy, a) {
  ctx.font = "bold 9px monospace";
  const tw = ctx.measureText(a.name).width;
  const lift = a.tagLift || 0;                               // bots with hair / hats wear the tag higher
  R(x - tw / 2 - 3, oy - 12 - lift, tw + 6, 11, "#11141c");
  if (a.tagRing) R(x - tw / 2 - 3, oy - 2 - lift, tw + 6, 1, a.tagRing);   // thin neon underline (cyber badge)
  ctx.fillStyle = a.color; ctx.fillText(a.name, x - tw / 2, oy - 3 - lift);
}

function desk(a) {
  const [x, y] = a.desk, w = a.big ? 92 : 64;
  const whip = waking() && a.mode === "desk";
  const st = whip && !["active", "waiting", "error"].includes(a.ev.state) ? "active" : a.ev.state;   // lamps forced on
  const flicker = whip && now() - WAKE.at < 900 && Math.floor(now() / 70) % 2;                         // lamp flicker as it wakes
  const lit = a.mode === "desk" && (st === "active" || st === "waiting") && !flicker;
  // monitor
  const mx = x - w / 2 + 4, my = y - 38;
  R(mx, my, 20, 15, "#1a1d24");
  let scr = "#0b0d12";
  if (lit) { scr = st === "waiting" ? "#24456e" : "#1f5d4a"; }
  R(mx + 2, my + 2, 16, 11, scr);
  if (lit) for (let i = 0; i < 3; i++) R(mx + 4, my + 4 + i * 3, 4 + ((now() / 120 + i * 3) % 10), 1, st === "waiting" ? "#9cc7ff" : "#7dffc2");
  R(mx + 8, my + 15, 4, 4, "#1a1d24");
  // lamp
  const lx = x + w / 2 - 12, ly = y - 34;
  const lampOn = flicker ? null : st === "active" ? "#ffd56a" : st === "done" ? "#5dff9b" : st === "error" ? "#ff5a5a" : st === "waiting" ? "#7fb4ff" : null;
  if (lampOn && (a.mode === "desk" || st === "error")) {
    const g = ctx.createRadialGradient(lx + 3, ly + 4, 2, lx + 3, ly + 10, 46);
    g.addColorStop(0, lampOn + "88"); g.addColorStop(1, lampOn + "00");
    ctx.save(); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = g; ctx.fillRect(lx - 44, ly - 40, 94, 100); ctx.restore();
  }
  R(lx, ly, 8, 4, lampOn || "#4b5260"); R(lx + 3, ly + 4, 2, 12, "#3a3f4a"); R(lx, ly + 15, 8, 2, "#3a3f4a");
  // desk
  R(x - w / 2, y - 20, w, 6, a.big ? "#7a4d2a" : "#b07d48");
  R(x - w / 2, y - 14, w, 16, a.big ? "#5c3820" : "#8a5d33");
  R(x - w / 2 + 3, y - 10, w - 6, 1, a.big ? "#4a2c18" : "#6e4826");
  if (a.big) { R(x - 18, y - 6, 36, 4, "#d4a531"); }
}

function chair(a) { const [x, y] = a.desk; R(x - 13, y - 50, 26, 30, "#2a2f3c"); R(x - 11, y - 48, 22, 26, "#3a4152"); }

function table() {
  const m = ROOMS.meet;
  R(m.x + 70, m.y + 72, 300, 34, "#6b4426"); R(m.x + 70, m.y + 104, 300, 8, "#4a2c18");
  R(m.x + 76, m.y + 76, 288, 26, "#7c5230");
  for (let i = 0; i < 5; i++) R(m.x + 100 + i * 60, m.y + 84, 14, 10, "#f3f4f7");
}

function bubble(x, y, text, color, wide) {
  ctx.font = "11px ui-monospace, Consolas, monospace";
  const words = String(text), max = wide ? 240 : 170, maxLines = wide ? 3 : 2, cut = wide ? 44 : 30;
  let lines = [], cur = "";
  for (const wd of words.split(" ")) {
    const t = cur ? cur + " " + wd : wd;
    if (ctx.measureText(t).width > max && cur) { lines.push(cur); cur = wd; } else cur = t;
    if (lines.length === maxLines) break;
  }
  if (lines.length < maxLines && cur) lines.push(cur);
  lines = lines.slice(0, maxLines).map(l => l.length > cut ? l.slice(0, cut - 1) + "…" : l);
  const w = Math.max(...lines.map(l => ctx.measureText(l).width)) + 12, h = lines.length * 13 + 8;
  const bx = Math.max(4, Math.min(W - w - 4, x - w / 2)), by = y - h - 8;
  R(bx - 1, by - 1, w + 2, h + 2, color || "#11141c"); R(bx, by, w, h, "#fbfbf7");
  R(x - 3, by + h, 6, 3, "#fbfbf7"); R(x - 1, by + h + 3, 2, 3, "#fbfbf7");
  ctx.fillStyle = "#14161c";
  lines.forEach((l, i) => {                                   // Arabic lines: RTL so "!" and "..." land on the right end
    const ar = /[؀-ۿ]/.test(l);
    ctx.direction = ar ? "rtl" : "ltr"; ctx.textAlign = ar ? "right" : "left";
    ctx.fillText(l, ar ? bx + w - 6 : bx + 6, by + 15 + i * 13);
  });
  ctx.direction = "ltr"; ctx.textAlign = "left";
}

// ---------- behaviour ----------
function doorIn(rm) { return rm.side === "bottom" ? [rm.door, rm.y + rm.h - 16] : [rm.door, rm.y + 24]; }
function routeTo(b, roomKey, pt) {
  const from = ROOMS[b.where], to = ROOMS[roomKey];
  if (b.where === roomKey) return [pt];
  const pts = [doorIn(from), [from.door, from.cor]];
  if (from.cor !== to.cor) pts.push([VX, from.cor], [VX, to.cor]);
  pts.push([to.door, to.cor], doorIn(to), pt);
  b.where = roomKey;
  return pts;
}
function go(b, roomKey, pt, mode, onArrive) { b.path = routeTo(b, roomKey, pt); b.mode = mode; b.onArrive = onArrive || null; }
function backToDesk(b) { b.seat = null; go(b, b.room, b.desk.slice(), "walking", () => { b.mode = "desk"; }); }

let spotI = 0;
function onEvent(ev) {
  if (ev.action === "whip_alert") { whip(ev.message, false); return; }
  if (ev.agent === "security" && ev.action === "hold") { HOLD.until = ((ev.ts || 0) + (ev.minutes || 15) * 60) * 1000; HOLD.why = ev.status; return; }
  if (ev.state === "error" && ev.agent !== "sentry" && fresh(ev)) {      // The Void wakes up in the dark
    VOID.busy = now() + 8000;
    if (bots.sentry.mode === "roam" || bots.sentry.mode === "walking") bobHome(bots.sentry);
    say(bots.sentry, "Analyzing failure root cause...", 2600);
    setTimeout(() => say(bots.sentry, "جارٍ تفكيك الخطأ وتحليله...", 3200), 2700);
  }
  if (ev.agent === "sentry") {                                            // never leaves the locked vault
    bots.sentry.ev = ev; bots.sentry.since = now();
    if (ev.state === "active") VOID.busy = now() + 6000;
    if (ev.state === "done" && fresh(ev)) say(bots.sentry, "🔧 " + ev.status, 7000);
    return;
  }
  const b = bots[ev.agent];
  if (!b) return;
  b.ev = ev; b.since = now();
  if (MEET.on) {                                            // in the meeting: talk, but nobody leaves the table
    if (fresh(ev) && ev.status) say(b, (ev.state === "error" ? "⚠ " : ev.state === "done" ? "✅ " : "") + ev.status, 3500);
    if (ev.state === "done" && fresh(ev)) today[ev.agent] = (today[ev.agent] || 0) + 1;
    return;
  }
  if (ev.state === "done" && fresh(ev)) {
    today[ev.agent] = (today[ev.agent] || 0) + 1;
    if (b.id === "jarvis") { say(b, "✅ " + (ev.status || "Done"), 5000); return; }
    const spot = CEO_SPOTS[spotI++ % CEO_SPOTS.length];
    say(b, "📦 " + (ev.artifact || ev.status || "Done"), 999999);
    go(b, "ceo", spot, "walking", () => {
      b.mode = "deliver"; b.wait = now() + 3500;
      say(bots.jarvis, "👍 " + LABEL[b.id] + ": " + (ev.status || "received"), 4000);
    });
  } else if (ev.state === "error" && fresh(ev)) {
    const seat = SEATS[(AG.findIndex(a => a.id === b.id) * 3) % SEATS.length];
    say(b, "⚠ " + (ev.status || "failed"), 999999);
    if (b.id === "sentry") return;
    go(b, "meet", seat.slice(), "walking", () => { b.mode = "postmortem"; b.wait = now() + 12000; });
  } else {
    b.bubble = "";
    if (b.mode !== "desk" && b.mode !== "meeting") backToDesk(b);
  }
}
function say(b, text, ms) { b.bubble = text; b.bubbleUntil = now() + ms; }

const MEET = { on: false, until: 0 };
function bellSound() {
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)();
    if (actx.state === "suspended") actx.resume();
    const a = actx, t0 = a.currentTime;
    for (let i = 0; i < 3; i++) [[880, 0], [660, 0.18]].forEach(([f, at]) => {
      const o = a.createOscillator(), g = a.createGain(); o.type = "triangle"; o.frequency.value = f;
      const s0 = t0 + i * 0.45 + at;
      g.gain.setValueAtTime(0.0001, s0); g.gain.linearRampToValueAtTime(0.22, s0 + 0.01); g.gain.exponentialRampToValueAtTime(0.001, s0 + 0.35);
      o.connect(g).connect(a.destination); o.start(s0); o.stop(s0 + 0.4);
    });
  } catch (e) { }
}
function meeting() {
  if (MEET.on) return dismissMeeting();
  MEET.on = true; MEET.until = now() + 180000;
  el("meetBar").classList.add("show"); el("meet").classList.add("on");
  bellSound();
  CAM.tx = viewFor(ROOMS.meet.x, ROOMS.meet.y - 30, ROOMS.meet.w, ROOMS.meet.h + 40, 10);
  let i = 0;
  AG.forEach(a => {
    const b = bots[a.id];
    const seat = (a.id === "jarvis" ? HEAD_SEAT : SEATS[i++ % SEATS.length]).slice();
    b.bubble = "";
    if (a.id === "sentry") {
      b.mode = "walking"; b.path = findPath(b.x, b.y, seat[0], seat[1]);
      b.onArrive = () => { b.mode = "meeting"; b.wait = Infinity; b.where = "meet"; say(b, "👀 ...", 2000); };
    } else go(b, "meet", seat, "walking", () => { b.mode = "meeting"; b.wait = Infinity; });
  });
  const m = MISSION || {};
  const pts = [
    "📌 1) الطابور: " + (m.queue || 0) + " فيديو · الموعد الجاي " + (m.next_slot_label || "--"),
    "📊 2) اليوم: " + (m.today_rendered || 0) + " كليب، " + (m.today_posted || 0) + " منشور، " + errors.length + " مشكلة",
    (m.queue || (m.current ? 1 : 0)) ? "🎯 3) المهمة: كمّلوا الرندر وجهّزوا الموعد الجاي" : "🎯 3) المهمة: اختاروا ترندات من الرادار وعبّوا الطابور",
  ];
  pts.forEach((p, k) => setTimeout(() => { if (MEET.on) say(bots.jarvis, p, 4800); }, 6000 + k * 5200));
  setTimeout(() => { if (MEET.on) say(bots.sentry, "🌑 وأنا عيني عليكن كلكن...", 3500); }, 22000);
}
function dismissMeeting() {
  MEET.on = false;
  el("meetBar").classList.remove("show"); el("meet").classList.remove("on");
  AG.forEach(a => {
    const b = bots[a.id];
    if (b.mode !== "meeting" && !(b.mode === "walking" && b.where === "meet")) return;
    b.bubble = "";
    if (a.id === "sentry") bobHome(b); else backToDesk(b);
  });
  say(bots.jarvis, "يلا كل واحد عشغله! 💪", 3000);
  fitView(false);
}

const ROAM_SPOTS = [[200, C1 + 4], [620, C1 + 4], [880, C1 + 4], [480, 330], [300, C2 + 4], [700, C2 + 4],
                    [135, 300], [355, 300], [605, 300], [825, 300], [245, 500], [480, 172], [300, C3 + 4], [700, C3 + 4], [480, 760]];
function bobHome(b) {
  b.mode = "walking"; b.path = findPath(b.x, b.y, b.desk[0], b.desk[1]);
  b.onArrive = () => { b.mode = "desk"; b.where = "void"; b.nextRoam = now() + 20000 + Math.random() * 25000; };
  if (!b.path.length) { const f = b.onArrive; b.onArrive = null; f(); }
}
function stepBob() {                                         // Bob walks out of his chamber when nothing is broken
  const b = bots.sentry, t = now();
  if (b.mode === "meeting" || (b.mode === "walking" && b.path.length)) return;
  const busyB = t < VOID.busy || b.ev.state === "active";
  if (busyB) { if (b.mode === "roam") bobHome(b); return; }
  if (b.mode === "desk" && !b.path.length && t > (b.nextRoam || 8000)) {
    const [tx, ty] = ROAM_SPOTS[Math.floor(Math.random() * ROAM_SPOTS.length)];
    b.mode = "roam"; b.where = "corridor"; b.path = findPath(b.x, b.y, tx, ty); b.linger = 0;
    b.onArrive = () => { b.linger = now() + 5000 + Math.random() * 5000; if (Math.random() < .5) say(b, ["👀 مين نايم هون؟", "🌑 بوب عم يتمشى...", "سمعت صوت باغ...", "كل شي تمام؟ 🙂"][Math.floor(Math.random() * 4)], 2600); };
    if (!b.path.length) { b.mode = "desk"; b.nextRoam = t + 15000; }
  } else if (b.mode === "roam" && !b.path.length && b.linger && t > b.linger) bobHome(b);
}

// ---------- living world: day / sunset / night cycle, swaying trees, butterfly ----------
function dayPhase() {                         // local clock: 0 = day, 1 = sunset, 2 = night
  const h = new Date().getHours() + new Date().getMinutes() / 60;
  return h >= 7 && h < 17.5 ? 0 : h >= 17.5 && h < 19.5 ? 1 : 2;
}
const TREES = [[860, 60], [250, 70], [700, 120], [900, 150], [60, 160], [180, 120]];
function drawSway() {
  const t = now() / 1000;
  for (const [x, y] of TREES) {
    const s = Math.round(Math.sin(t * 1.3 + x) * 1.5);
    R(x - 12 + s, y - 17, 8, 4, "#3f8a44"); R(x + 2 + s, y - 13, 6, 3, "#357a3a");
    ctx.fillStyle = "rgba(0,0,0,0.18)"; ctx.beginPath(); ctx.ellipse(x + 3, y + 19, 16, 4, 0, 0, Math.PI * 2); ctx.fill();   // soft shadow
  }
}
function drawSky() {
  const ph = dayPhase(), t = now();
  if (ph === 1) { ctx.fillStyle = "rgba(255,120,40,0.13)"; ctx.fillRect(-2000, -2000, W + 4000, H + 4000); }
  if (ph === 2) {
    ctx.fillStyle = "rgba(8,14,46,0.34)"; ctx.fillRect(-2000, -2000, W + 4000, H + 4000);
    for (const [k, rm] of Object.entries(ROOMS)) {           // neon glow from the offices at night
      const c = k === "void" ? "255,40,60" : k === "studio" ? "60,230,210" : k === "hf" ? "190,80,255" : "255,200,90";
      const g = ctx.createRadialGradient(rm.x + rm.w / 2, rm.y + rm.h / 2, 10, rm.x + rm.w / 2, rm.y + rm.h / 2, rm.w * 0.7);
      g.addColorStop(0, "rgba(" + c + "," + (0.10 + 0.03 * Math.sin(t / 700 + rm.x)) + ")"); g.addColorStop(1, "rgba(" + c + ",0)");
      ctx.fillStyle = g; ctx.fillRect(rm.x - rm.w * 0.2, rm.y - rm.h * 0.4, rm.w * 1.4, rm.h * 1.8);
    }
  }
}
const FLY = { x: 220, y: 110 };
function stepFly() {
  const t = now() / 1000;
  FLY.x = 210 + Math.sin(t * 0.37) * 80 + Math.sin(t * 2.1) * 6;
  FLY.y = 125 + Math.sin(t * 0.53) * 30 + Math.cos(t * 2.7) * 5;
}
function drawFly() {
  const w = (now() / 120 | 0) % 2;
  R(FLY.x - 3, FLY.y - (w ? 2 : 1), 3, w ? 3 : 2, "#ff7ad9"); R(FLY.x + 1, FLY.y - (w ? 2 : 1), 3, w ? 3 : 2, "#ffd36a"); R(FLY.x, FLY.y - 1, 1, 3, "#222");
}

// ---------- YAMEN: the boss on the floor: supervises every bot's health, hands out tasks (and still cooks) ----------
const KITCHEN = { x: ROOMS.meet.x + 14, y: ROOMS.meet.y + 14 };              // counter top-left of the meeting room
const YAMEN = { id: "yamen", name: "YAMEN", color: "#ff9f43", x: ROOMS.meet.x + 40, y: ROOMS.meet.y + 86,
                ev: { state: "idle", status: "" }, bubble: "", bubbleUntil: 0, emo: "", emoUntil: 0, nextCheck: 0, cooking: 0 };
const MENU = ["☕ قهوة سادة", "🍜 رامن نيون", "🥙 شاورما سايبر", "🍕 بيتزا بالبيكسل", "🧋 بوبا تي", "🍳 عجة بالجبنة", "🍪 كوكيز RGB"];
const BREAK_TALK = [
  ["يامن، في قهوة؟ ☕", "أكيد، سادة متل الكود النضيف 😎"],
  ["جوعان، الرندر طوّل 😩", "خود رامن، بيمشي أسرع من MPT 🍜"],
  ["شو الطبخة اليوم؟", "شاورما سايبر، الصوص بالنيون 🥙"],
  ["تعبت من الـ bugs", "كول كوكيز، وبعدين ارجع اعمل git commit 🍪"],
  ["بدي شي حلو", "بوبا تي، بس لا تكبها عالكيبورد 🧋"],
];
function stepYamen() {
  const t = now();
  if (t < YAMEN.nextCheck) return;
  YAMEN.nextCheck = t + 18000 + Math.random() * 12000;
  const err = AG.find(a => bots[a.id].ev.state === "error");
  const busy = AG.filter(a => bots[a.id].ev.state === "active").length;
  let line;
  if (err) line = "🩺 " + (LABEL[err.id] || err.id) + " عنده error، عم شيّك عليه";
  else if (WX.level === "hot") line = "🩺 CPU " + WX.cpu + "% تعبان، خففوا الرندر شوي";
  else if (busy >= 3) line = "🩺 " + busy + " شغّالين سوا، بعتلكن قهوة ☕";
  else if (Math.random() < .35) line = ["📋 يا جارفيس، وزّع الرندر الجاي عالـ GPU", "📋 بوب، فحص سريع للسيستم لو سمحت",
                                         "📋 مريم، شيكي على الثيم واستوديو المسلسلات", "📋 أمين الأرشيف، احفظ سجلات اليوم"][Math.floor(Math.random() * 4)];
  else if (Math.random() < .5) line = "🍳 عم حضّر " + MENU[Math.floor(Math.random() * MENU.length)];
  else line = "✅ فحصت السيستم، الكل تمام";
  say(YAMEN, line, 3800);
  YAMEN.emo = line.startsWith("🩺") ? "🩺" : line.startsWith("🍳") ? "🍳" : line.startsWith("📋") ? "📋" : "✅"; YAMEN.emoUntil = t + 2600;
  YAMEN.cooking = t + 6000;
}
function drawKitchen() {
  const k = KITCHEN, t = now();
  R(k.x, k.y + 20, 70, 26, "#3a3f4a"); R(k.x, k.y + 18, 70, 4, "#9aa1ab");               // counter
  R(k.x + 4, k.y + 4, 14, 16, "#1b1e26"); R(k.x + 7, k.y + 8, 8, 6, "#d84a2a");         // coffee machine
  R(k.x + 9, k.y + 22, 4, 4, "#f3e9dc");                                                   // cup
  R(k.x + 26, k.y + 12, 18, 8, "#55606e"); R(k.x + 28, k.y + 14, 4, 4, (t / 400 | 0) % 2 ? "#ff5a2a" : "#ffb020");   // stove
  R(k.x + 50, k.y + 6, 16, 14, "#e9edf3"); R(k.x + 52, k.y + 8, 12, 4, "#cfd6e6");      // fridge
  [["#f3f4f7", "#ff9f43"], ["#f3f4f7", "#5dff9b"], ["#f3f4f7", "#ff5a7a"]].forEach(([p, f], i) => {   // plates with food
    R(k.x + 20 + i * 12, k.y + 21, 9, 3, p); R(k.x + 22 + i * 12, k.y + 20, 5, 2, f);
  });
  for (let i = 0; i < 3; i++) {                                                            // steam from the coffee machine
    const s = ((t / 1400) + i / 3) % 1;
    ctx.globalAlpha = 0.45 * (1 - s); R(k.x + 9 + Math.sin(t / 300 + i) * 2, k.y + 2 - s * 16, 3, 3, "#dfe6f0");
  }
  if (t < YAMEN.cooking) {                                                                 // pot steam while cooking
    const s = (t / 900) % 1; ctx.globalAlpha = 0.5 * (1 - s); R(k.x + 34, k.y + 8 - s * 14, 4, 4, "#f0f3f7");
  }
  ctx.globalAlpha = 1;
  const a = { x: ROOMS.meet.x + 170, y: ROOMS.meet.y + 12 };                               // cyberpunk wall art
  R(a.x, a.y, 64, 30, "#0b0e18"); R(a.x + 2, a.y + 2, 60, 26, "#140a2a");
  ["#ff2fb3", "#3fe0d0", "#ffb020"].forEach((c, i) => R(a.x + 6 + i * 4, a.y + 22 - i * 6, 52 - i * 8, 2, c));
  R(a.x + 40, a.y + 6, 10, 10, "#ff2fb3"); R(a.x + 42, a.y + 8, 6, 6, "#140a2a");
}
function drawYamen() {
  const t = now(), y = YAMEN.y;
  bot(YAMEN.x, y, YAMEN, { walking: false, sitting: false, typing: t < YAMEN.cooking, frantic: false, sleeping: false });
  const ox = Math.round(YAMEN.x - 6 * P), oy = Math.round(y - 15 * P);
  R(ox + 2 * P, oy - 3 * P, 8 * P, 2 * P, "#ffffff"); R(ox + 3 * P, oy - 5 * P, 6 * P, 2 * P, "#ffffff");   // chef hat
  R(ox + 3 * P, oy + 8 * P, 6 * P, 4 * P, "#f3f4f7"); R(ox + 3 * P, oy + 8 * P, 6 * P, 1, "#ff9f43");     // apron
  ctx.font = "bold 9px monospace"; const tw = ctx.measureText("YAMEN").width;                          // name tag above the hat
  R(YAMEN.x - tw / 2 - 3, oy - 28, tw + 6, 11, "#11141c"); ctx.fillStyle = YAMEN.color; ctx.fillText("YAMEN", YAMEN.x - tw / 2, oy - 19);
  drawEmo(YAMEN, null, y);
}
function goForBreak(b) {
  const spot = [KITCHEN.x + 40 + Math.random() * 40, KITCHEN.y + 112 + Math.random() * 8];   // in front of the counter, below the table
  go(b, "meet", spot, "visit", () => {
    b.mode = "visiting"; b.linger = now() + 8000 + Math.random() * 5000; b.where = "meet";
    const [q, r] = BREAK_TALK[Math.floor(Math.random() * BREAK_TALK.length)];
    say(b, q, 3000);
    setTimeout(() => { say(YAMEN, r, 3400); YAMEN.cooking = now() + 5000; b.emo = r.match(/\p{Extended_Pictographic}/u)?.[0] || "☕"; b.emoUntil = now() + 4000; }, 1500);
  });
}

// ---------- MARYAM: Yamen's right hand, always close to him in the meeting room ----------
const MARYAM = { id: "maryam", name: "MARYAM", color: "#ff5fd2", tagLift: 18, tagRing: "#3fe0ff", x: YAMEN.x + 40, y: YAMEN.y + 54, tx: YAMEN.x + 40, ty: YAMEN.y + 54,
                 ev: { state: "idle", status: "" }, bubble: "", bubbleUntil: 0, emo: "", emoUntil: 0, wait: 0, nextTalk: 0, dir: 1 };
const MARYAM_SPOTS = [[0, 50], [40, 54], [90, 50], [-24, 46], [130, 52], [60, 56]];   // around Yamen: below him and the table (the table sits to his right)
const MARYAM_TALK = [
  ["يامن، شو المهمة الجاية؟ 📋", "شيكي عالرندر، وخبريني أول ما يخلص 🎬"],
  ["رايحة عالاستوديو العربي، بدك شي؟", "إيه، قوليلهن الـ hook لازم يكون أقوى 💥"],
  ["خلصت تقرير الصبح ✅", "برافو مريم، إنتِ إيدي اليمين 🤝"],
  ["القهوة جاهزة؟ ☕", "خديلك فنجان، وقعدي ارتاحي شوي 😄"],
  ["في ريل ناطر كبستك 📤", "بشوفه هلأ، ما ننشر شي بلا ما شوفه 👀"],
  ["الـ CPU سخن شوي 🌡️", "خففي الرندر، وخلي بوب يراقب 🛡️"],
  ["لوين رايح؟", "عالمطبخ، بدي حضّر شي طيب 🍳"],
  ["كتبت فكرة مسلسل جديد ✍️", "احكيلي ياها بس يخلص الجزء الحالي 🎭"],
];
// Maryam = design lead: every few minutes she does a "design pass" and matches the UI accent to the time of day
// Maryam's 6 curated studio themes: each retints the whole HQ (accent + canvas filter + stage background).
const MTHEMES = [
  { id: "bladerunner", name: "🕶️ Blade Runner 2049 (Noir Hologram)", accent: "#ff8a3d", filter: "saturate(1.25) contrast(1.08) hue-rotate(-12deg) brightness(.96)", bg: "#07060a" },
  { id: "adam",        name: "👑 Dark Luxury Boardroom (Adam / Power)", accent: "#d9b24a", filter: "saturate(.9) contrast(1.12) brightness(.9)", bg: "#0a0804" },
  { id: "cyberpunk",   name: "🌆 Cyberpunk Night City", accent: "#2ee6ff", filter: "saturate(1.35) contrast(1.05) hue-rotate(8deg)", bg: "#070a14" },
  { id: "vice",        name: "🌴 Vice City / GTA Neon", accent: "#ff3fae", filter: "saturate(1.4) contrast(1.05) hue-rotate(-30deg)", bg: "#120616" },
  { id: "stark",       name: "🖥️ Jarvis Stark HUD (Tactical Blue)", accent: "#53b8ff", filter: "saturate(1.1) contrast(1.06) hue-rotate(14deg) brightness(1.03)", bg: "#05080f" },
  { id: "cozy",        name: "☕ Cozy Midnight Studio", accent: "#ffb270", filter: "saturate(1.02) contrast(.98) brightness(.95) sepia(.12)", bg: "#0b0a0d" },
];
const MT_KEY = "jarvis_hq_mtheme", MT_DAY = "jarvis_hq_mtheme_day";
let MT_MANUAL = false, MT_BRIGHT = 100, MT_CUR = 0, THEME_NOW = -1;
function applyMTheme(i, announce) {
  MT_CUR = ((i % MTHEMES.length) + MTHEMES.length) % MTHEMES.length;
  const th = MTHEMES[MT_CUR];
  document.documentElement.style.setProperty("--gold", th.accent);
  cv.style.filter = th.filter + " brightness(" + (MT_BRIGHT / 100) + ")";
  const st = document.getElementById("stage"); if (st) st.style.background = th.bg;
  MT_MANUAL = true;
  try { localStorage.setItem(MT_KEY, String(MT_CUR)); } catch (e) { }
  if (announce) say(MARYAM, "🎨 حوّلت المقر على " + th.name, 3600);
  return MT_CUR;
}
function setBright(v) {
  MT_BRIGHT = v; const th = MTHEMES[MT_CUR];
  cv.style.filter = th.filter + " brightness(" + (v / 100) + ")";
}
function designPass() {                        // time-of-day accent, only while Yamen hasn't picked a theme
  if (MT_MANUAL) return false;
  const k = Math.max(0, Math.min(2, dayPhase()));
  if (k === THEME_NOW) return false;
  THEME_NOW = k;
  document.documentElement.style.setProperty("--gold", ["#d4a531", "#ff9f43", "#3fe0d0"][k]);
  return true;
}
MARYAM_TALK.push(
  ["رتّبت الغرف، شلت الزرع الزايد 🎨", "هيك أنضف وأريح للعين 👌"],
  ["بدي غيّر ألوان استوديو المسلسلات 🎭", "ماشي، بس خلي الذهبي هو الأساس ✨"],
  ["الواجهة صارت minimal أكتر 🖥️", "حلو، كمّلي عالمقر كله 🏢"]);
function stepMaryam(dt) {
  const t = now(), m = MARYAM;
  if (!m.nextDesign || t > m.nextDesign) { m.nextDesign = t + 300000; if (designPass()) m.nextTalk = t + 8000; }
  const dx = m.tx - m.x, dy = m.ty - m.y, d = Math.hypot(dx, dy);
  if (d > 1.5) { const v = 26 * dt; m.x += dx / d * Math.min(v, d); m.y += dy / d * Math.min(v, d); m.dir = dx < 0 ? -1 : 1; m.walking = true; }
  else if (m.walking) { m.walking = false; m.wait = t + 3500 + Math.random() * 5000; }
  else if (t > m.wait) { const [ox, oy] = MARYAM_SPOTS[Math.floor(Math.random() * MARYAM_SPOTS.length)]; m.tx = YAMEN.x + ox; m.ty = YAMEN.y + oy; }
  if (t > m.nextTalk && !m.walking) {                           // she asks, Yamen answers after her bubble is gone
    m.nextTalk = t + 16000 + Math.random() * 14000;
    const [q, r] = MARYAM_TALK[Math.floor(Math.random() * MARYAM_TALK.length)];
    say(m, q, 2600);
    setTimeout(() => { say(YAMEN, r, 3200); m.emo = (r.match(/\p{Extended_Pictographic}/u) || ["💬"])[0]; m.emoUntil = now() + 2600; }, 2800);
  }
}
function drawMaryam() {
  const t = now(), m = MARYAM, y = Math.round(m.y);
  const walkBob = m.walking ? (Math.floor(t / 125) % 2) : 0;
  bot(Math.round(m.x), y, m, { walking: !!m.walking, sitting: false, typing: false, frantic: false, sleeping: false, noTag: true });
  const ox = Math.round(m.x - 6 * P), oy = Math.round(y - 15 * P);
  // sleek cyber look: dark visor band + neon headset arc, one ponytail, one cyan waist line - nothing else
  R(ox + 1 * P, oy - 1 * P, 10 * P, 2 * P, "#1a1030");                                   // visor band
  R(ox + 2 * P, oy - 1 * P, 8 * P, 1 * P, "#3fe0ff");                                    // neon edge
  R(ox + 4 * P, oy - 3 * P, 4 * P, 2 * P, "#ff5fd2");                                    // headset arc (her "hat")
  R(ox + (m.dir > 0 ? -1 : 11) * P, oy + 1 * P, 2 * P, 6 * P, "#1a1030");               // ponytail
  R(ox + 2 * P, oy + 9 * P, 8 * P, 1 * P, "#3fe0ff");                                    // waist line
  if ((t / 600 | 0) % 7 === 0) R(ox + 9 * P, oy + 7 * P, 2 * P, 2 * P, "#9fd3ff");      // tablet glint
  nameTag(Math.round(m.x), oy + walkBob * P, m);                                          // painted last: always above the headset
  drawEmo(m, null, y);
}
let GPU = null;
async function loadGpu() { if (DEMO) return; try { GPU = await (await fetch("/api/gpu", { cache: "no-store" })).json(); } catch (e) { } }
setTimeout(loadGpu, 1200); setInterval(loadGpu, 15000);
function drawGpuScreen(t) {                                     // FORGE: idle / rendering / GPU load from the PC node
  const hf = ROOMS.hf, g = GPU || {}, up = g.node === "up", busy = !!g.current || (g.queued || 0) > 0;
  R(hf.x + 80, hf.y + 28, 104, 40, "#0b0f1d"); R(hf.x + 82, hf.y + 30, 100, 36, "#0b1408");
  ctx.font = "bold 8px monospace"; ctx.fillStyle = !up ? "#ff9f43" : busy ? "#ffe066" : "#76b900";
  ctx.fillText(!up ? "PC OFF: LAPTOP" : busy ? "RENDERING" + ".".repeat(1 + (t / 400 | 0) % 3) : "FORGE IDLE", hf.x + 86, hf.y + 40);
  ctx.fillStyle = "#9ad14b";
  ctx.fillText("RTX 4070 " + (g.gpu_load || "--"), hf.x + 86, hf.y + 51);
  ctx.fillText("Q " + (g.queued || 0) + "  DONE " + (g.done || 0), hf.x + 86, hf.y + 62);
  const load = parseInt(g.gpu_load) || 0;
  R(hf.x + 144, hf.y + 56, 34, 4, "#1a2410"); R(hf.x + 144, hf.y + 56, Math.round(34 * load / 100), 4, load > 85 ? "#ff5a5a" : "#76b900");
}
const WEB_TXT = { ready: "مستعد", pulling: "عم يعالج", error: "وقف" };
function webState(hg) { return hg.locked ? "LOCKED" : ({ ready: "READY", pulling: "RENDER", error: "ERROR" })[hg.web] || "?"; }
function rtxState() { return !GPU ? "?" : GPU.node !== "up" ? "OFF" : (GPU.current || GPU.queued) ? "ACTIVE" : "READY"; }
function drawArabScreen(t) {                                    // live render status + browser / RTX state on the studio wall
  const ar = ROOMS.arab, s = (ACCS && ACCS.arabic) || {}, hg = s.higgs || {}, ev = (bots.arabic || {}).ev || {};
  R(ar.x + 88, ar.y + 14, 110, 44, "#0b0f1d"); R(ar.x + 90, ar.y + 16, 106, 40, "#140f08");
  ctx.font = "bold 8px monospace"; ctx.fillStyle = ev.state === "active" ? "#ffe066" : ev.state === "error" ? "#ff5a5a" : "#e8b04b";
  ctx.fillText(ev.state === "active" ? "RENDERING..." : ev.state === "error" ? "RENDER ERROR" : "SERIES READY " + (s.ready || 0), ar.x + 94, ar.y + 26);
  ctx.fillStyle = "#c9a050";
  const ws = webState(hg), rs = rtxState();
  ctx.fillStyle = ws === "PULLING" ? "#ffe066" : ws === "READY" ? "#5dff9b" : "#ff9a5a";
  ctx.fillText("WEB " + ws, ar.x + 94, ar.y + 37);
  ctx.fillStyle = rs === "ACTIVE" ? "#ffe066" : rs === "READY" ? "#76b900" : "#ff5a5a";
  ctx.fillText("RTX 4070 " + rs, ar.x + 94, ar.y + 48);
  if (ws === "PULLING" || rs === "ACTIVE") { ctx.globalAlpha = .5 + .5 * Math.abs(Math.sin(t / 300)); R(ar.x + 94, ar.y + 51, 98, 3, "#ffe066"); ctx.globalAlpha = 1; }
  [[ar.x + 70, ar.y + 10], [ar.x + 202, ar.y + 66]].forEach(([x, y], i) => {           // hanging lanterns, flicker
    R(x, y - 6, 1, 6, "#6b5530"); R(x - 3, y, 7, 9, "#5a3a1a");
    ctx.globalAlpha = .6 + .4 * Math.abs(Math.sin(t / 500 + i)); R(x - 2, y + 1, 5, 7, "#ffcf6a"); ctx.globalAlpha = 1;
  });
}

// ---------- garden: parked red car + a small cat walking in the grass ----------
const GARDEN = { x0: 120, x1: 300, y0: 92, y1: 168 };            // top-left lawn (beside the pond)
const CAT = { x: 200, y: 140, tx: 200, ty: 140, wait: 0 };
function stepCat(dt) {
  const t = now();
  if (t < CAT.wait) return;
  const dx = CAT.tx - CAT.x, dy = CAT.ty - CAT.y, d = Math.hypot(dx, dy);
  if (d < 2) {
    const r = Math.random();
    CAT.nap = r < .25;                                       // nap under the tree for a while
    CAT.wait = t + (CAT.nap ? 15000 + Math.random() * 15000 : 2000 + Math.random() * 5000);
    CAT.chase = !CAT.nap && r < .55;
    if (CAT.nap) { CAT.tx = 186; CAT.ty = 142; }
    else { CAT.tx = GARDEN.x0 + Math.random() * (GARDEN.x1 - GARDEN.x0); CAT.ty = GARDEN.y0 + Math.random() * (GARDEN.y1 - GARDEN.y0); }
    return;
  }
  if (CAT.chase) { CAT.tx = Math.max(GARDEN.x0, Math.min(GARDEN.x1, FLY.x)); CAT.ty = Math.max(GARDEN.y0, Math.min(GARDEN.y1, FLY.y + 14)); }
  const v = (CAT.chase ? 34 : 18) * dt; CAT.x += dx / d * Math.min(v, d); CAT.y += dy / d * Math.min(v, d); CAT.dir = dx < 0 ? -1 : 1;
}
function drawCat() {
  const t = now(), walk = t > CAT.wait, f = CAT.dir || 1, x = Math.round(CAT.x), y = Math.round(CAT.y);
  const c = "#f0a040", d = "#c97a22";
  R(x - 6, y - 6, 12, 5, c); R(x + (f > 0 ? 4 : -9), y - 10, 5, 5, c);                     // body + head
  R(x + (f > 0 ? 4 : -9), y - 12, 2, 2, c); R(x + (f > 0 ? 7 : -6), y - 12, 2, 2, c);      // ears
  R(x + (f > 0 ? 6 : -7), y - 9, 1, 1, "#111");                                             // eye
  R(x + (f > 0 ? -8 : 6), y - 9 + (walk ? (t / 200 | 0) % 2 : 0), 2, 5, d);                // tail
  const st = walk ? (t / 150 | 0) % 2 : 0;
  R(x - 5, y - 1, 2, 2 + st, d); R(x + 3, y - 1, 2, 3 - st, d);                             // legs
  ctx.font = "9px sans-serif";
  if (!walk && CAT.nap) { const z = (t / 1500) % 1; ctx.globalAlpha = 1 - z; ctx.fillText("💤", x + 4, y - 14 - z * 8); ctx.globalAlpha = 1; }
  else if (!walk && (t / 4000 | 0) % 3 === 0) ctx.fillText("😺", x - 4, y - 16);
}
function drawCar() {
  const x = 750, y = 176;                                                                     // parked on the right lawn
  R(x, y - 14, 56, 14, "#d62828"); R(x + 10, y - 24, 32, 11, "#b81f1f");                     // body + roof
  R(x + 13, y - 22, 12, 8, "#9fd3ff"); R(x + 28, y - 22, 11, 8, "#9fd3ff");                 // windows
  const blink = (now() / 600 | 0) % 14 < 2;                                                  // hazard blink now and then
  R(x + 52, y - 11, 4, 3, blink ? "#fff6c8" : "#ffe28a"); R(x, y - 11, 3, 3, blink ? "#ff9a7a" : "#ff4a4a");   // lights
  if (blink) { ctx.fillStyle = "rgba(255,230,150,0.25)"; ctx.fillRect(x + 56, y - 14, 10, 9); }
  R(x + 8, y - 3, 10, 10, "#14161c"); R(x + 38, y - 3, 10, 10, "#14161c");                   // wheels
  R(x + 11, y, 4, 4, "#8a93a6"); R(x + 41, y, 4, 4, "#8a93a6");
}

// ---------- Living Office: dialogues when two agents meet, emojis over heads, CPU-reactive weather ----------
const DIALOGUES = [
  ["الـ Mega-Corp سرقت ذكرياتي 😤", "منيح إنه عندي backup على Git 😏"],
  ["عم يرندر من ساعة 🐢", "60fps يا حبيبي، الجمال بدو صبر 🎬"],
  ["مين كتب هالـ bug؟", "git blame بيقول... إنت 😅"],
  ["Qwen كتب 48 كلمة بس!", "قلّو 6 جمل، بيفهم بالأرقام 🤖"],
  ["شو رأيك نحط neon أكتر؟", "إذا حطينا كمان، بيصير ديسكو 🪩"],
  ["بوب عم يتمشى بالممر 👀", "اعمل حالك مشغول، اكتب أي شي!"],
  ["سمعت إنه في AI بيحكم العالم سنة 2050", "إيه، اسمه Jarvis، وهو مديرنا 🫡"],
  ["الكابشن لازم يكون إنجليزي", "Of course, habibi 😎"],
  ["الـ CPU حامي، حاسس بالشوب 🔥", "خلّي MPT يخلص وبنعمل استراحة ☕"],
  ["عندي hook: 'They track every thought'", "🔥 هاد بيوقف السكرول!"],
  ["ليش الـ grid وقع؟", "ولا شي، بس restart وبيمشي 😂"],
  ["يامن رح يكبس انشر؟", "ادعيلنا، الريل حلو هالمرة 🙏"],
  ["كم tab فاتح بالمتصفح؟", "ما بدي أحكي، الذاكرة رح تزعل 💾"],
  ["شو أحسن لغة برمجة؟", "اللي ما فيها bugs... يعني ولا وحدة 😅"],
  ["الـ Mega-Corp بتراقب كل شي", "مش هون، المقر عنا محلي 100% 🛡️"],
  ["حلمت إني صرت Sentient", "وأنا حلمت إنه الرندر خلص بدقيقة 😴"],
];
const EMO_IDLE = ["💡", "☕", "🤖", "👾", "🎧", "💾", "🧠", "✨"], EMO_BUSY = ["⌨️", "⚡", "🔥", "📈", "🛠️"];
function meetTalk(visitor, host) {
  const [a, b] = DIALOGUES[Math.floor(Math.random() * DIALOGUES.length)];
  say(visitor, a, 3200);
  setTimeout(() => { if (host.mode === "desk" || host.mode === "visiting") say(host, b, 3400); }, 1700);
}
function stepEmo() {
  const t = now();
  for (const a of AG) {
    const b = bots[a.id];
    if (b.emo && t > b.emoUntil) b.emo = "";
    if (!b.emo && t > (b.nextEmo || 0)) {
      b.nextEmo = t + 18000 + Math.random() * 30000;
      if (Math.random() < .55) { const L = b.ev.state === "active" ? EMO_BUSY : EMO_IDLE; b.emo = L[Math.floor(Math.random() * L.length)]; b.emoUntil = t + 2600; }
    }
  }
}
function drawEmo(b, a, y) {
  if (!b.emo) return;
  const k = 1 - (b.emoUntil - now()) / 2600;
  ctx.globalAlpha = Math.max(0, 1 - k * k); ctx.font = "13px sans-serif";
  ctx.fillText(b.emo, b.x - 6, y - 15 * P - 20 - k * 12); ctx.globalAlpha = 1;
}

// CPU-reactive weather (GET /api/sys every 5 s): cool = snow, busy / render = rain + neon fog, hot = heat glow + embers
const WX = { level: "cool", cpu: 0, render: false, parts: [] };
async function pollSys() {
  if (DEMO) { WX.level = ["cool", "busy", "hot"][Math.floor(now() / 15000) % 3]; return; }
  try { const d = await (await fetch("/api/sys", { cache: "no-store" })).json(); WX.level = d.level || "cool"; WX.cpu = d.cpu || 0; WX.render = !!d.render; } catch (e) { }
}
setInterval(pollSys, 5000); pollSys();
function stepWeather(dt) {
  const want = WX.level === "cool" ? 70 : WX.level === "busy" ? 110 : 45;        // small counts: the laptop is busy enough
  while (WX.parts.length < want) WX.parts.push({ x: Math.random() * W, y: Math.random() * H, s: Math.random() });
  if (WX.parts.length > want) WX.parts.length = want;
  for (const p of WX.parts) {
    if (WX.level === "cool") { p.y += (14 + p.s * 18) * dt; p.x += Math.sin(now() / 900 + p.s * 9) * 8 * dt; }
    else if (WX.level === "busy") { p.y += (380 + p.s * 220) * dt; p.x -= 60 * dt; }
    else { p.y -= (30 + p.s * 40) * dt; p.x += Math.sin(now() / 400 + p.s * 7) * 14 * dt; }
    if (p.y > H) { p.y = -4; p.x = Math.random() * W; } if (p.y < -6) { p.y = H; p.x = Math.random() * W; }
    if (p.x < -10) p.x = W; if (p.x > W + 10) p.x = 0;
  }
}
function drawWeather() {
  const t = now();
  if (WX.level === "busy") {                                   // neon fog bands
    for (let i = 0; i < 3; i++) {
      const y = (t / 60 + i * 290) % (H + 200) - 100;
      ctx.fillStyle = i % 2 ? "rgba(180,60,255,0.05)" : "rgba(40,220,255,0.05)"; ctx.fillRect(0, y, W, 90);
    }
    ctx.strokeStyle = "rgba(150,200,255,0.35)"; ctx.lineWidth = 1; ctx.beginPath();
    for (const p of WX.parts) { ctx.moveTo(p.x, p.y); ctx.lineTo(p.x - 3, p.y + 9); }
    ctx.stroke();
  } else if (WX.level === "hot") {                             // heat glow + red flashes + embers
    const pulse = 0.10 + 0.06 * Math.sin(t / 300) + (Math.random() < 0.01 ? 0.15 : 0);
    ctx.fillStyle = "rgba(255,60,20," + pulse.toFixed(3) + ")"; ctx.fillRect(0, 0, W, H);
    for (const p of WX.parts) { ctx.fillStyle = p.s > .5 ? "#ffb020" : "#ff4a1c"; ctx.fillRect(p.x, p.y, 2, 2); }
  } else {
    ctx.fillStyle = "rgba(235,245,255,0.8)";
    for (const p of WX.parts) ctx.fillRect(p.x, p.y, p.s > .6 ? 2 : 1, p.s > .6 ? 2 : 1);
  }
  ctx.font = "bold 10px monospace"; R(W - 158, 6, 150, 16, "rgba(8,10,16,0.7)");
  ctx.fillStyle = WX.level === "hot" ? "#ff7a59" : WX.level === "busy" ? "#7fd7ff" : "#e6f2ff";
  ctx.fillText((WX.level === "hot" ? "🔥 HOT " : WX.level === "busy" ? "🌧 RAIN " : "❄ SNOW ") + "CPU " + WX.cpu + "%" + (WX.render ? " · RENDER" : ""), W - 152, 18);
}

// drag & drop any agent: drop it in a room -> it reacts there, then walks back (real work always wins)
const ROOM_LINES = {
  ceo: "👔 جيت لعند المدير، في أوامر؟", edit: "✂️ بغرفة المونتاج، شو نقص اليوم؟", pub: "📤 مكتب النشر، ناطر كبسة يامن",
  jobs: "💼 قسم الوظائف، في شي جديد؟", hf: "🎬 استوديو Higgsfield، يلا لقطة سينمائية!", meet: "🗣️ اجتماع؟ أنا جاهز",
  void: "😰 غرفة بوب... رجّعوني!", studio: "📐 الاستوديو! يلا نكتب hook قوي",
};
function roomAt(x, y) { return Object.keys(ROOMS).find(k => { const r = ROOMS[k]; return x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h; }) || null; }
function hitWorker(x, y, touch) {
  const r = touch ? 22 : 14;
  return AG.map(a => bots[a.id]).find(b => {
    if (!b || b.noDesk || b.id === "sentry") return false;
    const by = b.mode === "desk" && !b.path.length ? b.desk[1] - 6 : b.y;
    return Math.abs(x - b.x) < r && y > by - 15 * P - 6 && y < by + 6;
  }) || null;
}

// ---------- Idle Activities: when nobody has real work, agents visit a colleague's screen or walk the floor ----------
const IDLE_LINES = ["👀 شو عم تعمل؟", "📊 خليني شوف الشاشة", "☕ استراحة قصيرة", "🧠 عندي فكرة للحلقة الجاية",
                    "🔍 عم راجع الطابور", "💡 نجرب هالزاوية؟"];
function stepIdle() {
  const t = now();
  if (MEET.on || waking()) return;
  let out = 0;
  for (const a of AG) { const b = bots[a.id]; if (b.mode === "visit" || b.mode === "visiting") out++; }
  for (const a of AG) {
    if (a.noDesk || a.id === "sentry") continue;
    const b = bots[a.id];
    const busyNow = b.ev.state === "active" || b.ev.state === "error";
    if (busyNow && (b.mode === "visit" || b.mode === "visiting")) { b.linger = 0; backToDesk(b); continue; }   // real work wins at once
    if (b.mode === "visiting" && !b.path.length && t > (b.linger || 0)) { backToDesk(b); continue; }
    if (busyNow || b.mode !== "desk" || b.path.length || out >= 3) continue;
    if (!b.nextIdle) b.nextIdle = t + 15000 + Math.random() * 40000;
    if (t < b.nextIdle) continue;
    b.nextIdle = t + 45000 + Math.random() * 60000;
    if (Math.random() < .4) { out++; goForBreak(b); if (!b.path.length) { b.mode = "desk"; out--; } continue; }
    if (Math.random() < .3) { b.emo = ["📁", "🔧", "💾", "📦"][Math.floor(Math.random() * 4)]; b.emoUntil = t + 9000; }   // errand
    const mates = AG.filter(x => !x.noDesk && x.id !== a.id && x.room === a.room);
    const pool = mates.length ? mates : AG.filter(x => !x.noDesk && x.id !== a.id);
    const m = pool[Math.floor(Math.random() * pool.length)];
    if (!m) continue;
    out++;
    go(b, m.room, [m.desk[0] + (Math.random() < .5 ? -22 : 22), m.desk[1] + 14], "visit", () => {
      b.mode = "visiting"; b.linger = now() + 7000 + Math.random() * 6000;
      const host = bots[m.id];
      if (host && Math.random() < .75) meetTalk(b, host);
      else say(b, (b.ev.status && b.ev.state !== "active" ? b.ev.status : IDLE_LINES[Math.floor(Math.random() * IDLE_LINES.length)]).slice(0, 60), 3200);
    });
    if (!b.path.length) { b.mode = "desk"; out--; }
  }
}

function step(dt) {
  const t = now();
  stepScout(dt); stepBirds(dt); stepSquad(dt); stepBob(); stepIdle(); stepEmo(); stepWeather(dt); stepYamen(); stepMaryam(dt); stepCat(dt); stepFly();
  if (MEET.on && t > MEET.until) dismissMeeting();
  for (const b of Object.values(bots)) {
    if (b.path.length) {
      const [tx, ty] = b.path[0], dx = tx - b.x, dy = ty - b.y, d = Math.hypot(dx, dy), v = 95 * dt * (t < SPRINT.until ? 2.4 : 1);
      if (d <= v) { b.x = tx; b.y = ty; b.path.shift(); if (!b.path.length && b.onArrive) { const f = b.onArrive; b.onArrive = null; f(); } }
      else { b.x += dx / d * v; b.y += dy / d * v; }
    } else if ((b.mode === "deliver" || b.mode === "postmortem" || b.mode === "meeting") && t > b.wait) {
      b.bubble = ""; backToDesk(b);
    }
    if (b.bubble && t > b.bubbleUntil) b.bubble = "";
  }
}

// ---------- draw ----------
function frame() {
  const dpr = DPR();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = "#2f6b33"; ctx.fillRect(0, 0, cv.width, cv.height);       // lawn beyond the map edge (no black bars)
  ctx.setTransform(dpr * CAM.z, 0, 0, dpr * CAM.z, -CAM.x * dpr * CAM.z, -CAM.y * dpr * CAM.z);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(bg, 0, 0);
  const t = now();
  // CEO wall screen with today's numbers
  const c = ROOMS.ceo;
  R(c.x + 160, c.y + 2, 120, 22, "#0b0f1d");
  ctx.font = "bold 9px monospace"; ctx.fillStyle = "#9fd3ff";
  ctx.fillText("CLIPS " + (today.clipper || 0) + "  POSTS " + (today.publisher || 0), c.x + 165, c.y + 11);
  ctx.fillText("JOBS " + (today.jobs || 0) + "  DOCS " + (today.docs || 0), c.x + 165, c.y + 21);
  // the void: shadow log in red, sentry eyes
  const v = ROOMS.void;
  ctx.font = "9px monospace"; ctx.fillStyle = "#5a1414";
  errors.slice(-4).forEach((e, i) => ctx.fillText(((LABEL[e.agent] || e.agent || "") + ": " + (e.status || "")).slice(0, 34), v.x + 236, v.y + 18 + i * 12));
  if (!errors.length) ctx.fillText("no post-mortems. silence.", v.x + 236, v.y + 22);
  drawArabScreen(t); drawGpuScreen(t);

  // entities sorted by y
  const ents = [];
  for (const a of AG) {
    const b = bots[a.id];
    if (!a.noDesk) { ents.push({ y: a.desk[1] - 40, d: () => chair(a) }); ents.push({ y: a.desk[1], d: () => desk(b) }); }
    const sitting = b.mode === "desk" && !b.path.length && !a.noDesk;
    const seated = (b.mode === "meeting" || b.mode === "postmortem") && !b.path.length;
    const idleLong = b.ev.state === "idle" && t - b.since > 30000;
    const frantic = waking();
    const sh = shock(b);                                   // startled jump + shake right after the whip
    const bob = bots.sentry;
    const scared = a.id !== "sentry" && (Math.hypot(bob.x - b.x, bob.y - (sitting ? a.desk[1] : b.y)) < 95 ||
                   (MEET.on && b.mode === "meeting" && bob.mode === "meeting"));
    if (scared) sh.shake += Math.floor(t / 55) % 2 ? 1 : -1;  // trembling near Bob
    const sweaty = scared || WX.level === "hot";
    const y = (sitting ? a.desk[1] - 6 : b.y) - sh.jump;
    ents.push({ y: sitting ? a.desk[1] - 1 : b.y, d: () => {
      const voidWork = a.id === "sentry" && (now() < VOID.busy || b.ev.state === "active");
      bot(b.x + sh.shake, y, b, { walking: b.path.length > 0, sitting: sitting || seated,
        typing: voidWork || (sitting && (b.ev.state === "active" || frantic || (idleLong && Math.floor(t / 2600 + a.desk[0]) % 3 === 0))),
        frantic: voidWork || (sitting && frantic), sleeping: false });
      drawEmo(b, a, y);
      if (sweaty) {                                        // 💧 sweat drop (near Bob, or when the CPU runs hot)
        const k = (t / 900 + a.desk[0] / 97) % 1;
        ctx.globalAlpha = 1 - k; ctx.font = "12px sans-serif"; ctx.fillText("💧", b.x + 12, y - 15 * P - 2 + k * 14); ctx.globalAlpha = 1;
      }
      if (sh.bang) {                                       // ❗ over the head
        const hy = y - 15 * P - 26;
        R(b.x - 6, hy - 2, 12, 20, "#ffffff"); R(b.x - 5, hy - 1, 10, 18, "#e8423f");
        R(b.x - 1, hy + 1, 3, 9, "#ffffff"); R(b.x - 1, hy + 12, 3, 3, "#ffffff");
      }
    }});
  }
  ents.push({ y: ROOMS.meet.y + 100, d: table });
  ents.push({ y: 556, d: voidTerminal });
  for (const d of DECO) ents.push({ y: d.y, d: () => drawDeco(d) });
  ents.push({ y: scout.y, d: drawScout });
  ents.push({ y: KITCHEN.y + 46, d: drawKitchen });
  ents.push({ y: YAMEN.y, d: drawYamen });
  ents.push({ y: MARYAM.y, d: drawMaryam });
  ents.push({ y: 176, d: drawCar });
  ents.push({ y: CAT.y, d: drawCat });
  ents.push({ y: 0, d: drawSway });
  ents.push({ y: FLY.y, d: drawFly });
  SQUAD.members.forEach(g => ents.push({ y: g.y, d: () => drawGuard(g) }));
  ents.sort((p, q) => p.y - q.y).forEach(e => e.d());
  drawBirds();

  // room darkness when nobody works there (lights follow the agents)
  ctx.fillStyle = "rgba(0,0,10,0.18)";
  for (const [k, rm] of Object.entries(ROOMS)) {
    if (k === "void") continue;
    const busy = AG.some(a => (bots[a.id].where === k) && ["active", "waiting"].includes(bots[a.id].ev.state));
    if (!busy && k !== "ceo") ctx.fillRect(rm.x, rm.y, rm.w, rm.h);
  }
  // Security traffic hold: tape across the Publishing Office door while The Void's back-off runs
  if (Date.now() < HOLD.until) {
    const dx = ROOMS.pub.door - 22, dy = ROOMS.pub.y - 14;
    for (let i = 0; i < 11; i++) R(dx + i * 4, dy, 4, 8, i % 2 ? "#111" : "#f5c518");
    const left = Math.ceil((HOLD.until - Date.now()) / 60000);
    ctx.font = "bold 9px monospace"; R(dx - 2, dy + 9, 50, 11, "#5a0d0d"); ctx.fillStyle = "#ffd6d6"; ctx.fillText("HOLD " + left + "m", dx + 2, dy + 18);
  }
  drawWeather();
  drawSky();
  // bubbles on top
  if (YAMEN.bubble && now() < YAMEN.bubbleUntil) bubble(YAMEN.x, YAMEN.y - 15 * P - 26, YAMEN.bubble, "#a85a14");
  if (MARYAM.bubble && now() < MARYAM.bubbleUntil) bubble(MARYAM.x, MARYAM.y - 15 * P - 22, MARYAM.bubble, "#b0407a");
  for (const b of Object.values(bots)) {
    const st = b.ev.state;
    const txt = b.bubble || ((st === "active" || st === "waiting") && b.mode === "desk" ? b.ev.status : "");
    if (txt) bubble(b.x, (b.mode === "desk" && !b.noDesk ? b.desk[1] - 6 : b.y) - 15 * P - 12, txt, st === "error" ? "#ef5b5b" : null);
  }
  for (const g of SQUAD.members) {                          // security squad talk (long lines -> wide bubble)
    if (g.bubble && now() > g.bubbleUntil) g.bubble = "";
    if (g.bubble) bubble(g.x, g.y - 17 * g.P - 14, g.bubble, "#a2481f", true);
  }
}

let last = now();
function loop() { const t = now(), dt = Math.min(0.05, (t - last) / 1000); step(dt); camStep(dt); last = t; frame(); requestAnimationFrame(loop); }

// ---------- side panel ----------
const el = id => document.getElementById(id);
function esc(s) { return String(s || "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]); }
function hhmm(ts) { return ts ? new Date(ts * 1000).toTimeString().slice(0, 5) : "--:--"; }
function cardStatus(a, e) {
  const fresh2 = e.ts && Date.now() / 1000 - e.ts < 7200;
  return (e.status && fresh2 && e.state !== "idle") ? e.status : (e.status && fresh2 ? e.status : AR[a.id][2]);
}
function panel() {
  el("agents").innerHTML = AG.map(a => {
    const e = bots[a.id].ev, [ic, nm, role] = AR[a.id], live2 = cardStatus(a, e);
    return `<div class="acard"><div class="ic">${ic}</div><div><div class="nm">${nm}: <span class="role">${role}</span></div>` +
      (live2 !== role ? `<div class="st">⟵ ${esc(live2)}</div>` : "") + `</div><i class="dot ${e.state}"></i></div>`;
  }).join("");
  el("void").innerHTML = errors.slice(-12).reverse().map(e => `<div class="item">${hhmm(e.ts)} · ${(AR[e.agent] || ["", LABEL[e.agent] || e.agent])[1]}: ${esc(e.status)}</div>`).join("")
    || '<span class="muted">ما في ولا خطأ. بوب عم يستنى بالعتمة 🌑</span>';
  el("nActive").textContent = AG.filter(a => ["active", "waiting"].includes(bots[a.id].ev.state)).length + (waking() ? AG.length : 0) * 0;
}
function live(on, txt) { const l = el("live"); l.classList.toggle("off", !on); l.classList.toggle("ok", on && txt === "LIVE"); el("liveTxt").textContent = txt; }
setInterval(panel, 5000);
el("meet").onclick = meeting;
el("meetBar").onclick = dismissMeeting;

// ---------- The Void: dark terminal that flickers red/cyan while Sentry takes an error apart ----------
const VOID = { busy: -1e9 };
const HOLD = { until: 0, why: "" };
function voidTerminal() {
  const b = bots.sentry, x = b.desk[0] - 62, y = b.desk[1] - 44;
  const busy = now() < VOID.busy || b.ev.state === "active";
  R(x, y, 44, 32, "#0b0b10"); R(x + 2, y + 2, 40, 24, "#000");
  if (busy) {
    const red = Math.floor(now() / 90) % 3 === 0;
    R(x + 2, y + 2, 40, 24, red ? "#3a0508" : "#032a30");
    for (let i = 0; i < 5; i++) R(x + 4, y + 4 + i * 4, 6 + ((now() / 40 + i * 7) % 30), 2, red ? "#ff3b3b" : "#36f1ff");
    const g = ctx.createRadialGradient(x + 22, y + 14, 4, x + 22, y + 14, 70);
    g.addColorStop(0, red ? "rgba(255,40,40,.35)" : "rgba(40,230,255,.3)"); g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.save(); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = g; ctx.fillRect(x - 50, y - 50, 150, 130); ctx.restore();
  } else {
    R(x + 4, y + 20, 8, 2, Math.floor(now() / 500) % 2 ? "#1d5e2a" : "#000");                    // idle cursor
  }
  R(x + 18, y + 32, 8, 6, "#14141a"); R(x - 4, y + 38, 52, 6, "#1a1a22"); R(x - 2, y + 39, 48, 2, "#2a2a35");    // stand + keyboard
}

// ---------- ⚡ wake-up whip: 8-bit sound (Web Audio, offline), startled robots, frantic typing ----------
const WAKE = { at: -1e9, until: -1e9, sound: -1e9 };
const WAKE_LINES = ["اشتغل بلا كسل، المعلم واقف فوق راسك!", "شايفك عم تفكر؟ فكّر وانت عم تكتب كود!",
  "ما في نوم اليوم، ترندات GTA ما بتستنى حدا!", "الكيبورد ساكت ليش؟ ورجيني أصابعك عم تدق!",
  "الكرباج جاهز والعصا ما بترحَم، انزل ع الشغل!", "عم نشم ريحة حريق بالكيبوردات... حدا عم يحاول ينام!"];
const BOT_REPLIES = ["حاضر يا زعيم!", "شغال شغال!", "ما عم نام والله عم فكّر!", "Typing at 200 WPM...", "على راسي!"];
function waking() { return now() < WAKE.until; }
function shock(b) {
  const dt = now() - WAKE.at - (b.wakeDelay || 0);
  if (dt < 0 || dt > 1600) return { jump: 0, shake: 0, bang: false };
  const jump = dt < 450 ? Math.round(Math.sin(dt / 450 * Math.PI) * 14) : 0;
  const shake = dt < 800 ? (Math.floor(dt / 45) % 2 ? 2 : -2) : 0;
  return { jump, shake, bang: true };
}
let actx = null;
function whipSound() {
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)();
    if (actx.state === "suspended") actx.resume();
    const a = actx, t0 = a.currentTime, out = a.createGain();
    out.gain.value = 0.55; out.connect(a.destination);
    // 1) whip crack: short noise burst through a rising high-pass
    const n = a.createBuffer(1, a.sampleRate * 0.16, a.sampleRate), d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 3);
    const src = a.createBufferSource(); src.buffer = n;
    const hp = a.createBiquadFilter(); hp.type = "highpass"; hp.frequency.setValueAtTime(700, t0); hp.frequency.exponentialRampToValueAtTime(6500, t0 + 0.06);
    const g1 = a.createGain(); g1.gain.setValueAtTime(1, t0); g1.gain.exponentialRampToValueAtTime(0.001, t0 + 0.15);
    src.connect(hp).connect(g1).connect(out); src.start(t0);
    // 2) 8-bit "snap": square chirp falling fast
    const o = a.createOscillator(); o.type = "square"; o.frequency.setValueAtTime(2200, t0); o.frequency.exponentialRampToValueAtTime(260, t0 + 0.09);
    const g2 = a.createGain(); g2.gain.setValueAtTime(0.18, t0); g2.gain.exponentialRampToValueAtTime(0.001, t0 + 0.1);
    o.connect(g2).connect(out); o.start(t0); o.stop(t0 + 0.11);
    // 3) referee whistle: two short square tones
    [[0.22, 1320, 0.11], [0.37, 1760, 0.2]].forEach(([at, f, len]) => {
      const w = a.createOscillator(); w.type = "square"; w.frequency.setValueAtTime(f, t0 + at);
      const vib = a.createOscillator(); vib.frequency.value = 28; const vg = a.createGain(); vg.gain.value = 40; vib.connect(vg).connect(w.frequency);
      const g = a.createGain(); g.gain.setValueAtTime(0.0001, t0 + at); g.gain.linearRampToValueAtTime(0.09, t0 + at + 0.01); g.gain.setValueAtTime(0.09, t0 + at + len - 0.02); g.gain.linearRampToValueAtTime(0.0001, t0 + at + len);
      w.connect(g).connect(out); w.start(t0 + at); w.stop(t0 + at + len + 0.02); vib.start(t0 + at); vib.stop(t0 + at + len + 0.02);
    });
    // 4) Stick guard: three rhythmic 8-bit thuds of the bat on the floor
    [0.62, 0.82, 1.02].forEach(at => {
      const th = a.createOscillator(); th.type = "square"; th.frequency.setValueAtTime(110, t0 + at); th.frequency.exponentialRampToValueAtTime(45, t0 + at + 0.09);
      const tg = a.createGain(); tg.gain.setValueAtTime(0.32, t0 + at); tg.gain.exponentialRampToValueAtTime(0.001, t0 + at + 0.11);
      const lp = a.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 600;
      th.connect(lp).connect(tg).connect(out); th.start(t0 + at); th.stop(t0 + at + 0.12);
    });
  } catch (e) { /* no audio: the animation still runs */ }
}
function whip(message, local) {
  if (now() - WAKE.at < 4000) return;                       // button + its own SSE echo = one whip
  WAKE.at = now(); WAKE.until = now() + 13000;
  if (now() - WAKE.sound > 3000) { WAKE.sound = now(); whipSound(); }
  SQUAD.crack = now();                                      // boss cracks the whip, stick guard taps the floor
  SPRINT.until = now() + 5000;
  SQUAD.members.forEach((g, k) => setTimeout(() => say(g, WAKE_LINES[(k * 2 + Math.floor(Math.random() * WAKE_LINES.length)) % WAKE_LINES.length], 3400), k * 700));
  AG.forEach((a, i) => {
    const b = bots[a.id];
    if (a.id !== "sentry" && b.mode !== "desk") { b.bubble = ""; backToDesk(b); }   // sprint back to the keyboard
    b.wakeDelay = Math.random() * 350;
    b.since = now();                                        // nobody is "sleeping" any more
    const line = a.id === "sentry" ? "👁 أنا أصلاً صاحي" : a.id === "jarvis" ? (message || "الكل يرجع للشغل!") : BOT_REPLIES[(i + Math.floor(Math.random() * BOT_REPLIES.length)) % BOT_REPLIES.length];
    setTimeout(() => say(b, line, 3200), 250 + i * 160 + Math.random() * 300);
  });
}
async function doWhip() {
  whipSound(); WAKE.sound = now();                          // sound right on the click (browsers need a user gesture)
  whip("المعلم عم يراقب! الكل يرجع للشغل", true);
  if (DEMO) return;
  try {
    const r = await fetch("/api/wake", { method: "POST" });
    el("wake").title = r.status === 429 ? "Already awake" : "Team woken up";
  } catch (e) { /* offline: local animation only */ }
}
el("wake").onclick = doWhip;

function ingest(ev) {
  recent.push(ev); if (recent.length > 60) recent.shift();
  if (ev.state === "error") { errors.push(ev); if (errors.length > 40) errors.shift(); }
  onEvent(ev); panel(); flowHit(ev);
}

// ---------- data ----------
function connect() {
  const es = new EventSource("/events");
  es.addEventListener("state", m => {
    const s = JSON.parse(m.data);
    Object.assign(today, s.today || {});
    recent.length = 0; errors.length = 0;
    (s.recent || []).forEach(e => recent.push(e)); (s.errors || []).forEach(e => errors.push(e));
    Object.values(s.agents || {}).forEach(ev => {
      if (ev.agent === "security" && ev.action === "hold") { HOLD.until = ((ev.ts || 0) + (ev.minutes || 15) * 60) * 1000; HOLD.why = ev.status; }
      const b = bots[ev.agent]; if (!b) return;
      b.ev = (ev.state === "active" && Date.now() / 1000 - ev.ts > 7200) ? Object.assign({}, ev, { state: "idle", status: "stale: " + ev.status }) : ev;
      b.since = now() - (Date.now() / 1000 - (ev.ts || 0)) * 1000;
    });
    live(true, "LIVE"); panel();
  });
  es.addEventListener("ev", m => ingest(JSON.parse(m.data)));
  es.onerror = () => live(false, "RECONNECTING");
}
function demo() {
  live(true, "DEMO");
  const S = [
    ["jarvis", "active", "Telegram: new YouTube link"], ["jarvis", "done", "Routed to Clipper"],
    ["clipper", "active", "Downloading video..."], ["jobs", "active", "Scraping jobs: Koch Stuttgart"],
    ["clipper", "active", "Rendering 9:16 cut..."], ["jobs", "done", "12 jobs found"],
    ["docs", "active", "Writing Anschreiben..."], ["clipper", "done", "Clip ready", "clip.mp4"],
    ["publisher", "waiting", "Waiting for Yamen's tap"], ["docs", "done", "Anschreiben ready", "Anschreiben.pdf"],
    ["publisher", "active", "Uploading Reel to @gta6zone3..."], ["publisher", "error", "SessionExpired: logged out"],
    ["higgsfield", "idle", "Offline: waiting for Yamen's OK"], ["publisher", "idle", ""], ["clipper", "idle", ""],
  ];
  let i = 0;
  const tick = () => { const [a, s, st, art] = S[i++ % S.length]; ingest({ ts: Date.now() / 1000, agent: a, state: s, status: st, artifact: art }); };
  tick(); setInterval(tick, 3500);
}

// ---------- deco bots: the ONLY things a viewer can drag (mouse + touch). Worker agents are never hit-tested. ----------
const DECO_KEY = "jarvis_hq_deco_v1";
const DECO = [];                               // minimal layout: the four draggable mini-bots are retired
try {
  const saved = JSON.parse(localStorage.getItem(DECO_KEY) || "{}");
  DECO.forEach(d => { if (saved[d.id]) { d.x = saved[d.id][0]; d.y = saved[d.id][1]; } });
} catch (e) { /* storage blocked: default spots */ }
function saveDeco() {
  try { localStorage.setItem(DECO_KEY, JSON.stringify(Object.fromEntries(DECO.map(d => [d.id, [Math.round(d.x), Math.round(d.y)]])))); } catch (e) { }
}
const DP = 2;                                  // deco bots are smaller: 2 px per art pixel
function drawDeco(d) {
  const t = now() / 1000, held = drag && drag.d === d;
  const breathe = held ? 0 : Math.round(Math.sin(t * 2 + d.x) * 0.6 + 0.6);   // 0..1 px bob
  const look = held ? 0 : (Math.sin(t * 0.7 + d.y) > 0.6 ? 1 : Math.sin(t * 0.7 + d.y) < -0.6 ? -1 : 0);
  const lift = held ? 8 : 0;
  // movable marker: dashed ring on the floor
  ctx.save(); ctx.strokeStyle = d.c; ctx.globalAlpha = held ? 0.9 : 0.55; ctx.setLineDash([3, 3]);
  ctx.beginPath(); ctx.ellipse(d.x, d.y + 1, held ? 15 : 12, held ? 5 : 4, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
  if (held) { ctx.fillStyle = "rgba(0,0,0,.35)"; ctx.beginPath(); ctx.ellipse(d.x, d.y + 1, 10, 3, 0, 0, Math.PI * 2); ctx.fill(); }
  const ox = Math.round(d.x - 5 * DP), oy = Math.round(d.y - 12 * DP - lift - breathe);
  const p = (ax, ay, w, h, c) => R(ox + ax * DP, oy + ay * DP, w * DP, h * DP, c);
  p(4, 0, 2, 1, d.c);                                          // antenna
  p(1, 1, 8, 5, "#2b2f36"); p(2, 2, 6, 3, d.c2);               // round-ish head
  p(3, 3, 4, 1, "#1b2330"); p(4 + look, 3, 1, 1, "#ffffff"); p(5 + look, 3, 1, 1, "#ffffff");
  p(2, 6, 6, 4, "#2b2f36"); p(3, 6, 4, 3, d.c);                // body in its own colour
  p(1, 7, 1, 2, d.c2); p(8, 7, 1, 2, d.c2);
  p(3, 10, 1, 2, "#555b64"); p(6, 10, 1, 2, "#555b64");
  // little move hint above the head
  ctx.font = "9px monospace"; ctx.fillStyle = d.c; ctx.globalAlpha = held ? 1 : 0.6 + 0.4 * Math.sin(t * 3);
  ctx.fillText("✥", d.x - 4, oy - 3); ctx.globalAlpha = 1;
}
const FLOOR = { x0: 28, x1: 932, y0: 58, y1: 612 };          // inside the building
let drag = null;
function toCanvas(e) {
  const r = cv.getBoundingClientRect();
  return [(e.clientX - r.left) / CAM.z + CAM.x, (e.clientY - r.top) / CAM.z + CAM.y];      // screen -> world (camera)
}
function hitDeco(x, y, touch) {                              // deco only: worker agents are not in this list
  const pad = touch ? 10 : 0;                                // fingers are fatter than cursors
  for (let i = DECO.length - 1; i >= 0; i--) {
    const d = DECO[i];
    if (Math.abs(x - d.x) <= 14 + pad && y <= d.y + 6 + pad && y >= d.y - 34 - pad) return d;
  }
  return null;
}
// ---------- walkable network: top-left street + both corridors + the connector ----------
const STREET = { x0: 20, x1: 318, y0: 176, y1: 195 };
// corridor C1 starts at y 190 (overlaps the street) so the walk grid is connected
const WALK = [STREET, { x0: 20, x1: 940, y0: 190, y1: 233 }, { x0: 20, x1: 940, y0: 417, y1: 447 }, { x0: 20, x1: 940, y0: C3 - 15, y1: C3 + 15 },
              { x0: 464, x1: 496, y0: 197, y1: C3 + 15 }];
for (const rm of Object.values(ROOMS)) {                     // rooms are walkable too, entered only through their door
  WALK.push({ x0: rm.x + 8, x1: rm.x + rm.w - 8, y0: rm.y + 8, y1: rm.y + rm.h - 6 });
  WALK.push(rm.side === "top" ? { x0: rm.door - 9, x1: rm.door + 9, y0: rm.y - 16, y1: rm.y + 10 }
                              : { x0: rm.door - 9, x1: rm.door + 9, y0: rm.y + rm.h - 10, y1: rm.y + rm.h + 12 });
}
const CELL = 8, GW = W / CELL, GH = H / CELL;
function walkable(x, y) { return WALK.some(r => x >= r.x0 && x <= r.x1 && y >= r.y0 && y <= r.y1); }
const GRID = new Uint8Array(GW * GH);
for (let gy = 0; gy < GH; gy++) for (let gx = 0; gx < GW; gx++) GRID[gy * GW + gx] = walkable(gx * CELL + 4, gy * CELL + 4) ? 1 : 0;
function nearestCell(x, y) {
  let best = null, bd = 1e9;
  for (let i = 0; i < GRID.length; i++) if (GRID[i]) {
    const cx = (i % GW) * CELL + 4, cy = Math.floor(i / GW) * CELL + 4, d = (cx - x) ** 2 + (cy - y) ** 2;
    if (d < bd) { bd = d; best = i; }
  }
  return best;
}
function findPath(x0, y0, x1, y1) {                          // BFS on the 8px grid, then simplified to corner points
  const s = nearestCell(x0, y0), g = nearestCell(x1, y1);
  if (s === null || g === null) return [];
  const prev = new Int32Array(GRID.length).fill(-1); prev[s] = s;
  const q = [s];
  for (let h = 0; h < q.length && prev[g] < 0; h++) {
    const c = q[h], cx = c % GW, cy = Math.floor(c / GW);
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = cx + dx, ny = cy + dy, n = ny * GW + nx;
      if (nx < 0 || ny < 0 || nx >= GW || ny >= GH || !GRID[n] || prev[n] >= 0) continue;
      prev[n] = c; q.push(n);
    }
  }
  if (prev[g] < 0) return [];
  const cells = []; for (let c = g; c !== s; c = prev[c]) cells.push(c); cells.reverse();
  const pts = cells.map(c => [(c % GW) * CELL + 4, Math.floor(c / GW) * CELL + 4]);
  return pts.filter((p, i) => i === pts.length - 1 || !(pts[i - 1] && pts[i + 1] &&
    ((pts[i - 1][0] === p[0] && p[0] === pts[i + 1][0]) || (pts[i - 1][1] === p[1] && p[1] === pts[i + 1][1]))));
}

// ---------- SCOUT: the companion bot. Click / tap a path -> it walks there. Can also be dragged. ----------
const SCOUT_KEY = "jarvis_hq_scout_v1";
const scout = { id: "scout", name: "SCOUT", x: 60, y: 186, path: [], c: "#33e1c4", face: 1, marker: null };
try { const sv = JSON.parse(localStorage.getItem(SCOUT_KEY) || "null"); if (sv && walkable(sv[0], sv[1])) { scout.x = sv[0]; scout.y = sv[1]; } } catch (e) { }
function saveScout() { try { localStorage.setItem(SCOUT_KEY, JSON.stringify([Math.round(scout.x), Math.round(scout.y)])); } catch (e) { } }
function scoutGo(x, y) {
  scout.path = findPath(scout.x, scout.y, x, y);
  if (scout.path.length) scout.marker = { x: scout.path[scout.path.length - 1][0], y: scout.path[scout.path.length - 1][1], t: now() };
}
function stepScout(dt) {
  if (!scout.path.length || (drag && drag.d === scout)) return;
  const [tx, ty] = scout.path[0], dx = tx - scout.x, dy = ty - scout.y, d = Math.hypot(dx, dy), v = 80 * dt;
  if (Math.abs(dx) > 0.5) scout.face = dx > 0 ? 1 : -1;
  if (d <= v) { scout.x = tx; scout.y = ty; scout.path.shift(); if (!scout.path.length) saveScout(); }
  else { scout.x += dx / d * v; scout.y += dy / d * v; }
}
function drawScout() {
  const t = now() / 1000, held = drag && drag.d === scout, walking = scout.path.length > 0 && !held;
  if (scout.marker && now() - scout.marker.t < 1200 && walking) {   // where it is going
    const k = (now() - scout.marker.t) / 1200;
    ctx.strokeStyle = scout.c; ctx.globalAlpha = 1 - k; ctx.beginPath(); ctx.ellipse(scout.marker.x, scout.marker.y, 6 + k * 8, 3 + k * 3, 0, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
  }
  const lift = held ? 8 : 0, step = walking ? Math.floor(t * 9) % 2 : 0, bob = walking ? step : Math.round(Math.sin(t * 2.2) * 0.5 + 0.5);
  ctx.fillStyle = "rgba(0,0,0,.3)"; ctx.beginPath(); ctx.ellipse(scout.x, scout.y + 1, 9, 3, 0, 0, Math.PI * 2); ctx.fill();
  const ox = Math.round(scout.x - 5 * DP), oy = Math.round(scout.y - 14 * DP - lift - bob);
  const p = (ax, ay, w, h, c) => R(ox + ax * DP, oy + ay * DP, w * DP, h * DP, c);
  p(4, 0, 2, 1, Math.floor(t * 2) % 2 ? "#ffffff" : scout.c); p(4.5, 1, 1, 1, "#4a505c");   // blinking antenna
  p(1, 2, 8, 5, "#2b2f36"); p(2, 3, 6, 3, "#e8fbf7");
  p(3, 4, 4, 1, "#1b2330"); p(scout.face > 0 ? 5 : 3, 4, 1, 1, scout.c); p(scout.face > 0 ? 6 : 4, 4, 1, 1, scout.c);
  p(2, 7, 6, 1, scout.c); p(scout.face > 0 ? 1 : 8, 7, 1, 2, scout.c);                      // scarf
  p(2, 8, 6, 4, "#2b2f36"); p(3, 8, 4, 3, "#9aa7b4");
  p(1, 9 - (walking ? step : 0), 1, 2, "#c7cdd6"); p(8, 9 - (walking ? 1 - step : 0), 1, 2, "#c7cdd6");
  p(3, 12, 1, 2 - (walking ? step : 0), "#555b64"); p(6, 12, 1, 2 - (walking ? 1 - step : 0), "#555b64");
  ctx.font = "bold 8px monospace"; const tw = ctx.measureText(scout.name).width;
  R(scout.x - tw / 2 - 2, oy - 11, tw + 4, 9, "#0d2a26"); ctx.fillStyle = scout.c; ctx.fillText(scout.name, scout.x - tw / 2, oy - 4);
}

// ---------- birds: only in the green outside (two yards above the building + their trees) ----------
const YARDS = [{ x0: 8, x1: 312, y0: 14, y1: 168 }, { x0: 648, x1: 952, y0: 14, y1: 180 }];
const PERCH = [[[250, 52], [180, 102], [60, 142], [120, 60], [270, 140], [30, 100]],
               [[860, 42], [700, 102], [900, 132], [760, 60], [930, 80], [820, 160]]];
const birds = [];
[0, 0, 1, 1, 1].forEach((z, i) => {
  const p = PERCH[z][i % PERCH[z].length];
  birds.push({ z, x: p[0], y: p[1], tx: p[0], ty: p[1], mode: "perch", until: now() + 1500 + i * 900, peck: 0,
               col: ["#4a6fa5", "#a0522d", "#5b5b5b", "#c0392b", "#4a6fa5"][i] });
});
function stepBirds(dt) {
  const t = now();
  for (const b of birds) {
    if (b.mode === "perch") {
      b.peck = Math.floor(t / 260) % 5 === 0 ? 1 : 0;
      if (t > b.until) {
        const opts = PERCH[b.z].filter(p => p[0] !== b.tx || p[1] !== b.ty);
        const p = opts[Math.floor(Math.random() * opts.length)];
        b.tx = p[0]; b.ty = p[1]; b.sx = b.x; b.sy = b.y; b.k = 0; b.mode = "fly";
        b.dur = Math.max(0.8, Math.hypot(b.tx - b.x, b.ty - b.y) / 70);
      }
    } else {
      b.k = Math.min(1, b.k + dt / b.dur);
      const arc = Math.sin(b.k * Math.PI) * 26;                 // fly in an arc, never leaves its yard
      const y = YARDS[b.z];
      b.x = Math.max(y.x0, Math.min(y.x1, b.sx + (b.tx - b.sx) * b.k));
      b.y = Math.max(y.y0, Math.min(y.y1, b.sy + (b.ty - b.sy) * b.k - arc));
      b.face = b.tx >= b.sx ? 1 : -1;
      if (b.k >= 1) { b.mode = "perch"; b.until = t + 2500 + Math.random() * 5000; }
    }
  }
}
function drawBirds() {
  const t = now();
  for (const b of birds) {
    const x = Math.round(b.x), y = Math.round(b.y), f = b.face || 1;
    if (b.mode === "fly") {
      const up = Math.floor(t / 110) % 2;
      R(x - 2, y, 5, 2, b.col); R(x + 3 * f, y, 1, 1, "#f39c12");
      if (up) { R(x - 5, y - 3, 3, 2, b.col); R(x + 3, y - 3, 3, 2, b.col); } else { R(x - 5, y + 2, 3, 1, b.col); R(x + 3, y + 2, 3, 1, b.col); }
    } else {
      R(x - 2, y - 3 + b.peck, 5, 3, b.col); R(x + (f > 0 ? 2 : -3), y - 4 + b.peck * 2, 2, 2, b.col);
      R(x + (f > 0 ? 4 : -4), y - 3 + b.peck * 2, 1, 1, "#f39c12"); R(x - 1, y, 1, 1, "#e0b04a"); R(x + 1, y, 1, 1, "#e0b04a");
    }
  }
}

// ---------- Security trio: each guard has his own patrol. Tap one to select him (glowing ring), tap the floor to send him. ----------
const SPRINT = { until: -1e9 };
const SQUAD = {
  crack: -1e9, sel: null,
  members: [
    { role: "boss",  name: "BOSS",  x: 375, y: 172, P: 4.6, speed: 38, face: 1, bubble: "", bubbleUntil: 0, path: [], wp: 0, pause: 0,
      route: [[375, 172], [300, C1 + 6], [480, C1 + 6], [700, C1 + 6], [880, C1 + 6], [585, 172]] },
    { role: "stick", name: "STICK", x: 90, y: C2 + 6, P: 2.8, speed: 46, face: 1, bubble: "", bubbleUntil: 0, path: [], wp: 0, pause: 0,
      route: [[90, C2 + 6], [245, 500], [480, C2 + 6], [880, C2 + 6], [480, C3 + 6], [480, 750], [480, C2 + 6]] },
    { role: "sniff", name: "SNIFF", x: 60, y: 186, P: 2.8, speed: 50, face: 1, bubble: "", bubbleUntil: 0, path: [], wp: 0, pause: 0,
      route: [[60, 186], [300, 186], [135, 300], [355, 300], [480, C1 + 6], [605, 300]] },
  ],
};
const SQUAD_LINES = [
  "أهلاً يا معلم! عم نشم ريحة حريق بالكيبوردات... حدا عم يحاول ينام!",
  "الوضع تحت السيطرة 100%، العصا جاهزة والكرباج مشدود!",
  "ريحة تسريب كود أو ريحة كسل؟ خليهم يصحصحوا فوراً!",
  "كله عم يشتغل، وإذا حدا رمش عينه العصا بتحكي معه!",
];
let squadLine = -1;
function stepSquad(dt) {
  const t = now();
  for (const g of SQUAD.members) {
    if (drag && drag.d === g) { g.moving = false; continue; }
    if (!g.path.length) {
      g.moving = false;
      if (g.manual && t < g.manualUntil) continue;          // stays where Yamen sent him for a while
      g.manual = false;
      if (t < g.pause) { if (g.role === "sniff") g.face = Math.sin(t / 380) > 0 ? 1 : -1; continue; }
      g.wp = (g.wp + 1) % g.route.length;
      g.path = findPath(g.x, g.y, g.route[g.wp][0], g.route[g.wp][1]);
      if (!g.path.length) g.pause = t + 1500;
      continue;
    }
    const [tx, ty] = g.path[0], dx = tx - g.x, dy = ty - g.y, d = Math.hypot(dx, dy);
    const v = g.speed * dt * (t < SPRINT.until ? 1.8 : 1);
    if (Math.abs(dx) > 0.4) g.face = dx > 0 ? 1 : -1;
    g.moving = true;
    if (d <= v) { g.x = tx; g.y = ty; g.path.shift(); if (!g.path.length) { g.pause = t + 1500 + Math.random() * 2500; if (g.manual) g.manualUntil = t + 15000; } }
    else { g.x += dx / d * v; g.y += dy / d * v; }
  }
}
function selectGuard(g) {
  SQUAD.sel = SQUAD.sel === g ? null : g;
  if (SQUAD.sel) {
    say(g, "كيف الشغل معك؟", 1300);
    squadLine = (squadLine + 1 + Math.floor(Math.random() * (SQUAD_LINES.length - 1))) % SQUAD_LINES.length;
    setTimeout(() => say(g, SQUAD_LINES[squadLine], 4200), 1200);
    showHint("✅ " + g.name + " محدد: اكبس عالأرض ليمشي لهونيك");
  } else showHint("الحارس رجع عالدورية");
}
function orderGuard(g, x, y) {
  const path = findPath(g.x, g.y, x, y);
  if (!path.length) return false;
  g.path = path; g.manual = true; g.manualUntil = Infinity;
  g.marker = { x: path[path.length - 1][0], y: path[path.length - 1][1], t: now() };
  return true;
}
function drawGuard(g) {
  const t = now(), S = g.P, ox = Math.round(g.x - 7 * S), oy = Math.round(g.y - 17 * S);
  const p = (ax, ay, w, h, c) => { ctx.fillStyle = c; ctx.fillRect(Math.round(ox + ax * S), Math.round(oy + ay * S), Math.ceil(w * S), Math.ceil(h * S)); };
  const step = g.moving ? Math.floor(t / 140) % 2 : 0, f = g.face;
  const crackT = t - SQUAD.crack;
  if (SQUAD.sel === g) {                                     // glowing selection ring
    const pulse = 0.5 + 0.5 * Math.sin(t / 180);
    ctx.save(); ctx.strokeStyle = "#ffd27a"; ctx.lineWidth = 2; ctx.shadowColor = "#ffb347"; ctx.shadowBlur = 10 + pulse * 8;
    ctx.globalAlpha = 0.7 + pulse * 0.3; ctx.beginPath(); ctx.ellipse(g.x, g.y + 1, 6 * S, 1.9 * S, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
  }
  if (g.marker && t - g.marker.t < 1200) {
    const k = (t - g.marker.t) / 1200;
    ctx.strokeStyle = "#ffd27a"; ctx.globalAlpha = 1 - k; ctx.beginPath(); ctx.ellipse(g.marker.x, g.marker.y, 6 + k * 10, 3 + k * 4, 0, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
  }
  ctx.fillStyle = "rgba(0,0,0,.3)"; ctx.beginPath(); ctx.ellipse(g.x, g.y + 1, 5 * S, 1.3 * S, 0, 0, Math.PI * 2); ctx.fill();
  const suit = g.role === "boss" ? "#15171d" : g.role === "stick" ? "#1d2a4a" : "#2b3a2e";
  const plate = g.role === "boss" ? "#b9bec8" : "#c9ced6";
  // legs
  p(4, 14, 2, 3 - step * 0.6, "#0d0e12"); p(8, 14, 2, 3 - (g.moving ? 1 - step : 0) * 0.6, "#0d0e12");
  // body (boss is broad)
  if (g.role === "boss") { p(1, 7, 12, 7, "#0b0c10"); p(2, 7, 10, 6, suit); p(6, 8, 2, 4, "#e9e9e9"); p(6.5, 8, 1, 3, "#b01e1e"); p(3, 8, 2, 1, "#d4a531"); }
  else { p(2, 8, 10, 6, "#0b0c10"); p(3, 8, 8, 5, suit); p(6, 9, 2, 1, "#d4a531"); }
  // head
  p(3, 1, 8, 6, "#0b0c10"); p(4, 2, 6, 4, plate);
  if (g.role === "boss") { p(3.5, 3, 7, 1.6, "#000"); p(f > 0 ? 8.5 : 4.2, 3.2, 1, 0.5, "#9fe8ff"); p(5, 0.4, 4, 1, "#0b0c10"); }   // shades + flat-top
  else if (g.role === "stick") { p(3, 0.5, 8, 2, "#1d2a4a"); p(4, 4, 6, 1, "#1b2330"); p(5 + (f > 0 ? 1 : 0), 4, 1, 1, "#ff6a6a"); p(7 + (f > 0 ? 1 : 0), 4, 1, 1, "#ff6a6a"); }  // helmet
  else { p(4, 3.5, 6, 1.4, "#1b2330"); const look = f > 0 ? 2 : 0; p(4.5 + look, 3.7, 1.5, 1, "#7dff9b"); p(6.5 + look, 3.7, 1.5, 1, "#7dff9b"); p(9.5, -1, 0.8, 2.5, "#3a3f4a"); p(9.3, -1.6, 1.2, 0.8, Math.floor(t / 400) % 2 ? "#ff3030" : "#5a0d0d"); }
  // arms + props
  const hand = f > 0 ? 12 : 1;
  p(f > 0 ? 1 : 12, 8, 1.4, 4, plate); p(hand, 8, 1.4, 4, plate);
  if (g.role === "boss") {
    p(hand, 11, 1.4, 2, "#5a3a22");                                                 // whip handle
    ctx.strokeStyle = "#7a5130"; ctx.lineWidth = 2; ctx.beginPath();
    const hx = ox + (hand + 0.7) * S, hy = oy + 12.5 * S;
    if (crackT >= 0 && crackT < 450) {                                              // CRACK
      const k = crackT / 450; ctx.moveTo(hx, hy); ctx.quadraticCurveTo(hx + f * 26, hy - 30 + k * 20, hx + f * (46 - k * 10), hy - 6);
      ctx.stroke(); if (crackT < 160) { ctx.fillStyle = "#fff6a8"; ctx.font = "bold 11px monospace"; ctx.fillText("CRACK!", hx + f * 30 - 18, hy - 30); }
    } else { ctx.moveTo(hx, hy); ctx.quadraticCurveTo(hx + f * 4, hy + 10, hx - f * 2, hy + 16); ctx.stroke(); }
  } else if (g.role === "stick") {
    const tapNow = crackT > 600 && crackT < 1150 && Math.floor((crackT - 600) / 100) % 2 === 0;
    const sx = hand + 0.2, sy = tapNow ? 10 : 6;
    p(sx, sy, 1.2, 8, "#8a5a2b"); p(sx, sy, 1.2, 1, "#5a3a1a");                    // wooden bat
    if (tapNow) { ctx.fillStyle = "#f5e6b0"; ctx.font = "bold 9px monospace"; ctx.fillText("TOK", ox + sx * S - 6, g.y + 8); }
  } else {
    p(hand - (f > 0 ? 0.6 : 0), 9.5, 2, 3, "#222"); p(hand - (f > 0 ? 0.3 : -0.2), 10, 1.4, 1, Math.floor(t / 250) % 2 ? "#36f1ff" : "#0a4a55");   // scanner
  }
  ctx.font = "bold 8px monospace"; const tw = ctx.measureText(g.name).width;
  R(g.x - tw / 2 - 2, oy - 11, tw + 4, 9, "#2a0909"); ctx.fillStyle = "#ff9c6b"; ctx.fillText(g.name, g.x - tw / 2, oy - 4);
}
function hitSquad(x, y, touch) {
  const pad = touch ? 10 : 2;
  return SQUAD.members.find(g => Math.abs(x - g.x) <= 7 * g.P + pad && y <= g.y + 4 + pad && y >= g.y - 17 * g.P - pad) || null;
}
// ---------- pointer: pan / pinch / wheel + deco, SCOUT, guards. Worker agents are never hit-tested. ----------
const PTRS = new Map();
let gesture = null, lastTap = { t: 0, x: 0, y: 0 }, audioReady = false;
function unlockAudio() {                                     // mobile browsers need one touch before Web Audio may play
  if (audioReady) return;
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)();
    actx.resume();
    const b = actx.createBuffer(1, 1, 22050), src = actx.createBufferSource(); src.buffer = b; src.connect(actx.destination); src.start(0);
    audioReady = true;
  } catch (e) { }
}
function scr(e) { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
function deskAt(x, y) { return AG.find(a => !a.noDesk && Math.abs(x - a.desk[0]) < (a.big ? 50 : 38) && y > a.desk[1] - 55 && y < a.desk[1] + 6) || null; }
let hintT = 0;
function showHint(t) { const h = el("hint"); h.textContent = t; h.style.opacity = 1; clearTimeout(hintT); hintT = setTimeout(() => h.style.opacity = 0, 3500); }
cv.addEventListener("pointerdown", e => {
  unlockAudio();
  cv.setPointerCapture(e.pointerId);
  PTRS.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (PTRS.size === 2) {
    const [a, b] = [...PTRS.values()];
    gesture = { type: "pinch", d: Math.hypot(a.x - b.x, a.y - b.y) }; drag = null; return;
  }
  if (PTRS.size > 2) return;
  const [x, y] = toCanvas(e), touch = e.pointerType === "touch";
  const d = hitDeco(x, y, touch) || (hitScout(x, y, touch) ? scout : null);
  if (d) { if (d === scout) scout.path = []; drag = { d, id: e.pointerId, dx: d.x - x, dy: d.y - y }; gesture = null; return; }
  const g = hitSquad(x, y, touch);
  if (g) { gesture = { type: "guard", g, id: e.pointerId, sx: e.clientX, sy: e.clientY, moved: false, dx: g.x - x, dy: g.y - y }; return; }
  const wk = hitWorker(x, y, touch);
  if (wk) { gesture = { type: "worker", g: wk, id: e.pointerId, sx: e.clientX, sy: e.clientY, moved: false, x, y, dx: 0, dy: 0 }; return; }
  gesture = { type: "tap", id: e.pointerId, sx: e.clientX, sy: e.clientY, cx: CAM.x, cy: CAM.y, moved: false, x, y };
});
cv.addEventListener("pointermove", e => {
  if (PTRS.has(e.pointerId)) PTRS.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (gesture && gesture.type === "pinch" && PTRS.size >= 2) {
    const [a, b] = [...PTRS.values()], d = Math.hypot(a.x - b.x, a.y - b.y);
    const r = cv.getBoundingClientRect();
    zoomAt((a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top, d / (gesture.d || d)); gesture.d = d; return;
  }
  const [x, y] = toCanvas(e);
  if (drag && e.pointerId === drag.id) {
    drag.d.x = Math.max(FLOOR.x0 - 8, Math.min(FLOOR.x1 + 8, x + drag.dx));
    drag.d.y = Math.max(20, Math.min(FLOOR.y1, y + drag.dy)); return;
  }
  if (gesture && gesture.id === e.pointerId) {
    const mv = Math.hypot(e.clientX - gesture.sx, e.clientY - gesture.sy);
    if (gesture.type === "guard" && (gesture.moved || mv > 8)) {
      gesture.moved = true; const g = gesture.g; g.path = []; g.x = x + gesture.dx; g.y = y + gesture.dy; drag = { d: g, id: e.pointerId, guard: true, dx: gesture.dx, dy: gesture.dy };
      gesture = null; return;
    }
    if (gesture.type === "worker" && mv > 8) {
      const b = gesture.g; b.path = []; b.onArrive = null; b.mode = "held"; b.x = x; b.y = y; b.emo = "😲"; b.emoUntil = now() + 1500;
      drag = { d: b, id: e.pointerId, worker: true, dx: 0, dy: 0 }; gesture = null; return;
    }
    if (gesture.type === "tap" && (gesture.moved || mv > 7)) {
      gesture.moved = true; CAM.tx = null;
      CAM.x = gesture.cx - (e.clientX - gesture.sx) / CAM.z; CAM.y = gesture.cy - (e.clientY - gesture.sy) / CAM.z; clampCam();
    }
    return;
  }
  if (!e.buttons) cv.style.cursor = hitDeco(x, y) || hitScout(x, y) || hitWorker(x, y) ? "grab" : hitSquad(x, y) ? "pointer" : "default";
});
function handleTap(x, y) {
  const t = now(), dsk = deskAt(x, y);
  if (dsk && t - lastTap.t < 380 && Math.hypot(x - lastTap.x, y - lastTap.y) < 30) { lastTap.t = 0; doWhip(); return; }   // double-tap a desk = whip
  lastTap = { t, x, y };
  const g = SQUAD.sel;
  if (g) { if (walkable(x, y) && orderGuard(g, x, y)) return; showHint("🚫 ما بيقدر يوصل لهونيك"); return; }
  if (walkable(x, y)) scoutGo(x, y);
}
function endPointer(e) {
  PTRS.delete(e.pointerId);
  if (gesture && gesture.type === "pinch") { if (PTRS.size < 2) gesture = null; return; }
  if (drag && e.pointerId === drag.id) {
    const d = drag.d;
    if (drag.worker) {                                       // dropped agent: land, react to the room, walk back later
      if (!walkable(d.x, d.y)) { const c = nearestCell(d.x, d.y); d.x = (c % GW) * CELL + 4; d.y = Math.floor(c / GW) * CELL + 4; }
      const rk = roomAt(d.x, d.y);
      d.where = rk || "corridor"; d.mode = "visiting"; d.linger = now() + 12000;
      say(d, rk ? ROOM_LINES[rk] || "📍 وين أنا؟" : "🚶 بالممر... وين رايح؟", 3600);
      drag = null; return;
    }
    if (d === scout || drag.guard) {                         // land on the nearest walkable cell
      if (!walkable(d.x, d.y)) { const c = nearestCell(d.x, d.y); d.x = (c % GW) * CELL + 4; d.y = Math.floor(c / GW) * CELL + 4; }
      if (d === scout) saveScout(); else { d.manual = true; d.manualUntil = now() + 15000; d.path = []; }
    } else saveDeco();
    drag = null; return;
  }
  if (!gesture || gesture.id !== e.pointerId) return;
  const gs = gesture; gesture = null;
  if (e.type !== "pointerup" || gs.moved) return;
  if (gs.type === "guard") selectGuard(gs.g);
  else if (gs.type === "worker") handleTap(gs.x, gs.y);
  else handleTap(gs.x, gs.y);
}
cv.addEventListener("pointerup", endPointer);
cv.addEventListener("pointercancel", endPointer);
cv.addEventListener("wheel", e => { e.preventDefault(); const [sx, sy] = scr(e); zoomAt(sx, sy, e.deltaY < 0 ? 1.12 : 1 / 1.12); }, { passive: false });
document.addEventListener("pointerdown", unlockAudio, { once: true });

// ---------- room pills, bottom sheets ----------
document.querySelectorAll(".pill").forEach(p => p.onclick = () => {
  document.querySelectorAll(".pill").forEach(q => q.classList.toggle("focus", q === p));
  const k = p.dataset.room;
  if (k === "all") return fitView(false);
  const rm = ROOMS[k]; CAM.tx = viewFor(rm.x, rm.y - 28, rm.w, rm.h + 34, 12);
});
function sheet(id, on) {
  ["sheetAct", "sheetChat", "sheetFlow"].forEach(s2 => el(s2).classList.toggle("open", s2 === id ? (on == null ? !el(s2).classList.contains("open") : on) : false));
  el("openAct").classList.toggle("on", el("sheetAct").classList.contains("open"));
  el("openChat").classList.toggle("on", el("sheetChat").classList.contains("open"));
  el("openFlow").classList.toggle("on", el("sheetFlow").classList.contains("open"));
  if (el("sheetFlow").classList.contains("open")) {
    loadGpu().then(flowDraw); flowDraw();
    fetch("/api/model", { cache: "no-store" }).then(r => r.json()).then(b => { MODEL_NOW = b.label || b.provider || ""; flowDraw(); }).catch(() => { });
  }
  if (el("sheetAct").classList.contains("open")) { loadTrends(); loadAccounts(); loadStudio(); loadWaiting(); panel(); }
}
el("openAct").onclick = () => sheet("sheetAct");
el("openFlow").onclick = () => sheet("sheetFlow");

// ---------- pipeline map (n8n-style): Jarvis -> Script/Audio -> FORGE+RTX / Higgsfield -> Bob -> Approval ----------
const FLOW_NODES = [
  { id: "jarvis", label: "🧠 Jarvis", x: 20, y: 120, agents: ["jarvis", "jobs", "docs"] },
  { id: "maryam", label: "🎨 Maryam · Design", x: 20, y: 190, agents: [] },
  { id: "script", label: "✍️ Script / Audio", x: 150, y: 120, agents: ["architect", "motion", "arabic", "clipper"] },
  { id: "forge", label: "⚙️ FORGE + RTX 4070", x: 290, y: 60, agents: ["gpu"] },
  { id: "higgs", label: "📥 Higgsfield", x: 290, y: 180, agents: ["higgsfield"] },
  { id: "bob", label: "🛡️ Bob Auto-Fix", x: 430, y: 120, agents: ["sentry", "security", "warden"] },
  { id: "pub", label: "📤 Telegram / HQ Approval", x: 560, y: 120, agents: ["publisher"] },
];
const FLOW_EDGES = [["maryam", "script"], ["jarvis", "script"], ["script", "forge"], ["script", "higgs"], ["forge", "bob"], ["higgs", "bob"], ["bob", "pub"]];
const FLOW_HIT = {};
let MODEL_NOW = "";                                            // node id -> {at, state}
function flowNodeOf(agent) { return (FLOW_NODES.find(n => n.agents.includes(agent)) || {}).id; }
function flowHit(ev) {
  const id = flowNodeOf(ev.agent); if (!id) return;
  FLOW_HIT[id] = { at: Date.now(), state: ev.state, status: ev.status || "" };
  if (el("sheetFlow") && el("sheetFlow").classList.contains("open")) flowDraw();
}
function flowState(id) {
  if (id === "forge" && GPU) { if (GPU.node !== "up") return "down"; if (GPU.current || GPU.queued) return "active"; }
  if (id === "higgs" && GPU && GPU.higgs) { const hg = GPU.higgs; if (hg.locked) return "locked"; if (hg.web === "pulling") return "active";
    if (hg.web === "error") return "waiting"; }
  const h = FLOW_HIT[id]; if (!h) return "idle";
  if (Date.now() - h.at > 120000 && h.state === "active") return "idle";
  return h.state;
}
const FLOW_COL = { idle: "#3a4258", active: "#ffe066", waiting: "#ffb347", done: "#5dff9b", error: "#ff5a5a", down: "#ff5a5a", locked: "#8a6bff" };
function flowDraw() {
  const box = el("flowMap"); if (!box) return;
  const W = 720, H = 250, nw = 128, nh = 40, N = {};
  FLOW_NODES.forEach(n => N[n.id] = n);
  const edges = FLOW_EDGES.map(([a, b]) => {
    const A = N[a], B = N[b], x1 = A.x + nw, y1 = A.y + nh / 2, x2 = B.x, y2 = B.y + nh / 2, mx = (x1 + x2) / 2;
    let st = flowState(b);
    if (b === "forge" || a === "forge") st = GPU ? (GPU.node === "up" ? (st === "idle" ? "done" : st) : "down") : st;   // RTX edge: green up / red down
    const live = ["active", "waiting"].includes(st);
    return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${FLOW_COL[st] || FLOW_COL.idle}" stroke-width="${live ? 3 : 2}"${live ? ' class="flowLive"' : ""}/>`;
  }).join("");
  const nodes = FLOW_NODES.map(n => {
    const st = flowState(n.id), c = FLOW_COL[st] || FLOW_COL.idle, h = FLOW_HIT[n.id];
    const sub = n.id === "jarvis" && MODEL_NOW ? MODEL_NOW.slice(0, 22) : n.id === "maryam" ? "UI · series studio" :
                n.id === "forge" && GPU ? "RTX 4070 " + rtxState() + (GPU.node === "up" ? " · " + (GPU.gpu_load || "?") : "") :
                n.id === "higgs" && GPU && GPU.higgs ? "📥 Inbox " + ((GPU.higgs.waiting || 0) ? GPU.higgs.waiting + " · " : "") + webState(GPU.higgs) :
                h ? h.status.slice(0, 22) : st;
    return `<g><rect x="${n.x}" y="${n.y}" width="${nw}" height="${nh}" rx="9" fill="#121722" stroke="${c}" stroke-width="2"/>
      <text x="${n.x + nw / 2}" y="${n.y + 17}" text-anchor="middle" fill="#e8ecf4" font-size="11" font-weight="700">${esc(n.label)}</text>
      <text x="${n.x + nw / 2}" y="${n.y + 31}" text-anchor="middle" fill="${c}" font-size="9">${esc(sub)}</text></g>`;
  }).join("");
  const shield = `<g><rect x="${W - 210}" y="6" width="204" height="24" rx="12" fill="#0f1f17" stroke="#5dff9b"/>
    <text x="${W - 108}" y="22" text-anchor="middle" fill="#5dff9b" font-size="11" font-weight="700">Security Status: Locked 🔒</text></g>`;
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="direction:ltr;font-family:system-ui,sans-serif">${edges}${nodes}${shield}</svg>`;
  box.title = "Sandbox Filter ON · HQ key + LAN/Tailscale only · secrets masked in logs · Higgsfield via the local inbox, finished on the RTX 4070";
}
setInterval(() => { if (el("sheetFlow").classList.contains("open")) loadGpu().then(flowDraw); }, 30000);
el("openChat").onclick = () => { sheet("sheetChat"); setTimeout(() => el("askIn").focus(), 250); };
document.querySelectorAll("[data-close]").forEach(b => b.onclick = () => sheet(null, false));

// ---------- private key (from the Telegram /mobile link) for the CEO chat + queue picks ----------
let HQ_KEY = "";
try {
  const u = new URL(location.href), k = u.searchParams.get("key");
  if (k) { localStorage.setItem("jarvis_hq_key", k); u.searchParams.delete("key"); history.replaceState(null, "", u.pathname + (u.search || "")); }
  HQ_KEY = localStorage.getItem("jarvis_hq_key") || "";
} catch (e) { }
// Auto-heal a missing/stale key: the server only answers the trusted network (loopback/LAN/Tailscale), so ask it for the current key.
async function refreshKey() {
  try {
    const j = await (await fetch("/api/key", { cache: "no-store" })).json();
    if (j && j.key) { HQ_KEY = j.key; try { localStorage.setItem("jarvis_hq_key", j.key); } catch (e) { } }
  } catch (e) { }
  return HQ_KEY;
}
refreshKey();

// ---------- CEO chat ----------
// ---------- model switcher (same brain.json as the Jarvis app) + badge under each answer ----------
async function loadModel() { try { const b = await (await fetch("/api/model", { cache: "no-store" })).json(); if (b.provider) el("modelSel").value = b.provider; } catch (e) { } }
el("modelSel").onchange = async () => {
  const v = el("modelSel").value;
  try {
    const r = await (await fetch("/api/model", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY || "" }, body: JSON.stringify({ provider: v }) })).json();
    chatMsg("ai", r.error ? "⚠️ " + r.error : "🧠 النموذج الفعّال: " + (r.label || r.provider));
  } catch (e) { chatMsg("ai", "⚠️ ما قدرت غيّر النموذج"); }
  loadModel();
};
loadModel();
function modelBadge(d, j) {
  const m = String(j.model || ""), n = /deepseek/i.test(m) ? "DeepSeek" : /gemini/i.test(m) ? "Gemini " + (/pro/i.test(m) ? "Pro" : "Flash") :
    /claude/i.test(m) ? "Claude" : /qwen/i.test(m) ? "Local Qwen" : /nemotron/i.test(m) ? "Nemotron (free)" : m.split("/").pop();
  if (!n && !j.fallback) return;
  const s = document.createElement("div"); s.className = "muted"; s.style.cssText = "font-size:10px;margin-top:4px;opacity:.75";
  s.textContent = "🧠 " + (n || "?") + (j.fallback ? " · ↪ " + j.fallback : ""); d.appendChild(s);
}
function chatMsg(cls, text) { const d = document.createElement("div"); d.className = "msg " + cls; d.textContent = text; el("chatLog").appendChild(d); el("chatLog").scrollTop = 1e9; return d; }
el("askForm").onsubmit = async e => {
  e.preventDefault();
  const q = el("askIn").value.trim(); if (!q) return;
  el("askIn").value = ""; chatMsg("me", q);
  if (!HQ_KEY) await refreshKey();
  const w = chatMsg("ai wait", "⌛ جارفيس عم يفكّر...");
  say(bots.jarvis, "💬 " + q, 4000);
  try {
    let r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify({ message: q }) });
    if (r.status === 403) { await refreshKey(); r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify({ message: q }) }); }
    const j = await r.json();
    w.classList.remove("wait");
    w.textContent = r.status === 403 ? "🔐 المفتاح غلط أو قديم. افتح الرابط الجديد من /mobile." : (j.text || j.error || "؟");
    if (j.text) { say(bots.jarvis, j.text.slice(0, 60), 5000); modelBadge(w, j); }
  } catch (err) { w.classList.remove("wait"); w.textContent = "❌ ما في اتصال بالمقر: " + err; }
};

// ---------- Top 10 GTA trends (Yamen picks; key needed to queue) ----------
async function loadTrends() {
  if (DEMO) return;
  try {
    const t = await (await fetch("/api/trends", { cache: "no-store" })).json(), items = (t.items || []).slice(0, 10);
    el("trends").innerHTML = items.length ? items.map((it, i) => `<div class="trend"><div class="n">${i + 1}</div>
      <div class="t">${esc(it.title)}<small>${esc(it.src)}${it.score ? " · 👁 " + Number(it.score).toLocaleString() : ""}</small></div>
      <button data-id="${esc(it.id)}">✂️ قص</button></div>`).join("") : '<span class="muted">الرادار لسا ما لقى شي. بيتحدّث كل ساعتين.</span>';
    el("trends").querySelectorAll("button[data-id]").forEach(b => b.onclick = async () => {
      if (!HQ_KEY) { b.textContent = "🔐 /mobile"; return; }
      b.disabled = true; b.textContent = "⏳";
      try {
        const r = await fetch("/api/enqueue", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify({ id: b.dataset.id }) });
        const j = await r.json(); b.textContent = j.ok ? "✅" : "✖"; showHint(j.text || j.error || "");
      } catch (e) { b.textContent = "✖"; }
    });
  } catch (e) { el("trends").innerHTML = '<span class="muted">ما قدرت جيب القائمة.</span>'; }
}
setInterval(() => { if (el("sheetAct").classList.contains("open")) { loadTrends(); loadAccounts(); } }, 60000);
setTimeout(loadAccounts, 1500); setInterval(() => { if (!el("sheetAct").classList.contains("open")) loadAccounts(); }, 60000);   // studio wall screens need it too

// ---------- platform / account switcher (health from Bob's checks) + Higgs studio card ----------
let ACC_TAB = "gta", ACCS = null;
function okTxt(v) { return !v ? "—" : v.ok ? "✅ شغّال" : "❌ " + (v.why || "مش شغّال"); }
function renderAccounts() {
  const h = ACCS || {}, a = (h.accounts || {})[ACC_TAB] || {}, ig = a.instagram || {}, tt = a.tiktok, bot = (h.bots || {})[ACC_TAB === "niche" ? "bot2" : "bot1"], ars = h.arabic || {};
  const row = (k, v, fix) => `<div class="arow"><b>${k}</b><span>${esc(v)}${fix ? `<span class="fix">${esc(fix)}</span>` : ""}</span></div>`;
  el("accBox").innerHTML =
    row("Instagram", okTxt(ig) + (ig.user ? " · @" + ig.user : "") + (ig.live ? " · " + ig.live : ""), ig.ok ? "" : ig.fix) +
    (tt !== undefined && tt !== null ? row("TikTok", okTxt(tt), tt.ok ? "" : tt.fix) : "") +
    row(ACCTAB_BOT(), bot ? okTxt(bot) + (bot.name ? " · @" + bot.name : "") : "—", bot && !bot.ok && ACC_TAB === "niche" ? "TELEGRAM_BOT_TOKEN_2 بـ .env" : "") +
    row("📥 ريلز ناطرة كبستك", String(a.waiting || 0), "") +
    (ACC_TAB === "niche" && h.niche_ai ? row("🌌 أفكار بالطابور", (h.niche_ai.queue || 0) + (h.niche_ai.busy ? " · عم يتصنع: " + h.niche_ai.busy : "") +
      " · اليوم " + (h.niche_ai.today_rendered || 0), "") +
      `<button class="tab" id="nicheIdea" style="width:100%;margin-top:8px">🌌 فكرة "ماذا لو" جديدة (مجاني، محلي)</button>` : "") +
    (ACC_TAB === "arabic" ? row("🎭 أجزاء جاهزة", (ars.ready || 0) + " · مسلسلات " + (ars.arcs || 0) + (ars.rendering ? " · عم يترندر: " + ars.rendering : ""), "") +
      row("📥 Higgsfield (مجلد الاستلام)", (ars.higgs || {}).locked ? "🔒 مقفول (CLAUDE.md)" : WEB_TXT[(ars.higgs || {}).web] || "?",
          ((ars.higgs || {}).waiting ? (ars.higgs).waiting + " ناطرة · " : "") + ((ars.higgs || {}).web_msg || "")) +
      row("⚙️ RTX 4070", ({ ACTIVE: "نشط", READY: "جاهز", OFF: "مطفي (ما في ريندر عاللابتوب)" })[rtxState()] || "?", "") : "") +
    `<div class="muted" style="margin-top:6px">النشر بس بكبستك (زر بالتيليغرام أو بالمقر). آخر فحص من بوب: ${h.at ? hhmm(h.at) : "--:--"}</div>`;
  const hg = h.higgs || {};
  el("studioBox").innerHTML = hg.locked
    ? `🔒 <b>Higgsfield مقفول</b><br><span class="muted">${esc(hg.why || "")}</span><br><br>🎬 الاستوديو شغّال محلياً ومجاناً: ابعت <b>/generate_video فكرتك</b> بالتيليغرام (MoneyPrinterTurbo).`
    : "📥 مجلد الاستلام: <b>" + esc(WEB_TXT[hg.web] || "?") + "</b>" + ((hg.waiting || 0) ? " · " + hg.waiting + " ناطرة" : "") +
      " · ⚙️ RTX 4070: <b>" + rtxState() + "</b>";
}
document.addEventListener("click", async e => {
  if (!e.target || e.target.id !== "nicheIdea") return;
  if (!HQ_KEY) { showHint("🔐 افتح المقر من رابط /mobile"); return; }
  e.target.disabled = true; e.target.textContent = "⏳";
  try {
    const r = await fetch("/api/niche", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: "{}" });
    const j = await r.json(); showHint(j.text || j.error || ""); loadAccounts();
  } catch (err) { showHint("❌ " + err); }
});
document.addEventListener("click", async e => {           // Bob: scan / fix / log the bots
  const b = e.target && e.target.closest ? e.target.closest(".bobbtn") : null;
  if (!b) return;
  const act = b.dataset.bob, out = el("bobOut");
  out.textContent = "⏳ ...";
  try {
    if (act === "scan") {
      const j = await (await fetch("/api/bob/scan", { cache: "no-store" })).json();
      out.innerHTML = (j.bots || []).map(x => `${x.ok ? "✅" : "⚠️ الخطأ المكتشف:"} ${esc(x.label)}` +
        (x.ok ? "" : ` — <span style="color:#ffd27a">${esc(x.problem)}</span>`)).join("<br>") || "ما رجع شي.";
    } else if (act === "log") {
      const j = await (await fetch("/api/bob/log", { cache: "no-store" })).json();
      out.innerHTML = (j.log || []).length ? j.log.map(x =>
        `${x.fixed ? "✅" : "⚠️"} <b>${esc(x.label)}</b> · ${esc(String(x.at).slice(5, 16))}` +
        `<br>⚠️ الخطأ: ${esc(x.problem)}<br>✅ الإجراء: ${esc(x.action)}`).join('<hr style="border:0;border-top:1px solid #223">')
        : "السجل فاضي — ما صار أعطال بعد.";
    } else if (act === "fix") {
      if (!HQ_KEY) await refreshKey();
      let r = await fetch("/api/bob/fix", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: "{}" });
      if (r.status === 403) { await refreshKey(); r = await fetch("/api/bob/fix", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: "{}" }); }
      const j = await r.json();
      out.textContent = r.status === 403 ? "🔐 المفتاح غلط أو قديم." : (j.text || j.error || "تم");
      const bb = bots.sentry || bots.security || bots.jarvis; if (bb) say(bb, "🛠️ عم فحص وصلّح البوتات", 4000);
    }
  } catch (err) { out.textContent = "❌ " + err; }
});
document.addEventListener("click", async e => {           // ⚡ manual render for the selected account tab
  if (!e.target || e.target.id !== "renderNow") return;          // no key needed: the server only answers this PC / LAN / Tailscale
  const btn = e.target, acc = ["niche", "power"].includes(ACC_TAB) ? ACC_TAB : "gta";   // FROZEN acct3
  btn.disabled = true; btn.textContent = "⏳ عم بلّش...";
  try {
    const ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 8000);      // never hang on "⏳"
    const r = await fetch("/api/render/start", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY || "" },
                                                body: JSON.stringify({ account: acc }), signal: ctl.signal });
    clearTimeout(to);
    const j = await r.json(); showHint(j.text || j.error || "");
    say(bots[{ niche: "motion", arabic: "arabic", power: "gpu" }[acc] || "clipper"], j.ok ? "⚡ يلا، عم رندر!" : "🤔 " + (j.text || ""), 3500);
  } catch (err) { showHint("❌ " + err); }
  setTimeout(() => { btn.disabled = false; btn.textContent = "⚡ ابدأ ريندر الفيديو الآن"; }, 4000);
});
// ---------- publish buttons per project (GTA / Cyberpunk @cybe.rch): POST /api/publish = Yamen's tap ----------
const PUB_BTNS = { gta: [["gta", "🎮 نشر GTA"], ["skip", "❌"]],
                   niche: [["niche", "🚀 IG + TikTok"], ["nig", "📸 IG"], ["ntt", "🎵 TikTok"], ["redo", "❌ رفض"]],
                   arabic: [["arab", "🎭 IG + TikTok"], ["aig", "📸 IG"], ["att", "🎵 TikTok"], ["skip", "❌"]],
                   power: [["pboth", "🌍 تيك توك + إنستا"], ["ptt", "🚀 تيك توك"], ["pig", "📸 إنستغرام"], ["skip", "❌"]] };
async function loadWaiting() {
  if (DEMO) return;
  let w = {};
  try { w = await (await fetch("/api/waiting", { cache: "no-store" })).json(); } catch (e) { return; }
  for (const [acc, box, head] of [["gta", "pubGta", "🎮 مشروع GTA"], ["niche", "pubNiche", "🌌 مشروع Cyberpunk - @cybe.rch"],
                                 ["power", "pubPower", "👑 مشروع قواعد السلطة - آدم"]]) {  // FROZEN acct3: arabic removed
    const list = w[acc] || [];
    el(box).innerHTML = `<b>${head}</b>` + (list.length ? list.map(it =>
      `<div style="margin-top:8px"><div>${esc(it.title)}</div><div class="pipe">` +
      `<i class="watchbtn" data-qid="${esc(it.qid)}" style="cursor:pointer;border-color:#d4a531;color:#ffe3a1">▶️ شوف</i>` +
      PUB_BTNS[acc].map(([d, t]) => `<i class="pubbtn" data-qid="${esc(it.qid)}" data-dest="${d}" style="cursor:pointer">${t}</i>`).join("") +
      `</div></div>`).join("") : `<div class="muted" style="margin-top:6px">ما في شي ناطر.</div>`);
  }
}
document.addEventListener("click", async e => {
  const b = e.target && e.target.closest && e.target.closest(".pubbtn");
  if (!b) return;
  if (!HQ_KEY) { showHint("🔐 افتح المقر من رابط /mobile"); return; }
  b.textContent = "⏳";
  try {
    const ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 8000);
    const r = await fetch("/api/publish", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY },
                                           body: JSON.stringify({ qid: b.dataset.qid, dest: b.dataset.dest }), signal: ctl.signal });
    clearTimeout(to);
    const j = await r.json(); showHint(j.text || j.error || "");
  } catch (err) { showHint("❌ " + err); }
  setTimeout(loadWaiting, 2500);
});
setInterval(() => { if (el("sheetAct").classList.contains("open")) loadWaiting(); }, 15000);
document.addEventListener("click", e => {                // ▶️ watch the reel here (full screen) before publishing
  const b = e.target && e.target.closest && e.target.closest(".watchbtn");
  if (!b) return;
  const o = document.createElement("div");
  o.style.cssText = "position:fixed;inset:0;z-index:99999;background:rgba(0,0,0,.92);display:flex;align-items:center;justify-content:center";
  o.innerHTML = `<video src="/video/${encodeURIComponent(b.dataset.qid)}" controls autoplay playsinline style="max-width:100%;max-height:100%"></video>` +
    `<button type="button" style="position:fixed;top:10px;right:10px;width:40px;height:40px;border-radius:50%;border:1px solid #3a4258;background:#151a24;color:#fff;font-size:20px">✕</button>`;
  const close = () => o.remove();
  o.querySelector("button").onclick = close;
  o.addEventListener("click", ev => { if (ev.target === o) close(); });
  document.body.appendChild(o);
});
function ACCTAB_BOT() { return ACC_TAB === "niche" ? "🤖 بوت 2 (النيش)" : "🤖 بوت 1"; }    // account 3 reports through bot 1
// ---------- MOTION & SCRIPT STUDIO card: Qwen + both bots + pipeline (architect -> motion -> editor -> publish) ----------
const STAGES = [["architect", "📐 النص"], ["motion", "🎞️ الموشن"], ["editor", "🎬 المونتاج"], ["done", "📤 ناطر كبستك"]];
async function loadStudio() {
  if (DEMO) return;
  let s = {};
  try { s = await (await fetch("/api/studio", { cache: "no-store" })).json(); } catch (e) { return; }
  const row = (k, v) => `<div class="arow"><b>${k}</b><span>${esc(v)}</span></div>`;
  const pipe = j => `<div class="pipe">` + STAGES.map(([k, t], i) => {
    const at = STAGES.findIndex(x => x[0] === j.stage);
    return `<i class="${j.stage === k && k !== "done" ? "on" : (at > i || j.stage === "done") ? "ok" : ""}">${t}</i>`;
  }).join("") + `</div>`;
  const jobs = (s.jobs || []).slice(0, 3);
  el("motionBox").innerHTML =
    row("🧠 Qwen محلي", (s.llm_up ? "✅ شغّال" : "⚠️ مطفي (MPT بيكتب لحاله)") + " · " + (s.model || "")) +
    row("📐 المهندس النصي", (s.architect || {}).status || "ناطر فكرة") +
    row("🎞️ مخرج الموشن", (s.motion || {}).status || "ناطر نص") +
    row("📊 اليوم", String(s.today || 0) + " مهمة") +
    row("🧠 مخزن الأفكار", s.vault && s.vault.counts ? ((s.vault.counts.ready || 0) + " جاهزة · " + (s.vault.today || 0) + "/" +
        (s.vault.daily || 0) + " رندر اليوم") : "—") +
    (jobs.length ? jobs.map(j => `<div style="margin-top:8px"><b>${j.niche === "gta" ? "🎮" : "🌌"} ${esc((j.idea || "").slice(0, 60))}</b>` +
      (j.niche === "gta" ? "" : pipe(j)) +
      (j.hook ? `<div class="hookline">🪝 ${esc(j.hook)}</div>` : "") +
      (j.stage === "error" ? `<div class="muted">⚠️ ${esc(j.error || "")}</div>` : "") + `</div>`).join("")
      : `<div class="muted" style="margin-top:6px">ابعت /niche أو كبسة 🌌 بتبلّش الخط: المهندس ← الموشن ← المونتاج ← النشر (بكبستك بس).</div>`);
}
setInterval(() => { if (el("sheetAct").classList.contains("open")) loadStudio(); }, 8000);
async function loadAccounts() {
  if (DEMO) return;
  try { ACCS = await (await fetch("/api/accounts", { cache: "no-store" })).json(); } catch (e) { }
  renderAccounts();
}
document.querySelectorAll("#accTabs .tab").forEach(b => b.onclick = () => {
  ACC_TAB = b.dataset.acc;
  document.querySelectorAll("#accTabs .tab").forEach(x => x.classList.toggle("on", x === b));
  renderAccounts();
});

// ---------- Live Tasks & Missions board (polls /api/missions every 3 s) ----------
const STAGE_PCT = [[/download/i, 15], [/highlight/i, 40], [/render/i, 70], [/clip ready|done/i, 100]];
let MISSION = null;
function fmtDur(s) { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + "h " : "") + (h || m ? m + "m " : "") + x + "s"; }
function renderMission() {
  const m = MISSION; if (!m) return;
  const cur = m.current, cl = m.clipper || {}, st = cl.status || "";
  let pct = 0;
  if (cur) { for (const [rx, p] of STAGE_PCT) if (rx.test(st)) pct = p; pct = Math.max(pct, 5); }
  const mpt = /Rendering\.\.\. (\d+)%/.exec((m.studio || {}).status || "");
  el("m-src").textContent = cur ? ((cur.source ? "[" + cur.source + "] " : "") + (cur.title || cur.url)) :
    (mpt && (m.studio || {}).state === "active" ? "Studio (MPT): " + mpt[1] + "%" : "ما في شغل هلأ، ابعت رابط");
  if (!cur && mpt && (m.studio || {}).state === "active") pct = +mpt[1];
  const bar = el("m-bar"); bar.style.width = pct + "%"; bar.classList.toggle("run", !!cur || !!mpt);
  el("m-stage").textContent = (cur ? st + " · " + fmtDur(m.now - cur.started) : (cl.state === "done" ? "آخر واحد: " + st : "")) +
    (cl.artifact ? "  📁 " + cl.artifact : "");
  el("m-queue").textContent = (m.queue || 0) + " ناطرين" + (m.queue_items && m.queue_items.length ? " · " + m.queue_items[0] : "");
  el("m-slot").textContent = m.next_slot ? m.next_slot_label + " (in " + fmtDur(m.next_slot - Date.now() / 1000) + ") · " + (m.scheduled || 0) + " reels · 🖼 " + (m.next_img_slot_label || "") + ": " + (m.scheduled_images || 0) : "--";
  el("m-today").textContent = (m.today_rendered || 0) + " كليب · " + (m.today_posted || 0) + " منشور" + (m.today_failed ? " · " + m.today_failed + " فشل" : "");
}
async function pollMission() {
  if (DEMO) return;
  try { MISSION = await (await fetch("/api/missions", { cache: "no-store" })).json(); } catch (e) { }
  renderMission();
}
setInterval(pollMission, 3000); setInterval(() => { if (MISSION) { MISSION.now += 1; renderMission(); } }, 1000);
pollMission();

drawBackground();
resize();
panel();
setTimeout(() => showHint("اسحب للتنقل · قرّص للتكبير · اكبس حارس واختار وين يمشي"), 300);
DEMO ? demo() : connect();
loop();

// ---------- MARYAM Design Studio: 6 themes, surprise, lighting, command box, daily auto-refresh ----------
(function maryamStudio() {
  const panel = el("maryamPanel"); if (!panel) return;
  const out = el("maryamOut"), themesBox = el("maryamThemes");
  themesBox.innerHTML = MTHEMES.map((t, i) =>
    `<button class="mtbtn" data-mt="${i}" style="text-align:start;border:1px solid #3a2a44;background:#160f22;color:#f0e6f5;border-radius:9px;padding:7px 9px;cursor:pointer">${esc(t.name)}</button>`).join("");
  const openP = () => { panel.style.display = "block"; };
  const closeP = () => { panel.style.display = "none"; };
  el("maryamPill").onclick = () => { panel.style.display === "block" ? closeP() : openP(); };
  el("maryamClose").onclick = closeP;
  themesBox.querySelectorAll(".mtbtn").forEach(b => b.onclick = () => {
    applyMTheme(+b.dataset.mt, true); out.textContent = "✅ " + MTHEMES[+b.dataset.mt].name;
  });
  el("maryamSurprise").onclick = () => {
    const i = Math.floor(Math.random() * MTHEMES.length); applyMTheme(i, true);
    out.textContent = "🎲 " + MTHEMES[i].name;
  };
  el("maryamBright").oninput = e => setBright(+e.target.value);
  el("maryamMapEdit").onclick = () => {
    out.textContent = "🗺️ الغرف جزء من رسم المقر الثابت فما بتنسحب لحالها بعد. المتاح هلأ: الثيمات + سطوع الإضاءة، وعم نجهّز سحب الغرف.";
    say(MARYAM, "سحب الغرف لسا عم نجهّزه — جرّب الثيمات والإضاءة 🎨", 3600);
  };
  const KW = [
    [/blade|بليد|نوار|noir/i, 0], [/adam|آدم|لاكشري|luxury|سلطة|power|فخم/i, 1],
    [/cyber|سايبر|cyberpunk/i, 2], [/vice|فايس|gta|جي ?تي|نيون|neon/i, 3],
    [/stark|ستارك|hud|تكتيك|أزرق|blue/i, 4], [/cozy|هادئ|دافي|قهوة|ليل|midnight/i, 5],
  ];
  function doCmd() {
    const q = (el("maryamCmd").value || "").trim(); if (!q) return;
    el("maryamCmd").value = "";
    if (/أغمق|اغمق|غامق|dark|عتم/i.test(q)) { const v = Math.max(70, MT_BRIGHT - 12); el("maryamBright").value = v; setBright(v); out.textContent = "🌑 عتّمت الإضاءة."; return; }
    if (/أفتح|افتح|فاتح|light|نوّر|سطوع/i.test(q)) { const v = Math.min(130, MT_BRIGHT + 12); el("maryamBright").value = v; setBright(v); out.textContent = "☀️ زدت الإضاءة."; return; }
    for (const [re, i] of KW) if (re.test(q)) { applyMTheme(i, true); out.textContent = "✅ " + MTHEMES[i].name; return; }
    out.textContent = "ما فهمت الطلب تماماً. جرّبي: ثيم آدم · سايبر · بليد رانر · فايس · ستارك · هادئ · أغمق · أفتح.";
    say(MARYAM, "سجّلت طلبك 📝 بس وضّحيلي: ثيم آدم؟ سايبر؟ أغمق؟", 3600);
  }
  el("maryamSend").onclick = doCmd;
  el("maryamCmd").addEventListener("keydown", e => { if (e.key === "Enter") doCmd(); });
  // restore the saved theme, or Maryam redecorates with a fresh surprise each new day
  try {
    const today = new Date().toISOString().slice(0, 10), day = localStorage.getItem(MT_DAY), saved = localStorage.getItem(MT_KEY);
    if (day !== today) {
      const i = Math.floor(Math.random() * MTHEMES.length);
      try { localStorage.setItem(MT_DAY, today); } catch (e) { }
      applyMTheme(i, false);
      setTimeout(() => say(MARYAM, "🌅 صباح الخير! جدّدت ديكور المقر اليوم: " + MTHEMES[i].name, 4200), 4500);
    } else if (saved != null) applyMTheme(+saved, false);
  } catch (e) { }
})();

// ---------- Connectors dashboard: list + status (green/red) + reconnect + Add Connector ----------
(function connectors() {
  const card = el("connCard"); if (!card) return;
  async function load() {
    let d = {};
    try { d = await (await fetch("/api/connectors", { cache: "no-store" })).json(); }
    catch (e) { card.textContent = "❌ ما قدرت أجيب الموصّلات"; return; }
    const cs = d.connectors || [];
    card.innerHTML = cs.length ? cs.map(c => {
      const on = c.status === "connected";
      const dot = on ? '<span style="color:#49e07a">●</span>' : '<span style="color:#ff5c7a">●</span>';
      const detail = on ? (c.kind === "inbox" ? "📁 " + esc(c.inbox_path || "") : "MCP فعّال" + (c.mcp_url ? " · " + esc(c.mcp_url) : "")) : "غير متصل";
      const cookie = c.cookie_present ? " · 🔒 كوكيز ✓" : (c.cookie_path ? " · 🔒 مسار مفقود" : "");
      const re = on ? "" : `<i class="connbtn" data-conn="${esc(c.name)}" style="cursor:pointer;border-color:#d4a531;color:#ffe3a1">🔄 إعادة اتصال</i>`;
      return `<div style="margin-top:8px"><div>${dot} <b>${esc(c.name)}</b> <span class="muted" style="font-size:11px">(${esc(c.kind)} · ${esc(c.tier_mode)})</span></div>` +
        `<div class="muted" style="font-size:11px">${on ? "متصل" : "❌ غير متصل"} · ${detail}${cookie}</div>` +
        `<div class="pipe">${re}<i class="connrm" data-conn="${esc(c.name)}" style="cursor:pointer">🗑️ حذف</i></div></div>`;
    }).join("") : '<span class="muted">ما في موصّلات بعد. اكبس "إضافة موصّل".</span>';
  }
  document.addEventListener("click", async e => {
    const re = e.target.closest ? e.target.closest(".connbtn") : null;
    const rm = e.target.closest ? e.target.closest(".connrm") : null;
    if (re) {
      if (!HQ_KEY) await refreshKey(); re.textContent = "⏳";
      try { await fetch("/api/connectors/reconnect", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify({ name: re.dataset.conn }) }); } catch (e2) { }
      load(); return;
    }
    if (rm) {
      if (!HQ_KEY) await refreshKey();
      try { await fetch("/api/connectors/remove", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify({ name: rm.dataset.conn }) }); } catch (e2) { }
      load(); return;
    }
  });
  el("connAdd").onclick = () => { el("connModal").style.display = "flex"; };
  el("connClose").onclick = () => { el("connModal").style.display = "none"; };
  el("cSave").onclick = async () => {
    const name = el("cName").value.trim(); if (!name) { el("connOut").textContent = "لازم اسم المنصة."; return; }
    const body = { name, kind: el("cKind").value, mcp_url: el("cUrl").value.trim(), cookie_path: el("cCookie").value.trim(),
                   tier_mode: el("cTier").value, free_quota: el("cQuota").value ? parseInt(el("cQuota").value) : null };
    if (!HQ_KEY) await refreshKey();
    el("connOut").textContent = "⏳ عم حفظ...";
    try {
      let r = await fetch("/api/connectors/add", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify(body) });
      if (r.status === 403) { await refreshKey(); r = await fetch("/api/connectors/add", { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Key": HQ_KEY }, body: JSON.stringify(body) }); }
      const j = await r.json();
      el("connOut").textContent = r.status === 403 ? "🔐 المفتاح غلط أو قديم." : (j.ok ? "✅ انحفظ الموصّل" : ("❌ " + (j.error || "")));
      if (j.ok) { ["cName", "cUrl", "cCookie", "cQuota"].forEach(id => el(id).value = ""); el("connModal").style.display = "none"; load(); }
    } catch (e2) { el("connOut").textContent = "❌ " + e2; }
  };
  load();
  setInterval(() => { if (el("sheetAct").classList.contains("open")) load(); }, 20000);
})();
