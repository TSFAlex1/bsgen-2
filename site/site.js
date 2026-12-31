const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

const top = $('.top'), solid = () => top.classList.toggle('solid', scrollY > 10);
addEventListener('scroll', solid, {passive: true}); solid();

// the video runs while it can be seen, unless someone paused it or asked for less motion
const film = $('#film'), play = $('#play');
let paused = still;
const ICON = {play: 'M7 4l13 8-13 8z', pause: 'M6 4h4v16H6zM14 4h4v16h-4z'};
const shown = () => { $('path', play).setAttribute('d', film.paused ? ICON.play : ICON.pause); play.setAttribute('aria-label', film.paused ? 'Play the video' : 'Pause the video'); };
film.addEventListener('play', shown); film.addEventListener('pause', shown);
play.onclick = () => { paused = !film.paused; film.paused ? film.play().catch(() => {}) : film.pause(); };
new IntersectionObserver(e => { if (!e.at(-1).isIntersecting) film.pause(); else if (!paused) film.play().catch(() => {}); }, {threshold: .1}).observe(film);

// the bars grow once, when they come into view
const better = $('#better');
if (!still) { better.classList.add('wait'); new IntersectionObserver((e, o) => { if (e.at(-1).isIntersecting) { better.classList.remove('wait'); o.disconnect(); } }, {threshold: .35}).observe(better); }

// Windows and Linux: choosing one chooses it in both places
const tabs = $$('[role=tab]'), linux = t => t.id.startsWith('tab-lin');
const choose = lin => { for (const t of tabs) { const on = linux(t) === lin; t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1; $('#' + t.getAttribute('aria-controls')).hidden = !on; } };
for (const t of tabs) {
  t.onclick = () => { const y = t.getBoundingClientRect().top; choose(linux(t)); scrollBy({top: t.getBoundingClientRect().top - y, behavior: 'instant'}); };
  t.onkeydown = e => { if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return; const o = $$('[role=tab]', t.parentElement).find(x => x !== t); o.click(); o.focus(); };
}
if (/Linux|X11/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent)) choose(true);

for (const b of $$('.copy')) b.onclick = async () => {
  const code = $('code', b.parentElement);
  try { await navigator.clipboard.writeText(code.textContent); b.textContent = 'Copied'; }
  catch { getSelection().selectAllChildren(code); b.textContent = 'Press Ctrl+C'; }
  setTimeout(() => { b.textContent = 'Copy'; }, 2000);
};
