import {fill, $, h, api, oops, toast, clock, count, bytes, fix, store, icon, I} from './lib.js';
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
      h('div', {class: 'trio'}, d.models.map(m => h('section', {class: 'panel model'}, h('header', null, h('h2', null, m.name), h('p', null, m.does)),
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
  const val = store.get('train', {}); let timer, stop = false, busy = false;
  const steps = h('div', {class: 'steps'}), whole = h('section', {class: 'panel whole'}), side = h('div', {class: 'stack'}), tail = h('pre', {id: 'log', class: 'tall'}), dataset = h('section', {class: 'panel'}), curves = h('div', {class: 'trio two'});
  root.append(head('Train', 'Teach the models more, on your own graphics card. Run everything with one button, or do single steps yourself.'), h('div', {class: 'desk'}, h('div', {class: 'stack'}, whole, steps, curves), side));
  side.append(dataset, h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Output')), tail));
  let shape = '';
  // which maps to download
  function filters(s, opt, on) {
    const F = opt.filters ||= {}, val1 = f => F[f.key] ?? f.default, same = (a, b) => JSON.stringify(a) === JSON.stringify(b), many = h('b', {'aria-live': 'polite'}), sum = h('span'); let wait;
    const tell = () => { const n = s.filters.filter(f => f.key in F).length; fill(sum, n ? `${n} changed` : 'Well-rated maps of every kind'); clearTimeout(wait); wait = setTimeout(async () => { try { const r = await api('train-count', F); fill(many, r.maps == null ? '' : `${count(r.maps)} maps fit${F.stars ? ', before stars' : ''}`); } catch (e) { fill(many, ''); } }, 250); };
    const put = (f, v) => { if (same(v, f.default) || v == null) delete F[f.key]; else F[f.key] = v; store.set('train', val); tell(); };
    const num = (f, v, name, set) => h('input', {type: 'number', min: f.min, max: f.max, step: f.step, value: v, disabled: on, 'aria-label': name, onchange: e => { const x = e.target.value === '' ? NaN : +e.target.value; set(isNaN(x) ? null : Math.min(Math.max(x, f.min), f.max), e.target); }});
    const control = f => f.type === 'tags' ? h('div', {class: 'tagpick'}, f.options.map(o => h('label', null, h('input', {type: 'checkbox', checked: val1(f).includes(o.value), disabled: on, onchange: e => put(f, f.options.map(x => x.value).filter(x => x === o.value ? e.target.checked : val1(f).includes(x)))}), h('span', null, o.label))))
      : f.type === 'span' ? h('div', {class: 'span'}, [0, 1].map(i => [i ? h('span', null, 'to') : '', num(f, val1(f)[i], `${f.label}, ${i ? 'most' : 'least'}`, (x, el) => { const v = [...val1(f)]; v[i] = x ?? f.default[i]; if (v[0] > v[1]) v[i] = v[1 - i]; el.value = v[i]; put(f, v); })]))
      : f.type === 'select' ? h('select', {disabled: on, 'aria-label': f.label, onchange: e => put(f, e.target.value)}, f.options.map(o => h('option', {value: o.value, selected: o.value === val1(f)}, o.label)))
      : f.type === 'number' ? h('div', {class: 'span'}, num(f, val1(f), f.label, (x, el) => { el.value = x ?? f.default; put(f, x); }), f.unit && h('span', null, f.unit))
      : h('input', {type: 'text', value: val1(f), placeholder: f.placeholder, disabled: on, 'aria-label': f.label, onchange: e => put(f, e.target.value.trim())});
    const box = h('details', {class: 'filters', open: store.get('filtersOpen', false), ontoggle: () => store.set('filtersOpen', box.open)}, h('summary', null, h('b', null, 'Filters'), sum, many),
      h('div', {class: 'filterlist'}, s.filters.map(f => h('div', {class: 'filter ' + f.type}, h('span', null, f.label), h('div', null, control(f), f.help && h('small', null, f.help))))),
      h('div', {class: 'row'}, h('button', {class: 'quiet', disabled: on, onclick: () => { opt.filters = {}; store.set('train', val); shape = ''; load(); }}, 'Reset filters'), h('small', null, 'Maps you already have stay in the set. To train on one kind only, remove them first.')));
    tell(); return box;
  }
  // everything, one step after the other
  const skip = () => val.skip ||= [];
  function drawWhole(d) {
    const A = d.auto, on = A?.state === 'running', named = i => d.steps.find(s => s.id === i)?.name;
    const plan = d.plans.find(p => p.id === val.plan) || null, todo = d.steps.filter(s => !skip().includes(s.id));
    const use = p => { val.plan = p.id; for (const [k, o] of Object.entries(p.options)) val[k] = {...val[k], ...o}; store.set('train', val); shape = ''; draw(d); };
    const go = () => { const options = Object.fromEntries(d.steps.map(s => [s.id, val[s.id] || {}])); api('train-all', {options, skip: skip()}).then(load).catch(oops); };
    const maps = val.data?.maps ?? d.steps[0].options[0].default, more = todo.some(s => s.id === 'data') ? Math.max(maps - d.maps, 0) * d.map_bytes : 0;
    fill(whole, h('header', null, h('h2', null, on ? `Step ${A.steps.indexOf(A.now) + 1} of ${A.steps.length}: ${named(A.now) || 'Finishing'}` : 'Run all steps'),
        h('p', null, on ? 'You can close this page. Leave the app open and the computer on.' : 'Starts each step when the one before it is done, from getting maps to the last check. You only click once.')),
      A && h('ol', {class: 'run'}, A.steps.map(i => h('li', {class: A.done.includes(i) ? 'done' : A.now === i && on ? 'now' : A.error === i ? 'bad' : ''}, named(i)))),
      A && !on && h('p', {class: 'note ' + (A.state === 'failed' ? 'bad' : '')}, A.state === 'done' ? `All steps finished in ${clock(A.ended - A.began)}. The Models page says what is in use now.` : A.state === 'stopped' ? 'Stopped. Finished steps are kept.' : `“${named(A.error)}” stopped with an error, so the rest didn’t run. ${A.why || 'The output on the right says why.'}`),
      !on && [h('div', {class: 'plans', role: 'group', 'aria-label': 'How far to go'}, d.plans.map(p => h('button', {'aria-pressed': String(plan === p), disabled: !!d.running, onclick: () => use(p)}, h('b', null, p.name), h('span', null, `about ${p.hours} hours`), h('small', null, p.note)))),
        h('p', {class: 'dim'}, 'Hours are a rough guess for a laptop RTX 4060. More maps and longer training give the model its best chance, but no amount guarantees a better one. Every result is tested on songs it hasn’t seen, and the app keeps the original unless yours wins.'),
        more > 0 && h('p', {class: more > d.free * .9 ? 'note bad' : 'dim'}, `The maps need about ${bytes(more)} of disk. ${bytes(d.free)} is free.`)],
      h('div', {class: 'row'}, on ? h('button', {onclick: () => api('train-stop', undefined, 'POST').then(load).catch(oops)}, 'Stop everything') : h('button', {class: 'primary big', disabled: !!d.running || !todo.length, onclick: go}, icon(I.play, 16), todo.length === d.steps.length ? 'Run all steps' : `Run ${todo.length} steps`)));
  }
  async function draw(d) {
    const key = JSON.stringify([d.running, d.code, d.last, d.auto, d.maps]);
    if (key !== shape) { shape = key; drawWhole(d); fill(steps, ...d.steps.map((s, i) => { const on = d.running === s.id, opt = val[s.id] ||= {}, failed = d.last === s.id && !on && d.code > 0;
      return h('section', {class: 'panel step' + (on ? ' on' : '')}, h('b', {class: 'num'}, i + 1), h('div', {class: 'grow'}, h('h2', null, s.name), h('p', null, s.note), failed && h('p', {class: 'note bad'}, 'This stopped with an error. The output on the right says why.')), h('div', {class: 'opts'}, s.options.map(o => h('label', null, o.label, h('input', {type: 'number', min: o.min, max: o.max, value: opt[o.key] ?? o.default, disabled: on, onchange: e => { opt[o.key] = +e.target.value; val.plan = null; store.set('train', val); drawWhole(d); }}))),
        ['rhythm', 'map'].includes(s.id) && d.logs[s.id] && h('label', {class: 'check'}, h('input', {type: 'checkbox', checked: !!opt.resume, disabled: on, onchange: e => { opt.resume = e.target.checked; store.set('train', val); }}), 'Carry on from last time')),
        s.filters && filters(s, opt, on),
        h('label', {class: 'check'}, h('input', {type: 'checkbox', checked: !skip().includes(s.id), disabled: !!d.running, onchange: e => { val.skip = skip().filter(x => x !== s.id); if (!e.target.checked) val.skip.push(s.id); store.set('train', val); drawWhole(d); }}), 'Part of “Run all steps”'),
        on ? h('button', {class: 'quiet', onclick: () => api('train-stop', undefined, 'POST').then(load).catch(oops)}, 'Stop') : h('button', {disabled: !!d.running, onclick: () => api('train/' + s.id, opt).then(load).catch(oops)}, 'Start')); })); }
    fill(dataset, h('header', null, h('h2', null, 'Training set'), h('p', null, d.maps ? `${count(d.levels)} difficulties from ${count(d.maps)} maps by people.` : 'No maps yet. Step 1 gets them.')), d.maps ? [dl([['Music', `${fix(d.hours, 0)} hours`], ['Notes', count(d.notes)], ['Kept aside for testing', `${d.held} maps`]]), h('h3', null, 'Difficulties by stars'), bars(d.stars, d.stars.map((_, i) => i + '★'), {every: 3}), h('div', {class: 'row clearset'}, h('button', {class: 'quiet danger', disabled: !!d.running, onclick: () => { if (confirm(`Remove all ${count(d.maps)} downloaded maps? Trained models stay. Getting the maps again takes as long as the first time.`)) api('train-clear', undefined, 'POST').then(load).catch(oops); }}, 'Remove these maps'))] : '');
    tail.textContent = d.tail.join('\n') || 'Nothing has run yet.'; tail.scrollTop = tail.scrollHeight;
    fill(curves, ...[['rhythm', 'Rhythm model', 'Surprise at human rhythms, lower is better'], ['map', 'Map model', 'Surprise at human notes, lower is better']].filter(([k]) => d.logs[k]).map(([k, n, note]) => { const t = d.logs[k].filter(x => x.event === 'train'), e = d.logs[k].filter(x => x.event === 'eval'); return h('section', {class: 'panel'}, h('header', null, h('h2', null, n), h('p', null, note)), legend([['Training maps', 'var(--dim)'], ['Unseen maps', 'var(--violet)']]), lines([t.length && {name: 'Training maps', color: 'var(--dim)', x: t.map(x => x.step), y: t.map(x => x.loss)}, {name: 'Unseen maps', color: 'var(--violet)', x: e.map(x => x.step), y: e.map(x => x.held)}].filter(Boolean), {yMin: null, xFmt: v => count(v), yFmt: v => fix(v, 3), xName: 'Step', height: 180})); }),
      d.logs.phrases?.some(x => x.event === 'compare') && (() => { const e = d.logs.phrases.filter(x => x.event === 'compare' && x.best != null); return h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Whole phrases'), h('p', null, 'Distance from what the human mapped on unseen songs, lower is better')), h('div', {class: 'scroll'}, h('table', null, h('thead', null, h('tr', null, ['Round', 'Best so far', 'After this round', 'Result'].map(x => h('th', null, x)))), h('tbody', null, e.map(x => h('tr', null, h('td', null, x.round), h('td', null, fix(x.best, 3)), h('td', null, fix(x.new, 3)), h('td', null, h('span', {class: 'verdict ' + (x.kept ? 'better' : 'same')}, x.kept ? 'Kept' : 'Dropped')))))))); })() || '',
      d.logs.critic && (() => { const e = d.logs.critic.filter(x => x.event === 'eval'); return h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Critic'), h('p', null, 'How often it tells a human phrase from the model’s, on unseen songs')), lines([{name: 'Right', color: 'var(--violet)', x: e.map(x => x.epoch), y: e.map(x => x.auc * 100)}], {yMin: 50, yMax: 100, yFmt: v => Math.round(v) + '%', xFmt: v => Math.round(v), xName: 'Round', height: 180})); })() || '');
    return d;
  }
  const load = async () => { if (busy) return; busy = true; clearTimeout(timer); try { const d = await draw(await api('train')); if (!stop) timer = setTimeout(load, d.running ? 2500 : 12000); } catch (e) { oops(e); } finally { busy = false; } };
  await load(); return () => { stop = true; clearTimeout(timer); };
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
