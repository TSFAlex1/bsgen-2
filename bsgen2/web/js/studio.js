import preview from './preview.js';
import {fill, $, h, api, toast, oops, clock, about, fix, tempo, store, clamp, star, starHue, icon, I, prefs} from './lib.js';
import {wave} from './charts.js';
import {simpleBar} from './prefs.js';
import {app as _app, follow, forget} from './app.js';
import * as many from './batch.js';
import mapperPick from './mappers.js';
import night from './night.js';
import names, {line} from './names.js';
import myLevel from './level.js';

// what simple mode asks instead of stars and settings
const HARD = [['relaxed', 'Relaxed', ['Easy', 'Normal'], 'For your first weeks in the game.'], ['medium', 'Medium', ['Normal', 'Hard'], 'For players who know the basics.'], ['hard', 'Hard', ['Hard', 'Expert'], 'For players who finish most Hard maps.'],
  ['veryhard', 'Very hard', ['Expert', 'ExpertPlus'], 'For players who are used to Expert.'], ['all', 'All five', ['Easy', 'Normal', 'Hard', 'Expert', 'ExpertPlus'], 'Something for everyone. Takes the longest.']];
const AUDIO = '.mp3,.ogg,.egg,.wav,.flac,.m4a,.aac,.opus,.wma,.aiff,audio/*';
export default async function studio(root, app) {
  const {meta} = app, defs = Object.fromEntries(meta.groups.flatMap(g => g.items).map(i => [i.key, i]));
  const S = {values: store.get('settings', {}), levels: store.get('levels', null), song: app.song || null, batch: app.batch || null, yt: app.yt || '', cover: null, preset: store.get('preset', 'balanced')};
  if (!S.levels) S.levels = meta.difficulties.map((d, i) => ({name: d.name, on: i > 1, stars: d.stars, auto: false, njs: null, offset: null}));
  const simple = prefs.simple, how = () => HARD.find(x => x[0] === store.get('howhard', 'hard')) || HARD[2];
  const fromHow = () => { S.levels = meta.difficulties.map(d => ({name: d.name, on: how()[2].includes(d.name), stars: d.stars, auto: true, njs: null, offset: null})); };
  if (simple) { S.values = {}; S.preset = 'balanced'; fromHow(); } // the settings of the full studio stay as they were left
  const save = () => { if (simple) return; store.set('settings', S.values); store.set('levels', S.levels); store.set('preset', S.preset); };
  const value = k => S.values[k] ?? defs[k].default;
  // automatic stars are known once the song was heard, and keep in order around the ones set by hand (as songstars.fill does)
  const starsOf = l => {
    const s = S.song?.stars?.[l.name], at = S.levels.findIndex(x => x.name === l.name), set = x => x.on && !x.auto && x.name !== l.name;
    if (!l.auto) return l.stars; if (s == null) return null;
    const low = Math.max(1, ...S.levels.slice(0, at).filter(set).map(x => x.stars + .5)), high = Math.min(15, ...S.levels.slice(at + 1).filter(set).map(x => x.stars - .5));
    return low <= high ? clamp(s, low, high) : (low + high) / 2;
  };
  const starTag = l => l.auto && starsOf(l) == null ? h('span', {class: 'star', style: {'--c': 'var(--dim)'}}, h('i'), 'Auto') : star(starsOf(l));
  const njsFor = s => meta.njs[clamp(Math.round(s * 2), 0, 32)];

  // song
  const songBox = h('section', {class: 'song'});
  const pickFile = h('input', {type: 'file', accept: AUDIO, id: 'song-file', multiple: true, class: 'sr', onchange: e => { loadAll([...e.target.files]); e.target.value = ''; }});
  const batchOn = B => { S.batch = app.batch = B; if (B) { S.song = app.song = null; S.yt = app.yt = ''; } drawSong(); drawLevels(); summary(); };
  const redrawBatch = () => { if (root.isConnected && S.batch === app.batch) { drawSong(); summary(); } };
  function loadAll(files) {
    const songs = files.filter(f => !/\.zip$/i.test(f.name)); if (files.length === 1) return load(files[0]); if (!songs.length) return;
    if (songs.length > 100) { toast('100 songs at a time are the most.', true); songs.length = 100; }
    const B = many.fromFiles(songs, () => redrawBatch(), value('lookup')); batchOn(B);
  }
  async function readList(e) {
    const b = e.currentTarget; b.disabled = true; b.textContent = 'Reading…'; try { batchOn(await many.fromList(S.yt)); } catch (x) { oops(x); b.disabled = false; b.textContent = 'Use the playlist'; }
  }
  // these belonged to the last song
  function nextSong() {
    const old = ['title', 'artist', 'bpm', 'offset_ms', 'follow_parts'].filter(k => S.values[k] != null); S.cover = null; coverIn.value = '';
    if (old.length) { old.forEach(k => delete S.values[k]); save(); drawGroups(); }
  }
  async function load(file) {
    if (/\.zip$/i.test(file.name)) { const f = new FormData(); f.append('file', file); try { const r = await api('library', f); app.go('map/' + encodeURIComponent(r.name)); } catch (e) { oops(e); } return; }
    const f = new FormData(); f.append('file', file); nextSong();
    S.song = {name: file.name, state: 'sending'}; S.yt = app.yt = ''; drawSong();
    try { S.song = app.song = await api(`songs?look=${value('lookup')}`, f); drawSong(); listen(); } catch (e) { S.song = app.song = null; drawSong(); oops(e); }
  }
  async function listen() {
    const id = S.song.id;
    while (S.song?.id === id && (['reading', 'timing'].includes(S.song.state) || S.song.names === 'looking') && root.isConnected) {
      await new Promise(r => setTimeout(r, 600));
      try { S.song = app.song = await api('songs/' + id); } catch (e) { S.song = app.song = null; oops(e); }
      drawSong(); drawLevels(); summary();
    }
  }
  // YouTube refuses some downloads until someone is signed in
  function ytLogin(id, open) {
    const said = h('p', {class: 'dim', 'aria-live': 'polite'}), list = h('div', {class: 'ytpick', role: 'radiogroup', 'aria-label': 'YouTube login'}); let found = null, now = null;
    const file = h('input', {type: 'file', accept: '.txt,text/plain', class: 'sr', id, onchange: async () => {
      if (!file.files[0]) return;
      const f = new FormData(); f.append('file', file.files[0]); file.value = '';
      try { now = await api('youtube/cookies', f); draw(); } catch (e) { oops(e); }
    }});
    const STATE = {ready: 'signed in', locked: 'can’t be read', out: 'not signed in'};
    function draw() {
      const here = found || [], best = here.find(b => b.state === 'ready'), names = {auto: 'Auto', none: 'Off', file: 'cookies.txt', safari: 'Safari', ...Object.fromEntries(here.map(b => [b.id, b.name]))};
      const one = (v, note) => h('label', null, h('input', {type: 'radio', name: id + '-use', value: v, checked: now.use === v, onchange: async () => { try { now = await api('youtube', {use: v}); } catch (e) { oops(e); } draw(); }}), h('span', null, names[v] || v[0].toUpperCase() + v.slice(1), note && h('small', null, note)));
      fill(list, one('auto', !found ? 'looking…' : best ? best.name : 'none found'), here.map(b => one(b.id, STATE[b.state])), now.use === 'file' && one('file', 'added'), !['auto', 'none', 'file', ...here.map(b => b.id)].includes(now.use) && one(now.use), one('none'));
      const pick = here.find(b => b.id === now.use), locked = 'Windows keeps this browser’s logins from other programs. Sign in to YouTube in Firefox instead, or add a cookies.txt.';
      fill(said, _app.meta.colab && now.use === 'auto' ? 'Colab can’t see the browser on your computer. If YouTube wants a sign-in, add a cookies.txt, or add the song as a file.' : now.use === 'file' ? 'Your cookies.txt is set up. Only its YouTube lines were kept, on this computer.' : now.use === 'none' ? 'Videos that need a sign-in won’t work.'
        : now.use === 'auto' ? (!found ? 'Looking for a browser that’s signed in to YouTube…' : best ? `Uses your YouTube login from ${best.name}.` : here.some(b => b.state === 'locked') ? `${here.filter(b => b.state === 'locked').map(b => b.name).join(' and ')} can’t be read by other programs. Sign in to YouTube in Firefox and close it once, or add a cookies.txt.` : 'No browser here is signed in to YouTube. Sign in with Firefox and close it once, or add a cookies.txt.')
        : pick?.state === 'locked' ? locked : pick?.state === 'out' ? `${pick.name} isn’t signed in to YouTube. Sign in there, close it once, then look again.` : `Uses your YouTube login from ${names[now.use] || now.use}.`);
    }
    async function look() {
      found = null;
      try { now = await api('youtube'); draw(); found = await api('youtube/browsers'); draw(); }
      catch (e) { fill(said, 'The app has to be restarted after its update. Close its window and start it again.'); }
    }
    const box = h('details', {class: 'ytlogin', open, ontoggle: () => { if (box.open && !now) look(); }}, h('summary', null, 'YouTube login'), list,
      h('div', {class: 'row'}, h('button', {class: 'quiet', onclick: look}, 'Look again'), file, h('label', {class: 'quiet button', for: id}, 'Add a cookies.txt')), said,
      h('p', {class: 'dim'}, 'It’s only used if YouTube asks for a sign-in. YouTube can suspend accounts used for downloads, so a spare account is safer.'));
    return box;
  }
  function drawSong() {
    if (S.batch) { songBox.classList.remove('empty-song'); return many.draw(songBox, S.batch, {change: () => { drawSong(); summary(); }, close: () => batchOn(null)}); }
    const s = S.song;
    songBox.classList.toggle('empty-song', !s);
    if (!s) {
      const list = h('button', {class: 'big', hidden: !many.listOf(S.yt), onclick: readList}, 'Use the playlist'), yt = h('input', {id: 'yt', type: 'url', placeholder: 'or paste a YouTube link or playlist', value: S.yt, 'aria-label': 'YouTube link', oninput: e => { S.yt = app.yt = e.target.value.trim(); list.hidden = !many.listOf(S.yt); summary(); }});
      return fill(songBox, h('div', {class: 'drop'}, h('h1', null, 'Drop a song'), h('p', null, 'One, or many at once. MP3, OGG, WAV, FLAC or M4A. A map zip opens its report.'),
        h('div', {class: 'row'}, h('label', {class: 'button big', for: 'song-file'}, 'Choose files'), yt, list), ytLogin('yt-file', false), h('p', {class: 'dim'}, 'New here? ', h('a', {href: '#more/howto'}, 'How to use BSGen 2'))));
    }
    const facts = [['Length', s.seconds ? clock(s.seconds) : '…'], ['Tempo', s.bpm ? tempo(s.bpm) + ' BPM' : s.state === 'partly' ? '–' : '…'],
      ['First beat', s.first_beat != null ? s.first_beat + ' ms' : '…'], ['Sounds', s.sounds ? fix(s.sounds) + ' / s' : '…'], ['Loudness', s.loud != null ? fix(s.loud) + ' dB' : '…']];
    fill(songBox, h('div', {class: 'songhead'}, s.cover ? h('img', {src: `api/songs/${s.id}/cover?${s.cover}`, alt: ''}) : h('div', {class: 'nocover'}),
      h('div', {class: 'grow'}, h('h1', null, s.title || s.name), h('p', null, s.artist || (s.state === 'sending' ? 'Loading…' : s.state === 'failed' ? '' : 'Unknown artist')),
        s.names && h('p', {class: 'isline'}, line(s) && h('span', null, line(s)), s.names !== 'looking' && h('button', {onclick: () => names(s, got => { if (S.song?.id === got.id) { S.song = app.song = got; drawSong(); summary(); } })}, s.names === 'guess' ? 'Check it' : 'Wrong song or cover?'))),
      h('dl', {class: 'facts'}, facts.map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v)))),
      h('button', {class: 'quiet', onclick: () => { nextSong(); S.song = app.song = null; drawSong(); drawLevels(); summary(); }}, 'Change song')),
      s.error && h('p', {class: 'note bad'}, s.error, s.state === 'partly' ? ' You can still make a map; set the BPM by hand if you know it.' : ''),
      s.wave && wave(s.wave, {energy: s.energy, seconds: s.seconds, height: 92, marks: (s.tempos || []).length > 1 ? s.tempos.map(t => ({at: t.at / s.seconds, text: tempo(t.bpm)})) : []}),
      s.stars && h('div', {class: 'suits'}, h('span', null, 'People would map this song at about'), Object.entries(s.stars).map(([n, v]) => h('span', null, n.replace('Plus', '+'), ' ', star(v))),
        !simple && h('button', {class: 'quiet', onclick: () => { S.levels.forEach(l => l.auto = true); save(); drawLevels(); summary(); toast('Stars set to auto'); }}, 'Use these')));
  }
  for (const [ev, on] of [['dragover', 1], ['dragleave', 0], ['drop', 0]]) root.addEventListener(ev, e => { e.preventDefault(); root.classList.toggle('over', !!on); if (ev === 'drop' && e.dataTransfer.files[0]) loadAll([...e.dataTransfer.files]); });

  // difficulties
  const levelsBox = h('section', {class: 'panel levels'});
  function drawLevels() {
    if (simple) return fill(levelsBox, h('header', null, h('h2', null, 'How hard?'), h('p', null, 'The exact stars come from the song.')),
      h('div', {class: 'plans hows', role: 'group', 'aria-label': 'How hard'}, HARD.map(x => h('button', {'aria-pressed': String(x === how()), onclick: () => { store.set('howhard', x[0]); fromHow(); drawLevels(); summary(); $('[aria-pressed=true]', levelsBox)?.focus(); }}, h('b', null, x[1]), h('small', null, x[3])))));
    const shows = [];
    fill(levelsBox, h('header', null, h('div', {class: 'grow'}, h('h2', null, 'Difficulties'), h('p', null, 'Auto picks the stars people would map this song at. Note speed follows the stars until you set it.')),
      h('button', {class: 'quiet', onclick: () => { const on = !S.levels.every(l => l.auto); S.levels.forEach(l => l.auto = on); save(); drawLevels(); summary(); }}, S.levels.every(l => l.auto) ? 'Set all by hand' : 'All auto')),
      h('div', {class: 'lhead'}, ['', 'Stars', '', '', 'Note speed', 'Jump offset', ''].map(x => h('span', null, x))),
      S.levels.map((l, i) => {
        const label = meta.difficulties[i].label, out = h('output'), njs = h('input', {type: 'number', step: .5, min: 6, max: 30, 'aria-label': `${label} note speed`}), off = h('input', {type: 'number', step: .1, min: -4, max: 4, placeholder: 'Auto', value: l.offset ?? '', 'aria-label': `${label} jump offset`});
        const auto = h('button', {class: 'autobtn', title: 'Take the stars from the song', 'aria-label': `${label} stars from the song`, onclick: () => { l.auto = !l.auto; if (!l.auto && starsOf({...l, auto: true}) != null) l.stars = starsOf({...l, auto: true}); drawLevels(); save(); summary(); }}, 'Auto');
        const show = () => { const s = starsOf(l), at = s ?? l.stars; fill(out, starTag(l)); auto.setAttribute('aria-pressed', String(!!l.auto)); range.value = at; range.classList.toggle('auto', !!l.auto); range.style.setProperty('--p', (at - 1) / 14 * 100 + '%'); range.style.setProperty('--c', starHue(s)); njs.placeholder = s == null ? 'Auto' : njsFor(s); };
        const range = h('input', {type: 'range', min: 1, max: 15, step: .5, value: l.stars, 'aria-label': `${label} stars`, oninput: e => { l.stars = +e.target.value; l.auto = false; shows.forEach(f => f()); save(); summary(); }});
        njs.value = l.njs ?? ''; njs.onchange = () => { l.njs = njs.value === '' ? null : clamp(+njs.value, 6, 30); njs.value = l.njs ?? ''; save(); }; off.onchange = () => { l.offset = off.value === '' ? null : clamp(+off.value, -4, 4); off.value = l.offset ?? ''; save(); };
        shows.push(show); show();
        const row = h('div', {class: 'level' + (l.on ? '' : ' off')}, h('label', {class: 'switch'}, h('input', {type: 'checkbox', checked: l.on, onchange: e => { l.on = e.target.checked; row.classList.toggle('off', !l.on); shows.forEach(f => f()); save(); summary(); }}), h('i'), h('b', null, label)), range, auto, out, njs, off);
        return row;
      }), levelBox);
  }
  const levelBox = myLevel(want => { S.levels.forEach(l => { const w = want.find(x => x[0] === l.name); l.on = !!w; if (w) { l.stars = w[1]; l.auto = false; } }); save(); drawLevels(); summary(); });

  // settings
  const list = h('div', {class: 'groups'}), search = h('input', {type: 'search', id: 'find', placeholder: 'Find a setting', 'aria-label': 'Find a setting', oninput: () => filter()});
  function control(d) {
    const id = 'set-' + d.key, v = value(d.key), changed = () => S.values[d.key] !== undefined && S.values[d.key] !== d.default;
    const row = h('div', {class: 'set ' + d.type, 'data-find': `${d.label} ${d.help}`.toLowerCase()});
    const put = x => { if (x === d.default || x === '' || x == null) delete S.values[d.key]; else S.values[d.key] = x; S.preset = null; save(); row.classList.toggle('changed', changed()); drawPresets(); summary(); };
    const reset = h('button', {class: 'reset', title: `Back to ${d.auto ? 'auto' : 'the default'}`, 'aria-label': `Reset ${d.label}`, onclick: () => { put(null); row.replaceWith(control(d)); }}, icon(I.redo, 14));
    let body;
    if (d.type === 'range') {
      const mid = v ?? ({temp: .9, top_p: .95, rhythm_temp: .8, rhythm_top_p: .95, rhythm_cfg: 1, candidates: 6, star_tries: 3, parallel: 3, nps: 5}[d.key] ?? (d.min + d.max) / 2);
      const out = h('output', {for: id}), r = h('input', {type: 'range', id, min: d.min, max: d.max, step: d.step, value: mid});
      const show = auto => { out.textContent = auto ? 'Auto' : +(+r.value).toFixed(2) + (d.unit || ''); r.style.setProperty('--p', (r.value - d.min) / (d.max - d.min) * 100 + '%'); r.classList.toggle('auto', auto); };
      r.oninput = () => { show(false); put(+r.value); }; show(d.auto && v == null); body = [r, out];
    } else if (d.type === 'switch') body = [h('label', {class: 'switch'}, h('input', {type: 'checkbox', id, checked: !!v, onchange: e => put(e.target.checked)}), h('i'))];
    else if (d.type === 'select') body = d.options.length <= 3 || d.options.length <= 5 && d.options.map(o => o.label).join('').length < 32 ? [h('div', {class: 'seg', role: 'radiogroup', 'aria-label': d.label}, d.options.map(o => h('label', null, h('input', {type: 'radio', name: id, checked: v === o.value, onchange: () => put(o.value)}), h('span', null, o.label))))]
      : [h('select', {id, onchange: e => put(e.target.value)}, d.options.map(o => h('option', {value: o.value, selected: v === o.value}, o.label)))];
    else if (d.type === 'many') body = [h('div', {class: 'toggles', role: 'group', 'aria-label': d.label}, d.options.map(o => h('label', null, h('input', {type: 'checkbox', checked: v.includes(o.value), onchange: e => { const x = d.options.map(q => q.value).filter(q => q === o.value ? e.target.checked : value(d.key).includes(q)); put(x.length ? x : null); }}), h('span', null, o.label))))];
    else if (d.type === 'mapper') { body = [mapperPick(id, v, put)]; }
    else if (d.type === 'parts') body = [songParts(d, v, put)];
    else body = [h('input', {id, type: d.type === 'number' ? 'number' : 'text', step: 'any', value: v ?? '', placeholder: d.placeholder || '', onchange: e => put(d.type === 'number' ? (e.target.value === '' ? null : +e.target.value) : e.target.value.trim())})];
    row.append(h('div', {class: 'what'}, h('div', null, h('label', {for: id}, d.label), reset), h('p', null, d.help)), h('div', {class: 'how'}, body));
    row.classList.toggle('changed', changed());
    return row;
  }
  // "0:30-1:00=drums; …": other sounds to follow in parts of the song
  function songParts(d, v, put) {
    const secs = t => t.split(':').reduce((a, x) => a * 60 + (+x || 0), 0), all = (v || '').split(';').map(x => /^\s*([\d.:]+)-([\d.:]+)=(\w+)\s*$/.exec(x)).filter(Boolean).map(m => ({a: secs(m[1]), b: secs(m[2]), s: m[3]})), box = h('div', {class: 'songparts'});
    const keep = () => put(all.map(p => `${clock(p.a)}-${clock(p.b)}=${p.s}`).join('; '));
    const time = (p, k, label) => h('input', {type: 'text', value: clock(p[k]), 'aria-label': label, onchange: e => { p[k] = secs(e.target.value.trim()); if (p.b <= p.a) p.b = p.a + 15; keep(); draw(); }});
    const draw = () => fill(box, all.map((p, i) => h('div', {class: 'row'}, time(p, 'a', 'From'), h('span', {class: 'dim'}, 'to'), time(p, 'b', 'To'), h('select', {'aria-label': 'Follow', onchange: e => { p.s = e.target.value; keep(); }}, d.options.map(o => h('option', {value: o.value, selected: o.value === p.s}, o.label))), h('button', {type: 'button', class: 'quiet small', 'aria-label': 'Take this part out', onclick: () => { all.splice(i, 1); keep(); draw(); }}, '✕'))),
      h('button', {type: 'button', class: 'quiet', id: 'set-' + d.key, onclick: () => { const a = all.at(-1)?.b || 0; all.push({a, b: a + 30, s: 'drums'}); keep(); draw(); }}, 'Add a part'));
    draw(); return box;
  }
  const open = new Set(store.get('open2', ['ranked', 'style']));
  function drawGroups() {
    fill(list, ...meta.groups.map(g => h('details', {class: 'group', open: open.has(g.id), 'data-id': g.id, ontoggle: e => { if (search.value) return; e.target.open ? open.add(g.id) : open.delete(g.id); store.set('open2', [...open]); }},
      h('summary', null, h('b', null, g.title), h('span', null, g.note), h('em')), g.items.map(control))));
  }
  function filter() { const q = search.value.trim().toLowerCase(); let any = false; for (const g of list.children) { let n = 0; for (const s of g.querySelectorAll('.set')) { const ok = !q || s.dataset.find.includes(q); s.hidden = !ok; n += ok; } g.hidden = !n; any ||= n; g.open = q ? !!n : open.has(g.dataset.id); } none.hidden = !!any; }
  const none = h('p', {class: 'dim', hidden: true}, 'No setting matches that.');
  const presetNote = h('p', {class: 'dim'}), presetsBox = h('div', {class: 'presets'});
  function drawPresets() {
    const now = meta.presets.find(p => p.id === S.preset);
    fill(presetsBox, meta.presets.map(p => h('button', {'aria-pressed': String(p === now), title: p.note, onclick: () => { const keep = {}; for (const k of ['title', 'artist', 'bpm', 'offset_ms', 'device', 'lookup', 'replay', 'format', 'environment', 'modes', 'taste', 'follow_parts']) if (S.values[k] !== undefined) keep[k] = S.values[k]; S.values = {...keep, ...p.set}; S.preset = p.id; save(); drawGroups(); drawPresets(); summary(); }}, p.label)));
    presetNote.textContent = now ? `${now.label}: ${now.note.replace(/^./, c => c.toLowerCase())}.` : 'Your own mix.';
  }

  // make
  const side = h('aside', {class: 'make'}), dock = h('div', {class: 'dock'}), sum = h('div'), live = h('div', {class: 'live', 'aria-live': 'off'});
  const coverIn = h('input', {type: 'file', id: 'cover', class: 'sr', accept: '.jpg,.jpeg,.png,.webp', onchange: e => { S.cover = e.target.files[0] || null; summary(); }});
  function summary() {
    const on = S.levels.filter(l => l.on), changed = Object.keys(S.values).filter(k => defs[k] && S.values[k] !== defs[k].default), B = S.batch, ready = B ? many.ready(B) : (S.song && !['sending', 'reading', 'failed'].includes(S.song.state)) || S.yt, count = B ? B.songs.filter(s => s.on).length : 1;
    const style = ['acc', 'tech', 'midspeed', 'speed'].map(k => [k, value('style_' + k)]).filter(x => x[1]), tot = style.reduce((a, x) => a + x[1], 0);
    const cuda = meta.device.cuda && value('device') !== 'cpu', drafts = value('candidates') ?? (value('critic') ? (cuda ? 6 : 2) : value('playtest') ? (cuda ? 4 : 2) : 1), tries = value('star_tries') ?? (cuda ? 3 : 1), pace = meta.pace[(value('replay') ? 'map_played' : 'map') + (cuda ? '' : '_cpu')], secs = B ? many.seconds(B) : S.song?.seconds, takes = pace && secs && on.length ? pace[0] * count + secs * (pace[1] * on.length * tries ** .7 * drafts ** .5 + pace[2]) : null;
    fill(sum, h('h2', null, B && on.length ? `${count} ${count === 1 ? 'map' : 'maps'}, ${on.length} ${on.length === 1 ? 'difficulty' : 'difficulties'} each` : on.length ? `${on.length} ${on.length === 1 ? 'difficulty' : 'difficulties'}` : 'No difficulty on'),
      h('div', {class: 'starlist'}, on.map(l => h('span', null, meta.difficulties.find(d => d.name === l.name).label, starTag(l)))),
      h('dl', {class: 'plan'}, (simple ? [takes && ['Takes', about(takes)]] : [['Style', style.length ? style.map(([k, v]) => `${k[0].toUpperCase() + k.slice(1)} ${Math.round(v / tot * 100)}%`).join(', ') : 'As the song suggests'], ['Drafts per phrase', `${drafts}${drafts > 1 && value('playtest') ? ', playtested' : drafts > 1 && value('critic') ? ', picked by the critic' : ''}`], ['Maps per difficulty', `${tries}${tries > 1 ? ', nearest the stars kept' : ''}`], value('ranked') !== 'off' && ['Rules', `${defs.ranked.options.find(o => o.value === value('ranked')).label}${value('ranked') === 'scoresaber' && value('ranked_spread') ? ', adds easier difficulties if needed' : ''}`], value('practice') !== 'off' && ['Practice', defs.practice.options.find(o => o.value === value('practice')).label], (value('follow') !== 'all' || value('follow_parts')) && ['Notes follow', value('follow_parts') ? 'Different sounds in parts' : defs.follow.options.find(o => o.value === value('follow')).label], value('modes').length > 0 && ['Game modes', ['Standard', ...defs.modes.options.filter(o => value('modes').includes(o.value)).map(o => o.label)].join(', ')], ['Runs on', cuda ? 'Graphics card' : 'Processor'], ['Changed settings', changed.length || 'None'], takes && ['Takes', about(takes)]]).filter(Boolean).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, String(v))))),
      h('div', {class: 'what2'}, h('div', {class: 'seg', role: 'radiogroup', 'aria-label': 'What to make'}, defs.replay.options.map(o => h('label', null, h('input', {type: 'radio', name: 'make-what', checked: value('replay') === o.value, onchange: () => { if (o.value) S.values.replay = true; else delete S.values.replay; save(); drawGroups(); summary(); $('.what2 input:checked', side)?.focus(); }}), h('span', null, o.label)))),
        h('p', {class: 'dim'}, value('replay') ? 'The bot plays every difficulty too, so it takes longer.' : 'You can still make replays afterwards, from the finished map.')),
      h('button', {class: 'go', id: 'go', disabled: !on.length || !ready, onclick: make}, B ? `Make ${count} ${count === 1 ? 'map' : 'maps'}` : value('replay') ? 'Make the map and replays' : 'Make the map'),
      !ready && h('p', {class: 'dim'}, B ? 'Reading the songs…' : S.song ? (S.song.state === 'failed' ? 'That song couldn’t be read.' : 'Reading the song…') : 'Add a song to begin.'),
      !simple && h('div', {class: 'row small'}, !B && h('label', {class: 'quiet button', for: 'cover'}, S.cover ? `Cover: ${S.cover.name.slice(0, 22)}` : 'Use my own cover'), changed.length > 0 && h('button', {class: 'quiet', onclick: () => { S.values = {}; S.preset = 'balanced'; save(); drawGroups(); drawPresets(); summary(); }}, 'Reset all settings')));
    drawDock(_app.job);
  }
  function drawDock(j) {
    const on = j && ['queued', 'running'].includes(j.state), go = $('#go', side);
    fill(dock, on ? [h('b', null, j.left == null ? `${Math.round(j.part * 100)}%` : `${about(j.left)} left`), h('div', {class: 'bar'}, h('i', {style: {width: j.part * 100 + '%'}}))] : h('button', {class: 'go', disabled: go?.disabled, onclick: () => { make(); side.scrollIntoView({behavior: 'smooth'}); }}, S.batch ? 'Make the maps' : 'Make the map'));
  }
  async function make() {
    const b = $('#go', side); b.disabled = true;
    const levels = S.levels.filter(l => l.on).map(({name, stars, auto, njs, offset}) => ({name, stars: auto ? null : stars, njs, offset}));
    if (S.batch) {
      const B = S.batch, jobs = await many.send(B, levels, S.values); b.disabled = false;
      if (jobs.length) { B.closed = true; app.group = {title: B.name, ids: jobs.map(j => j.id)}; store.set('group', app.group); batchOn(null); if (!_app.following) follow(jobs[0].id); drawQueue(); scrollTo({top: 0, behavior: 'smooth'}); }
      return;
    }
    const f = new FormData(); f.append('request', JSON.stringify({song: S.song?.id, youtube: S.song ? null : S.yt, levels, settings: S.values}));
    if (S.cover) f.append('cover', S.cover);
    try { const j = await api('jobs', f); if (_app.following) { toast('Added to the queue'); drawQueue(); } else { drawJob(j); follow(j.id); } } catch (e) { oops(e); }
    b.disabled = false;
  }
  const STAGE = {queued: 'Waiting', listening: 'Listening to the song', rhythm: 'Writing the rhythm', mapping: 'Placing notes', lights: 'Making the lights', replay: 'Playing the map', saving: 'Saving', done: 'Done'};
  let logOpen = false;
  // a finished map plays right here
  const doneBox = h('section', {class: 'finished', hidden: true}), NAMES = ['Easy', 'Normal', 'Hard', 'Expert', 'ExpertPlus'];
  let show3d = null, doneFor = null;
  function drawDone(j) {
    if (j?.what.kind === 'rewrite') j = null; // its page shows it
    if (j?.state !== 'done' || !j.result) { if (doneFor) { doneFor = null; show3d.close(); doneBox.hidden = true; doneBox.replaceChildren(); } return; }
    if (doneFor === j.id) return;
    show3d?.close(); doneFor = j.id; doneBox.hidden = false; show3d = preview({cover: (n, on) => `api/${on}/${encodeURIComponent(n)}/cover`});
    const levels = NAMES.filter(n => j.what.names.includes(n)), tabs = h('div', {class: 'tabs', role: 'tablist'});
    const pick = n => { fill(tabs, levels.map(x => h('button', {role: 'tab', 'aria-selected': String(x === n), onclick: () => pick(x)}, x.replace('ExpertPlus', 'Expert+'), star(j.what.stars[j.what.names.indexOf(x)])))); show3d.show(j.result, n); };
    fill(doneBox, h('header', null, h('div', {class: 'grow'}, h('h2', null, 'Your map is ready'), h('p', null, j.title)), levels.length > 1 && tabs, h('a', {class: 'button', href: '#map/' + encodeURIComponent(j.result)}, 'Full report')), show3d.box);
    pick(levels.at(-1));
  }
  // what waits behind the map being made, and what a batch has made so far
  const upnext = h('div', {class: 'upnext'}); let queueKey = '';
  async function drawQueue() {
    const all = await api('jobs').catch(() => null); if (!all || !root.isConnected) return;
    plan.look(); const waiting = all.filter(j => j.state === 'queued').reverse(), G = app.group ||= store.get('group', null), mine = G ? all.filter(j => G.ids.includes(j.id)) : [], done = mine.filter(j => j.state === 'done' && j.result), open = mine.some(j => ['queued', 'running'].includes(j.state));
    fill(upnext, waiting.length > 0 && [h('header', null, h('h3', null, `${waiting.length} waiting`), waiting.length > 1 && h('button', {class: 'quiet', onclick: async () => { for (const j of waiting) await api(`jobs/${j.id}/stop`, undefined, 'POST').catch(oops); drawQueue(); }}, 'Stop all')),
      h('ol', null, waiting.map(j => h('li', null, h('span', null, j.title), h('button', {class: 'quiet', 'aria-label': `Take ${j.title} out of the queue`, onclick: () => api(`jobs/${j.id}/stop`, undefined, 'POST').then(drawQueue).catch(oops)}, 'Remove'))))],
      G && done.length > 1 && h('div', {class: 'groupdone'}, h('p', null, h('b', null, `${done.length} of ${mine.length} maps ready`), open ? ' so far' : ''), h('button', {onclick: () => { app.picked = {names: done.map(j => j.result), title: G.title}; app.go('library'); }}, 'Playlist and downloads')));
  }
  let loginAgain = null;
  function drawJob(j) {
    const key = j ? j.id + j.state : ''; if (key !== queueKey) { queueKey = key; drawQueue(); }
    drawDone(j); drawDock(j); if (!j) return fill(live, );
    const on = ['queued', 'running'].includes(j.state);
    fill(live, h('header', null, h('h3', null, on ? STAGE[j.stage] : {done: j.what.kind === 'rewrite' ? 'The part is rewritten' : 'Ready to play', failed: 'That didn’t work', stopped: 'Stopped'}[j.state]), h('span', null, on ? clock(j.seconds) : `${j.state === 'done' ? 'made in ' : ''}${clock(j.seconds)}`)),
      on && h('div', {class: 'eta'}, h('b', null, j.state === 'queued' ? 'Waiting for the map before it' : j.left == null ? 'Working out how long…' : `${about(j.left)} left`), j.state === 'running' && h('span', null, `${Math.round(j.part * 100)}%`)),
      h('div', {class: 'bar ' + j.state}, h('i', {style: {width: j.part * 100 + '%'}})),
      Object.entries(j.bars).map(([n, b]) => h('div', {class: 'mini'}, h('span', null, n.replace('ExpertPlus', 'Expert+')), h('div', {class: 'bar'}, h('i', {style: {width: b.done / b.total * 100 + '%'}})), h('em', null, Math.round(b.done / b.total * 100) + '%'))),
      j.error && h('p', {class: 'note bad'}, j.error), j.state === 'failed' && /YouTube (wants a sign-in|login)/.test(j.error) && (loginAgain ||= ytLogin('yt-file-2', true)),
      h('div', {class: 'row'}, on && h('button', {class: 'quiet', onclick: () => api(`jobs/${j.id}/stop`, undefined, 'POST').then(drawJobLater).catch(oops)}, 'Stop'), j.state === 'done' && h('a', {class: 'button', href: '#map/' + encodeURIComponent(j.result)}, 'Open the map'), j.state === 'done' && h('a', {class: 'button quiet', href: `api/library/${encodeURIComponent(j.result)}/zip`, download: ''}, 'Download zip')),
      h('details', {class: 'log', open: logOpen, ontoggle: e => { logOpen = e.target.open; }}, h('summary', null, 'What it’s doing'), h('pre', {id: 'log'}, (j.log || []).map(([t, l]) => `${clock(t)}  ${l}`).join('\n'))));
    const p = $('#log', live); if (p) p.scrollTop = p.scrollHeight;
  }
  const drawJobLater = j => { if (!_app.following) drawJob({..._app.job, ...j, log: _app.job?.log}); };
  app.listeners.add(drawJob);

  const plan = night(app); side.append(h('div', {class: 'panel'}, sum, live, upnext, !simple && plan.box));
  root.append(pickFile, coverIn, doneBox, songBox, h('div', {class: 'desk'}, h('div', null, levelsBox, simple ? simpleBar('You have less control over the map: no stars, styles, rules or timing.') : h('section', {class: 'panel'}, h('header', {class: 'withfind'}, h('h2', null, 'Settings'), search), presetsBox, presetNote, list, none)), side), dock);
  drawSong(); drawLevels(); drawGroups(); drawPresets(); summary(); drawJob(app.job); if (S.song?.id) listen();
  if (app.job?.state === 'done') api('jobs/' + app.job.id).catch(e => { if (/isn't in the list/.test(e.message)) forget(app.job); }); // its map may be deleted by now
  return () => { app.listeners.delete(drawJob); show3d?.close(); plan.close(); };
}
