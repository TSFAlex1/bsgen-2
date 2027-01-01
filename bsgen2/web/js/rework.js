import {fill, h, api, toast, oops, clock, clamp, about} from './lib.js';
import {app as _app, follow} from './app.js';

// Changing a finished map: a part written again, other game modes, and the way back.
export default function rework(name, M, {level, seek, reload}) {
  const at = encodeURIComponent(name), S = {a: null, b: null, rhythm: 'keep', variety: 1, follow: ''}, LONGEST = 120;
  const shade = h('div', {class: 'part', hidden: true}, h('i', {'data-end': 'a'}), h('i', {'data-end': 'b'})), layer = h('div', {class: 'partlayer', 'aria-hidden': 'true'}, shade);
  const from = h('input', {type: 'number', min: 0, max: M.seconds, step: .1, 'aria-label': 'Start in seconds', placeholder: 'Start'}), to = h('input', {type: 'number', min: 0, max: M.seconds, step: .1, 'aria-label': 'End in seconds', placeholder: 'End'});
  const go = h('button', {onclick: start}, 'Rewrite this part'), said = h('p', {class: 'dim', 'aria-live': 'polite'}), extra = h('div');
  function show() {
    const on = S.a != null && S.b != null; shade.hidden = !on;
    if (on) { shade.style.left = S.a / M.seconds * 100 + '%'; shade.style.width = (S.b - S.a) / M.seconds * 100 + '%'; }
    if (document.activeElement !== from) from.value = S.a == null ? '' : S.a.toFixed(1); if (document.activeElement !== to) to.value = S.b == null ? '' : S.b.toFixed(1);
    const L = level(), n = on ? L.notes.filter(x => x[0] >= S.a && x[0] < S.b).length : 0, long = on && S.b - S.a > LONGEST;
    go.disabled = !on || S.b - S.a < 1 || long || !M.changeable;
    fill(said, !M.changeable ? 'This map is in the game’s newest file format, which can’t be changed here yet.' : long ? 'That’s more than two minutes. Pick a shorter part.' : on ? `${clock(S.a)} to ${clock(S.b)} of ${L.label}, ${n} notes. Everything outside stays as it is.` : 'Drag over the song above, or type the seconds.');
  }
  // drag on the wave to choose, or pull an edge
  let hold = null;
  const time = e => { const r = layer.getBoundingClientRect(); return clamp((e.clientX - r.left) / r.width, 0, 1) * M.seconds; };
  layer.addEventListener('pointerdown', e => { if (e.button) return; const t = time(e), end = e.target.dataset?.end; layer.setPointerCapture(e.pointerId); hold = {fixed: end === 'a' ? S.b : end === 'b' ? S.a : t, x: e.clientX, t, moved: !!end}; });
  layer.addEventListener('pointermove', e => { if (!hold) return; if (!hold.moved && Math.abs(e.clientX - hold.x) < 5) return; hold.moved = true; const t = time(e); S.a = Math.min(t, hold.fixed); S.b = Math.max(t, hold.fixed); show(); });
  layer.addEventListener('pointerup', () => { if (hold && !hold.moved) seek(hold.t); hold = null; }); layer.addEventListener('pointercancel', () => { hold = null; });
  for (const [box, k] of [[from, 'a'], [to, 'b']]) { box.oninput = () => { S[k] = box.value === '' ? null : clamp(+box.value, 0, M.seconds); show(); }; box.onchange = () => { if (S.a != null && S.b != null && S.a > S.b) [S.a, S.b] = [S.b, S.a]; show(); }; }
  const pick = (key, label, options) => h('div', {class: 'seg', role: 'radiogroup', 'aria-label': label}, options.map(([v, t, title]) => h('label', {title}, h('input', {type: 'radio', name: 'part-' + key, checked: S[key] === v, onchange: () => { S[key] = v; on.hidden = S.rhythm !== 'new'; }}), h('span', null, t))));
  const on = h('select', {hidden: true, 'aria-label': 'What the new rhythm follows', title: 'What the new rhythm follows. One sound needs the song to be split first.', onchange: e => { S.follow = e.target.value; }}, [['', M.details?.settings?.follow ? 'As the map does' : 'On the whole song'], ...(M.details?.settings?.follow ? [['all', 'On the whole song']] : []), ['vocals', 'On the vocals'], ['drums', 'On the drums'], ['bass', 'On the bass'], ['melody', 'On the melody']].map(([value, t]) => h('option', {value}, t)));

  let job = null;
  const heard = j => {
    if (!job || j?.id !== job) return;
    if (['queued', 'running'].includes(j.state)) { go.disabled = true; fill(extra, h('div', {class: 'bar'}, h('i', {style: {width: j.part * 100 + '%'}})), h('div', {class: 'row small'}, h('span', {class: 'dim'}, j.state === 'queued' ? 'Waiting for the map before it' : j.left == null ? 'Listening to the song' : `${about(j.left)} left`), h('button', {class: 'quiet', onclick: () => api(`jobs/${job}/stop`, undefined, 'POST').catch(oops)}, 'Stop'))); return; }
    job = null; fill(extra, j.error && h('p', {class: 'note bad'}, j.error)); show();
    if (j.state === 'done' && j.what.spots === 0) toast(j.what.left ? 'Nothing better was found for those spots. Try “Rewrite a part” or “Edit” there.' : 'No weak spots found');
    else if (j.state === 'done') { toast(j.what.spots ? `${j.what.spots} ${j.what.spots === 1 ? 'spot' : 'spots'} written again${j.what.left ? `, ${j.what.left} stay` : ''}. Undo brings the old ones back.` : 'That part is new. Undo brings the old one back.'); reload(); }
  };
  _app.listeners.add(heard);
  function start() { return send({start: S.a, end: S.b, rhythm: S.rhythm, variety: S.variety, follow: S.rhythm === 'new' && S.follow || null}); }
  function fix() { return send({spots: true}); }
  async function send(what) {
    if (job) { toast('This map is being changed already'); return; }
    go.disabled = true;
    try { const j = await api(`library/${at}/rewrite`, {difficulty: level().name, ...what}); job = j.id; heard(j); if (!_app.following) follow(j.id); } catch (e) { oops(e); show(); }
  }
  api('jobs').then(all => { const j = all.find(x => x.what.kind === 'rewrite' && x.what.map === name && ['queued', 'running'].includes(x.state)); if (j) { job = j.id; heard(j); } }).catch(() => {});

  const undo = h('button', {class: 'quiet', disabled: !M.undo, title: 'Takes the last change of this map back', onclick: async () => { undo.disabled = true; try { await api(`library/${at}/undo`, {}); toast('The last change is taken back'); reload(); } catch (e) { oops(e); undo.disabled = false; } }}, M.undo ? `Undo (${M.undo})` : 'Undo');
  const part = h('section', {class: 'panel rework'}, h('header', {class: 'withfind'}, h('div', null, h('h2', null, 'Rewrite a part'), said), undo),
    h('div', {class: 'row'}, h('div', {class: 'span'}, from, h('span', null, 'to'), to, h('span', null, 's')), pick('rhythm', 'Rhythm', [['keep', 'Same rhythm', 'New patterns on the hits that are there'], ['new', 'New rhythm', 'Other hits as well']]), on,
      pick('variety', 'How different', [[.85, 'Safe'], [1, 'Normal'], [1.2, 'Wild']]), h('button', {class: 'quiet', onclick: () => S.a != null && seek(Math.max(S.a - 2, 0))}, 'Play from there'), go), extra);

  const want = new Set(M.modes.filter(m => m.there && m.mine).map(m => m.name)), boxes = h('div', {class: 'modes'});
  const NOTE = {OneSaber: 'The right hand takes the strongest hits, down and up in turn', NoArrows: 'Every note can be cut any way', '90Degree': 'The lanes turn up to 45° to each side', '360Degree': 'The lanes turn all the way around'};
  const toggle = async (m, on) => {
    boxes.inert = true; on ? want.add(m.name) : want.delete(m.name);
    try { await api(`library/${at}/modes`, {modes: [...want]}); toast(on ? `${m.label} added` : `${m.label} taken out`); reload(); } catch (e) { oops(e); on ? want.delete(m.name) : want.add(m.name); boxes.inert = false; draw(); }
  };
  const draw = () => fill(boxes, M.modes.map(m => h('label', null, h('span', {class: 'switch'}, h('input', {type: 'checkbox', checked: m.there, disabled: !M.changeable || m.there && !m.mine, onchange: e => toggle(m, e.target.checked)}), h('i')), h('span', null, h('b', null, m.label), h('small', null, m.there && !m.mine ? 'Made by the mapper' : NOTE[m.name])))));
  draw();
  const modes = h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Game modes'), h('p', null, 'Made from this map in a second, and in the same zip. Rewrite a part and they follow.')), boxes);
  show();
  return {layer, part, modes, show, fix, close: () => _app.listeners.delete(heard)};
}
