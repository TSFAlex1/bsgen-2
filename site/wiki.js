// Search, the page list on phones, copy buttons, and which heading is being read.
const $ = (s, at = document) => at.querySelector(s), $$ = (s, at = document) => [...at.querySelectorAll(s)];
const make = (tag, props = {}, ...kids) => { const el = Object.assign(document.createElement(tag), props); el.append(...kids); return el; };

const q = $('#q'), hits = $('#hits'); let index = null, at = -1, loading = null;
const get = () => loading ||= fetch('search.json').then(r => r.json()).then(d => { index = d.map(([page, title, id, head, text]) => ({page, title, id, head, text, t: title.toLowerCase(), h: head.toLowerCase(), x: text.toLowerCase()})); }).catch(() => { loading = null; });
const snippet = (e, words) => {
  const k = Math.max(0, Math.min(...words.map(w => e.x.indexOf(w)).filter(i => i >= 0), e.text.length)), from = k >= e.text.length ? 0 : Math.max(0, k - 40), cut = (from ? '…' : '') + e.text.slice(from, from + 130) + (e.text.length > from + 130 ? '…' : ''), out = [];
  const find = new RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi'); cut.split(find).forEach((s, i) => out.push(i % 2 ? make('mark', {textContent: s}) : s)); return out;
};
function search() {
  const words = q.value.toLowerCase().split(/\s+/).filter(Boolean); at = -1;
  if (!words.length || !index) { hits.hidden = true; q.setAttribute('aria-expanded', 'false'); return; }
  const found = index.map(e => { let n = 0; for (const w of words) { const s = (e.h.startsWith(w) ? 12 : e.h.includes(w) ? 8 : 0) + (e.t.startsWith(w) ? 7 : e.t.includes(w) ? 5 : 0) * (e.id ? .6 : 1.4) + (e.x.includes(w) ? 2 : 0); if (!s) return null; n += s; } return [n, e]; }).filter(Boolean).sort((a, b) => b[0] - a[0]).slice(0, 9);
  hits.replaceChildren(...(found.length ? found.map(([, e], i) => make('li', {role: 'option', id: 'hit' + i}, make('a', {href: (e.page === 'index' ? './' : e.page) + (e.id ? '#' + e.id : ''), tabIndex: -1}, make('b', {textContent: e.head || e.title}), e.head ? make('span', {textContent: e.title}) : '', make('small', {}, ...snippet(e, words))))) : [make('li', {className: 'none', textContent: 'Nothing found. Try another word.'})]));
  hits.hidden = false; q.setAttribute('aria-expanded', 'true');
}
q.addEventListener('focus', () => get().then(search)); q.addEventListener('input', () => get().then(search));
q.addEventListener('keydown', e => {
  const all = $$('a', hits);
  if (e.key === 'Escape') { q.value = ''; search(); q.blur(); }
  if (e.key === 'Enter' && all.length) (all[at] || all[0]).click();
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && all.length) { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : -1) + all.length + (at < 0 && e.key === 'ArrowUp' ? 1 : 0)) % all.length; all.forEach((a, i) => a.parentNode.setAttribute('aria-selected', String(i === at))); all[at].scrollIntoView({block: 'nearest'}); q.setAttribute('aria-activedescendant', 'hit' + at); }
});
addEventListener('click', e => { if (!e.target.closest('.find') || e.target.closest('#hits a')) hits.hidden = true; });
addEventListener('keydown', e => { if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); } });

const menu = $('.menu'), side = $('.side');
const open = on => { menu.setAttribute('aria-expanded', String(on)); side.classList.toggle('open', on); document.body.classList.toggle('locked', on); };
menu.onclick = () => open(menu.getAttribute('aria-expanded') !== 'true'); side.addEventListener('click', e => { if (e.target.closest('a')) open(false); });
addEventListener('keydown', e => { if (e.key === 'Escape') open(false); });
$('.side [aria-current]')?.scrollIntoView({block: 'nearest'}); scrollTo(0, scrollY);

for (const pre of $$('main pre')) {
  const b = make('button', {className: 'copy', textContent: 'Copy', type: 'button'}); const box = make('div', {className: 'code'}); pre.before(box); box.append(pre, b); pre.tabIndex = 0;
  b.onclick = async () => { try { await navigator.clipboard.writeText(pre.textContent.trimEnd()); b.textContent = 'Copied'; } catch { b.textContent = 'Select and copy it'; } setTimeout(() => { b.textContent = 'Copy'; }, 2000); };
}
for (const h of $$('main h2[id], main h3[id], .setting[id] h3')) { const id = h.id || h.parentNode.id; h.append(make('a', {className: 'here', href: '#' + id, textContent: '#', ariaLabel: 'Link to this part'})); }

const toc = $$('.toc a'); if (toc.length) {
  const heads = toc.map(a => document.getElementById(decodeURIComponent(a.hash.slice(1))));
  const mark = () => { let k = 0; heads.forEach((h, i) => { if (h && h.getBoundingClientRect().top < 120) k = i; }); if (scrollY > 0 && innerHeight + scrollY >= document.body.scrollHeight - 4) k = heads.length - 1; toc.forEach((a, i) => a.toggleAttribute('aria-current', i === k)); };
  let due = false; addEventListener('scroll', () => { if (!due) { due = true; requestAnimationFrame(() => { due = false; mark(); }); } }, {passive: true}); mark();
}
