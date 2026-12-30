import {fill, h, clock, fix, clamp, tipOn, tipRows} from './lib.js';
import {lines, legend, bars} from './charts.js';

const RED = 'var(--red)', BLUE = 'var(--blue)', BL = 'var(--violet)', SS = 'var(--teal)', HAND = ['Left', 'Right'];
const num = v => v == null ? '–' : Math.round(v).toLocaleString('en'), pct = (v, d = 1) => v == null ? '–' : fix(v * 100, d) + '%', ms = v => v == null ? '–' : `${v > 0 ? '+' : ''}${fix(v * 1000, 1)} ms`;
const tile = (k, v, note) => h('div', null, h('span', null, k), h('b', null, v), note && h('small', null, note));
const panel = (title, note, ...kids) => h('section', {class: 'panel'}, h('header', null, h('h2', null, title), note && h('p', null, note)), kids);
const at = (xs, ys, x) => { let i = xs.findIndex(v => v >= x); if (i < 0) return ys.at(-1); if (!i) return ys[0]; const t = (x - xs[i - 1]) / (xs[i] - xs[i - 1]); return ys[i - 1] + t * (ys[i] - ys[i - 1]); };

// what the score would have earned a person, on the sites that ranked the map
function worth(P, S, made) {
  const all = [['bl', 'BeatLeader', BL], ['ss', 'ScoreSaber', SS]], sites = all.filter(([k]) => P[k].state === 'ranked'), names = s => all.filter(([k]) => P[k].state === s).map(x => x[1]);
  if (names('off').length) return panel('If a person had set this score', null, h('p', {class: 'dim'}, 'Looking up ranked maps is turned off under ', h('a', {href: '#more/settings/maps'}, 'More, Settings'), ', so there are no pp.'));
  const lost = names('unreachable'), not = names('unranked'), more = [not.length && sites.length && `Not ranked on ${not[0]}.`, lost.length && `${lost.join(' and ')} couldn’t be reached to see if this is ranked. Open this again when you’re online.`].filter(Boolean).join(' ');
  if (!sites.length) return panel('If a person had set this score', null, h('p', {class: 'dim'}, made ? 'Maps made here aren’t ranked, so there are no pp.' : [not.length && `This difficulty isn’t ranked on ${not.join(' or ')}, so it gives no pp there.`, more].filter(Boolean).join(' ')));
  const boxes = {}, out = h('output', {for: 'what-acc'});
  const slide = h('input', {type: 'range', id: 'what-acc', min: 60, max: 100, step: .05, oninput: () => draw(+slide.value / 100)}), back = h('button', {class: 'quiet', onclick: () => { slide.value = S.acc * 100; draw(); }}, 'Back to the replay');
  function draw(acc) {
    const a = acc ?? S.acc; out.textContent = pct(a, 2); slide.style.setProperty('--p', (a * 100 - 60) / 40 * 100 + '%'); back.hidden = acc == null;
    for (const [k] of sites) boxes[k].textContent = fix(acc == null ? P[k].now.total : at(P.accs, P[k].curve, acc), 1);
  }
  const cards = sites.map(([k, name, color]) => { const p = P[k]; boxes[k] = h('b');
    return h('div', {class: 'site', style: {'--c': color}}, h('h3', null, name), h('div', {class: 'pp'}, boxes[k], h('span', null, 'pp')),
      h('p', null, `${fix(p.stars, 2)}★`, h('small', null, p.old ? `Ranked. Rating from ${new Date(p.at * 1000).toLocaleDateString()}, the site couldn’t be reached now` : 'Ranked')),
      h('dl', {class: 'plan'}, [['As a full combo', !S.full_combo && `${fix(p.fc, 1)} pp`], ['From passing', p.now.pass != null && fix(p.now.pass, 1)], ['From accuracy', p.now.acc != null && fix(p.now.acc, 1)], ['From tech', p.now.tech != null && fix(p.now.tech, 1)],
        ['Pass, acc, tech rating', p.ratings && [p.ratings.pass, p.ratings.acc, p.ratings.tech].map(v => fix(v, 2)).join(', ')], ['Accuracy expected of a good player', p.predicted && pct(p.predicted)]].filter(r => r[1]).map(([a, b]) => h('div', null, h('dt', null, a), h('dd', null, b))))); });
  const from = P.accs.findIndex(a => a >= Math.min(.9, S.acc - .02)), x = P.accs.slice(from);
  const box = panel('If a person had set this score', `What it would earn on this ranked map, without modifiers. ${more}`.trim(),
    h('div', {class: sites.length > 1 ? 'sites' : ''}, cards), h('div', {class: 'whatif'}, h('label', {for: 'what-acc'}, 'What if the accuracy was'), slide, out, back),
    h('h3', null, 'pp by accuracy'), sites.length > 1 && legend(sites.map(([, n, c]) => [n, c])), lines(sites.map(([k, n, c]) => ({name: n, color: c, x: x.map(v => v * 100), y: P[k].curve.slice(from)})), {xFmt: v => fix(v, 1) + '%', yFmt: num, xName: 'pp at', height: 200}));
  box.classList.add('worth'); slide.value = S.acc * 100; draw();
  return box;
}

