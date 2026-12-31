// Small helpers every page uses.
export function h(tag, props, ...kids) {
  const svg = SVG.has(tag), el = svg ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.setAttribute('class', v);
    else if (k === 'style' && typeof v === 'object') for (const [a, b] of Object.entries(v)) el.style.setProperty(a, b);
    else if (!svg && k in el && !['list', 'form', 'width', 'height'].includes(k)) el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter(x => x != null && x !== false));
  return el;
}
export const fill = (el, ...kids) => el.replaceChildren(...kids.flat(9).filter(x => x != null && x !== false && x !== ''));
const SVG = new Set('svg g path rect circle line text polyline polygon defs linearGradient stop clipPath'.split(' '));
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export async function api(path, body, method) {
  const form = body instanceof FormData;
  const r = await fetch('api/' + path, body === undefined && !method ? undefined
    : {method: method || 'POST', body: form ? body : body === undefined ? undefined : JSON.stringify(body), headers: form || body === undefined ? {} : {'Content-Type': 'application/json'}})
    .catch(() => { throw new Error('The app isn’t answering. Is it still running?'); });
  if (!r.ok) {
    let m = `Something went wrong (${r.status}).`;
    try { const j = await r.json(); if (typeof j.detail === 'string') m = j.detail; } catch {}
    throw new Error(m);
  }
  return r.json();
}
let toastTimer;
export function toast(text, bad) {
  const t = $('#toast');
  t.textContent = text; t.className = 'on' + (bad ? ' bad' : '');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = '', prefs.toast * (bad ? 2000 : 1000));
}
// a question before something can't be undone. The browser's own box may be blocked where the app is shown inside another page, as on Colab
export const agree = ask => new Promise(done => {
  const box = h('dialog', {class: 'sure', onclose: () => { done(box.returnValue === 'yes'); box.remove(); }}, h('form', {method: 'dialog'}, h('p', null, ask), h('div', {class: 'row'}, h('button', {value: 'no', class: 'quiet', autofocus: true}, 'Cancel'), h('button', {value: 'yes', class: 'primary'}, 'Yes'))));
  document.body.append(box); box.showModal();
});
export const oops = e => { console.error(e); toast(e.message, true); };

export const clock = s => { s = Math.max(0, Math.round(s || 0)); const m = Math.floor(s / 60); return m >= 60 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}` : `${m}:${String(s % 60).padStart(2, '0')}`; };
// about how long, never more exact than it can be
export const about = s => s == null ? '' : s < 55 ? `~${Math.max(5, Math.ceil(s / 5) * 5)} s` : s < 3570 ? `~${Math.round(s / 60)} min` : s < 36000 ? (([a, b]) => `~${a} h${b ? ` ${b} min` : ''}`)((m => [Math.floor(m / 60), m % 60])(Math.round(s / (s < 7200 ? 300 : 600)) * (s < 7200 ? 5 : 10))) : s < 172800 ? `~${Math.round(s / 3600)} h` : `~${+(s / 86400).toFixed(1)} days`;
export const doneBy = s => { const t = new Date(Date.now() + s * 1000), days = Math.round((new Date(t).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5); return `done around ${t.toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit', ...(prefs.clock === 'auto' ? {} : {hourCycle: prefs.clock === '24' ? 'h23' : 'h12'})})}${days === 1 ? ' tomorrow' : days > 1 ? t.toLocaleDateString(undefined, {weekday: 'long'}).replace(/^/, ' on ') : ''}`; };
export const count = n => n == null ? '–' : n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e4 ? (n / 1e3).toFixed(1) + 'K' : Math.round(n).toLocaleString('en');
export const bytes = b => b == null ? '–' : b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';
// a tempo with as many decimals as it needs, three at most
export const tempo = b => String(+(+b).toFixed(3));
export const fix = (v, d = 1) => v == null || !isFinite(v) ? '–' : (+v).toFixed(d);
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const ago = t => { const s = Date.now() / 1000 - t; return s < 90 ? 'just now' : s < 3600 ? Math.round(s / 60) + ' min ago' : s < 86400 ? Math.round(s / 3600) + ' h ago' : new Date(t * 1000).toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'}); };
// the app's settings, filled in by prefs.js
export const prefs = {clock: 'auto', toast: 3.5};
export const store = {get(k, d) { try { return JSON.parse(localStorage.getItem('bsgen2.' + k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem('bsgen2.' + k, JSON.stringify(v)); } catch {} }};
export const starHue = s => s == null ? 'var(--dim)' : ['#3fb68b', '#3fb68b', '#3fb68b', '#3aa6c9', '#3aa6c9', '#3d8bff', '#6f7bff', '#6f7bff', '#a066f0', '#a066f0', '#d654b8', '#d654b8', '#f0405f'][clamp(Math.floor(s), 0, 12)];
export const star = s => h('span', {class: 'star', style: {'--c': starHue(s)}}, h('i'), fix(s, 1) + '★');

// One tooltip for the whole page: tipOn(el, () => content)
const tip = () => $('#tip');
export function tipAt(x, y, ...content) {
  const t = tip(); t.replaceChildren(...content.flat()); t.hidden = false;
  const r = t.getBoundingClientRect();
  t.style.left = clamp(x + 14, 8, innerWidth - r.width - 8) + 'px';
  t.style.top = (y + r.height + 20 > innerHeight ? y - r.height - 12 : y + 16) + 'px';
}
export const tipOff = () => { tip().hidden = true; };
export function tipOn(el, make) {
  el.addEventListener('pointermove', e => tipAt(e.clientX, e.clientY, make(e)));
  el.addEventListener('pointerleave', tipOff);
  return el;
}
export const tipRows = (title, rows) => [h('b', null, title), ...rows.map(([k, v, c]) => h('div', null, c && h('i', {style: {background: c}}), h('span', null, k), h('em', null, String(v))))];
export const icon = (d, size = 18) => h('svg', {viewBox: '0 0 24 24', width: size, height: size, class: 'icon', 'aria-hidden': 'true'}, h('path', {d}));
export const I = {play: 'M7 4l13 8-13 8z', pause: 'M6 4h4v16H6zM14 4h4v16h-4z', down: 'M12 3v12m-5-5l5 5 5-5M4 20h16', trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13', eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6z',
  redo: 'M4 12a8 8 0 108-8H7m0 0l4-4M7 4l4 4', plus: 'M12 5v14M5 12h14', full: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', dice: 'M5 5h14v14H5zM9 9h.01M15 15h.01M12 12h.01'};
// a delete button that asks once more before it does anything
export const sure = (label, go) => { const b = h('button', {class: 'quiet danger', 'aria-label': label, title: 'Delete', onclick: async () => {
  if (!b.dataset.sure) { b.dataset.sure = 1; b.append(' Delete?'); setTimeout(() => { delete b.dataset.sure; b.lastChild?.nodeType === 3 && b.lastChild.remove(); }, 3500); return; }
  try { await go(); } catch (e) { oops(e); } }}, icon(I.trash, 16)); return b; };
