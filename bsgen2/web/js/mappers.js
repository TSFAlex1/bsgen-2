import {fill, h, api, count, oops, toast, sure} from './lib.js';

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

// one mapper, or a mix such as "A #1 @60 + B #2 @40"
const SHARE = /(.+?) #(\d{1,9}) @(\d{1,3})(?: \+ |$)/gs, MOST = 4;
export function parts(v) {
  const got = [...(v || '').matchAll(SHARE)].map(m => ({name: m[1], id: +m[2], share: +m[3]}));
  if (got.length) return got;
  const one = split(v); return one.name ? [{...one, share: 100}] : [];
}
const join = all => all.length > 1 ? all.map(p => `${p.name} #${p.id} @${p.share}`).join(' + ') : all.length ? all[0].name + (all[0].id ? ` #${all[0].id}` : '') : '';
// moving one share takes from the others, or gives to them, as they stand to each other
function share(all, k, v) {
  const rest = all.filter((_, i) => i !== k), had = rest.reduce((n, p) => n + p.share, 0), left = 100 - v; all[k].share = v;
  rest.forEach(p => { p.share = had ? p.share / had * left : left / rest.length; });
  const whole = rest.map(p => Math.floor(p.share)); let over = left - whole.reduce((a, b) => a + b, 0); rest.forEach((p, i) => { p.share = whole[i] + (over-- > 0 ? 1 : 0); });
}

export default function mapperPick(id, value, put) {
  let all = parts(value), pics = {}, timer = null, asked = 0, saved = {}; const draws = [];
  const people = h('ul', {class: 'mix'}), said = h('div', {class: 'learned dim', role: 'status'}), name = h('input', {type: 'text', maxlength: 60, placeholder: 'Name of this mix', 'aria-label': 'Name of this mix'}), row = h('div', {class: 'row'}), keep = h('div', {class: 'row'}), box = h('div', {class: 'likebox'}, people, row, keep, said);
  const change = () => { asked++; clearTimeout(timer); put(join(all)); draw(); know(); };
  const pick = k => list(p => { pics[p.id] = p.pic; const was = all.findIndex(x => x.id === p.id); if (was >= 0 && was !== k) { toast(`${p.name} is in it already`); return; }
    if (k == null) { const v = Math.round(100 / (all.length + 1)); all.push({name: p.name, id: p.id, share: 0}); share(all, all.length - 1, v); } else all[k] = {name: p.name, id: p.id, share: all[k].share}; change(); });
  function draw() {
    const mix = all.length > 1, known = Object.entries(saved), same = known.find(([, v]) => v === join(all));
    fill(people, all.map((p, k) => { const out = h('output', null, p.share + '%'), r = h('input', {type: 'range', min: 5, max: 95, step: 5, value: p.share, 'aria-label': `How much ${p.name}`, style: {'--p': (p.share - 5) / .9 + '%'}, oninput: () => { share(all, k, +r.value); draws.forEach(f => f()); }, onchange: change});
      draws[k] = () => { r.value = p.share; r.style.setProperty('--p', (p.share - 5) / .9 + '%'); out.textContent = p.share + '%'; };
      return h('li', null, h('button', {id: k ? null : id, type: 'button', class: 'quiet who', title: 'Pick somebody else', onclick: () => pick(k)}, face({name: p.name, pic: pics[p.id]}, 24), p.name), mix && [r, out], h('button', {type: 'button', class: 'quiet small', 'aria-label': `Take ${p.name} out`, onclick: () => { all.splice(k, 1); if (all.length) { const n = all.reduce((a, x) => a + x.share, 0) || 1, first = all[0]; all.forEach(x => { x.share = Math.round(x.share / n * 100); }); if (all.length === 1) first.share = 100; else share(all, 0, first.share); } change(); }}, '✕')); }));
    draws.length = all.length;
    fill(row, !all.length && h('button', {id, type: 'button', class: 'quiet who', onclick: () => pick(0)}, 'Pick a mapper'), all.length > 0 && all.length < MOST && all.every(p => p.id) && h('button', {type: 'button', class: 'quiet', onclick: () => pick(null)}, 'Mix in another'),
      known.length > 0 && h('select', {'aria-label': 'Your mixes', onchange: e => { all = parts(saved[e.target.value]); change(); }}, h('option', {value: '', selected: !same, disabled: true}, 'Your mixes'), known.map(([n]) => h('option', {value: n, selected: same?.[0] === n}, n))));
    fill(keep, mix && (same ? [h('span', {class: 'dim'}, `Saved as “${same[0]}”`), sure(`Delete the mix ${same[0]}`, async () => { saved = await api('mixes', {name: same[0]}); draw(); })]
      : [name, h('button', {type: 'button', class: 'quiet', onclick: async () => { try { saved = await api('mixes', {name: name.value, value: join(all)}); name.value = ''; toast('Mix saved'); draw(); } catch (e) { oops(e); } }}, 'Save this mix')]));
    if (!all.length) fill(said); else if (!all[0].id) fill(said, h('p', null, 'Only by what the model knows. Pick them from the list to use their maps too.'));
  }
  async function know() {
    const who = all.filter(p => p.id); if (!who.length) return; const mine = ++asked; clearTimeout(timer);
    try {
      const got = await Promise.all(who.map(p => api('people/' + p.id, {name: p.name}))); if (mine !== asked) return;
      const more = who.length > 1, lead = p => more ? h('b', null, p.name + ' ') : '';
      fill(said, who.map((p, k) => { const r = got[k]; return h('p', null, lead(p), r.state === 'working' ? r.of ? `Reading their maps, ${r.done} of ${r.of}` : 'Looking for their best liked maps' : r.state === 'failed' ? r.error : `${more ? '' : 'Learned from '}${r.about.maps} maps. Next to other mappers: ${r.about.traits.join(', ') || 'close to what most do'}.`); }));
      if (got.some(r => r.state === 'working')) timer = setTimeout(() => box.isConnected && know(), 700);
    } catch (e) { if (mine === asked) fill(said, h('p', null, e.message)); }
  }
  draw(); setTimeout(know); api('mixes').then(m => { saved = m; draw(); }).catch(() => {}); return box;
}