const heat = v => ({'--a': v == null ? 0 : clamp((v - 95) / 20, .06, 1), '--c': 'var(--violet)'});
function grid(S) {
  const cols = ['far left', 'left', 'right', 'far right'], rows = ['top', 'middle', 'bottom'];
  return h('div', {class: 'lanes'}, S.grid.flatMap((r, y) => r.map((v, x) => tipOn(h('div', {style: heat(v)}, h('span', null, v == null ? '–' : fix(v, 1))), () => tipRows(`${rows[y]}, ${cols[x]}`, [['Average cut', v == null ? '–' : fix(v, 2)], ['Notes', S.grid_count[y][x]]])))));
}
const TURN = [180, 0, 90, 270, 135, 225, 45, 315], WAY = ['Up', 'Down', 'Left', 'Right', 'Up left', 'Up right', 'Down left', 'Down right', 'Any (dot)'];
const ways = w => h('div', {class: 'cuts'}, [4, 0, 5, 2, 8, 3, 6, 1, 7].map(d => tipOn(h('div', {style: heat(w[d])}, d === 8 ? h('svg', {viewBox: '0 0 20 20'}, h('circle', {cx: 10, cy: 10, r: 4})) : h('svg', {viewBox: '0 0 20 20', style: `transform:rotate(${TURN[d]}deg)`}, h('path', {d: 'M4 7l6 6 6-6'})),
  h('span', null, w[d] == null ? '–' : fix(w[d], 1))), () => tipRows(WAY[d], [['Average cut', w[d] == null ? 'No such note' : fix(w[d], 2)]]))));

