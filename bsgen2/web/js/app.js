import {fill, $, $$, h, api, oops, about, bytes} from './lib.js';
import studio from './studio.js';
import map from './viewer.js';
import library from './library.js';
import replays from './replays.js';
import {models, train, system} from './lab.js';

const PAGES = {studio, map, library, replays, models, train, system};
export const app = {meta: null, job: null, listeners: new Set(), go: to => { location.hash = to; }};
let leave = null, turn = 0;

async function route() {
  const [name, ...rest] = location.hash.slice(1).split('/'), page = PAGES[name] ? name : 'studio', mine = ++turn;
  if (leave) { try { leave(); } catch (e) { console.error(e); } leave = null; }
  $$('#nav a').forEach(a => a.toggleAttribute('aria-current', a.hash === '#' + page));
  const root = h('div', {class: 'page ' + page});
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
      if (!['queued', 'running'].includes(j.state)) { app.following = null; gpu(); next(); break; }
    } catch (e) { if (/isn't in the list/.test(e.message)) { app.following = null; forget(app.job); break; } }
    await new Promise(r => setTimeout(r, 700));
  }
}
async function next() { const q = await api('jobs').catch(() => []); const j = q.filter(x => ['queued', 'running'].includes(x.state)).at(-1); if (j) follow(j.id); }
function chip(j) {
  const c = $('#chip'), on = ['queued', 'running'].includes(j.state);
  delete c.dataset.training; c.title = ''; c.className = j.state; c.style.setProperty('--p', j.part * 100 + '%');
  fill(c, h('span', null, on ? [h('b', null, j.left != null ? `${about(j.left)} left` : `${Math.round(j.part * 100)}%`), ' ', j.title] : j.state === 'done' ? `Ready: ${j.title}` : j.state === 'failed' ? `Failed: ${j.title}` : ''));
  c.hidden = j.state === 'stopped'; c.onclick = () => app.go(j.state === 'done' ? 'map/' + encodeURIComponent(j.result) : 'studio');
}
async function gpu() {
  const d = await api('system').catch(() => null); if (!d) return; app.device = d;
  const T = d.training, c = $('#chip');
  if (T && !app.following) { c.className = 'running'; c.style.setProperty('--p', 0); fill(c, h('span', null, h('b', null, `${about(T.left)} left`), ' Training')); c.hidden = false; c.title = T.name; c.onclick = () => app.go('train'); c.dataset.training = 1; }
  else if (c.dataset.training) { delete c.dataset.training; c.hidden = !app.following; }
  const g = $('#gpu'); fill(g, h('i', {class: d.cuda ? 'good' : 'warn'}), h('span', null, d.cuda ? d.name.replace(/NVIDIA |GeForce /g, '') : 'No graphics card'), h('small', null, d.cuda ? `${bytes(d.total - d.free)} of ${bytes(d.total)}` : 'slow, on the processor'));
}
(async () => {
  $('#chip').hidden = true;
  try { app.meta = await api('meta'); } catch (e) { fill($('#page'), h('div', {class: 'empty'}, h('h2', null, 'Can’t reach the app'), h('p', null, e.message))); return; }
  addEventListener('hashchange', route); route(); gpu(); next(); let beat = 0; setInterval(() => document.hidden || (++beat % 3 && !$('#chip').dataset.training) || gpu(), 5000);
})().catch(oops);
