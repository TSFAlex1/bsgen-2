import {fill, h, api, oops, toast, clock, ago, bytes, star, icon, I} from './lib.js';
export default async function library(root, app) {
  let maps = await api('library'), q = '', sort = 'made';
  const grid = h('div', {class: 'cards'}), file = h('input', {type: 'file', id: 'import', class: 'sr', accept: '.zip', onchange: async e => { const f = new FormData(); f.append('file', e.target.files[0]); try { const r = await api('library', f); app.go('map/' + encodeURIComponent(r.name)); } catch (x) { oops(x); } }});
  const top = m => Math.max(0, ...m.levels.map(l => l.est || 0));
  function draw() {
    const show = maps.filter(m => `${m.title} ${m.artist || ''}`.toLowerCase().includes(q)).sort((a, b) => sort === 'made' ? b.made - a.made : sort === 'stars' ? top(b) - top(a) : a.title.localeCompare(b.title));
    fill(grid, ...show.map(m => { const at = encodeURIComponent(m.name);
      return h('article', {class: 'card'}, h('a', {href: '#map/' + at, class: 'art'}, h('img', {src: `api/library/${at}/cover`, alt: '', loading: 'lazy', onerror: e => e.target.remove()}), m.seconds && h('span', null, clock(m.seconds))),
        h('div', null, h('h3', null, h('a', {href: '#map/' + at}, m.title)), h('p', null, m.broken ? 'This file can’t be read' : [m.artist || 'Unknown artist', m.bpm && `${Math.round(m.bpm)} BPM`, ago(m.made)].filter(Boolean).join(' · ')),
          h('div', {class: 'starlist'}, m.levels.map(l => h('span', null, l.label, l.est ? star(l.est) : ''))),
          h('footer', null, h('a', {class: 'button quiet', href: `api/library/${at}/zip`, download: ''}, icon(I.down, 16), 'Zip ', h('small', null, bytes(m.size))), m.replays.map((r, i) => h('a', {class: 'button quiet', href: `api/library/${at}/replay/${encodeURIComponent(r)}`, download: ''}, m.replays.length > 1 ? `Replay ${i + 1}` : 'Replay')),
            h('button', {class: 'quiet danger', 'aria-label': `Delete ${m.title}`, title: 'Delete', onclick: async e => { const b = e.currentTarget; if (!b.dataset.sure) { b.dataset.sure = 1; b.append(' Delete?'); setTimeout(() => { delete b.dataset.sure; b.lastChild?.nodeType === 3 && b.lastChild.remove(); }, 3500); return; } try { await api('library/' + at, undefined, 'DELETE'); maps = maps.filter(x => x !== m); draw(); toast(`Deleted ${m.title}`); } catch (x) { oops(x); } }}, icon(I.trash, 16))))); }));
    if (!show.length) fill(grid, h('div', {class: 'empty'}, h('h2', null, maps.length ? 'Nothing matches' : 'No maps yet'), h('p', null, maps.length ? 'Try another word.' : 'Maps you make land here. You can also open any Beat Saber map zip to inspect it.'), !maps.length && h('a', {class: 'button', href: '#studio'}, 'Make one')));
  }
  root.append(file, h('header', {class: 'pagehead'}, h('div', null, h('h1', null, 'Library'), h('p', null, `${maps.length} ${maps.length === 1 ? 'map' : 'maps'} on this computer`)), h('div', {class: 'row'}, h('input', {type: 'search', placeholder: 'Search', 'aria-label': 'Search the library', oninput: e => { q = e.target.value.toLowerCase(); draw(); }}),
    h('select', {'aria-label': 'Sort by', onchange: e => { sort = e.target.value; draw(); }}, h('option', {value: 'made'}, 'Newest first'), h('option', {value: 'stars'}, 'Hardest first'), h('option', {value: 'title'}, 'By title')), h('label', {class: 'button', for: 'import'}, 'Open a map zip'))), grid);
  draw();
}
