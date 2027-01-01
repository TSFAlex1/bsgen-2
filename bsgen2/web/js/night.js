import {fill, h, api, oops, toast, store, prefs, doneBy, clock} from './lib.js';

// "Start later": waiting maps at a set time, training after them, then the computer sleeps. The server keeps the plan, so the page can be closed.
const TRAIN = [['', 'Nothing'], ['quick', 'Quick try'], ['evening', 'Evening'], ['night', 'Overnight'], ['own', 'As set on the Train page']], THEN = [['nothing', 'Leave it on'], ['sleep', 'Sleep'], ['off', 'Turn off']];
const SAY = {waiting: 'Waiting to begin', maps: 'Making the maps', training: 'Training', count: 'All done', done: 'The plan is finished'};
export default function night(app) {
  const val = store.get('night', {time: '01:00', train: '', then: 'sleep'}), box = h('details', {class: 'night athome', open: false}); let D = null, timer = null, over = false, shape = '';
  const keep = () => store.set('night', val);
  const at = () => { if (!val.time) return null; const [a, b] = val.time.split(':').map(Number), t = new Date(); t.setHours(a, b, 0, 0); if (t <= new Date()) t.setDate(t.getDate() + 1); return t.getTime() / 1000; };
  async function training() {
    if (!val.train) return null;
    const t = store.get('train', {}), T = await api('train');
    if (val.train === 'own') return {options: Object.fromEntries(T.steps.map(s => [s.id, t[s.id] || {}])), skip: t.skip || [], rules: t.rules || {goes: 2}};
    const p = T.plans.find(x => x.id === val.train), options = Object.fromEntries(T.steps.map(s => [s.id, {...(t[s.id] || {}), ...(p.options[s.id] || {})}]));
    return {options, skip: t.skip || [], rules: t.rules || {goes: 2}};
  }
  async function go() { try { await api('night', {at: at(), train: await training(), then: val.then}); shape = ''; await look(true); box.open = true; } catch (e) { oops(e); } }
  const cancel = async () => { try { await api('night', undefined, 'DELETE'); toast('The plan is off. Waiting maps go on now.'); await look(true); } catch (e) { oops(e); } };
  const select = (k, all, label) => h('label', null, h('span', null, label), h('select', {onchange: e => { val[k] = e.target.value; keep(); draw(); }}, all.map(([value, t]) => h('option', {value, selected: val[k] === value}, t))));
  function draw() {
    const P = D?.plan, on = P && P.state !== 'done', n = D?.waiting || 0;
    box.hidden = !D?.here; box.classList.toggle('on', !!on);
    const name = on ? h('summary', null, h('b', null, SAY[P.state]), P.state === 'waiting' && ` at ${new Date(P.at * 1000).toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'})}`, P.state === 'count' && `, ${P.then === 'off' ? 'turning off' : 'going to sleep'} in ${P.left} s`) : h('summary', null, 'Start later, overnight');
    if (on) { box.open = true; return fill(box, name, h('p', {class: 'dim'}, [n > 0 && `${n} ${n === 1 ? 'map waits' : 'maps wait'}`, P.train && P.state !== 'training' && 'then training', P.then !== 'nothing' && P.state !== 'count' && `then the computer ${P.then === 'off' ? 'turns off' : 'sleeps'}`].filter(Boolean).join(', ').replace(/^./, c => c.toUpperCase()) || 'Nothing else is planned.'), P.error && h('p', {class: 'note bad'}, P.error),
      h('div', {class: 'row small'}, h('button', {class: P.state === 'count' ? '' : 'quiet', onclick: cancel}, P.state === 'count' ? 'Keep it on' : 'Cancel the plan'))); }
    fill(box, name, P?.error && h('p', {class: 'note bad'}, P.error), h('p', {class: 'dim'}, 'Set it first, then add maps: they wait for the time. The app has to stay open.'),
      h('div', {class: 'nightset'}, h('label', null, h('span', null, 'Begin at'), h('input', {type: 'time', value: val.time, onchange: e => { val.time = e.target.value; keep(); draw(); }})), select('train', TRAIN, 'Then train'), select('then', THEN, 'When all is done')),
      h('div', {class: 'row small'}, h('button', {onclick: go}, val.time ? 'Plan it' : 'Begin now'), h('span', {class: 'dim'}, n ? `${n} ${n === 1 ? 'map is' : 'maps are'} waiting now` : '')));
  }
  async function look(force) {
    clearTimeout(timer); if (over) return; const d = await api('night').catch(() => null); if (over) return; if (d) { D = d; const now = JSON.stringify(d); if (force === true || now !== shape && !box.contains(document.activeElement) || d.plan && d.plan.state !== 'done') draw(); shape = now; }
    timer = setTimeout(look, D?.plan?.state === 'count' ? 1000 : D?.plan ? 3000 : 10000);
  }
  look(); return {box, look, close: () => { over = true; clearTimeout(timer); }};
}
