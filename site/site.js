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
new IntersectionObserver(e => { if (!e.at(-1).isIntersecting) film.pause(); else if (!paused && !$('#replay').open) film.play().catch(() => {}); }, {threshold: .1}).observe(film);

// The files' own sound is already at 40%, because phones don't let a page set the volume.
const sound = $('#sound'), WAVES = 'M4 9v6h4l5 4V5L8 9zM16.5 9a4 4 0 010 6M19 6a8.5 8.5 0 010 12', CROSS = 'M4 9v6h4l5 4V5L8 9zM17 9.5l5 5M22 9.5l-5 5';
const heard = () => { $('path', sound).setAttribute('d', film.muted ? CROSS : WAVES); $('span', sound).textContent = film.muted ? 'Unmute' : 'Mute'; };
sound.onclick = () => { film.muted = !film.muted; heard(); if (!film.muted && film.paused) { paused = false; film.play().catch(() => {}); } };
heard();

// The whole song in BeatLeader's replayer. player/ is a copy of it that knows the bot's name and picture, which their site can't show. It's only loaded when someone asks for it, and goes away again when closed
const box = $('#replay'), stage = $('.stage'), file = p => new URL(p, location.href).href;
// the number goes up when replay/map.zip changes, because browsers keep the old one for a day
const url = file('player/index.html') + '?' + new URLSearchParams({map: file('api/false-amber?v=2'), bsor: file('replay/false-amber.bsor'), autoplay: 'true'});
let resume = false;
$('#outside').href = url;
$('#whole').onclick = () => {
  resume = !film.paused; film.pause();
  if (navigator.gpu) { const f = document.createElement('iframe'); f.src = url; f.title = 'BeatLeader’s replayer with the full song'; f.allow = 'autoplay; fullscreen'; stage.replaceChildren(f); }
  else { const p = document.createElement('p'); p.textContent = 'The replayer needs WebGPU, which this browser doesn’t have or has turned off. It works in a current Chrome or Edge.'; stage.replaceChildren(p); }
  box.showModal();
};
$('#shut').onclick = () => box.close();
$('#outside').onclick = () => box.close();
box.onclick = e => { if (e.target === box) box.close(); };
box.onclose = () => { stage.replaceChildren(); if (resume) film.play().catch(() => {}); };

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
