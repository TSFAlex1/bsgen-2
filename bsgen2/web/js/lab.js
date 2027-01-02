import {fill, $, h, api, oops, agree, toast, clock, about, doneBy, count, bytes, fix, store, prefs, icon, I} from './lib.js';
import {simpleBar} from './prefs.js';
import {lines, legend, bars} from './charts.js';
const head = (t, p, ...x) => h('header', {class: 'pagehead'}, h('div', {class: 'grow'}, h('h1', null, t), h('p', null, p)), x);
const dl = rows => h('dl', {class: 'plan'}, rows.filter(r => r[1] != null).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v))));

export async function models(root, app) {
  const fact = {before: 'Surprise before training', after: 'Surprise after training', steps: 'Training steps', maps: 'Difficulties learned from', auc: 'Tells human from AI', windows: 'Phrases learned from', rounds: 'Phrase rounds kept'};
  const pick = h('input', {type: 'file', accept: '.bsmodel,.pt', hidden: true, onchange: e => { const f = e.target.files[0]; e.target.value = ''; if (f) bring(f); }}), bringB = h('button', {onclick: () => pick.click()}, 'Import a model');
  let D = null, renaming = null;
  const act = async (go, said) => { try { draw(await go()); if (said) toast(said); } catch (e) { oops(e); draw(D); } };
  let added = null, chosen = {};
  // every kind in one file
  function together(d) {
    const own = v => v === 'trained' || v?.startsWith('saved:'), link = h('a', {class: 'button', download: ''}), size = h('span', {class: 'dim'}), name = h('input', {type: 'text', id: 'set-name', maxlength: 60, placeholder: 'My models', value: store.get('setName', ''), oninput: () => { store.set('setName', name.value); set(); }});
    const pickOf = m => chosen[m.kind] ?? (own(m.now) || m.options.some(o => o.value === m.now) ? m.now : 'base');
    const set = () => { const all = d.models.map(m => [m, pickOf(m)]), mine = all.filter(([, v]) => own(v)), q = new URLSearchParams(all.map(([m, v]) => [m.kind, v])); if (name.value.trim()) q.set('name', name.value.trim());
      fill(link, icon(I.down, 16), 'Export as one file'); mine.length ? link.setAttribute('href', 'api/models/export?' + q) : link.removeAttribute('href'); link.setAttribute('aria-disabled', String(!mine.length));
      size.textContent = mine.length ? bytes(mine.reduce((t, [m, v]) => t + (m.options.find(o => o.value === v)?.size || 0), 0)) : 'Train, save or import a model first, or pick one above. The ones that come with the app are on every computer that has it.'; };
    const box = h('section', {class: 'panel together'}, h('header', null, h('h2', null, 'All models as one file'), h('p', null, 'One file with every model you use, for another computer or as a backup. Import it with the button at the top.')),
      h('div', {class: 'four'}, d.models.map(m => h('label', null, h('span', null, m.name), h('select', {onchange: e => { chosen[m.kind] = e.target.value; set(); }}, [...m.options.filter(o => o.value !== 'auto').map(o => h('option', {value: o.value, selected: o.value === pickOf(m)}, o.label + (o.value === m.now ? ' (in use)' : ''))), h('option', {value: 'leave', selected: pickOf(m) === 'leave'}, 'Leave out')])))),
      h('div', {class: 'row'}, h('label', {for: 'set-name'}, 'Name'), name, link, size));
    set(); return box;
  }
  const arrived = () => added && h('div', {class: 'note setin'}, h('div', {class: 'grow'}, h('b', null, `“${added.name}” was added: `), Object.entries(added.names).map(([k, n]) => `${D.models.find(m => m.kind === k).name}${n ? '' : ' (comes with the app)'}`).join(', ') + '.'),
    h('button', {onclick: () => { const use = added.use; added = null; chosen = {}; act(() => api('models', use), 'Now using these models'); }}, 'Use all of them'), h('button', {class: 'quiet', onclick: () => { added = null; draw(D); }}, 'Not now'));
  async function bring(f) {
    bringB.disabled = true; bringB.textContent = 'Importing…';
    const b = new FormData(); b.append('file', f); await act(async () => { const d = await api('models/import', b); added = d.added_set || null; if (!added) toast('Model imported. Select it to use it.'); return d; }); bringB.disabled = false; bringB.textContent = 'Import a model';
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
      h('button', {class: 'quiet danger', onclick: async () => { if (await agree(`Delete “${o.label}”? This can’t be undone.`)) act(() => api('models/saved/' + o.saved, undefined, 'DELETE'), 'Deleted'); }}, 'Delete')));
  }
  // what the app learned from changes to its maps
  const learned = h('section', {class: 'panel taste'});
  async function tasted() {
    const T = await api('taste').catch(() => null); if (!T) return;
    const row = m => h('li', null, h('span', null, m.from, ' → ', h('b', null, m.to)), h('small', null, [m.gone && `taken out ${m.gone}×`, m.came && `put in ${m.came}×`, m.stayed && `left ${m.stayed}×`].filter(Boolean).join(', ')));
    fill(learned, h('header', {class: 'withfind'}, h('div', null, h('h2', null, 'Your own taste'), h('p', null, T.steps ? `From ${T.steps} ${T.steps === 1 ? 'change' : 'changes'} in ${T.maps} ${T.maps === 1 ? 'map' : 'maps'}: ${T.edits} by hand, ${T.rewrites} ${T.rewrites === 1 ? 'part' : 'parts'} written again, ${T.undone} taken back.` : 'Nothing learned yet. Fix notes in the editor or rewrite a part, and new maps use less of what you changed.')),
        T.steps > 0 && h('button', {class: 'quiet danger', onclick: async () => { if (!await agree('Forget everything learned from your changes? Your maps stay as they are.')) return; await api('taste', undefined, 'DELETE').catch(oops); tasted(); }}, 'Forget it all')),
      T.steps > 0 && [T.traits.length > 0 && h('p', null, `You tend to want ${T.traits.join(', ')}.`), h('div', {class: 'pair'}, h('div', null, h('h3', null, 'Less of'), T.less.length ? h('ul', {class: 'movelist'}, T.less.map(row)) : h('p', {class: 'dim'}, 'No pattern was changed often enough yet.')), h('div', null, h('h3', null, 'More of'), T.more.length ? h('ul', {class: 'movelist'}, T.more.map(row)) : h('p', {class: 'dim'}, 'No pattern was added often enough yet.'))),
        h('p', {class: 'dim'}, 'Each line is one hand’s move from note to note, as the right hand sees it; the left hand’s are counted in the mirror. How strongly this shapes maps is set in the studio, under Style. It never leaves this computer.')]);
  }
  tasted();
  const draw = d => {
    D = d; chosen = Object.fromEntries(Object.entries(chosen).filter(([k, v]) => v === 'leave' || d.models.find(m => m.kind === k).options.some(o => o.value === v))); const b = d.benchmark;
    fill(root, head('Models', 'What writes your maps, and which version of each is in use. Save trained models to keep them, or export them for another computer.', pick, bringB), arrived(),
      h('div', {class: 'trio four'}, d.models.map(m => h('section', {class: 'panel model'}, h('header', null, h('h2', null, m.name), h('p', null, m.does)),
        h('div', {class: 'choices', role: 'radiogroup', 'aria-label': m.name}, m.options.map(o => choice(m, o))),
        dl([['In use', m.source === 'saved' ? m.using : m.source === 'base' ? (m.kind === 'critic' ? 'None' : 'bsgen 1.5 as released') : m.source === 'trained' ? 'Trained here' : 'Comes with the app'], ...Object.entries(m.facts).filter(([k, v]) => k in fact && typeof v !== 'object').map(([k, v]) => [fact[k], k === 'auc' ? Math.round(v * 100) + '%' : typeof v === 'number' ? (v % 1 ? fix(v, 3) : count(v)) : v])])))),
      together(d), learned,
      b && h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Measured against bsgen 1.5.3'), h('p', null, b.note)),
        h('div', {class: 'scroll'}, h('table', null, h('thead', null, h('tr', null, ['Measurement', 'bsgen 1.5.3', 'With the playtester', b.rows.some(r => r.human) && 'Human maps', 'Result'].filter(Boolean).map(x => h('th', null, x)))), h('tbody', null, b.rows.map(r => h('tr', null, h('td', null, h('b', null, r.name), h('small', null, r.about)), h('td', null, r.old), h('td', null, r.new), b.rows.some(r => r.human) && h('td', null, r.human ?? '–'), h('td', null, h('span', {class: 'verdict ' + r.verdict}, {better: 'Better', same: 'No clear change', worse: 'Worse'}[r.verdict])))))))));
  };
  draw(await api('models'));
  root.ondragover = e => e.preventDefault(); root.ondrop = e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) bring(f); };
  return () => { root.ondragover = root.ondrop = null; };
}

