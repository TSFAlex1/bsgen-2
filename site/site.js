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
new IntersectionObserver(e => { if (!e.at(-1).isIntersecting) film.pause(); else if (!paused && !frame) film.play().catch(() => {}); }, {threshold: .1}).observe(film);

// The files' own sound is already at 40%, because phones don't let a page set the volume.
const sound = $('#sound'), WAVES = 'M4 9v6h4l5 4V5L8 9zM16.5 9a4 4 0 010 6M19 6a8.5 8.5 0 010 12', CROSS = 'M4 9v6h4l5 4V5L8 9zM17 9.5l5 5M22 9.5l-5 5';
const heard = () => { $('path', sound).setAttribute('d', film.muted ? CROSS : WAVES); $('span', sound).textContent = film.muted ? 'Unmute' : 'Mute'; };
sound.onclick = () => { film.muted = !film.muted; heard(); if (!film.muted && film.paused) { paused = false; film.play().catch(() => {}); } };
heard();

// The whole song in BeatLeader's replayer, in the video's place. player/ is a copy of the replayer that knows the bot's name and
// picture, which their site can't show. The number goes up when replay/map.zip changes, because browsers keep the old one for a day.
const whole = $('#whole'), screenBox = $('.screen'), wait = $('#wait'), file = p => new URL(p, location.href).href;
const url = file('player/index.html') + '?' + new URLSearchParams({map: file('api/false-amber?v=2'), bsor: file('replay/false-amber.bsor')});
whole.href = $('#outside').href = url;
let frame = null, resume = false, timer = 0;
const tell = t => { wait.textContent = t; wait.hidden = !t; };
whole.onclick = e => {
  if (e.ctrlKey || e.metaKey || e.shiftKey || !navigator.gpu) return; // the page itself says what a browser without WebGPU can do
  e.preventDefault();
  resume = !film.paused; film.pause();
  screenBox.classList.add('whole'); $('#bar').hidden = false;
  tell('Loading the full song. The first time can take a while.');
  frame = document.createElement('iframe');
  frame.title = 'BeatLeader’s replayer with the full song'; frame.allow = 'autoplay; fullscreen'; frame.src = url + '&autoplay=true';
  screenBox.append(frame, wait);
  timer = setTimeout(() => tell('This is taking long. If nothing shows up, use “Open in a new tab” below.'), 40000);
  $('#back').focus({preventScroll: true});
  screenBox.scrollIntoView({block: 'start'});
};
// the replayer says four times a second how it is doing
addEventListener('message', e => {
  if (!frame || e.source !== frame.contentWindow || e.data?.type !== 'replayx:state') return;
  const d = e.data;
  if (d.error) { clearTimeout(timer); tell('The replayer stopped working here. Use “Open in a new tab” below.'); }
  else if (d.ready && d.time > .1) { clearTimeout(timer); tell(''); }
  else if (d.ready && (d.audioBlocked || !d.playing)) { clearTimeout(timer); tell('Click to play'); }
});
$('#back').onclick = () => {
  clearTimeout(timer); frame?.remove(); frame = null; tell('');
  screenBox.classList.remove('whole'); $('#bar').hidden = true; whole.focus({preventScroll: true});
  if (resume) film.play().catch(() => {});
};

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
