// The page: a map made by the app, drawn as the game shows it, plus the tabs and copy buttons.
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const still = matchMedia('(prefers-reduced-motion: reduce)');

// small things
const top = $('.top'); const solid = () => top.classList.toggle('solid', scrollY > 40); addEventListener('scroll', solid, {passive: true}); solid();
const better = $('#better');
if (!still.matches && 'IntersectionObserver' in window) { better.classList.add('wait'); new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { better.classList.remove('wait'); o.disconnect(); } }, {threshold: .35}).observe(better); }
const tabs = $$('[role=tab]');
const choose = (t, focus) => { for (const x of tabs) { const on = x === t; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1; $('#' + x.getAttribute('aria-controls')).hidden = !on; } if (focus) t.focus(); };
tabs.forEach((t, i) => { t.onclick = () => choose(t); t.onkeydown = e => { const d = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (d) choose(tabs[(i + d + tabs.length) % tabs.length], true); }; });
if (/Linux|X11/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent)) choose($('#tab-lin'));
for (const b of $$('.copy')) b.onclick = async () => {
  const code = $('code', b.parentElement);
  try { await navigator.clipboard.writeText(code.textContent); b.textContent = 'Copied'; }
  catch { const r = document.createRange(); r.selectNodeContents(code); getSelection().removeAllRanges(); getSelection().addRange(r); b.textContent = 'Press Ctrl+C'; }
  setTimeout(() => b.textContent = 'Copy', 2000);
};

