import {fill, h, api, count} from './lib.js';

// "Map like": anyone on BeatSaver. The value is "Name #id", or only a name the model knows from older settings.
const split = v => { const m = /^(.*?)(?: #(\d+))?$/s.exec(v || ''); return {name: m[1], id: m[2] ? +m[2] : null}; };
const face = (p, size) => { const first = (p.name || '?').trim()[0]?.toUpperCase() || '?', box = h('span', {class: 'face', style: {width: size + 'px', height: size + 'px'}, 'aria-hidden': 'true'}, first); if (p.pic) box.append(h('img', {src: p.pic, alt: '', loading: 'lazy', referrerPolicy: 'no-referrer', onerror: e => e.target.remove()})); return box; };

function list(done) {
  let page = 0, turn = 0, wait;
  const rows = h('ul', {class: 'people'}), state = h('p', {class: 'dim', role: 'status'}), more = h('button', {class: 'quiet', hidden: true, onclick: () => load(page + 1)}, 'Show more');
  const words = h('input', {type: 'search', placeholder: 'Search all mappers', 'aria-label': 'Search all mappers', autofocus: true, oninput: () => { clearTimeout(wait); wait = setTimeout(() => load(0), 350); }});
  const sort = h('select', {'aria-label': 'Sort by', onchange: () => load(0)}, [['likes', 'Most liked'], ['maps', 'Most maps'], ['ranked', 'Most ranked maps']].map(([value, t]) => h('option', {value}, t)));
  const box = h('dialog', {class: 'sure picker', 'aria-label': 'Pick a mapper', onclose: () => box.remove()}, h('header', null, h('h2', null, 'Map like'), h('button', {class: 'quiet', onclick: () => box.close()}, 'Close')), h('div', {class: 'row'}, words, sort), rows, state, more);
  async function load(at) {
    const mine = ++turn; page = at; if (!at) { rows.replaceChildren(); more.hidden = true; } state.textContent = 'Asking BeatSaver';
    try {
      const r = await api('people?' + new URLSearchParams({q: words.value, page: at, sort: sort.value})); if (mine !== turn) return;
      rows.append(...r.people.map(p => h('li', null, h('button', {onclick: () => { box.close(); done(p); }}, face(p, 40), h('span', null, h('b', null, p.name, p.verified && h('small', {class: 'mark'}, 'Verified')), h('small', null, [`${count(p.maps)} maps`, `${count(p.likes)} likes`, p.ranked > 0 && `${p.ranked} ranked`, p.score && `${Math.round(p.score)}% liked`].filter(Boolean).join(' · ')))))));
      state.textContent = rows.children.length ? '' : 'No mapper by that name'; more.hidden = !r.more;
    } catch (e) { if (mine === turn) state.textContent = e.message; }
  }
  document.body.append(box); box.showModal(); load(0);
}

export default function mapperPick(id, value, put) {
  let now = split(value), timer = null, asked = 0;
  const open = h('button', {id, type: 'button', class: 'quiet who', onclick: () => list(p => { now = p; put(`${p.name} #${p.id}`); draw(); know(); })}), none = h('button', {type: 'button', class: 'quiet', onclick: () => { now = {name: ''}; asked++; clearTimeout(timer); put(''); draw(); }}, 'Anyone'), said = h('p', {class: 'dim learned', role: 'status'});
  const box = h('div', {class: 'likebox'}, h('div', {class: 'row'}, open, none), said);
  function draw() { fill(open, now.name ? [face(now, 24), now.name] : 'Pick a mapper'); none.hidden = !now.name; said.textContent = now.name && !now.id ? 'Only by what the model knows. Pick them from the list to use their maps too.' : ''; }
  async function know() {
    if (!now.id) return; const mine = ++asked; clearTimeout(timer);
    try {
      const r = await api('people/' + now.id, {name: now.name}); if (mine !== asked) return;
      if (r.state === 'working') { said.textContent = r.of ? `Reading their maps, ${r.done} of ${r.of}` : 'Looking for their best liked maps'; timer = setTimeout(() => box.isConnected && know(), 700); }
      else if (r.state === 'failed') said.textContent = r.error;
      else said.textContent = `Learned from ${r.about.maps} maps. Next to other mappers: ${r.about.traits.join(', ') || 'close to what most do'}.`;
    } catch (e) { if (mine === asked) said.textContent = e.message; }
  }
  draw(); if (now.id) setTimeout(know); return box;
}
