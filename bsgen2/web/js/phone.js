// The page for phones and the Quest's browser. It stands on its own, so nothing of the big app has to load.
const $ = s => document.querySelector(s), main = $('#main');
function h(tag, props, ...kids) { const el = document.createElement(tag); for (const [k, v] of Object.entries(props || {})) { if (v == null || v === false) continue; if (k.startsWith('on')) el.addEventListener(k.slice(2), v); else if (k === 'class') el.className = v; else if (k in el) el[k] = v; else el.setAttribute(k, v); } el.append(...kids.flat(5).filter(x => x != null && x !== false && x !== '')); return el; }
const api = async (path, body) => { const form = body instanceof FormData, r = await fetch('api/' + path, body === undefined ? {} : {method: 'POST', body: form ? body : JSON.stringify(body), headers: form ? {} : {'Content-Type': 'application/json'}}).catch(() => { throw new Error('The computer isn’t answering. Is the app still open there?'); });
  if (!r.ok) { const e = new Error((await r.json().catch(() => ({}))).detail || 'That didn’t work.'); e.status = r.status; throw e; } return r.json(); };
const clock = s => `${Math.floor(s / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`, about = s => s < 90 ? `${Math.max(5, Math.round(s / 5) * 5)} s` : `${Math.round(s / 60)} min`, mb = b => `${Math.max(1, Math.round(b / 1e6))} MB`;
let D = null, song = null, yt = '', hard = 'hard', preset = 'balanced', busy = false, timer = null, said = '';

