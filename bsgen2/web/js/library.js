import {fill, h, api, oops, toast, clock, ago, tempo, bytes, star, sure, icon, I, prefs} from './lib.js';
import {forget} from './app.js';
import {actions} from './batch.js';

const MODES = {OneSaber: 'One Saber', NoArrows: 'No Arrows', '90Degree': '90°', '360Degree': '360°', Lawless: 'Lawless', Lightshow: 'Lightshow'};
export default async function library(root, app) {
  let maps = await api('library'), q = '', sort = prefs.sort;
  const grid = h('div', {class: 'cards'}), file = h('input', {type: 'file', id: 'import', class: 'sr', accept: '.zip', onchange: async e => { const f = new FormData(); f.append('file', e.target.files[0]); try { const r = await api('library', f); app.go('map/' + encodeURIComponent(r.name)); } catch (x) { oops(x); } }});
  const top = m => Math.max(0, ...m.levels.map(l => l.est || 0));
  const total = h('p'), picked = new Set(app.picked?.names || []), bar = h('div', {class: 'pickbar'}), title = h('input', {type: 'text', 'aria-label': 'Name of the playlist', placeholder: 'Playlist name', maxlength: 120, value: app.picked?.title || ''});
  let picking = picked.size > 0; app.picked = null;
  const chosen = () => maps.filter(m => picked.has(m.name) && !m.broken).map(m => m.name);
  function drawBar() {
    const n = chosen().length; bar.hidden = !picking; more.textContent = picking ? 'Done' : 'Pick several'; more.disabled = !maps.length;
    if (picking) fill(bar, h('b', null, n ? `${n} picked` : 'Click the maps you want'), h('button', {class: 'quiet', onclick: () => { const all = maps.every(m => picked.has(m.name)); maps.forEach(m => all ? picked.delete(m.name) : picked.add(m.name)); draw(); }}, maps.every(m => picked.has(m.name)) ? 'None' : 'All'), n > 0 && [title, actions(chosen, () => title.value.trim() || 'bsgen 2 maps'),
      sure(`Delete ${n} maps`, async () => { for (const x of chosen()) { await api('library/' + encodeURIComponent(x), undefined, 'DELETE'); if (app.job?.result === x) forget(app.job); picked.delete(x); maps = maps.filter(m => m.name !== x); } draw(); toast('Deleted'); })]);
  }
  const more = h('button', {class: 'quiet', onclick: () => { picking = !picking; if (!picking) picked.clear(); draw(); }}, 'Pick several');
  function draw() {
    drawBar(); grid.classList.toggle('picking', picking);
    total.textContent = `${maps.length} ${maps.length === 1 ? 'map' : 'maps'} on this computer`;
    const show = maps.filter(m => `${m.title} ${m.artist || ''}`.toLowerCase().includes(q)).sort((a, b) => sort === 'made' ? b.made - a.made : sort === 'stars' ? top(b) - top(a) : a.title.localeCompare(b.title));
    fill(grid, ...show.map(m => { const at = encodeURIComponent(m.name);
      const std = m.levels.filter(l => l.mode === 'Standard'), others = [...new Set(m.levels.map(l => l.mode))].filter(x => x !== 'Standard');
      return h('article', {class: 'card' + (picked.has(m.name) ? ' on' : '')}, picking && h('button', {class: 'pickbox', 'aria-pressed': String(picked.has(m.name)), 'aria-label': `Pick ${m.title}`, onclick: () => { picked.has(m.name) ? picked.delete(m.name) : picked.add(m.name); draw(); }}), h('a', {href: '#map/' + at, class: 'art'}, h('img', {src: `api/library/${at}/cover`, alt: '', loading: 'lazy', onerror: e => e.target.remove()}), m.seconds && h('span', null, clock(m.seconds))),
        h('div', null, h('h3', null, h('a', {href: '#map/' + at}, m.title)), h('p', null, m.broken ? 'This file can’t be read' : [m.artist || 'Unknown artist', m.bpm && `${tempo(m.bpm)} BPM`, ago(m.made)].filter(Boolean).join(' · ')),
          h('div', {class: 'starlist'}, others.map(x => h('span', {class: 'mode'}, MODES[x] || x)), (std.length ? std : m.levels).map(l => h('span', null, l.label, l.est ? star(l.est) : ''))),
          h('footer', null, h('a', {class: 'button quiet', href: `api/library/${at}/zip`, download: ''}, icon(I.down, 16), 'Zip ', h('small', null, bytes(m.size))), Object.keys(m.replays).length > 0 && h('a', {class: 'button quiet', href: `#replays/library/${at}`}, Object.keys(m.replays).length > 1 ? `${Object.keys(m.replays).length} replays` : 'Replay'),
            sure(`Delete ${m.title}`, async () => { await api('library/' + at, undefined, 'DELETE'); if (app.job?.result === m.name) forget(app.job); maps = maps.filter(x => x !== m); draw(); toast(`Deleted ${m.title}`); })))); }));
    if (!show.length) fill(grid, h('div', {class: 'empty'}, h('h2', null, maps.length ? 'Nothing matches' : 'No maps yet'), h('p', null, maps.length ? 'Try another word.' : 'Maps you make land here. You can also open any Beat Saber map zip to inspect it.'), !maps.length && h('a', {class: 'button', href: '#studio'}, 'Make one')));
  }
  root.append(file, h('header', {class: 'pagehead'}, h('div', null, h('h1', null, 'Library'), total), h('div', {class: 'row'}, h('input', {type: 'search', placeholder: 'Search', 'aria-label': 'Search the library', oninput: e => { q = e.target.value.toLowerCase(); draw(); }}),
    h('select', {'aria-label': 'Sort by', onchange: e => { sort = e.target.value; draw(); }}, [['made', 'Newest first'], ['stars', 'Hardest first'], ['title', 'By title']].map(([value, t]) => h('option', {value, selected: value === sort}, t))), more, h('label', {class: 'button', for: 'import'}, 'Open a map zip'))), bar, grid);
  draw();
}
