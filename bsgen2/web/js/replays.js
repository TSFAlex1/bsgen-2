import {fill, h, api, oops, toast, clock, about, ago, tempo, sure, icon, I} from './lib.js';
import preview from './preview.js';
import stats from './stats.js';

const wait = ms => new Promise(r => setTimeout(r, ms)), n = (k, one, many) => `${k} ${k === 1 ? one : many}`;
export default async function replays(root, app, [shelf, name, want]) {
  let maps = [], M = null, level = want, gone = false;
  const show = preview({bot: true, cover: (x, on) => `api/${on}/${encodeURIComponent(x)}/cover`, onplay: () => load()});
  const mine = m => M && m.shelf === M.shelf && m.name === M.name, at = m => `${m.shelf}/${encodeURIComponent(m.name)}`;

  // adding maps
  const key = h('input', {type: 'text', id: 'bsr', placeholder: '25f or !bsr 25f', autocomplete: 'off', spellcheck: false, 'aria-describedby': 'bsr-note'}), get = h('button', {type: 'submit'}, 'Get the map');
  const files = h('input', {type: 'file', id: 'replay-zips', class: 'sr', accept: '.zip', multiple: true, onchange: async () => { const f = [...files.files]; files.value = ''; await upload(f); }});
  const note = h('p', {class: 'dim', id: 'bsr-note', 'aria-live': 'polite'}), usual = 'The key is the short code on a map’s BeatSaver page. Zips stay on this computer.';
  note.textContent = usual;
  const say = (t, bad) => { note.textContent = t; note.className = bad ? 'note bad' : 'dim'; };
  async function upload(all) {
    let last = null; const bad = [];
    for (const [i, f] of all.entries()) {
      say(all.length > 1 ? `Adding ${i + 1} of ${all.length}…` : `Adding ${f.name}…`);
      const b = new FormData(); b.append('file', f);
      try { last = (await api('replays', b)).name; } catch (e) { bad.push(`${f.name}: ${e.message}`); }
    }
    say(bad.length ? bad.join(' ') : usual, bad.length);
    if (last) { await load(); open(maps.find(m => m.shelf === 'replays' && m.name === last)); }
  }
  const form = h('form', {class: 'panel adder', onsubmit: async e => {
    e.preventDefault(); if (!key.value.trim()) { key.focus(); return; }
    get.disabled = true; get.textContent = 'Getting it…'; say('Getting the map from BeatSaver…');
    try { const r = await api('replays/beatsaver', {key: key.value}); key.value = ''; say(usual); await load(); open(maps.find(m => m.shelf === 'replays' && m.name === r.name)); } catch (x) { say(x.message, true); }
    get.disabled = false; get.textContent = 'Get the map';
  }}, h('div', null, h('label', {for: 'bsr'}, 'BeatSaver key'), h('div', {class: 'row'}, key, get)), h('span', {class: 'or'}, 'or'),
    h('div', null, h('span', null, 'Your own files'), files, h('label', {class: 'button', for: 'replay-zips'}, icon(I.plus, 16), 'Upload map zips')), note);
  for (const [ev, on] of [['dragover', 1], ['dragleave', 0], ['drop', 0]]) root.addEventListener(ev, e => { e.preventDefault(); form.classList.toggle('over', !!on); if (ev === 'drop' && e.dataTransfer.files.length) upload([...e.dataTransfer.files]); });

  // the map that is open
  const stage = h('section', {class: 'finished', hidden: true});
  function open(m, l) { if (!m) return; M = m; level = l || Object.keys(m.replays).at(-1) || m.levels.at(-1).name; history.replaceState(null, '', `#replays/${at(m)}/${level}`); draw(); stage.scrollIntoView({block: 'nearest'}); }
  function drawStage() {
    stage.hidden = !M; if (!M) return;
    const state = l => M.replays[l] ? h('i', {class: 'done', title: 'Replay ready', 'aria-label': 'replay ready'}) : M.playing[l] && h('i', {class: 'busy', title: 'Being made', 'aria-label': 'being made'});
    const left = M.levels.filter(l => !M.replays[l.name] && !M.playing[l.name]);
    fill(stage.head, h('div', {class: 'grow'}, h('h2', null, M.title), h('p', null, [M.artist, M.bpm && `${tempo(M.bpm)} BPM`].filter(Boolean).join(' · '))),
      h('div', {class: 'tabs', role: 'tablist'}, M.levels.map(l => h('button', {role: 'tab', 'aria-selected': String(l.name === level), onclick: () => open(M, l.name)}, l.label, state(l.name)))),
      M.levels.length > 1 && left.length > 0 && h('button', {onclick: async () => { try { for (const l of left) await api(`${at(M)}/watch/${l.name}`, {}); show.again(); await load(); } catch (e) { oops(e); } }}, left.length === M.levels.length ? 'Make all' : 'Make the rest'));
    show.show(M.name, level, M.shelf);
  }
  stage.head = h('header'); stage.append(stage.head, show.box);

  // what the bot did, and what it would be worth
  const numbers = h('div', {class: 'numbers'}); let told = null;
  async function drawStats() {
    const file = M && M.replays[level], key = file && `${at(M)}/${level}`; if (told === key) return; told = key || null; numbers.replaceChildren(); if (!key) return;
    fill(numbers, h('p', {class: 'dim'}, 'Adding up the replay…'));
    try { const r = await api(`${at(M)}/stats/${level}`); if (told === key && !gone) fill(numbers, stats(r, {seek: t => show.seek(t)})); }
    catch (e) { if (told === key) fill(numbers, h('p', {class: 'note bad'}, e.message)); }
  }

  // all of them
  const grid = h('div', {class: 'cards'}), total = h('p');
  function draw() {
    if (M) { M = maps.find(mine) || null; if (M && !M.levels.some(l => l.name === level)) level = M.levels.at(-1).name; }
    drawStage(); drawStats();
    const made = maps.reduce((a, m) => a + Object.keys(m.replays).length, 0);
    total.textContent = maps.length ? `${n(made, 'replay', 'replays')} of ${n(maps.length, 'map', 'maps')}` : 'The bot plays any map and saves it as a .bsor file';
    fill(grid, maps.map(m => h('article', {class: 'card' + (mine(m) ? ' on' : '')}, h('button', {class: 'art', 'aria-label': `Open ${m.title}`, onclick: () => open(m)}, h('img', {src: `api/${at(m)}/cover`, alt: '', loading: 'lazy', onerror: e => e.target.remove()}), m.seconds && h('span', null, clock(m.seconds))),
      h('div', null, h('h3', null, m.title), h('p', null, [m.artist || 'Unknown artist', m.shelf === 'library' ? 'made here' : 'added', ago(m.made)].join(' · ')),
        h('div', {class: 'plays'}, m.levels.filter(l => m.replays[l.name] || m.playing[l.name]).map(l => { const p = m.playing[l.name];
          return p ? h('div', {class: 'mini'}, h('span', null, l.label), h('div', {class: 'bar'}, h('i', {style: {width: p.part * 100 + '%'}})), h('em', null, p.waiting ? 'waits' : p.left != null ? about(p.left) : Math.round(p.part * 100) + '%'))
            : h('div', {class: 'got'}, h('button', {class: 'quiet', onclick: () => open(m, l.name)}, icon(I.play, 13), l.label), h('a', {class: 'button quiet', href: `api/${at(m)}/replay/${encodeURIComponent(m.replays[l.name])}`, download: '', 'aria-label': `Download the ${l.label} replay`}, icon(I.down, 15), '.bsor')); }),
          !Object.keys(m.replays).length && !Object.keys(m.playing).length && h('p', null, 'No replay yet')),
        h('footer', null, h('button', {class: 'quiet', onclick: () => open(m)}, 'Open'), sure(m.shelf === 'library' ? `Delete the replays of ${m.title}` : `Delete ${m.title}`, async () => {
          await api(`${at(m)}${m.shelf === 'library' ? '/replays' : ''}`, undefined, 'DELETE'); if (mine(m)) { M = null; show.clear(); history.replaceState(null, '', '#replays'); }
          await load(); toast(m.shelf === 'library' ? 'Replays deleted. The map is still in the library.' : `Deleted ${m.title}`); }))))));
    if (!maps.length) fill(grid, h('div', {class: 'empty'}, h('h2', null, 'No replays yet'), h('p', null, 'Get a map from BeatSaver or upload a zip, and let the bot play it.')));
  }
  let polling = false;
  async function load() {
    maps = await api('replays'); if (gone) return; draw();
    if (polling) return; polling = true;
    while (!gone && maps.some(m => Object.keys(m.playing).length)) { await wait(1500); if (gone) return; if (document.hidden) continue; try { maps = await api('replays'); } catch { continue; } if (!gone && !grid.querySelector('[data-sure]')) draw(); }
    polling = false;
  }
  root.append(h('header', {class: 'pagehead'}, h('div', {class: 'grow'}, h('h1', null, 'Replays'), total)), form, stage, numbers, grid);
  await load();
  const first = maps.find(m => m.shelf === shelf && m.name === name);
  if (first) open(first, want);
  else if (name && shelf === 'library') { // a map from the library without a replay so far
    const m = (await api('library')).find(x => x.name === name && x.levels.length);
    if (m) { maps.unshift({...m, shelf, playing: {}, levels: m.levels.filter(l => l.mode.toLowerCase() === 'standard')}); open(maps[0], want); }
  }
  return () => { gone = true; show.close(); };
}
