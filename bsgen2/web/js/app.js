import {fill, $, $$, h, api, oops, about, bytes, store, prefs, toast} from './lib.js';
import {finished, awake} from './prefs.js';
import studio from './studio.js';
import map from './viewer.js';
import library from './library.js';
import replays from './replays.js';
import {models, train, system, gpuName} from './lab.js';
import more from './more.js';

const PAGES = {studio, map, library, replays, models, train, system, more};
export const app = {meta: null, job: null, listeners: new Set(), go: to => { location.hash = to; }};
let leave = null, turn = 0;

const first = () => prefs.home === 'last' ? store.get('page', 'studio') : prefs.home;
async function route() {
  const [name, ...rest] = location.hash.slice(1).split('/'), page = PAGES[name] ? name : PAGES[first()] ? first() : 'studio', mine = ++turn;
  if (leave) { try { leave(); } catch (e) { console.error(e); } leave = null; }
  $$('#nav a').forEach(a => a.toggleAttribute('aria-current', a.hash === '#' + page));
  if (page !== 'map') store.set('page', page);
  const root = h('div', {class: 'page ' + (page === 'more' ? 'whole-app' : page)});
  fill($('#page'), root); scrollTo(0, 0);
  try {
    const off = await PAGES[page](root, app, rest.map(decodeURIComponent));
    if (mine === turn) leave = off; else off?.();
  } catch (e) { if (mine === turn) fill(root, h('div', {class: 'empty'}, h('h2', null, 'This page couldn’t load'), h('p', null, e.message), h('button', {onclick: route}, 'Try again'))); }
}

// the job in progress is followed here, so it keeps going whatever page is open
const lines = {};
export function forget(j) { // its map was deleted
  if (!j || app.job?.id !== j.id) return;
  app.job = null; $('#chip').hidden = true; app.listeners.forEach(f => f(null));
}
export async function follow(id) {
  if (app.following === id) return;
  app.following = id; lines[id] ||= [];
  while (app.following === id) {
    try {
      const j = await api(`jobs/${id}?since=${lines[id].length}`);
      lines[id].push(...j.log); j.log = lines[id]; app.job = j;
      app.listeners.forEach(f => f(j)); chip(j);
      if (!['queued', 'running'].includes(j.state)) { app.following = null; ended(j); gpu(); next(); break; }
    } catch (e) { if (/isn't in the list/.test(e.message)) { app.following = null; forget(app.job); break; } }
    await new Promise(r => setTimeout(r, 700));
  }
}
function ended(j) {
  document.title = 'BSGen 2'; awake(false);
  if (j.state === 'stopped') return;
  const ok = j.state === 'done', to = ok ? 'map/' + encodeURIComponent(j.result) : 'studio';
  finished(ok ? 'Your map is ready' : 'A map failed', j.title, ok, to);
  if (ok && prefs.openmap && $('.page.studio')) app.go(to);
}
async function next() { const q = await api('jobs').catch(() => []); const j = q.filter(x => ['queued', 'running'].includes(x.state)).at(-1); if (j) follow(j.id); }
function chip(j) {
  const c = $('#chip'), on = ['queued', 'running'].includes(j.state);
  if (on) { awake(true); document.title = prefs.title ? `${Math.round(j.part * 100)}% · BSGen 2` : 'BSGen 2'; }
  delete c.dataset.training; c.title = ''; c.className = j.state; c.style.setProperty('--p', j.part * 100 + '%');
  fill(c, h('span', null, on ? [h('b', null, j.left != null ? `${about(j.left)} left` : `${Math.round(j.part * 100)}%`), ' ', j.title] : j.state === 'done' ? `Ready: ${j.title}` : j.state === 'failed' ? `Failed: ${j.title}` : ''));
  c.hidden = j.state === 'stopped'; c.onclick = () => app.go(j.state === 'done' ? 'map/' + encodeURIComponent(j.result) : 'studio');
}
async function gpu() {
  const d = await api('system?sizes=0').catch(() => null); if (!d) return; app.device = d;
  const T = d.training, c = $('#chip');
  if (T && !app.following) { c.className = 'running'; c.style.setProperty('--p', 0); fill(c, h('span', null, h('b', null, `${about(T.left)} left`), ' Training')); c.hidden = false; c.title = T.name; c.onclick = () => app.go('train'); c.dataset.training = 1; awake(true); if (prefs.title) document.title = 'Training · BSGen 2'; }
  else if (c.dataset.training) {
    const t = await api('train').catch(() => null); if (!t || t.running) return; // between two steps
    delete c.dataset.training; c.hidden = !app.following; if (!app.following) { document.title = 'BSGen 2'; awake(false); }
    const s = t.auto?.state; if (s !== 'stopped') finished(s === 'failed' || t.code ? 'Training stopped with an error' : 'Training is done', 'The Train page shows how it went.', !(s === 'failed' || t.code), 'train');
  }
  const g = $('#gpu'); fill(g, h('i', {class: d.cuda || d.chip?.use ? 'good' : 'warn'}), h('span', null, d.cuda ? d.name.replace(/NVIDIA |GeForce /g, '') : d.chip ? `${gpuName(d.chip)} GPU` : 'No graphics card'), h('small', null, d.cuda ? `${bytes(d.total - d.free)} of ${bytes(d.total)}` : d.chip ? d.chip.use ? 'makes the notes' : 'not used, see System' : 'slow, on the processor'));
}
addEventListener('keydown', e => {
  if (!prefs.keys || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.('input,select,textarea,[contenteditable]')) return;
  if (e.key === '/') { const s = $('#page input[type=search]'); if (s) { e.preventDefault(); s.focus(); } return; }
  const a = /^[1-9]$/.test(e.key) && $$('#nav a')[e.key - 1]; if (a) location.hash = a.hash;
});
(async () => {
  $('#chip').hidden = true;
  try { app.meta = await api('meta'); document.documentElement.classList.toggle('colab', !!app.meta.colab); } catch (e) { fill($('#page'), h('div', {class: 'empty'}, h('h2', null, 'Can’t reach the app'), h('p', null, e.message))); return; }
  addEventListener('hashchange', route); route(); const said = store.get('said', null); if (said) { localStorage.removeItem('bsgen2.said'); toast(said); } gpu(); next(); let beat = 0; setInterval(() => { const busy = $('#chip').dataset.training; if (busy || !document.hidden && ++beat % 3 === 0) gpu(); }, 5000);
})().catch(oops);