// the map
const RED = [240, 64, 95], BLUE = [61, 139, 255], hand = c => c ? BLUE : RED, css = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`, mix = (c, d, k) => c.map((v, i) => Math.round(v + (d[i] - v) * k));
const LANE = .62, SPEED = 15, FAR = 46, HALF = .235, DIR = [180, 0, 90, -90, 135, -135, 45, -45, 0]; // how far a note is turned on the screen, clockwise
const NAMES = {Standard: 'Standard', OneSaber: 'One Saber', NoArrows: 'No Arrows', '90Degree': '90°', '360Degree': '360°'}, LEVELS = {Hard: 'Hard', Expert: 'Expert', ExpertPlus: 'Expert+'};
const cv = $('#track'), g = cv.getContext('2d'), stage = $('#stage'), play = $('#play'), bar = $('#bar');
let D = null, L = null, mode = 'Standard', level = 'ExpertPlus', audio = null, playing = false, paused = false, silent = 9, last = 0, seen = true, W = 0, H = 0, yaw = 0;

const lowEdge = (list, t) => { let a = 0, b = list.length; while (a < b) { const m = a + b >> 1; list[m][0] < t ? a = m + 1 : b = m; } return a; };
function pick() {
  L = D.maps[mode][level] || Object.values(D.maps[mode])[0];
  // where the lanes point from each moment on
  let sum = 0; L.at = L.r.map(([t, r]) => [t, sum += r]);
}
const turnAt = t => { const i = lowEdge(L.at, t + 1e-4) - 1; return i < 0 ? 0 : L.at[i][1]; };
const now = () => audio && playing ? audio.currentTime : silent;

let F = 700, CX = 0, CY = 0, S0 = 0, C0 = 1;
function size() {
  const r = cv.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2); W = r.width; H = r.height; cv.width = W * d; cv.height = H * d; g.setTransform(d, 0, 0, d, 0, 0);
  const narrow = W <= 700; F = narrow ? W * 1.15 : Math.min(H * 1.2, W * .75); CX = W * (narrow ? .5 : W < 1000 ? .72 : .68); CY = narrow ? H * .6 : H * .35;
}
// a spot on the lanes that point `a` radians to the side, on the screen: [x, y, scale] or null behind the camera
function spot(x, y, z, a) {
  const s = Math.sin(a), c = Math.cos(a), X = x * c + z * s, Z = -x * s + z * c, vx = X * C0 - Z * S0, vz = X * S0 + Z * C0 + 3;
  if (vz < .35) return null; const k = F / vz; return [CX + vx * k, CY + (1.75 - y) * k, k];
}
function poly(p, fill, stroke, w = 1) { if (p.some(q => !q)) return; g.beginPath(); p.forEach((q, i) => i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1])); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = w; g.stroke(); } }
const glow = (group, t) => { // how bright a group of lights is, from the map's own light show
  const list = D.lights[group], i = lowEdge(list, t + 1e-4) - 1; if (i < 0) return [0, BLUE]; const [at, v] = list[i]; if (!v) return [0, BLUE];
  const kind = v > 4 ? v - 4 : v, c = v > 4 ? RED : BLUE, age = t - at; return [kind === 1 ? .55 : kind === 2 ? .5 + .5 * Math.exp(-age * 5) : Math.exp(-age * 2.2), c];
};
function lights(t) {
  const [b, bc] = glow(0, t), [r, rc] = glow(1, t), [ll, lc] = glow(2, t), [rl, rcx] = glow(3, t), [m, mc] = glow(4, t);
  const far = CY + 1.1 * F / 30, sky = g.createRadialGradient(CX, far, 0, CX, far, Math.max(W, H) * .55); sky.addColorStop(0, css(bc, .1 + .38 * b)); sky.addColorStop(1, css(bc, 0)); g.fillStyle = sky; g.fillRect(0, 0, W, H);
  g.globalCompositeOperation = 'lighter';
  for (const [k, c, side] of [[ll, lc, -1], [rl, rcx, 1]]) if (k > .02) for (let i = 0; i < 4; i++) {
    const a = side * (.32 + i * .2 + .1 * Math.sin(t * .8 + i * 1.7)), x = CX + side * W * .05, len = H * 1.1, gr = g.createLinearGradient(x, far, x + Math.sin(a) * len, far - Math.cos(a) * len);
    gr.addColorStop(0, css(c, .55 * k)); gr.addColorStop(1, css(c, 0)); g.strokeStyle = gr; g.lineWidth = 2.5; g.beginPath(); g.moveTo(x, far); g.lineTo(x + Math.sin(a) * len, far - Math.cos(a) * len); g.stroke();
  }
  if (r > .02) for (let i = 0; i < 5; i++) { const z = 40 - i * 6, k = F / z, w = 5.2 * k, turn = t * .25 + i * .22, p = [0, 1, 2, 3].map(q => { const a = turn + q * Math.PI / 2 + Math.PI / 4; return [CX + Math.cos(a) * w, CY - .6 * k + Math.sin(a) * w]; }); poly(p, null, css(rc, .3 * r * (1 - i * .12)), 1.6); }
  g.globalCompositeOperation = 'source-over';
  return [m, mc];
}
function floor(t, [m, mc]) {
  const a = turnAt(t + 1.2) * Math.PI / 180, end = [-1.25, 1.25];
  const near = -.4, p = [spot(end[0], 0, near, a), spot(end[0], 0, FAR, a), spot(end[1], 0, FAR, a), spot(end[1], 0, near, a)]; poly(p, '#14161ee6');
  for (let i = 0; i <= 4; i++) { const x = (i - 2) * LANE, A = spot(x, 0, near, a), B = spot(x, 0, FAR, a); if (A && B) { const gr = g.createLinearGradient(A[0], A[1], B[0], B[1]); gr.addColorStop(0, css(mix([70, 76, 92], mc, m), .85)); gr.addColorStop(1, css(mix([70, 76, 92], mc, m), .1)); g.strokeStyle = gr; g.lineWidth = i % 4 ? 1.2 : 2.6; g.beginPath(); g.moveTo(A[0], A[1]); g.lineTo(B[0], B[1]); g.stroke(); } }
  for (let b = Math.ceil((t - D.first) / D.beat); ; b++) { const z = (D.first + b * D.beat - t) * SPEED; if (z > FAR) break; const A = spot(-1.24, 0, z, a), B = spot(1.24, 0, z, a); if (A && B) { g.strokeStyle = `rgba(150,160,185,${.3 * (1 - z / FAR)})`; g.lineWidth = b % 4 ? 1 : 2; g.beginPath(); g.moveTo(A[0], A[1]); g.lineTo(B[0], B[1]); g.stroke(); } }
}
const X = x => (x - 1.5) * LANE, Y = y => .72 + y * .56;
function cube(n, z, a, alpha, size = HALF) {
  const [, x, y, c, d] = n, near = Math.min(1, Math.max(0, (FAR - z) / 18)), turn = DIR[d] * Math.PI / 180 * Math.min(1, near * 1.6), s = Math.sin(turn), k = Math.cos(turn), base = hand(c);
  const at = (u, v, w) => spot(X(x) + u * k + v * s, Y(y) - u * s + v * k, z + w, a), q = size, box = w => [at(-q, -q, w), at(q, -q, w), at(q, q, w), at(-q, q, w)], front = box(0), back = box(q * 2);
  if (front.some(p => !p) || back.some(p => !p)) return;
  g.globalAlpha = alpha * near;
  for (let i = 0; i < 4; i++) { const j = (i + 1) % 4; poly([front[i], front[j], back[j], back[i]], css(mix(base, [10, 10, 16], .55))); }
  g.lineJoin = 'round'; poly(front, css(mix(base, [10, 10, 16], .12)), css(mix(base, [255, 255, 255], .25)), Math.max(1, front[0][2] * .018));
  g.fillStyle = '#fff';
  if (d === 8) { const o = at(0, 0, -.01); if (o) { g.beginPath(); g.arc(o[0], o[1], o[2] * q * .36, 0, 7); g.fill(); } }
  else poly([at(-q * .68, q * .72, -.01), at(q * .68, q * .72, -.01), at(0, q * .14, -.01)], '#fff'); // the saber comes in at the flat side
  g.globalAlpha = 1;
}
function gone(n, age, a) { // a cut note: the slash and two halves flying off
  const [, x, y, c, d] = n, k = age / .24, turn = (DIR[d] || 0) * Math.PI / 180, dx = -Math.sin(turn), dy = -Math.cos(turn), base = hand(c), fade = 1 - k;
  const P = (u, v) => spot(X(x) + u, Y(y) + v, 0, a), len = .5 + k * .5, A = P(-dx * len, -dy * len), B = P(dx * len, dy * len); if (!A || !B) return;
  g.globalCompositeOperation = 'lighter'; g.lineCap = 'round'; g.strokeStyle = css(base, .5 * fade); g.lineWidth = 16 * fade + 2; g.beginPath(); g.moveTo(A[0], A[1]); g.lineTo(B[0], B[1]); g.stroke(); g.strokeStyle = `rgba(255,255,255,${fade})`; g.lineWidth = 3 * fade; g.stroke(); g.globalCompositeOperation = 'source-over';
  for (const side of [-1, 1]) { const ox = -dy * side * (.13 + k * .5) + dx * k * .35, oy = dx * side * (.13 + k * .5) + dy * k * .35 - k * k * .5, q = HALF * .85 * (1 - k * .5), w = q * .5, r = side * k * 1.4, cs = Math.cos(r), sn = Math.sin(r);
    const pt = (u, v) => { const e = dx * u - dy * v, f = dy * u + dx * v; return P(ox + e * cs - f * sn, oy + e * sn + f * cs); }; g.globalAlpha = fade * .85; poly([pt(-q, -w), pt(q, -w), pt(q, w), pt(-q, w)], css(mix(base, [10, 10, 16], .25))); g.globalAlpha = 1; }
}
function wall(w, t) {
  const [at, len, x, y, wide, high] = w, z0 = Math.max((at - t) * SPEED, -1.6), z1 = Math.min((at + len - t) * SPEED, FAR); if (z1 <= z0) return;
  const a = turnAt(at) * Math.PI / 180, x0 = (x - 2) * LANE, x1 = x0 + wide * LANE, y0 = y ? .1 + y * .56 : 0, y1 = Math.min(y0 + high * .56 + .1, 2.7), c = [255, 70, 90];
  const p = (u, v, z) => spot(u, v, z, a), f = [p(x0, y0, z0), p(x1, y0, z0), p(x1, y1, z0), p(x0, y1, z0)], b = [p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1)];
  for (const i of [0, 1, 2, 3]) poly([f[i], f[(i + 1) % 4], b[(i + 1) % 4], b[i]], css(c, .1), css(c, .5)); poly(f, css(c, .1), css(c, .95), 2);
}
function bomb(b, z, a) { const o = spot(X(b[1]), Y(b[2]), z, a); if (!o) return; const r = o[2] * .17; g.globalAlpha = Math.min(1, (FAR - z) / 14); g.fillStyle = '#3a3e4b'; g.beginPath(); for (let i = 0; i < 20; i++) { const q = i * Math.PI / 10, R = i % 2 ? r * .74 : r * 1.25; g.lineTo(o[0] + Math.cos(q) * R, o[1] + Math.sin(q) * R); } g.fill(); g.fillStyle = '#6a7082'; g.beginPath(); g.arc(o[0] - r * .2, o[1] - r * .2, r * .34, 0, 7); g.fill(); g.globalAlpha = 1; }
function arc(k, t) {
  const [t0, x0, y0, d0, t1, x1, y1, d1, c] = k; if (t1 < t || (t0 - t) * SPEED > FAR) return; const v = d => { const q = DIR[d] * Math.PI / 180; return d === 8 ? [0, 0] : [-Math.sin(q), -Math.cos(q)]; }, p = v(d0), q = v(d1), a = turnAt(t0) * Math.PI / 180, B = (a, b, c, d, u) => a * (1 - u) ** 3 + 3 * b * u * (1 - u) ** 2 + 3 * c * u * u * (1 - u) + d * u ** 3;
  g.beginPath(); let on = false; for (let i = 0; i <= 28; i++) { const u = i / 28, z = (t0 + (t1 - t0) * u - t) * SPEED; if (z < 0 || z > FAR) { on = false; continue; } const s = spot(B(X(x0), X(x0) + p[0] * 1.3, X(x1) - q[0] * 1.3, X(x1), u), B(Y(y0), Y(y0) + p[1] * 1.3, Y(y1) - q[1] * 1.3, Y(y1), u), z, a); if (!s) { on = false; continue; } on ? g.lineTo(s[0], s[1]) : g.moveTo(s[0], s[1]); on = true; }
  g.globalCompositeOperation = 'lighter'; g.strokeStyle = css(hand(c), .3); g.lineWidth = 9; g.stroke(); g.strokeStyle = css(mix(hand(c), [255, 255, 255], .4), .7); g.lineWidth = 2; g.stroke(); g.globalCompositeOperation = 'source-over';
}
function chain(k, t, a) { const [t0, x0, y0, d0, t1, x1, y1, n, c] = k, q = DIR[d0] * Math.PI / 180; for (let i = n - 1; i > 0; i--) { const u = i / (n - 1), z = (t0 + (t1 - t0) * u - t) * SPEED; if (z < 0 || z > FAR) continue; const mx = x0 - Math.sin(q) * u, my = y0 - Math.cos(q) * u, x = mx + (x1 - mx) * u, y = my + (y1 - my) * u; cube([0, x, y, c, 8], z, a, 1, HALF * .55); } }
function draw(t) {
  const to = turnAt(t + .35) * Math.PI / 180; S0 = Math.sin(yaw); C0 = Math.cos(yaw); yaw += (to - yaw) * (still.matches ? 1 : .07);
  g.fillStyle = '#0d0e13'; g.fillRect(0, 0, W, H); floor(t, lights(t));
  const end = t + FAR / SPEED, things = [];
  for (const w of L.w) if (w[0] < end && w[0] + w[1] > t - .1) things.push([Math.max(w[0], t), 0, w]);
  for (let i = lowEdge(L.b, t); i < L.b.length && L.b[i][0] < end; i++) things.push([L.b[i][0], 1, L.b[i]]);
  for (let i = lowEdge(L.n, t - .24); i < L.n.length && L.n[i][0] < end; i++) things.push([L.n[i][0], 2, L.n[i]]);
  for (const c of L.c) if (c[0] < end && c[4] > t) things.push([c[0] - .001, 3, c]);
  for (const a of L.a) arc(a, t);
  things.sort((a, b) => b[0] - a[0]);
  for (const [at, kind, o] of things) { const a = turnAt(at) * Math.PI / 180, z = (at - t) * SPEED; if (kind === 0) wall(o, t); else if (kind === 1) bomb(o, z, a); else if (kind === 3) chain(o, t, a); else if (at >= t) cube(o, z, a, 1); else gone(o, t - at, a); }
  bar.style.transform = `scaleX(${Math.min(t / D.length, 1)})`;
}
let wanted = 0;
function frame(at) {
  wanted = 0; const dt = Math.min((at - last) / 1000, .1); last = at;
  if (!playing && !paused) { silent += dt; if (silent > D.length) silent = 0; }
  draw(now()); if (seen && !document.hidden && (playing || !still.matches && !paused)) go();
}
const go = () => { if (!wanted && D) { wanted = requestAnimationFrame(frame); } }, once = () => { if (D && !wanted) draw(now()); };
const ICON = {play: 'M7 4l13 8-13 8z', pause: 'M6 4h4v16H6zM14 4h4v16h-4z'};
const shown = () => { $('path', play).setAttribute('d', playing ? ICON.pause : ICON.play); play.setAttribute('aria-label', playing ? 'Pause' : 'Play the map with sound'); };
play.onclick = async () => {
  if (!D) return;
  if (!audio) { audio = new Audio('demo.ogg'); if (!audio.canPlayType('audio/ogg; codecs=vorbis')) audio.src = 'demo.m4a'; audio.onended = () => { playing = false; silent = 0; audio.currentTime = 0; shown(); go(); }; audio.fresh = true; }
  if (playing) { silent = audio.currentTime; audio.pause(); playing = false; paused = true; shown(); return; }
  if (audio.fresh) { audio.currentTime = 0; audio.fresh = false; }
  try { await audio.play(); playing = true; paused = false; shown(); last = performance.now(); go(); } catch { $('#nowsub').textContent = 'The browser couldn’t play the sound.'; }
};
const buttons = () => {
  const make = (box, names, on, put) => $(box).replaceChildren(...names.map(([k, t]) => { const b = document.createElement('button'); b.textContent = t; b.setAttribute('aria-pressed', k === on); b.onclick = () => { put(k); pick(); buttons(); once(); $$(box + ' button').find(x => x.textContent === t).focus({preventScroll: true}); }; return b; }));
  make('#modes', Object.entries(NAMES).filter(([k]) => D.maps[k]), mode, k => mode = k); make('#levels', Object.entries(LEVELS).filter(([k]) => D.maps[mode][k]), level, k => level = k);
};
(async () => {
  D = await (await fetch('demo.json')).json(); pick(); buttons(); size(); new ResizeObserver(() => { size(); once(); }).observe(cv);
  new IntersectionObserver(e => { seen = e[0].isIntersecting; if (seen) { last = performance.now(); go(); } }).observe(stage);
  document.addEventListener('visibilitychange', () => { last = performance.now(); if (!document.hidden) go(); }); last = performance.now(); once(); go();
})().catch(() => { $('#deck').hidden = true; });
