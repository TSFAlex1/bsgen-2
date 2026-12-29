import {fill, $, h, api, oops, toast, clock, about, doneBy, count, bytes, fix, store, icon, I} from './lib.js';
import {lines, legend, bars} from './charts.js';
const head = (t, p, ...x) => h('header', {class: 'pagehead'}, h('div', {class: 'grow'}, h('h1', null, t), h('p', null, p)), x);
const dl = rows => h('dl', {class: 'plan'}, rows.filter(r => r[1] != null).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v))));

export async function models(root, app) {
  const fact = {before: 'Surprise before training', after: 'Surprise after training', steps: 'Training steps', maps: 'Difficulties learned from', auc: 'Tells human from AI', windows: 'Phrases learned from', rounds: 'Phrase rounds kept'};
  const pick = h('input', {type: 'file', accept: '.bsmodel,.pt', hidden: true, onchange: e => { const f = e.target.files[0]; e.target.value = ''; if (f) bring(f); }}), bringB = h('button', {onclick: () => pick.click()}, 'Import a model');
  let D = null, renaming = null;
  const act = async (go, said) => { try { draw(await go()); if (said) toast(said); } catch (e) { oops(e); draw(D); } };
  async function bring(f) {
    bringB.disabled = true; bringB.textContent = 'Importing…';
    const b = new FormData(); b.append('file', f); await act(() => api('models/import', b), 'Model imported. Select it to use it.'); bringB.disabled = false; bringB.textContent = 'Import a model';
  }
  const save = m => act(() => api('models/save', {kind: m.kind}), 'Saved. New training can’t replace this copy.');
  function choice(m, o) {
    const input = h('input', {type: 'radio', name: m.kind, checked: m.choice === o.value, onchange: () => act(() => api('models', {[m.kind]: o.value}), `${m.name} switched`)});
    if (renaming === o.saved && o.saved) {
      const t = h('input', {type: 'text', value: o.label, maxlength: 60, 'aria-label': 'New name'}), done = () => { renaming = null; act(() => api('models/saved/' + o.saved, {name: t.value}), 'Renamed'); };
      setTimeout(() => { t.focus(); t.select(); });
      t.onkeydown = e => { if (e.key === 'Enter') done(); if (e.key === 'Escape') { renaming = null; draw(D); } };
      return h('div', {class: 'saved renaming'}, t, h('button', {onclick: done}, 'Save'), h('button', {class: 'quiet', onclick: () => { renaming = null; draw(D); }}, 'Cancel'));
    }
    const label = h('label', null, input, h('span', null, h('b', null, o.label), o.size && h('small', null, bytes(o.size)), o.note && h('small', {class: 'why'}, o.note)));
    if (o.value === 'trained') return h('div', {class: 'saved'}, label, h('div', {class: 'acts'}, h('button', {class: 'quiet', onclick: () => save(m)}, 'Save a copy')));
    if (!o.saved) return label;
    return h('div', {class: 'saved'}, label, h('div', {class: 'acts'},
      h('button', {class: 'quiet', onclick: () => { renaming = o.saved; draw(D); }}, 'Rename'), h('a', {class: 'button quiet', href: `api/models/saved/${o.saved}/export`, download: ''}, 'Export'),
      m.checks && h('button', {class: 'quiet', title: 'Writes the same unseen songs with this model and the original', onclick: async () => { try { await api('train/check', {...(store.get('train', {}).check || {}), saved: o.saved}); app.go('train'); } catch (e) { oops(e); } }}, 'Check'),
      h('button', {class: 'quiet danger', onclick: () => { if (confirm(`Delete “${o.label}”? This can’t be undone.`)) act(() => api('models/saved/' + o.saved, undefined, 'DELETE'), 'Deleted'); }}, 'Delete')));
  }
  const draw = d => {
    D = d; const b = d.benchmark;
    fill(root, head('Models', 'What writes your maps, and which version of each is in use. Save trained models to keep them, or export them for another computer.', pick, bringB),
      h('div', {class: 'trio four'}, d.models.map(m => h('section', {class: 'panel model'}, h('header', null, h('h2', null, m.name), h('p', null, m.does)),
        h('div', {class: 'choices', role: 'radiogroup', 'aria-label': m.name}, m.options.map(o => choice(m, o))),
        dl([['In use', m.source === 'saved' ? m.using : m.source === 'base' ? (m.kind === 'critic' ? 'None' : 'bsgen 1.5 as released') : m.source === 'trained' ? 'Trained here' : 'Comes with the app'], ...Object.entries(m.facts).filter(([k, v]) => k in fact && typeof v !== 'object').map(([k, v]) => [fact[k], k === 'auc' ? Math.round(v * 100) + '%' : typeof v === 'number' ? (v % 1 ? fix(v, 3) : count(v)) : v])])))),
      b && h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Measured against bsgen 1.5.3'), h('p', null, b.note)),
        h('div', {class: 'scroll'}, h('table', null, h('thead', null, h('tr', null, ['Measurement', 'bsgen 1.5.3', 'With the playtester', b.rows.some(r => r.human) && 'Human maps', 'Result'].filter(Boolean).map(x => h('th', null, x)))), h('tbody', null, b.rows.map(r => h('tr', null, h('td', null, h('b', null, r.name), h('small', null, r.about)), h('td', null, r.old), h('td', null, r.new), b.rows.some(r => r.human) && h('td', null, r.human ?? '–'), h('td', null, h('span', {class: 'verdict ' + r.verdict}, {better: 'Better', same: 'No clear change', worse: 'Worse'}[r.verdict])))))))));
  };
  draw(await api('models'));
  root.ondragover = e => e.preventDefault(); root.ondrop = e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) bring(f); };
  return () => { root.ondragover = root.ondrop = null; };
}

