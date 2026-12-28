import {h, tipOn, tipRows, tipAt, tipOff, clock, fix, clamp} from './lib.js';

const redraw = (box, draw) => { const ro = new ResizeObserver(() => box.isConnected && box.clientWidth && draw()); ro.observe(box); return box; };
const nice = max => { const p = 10 ** Math.floor(Math.log10(max || 1)); for (const m of [1, 1.5, 2, 3, 4, 6, 8, 10]) if (max <= m * p) return m * p; };

// lines over a shared x, crosshair on hover. series: [{name, color, x, y}]
export function lines(series, {height = 190, xName = '', xFmt = String, yFmt = v => fix(v, 1), yMin = 0, yMax, area = false, onpick, refs = []} = {}) {
  const box = h('div', {class: 'chart', style: {height: height + 'px'}});
  return redraw(box, () => {
    const W = box.clientWidth, H = height, L = 42, R = 14, T = 10, B = 24;
    const xs = series.flatMap(s => s.x), ys = series.flatMap(s => s.y).concat(refs.map(r => r.y));
    if (!xs.length) return box.replaceChildren(h('p', {class: 'dim'}, 'Nothing to show yet.'));
    const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1e-9);
    let y0 = yMin ?? Math.min(...ys), y1 = yMax ?? Math.max(...ys);
    if (yMin == null) { const p = (y1 - y0 || Math.abs(y1) || 1) * .12; y0 -= p; y1 += p; } else y1 = yMax ?? nice(y1);
    const X = v => L + (v - x0) / (x1 - x0) * (W - L - R), Y = v => T + (1 - (v - y0) / (y1 - y0 || 1)) * (H - T - B);
    const ticks = [0, .5, 1].map(f => y0 + f * (y1 - y0)), xt = Array.from({length: W < 420 ? 4 : 6}, (_, i, a) => x0 + i / ((W < 420 ? 4 : 6) - 1) * (x1 - x0));
    const cross = h('line', {class: 'cross', y1: T, y2: H - B, x1: -9, x2: -9}), dots = series.map(s => h('circle', {r: 4, cx: -9, cy: -9, fill: s.color, class: 'ring'}));
    const svg = h('svg', {width: W, height: H, role: 'img', 'aria-label': series.map(s => s.name).join(' and ')},
      ticks.map(t => [h('line', {class: 'grid', x1: L, x2: W - R, y1: Y(t), y2: Y(t)}), h('text', {x: L - 8, y: Y(t) + 4, 'text-anchor': 'end'}, yFmt(t))]),
      xt.map((t, i) => h('text', {x: X(t), y: H - 6, 'text-anchor': i === 0 ? 'start' : i === xt.length - 1 ? 'end' : 'middle'}, xFmt(t))),
      series.map(s => { const p = s.x.map((v, i) => `${i ? 'L' : 'M'}${X(v).toFixed(1)} ${Y(clamp(s.y[i], y0, y1)).toFixed(1)}`).join('');
        return [area && h('path', {d: `${p}L${X(s.x.at(-1))} ${Y(y0)}L${X(s.x[0])} ${Y(y0)}Z`, fill: s.color, opacity: .1}), h('path', {d: p, class: 'line', stroke: s.color})]; }),
      refs.map(r => [h('line', {class: 'ref', x1: L, x2: W - R, y1: Y(r.y), y2: Y(r.y)}), h('text', {x: W - R, y: Y(r.y) - 6, 'text-anchor': 'end'}, r.name)]),
      cross, dots);
    svg.addEventListener('pointermove', e => {
      const v = x0 + (e.clientX - svg.getBoundingClientRect().left - L) / (W - L - R) * (x1 - x0);
      const at = series.map(s => { let b = 0; for (let i = 1; i < s.x.length; i++) if (Math.abs(s.x[i] - v) < Math.abs(s.x[b] - v)) b = i; return b; });
      const px = X(series[0].x[at[0]]); cross.setAttribute('x1', px); cross.setAttribute('x2', px);
      series.forEach((s, i) => { dots[i].setAttribute('cx', X(s.x[at[i]])); dots[i].setAttribute('cy', Y(clamp(s.y[at[i]], y0, y1))); });
      tipAt(e.clientX, e.clientY, tipRows(`${xName} ${xFmt(series[0].x[at[0]])}`.trim(), series.map((s, i) => [s.name, yFmt(s.y[at[i]]), s.color])));
    });
    svg.addEventListener('pointerleave', () => { tipOff(); [cross].forEach(c => { c.setAttribute('x1', -9); c.setAttribute('x2', -9); }); dots.forEach(d => d.setAttribute('cx', -9)); });
    if (onpick) { svg.style.cursor = 'pointer'; svg.addEventListener('click', e => onpick(clamp(x0 + (e.clientX - svg.getBoundingClientRect().left - L) / (W - L - R) * (x1 - x0), x0, x1))); }
    box.replaceChildren(svg);
  });
}
export const legend = items => h('div', {class: 'legend'}, items.map(([n, c]) => h('span', null, h('i', {style: {background: c}}), n)));

