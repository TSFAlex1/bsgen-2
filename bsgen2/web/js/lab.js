import {fill, $, h, api, oops, toast, clock, count, bytes, fix, store, icon, I} from './lib.js';
import {lines, legend, bars} from './charts.js';
const head = (t, p, ...x) => h('header', {class: 'pagehead'}, h('div', {class: 'grow'}, h('h1', null, t), h('p', null, p)), x);
const dl = rows => h('dl', {class: 'plan'}, rows.filter(r => r[1] != null).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v))));

export async function models(root) {
  const draw = d => {
    const b = d.benchmark;
    fill(root, head('Models', 'What writes your maps, and which version of each is in use.'),
      h('div', {class: 'trio'}, d.models.map(m => h('section', {class: 'panel model'}, h('header', null, h('h2', null, m.name), h('p', null, m.does)),
        h('div', {class: 'choices', role: 'radiogroup', 'aria-label': m.name}, m.options.map(o => h('label', null, h('input', {type: 'radio', name: m.kind, checked: m.choice === o.value, onchange: async () => { try { draw(await api('models', {[m.kind]: o.value})); toast(`${m.name} switched`); } catch (e) { oops(e); draw(d); } }}), h('span', null, h('b', null, o.label), o.size && h('small', null, bytes(o.size)))))),
        dl([['In use', m.using === 'base' ? (m.kind === 'critic' ? 'None' : 'bsgen 1.5 as released') : /runs|best/.test(m.using) ? 'Trained here' : 'Comes with the app'], ...Object.entries(m.facts).filter(([, v]) => typeof v !== 'object').map(([k, v]) => [({before: 'Surprise before training', after: 'Surprise after training', steps: 'Training steps', maps: 'Difficulties learned from', auc: 'Tells human from AI', windows: 'Phrases learned from'})[k] || k, k === 'auc' ? Math.round(v * 100) + '%' : typeof v === 'number' ? (v % 1 ? fix(v, 3) : count(v)) : v])])))),
      b && h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Measured against bsgen 1.5.3'), h('p', null, b.note)),
        h('div', {class: 'scroll'}, h('table', null, h('thead', null, h('tr', null, ['Measurement', 'bsgen 1.5.3', 'BSGen 2', 'Human maps', 'Result'].map(x => h('th', null, x)))), h('tbody', null, b.rows.map(r => h('tr', null, h('td', null, h('b', null, r.name), h('small', null, r.about)), h('td', null, r.old), h('td', null, r.new), h('td', null, r.human ?? '–'), h('td', null, h('span', {class: 'verdict ' + r.verdict}, {better: 'Better', same: 'No clear change', worse: 'Worse'}[r.verdict])))))))));
  };
  draw(await api('models'));
}

export async function train(root) {
  const val = store.get('train', {}); let timer, stop = false, busy = false;
  const steps = h('div', {class: 'steps'}), side = h('div', {class: 'stack'}), tail = h('pre', {id: 'log', class: 'tall'}), dataset = h('section', {class: 'panel'}), curves = h('div', {class: 'trio two'});
  root.append(head('Train', 'Teach the models more, on your own graphics card. Do the steps in order; each one can be stopped and the best result so far is kept and used.'), h('div', {class: 'desk'}, h('div', {class: 'stack'}, steps, curves), side));
  side.append(dataset, h('section', {class: 'panel'}, h('header', null, h('h2', null, 'Output')), tail));
  let shape = '';
  async function draw(d) {
    const key = JSON.stringify([d.running, d.code, d.last]);
    if (key !== shape) { shape = key; fill(steps, ...d.steps.map((s, i) => { const on = d.running === s.id, opt = val[s.id] ||= {}, failed = d.last === s.id && !on && d.code > 0;
      return h('section', {class: 'panel step' + (on ? ' on' : '')}, h('b', {class: 'num'}, i + 1), h('div', {class: 'grow'}, h('h2', null, s.name), h('p', null, s.note), failed && h('p', {class: 'note bad'}, 'This stopped with an error. The output on the right says why.')), h('div', {class: 'opts'}, s.options.map(o => h('label', null, o.label, h('input', {type: 'number', min: o.min, max: o.max, value: opt[o.key] ?? o.default, disabled: on, onchange: e => { opt[o.key] = +e.target.value; store.set('train', val); }}))),
        ['rhythm', 'map'].includes(s.id) && d.logs[s.id] && h('label', {class: 'check'}, h('input', {type: 'checkbox', checked: !!opt.resume, disabled: on, onchange: e => { opt.resume = e.target.checked; store.set('train', val); }}), 'Carry on from last time')),
        on ? h('button', {class: 'quiet', onclick: () => api('train-stop', undefined, 'POST').then(load).catch(oops)}, 'Stop') : h('button', {disabled: !!d.running, onclick: () => api('train/' + s.id, opt).then(load).catch(oops)}, 'Start')); })); }
    fill(dataset, h('header', null, h('h2', null, 'Training set'), h('p', null, d.maps ? `${count(d.levels)} difficulties from ${count(d.maps)} maps by people.` : 'No maps yet. Step 1 gets them.')), d.maps ? [dl([['Music', `${fix(d.hours, 0)} hours`], ['Notes', count(d.notes)], ['Kept aside for testing', `${d.held} maps`]]), h('h3', null, 'Difficulties by stars'), bars(d.stars, d.stars.map((_, i) => i + '★'), {every: 3})] : '');
    tail.textContent = d.tail.join('\n') || 'Nothing has run yet.'; tail.scrollTop = tail.scrollHeight;
    fill(curves, ...[['rhythm', 'Rhythm model', 'Surprise at human rhythms, lower is better'], ['map', 'Map model', 'Surprise at human notes, lower is better']].filter(([k]) => d.logs[k]).map(([k, n, note]) => { const t = d.logs[k].filter(x => x.event === 'train'), e = d.logs[k].filter(x => x.event === 'eval'); return h('section', {class: 'panel'}, h('header', null, h('h2', null, n), h('p', null, note)), legend([['Training maps', 'var(--dim)'], ['Unseen maps', 'var(--violet)']]), lines([t.length && {name: 'Training maps', color: 'var(--dim)', x: t.map(x => x.step), y: t.map(x => x.loss)}, {name: 'Unseen maps', color: 'var(--violet)', x: e.map(x => x.step), y: e.map(x => x.held)}].filter(Boolean), {yMin: null, xFmt: v => count(v), yFmt: v => fix(v, 3), xName: 'Step', height: 180})); }),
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
