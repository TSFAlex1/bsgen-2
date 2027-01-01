import {h, api, icon, I} from './lib.js';

// Everything for putting a map on BeatSaver. The person uploads it.
const SIGN = {fail: '✕', warn: '!', pass: '✓'};
export default async function publish(name) {
  const at = encodeURIComponent(name), P = await api(`library/${at}/publish`), id = k => 'pub-' + k; let cover = null;
  const field = (k, label, v, help) => h('label', {for: id(k)}, h('span', null, label, help && h('small', null, help)), h('input', {type: 'text', id: id(k), value: v, maxlength: 200}));
  const said = h('p', {role: 'status'}), copied = h('p', {role: 'status', class: 'dim'}); // the app's own messages would be behind the dialog
  const copy = (text, done) => async () => { try { await navigator.clipboard.writeText(text()); copied.textContent = done; } catch { copied.textContent = 'The browser didn’t allow copying. Select the text and copy it yourself.'; } };
  const words = h('textarea', {id: id('text'), rows: 9, maxlength: 10000}, P.description), title = h('input', {type: 'text', id: id('name'), value: P.name, maxlength: 200}), pic = h('img', {src: `api/library/${at}/cover`, alt: '', onerror: e => { e.target.hidden = true; }});
  const coverIn = h('input', {type: 'file', class: 'sr', id: id('cover'), accept: '.jpg,.jpeg,.png,.webp', onchange: e => { cover = e.target.files[0] || null; if (cover) { pic.hidden = false; pic.src = URL.createObjectURL(cover); } }});
  const yes = h('input', {type: 'checkbox', id: id('ok'), onchange: () => { save.disabled = !yes.checked; }}), save = h('button', {disabled: true, onclick: async () => {
    save.disabled = true;
    try {
      const f = new FormData(), get = k => box.querySelector('#' + id(k)).value; f.append('request', JSON.stringify({title: get('title'), sub: get('sub'), artist: get('artist'), mapper: get('mapper')})); if (cover) f.append('cover', cover);
      const r = await fetch(`api/library/${at}/publish`, {method: 'POST', body: f}); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'That didn’t work.');
      const a = h('a', {href: URL.createObjectURL(await r.blob()), download: `${title.value.replace(/[<>:"/\\|?*]/g, '_') || 'map'}.zip`}); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 6e4); said.textContent = 'The zip to upload is in your downloads.';
    } catch (e) { said.textContent = e.message; } save.disabled = !yes.checked; }}, icon(I.down, 16), 'Download the zip');
  const step = (n, t, ...kids) => h('section', null, h('h3', null, h('i', null, n), t), kids);
  const box = h('dialog', {class: 'sure publish', 'aria-label': 'Publish on BeatSaver', onclose: () => box.remove()}, h('header', null, h('h2', null, 'Publish on BeatSaver'), h('button', {class: 'quiet', onclick: () => box.close()}, 'Close')),
    h('p', {class: 'dim'}, 'This gets everything ready. You upload it yourself, with your own account. Nothing is sent from here.'),
    step(1, 'Is it ready?', h('ul', {class: 'pubchecks'}, P.checks.map(c => h('li', null, h('i', {class: c.state, 'aria-label': {fail: 'Has to change', warn: 'Look at it', pass: 'Fine'}[c.state]}, SIGN[c.state]), h('span', null, h('b', null, c.title), c.note && h('small', null, c.note)))))),
    step(2, 'In the map', h('div', {class: 'pubfields'}, field('title', 'Song', P.title), field('sub', 'Under the title', P.sub), field('artist', 'Artist', P.artist), field('mapper', 'Mapper', P.mapper, 'BeatSaver asks AI maps to say so here, so that part stays')),
      h('div', {class: 'row'}, pic, coverIn, h('label', {class: 'button quiet', for: id('cover')}, 'Another cover'), h('span', {class: 'dim'}, 'It’s cut to a square if it isn’t one.'))),
    step(3, 'For the upload page', h('div', {class: 'pubfields'}, h('label', {for: id('name')}, h('span', null, 'Title'), title), h('label', {for: id('text')}, h('span', null, 'Description', h('small', null, 'Add who the song is by and where to get it')), words)),
      h('div', {class: 'row'}, h('button', {class: 'quiet', onclick: copy(() => title.value, 'Title copied')}, 'Copy title'), h('button', {class: 'quiet', onclick: copy(() => words.value, 'Description copied')}, 'Copy description'), h('span', {class: 'dim'}, `Tags that fit: ${P.tags.join(', ')}, and the music’s genre`)), copied),
    step(4, 'Upload it', h('ol', null, h('li', null, 'Download the zip below and open BeatSaver’s upload page.'), h('li', null, 'Paste the title and the description, and pick the tags.'), h('li', null, h('b', null, 'Say there that an AI mapping tool was used. '), 'BeatSaver allows AI maps and asks for this.'), h('li', null, 'Drop the zip in and check the preview.')),
      h('label', {class: 'pubok', for: id('ok')}, yes, h('span', null, 'I played it, I may share this song, and I’ll mark the map as AI made.')), h('div', {class: 'row'}, save, h('a', {class: 'button quiet', href: P.upload, target: '_blank', rel: 'noopener'}, 'Open BeatSaver')), said),
    h('p', {class: 'dim'}, P.ai));
  document.body.append(box); box.showModal();
}