// columns; labels[i] names bar i
export function bars(values, labels, {height = 130, color = 'var(--violet)', unit = '', every = 1, fmt = String} = {}) {
  const max = Math.max(...values, 1), total = values.reduce((a, b) => a + b, 0) || 1;
  return h('div', {class: 'bars', style: {height: height + 'px'}}, values.map((v, i) => tipOn(h('div', null, h('i', {style: {height: `calc((100% - 20px) * ${v / max})`, background: color}}), h('span', null, i % every ? '' : labels[i])),
    () => tipRows(`${labels[i]}${unit}`, [['', `${fmt(v)} (${Math.round(v / total * 100)}%)`]]))));
}

// 4x3 lanes, bottom row last on screen
export function lanes(grid, color) {
  const all = grid.flat(), max = Math.max(...all, 1), sum = all.reduce((a, b) => a + b, 0) || 1;
  const cols = ['far left', 'left', 'right', 'far right'], rows = ['bottom', 'middle', 'top'];
  return h('div', {class: 'lanes'}, [2, 1, 0].flatMap(y => [0, 1, 2, 3].map(x => tipOn(h('div', {style: {'--a': .06 + .94 * Math.sqrt(grid[y][x] / max), '--c': color}}, h('span', null, Math.round(grid[y][x] / sum * 100) + '%')),
    () => tipRows(`${rows[y]}, ${cols[x]}`, [['Notes', grid[y][x]]])))));
}
const TURN = [180, 0, 90, 270, 135, 225, 45, 315], NAMES = ['Up', 'Down', 'Left', 'Right', 'Up left', 'Up right', 'Down left', 'Down right', 'Any (dot)'];
export function cuts(c, color) {
  const max = Math.max(...c, 1), sum = c.reduce((a, b) => a + b, 0) || 1;
  return h('div', {class: 'cuts'}, [4, 0, 5, 2, 8, 3, 6, 1, 7].map(d => tipOn(h('div', {style: {'--a': .06 + .94 * Math.sqrt(c[d] / max), '--c': color}},
    d === 8 ? h('svg', {viewBox: '0 0 20 20'}, h('circle', {cx: 10, cy: 10, r: 4})) : h('svg', {viewBox: '0 0 20 20', style: `transform:rotate(${TURN[d]}deg)`}, h('path', {d: 'M4 7l6 6 6-6'})),
    h('span', null, Math.round(c[d] / sum * 100) + '%')), () => tipRows(NAMES[d], [['Notes', c[d]]]))));
}

// where a value sits in the range people's maps cover
export function ranges(rows) {
  const f = (r, v) => r.percent ? Math.round(v * 100) + '%' : v >= 100 ? Math.round(v) : fix(v, v < 1 ? 2 : 1);
  return h('div', {class: 'ranges'}, rows.map(r => {
    const has = r.p10 != null, top = Math.max(has ? r.p90 * 1.35 : 0, r.value * 1.08, 1e-6), p = v => clamp(v / top * 100, 0, 100);
    return tipOn(h('div', {class: has && !r.ok ? 'out' : ''}, h('span', null, r.label),
      h('div', {class: 'track'}, has && h('i', {class: 'band', style: {left: p(r.p10) + '%', width: Math.max(p(r.p90) - p(r.p10), .8) + '%'}}), has && h('i', {class: 'mid', style: {left: p(r.p50) + '%'}}), h('i', {class: 'dot', style: {left: p(r.value) + '%'}})),
      h('b', null, f(r, r.value))),
      () => tipRows(r.label, [['This map', f(r, r.value)], ...(has ? [['Typical for people', f(r, r.p50)], ['Middle 80%', `${f(r, r.p10)} to ${f(r, r.p90)}`]] : [])]));
  }));
}

export function wave(peaks, {height = 88, energy, seconds, marks = []} = {}) {
  const c = h('canvas', {class: 'wave', style: {height: height + 'px'}}), box = h('div', {class: 'wavebox'}, c, marks.map(m => h('span', {style: {left: m.at * 100 + '%'}}, m.text)));
  if (seconds) tipOn(c, e => { const r = c.getBoundingClientRect(), f = clamp((e.clientX - r.left) / r.width, 0, 1); return tipRows(clock(f * seconds), energy ? ['Bass', 'Mids', 'Highs'].map((n, i) => [n, Math.round(100 * energy[i][Math.min(energy[i].length - 1, Math.floor(f * energy[i].length))]) + '%', ['#f0405f', '#a066f0', '#3d8bff'][i]]) : []); });
  return redraw(box, () => {
    const W = c.clientWidth, H = height, d = devicePixelRatio || 1; c.width = W * d; c.height = H * d;
    const g = c.getContext('2d'); g.scale(d, d); const n = Math.floor(W / 3);
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i / n * peaks.length), b = Math.max(a + 1, Math.floor((i + 1) / n * peaks.length)); let v = 0; for (let k = a; k < b; k++) v = Math.max(v, peaks[k]);
      if (energy) { const e = energy.map(x => x[Math.floor(i / n * x.length)] || 0), s = e[0] + e[1] + e[2] || 1, w = e.map(x => x / s); g.fillStyle = `rgb(${w[0] * 240 + w[1] * 160 + w[2] * 61 | 0},${w[0] * 64 + w[1] * 102 + w[2] * 139 | 0},${w[0] * 95 + w[1] * 240 + w[2] * 255 | 0})`; } else g.fillStyle = '#6b6f7b';
      const q = Math.max(2, v * (H - 6)); g.fillRect(i * 3, (H - q) / 2, 2, q);
    }
  });
}
