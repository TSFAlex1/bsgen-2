import {h} from './lib.js';

// A QR code of a short text, up to 106 bytes: byte mode, error correction L, versions 1 to 5 (ISO/IEC 18004).
const DATA = [19, 34, 55, 80, 108], CHECK = [7, 10, 15, 20, 26];
const EXP = [], LOG = []; for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 0x11d; }
const times = (a, b) => a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0;
function check(data, n) {
  let g = [1]; for (let i = 0; i < n; i++) { const next = Array(g.length + 1).fill(0); g.forEach((c, k) => { next[k] ^= c; next[k + 1] ^= times(c, EXP[i]); }); g = next; }
  const rest = [...data, ...Array(n).fill(0)];
  for (let i = 0; i < data.length; i++) { const c = rest[i]; if (c) g.forEach((v, k) => { rest[i + k] ^= times(v, c); }); }
  return rest.slice(data.length);
}
const MASKS = [(r, c) => (r + c) % 2, r => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3, (r, c) => ((r >> 1) + Math.floor(c / 3)) % 2, (r, c) => r * c % 2 + r * c % 3, (r, c) => (r * c % 2 + r * c % 3) % 2, (r, c) => ((r + c) % 2 + r * c % 3) % 2];
export function modules(text) {
  const bytes = [...new TextEncoder().encode(text)], v = DATA.findIndex(d => bytes.length <= d - 2); if (v < 0) return null;
  const bits = []; const put = (x, n) => { for (let i = n - 1; i >= 0; i--) bits.push(x >> i & 1); };
  put(4, 4); put(bytes.length, 8); bytes.forEach(b => put(b, 8)); put(0, Math.min(4, DATA[v] * 8 - bits.length)); while (bits.length % 8) bits.push(0);
  const data = []; for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2)); for (let i = 0; data.length < DATA[v]; i++) data.push(i % 2 ? 17 : 236);
  const all = [...data, ...check(data, CHECK[v])].flatMap(b => [7, 6, 5, 4, 3, 2, 1, 0].map(i => b >> i & 1)), n = 21 + 4 * v;
  const M = Array.from({length: n}, () => Array(n).fill(null)), set = (r, c, x) => { if (r >= 0 && c >= 0 && r < n && c < n) M[r][c] = x ? 1 : 0; };
  for (const [r, c] of [[0, 0], [0, n - 7], [n - 7, 0]]) for (let i = -1; i < 8; i++) for (let j = -1; j < 8; j++) { const e = Math.max(Math.abs(i - 3), Math.abs(j - 3)); set(r + i, c + j, e !== 2 && e < 4); }
  if (v) for (let i = -2; i < 3; i++) for (let j = -2; j < 3; j++) set(n - 7 + i, n - 7 + j, Math.max(Math.abs(i), Math.abs(j)) !== 1);
  for (let i = 8; i < n - 8; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  const form = (X, mask) => { let d = 8 | mask, f = d << 10; for (let i = 4; i >= 0; i--) if (f >> i + 10 & 1) f ^= 0x537 << i; f = (d << 10 | f) ^ 0x5412;
    for (let i = 0; i < 15; i++) { const b = f >> i & 1; X[i < 6 ? i : i < 8 ? i + 1 : n - 15 + i][8] = b; X[8][i < 8 ? n - 1 - i : i < 9 ? 7 : 14 - i] = b; } X[n - 8][8] = 1; };
  form(M, 0); // holds the places
  const free = []; for (let c = n - 1, up = true; c > 0; c -= 2, up = !up) { if (c === 6) c--; for (let k = 0; k < n; k++) for (const d of [0, 1]) { const r = up ? n - 1 - k : k; if (M[r][c - d] === null) free.push([r, c - d]); } }
  let best = null, least = Infinity;
  MASKS.forEach((f, m) => {
    const X = M.map(r => [...r]); free.forEach(([r, c], i) => { X[r][c] = (all[i] || 0) ^ (f(r, c) === 0 ? 1 : 0); }); form(X, m);
    let bad = 0; for (let r = 0; r < n; r++) for (const at of [c => X[r][c], c => X[c][r]]) for (let c = 1, run = 1; c <= n; c++) { if (c < n && at(c) === at(c - 1)) run++; else { if (run > 4) bad += run - 2; run = 1; } }
    for (let r = 1; r < n; r++) for (let c = 1; c < n; c++) if (X[r][c] === X[r - 1][c] && X[r][c] === X[r][c - 1] && X[r][c] === X[r - 1][c - 1]) bad += 3;
    bad += Math.floor(Math.abs(X.flat().reduce((a, b) => a + b) / n / n - .5) * 20) * 10;
    if (bad < least) { least = bad; best = X; }
  });
  return best;
}
export default function qr(text, size = 176) {
  const X = modules(text); if (!X) return null; const n = X.length, q = 4;
  return h('svg', {viewBox: `0 0 ${n + 2 * q} ${n + 2 * q}`, width: size, height: size, class: 'qr', role: 'img', 'aria-label': 'QR code with the address', 'shape-rendering': 'crispEdges'}, h('rect', {width: n + 2 * q, height: n + 2 * q, fill: '#fff'}),
    h('path', {fill: '#000', d: X.flatMap((r, y) => r.map((on, x) => on ? `M${x + q} ${y + q}h1v1h-1z` : '')).join('')}));
}