function pair(why) {
  clearTimeout(timer); D = null;
  const given = location.hash.slice(1).replace(/\D/g, ''); history.replaceState(null, '', location.pathname);
  const code = h('input', {type: 'text', inputMode: 'numeric', autocomplete: 'one-time-code', maxLength: 7, placeholder: '000 000', id: 'code', value: given}), note = h('p', {class: 'bad', role: 'alert'}, why || '');
  const go = async () => { try { await api('pair', {code: code.value}); load(); } catch (e) { note.textContent = e.message; } };
  main.replaceChildren(h('section', null, h('h1', null, 'Let this device in'), h('p', null, 'Type the code from the computer. It’s in the app under More, Settings, Phone and Quest.'), h('label', {for: 'code', class: 'sr'}, 'Code'), code, h('button', {onclick: go}, 'Connect'), note));
  code.onkeydown = e => { if (e.key === 'Enter') go(); }; if (given.length === 6) go();
}
async function add(file) {
  const f = new FormData(); f.append('file', file); song = {name: file.name, state: 'sending'}; yt = ''; draw();
  try { song = await api('songs', f); draw(); while (song && ['reading', 'timing'].includes(song.state)) { await new Promise(r => setTimeout(r, 900)); song = await api('songs/' + song.id); draw(); } if (song?.state === 'failed') { said = song.error; song = null; } } catch (e) { song = null; said = e.message; } draw();
}
async function make() {
  busy = true; said = ''; draw();
  try { await api('make', {song: song?.id, youtube: song ? null : yt, hard, preset}); song = null; yt = ''; said = 'It’s in the queue.'; await load(); } catch (e) { said = e.message; } busy = false; draw();
}
const STAGE = {queued: 'Waiting', listening: 'Listening to the song', rhythm: 'Writing the rhythm', mapping: 'Placing notes', lights: 'Making the lights', replay: 'Playing the map', saving: 'Saving', done: 'Done'};
function draw() {
  if (!D || document.activeElement?.matches('input[type=url],select')) return;
  const ready = song ? !['sending', 'reading'].includes(song.state) : /^https?:\/\/.+/.test(yt), at = scrollY, live = D.jobs.filter(j => ['queued', 'running'].includes(j.state)).reverse(), failed = D.jobs.find(j => j.state === 'failed');
  const pick = h('input', {type: 'file', id: 'file', class: 'sr', accept: '.mp3,.ogg,.egg,.wav,.flac,.m4a,.aac,.opus,audio/*', onchange: e => e.target.files[0] && add(e.target.files[0])}), link = h('input', {type: 'url', id: 'yt', placeholder: 'or paste a YouTube link', value: yt, 'aria-label': 'YouTube link', oninput: e => { yt = e.target.value.trim(); $('#go').disabled = !/^https?:\/\/.+/.test(yt); }, onblur: () => setTimeout(draw)});
  main.replaceChildren(...[
    h('section', null, h('h1', null, song ? song.title || song.name : 'Make a map'), song ? h('p', null, song.state === 'sending' ? 'Sending it to the computer…' : song.state === 'reading' ? 'Reading the song…' : [song.artist, song.seconds && clock(song.seconds), song.bpm && `${song.bpm} BPM`].filter(Boolean).join(' · ')) : null,
      pick, h('div', {class: 'row'}, h('label', {class: 'button quiet', htmlFor: 'file'}, song ? 'Another song' : 'Choose a song'), !song && link),
      h('h2', null, 'How hard?'), h('div', {class: 'picks'}, D.hard.map(x => h('button', {'aria-pressed': String(x.id === hard), onclick: () => { hard = x.id; draw(); }}, x.name))),
      h('label', {class: 'line', htmlFor: 'preset'}, 'Kind of map', h('select', {id: 'preset', onchange: e => { preset = e.target.value; e.target.blur(); }}, D.presets.map(p => h('option', {value: p.id, selected: p.id === preset}, p.label)))),
      h('button', {id: 'go', class: 'big', disabled: busy || !ready || D.training, onclick: make}, 'Make the map'), D.training && h('p', null, 'The computer is training a model. Maps can be made once it’s done.'), said && h('p', {role: 'status'}, said)),
    live.length > 0 && h('section', null, h('h2', null, 'In the making'), live.map(j => h('div', {class: 'job'}, h('div', null, h('b', null, j.title), h('small', null, j.state === 'queued' ? 'Waiting' : `${STAGE[j.stage]}${j.left != null ? `, about ${about(j.left)} left` : ''}`)), h('button', {class: 'quiet', onclick: () => api(`jobs/${j.id}/stop`, {}).then(load).catch(e => { said = e.message; draw(); })}, 'Stop'), h('div', {class: 'bar'}, h('i', {style: `width:${j.part * 100}%`}))))),
    failed && !live.length && h('section', null, h('p', {class: 'bad'}, `${failed.title}: ${failed.error}`)),
    h('section', null, h('h2', null, 'Your maps'), D.maps.length ? h('ul', null, D.maps.map(m => h('li', null, h('img', {src: `api/maps/${encodeURIComponent(m.name)}/cover`, alt: '', loading: 'lazy', onerror: e => { e.target.style.visibility = 'hidden'; }}), h('div', null, h('b', null, m.title), h('small', null, m.levels.map(l => `${l.label}${l.est ? ` ${l.est.toFixed(1)}★` : ''}`).join(' · '))), h('a', {class: 'button quiet', href: `api/maps/${encodeURIComponent(m.name)}/zip`, download: '', 'aria-label': `Download ${m.title}`}, mb(m.size))))) : h('p', null, 'Maps you make show up here.'))].filter(Boolean));
  scrollTo(0, at);
}
async function load() {
  clearTimeout(timer);
  try { const d = await api('state'), same = JSON.stringify(d) === JSON.stringify(D); D = d; if (!same || !main.firstChild) draw(); } catch (e) { if (e.status === 401) return pair(); if (!D) main.replaceChildren(h('section', null, h('p', {class: 'bad'}, e.message))); }
  timer = setTimeout(load, document.hidden ? 8000 : D?.jobs.some(j => ['queued', 'running'].includes(j.state)) ? 1500 : 5000);
}
if (/^#\d{6}$/.test(location.hash)) api('state').then(() => { history.replaceState(null, '', location.pathname); load(); }).catch(() => pair()); else load();