export default function stats({stats: S, pp, made_here}, {seek} = {}) {
  const [l, r] = S.hands, slips = S.missed + S.bad + S.bombs + S.walls, SLIP = {missed: 'Missed', bad: 'Bad cut', bomb: 'Bomb hit', wall: 'In a wall'};
  const row = (name, f, title) => h('tr', {title}, h('th', {scope: 'row'}, name), h('td', null, f(l)), h('td', null, f(r)));
  const cut = S.line.filter(p => p[2] != null), x = S.line.map(p => p[0]), low = Math.min(...S.line.slice(2).map(p => p[1]), S.acc);
  const cutsLow = S.spread.findIndex(v => v), from = Math.max(0, Math.min(cutsLow, 25)), shown = S.spread.slice(from);
  const slipList = S.slips.map(s => { const kids = [h('time', null, clock(s.time)), h('i', {class: s.kind === 'missed' ? 'error' : 'warn'}), h('span', null, h('b', null, SLIP[s.kind]), s.hand == null ? '' : `${HAND[s.hand]} hand`)]; return h('li', null, seek ? h('button', {onclick: () => seek(Math.max(s.time - 2, 0))}, kids) : h('div', null, kids)); });
  return h('div', {class: 'stats'},
    h('div', {class: 'tiles'}, h('div', {class: 'hero', style: {'--c': 'var(--ink)'}}, h('span', null, 'Accuracy'), h('b', null, fix(S.acc * 100, 2), h('i', null, '%')), h('small', null, `rank ${S.rank}`)),
      tile('Score', num(S.score), `of ${num(S.most)}`), tile(S.full_combo ? 'Full combo' : 'Mistakes', S.full_combo ? 'Yes' : slips, S.full_combo ? `${num(S.good)} notes` : `${pct(S.fc_acc, 2)} without them`), tile('Longest combo', num(S.max_combo), `of ${num(S.notes)} notes`), tile('Average cut', fix(S.average, 2), 'of 115'), tile('Perfect cuts', num(S.perfect), `${S.perfect_streak} in a row`),
      tile('Missed', S.missed), tile('Bad cuts', S.bad), tile('Bombs hit', S.bombs), tile('Walls hit', S.walls), tile('Lowest energy', pct(S.lowest_energy, 0), S.failed ? 'would have failed' : 'passed')),
    worth(pp, S, made_here),
    h('div', {class: 'read'},
      panel('Accuracy through the song', 'The score so far, next to the most possible by then.', lines([{name: 'Accuracy', color: 'var(--ink)', x, y: S.line.map(p => p[1] * 100)}], {xFmt: clock, yFmt: v => fix(v, 1) + '%', yMin: Math.floor(low * 100 - .5), yMax: 100, onpick: seek})),
      panel('Average cut through the song', 'Of 115. A miss counts as 0, and the links of chains are left out.', lines([{name: 'Average cut', color: 'var(--ink)', x: cut.map(p => p[0]), y: cut.map(p => p[2])}], {xFmt: clock, yFmt: v => fix(v, 0), yMin: Math.min(100, Math.floor(Math.min(...cut.map(p => p[2])) / 5) * 5), yMax: 115, onpick: seek})),
      panel('Hands', null, h('table', {class: 'hands'}, h('thead', null, h('tr', null, h('th', {scope: 'col'}), h('th', {scope: 'col'}, h('i', {style: {background: RED}}), 'Left'), h('th', {scope: 'col'}, h('i', {style: {background: BLUE}}), 'Right'))), h('tbody', null,
        row('Average cut, of 115', d => fix(d.score, 2)), row('Before the cut, of 70', d => fix(d.before, 2)), row('After the cut, of 30', d => fix(d.after, 2)), row('Centre, of 15', d => fix(d.centre, 2)),
        row('Pre-swing', d => pct(d.pre_swing), '100% is a full swing before the note'), row('Post-swing', d => pct(d.post_swing), '100% is a full swing after the note'), row('Time dependence', d => fix(d.time_dependence, 3), 'How much the points depend on the moment of the cut. Lower is better.'), row('Off the centre', d => d.off_centre == null ? '–' : fix(d.off_centre * 100, 1) + ' cm'),
        row('Timing, average', d => ms(d.timing), 'Above zero is before the beat, below is after it'), row('Timing, usually within', d => d.timing_spread == null ? '–' : '±' + fix(d.timing_spread * 1000, 1) + ' ms'), row('Saber speed at the cut', d => d.speed == null ? '–' : fix(d.speed, 1) + ' m/s'),
        row('Notes', d => num(d.notes)), row('Missed', d => d.missed), row('Bad cuts', d => d.bad), row('Bombs hit', d => d.bombs)))),
      h('div', {class: 'stack'},
        panel('Points per cut', S.below ? `${S.below} more ${S.below === 1 ? 'cut was' : 'cuts were'} under 70.` : null, bars(shown, shown.map((_, i) => String(70 + from + i)), {height: 170, every: shown.length > 25 ? 5 : 3, color: 'var(--violet)', unit: ' points'})),
        panel('Timing', 'How far from the beat the cuts came, in milliseconds. Left is after it.', bars(S.timing, S.timing.map((_, i) => String((i - 16) * 5)), {height: 170, every: 8, color: 'var(--violet)', unit: ' ms'}))),
      panel('Average cut by place', null, grid(S)),
      panel('Average cut by direction', null, h('div', {class: 'pair'}, S.ways.map((w, i) => h('div', null, h('h3', null, `${HAND[i]} hand`), ways(w))))),
      panel('Body', null, h('dl', {class: 'plan'}, [['Player height', fix(S.body.height, 2) + ' m'], ['Head, on average', `${fix(S.body.head[1], 2)} m up, ${fix(Math.abs(S.body.head[2]), 2)} m ${S.body.head[2] < 0 ? 'back' : 'forward'}`], ['Lowest the head went', S.body.lowest != null && fix(S.body.lowest, 2) + ' m'], ['Furthest to a side', S.body.lean != null && fix(S.body.lean * 100, 0) + ' cm'], ['Left hand travelled', num(S.body.distance[0]) + ' m'], ['Right hand travelled', num(S.body.distance[1]) + ' m'],
        ['Fastest left hand', S.body.fastest[0] != null && fix(S.body.fastest[0], 1) + ' m/s'], ['Fastest right hand', S.body.fastest[1] != null && fix(S.body.fastest[1], 1) + ' m/s'], ['Length', clock(S.seconds)], ['Pauses', S.pauses]].filter(x => x[1] !== false).map(([a, b]) => h('div', null, h('dt', null, a), h('dd', null, b))))),
      panel('Mistakes', slips && seek ? 'Each one jumps the replay to two seconds before it.' : null, slips ? h('ol', {class: 'problems'}, slipList) : h('p', {class: 'dim'}, 'None. Every note was cut.'))));
}