export async function train(root) {
  const simple = prefs.simple, KEPT = simple ? 'trainSimple' : 'train', val = store.get(KEPT, {}); let timer, stop = false, busy = false, D = null, P = null, shape = '', planWait, planTurn = 0;
  const top = h('div'), rulesBox = h('div', {class: 'ruleset'}), whole = h('section', {class: 'panel whole'}, top, rulesBox), maps = h('section', {class: 'panel maps'}), plays = h('section', {class: 'panel maps'}), steps = h('section', {class: 'panel steps'}), curves = h('div', {class: 'trio two'}), dataset = h('section', {class: 'panel'}), playset = h('section', {class: 'panel'});
  const tail = h('pre', {id: 'log', class: 'tall'}), output = h('details', {class: 'panel output'}, h('summary', null, h('h2', null, 'Output')), tail);
  root.append(head('Train', 'Teach the models from maps and replays by people, on your own graphics card.'), h('div', {class: 'desk'}, h('div', {class: 'stack'}, whole, ...(simple ? [simpleBar('You have less control over training: no filters, steps or rules.')] : [maps, plays, steps, curves])), h('div', {class: 'stack'}, dataset, playset, output)));
  if (simple) rulesBox.hidden = true;
  const skip = () => val.skip ||= [], keep = () => store.set(KEPT, val), given = () => Object.fromEntries(D.steps.map(s => [s.id, val[s.id] || {}])), filtersOf = i => (val[i] ||= {}).filters ||= {}, F = () => filtersOf('data'), step = i => D.steps.find(s => s.id === i);
  const halt = () => api('train-stop', undefined, 'POST').then(load).catch(oops);
  const live = (what, said) => api('train-live', {at: D.auto?.done.length, ...what}).then(() => said && toast(said)).catch(oops).then(load);

  // rules that hold before a run and can be changed in the middle of it
  const RULES = [
    ['goes', 'If the map or rhythm model isn’t clearly better than bsgen 1.5 by the end', [[0, 'stop'], [1, 'train it once more'], [2, 'train up to 2 more times'], [3, 'train up to 3 more times'], [5, 'train up to 5 more times'], [10, 'keep training, up to 10 more times']], 2],
    ['enough', 'Once one of them is clearly better', [[false, 'finish the plan anyway'], [true, 'leave out the rest of its training']], false],
    ['patience', 'If a model stops getting better on unseen maps', [[0, 'use all its time'], [3, 'end the step after 3 tests without a gain'], [5, 'end the step after 5 tests without a gain'], [8, 'end the step after 8 tests without a gain']], 0],
    ['hours', 'Most time for all of it', [[0, 'no limit'], [1, '1 hour'], [2, '2 hours'], [4, '4 hours'], [6, '6 hours'], [8, '8 hours'], [12, '12 hours'], [24, '1 day'], [48, '2 days'], [96, '4 days']], 0],
    ['failed', 'If a step fails', [['retry', 'go on from its last save'], ['stop', 'stop there'], ['skip', 'go on without it']], 'retry']];
  const mine = () => val.rules ||= {goes: val.goes ?? 2}, rules = () => Object.fromEntries(RULES.map(([k, , , d]) => [k, mine()[k] ?? d]));
  const picks = Object.fromEntries(RULES.map(([k, label, options]) => [k, h('select', {onchange: e => {
    const v = options[e.target.selectedIndex][0];
    if (D.auto?.state === 'running') { D.auto.rules[k] = v; if (!D.auto.alone) { mine()[k] = v; keep(); } live({rules: {[k]: v}}, 'Changed for this training'); }
    else { mine()[k] = v; keep(); drawTimes(); } }}, options.map(([v, t]) => h('option', {value: String(v)}, t)))]));
  const rulesNote = h('p');
  fill(rulesBox, h('header', null, h('h3', null, 'Rules'), rulesNote), RULES.map(([k, label]) => h('label', null, h('span', null, label), picks[k])));
  function drawRules() {
    const on = D.auto?.state === 'running', now = on ? D.auto.rules : rules();
    rulesNote.textContent = on ? 'Changes take effect right away.' : 'You can still change these while it trains.';
    for (const [k, , options] of RULES) if (document.activeElement !== picks[k]) picks[k].value = String(options.reduce((a, [v]) => typeof v === 'number' && typeof a === 'number' ? (Math.abs(v - now[k]) < Math.abs(a - now[k]) ? v : a) : v === now[k] ? v : a, options[0][0]));
  }

  // how many maps fit and how long it all takes, asked again after every change
  function plan() {
    clearTimeout(planWait); if (!P) drawTimes();
    planWait = setTimeout(async () => { const mine = ++planTurn; try { const r = await api('train-plan', {options: given(), skip: skip()}); if (mine === planTurn && !stop) { P = r; drawTimes(); } } catch (e) { console.error(e); } }, 200);
  }
  const fits = h('div', {class: 'fits', 'aria-live': 'polite'}), playFits = h('div', {class: 'fits', 'aria-live': 'polite'}), wholeTime = h('span'), readyBox = h('ul', {class: 'ready', 'aria-label': 'Ready to train?'}), planTimes = {}, stepTimes = {};
  function drawTimes() {
    for (const [k, el] of Object.entries(planTimes)) el.textContent = P ? about(P.plans[k]) : '…';
    for (const [k, el] of Object.entries(stepTimes)) if (D.running !== k) el.textContent = P ? about(P.steps[k]) : '…';
    const limit = rules().hours * 3600 || Infinity, more = P ? rules().goes * ['rhythm', 'phrases'].filter(i => !skip().includes(i)).reduce((t, i) => t + P.steps[i], 0) : 0;
    if (!D.running) again?.();
    fill(readyBox, P?.ready.map(r => h('li', {class: r.ok === false ? 'no' : r.ok ? 'yes' : ''}, r.text)));
    wholeTime.textContent = P ? P.whole > limit ? `At most ${about(limit).slice(1)}, ${doneBy(limit)}. Every step gets shorter to fit` : `${about(P.whole)}, ${doneBy(P.whole)}${more ? `. Extra goes would add up to ${about(Math.min(more, limit - P.whole))}` : ''}` : '';
    const one = (n, t, c) => h('div', {class: c || ''}, h('b', null, n.toLocaleString('en')), h('span', null, t));
    const asked = val.data?.maps ?? D.steps[0].options[0].default, wantPlays = val.replays?.replays ?? step('replays').options[0].default;
    fill(playFits, !P ? h('p', {class: 'dim'}, 'Counting the replays that fit…') : [one(P.replays, 'of the replays here fit'), D.replays.count > P.replays && one(D.replays.count - P.replays, 'here that don’t fit, or their maps don’t')],
      P && h('p', {class: 'dim wide'}, P.replays >= wantPlays ? `You asked for ${count(wantPlays)}, so there are enough.` : `The step “${step('replays').name}” gets more, up to ${count(wantPlays)}. It takes them from the maps you have.`));
    fill(fits, !P ? h('p', {class: 'dim'}, 'Counting the maps that fit…') : P.fit == null ? h('p', {class: 'dim'}, 'How many maps fit shows once the list of all maps is here. Step 1 gets it.')
      : [one(P.fit, F().stars ? 'maps fit, before stars' : 'maps fit'), one(P.mine, 'of them already here'), P.left_out > 0 && one(P.left_out, 'here that don’t fit, so nothing learns from them')],
      P?.fit != null && asked > P.fit && h('p', {class: 'dim wide'}, `You asked for ${count(asked)}, so step 1 gets every map that fits. Fewer likes or votes let more in.`));
  }

  // which maps and replays to learn from; `i` is the step the filter belongs to
  function filterRow(f, on, i = 'data') {
    const F = () => filtersOf(i), now = () => F()[f.key] ?? f.default, same = (a, b) => JSON.stringify(a) === JSON.stringify(b), id = `f-${i}-${f.key}`;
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
  const changedCount = () => { const all = D.steps[0].filters, n = all.filter(f => f.key in F()).length, more = all.filter(f => f.group !== 'quality' && f.key in F()).length; resetB.hidden = !n; resetPlays.hidden = !step('replays').filters.some(f => f.key in filtersOf('replays')); fill(changedSum, more ? `${more} changed` : 'Style, stars, length, music, mappers, words'); };
  const resetPlays = h('button', {class: 'quiet', onclick: () => { val.replays.filters = {}; keep(); drawPlays(); plan(); }}, 'Reset filters');
  function drawPlays() {
    const on = !!D.running, all = step('replays').filters;
    fill(plays, h('header', {class: 'withfind'}, h('div', null, h('h2', null, 'Replays to learn from'), h('p', null, 'How people on BeatLeader played your maps. The replay model learns its movements from them.')), resetPlays), playFits,
      Object.entries(D.replay_groups).map(([g, name]) => [h('h3', null, name), h('div', {class: 'filterlist'}, all.filter(f => f.group === g).map(f => filterRow(f, on, 'replays')))]).flat());
    changedCount();
  }
  function drawMaps() {
    const on = !!D.running, all = D.steps[0].filters, of = g => all.filter(f => f.group === g && !all.some(x => x.against === f.key)).map(f => filterRow(f, on));
    const more = h('details', {class: 'more', open: store.get('filtersOpen', false), ontoggle: () => store.set('filtersOpen', more.open)}, h('summary', null, h('b', null, 'More filters'), changedSum),
      Object.entries(D.filter_groups).filter(([g]) => g !== 'quality').map(([g, name]) => h('section', null, h('h3', null, name), of(g))));
    fill(maps, h('header', {class: 'withfind'}, h('div', null, h('h2', null, 'Maps to learn from'), h('p', null, 'These hold for every step below, for maps you already have as well.')), resetB), fits, h('div', {class: 'filterlist'}, of('quality')), more);
    changedCount();
  }

  // everything, one step after the other
  const had = i => D.once.includes(i) && !val[step(i).serves || i]?.again;
  // more tries for the models that didn't win, as many as their test suggests
  const tries = {};
  function advised(d) {
    const all = Object.entries(d.results).filter(([, x]) => x.retry && !x.used); if (!all.length) return '';
    const TIP = {maps: `More maps to learn from would help more than more tries. ${count(d.maps)} are here now.`, longer: 'A longer plan would help more than more tries.'};
    const say = ({near, why}) => why === 'unsure' ? 'There were too few unseen songs to judge it. Get more maps, then check it again.' : why === 'close' ? `It’s ahead, and about ${Math.round(near * 100)}% of the way to a clear win.` : why === 'far' ? `It’s ahead, but only about ${Math.round(near * 100)}% of the way to a clear win.` : why === 'worse' ? 'It came out worse, so the next try starts from the original again.' : 'It isn’t ahead yet, so the next try starts from the original again.';
    const later = all.filter(([, x]) => x.retry.tries), start = h('button', {onclick: () => api('train-more', {tries: Object.fromEntries(later.map(([k, x]) => [k, tries[k] ?? x.retry.tries]).filter(([, n]) => n)), options: given(), rules: rules()}).then(load).catch(oops)}), time = h('span');
    const sum = () => { const n = later.reduce((t, [k, x]) => t + (tries[k] ?? x.retry.tries), 0), s = P && later.reduce((t, [k, x]) => t + (tries[k] ?? x.retry.tries) * P.steps[x.step], 0); start.disabled = !n; start.textContent = n === 1 ? 'Train it once more' : `Train ${n} more times`; time.textContent = n && s ? `At most ${about(s).slice(1)}. A model that wins on the way gets no more tries.` : ''; };
    again = sum; sum();
    return h('div', {class: 'advised'}, h('header', null, h('h3', null, 'Recommended tries'), h('p', null, 'A rule of thumb from how close each test came, not a promise.')),
      all.map(([k, x]) => h('div', null, h('div', null, h('b', null, x.name), h('p', null, say(x.retry), x.retry.why !== 'unsure' && x.retry.tip ? ' ' + TIP[x.retry.tip] : '')),
        x.retry.tries > 0 && h('select', {'aria-label': `More tries for the ${x.name.toLowerCase()}`, onchange: e => { tries[k] = +e.target.value; sum(); }}, [0, 1, 2, 3, 4, 5].map(n => h('option', {value: n, selected: n === (tries[k] ?? x.retry.tries)}, `${n === 0 ? 'None' : n === 1 ? '1 more try' : `${n} more tries`}${n === x.retry.tries ? ' (recommended)' : ''}`))))),
      later.length > 0 && h('div', {class: 'row'}, start, time));
  }
  let ticks = [], again = null;
  const tick = (f, cls) => { const el = h('span', cls ? {class: cls} : null, f()); ticks.push([el, f]); return el; };
  function drawRun() {
    const d = D, A = d.auto, at = A.done.length, named = i => d.steps.find(s => s.id === i)?.name || '', S = d.steps.find(s => s.id === A.now) || {options: []}, timed = S.options.some(o => o.key === 'minutes'), going = at < A.steps.length;
    const work = going && d.phase === 'work' && !A.ending, left = () => D.whole_left ?? D.step_left, state = k => k < at ? (A.skips.includes(k) ? 'left' : A.missed.includes(k) ? 'missed' : 'done') : k === at ? 'now' : A.skips.includes(k) || A.then === 'stop' ? 'left' : '';
    const say = A.paused ? (d.phase ? 'Pausing. It waits as soon as the song or step in progress is done, and keeps its place in the graphics memory.' : 'Paused before the next step.') : A.ending === 'time' ? 'The time you set is up, so this step ends now and nothing new starts.' : A.ending ? 'Ending this step now. What it learned so far is still tested.' : d.phase === 'check' ? 'Testing the result on songs it hasn’t seen.' : 'You can close this page. Leave the app open and the computer on.';
    const then = [['on', A.steps.length > at + 1 || A.rules.goes > A.go ? 'Go on' : 'Finish', 'Do what the plan and the rules say'], timed && ['again', 'Train this once more', 'The same step runs once more, from the best version so far'], ['stop', 'Stop', 'Nothing new starts after this step']].filter(Boolean);
    ticks = [];
    fill(top, h('div', {class: 'now'}, h('div', {class: 'grow'}, h('h2', null, A.alone && A.steps.length === 1 ? named(A.now) : `Step ${Math.min(at + 1, A.steps.length)} of ${A.steps.length}: ${named(A.now) || 'finishing'}`), h('p', {'aria-live': 'polite'}, say), A.go > 0 && h('p', null, `Extra go ${A.go} of ${Math.max(A.rules.goes, A.go)}, because a model isn’t clearly better than the original yet.`)),
        h('button', {class: A.paused ? '' : 'quiet', onclick: () => live({pause: !A.paused})}, A.paused ? 'Resume' : 'Pause'), h('button', {class: 'quiet danger', onclick: halt}, 'Stop now')),
      h('div', {class: 'eta'}, h('b', null, tick(() => left() == null ? 'Working it out…' : `${about(left())} left`)), tick(() => left() > 600 && !A.paused ? doneBy(left()) : '')),
      going && h('div', {class: 'steer'},
        h('div', null, h('span', null, 'After this step'), h('div', {class: 'seg2', role: 'group', 'aria-label': 'After this step'}, then.map(([v, t, title]) => h('button', {'aria-pressed': String(A.then === v), title, onclick: () => A.then === v || live({then: v})}, t)))),
        h('div', null, h('span', null, 'This step'), h('div', {class: 'row'},
          timed && h('button', {class: 'quiet', disabled: !work, onclick: () => live({more: 15}, '15 minutes added')}, '+15 min'), timed && h('button', {class: 'quiet', disabled: !work, onclick: () => live({more: 60}, '1 hour added')}, '+1 hour'),
          S.ends && h('button', {class: 'quiet', disabled: !work, title: 'Ends it now and uses what it has so far', onclick: () => live({finish: true})}, 'Finish early'),
          h('button', {class: 'quiet', title: 'Drops this step without testing it, and goes on with the next', onclick: async () => { const at = A.done.length; if (await agree(`Skip “${named(A.now)}”? What it did so far isn’t tested or used.`)) live({next: true, at}); }}, 'Skip')),
          A.more > 0 && h('small', null, `${about(A.more * 60).slice(1)} added`))),
      (A.steps.length > 1 || A.then === 'again') && h('ol', {class: 'run'}, A.steps.map((i, k) => [h('li', {class: state(k)}, h('span', null, named(i)),
        k < at ? h('em', null, {left: 'Left out', missed: 'Didn’t work', done: 'Done'}[state(k)]) : k === at ? tick(() => D.step_left != null ? `${about(D.step_left)} left` : '', 'em') : h('em', null, state(k) ? 'Left out' : about(d.times?.[i])),
        k > at && A.then !== 'stop' && h('button', {class: 'quiet', onclick: () => live({leave: k, out: !A.skips.includes(k)})}, A.skips.includes(k) ? 'Put back' : 'Leave out')), k === at && A.then === 'again' && h('li', null, h('span', null, `${named(i)}, once more`), h('em', null, about(d.times?.[i])))]).flat()));
  }
  function drawWhole() {
    const d = D, A = d.auto, named = i => d.steps.find(s => s.id === i)?.name, todo = d.steps.filter(s => !skip().includes(s.id) && !had(s.id)), picked = d.plans.find(p => p.id === val.plan) || null;
    drawRules(); if (d.running && A) return drawRun();
    const use = p => { val.plan = p.id; mine().hours = p.rules?.hours ?? 0; val.skip = [...skip().filter(x => !D.plans.some(q => q.skip?.includes(x))), ...(p.skip || [])]; for (const [k, o] of Object.entries(p.options)) val[k] = {...val[k], ...o}; keep(); drawWhole(); drawSteps(); plan(); };
    fill(top, h('header', null, h('h2', null, 'Train everything'), h('p', null, simple ? 'Choose how long it may take. It gets maps and replays by people, then trains every model by itself.' : 'Gets the maps and replays, then runs every ticked step below by itself.')),
      A && h('p', {class: 'note ' + (A.state === 'failed' ? 'bad' : '')}, A.state === 'done' ? `${A.ended_by === 'time' ? 'The last run reached the time you set and ended after' : A.ended_by ? 'The last run ended after the step you chose, after' : 'The last run finished in'} ${clock(A.ended - A.began)}.${A.missed.length ? ` This didn’t work: ${A.missed.map(k => named(A.steps[k])).join(', ')}. The output says why.` : ''}` : A.state === 'stopped' ? 'The last run was stopped. Finished steps are kept.' : `“${named(A.error)}” stopped with an error, so the rest didn’t run. ${A.why || 'The output says why.'}`),
      d.cut && h('div', {class: 'note'}, h('b', null, d.cut.failed ? 'The last run stopped with an error' : 'The last run was interrupted'), h('p', null, `It was at step ${d.cut.at + 1} of ${d.cut.of}, “${named(d.cut.step)}”, after ${about(d.cut.hours * 3600).slice(1)}. Finished steps are kept, and that one goes on from its last save.`),
        h('div', {class: 'row'}, h('button', {class: 'primary', onclick: () => api('train-on', {}).then(load).catch(oops)}, icon(I.play, 16), 'Go on with it'))),
      Object.keys(d.results).length > 0 && h('ul', {class: 'results'}, Object.entries(d.results).map(([k, x]) => h('li', null, h('b', null, x.name), h('span', {class: 'verdict ' + (x.verdict === 'better' ? 'better' : x.verdict === 'worse' ? 'worse' : 'same')}, {better: 'Better', same: 'Not clearly better', worse: 'Worse', unsure: 'Too few songs'}[x.verdict] || 'Not checked'), h('span', {class: 'dim'}, x.closer == null ? '' : k === 'player' ? `Loses ${fix(Math.abs(x.closer), 0)}% ${x.closer < 0 ? 'more' : 'fewer'} points than bsgen 1.5’s` : `${fix(Math.abs(x.closer), 0)}% ${x.closer < 0 ? 'further from' : 'closer to'} human maps than bsgen 1.5’s`, x.rules ? `. Patterns against the rules in 1,000 swings: ${fix(x.rules.old, 1)} before, ${fix(x.rules.new, 1)} now` : '', x.closer == null ? '' : x.used ? '. In use.' : '. Not in use.')))), advised(d),
      h('div', {class: 'plans', role: 'group', 'aria-label': 'How far to go'}, d.plans.map(p => h('button', {'aria-pressed': String(picked === p), onclick: () => use(p)}, h('b', null, p.name), planTimes[p.id] = h('span', null, P ? about(P.plans[p.id]) : '…'), h('small', null, p.note)))),
      h('div', {class: 'row'}, h('button', {class: 'primary big', disabled: !todo.length, onclick: () => api('train-all', {options: given(), skip: skip(), rules: rules()}).then(load).catch(oops)}, icon(I.play, 16), todo.length === d.steps.length ? 'Train everything' : `Run ${todo.length} steps`), wholeTime),
      h('p', {class: 'dim'}, 'Each model is tested on songs it hasn’t seen, and yours is only used once it is measurably better than the original. Extra goes raise the chance of that, but can’t guarantee it.'),
      readyBox);
    drawTimes();
  }
  function drawSteps() {
    const d = D;
    fill(steps, h('header', null, h('h2', null, 'Steps'), h('p', null, 'Tick what “Train everything” includes, or start one by itself.')), h('div', {class: 'steplist'}, d.steps.map(s => {
      const on = d.running === s.id, opt = val[s.id] ||= {}, failed = d.last === s.id && !on && d.code > 0;
      return h('div', {class: 'step' + (on ? ' on' : '') + (skip().includes(s.id) || had(s.id) ? ' off' : '')},
        h('label', {class: 'tick'}, h('input', {type: 'checkbox', 'aria-label': `Include “${s.name}”`, checked: !skip().includes(s.id), disabled: !!d.running, onchange: e => { val.skip = skip().filter(x => x !== s.id); if (!e.target.checked) val.skip.push(s.id); keep(); drawWhole(); drawSteps(); plan(); }})),
        h('div', {class: 'about'}, h('h3', null, s.name), h('p', null, s.note), had(s.id) && h('p', {class: 'dim'}, s.serves ? 'Only for the replay model, which is trained already, so “Train everything” leaves it out.' : 'Already trained, so “Train everything” leaves it out.'), failed && h('p', {class: 'note bad'}, 'This stopped with an error. The output says why.')),
        h('div', {class: 'opts'}, s.options.map(o => h('label', null, o.label, h('input', {type: 'number', min: o.min, max: o.max, value: opt[o.key] ?? o.default, disabled: !!d.running, onchange: e => { opt[o.key] = +e.target.value; val.plan = null; keep(); drawWhole(); plan(); }}))),
          ['rhythm', 'map'].includes(s.id) && d.logs[s.id] && h('label', {class: 'check', title: 'Goes on where the last training of this model stopped'}, h('input', {type: 'checkbox', checked: !!opt.resume, disabled: !!d.running, onchange: e => { opt.resume = e.target.checked; keep(); }}), 'Carry on'),
          d.once.includes(s.id) && !s.serves && h('label', {class: 'check', title: 'Trained already, so “Train everything” leaves it out unless this is ticked'}, h('input', {type: 'checkbox', checked: !!opt.again, disabled: !!d.running, onchange: e => { opt.again = e.target.checked; keep(); drawWhole(); drawSteps(); plan(); }}), 'Train again')),
        stepTimes[s.id] = h('span', {class: 'time'}, on ? (d.step_left != null ? `${about(d.step_left)} left` : '…') : P ? about(P.steps[s.id]) : '…'),
        on ? h('span', {class: 'dim'}, 'Running') : h('button', {class: 'quiet', disabled: !!d.running, onclick: () => api('train/' + s.id, {...opt, filters: F(), plays: filtersOf('replays'), rules: {...rules(), goes: 0}}).then(load).catch(oops)}, 'Start')); })));
  }
  function drawCurves() {
    const d = D, seen = k => d.logs[k]?.filter(x => x.event === 'eval') || [];
    fill(curves, ...[['rhythm', 'Rhythm model', 'Surprise at human rhythms, lower is better'], ['map', 'Map model', 'Surprise at human notes, lower is better'], ['player', 'Replay model', 'Distance from people’s movements, lower is better']].filter(([k]) => d.logs[k]).map(([k, n, note]) => { const t = d.logs[k].filter(x => x.event === 'train'), e = seen(k); const music = e.filter(x => x.alone != null), rule = e.filter(x => x.against != null); return h('section', {class: 'panel'}, h('header', null, h('h2', null, n), h('p', null, note)), legend([['Training maps', 'var(--dim)'], ['Unseen maps', 'var(--violet)'], ...(music.length ? [['Unseen maps, from the music alone', 'var(--blue)']] : [])]), lines([music.length && {name: 'From the music alone', color: 'var(--blue)', x: music.map(x => x.step), y: music.map(x => x.alone)}, t.length && {name: 'Training maps', color: 'var(--dim)', x: t.map(x => x.step), y: t.map(x => x.loss)}, {name: 'Unseen maps', color: 'var(--violet)', x: e.map(x => x.step), y: e.map(x => x.held)}].filter(Boolean), {yMin: null, xFmt: v => count(v), yFmt: v => fix(v, 3), xName: 'Step', height: 180}), rule.length > 0 && h('p', {class: 'dim'}, `Moves against the pattern rules it would make in 1,000: ${fix(rule[0].against, 2)} at first, ${fix(rule.at(-1).against, 2)} now.`)); }),
      d.logs.phrases?.some(x => x.event === 'compare') && (() => { const e = d.logs.phrases.filter(x => x.event === 'compare' && x.best != null); return h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Whole phrases'), h('p', null, 'Distance from what the human mapped on unseen songs, lower is better')), h('div', {class: 'scroll'}, h('table', null, h('thead', null, h('tr', null, ['Round', 'Best so far', 'After this round', 'Result'].map(x => h('th', null, x)))), h('tbody', null, e.map(x => h('tr', null, h('td', null, x.round), h('td', null, fix(x.best, 3)), h('td', null, fix(x.new, 3)), h('td', null, h('span', {class: 'verdict ' + (x.kept ? 'better' : 'same')}, x.kept ? 'Kept' : 'Dropped')))))))); })() || '',
      d.logs.critic && h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Critic'), h('p', null, 'How often it tells a human phrase from the model’s, on unseen songs')), lines([{name: 'Right', color: 'var(--violet)', x: seen('critic').map(x => x.epoch), y: seen('critic').map(x => x.auc * 100)}], {yMin: 50, yMax: 100, yFmt: v => Math.round(v) + '%', xFmt: v => Math.round(v), xName: 'Round', height: 180})) || '');
  }
  function draw(d) {
    if (simple && !val.plan) { const p = d.plans.find(x => x.id === 'night'); val.plan = p.id; for (const [k, o] of Object.entries(p.options)) val[k] = {...val[k], ...o}; keep(); }
    const first = !D, key = JSON.stringify([d.running, d.code, d.last, d.auto, d.phase, d.maps, d.once, d.results, d.running ? 0 : d.replays.count]); D = d;
    if (key !== shape) {
      const was = shape && JSON.parse(shape); shape = key;
      if (first || !!was[0] !== !!d.running) { drawMaps(); drawPlays(); }
      drawWhole(); drawSteps(); plan(); if (d.code > 0 && !d.running) output.open = true;
    } else if (d.running) { for (const [el, f] of ticks) el.textContent = f(); if (stepTimes[d.running] && d.step_left != null) stepTimes[d.running].textContent = `${about(d.step_left)} left`; }
    if (first && d.running) output.open = innerWidth > 900;
    fill(dataset, h('header', null, h('h2', null, 'Downloaded maps')), d.maps ? [dl([['Maps', count(d.maps)], ['Difficulties', count(d.levels)], ['Music', `${fix(d.hours, 0)} hours`], ['Notes', count(d.notes)], ['Kept aside for testing', `${d.held} maps`]]), h('h3', null, 'Difficulties by stars'), bars(d.stars, d.stars.map((_, i) => i + '★'), {every: 3}), h('div', {class: 'row clearset'}, h('button', {class: 'quiet danger', disabled: !!d.running, onclick: async () => { if (await agree(`Remove all ${count(d.maps)} downloaded maps? Trained models stay. Getting the maps again takes as long as the first time.`)) api('train-clear', undefined, 'POST').then(load).catch(oops); }}, 'Remove these maps'))] : h('p', {class: 'dim'}, 'None yet. The first step gets them.'));
    const R = d.replays;
    fill(playset, h('header', null, h('h2', null, 'Downloaded replays')), R.count ? [dl([['Replays', count(R.count)], ['Difficulties', count(R.levels)], ['Movement', `${fix(R.hours, 1)} hours`], ['Full combos', count(R.fc)]]), h('h3', null, 'Replays by accuracy'), bars(R.accs, R.accs.map((_, i) => i ? `${89 + i}%` : '<90%'), {every: 2}), h('div', {class: 'row clearset'}, h('button', {class: 'quiet danger', disabled: !!d.running, onclick: async () => { if (await agree(`Remove all ${count(R.count)} downloaded replays? Trained models and maps stay. Getting the replays again takes as long as the first time.`)) api('train-clear/replays', undefined, 'POST').then(load).catch(oops); }}, 'Remove these replays'))] : h('p', {class: 'dim'}, d.maps ? `None yet. The step “${step('replays').name}” gets them.` : 'None yet. Get maps first, then replays of them.'));
    tail.textContent = d.tail.join('\n') || 'Nothing has run yet.'; tail.scrollTop = tail.scrollHeight;
    drawCurves(); return d;
  }
  const load = async () => { if (busy) return; busy = true; clearTimeout(timer); try { const d = draw(await api('train')); if (!stop) timer = setTimeout(load, d.running ? 2500 : 12000); } catch (e) { oops(e); } finally { busy = false; } };
  await load(); return () => { stop = true; clearTimeout(timer); clearTimeout(planWait); };
}

// the GPU of a Quest: what the test found, in words, with the choice and the details
export const gpuName = c => (/Adreno \(TM\) \d+/.exec(c?.name)?.[0] || 'Adreno').replace(' (TM)', '');
function headsetGpu(d, row) {
  const c = d.chip, name = gpuName(c), ms = c.gpu && c.cpu ? `One step takes the GPU ${c.gpu} ms and the processor ${c.cpu} ms.` : '';
  const says = c.broken ? `${name} stopped while a map was made, so the processor makes maps until you start the app again.`
    : !c.tested ? 'This headset has one. It’s tested before the first map, to see if it’s right and faster than the processor.'
    : c.use ? `${name} makes the notes${c.cpu > c.gpu ? `, ${(c.cpu / c.gpu).toFixed(1)} times as fast as the processor` : ', because you chose it. The processor would be faster'}. ${ms} Everything else runs on the processor.`
    : c.want === 'never' ? `${name} isn’t used, because you chose that. ${ms}`
    : ms ? `${name} was found and it works, but ${c.why}, so the processor makes maps. ${ms}`
    : `This headset has one, but it couldn’t be used: ${c.why}. The processor makes maps.`;
  const li = row(c.use, 'GPU', says), again = h('button', {class: 'quiet', onclick: async () => {
    again.disabled = true; again.textContent = 'Testing, this can take a few minutes';
    try { li.replaceWith(headsetGpu(await api('gpu', undefined, 'POST'), row)); } catch (e) { oops(e); again.disabled = false; again.textContent = 'Test again'; }
  }}, 'Test again');
  const pick = h('div', {class: 'seg2', role: 'group', 'aria-label': 'Use the GPU for maps'}, [['auto', 'Auto'], ['always', 'Always'], ['never', 'Never']].map(([v, t]) => h('button', {'aria-pressed': String(c.want === v), onclick: async () => {
    try { await api('options', {chip: v}); li.replaceWith(headsetGpu(await api('system?sizes=0'), row)); } catch (e) { oops(e); }
  }}, t)));
  li.lastChild.append(h('div', {class: 'row gpu'}, h('span', {class: 'dim'}, 'Use it for maps'), pick, again), c.log || c.tested ? h('details', null, h('summary', null, 'Details of the test'), h('pre', null, [c.name, c.why, ms, c.off != null && `off by ${Number(c.off).toPrecision(2)}`, c.log].filter(Boolean).join('\n'))) : '');
  return li;
}

export async function system(root) {
  const d = await api('system'), row = (ok, k, v, fixit) => h('li', {class: ok ? 'good' : 'bad'}, h('i'), h('div', null, h('b', null, k), h('p', null, v), !ok && fixit));
  const cmd = c => h('div', {class: 'cmd'}, h('code', null, c), h('button', {class: 'quiet', onclick: () => navigator.clipboard.writeText(c).then(() => toast('Copied'), () => toast('Couldn’t copy. Select the text instead.', true))}, 'Copy'));
  root.append(head('System', 'What the app found on this computer.'), h('div', {class: 'trio two'},
    h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Health')), h('ul', {class: 'health'},
      d.chip ? headsetGpu(d, row) : row(d.cuda, 'Graphics card', d.cuda ? `${d.name}, ${bytes(d.total)} of memory, ${bytes(d.free)} free` : d.nvidia ? 'There is an NVIDIA card, but this PyTorch was installed without CUDA.' : 'No NVIDIA card was found. Maps are made on the processor, which takes many times longer.', d.nvidia ? h('div', null, h('p', null, 'Close the app, run this in its folder and start it again:'), cmd(d.platform === 'win32' ? '.venv\\Scripts\\python -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cu128' : '.venv/bin/python -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cu128')) : null),
      row(d.ffmpeg, 'ffmpeg', d.ffmpeg ? 'Found. It reads and writes the audio.' : 'Not found. No song can be read without it.', cmd(d.platform === 'win32' ? 'winget install Gyan.FFmpeg' : d.platform === 'darwin' ? 'brew install ffmpeg' : 'sudo apt install ffmpeg')),
      row(d.fast_rules, 'Fast map rules', d.fast_rules ? 'The compiled playability rules are in use.' : 'Using the slower Python version. Maps come out the same, but take longer.', null),
      row(d.disk_free > 5e9, 'Disk', `${bytes(d.disk_free)} free`, h('p', null, 'Training needs a few gigabytes.')))),
    h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Storage'), h('p', null, d.home)), dl([['Library', bytes(d.library)], ['Songs you added', bytes(d.uploads)], ['Training set', bytes(d.dataset)], ['Trained models', bytes(d.runs)]]), h('header', null, h('h2', null, 'Versions')), dl([['PyTorch', d.torch], ['Python', d.python], ['Processor threads', d.cpu], ['System', d.platform]]))));
}