export async function train(root) {
  const val = store.get('train', {}); let timer, stop = false, busy = false, D = null, P = null, shape = '', planWait, planTurn = 0;
  const whole = h('section', {class: 'panel whole'}), maps = h('section', {class: 'panel maps'}), steps = h('section', {class: 'panel steps'}), curves = h('div', {class: 'trio two'}), dataset = h('section', {class: 'panel'});
  const tail = h('pre', {id: 'log', class: 'tall'}), output = h('details', {class: 'panel output'}, h('summary', null, h('h2', null, 'Output')), tail);
  root.append(head('Train', 'Teach the models from maps by people, on your own graphics card.'), h('div', {class: 'desk'}, h('div', {class: 'stack'}, whole, maps, steps, curves), h('div', {class: 'stack'}, dataset, output)));
  const skip = () => val.skip ||= [], keep = () => store.set('train', val), given = () => Object.fromEntries(D.steps.map(s => [s.id, val[s.id] || {}])), F = () => (val.data ||= {}).filters ||= {};
  const halt = () => api('train-stop', undefined, 'POST').then(load).catch(oops);

  // how many maps fit and how long it all takes, asked again after every change
  function plan() {
    clearTimeout(planWait); if (!P) drawTimes();
    planWait = setTimeout(async () => { const mine = ++planTurn; try { const r = await api('train-plan', {options: given(), skip: skip()}); if (mine === planTurn && !stop) { P = r; drawTimes(); } } catch (e) { console.error(e); } }, 200);
  }
  const fits = h('div', {class: 'fits', 'aria-live': 'polite'}), wholeTime = h('span'), planTimes = {}, stepTimes = {};
  function drawTimes() {
    for (const [k, el] of Object.entries(planTimes)) el.textContent = P ? about(P.plans[k]) : '…';
    for (const [k, el] of Object.entries(stepTimes)) if (D.running !== k) el.textContent = P ? about(P.steps[k]) : '…';
    const again = P ? (val.goes ?? 2) * ['rhythm', 'phrases'].filter(i => !skip().includes(i)).reduce((t, i) => t + P.steps[i], 0) : 0;
    wholeTime.textContent = P ? `${about(P.whole)}, ${doneBy(P.whole)}${again ? `. Extra goes would add up to ${about(again)}` : ''}` : '';
    const asked = val.data?.maps ?? D.steps[0].options[0].default, one = (n, t, c) => h('div', {class: c || ''}, h('b', null, n.toLocaleString('en')), h('span', null, t));
    fill(fits, !P ? h('p', {class: 'dim'}, 'Counting the maps that fit…') : P.fit == null ? h('p', {class: 'dim'}, 'How many maps fit shows once the list of all maps is here. Step 1 gets it.')
      : [one(P.fit, F().stars ? 'maps fit, before stars' : 'maps fit'), one(P.mine, 'of them already here'), P.left_out > 0 && one(P.left_out, 'here that don’t fit, so nothing learns from them')],
      P?.fit != null && asked > P.fit && h('p', {class: 'dim wide'}, `You asked for ${count(asked)}, so step 1 gets every map that fits. Fewer likes or votes let more in.`));
  }

  // which maps to learn from
  function filterRow(f, on) {
    const now = () => F()[f.key] ?? f.default, same = (a, b) => JSON.stringify(a) === JSON.stringify(b), id = 'f-' + f.key;
    const put = v => { if (same(v, f.default) || v == null) delete F()[f.key]; else F()[f.key] = v; keep(); row.classList.toggle('changed', f.key in F()); changedCount(); plan(); };
    const num = (v, name, set, own) => h('input', {type: 'number', id: own, min: f.min, max: f.max, step: f.step, value: v, disabled: on, 'aria-label': name, onchange: e => { const x = e.target.value === '' ? NaN : +e.target.value; set(isNaN(x) ? null : Math.min(Math.max(x, f.min), f.max), e.target); }});
    const three = () => { const other = D.steps[0].filters.find(x => x.key === f.against), no = () => F()[other.key] ?? [], order = f.options.map(o => o.value);
      return h('div', {class: 'tagpick three'}, f.options.map(o => { const b = h('button', {type: 'button', disabled: on, onclick: () => {
          const was = now().includes(o.value) ? 1 : no().includes(o.value) ? 2 : 0, flip = (list, yes) => order.filter(x => x === o.value ? yes : list.includes(x)), out = flip(no(), was === 1);
          if (out.length) F()[other.key] = out; else delete F()[other.key];
          put(flip(now(), was === 0)); show(); }}, o.label);
        const show = () => { const s = now().includes(o.value) ? 'only' : no().includes(o.value) ? 'not' : ''; b.className = s; b.setAttribute('aria-label', o.label + (s === 'only' ? ', only this' : s === 'not' ? ', left out' : '')); };
        show(); return b; })); };
    const make = {
      tags: () => f.against ? three() : h('div', {class: 'tagpick'}, f.options.map(o => h('label', null, h('input', {type: 'checkbox', checked: now().includes(o.value), disabled: on, onchange: e => put(f.options.map(x => x.value).filter(x => x === o.value ? e.target.checked : now().includes(x)))}), h('span', null, o.label)))),
      span: () => h('div', {class: 'span'}, [0, 1].map(i => [i ? h('span', null, 'to') : '', num(now()[i], `${f.label}, ${i ? 'most' : 'least'}`, (x, el) => { const v = [...now()]; v[i] = x ?? f.default[i]; if (v[0] > v[1]) v[i] = v[1 - i]; el.value = v[i]; put(v); })])),
      select: () => h('select', {id, disabled: on, onchange: e => put(e.target.value)}, f.options.map(o => h('option', {value: o.value, selected: o.value === now()}, o.label))),
      switch: () => h('label', {class: 'switch'}, h('input', {type: 'checkbox', id, checked: now(), disabled: on, onchange: e => put(e.target.checked)}), h('i')),
      number: () => h('div', {class: 'span'}, f.unit === 'at most' && h('span', null, 'at most'), num(now(), f.label, (x, el) => { el.value = x ?? f.default; put(x); }, id), f.unit && f.unit !== 'at most' && h('span', null, f.unit)),
      text: () => h('input', {type: 'text', id, value: now(), placeholder: f.placeholder, disabled: on, onchange: e => put(e.target.value.trim())})};
    const row = h('div', {class: `filter ${f.type}${f.key in F() ? ' changed' : ''}`}, h('div', {class: 'what'}, h('label', {for: ['tags', 'span'].includes(f.type) ? null : id}, f.label), f.help && h('p', null, f.help)), make[f.type]());
    return row;
  }
  const changedSum = h('span'), resetB = h('button', {class: 'quiet', onclick: () => { val.data.filters = {}; keep(); drawMaps(); plan(); }}, 'Reset filters');
  const changedCount = () => { const all = D.steps[0].filters, n = all.filter(f => f.key in F()).length, more = all.filter(f => f.group !== 'quality' && f.key in F()).length; resetB.hidden = !n; fill(changedSum, more ? `${more} changed` : 'Style, stars, length, music, mappers, words'); };
  function drawMaps() {
    const on = !!D.running, all = D.steps[0].filters, of = g => all.filter(f => f.group === g && !all.some(x => x.against === f.key)).map(f => filterRow(f, on));
    const more = h('details', {class: 'more', open: store.get('filtersOpen', false), ontoggle: () => store.set('filtersOpen', more.open)}, h('summary', null, h('b', null, 'More filters'), changedSum),
      Object.entries(D.filter_groups).filter(([g]) => g !== 'quality').map(([g, name]) => h('section', null, h('h3', null, name), of(g))));
    fill(maps, h('header', {class: 'withfind'}, h('div', null, h('h2', null, 'Maps to learn from'), h('p', null, 'These hold for every step below, for maps you already have as well.')), resetB), fits, h('div', {class: 'filterlist'}, of('quality')), more);
    changedCount();
  }

  // everything, one step after the other
  const had = i => D.once.includes(i) && !val[i]?.again;
  function drawWhole() {
    const d = D, A = d.auto, on = A?.state === 'running', named = i => d.steps.find(s => s.id === i)?.name, todo = d.steps.filter(s => !skip().includes(s.id) && !had(s.id)), picked = d.plans.find(p => p.id === val.plan) || null;
    if (d.running) {
      const left = d.whole_left ?? d.step_left, at = on ? A.done.length : -1, mark = (i, k) => k < at ? A.missed.includes(i) ? 'missed' : 'done' : k === at ? 'now' : '';
      return fill(whole, h('div', {class: 'now'}, h('div', {class: 'grow'}, h('h2', null, on ? `Step ${Math.min(at + 1, A.steps.length)} of ${A.steps.length}: ${named(A.now) || 'finishing'}` : named(d.running)), h('p', null, 'You can close this page. Leave the app open and the computer on.'), on && A.go > 0 && h('p', null, `Extra go ${A.go} of ${A.goes}, because a model isn’t clearly better than the original yet.`)), h('button', {class: 'quiet', onclick: halt}, on ? 'Stop everything' : 'Stop')),
        h('div', {class: 'eta'}, h('b', null, left == null ? 'Working it out…' : `${about(left)} left`), left > 600 && h('span', null, doneBy(left))),
        on ? h('ol', {class: 'run'}, A.steps.map((i, k) => h('li', {class: mark(i, k)}, h('span', null, named(i)), h('em', null, k < at ? (A.missed.includes(i) ? 'Didn’t work' : 'Done') : k === at ? (d.step_left != null ? `${about(d.step_left)} left` : '') : about(d.times?.[i]))))) : '');
    }
    const use = p => { val.plan = p.id; for (const [k, o] of Object.entries(p.options)) val[k] = {...val[k], ...o}; keep(); drawWhole(); drawSteps(); plan(); };
    const more = P && todo.some(s => s.id === 'data') ? Math.max(Math.min(val.data?.maps ?? 1500, P.fit ?? 1e9) - (P.mine ?? d.maps), 0) * d.map_bytes : 0;
    fill(whole, h('header', null, h('h2', null, 'Train everything'), h('p', null, 'Gets the maps, then runs every ticked step below by itself.')),
      A && h('p', {class: 'note ' + (A.state === 'failed' ? 'bad' : '')}, A.state === 'done' ? `The last run finished in ${clock(A.ended - A.began)}.${A.missed.length ? ` This didn’t work: ${A.missed.map(named).join(', ')}. The output says why.` : ''}` : A.state === 'stopped' ? 'The last run was stopped. Finished steps are kept.' : `“${named(A.error)}” stopped with an error, so the rest didn’t run. ${A.why || 'The output says why.'}`),
      Object.keys(d.results).length > 0 && h('ul', {class: 'results'}, Object.entries(d.results).map(([k, x]) => h('li', null, h('b', null, x.name), h('span', {class: 'verdict ' + (x.verdict === 'better' ? 'better' : x.verdict === 'worse' ? 'worse' : 'same')}, {better: 'Better', same: 'Not clearly better', worse: 'Worse', unsure: 'Too few songs'}[x.verdict] || 'Not checked'), h('span', {class: 'dim'}, x.closer == null ? '' : k === 'player' ? `Loses ${fix(Math.abs(x.closer), 0)}% ${x.closer < 0 ? 'more' : 'fewer'} points than bsgen 1.5’s` : `${fix(Math.abs(x.closer), 0)}% ${x.closer < 0 ? 'further from' : 'closer to'} human maps than bsgen 1.5’s`, x.closer == null ? '' : x.used ? '. In use.' : '. Not in use.')))),
      h('div', {class: 'plans', role: 'group', 'aria-label': 'How far to go'}, d.plans.map(p => h('button', {'aria-pressed': String(picked === p), onclick: () => use(p)}, h('b', null, p.name), planTimes[p.id] = h('span', null, P ? about(P.plans[p.id]) : '…'), h('small', null, p.note)))),
      h('div', {class: 'row'}, h('button', {class: 'primary big', disabled: !todo.length, onclick: () => api('train-all', {options: given(), skip: skip(), goes: val.goes ?? 2}).then(load).catch(oops)}, icon(I.play, 16), todo.length === d.steps.length ? 'Train everything' : `Run ${todo.length} steps`), wholeTime),
      h('label', {class: 'goes'}, h('span', null, 'If the map or rhythm model isn’t clearly better than bsgen 1.5 by then'), h('select', {onchange: e => { val.goes = +e.target.value; keep(); drawTimes(); }}, [[0, 'stop'], [1, 'train it once more'], [2, 'train up to 2 more times'], [3, 'train up to 3 more times'], [5, 'train up to 5 more times']].map(([v, t]) => h('option', {value: v, selected: v === (val.goes ?? 2)}, t)))),
      h('p', {class: 'dim'}, 'Each model is tested on songs it hasn’t seen, and yours is only used once it is measurably better than the original. Extra goes raise the chance of that, but can’t guarantee it.'),
      more > d.free * .3 && h('p', {class: more > d.free * .9 ? 'note bad' : 'dim'}, `The maps need about ${bytes(more)} of disk. ${bytes(d.free)} is free.`));
    drawTimes();
  }
  function drawSteps() {
    const d = D;
    fill(steps, h('header', null, h('h2', null, 'Steps'), h('p', null, 'Tick what “Train everything” includes, or start one by itself.')), h('div', {class: 'steplist'}, d.steps.map(s => {
      const on = d.running === s.id, opt = val[s.id] ||= {}, failed = d.last === s.id && !on && d.code > 0;
      return h('div', {class: 'step' + (on ? ' on' : '') + (skip().includes(s.id) || had(s.id) ? ' off' : '')},
        h('label', {class: 'tick'}, h('input', {type: 'checkbox', 'aria-label': `Include “${s.name}”`, checked: !skip().includes(s.id), disabled: !!d.running, onchange: e => { val.skip = skip().filter(x => x !== s.id); if (!e.target.checked) val.skip.push(s.id); keep(); drawWhole(); drawSteps(); plan(); }})),
        h('div', {class: 'about'}, h('h3', null, s.name), h('p', null, s.note), had(s.id) && h('p', {class: 'dim'}, 'Already trained, so “Train everything” leaves it out.'), failed && h('p', {class: 'note bad'}, 'This stopped with an error. The output says why.')),
        h('div', {class: 'opts'}, s.options.map(o => h('label', null, o.label, h('input', {type: 'number', min: o.min, max: o.max, value: opt[o.key] ?? o.default, disabled: !!d.running, onchange: e => { opt[o.key] = +e.target.value; val.plan = null; keep(); drawWhole(); plan(); }}))),
          ['rhythm', 'map'].includes(s.id) && d.logs[s.id] && h('label', {class: 'check', title: 'Goes on where the last training of this model stopped'}, h('input', {type: 'checkbox', checked: !!opt.resume, disabled: !!d.running, onchange: e => { opt.resume = e.target.checked; keep(); }}), 'Carry on'),
          d.once.includes(s.id) && h('label', {class: 'check', title: 'Trained already, so “Train everything” leaves it out unless this is ticked'}, h('input', {type: 'checkbox', checked: !!opt.again, disabled: !!d.running, onchange: e => { opt.again = e.target.checked; keep(); drawWhole(); drawSteps(); plan(); }}), 'Train again')),
        stepTimes[s.id] = h('span', {class: 'time'}, on ? (d.step_left != null ? `${about(d.step_left)} left` : '…') : P ? about(P.steps[s.id]) : '…'),
        on ? h('button', {class: 'quiet', onclick: halt}, 'Stop') : h('button', {class: 'quiet', disabled: !!d.running, onclick: () => api('train/' + s.id, {...opt, filters: F()}).then(load).catch(oops)}, 'Start')); })));
  }
  function drawCurves() {
    const d = D, seen = k => d.logs[k]?.filter(x => x.event === 'eval') || [];
    fill(curves, ...[['rhythm', 'Rhythm model', 'Surprise at human rhythms, lower is better'], ['map', 'Map model', 'Surprise at human notes, lower is better'], ['player', 'Replay model', 'Distance from people’s movements, lower is better']].filter(([k]) => d.logs[k]).map(([k, n, note]) => { const t = d.logs[k].filter(x => x.event === 'train'), e = seen(k); return h('section', {class: 'panel'}, h('header', null, h('h2', null, n), h('p', null, note)), legend([['Training maps', 'var(--dim)'], ['Unseen maps', 'var(--violet)']]), lines([t.length && {name: 'Training maps', color: 'var(--dim)', x: t.map(x => x.step), y: t.map(x => x.loss)}, {name: 'Unseen maps', color: 'var(--violet)', x: e.map(x => x.step), y: e.map(x => x.held)}].filter(Boolean), {yMin: null, xFmt: v => count(v), yFmt: v => fix(v, 3), xName: 'Step', height: 180})); }),
      d.logs.phrases?.some(x => x.event === 'compare') && (() => { const e = d.logs.phrases.filter(x => x.event === 'compare' && x.best != null); return h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Whole phrases'), h('p', null, 'Distance from what the human mapped on unseen songs, lower is better')), h('div', {class: 'scroll'}, h('table', null, h('thead', null, h('tr', null, ['Round', 'Best so far', 'After this round', 'Result'].map(x => h('th', null, x)))), h('tbody', null, e.map(x => h('tr', null, h('td', null, x.round), h('td', null, fix(x.best, 3)), h('td', null, fix(x.new, 3)), h('td', null, h('span', {class: 'verdict ' + (x.kept ? 'better' : 'same')}, x.kept ? 'Kept' : 'Dropped')))))))); })() || '',
      d.logs.critic && h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Critic'), h('p', null, 'How often it tells a human phrase from the model’s, on unseen songs')), lines([{name: 'Right', color: 'var(--violet)', x: seen('critic').map(x => x.epoch), y: seen('critic').map(x => x.auc * 100)}], {yMin: 50, yMax: 100, yFmt: v => Math.round(v) + '%', xFmt: v => Math.round(v), xName: 'Round', height: 180})) || '');
  }
  function draw(d) {
    const first = !D, key = JSON.stringify([d.running, d.code, d.last, d.auto, d.maps, d.once, d.results]); D = d;
    if (key !== shape) {
      const was = shape && JSON.parse(shape); shape = key;
      if (first || !!was[0] !== !!d.running) drawMaps();
      drawWhole(); drawSteps(); plan(); if (d.code > 0 && !d.running) output.open = true;
    } else if (d.running) { drawWhole(); if (stepTimes[d.running] && d.step_left != null) stepTimes[d.running].textContent = `${about(d.step_left)} left`; }
    if (first && d.running) output.open = innerWidth > 900;
    fill(dataset, h('header', null, h('h2', null, 'Downloaded maps')), d.maps ? [dl([['Maps', count(d.maps)], ['Difficulties', count(d.levels)], ['Music', `${fix(d.hours, 0)} hours`], ['Notes', count(d.notes)], ['Kept aside for testing', `${d.held} maps`]]), h('h3', null, 'Difficulties by stars'), bars(d.stars, d.stars.map((_, i) => i + '★'), {every: 3}), h('div', {class: 'row clearset'}, h('button', {class: 'quiet danger', disabled: !!d.running, onclick: () => { if (confirm(`Remove all ${count(d.maps)} downloaded maps? Trained models stay. Getting the maps again takes as long as the first time.`)) api('train-clear', undefined, 'POST').then(load).catch(oops); }}, 'Remove these maps'))] : h('p', {class: 'dim'}, 'None yet. The first step gets them.'));
    tail.textContent = d.tail.join('\n') || 'Nothing has run yet.'; tail.scrollTop = tail.scrollHeight;
    drawCurves(); return d;
  }
  const load = async () => { if (busy) return; busy = true; clearTimeout(timer); try { const d = draw(await api('train')); if (!stop) timer = setTimeout(load, d.running ? 2500 : 12000); } catch (e) { oops(e); } finally { busy = false; } };
  await load(); return () => { stop = true; clearTimeout(timer); clearTimeout(planWait); };
}

export async function system(root) {
  const d = await api('system'), row = (ok, k, v, fixit) => h('li', {class: ok ? 'good' : 'bad'}, h('i'), h('div', null, h('b', null, k), h('p', null, v), !ok && fixit));
  const cmd = c => h('div', {class: 'cmd'}, h('code', null, c), h('button', {class: 'quiet', onclick: () => navigator.clipboard.writeText(c).then(() => toast('Copied'), () => toast('Couldn’t copy. Select the text instead.', true))}, 'Copy'));
  root.append(head('System', 'What the app found on this computer.'), h('div', {class: 'trio two'},
    h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Health')), h('ul', {class: 'health'},
      row(d.cuda, 'Graphics card', d.cuda ? `${d.name}, ${bytes(d.total)} of memory, ${bytes(d.free)} free` : d.nvidia ? 'There is an NVIDIA card, but this PyTorch was installed without CUDA.' : 'No NVIDIA card was found. Maps are made on the processor, which takes many times longer.', d.nvidia ? h('div', null, h('p', null, 'Close the app, run this in its folder and start it again:'), cmd(d.platform === 'win32' ? '.venv\\Scripts\\python -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cu128' : '.venv/bin/python -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cu128')) : null),
      row(d.ffmpeg, 'ffmpeg', d.ffmpeg ? 'Found. It reads and writes the audio.' : 'Not found. No song can be read without it.', cmd(d.platform === 'win32' ? 'winget install Gyan.FFmpeg' : d.platform === 'darwin' ? 'brew install ffmpeg' : 'sudo apt install ffmpeg')),
      row(d.fast_rules, 'Fast map rules', d.fast_rules ? 'The compiled playability rules are in use.' : 'Using the slower Python version. Maps come out the same, but take longer.', null),
      row(d.disk_free > 5e9, 'Disk', `${bytes(d.disk_free)} free`, h('p', null, 'Training needs a few gigabytes.')))),
    h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Storage'), h('p', null, d.home)), dl([['Library', bytes(d.library)], ['Songs you added', bytes(d.uploads)], ['Training set', bytes(d.dataset)], ['Trained models', bytes(d.runs)]]), h('header', null, h('h2', null, 'Versions')), dl([['PyTorch', d.torch], ['Python', d.python], ['Processor threads', d.cpu], ['System', d.platform]]))));
}
