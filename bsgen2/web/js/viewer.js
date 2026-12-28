import {fill, h, api, oops, toast, clock, fix, store, star, starHue, icon, I} from './lib.js';
import {lines, legend, bars, lanes, cuts, ranges, wave} from './charts.js';

const RED = 'var(--red)', BLUE = 'var(--blue)', KIND = {'double directional': 'Same way twice', reset: 'Reset', handclap: 'Handclap', 'stacked hitbox': 'Stacked hitbox', 'bomb on note': 'Bomb on a note'};
export default async function viewer(root, app, [name, want]) {
  if (!name) {
    const all = await api('library');
    if (all.length) { app.go('map/' + encodeURIComponent(all[0].name)); return; }
    root.append(h('div', {class: 'empty'}, h('h2', null, 'No map to show yet'), h('p', null, 'Make one, or open any Beat Saber map zip from the library.'), h('div', {class: 'row'}, h('a', {class: 'button', href: '#studio'}, 'Make a map'), h('a', {class: 'button quiet', href: '#library'}, 'Open a zip')))); return;
  }
  const at = encodeURIComponent(name);
  root.append(h('div', {class: 'empty'}, h('div', {class: 'spin'}), h('p', null, 'Reading the map…')));
  const M = await api(`library/${at}/report`); if (!root.isConnected) return;
  if (!M.levels.length) throw new Error('This zip has no Standard difficulty with notes in it.');
  let L = M.levels.find(l => l.name === want) || M.levels.at(-1), alive = true;

  // BeatLeader's replayer needs a replay to show a map, so the player model makes one the first time
  const watchBox = h('section', {class: 'watch'}); let W = {state: 'none'}, polling = 0;
  // through the app's own port the browser has nothing to ask; without it the site reads the files from here itself
  const link = (t, direct) => {
    const site = W.relay && !direct ? `http://${location.hostname}:${W.relay}` : W.site, file = p => W.relay && !direct ? `${site}/bsgen/${p.replace(/^api\/library\//, '')}` : new URL(p, location.href);
    return `${site}/?link=${encodeURIComponent(file(W.replay))}&mapLink=${encodeURIComponent(file(W.zip))}${t ? '&time=' + Math.round(t * 1000) : ''}`;
  };
  const drawWatch = () => {
    const say = {none: ['Watch it played', 'A model of how people play makes a replay first, then it opens in BeatLeader’s replayer.'], playing: ['Making the replay', `${Math.round((W.part || 0) * 100)}% done. You can keep reading.`],
      failed: ['The replay didn’t work', W.error], ready: ['Ready to watch', W.relay ? 'Opens BeatLeader’s replayer with this map.' : 'Opens replayer.beatleader.com, which reads the map from this computer. If the browser asks to reach your local network, allow it.']}[W.state];
    fill(watchBox, h('div', {class: 'grow'}, h('h2', null, say[0]), h('p', null, say[1])),
      W.state === 'ready' ? h('div', {class: 'row'}, h('a', {class: 'button primary', href: link(), target: '_blank', rel: 'noopener'}, icon(I.play, 16), 'Watch on BeatLeader'))
        : W.state === 'playing' ? h('div', {class: 'bar'}, h('i', {style: {width: (W.part || 0) * 100 + '%'}})) : h('button', {class: 'primary', onclick: make}, icon(I.play, 16), W.state === 'failed' ? 'Try again' : 'Make a replay'),
      W.state === 'ready' && h('details', {class: 'byhandwatch'}, h('summary', null, 'If the map doesn’t load'), h('ol', null,
        h('li', null, 'Save the ', h('a', {href: W.replay, download: ''}, 'replay file'), ' and the ', h('a', {href: W.zip, download: ''}, 'map zip'), '.'),
        h('li', null, 'Open ', h('a', {href: W.site, target: '_blank', rel: 'noopener'}, W.site.replace(/^https?:\/\//, '')), ' and drop only the replay file on it.'),
        h('li', null, 'It then says the map was not found. Drop the zip on it.')), W.relay && h('p', null, h('a', {href: link(0, true), target: '_blank', rel: 'noopener'}, 'Open it on their site directly'))));
    if (redrawProblems) redrawProblems();
  };
  let redrawProblems = null;
  async function make() { try { W = await api(`library/${at}/watch/${L.name}`, {}); drawWatch(); follow(); } catch (e) { oops(e); } }
  async function follow() { const me = ++polling, name = L.name; while (alive && me === polling && W.state === 'playing') { await new Promise(r => setTimeout(r, 1200)); if (!alive || me !== polling || L.name !== name) return; try { W = await api(`library/${at}/watch/${name}`); } catch (e) { return; } drawWatch(); } }
  async function look() { polling++; const name = L.name; W = {state: 'none'}; drawWatch(); try { const w = await api(`library/${at}/watch/${name}`); if (alive && L.name === name) { W = w; drawWatch(); follow(); } } catch (e) { oops(e); } }

  // the song with everything worth a look marked on it
  const marks = h('div', {class: 'marks'}), line = h('div', {class: 'timeline'}, wave(M.wave, {energy: M.bands, seconds: M.seconds, height: 64}), marks);

  const tabs = h('div', {class: 'tabs', role: 'tablist'}), body = h('div', {class: 'read'}), tiles = h('div', {class: 'tiles'});
  const tile = (k, v, note) => h('div', null, h('span', null, k), h('b', null, v), note && h('small', null, note));
  const panel = (title, note, ...kids) => h('section', {class: 'panel'}, h('header', null, h('h2', null, title), note && h('p', null, note)), kids);
  // ranking criteria
  let site = store.get('site', null) || M.details?.ranked || 'beatleader';
  if (M.details?.ranked) site = M.details.ranked;
  const SIGN = {fail: '✕', warn: '!', pass: '✓'}, SAY = {fail: 'Broken', warn: 'Look at it', pass: 'Fine'};
  function rules() {
    const box = h('section', {class: 'panel rules'});
    const draw = () => {
      const S = M.ranked[site], all = [...L.rules[site], ...S.set], n = s => all.filter(r => r.state === s).length;
      const row = r => { const inner = [h('i', {class: r.state, 'aria-label': SAY[r.state]}, SIGN[r.state]), h('span', null, h('b', null, r.title), r.note && h('small', null, r.note)), h('em', null, r.count ? r.count + '×' : ''), h('code', {title: 'Where it is in the criteria'}, r.ref)];
        return r.items.length ? h('details', {class: 'rule'}, h('summary', null, inner), h('ul', null, r.items.slice(0, 40).map(x => h('li', null, h('time', null, clock(x.time)), x.text)))) : h('div', {class: 'rule'}, inner); };
      const bad = all.filter(r => r.state === 'fail'), look = all.filter(r => r.state === 'warn'), ok = all.filter(r => r.state === 'pass');
      fill(box, h('header', {class: 'withfind'}, h('div', null, h('h2', null, 'Ranking criteria'), h('p', null, n('fail') ? `${n('fail')} broken, ${n('warn')} worth a look, ${n('pass')} fine.` : n('warn') ? `Nothing broken. ${n('warn')} worth a look, ${n('pass')} fine.` : `All ${n('pass')} rules a program can measure are fine.`, M.details?.ranked === site ? ` This map was made by ${S.name}’s rules.` : '')),
          h('div', {class: 'seg', role: 'radiogroup', 'aria-label': 'Site'}, Object.entries(M.ranked).map(([k, v]) => h('label', null, h('input', {type: 'radio', name: 'site', checked: k === site, onchange: () => { site = k; store.set('site', k); draw(); }}), h('span', null, v.name))))),
        h('div', {class: 'rulegrid'}, h('div', null, [...bad, ...look].map(row), h('details', {class: 'fine', open: !bad.length && !look.length}, h('summary', null, `${ok.length} rules that are fine`), ok.map(row))),
          h('div', {class: 'byhand'}, h('h3', null, 'Only people can check'), h('ul', null, S.by_hand.map(x => h('li', null, x))), L.fixes.length > 0 && [h('h3', null, 'Repaired while making it'), h('ul', null, L.fixes.map(x => h('li', null, x)))], h('p', null, M.ranked_note), h('a', {href: S.url, target: '_blank', rel: 'noopener'}, `Read ${S.name}’s criteria`))));
    };
    draw(); return box;
  }
  function show(l) {
    L = l; look();
    fill(tabs, ...M.levels.map(x => h('button', {role: 'tab', 'aria-selected': String(x === L), onclick: () => show(x)}, x.label, star(x.stars))));
    fill(marks, ...L.problems.filter(p => p.level !== 'info').map(p => h('i', {class: p.level, style: {left: p.time / M.seconds * 100 + '%'}})));
    const c = L.counts, m = Object.fromEntries(L.metrics.map(x => [x.key, x]));
    fill(tiles, h('div', {class: 'hero', style: {'--c': starHue(L.stars)}}, h('span', null, 'Stars, estimated'), h('b', null, fix(L.stars, 2), h('i', null, '★')), h('small', null, L.asked ? `asked for ${fix(L.asked, 1)}` : `tech ${fix(L.tech)}, pass ${fix(L.passing)}`)),
      tile('Notes a second', fix(m.nps?.value, 2), `peak ${fix(m.peak_nps?.value)}`), tile('Notes', c.notes.toLocaleString('en'), `${c.swings.toLocaleString('en')} swings`), tile('Note speed', fix(L.njs, L.njs % 1 ? 1 : 0), `offset ${fix(L.njs_offset, 2)}`), tile('Reaction time', L.reaction + ' ms', `jump ${fix(L.jump)} m`),
      tile('Bombs', c.bombs), tile('Walls', c.walls), tile('Arcs', c.arcs), tile('Chains', c.chains), tile('Tempo', fix(M.bpm, M.bpm % 1 ? 1 : 0), 'BPM'), tile('Length', clock(M.seconds), `notes from ${clock(L.notes[0][0])} to ${clock(L.notes.at(-1)[0])}`));
    const end = L.density[0].length * L.step, tx = L.density[0].map((_, i) => i * L.step), seen = {}; L.problems.forEach(p => seen[p.kind] = (seen[p.kind] || 0) + 1);
    let kind = ''; const list = h('ol', {class: 'problems'}), chips = h('div', {class: 'chips'});
    const drawP = () => { fill(chips, ...[['', L.problems.length], ...Object.entries(seen)].map(([k, n]) => h('button', {'aria-pressed': String(kind === k), onclick: () => { kind = k; drawP(); }}, k ? KIND[k] || k : 'All', h('b', null, n))));
      fill(list, ...L.problems.filter(p => !kind || p.kind === kind).map(p => { const row = [h('time', null, clock(p.time)), h('i', {class: p.level}), h('span', null, h('b', null, KIND[p.kind] || p.kind), p.text)]; return h('li', null, W.state === 'ready' ? h('a', {href: link(Math.max(p.time - 2, .01)), target: '_blank', rel: 'noopener'}, row) : h('div', null, row)); })); };
    redrawProblems = drawP;
    drawP();
    const human = L.metrics.filter(x => 'ok' in x), D = M.details || {}, R = D.request;
    fill(body,
      rules(),
      human.length ? panel('Next to maps by people', `${human.filter(x => x.ok).length} of ${human.length} measurements fall where the middle 80% of human maps at this star level do.`, h('div', {class: 'key'}, h('span', null, h('i', {class: 'band'}), 'People’s range'), h('span', null, h('i', {class: 'mid'}), 'Typical'), h('span', null, h('i', {class: 'dot'}), 'This map')), ranges(L.metrics)) : panel('Measurements', null, ranges(L.metrics)),
      h('div', {class: 'stack'},
        panel('Density', 'Notes a second for each hand.', legend([['Left hand', RED], ['Right hand', BLUE]]), lines([{name: 'Left hand', color: RED, x: tx, y: L.density[0]}, {name: 'Right hand', color: BLUE, x: tx, y: L.density[1]}], {xFmt: clock})),
        L.critic.some(c => c.n > 1) && panel('Critic', 'How human each phrase reads to it. The gap is what choosing between drafts gained.', legend([['Draft kept', 'var(--violet)'], ['Average draft', 'var(--dim)']]), lines([{name: 'Draft kept', color: 'var(--violet)', x: L.critic.map(c => c.time ?? c.beat * 60 / M.bpm), y: L.critic.map(c => c.best)}, {name: 'Average draft', color: 'var(--dim)', x: L.critic.map(c => c.time ?? c.beat * 60 / M.bpm), y: L.critic.map(c => c.mean)}], {xFmt: clock, yMin: null, height: 170})),
        panel('Worth a look', L.problems.length ? 'With a replay made, each one opens the replayer two seconds before it.' : null, L.problems.length ? [chips, list] : h('p', {class: 'dim'}, 'Nothing a playtester would point at.'))),
      panel('Where notes sit', null, h('div', {class: 'pair'}, ['Left', 'Right'].map((n, i) => h('div', null, h('h3', null, `${n} hand`), lanes(L.grid[i], i ? BLUE : RED))))),
      panel('Cut directions', null, h('div', {class: 'pair'}, ['Left', 'Right'].map((n, i) => h('div', null, h('h3', null, `${n} hand`), cuts(L.cuts[i], i ? BLUE : RED))))),
      panel('Swing speed', 'Swings by speed, as the BPM of a one-hand stream.', bars(L.speed, L.speed.map((_, i) => i * 20), {every: 3, unit: ' eBPM'})),
      panel('Angle change', 'How far each swing strays from straight back and forth.', bars(L.angles, L.angles.map((_, i) => i * 45 + '°'))),
      D.models && panel('How it was made', D.took ? `In ${clock(D.took)}.` : null, h('dl', {class: 'plan'}, [['Map model', D.models.map], ['Rhythm model', D.models.rhythm], ['Critic', ['bsgen 1.5', 'off'].includes(D.models.critic) ? 'Off' : D.models.critic], ['Seed', D.seed], ['Hits on a sound', m.on_sound ? Math.round(m.on_sound.value * 100) + '%' : null], ['Drafts per phrase', D.settings?.candidates], ['Lights for', D.scene]].filter(x => x[1] != null).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, String(v).split(/[\\/]/).slice(-2).join('/'))))),
        R && h('div', {class: 'row'}, h('button', {class: 'quiet', onclick: () => { store.set('settings', R.settings || {}); const all = app.meta.difficulties.map(d => ({name: d.name, on: false, stars: d.stars, njs: null, offset: null})); (R.levels || []).forEach(l => { const i = all.findIndex(x => x.name === l.name); if (i >= 0) all[i] = {...all[i], ...l, on: true}; }); store.set('levels', all); store.set('preset', null); app.go('studio'); toast('Settings copied to the studio'); }}, 'Use these settings again'))));
  }
  fill(root, h('header', {class: 'pagehead'}, h('img', {src: `api/library/${at}/cover`, alt: '', onerror: e => e.target.remove()}), h('div', {class: 'grow'}, h('h1', null, M.title.replace(/ \(AI map\)$/, '')), h('p', null, M.artist || 'Unknown artist')), tabs, h('a', {class: 'button', href: `api/library/${at}/zip`, download: ''}, icon(I.down, 16), 'Zip')),
    h('div', {class: 'front'}, watchBox, h('div', {class: 'song-line'}, line)), tiles, body);
  show(L);
  return () => { alive = false; };
}
