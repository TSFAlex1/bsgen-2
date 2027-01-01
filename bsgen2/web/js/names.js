import {fill, h, api, clock} from './lib.js';

// Which song it is: what was found online, what else it could be, and the person's own words and picture.
export const line = s => ({looking: 'Looking up the song…', guess: 'Not found for certain'})[s.names];

export default function names(s, done) {
  const at = `api/songs/${s.id}/`, now = s.cover ? at + `cover?${s.cover}` : ''; let options = s.options || [], picked = null, own = null, turn = 0;
  const title = h('input', {type: 'text', id: 'is-title', value: s.title || '', maxlength: 200}), artist = h('input', {type: 'text', id: 'is-artist', value: s.artist || '', maxlength: 200});
  const pic = h('img', {alt: 'Cover', hidden: !now, src: now || null, onerror: () => { pic.hidden = true; }}), said = h('p', {role: 'status', class: 'dim'}), list = h('ul', {class: 'people songs'});
  const show = src => { pic.hidden = false; pic.src = src; };
  const file = h('input', {type: 'file', class: 'sr', id: 'is-cover', accept: '.jpg,.jpeg,.png,.webp', onchange: () => { if (file.files[0]) { own = file.files[0]; picked = null; show(URL.createObjectURL(own)); draw(); } }});
  function draw() {
    fill(list, options.map((o, n) => h('li', null, h('button', {type: 'button', 'aria-pressed': String(picked === n), onclick: () => { picked = n; own = null; title.value = o.title; artist.value = o.artist; show(at + `options/${n}?${turn}`); draw(); }},
      h('img', {src: at + `options/${n}?${turn}`, alt: '', onerror: e => { e.target.style.visibility = 'hidden'; }}), h('span', null, h('b', null, o.title), h('small', null, [o.artist, o.seconds && clock(o.seconds), o.source].filter(Boolean).join(' · ')))))));
  }
  const find = h('button', {class: 'quiet', type: 'button', onclick: async () => {
    find.disabled = true; said.textContent = 'Searching…';
    try { options = (await api(`songs/${s.id}/find`, {title: title.value, artist: artist.value})).options; turn++; picked = null; draw(); said.textContent = options.length ? '' : 'Nothing found. Your own words and picture work too.'; } catch (e) { said.textContent = e.message; }
    find.disabled = false;
  }}, 'Search online');
  const save = h('button', null, 'Use this');
  const form = h('form', {onsubmit: async e => {
    e.preventDefault(); save.disabled = true; said.textContent = '';
    const f = new FormData(); f.append('request', JSON.stringify({title: title.value, artist: artist.value, option: picked})); if (own) f.append('cover', own);
    try { const r = await api(`songs/${s.id}/names`, f); done(r); if (r.missed) { said.textContent = 'The names are saved, but that cover couldn’t be loaded. Pick another one.'; } else box.close(); } catch (x) { said.textContent = x.message; }
    save.disabled = false;
  }}, h('div', {class: 'isnow'}, pic, h('div', {class: 'pubfields'}, h('label', {for: 'is-title'}, h('span', null, 'Song'), title), h('label', {for: 'is-artist'}, h('span', null, 'Artist'), artist))),
    h('div', {class: 'row'}, file, h('label', {class: 'button quiet', for: 'is-cover'}, 'My own cover'), find, save), said);
  const box = h('dialog', {class: 'sure picker isit', 'aria-label': 'Which song is it?', onclose: () => box.remove()}, h('header', null, h('h2', null, 'Which song is it?'), h('button', {class: 'quiet', onclick: () => box.close()}, 'Close')), form,
    h('p', {class: 'dim'}, 'Pick one to take its names and cover.'), list);
  draw(); said.textContent = options.length ? '' : s.names === 'off' ? 'Looking online is off in the settings. “Search online” asks once.' : 'Nothing like it was found. Check the words and search again.';
  document.body.append(box); box.showModal();
}
