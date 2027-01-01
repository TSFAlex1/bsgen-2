import {fill, h, api, toast, oops, clock, star} from './lib.js';

// Several songs for one go of the studio: files, or videos of a YouTube playlist. Each becomes a map of its own in the queue.
export const listOf = url => /[?&]list=([\w-]{2,64})/.test(url || '');
export const ready = b => !!b && b.songs.some(s => s.on && (s.id ? !['sending', 'failed'].includes(s.state) : s.video));
export const seconds = b => b.songs.filter(s => s.on && !s.bad).reduce((n, s) => n + (s.seconds || 210), 0);

export function fromFiles(files, redraw, look = true) {
  const B = {name: 'bsgen 2 maps', songs: files.map(f => ({title: f.name.replace(/\.\w+$/, ''), state: 'sending', on: true, file: f}))};
  (async () => {
    for (const s of B.songs) { // one after another, so that a long list doesn't choke the app
      if (B.closed) return;
      try {
        const f = new FormData(); f.append('file', s.file); let r = await api(`songs?look=${look}`, f); s.id = r.id; delete s.file;
        while ((r.state === 'reading' || r.names === 'looking') && !B.closed) { await new Promise(x => setTimeout(x, 500)); r = await api('songs/' + s.id); }
        Object.assign(s, {title: r.title || s.title, artist: r.artist, seconds: r.seconds, stars: r.stars, state: r.state, bad: r.state === 'failed' ? r.error : null});
        if (r.state === 'failed') s.on = false;
      } catch (e) { s.state = 'failed'; s.on = false; s.bad = e.message; }
      redraw();
    }
  })();
  return B;
}
export async function fromList(url) {
  const r = await api('youtube/list', {url});
  return {name: r.title, songs: r.videos.map((v, i) => ({title: v.title, seconds: v.seconds, video: v.id, on: !v.long && i < 50, state: 'ready', bad: v.long ? 'Too long for a link' : null}))};
}
export function draw(box, B, {change, close}) {
  const on = B.songs.filter(s => s.on).length, able = B.songs.filter(s => !s.bad), all = able.length > 0 && able.every(s => s.on);
  fill(box, h('div', {class: 'songhead'}, h('div', {class: 'grow'}, h('h1', null, `${on} ${on === 1 ? 'song' : 'songs'}`), h('p', null, 'Every one becomes its own map with the settings below, one after the other.')),
      h('button', {class: 'quiet', onclick: () => { able.forEach(s => s.on = !all); change(); }}, all ? 'Pick none' : 'Pick all'), h('button', {class: 'quiet', onclick: () => { B.closed = true; close(); }}, 'Change songs')),
    h('ol', {class: 'songlist'}, B.songs.map(s => h('li', null, h('label', null, h('input', {type: 'checkbox', checked: s.on, disabled: !!s.bad, onchange: e => { s.on = e.target.checked; change(); }}),
      h('span', null, h('b', null, s.title), h('small', {class: s.bad ? 'bad' : ''}, s.bad || s.artist || (s.state === 'sending' ? (s.file ? 'Waiting' : 'Reading…') : s.video ? 'YouTube' : ''))),
      s.stars?.ExpertPlus && star(s.stars.ExpertPlus), h('time', null, s.seconds ? clock(s.seconds) : ''))))));
}
// one job for each song. Values that only fit one song are left out.
export async function send(B, levels, settings) {
  const set = {...settings}; for (const k of ['title', 'artist', 'bpm', 'offset_ms', 'follow_parts']) delete set[k];
  const jobs = [];
  for (const s of B.songs.filter(x => x.on && !x.bad && (x.id || x.video))) {
    const f = new FormData();
    f.append('request', JSON.stringify({song: s.id, youtube: s.video ? `https://www.youtube.com/watch?v=${s.video}` : null, title: s.title, levels, settings: set}));
    try { jobs.push(await api('jobs', f)); } catch (e) { oops(e); break; }
  }
  if (jobs.length) toast(`${jobs.length} ${jobs.length === 1 ? 'map' : 'maps'} in the queue`);
  return jobs;
}

// what to do with several finished maps
export async function save(path, body, name) {
  const r = await fetch('api/' + path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'That didn’t work.');
  const a = h('a', {href: URL.createObjectURL(await r.blob()), download: name}); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 6e4);
}
export function actions(names, title) {
  const go = f => async e => { const b = e.currentTarget; b.disabled = true; try { await f(); } catch (x) { oops(x); } finally { b.disabled = false; } };
  const body = () => ({names: names(), title: title()}), file = () => (title() || 'bsgen 2 maps').replace(/[<>:"/\\|?*]/g, '_') + '.bplist';
  return [h('button', {class: 'athome', title: 'The maps and a playlist of them, for the game’s playlist mod', onclick: go(async () => { await api('playlist/game', body()); toast('The maps and the playlist are in the game now. Refresh the song list there.'); })}, 'Add to Beat Saber'),
    h('button', {class: 'quiet', title: 'A .bplist file. It works once the maps are in the game as well.', onclick: go(() => save('playlist', body(), file()))}, 'Playlist file'),
    h('button', {class: 'quiet', onclick: go(() => save('zips', body(), 'bsgen 2 maps.zip'))}, 'All zips')];
}
