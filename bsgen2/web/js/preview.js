import {fill, h, api, about, store, prefs, icon, I} from './lib.js';
import {set} from './prefs.js';

// A map in BeatLeader's replayer, which runs from this computer (see relay.py). It shows the map straight from its zip, with every note
// cut at its best. "AI bot" shows a replay instead, made once by a model of how people play. Nothing loads or plays before Play is pressed.
// ChroViewer can be picked instead. It is the same kind of page, with its own names for what to show and for what it says.
// bot: for the Replays page, which starts with the replay and asks before making one; onplay is told when one is begun and when it is there.
export default function preview({cover, onstate, bot, onplay, modes = []} = {}) {
  let mode = 'Standard'; // another game mode is only shown cut perfectly, the bot plays Standard
  const screen = h('div', {class: 'screen'}), bar = h('div', {class: 'under'}), box = h('section', {class: 'preview', 'aria-label': 'Map preview'}, screen, bar), wait = ms => new Promise(r => setTimeout(r, ms));
  let W = {state: 'none'}, shelf = 'library', bar0 = '', name = null, level = null, turn = 0, frame = null, shown = null, played = false, loaded = false, go = null; // go: null waits for Play, 'play' starts, 'still' opens paused at a moment
  const colab = () => W.relay === 'player', here = () => colab() ? location.origin + '/player' : `${location.protocol}//${location.hostname}:${W.relay}`, at = p => `${here()}/bsgen/${shelf}/${encodeURIComponent(name)}/${p}`;
  const hasMode = () => modes.some(m => m.there && m.name === mode && m.levels.includes(level));
  const RANK = {Easy: 1, Normal: 3, Hard: 5, Expert: 7, ExpertPlus: 9}, chro = () => prefs.viewer === 'chro', able = () => chro() || !!navigator.gpu;
  const chroLink = () => `${here()}/chro/?${new URLSearchParams(played ? {replayUrl: at('replay/' + W.replay.split('/').pop()), replayMap: at('map.zip')} : {map: at('map.zip'), difficulty: RANK[level], ...(hasMode() && {characteristic: mode})})}`;
  const link = () => { if (chro()) return chroLink(); const q = new URLSearchParams(played ? {map: at('map.zip'), bsor: at('replay/' + W.replay.split('/').pop())} : {mapLink: at('map.zip'), difficulty: level, mode: hasMode() ? mode : 'Standard'}); return `${here()}/?${q}`; };
  const curtain = (...kids) => { shown = frame = null; loaded = false; fill(screen, cover && h('img', {class: 'back', src: cover(name, shelf), alt: '', onerror: e => e.target.remove()}), h('div', {class: 'curtain'}, kids)); onstate?.(); };
  const say = m => frame?.contentWindow.postMessage(m, new URL(here()).origin);
  const jump = t => { if (!chro()) return say({version: 1, type: 'replayx:transport', transport: {time: t}}); say({type: 'chroviewer:seek', time: t}); if (go === 'still') say({type: 'chroviewer:pause'}); };
  const swap = to => { set('viewer', to); go = null; draw(); };
  function under() {
    const pick = (on, text, title) => h('button', {'aria-pressed': String(played === on), title, onclick: () => { if (played !== on) { played = on; go = null; bot || store.set('played', on); run(); } }}, text);
    const key = [name, level, shelf, played, !!frame, W.state, W.replay, W.part, W.relay, mode, prefs.viewer].join('|'); if (key === bar0) return; bar0 = key; // drawn again only when something changed, so a button keeps its focus
    fill(bar, h('div', {class: 'seg2', role: 'group', 'aria-label': 'How it is played'}, pick(false, 'Perfect', 'Every note is cut at its best'), pick(true, 'AI bot', 'By a model of how people play, with their timing and misses')),
      !played && modes.some(m => m.there) && h('select', {'aria-label': 'Game mode', onchange: e => { mode = e.target.value; go = go && 'play'; draw(); }}, [['Standard', 'Standard'], ...modes.filter(m => m.there).map(m => [m.name, m.label])].map(([value, t]) => h('option', {value, selected: value === mode}, t))),
      h('div', {class: 'row'}, h('select', {'aria-label': 'Viewer', title: 'Which viewer shows it', onchange: e => swap(e.target.value)}, [['beatleader', 'BeatLeader'], ['chro', 'ChroViewer']].map(([value, t]) => h('option', {value, selected: value === prefs.viewer}, t))),
        frame && !colab() && h('a', {href: link(), target: '_blank', rel: 'noopener'}, 'Open in a tab'),
        W.state === 'ready' && !bot && h('a', {href: `#replays/${shelf}/${encodeURIComponent(name)}/${level}`}, 'Statistics and pp'),
        W.state === 'ready' ? h('a', {class: 'button', href: W.replay, download: '', title: 'The bot’s replay of this difficulty as a .bsor file'}, icon(I.down, 16), 'Download replay')
          : W.state === 'playing' ? !played && h('span', null, `Making the replay, ${Math.round((W.part || 0) * 100)}%`)
          : !played && h('button', {class: 'quiet', title: 'The bot plays this difficulty and you get a .bsor file', onclick: () => run(true)}, W.state === 'failed' ? 'The replay failed. Try again' : 'Make a replay')));
  }
  function draw() {
    if (!W.relay) curtain(h('b', null, 'The preview couldn’t start'), h('p', null, 'No free port was found next to the app’s own. Close other programs, or start the app with another --port.'));
    else if (!able()) curtain(h('b', null, 'This browser can’t show BeatLeader’s viewer'), h('p', null, isSecureContext ? 'It needs WebGPU. Open the app in a current Chrome or Edge, or turn on graphics acceleration in the browser’s settings.' : 'Browsers only allow it on the computer the app runs on, at http://127.0.0.1.'), h('button', {onclick: () => swap('chro')}, 'Use ChroViewer'));
    else if (!played || W.state === 'ready') {
      const to = link();
      if (!go) curtain(h('button', {class: 'playbig', 'aria-label': played ? 'Play the replay' : 'Play the map', onclick: () => { go = 'play'; draw(); }}, icon(I.play, 30)), h('p', null, played ? 'The replay is ready' : 'Every note cut at its best'));
      else if (shown !== to) { shown = to; loaded = false; frame = h('iframe', {src: `${to}&autoplay=${go === 'play'}`, title: 'Map preview', allow: 'autoplay; fullscreen'}); fill(screen, frame, h('p', {class: 'loading', role: 'status'}, 'Loading the preview')); onstate?.(); }
    } else if (W.state === 'failed') curtain(h('b', null, 'The replay didn’t work'), h('p', null, W.error), h('button', {onclick: () => run(true)}, 'Try again'));
    else if (W.state === 'none') curtain(h('b', null, 'No replay yet'), h('p', null, 'The bot plays this difficulty once, the way people play. After that you can watch and download it.'), h('button', {onclick: () => run(true)}, 'Make the replay'));
    else curtain(h('b', null, W.waiting ? 'Waiting for the replay before it' : 'Playing the map'), h('p', null, W.left != null ? `${about(W.left)} left` : W.part ? `${Math.round(W.part * 100)}% done` : 'A model of how people play makes a replay of it once.'), h('div', {class: 'bar'}, h('i', {style: {width: (W.part || 0) * 100 + '%'}})));
    under();
  }
  async function run(again) {
    const me = ++turn, url = `${shelf}/${encodeURIComponent(name)}/watch/${level}`;
    try {
      let w = await (again ? api(url, {}) : api(url));
      if (me !== turn) return;
      if (played && !bot && w.state === 'none') w = await api(url, {});
      for (let first = true, busy = false; me === turn; first = false) {
        W = w; if (first || played) draw(); else under();
        if (busy ? W.state !== 'playing' : W.state === 'playing') onplay?.();
        if (!(busy = W.state === 'playing')) return;
        await wait(700); if (me !== turn || !box.isConnected) return;
        w = await api(url);
      }
    } catch (e) { if (me === turn) curtain(h('b', null, 'The preview didn’t work'), h('p', null, e.message)); }
  }
  let next = null;
  const heard = e => {
    if (!frame || e.source !== frame.contentWindow) return;
    const was = loaded, type = e.data?.type;
    if (type === 'replayx:state') loaded = e.data.status === 'ready'; else if (type === 'chroviewer:time') loaded = true; else if (type !== 'chroviewer:failed') return; // ChroViewer tells the time as soon as it has the song
    if (loaded || type === 'chroviewer:failed' || e.data.status === 'error') screen.querySelector('.loading')?.remove();
    if (loaded && next != null) { jump(next); next = null; }
    if (was !== loaded) { onstate?.(); if (loaded && !chro()) reached(); }
  };
  // the shapes of the notes come from BeatLeader the first time, and without them the map would look empty
  async function reached() {
    const me = turn, w = await api(`${shelf}/${encodeURIComponent(name)}/watch/${level}`).catch(() => null);
    if (me === turn && w?.cut_off) { curtain(h('b', null, 'BeatLeader can’t be reached'), h('p', null, 'The preview gets its notes and stages from there the first time, and keeps them. Connect to the internet and try again.'), h('button', {onclick: () => run()}, 'Try again')); under(); }
  }
  addEventListener('message', heard);
  return {
    box,
    show(n, l, on = 'library') { if (n === name && l === level && on === shelf) return; name = n; level = l; shelf = on; next = go = null; played = bot || store.get('played', false); run(); },
    again() { if (name) run(); },
    clear() { turn++; name = level = shown = frame = go = null; loaded = false; W = {state: 'none'}; screen.replaceChildren(); },
    seek(t) { if (!this.ready) return; if (!frame) { go = 'still'; next = t; draw(); } else if (loaded) jump(t); else next = t; box.scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'nearest'}); },
    close() { turn++; frame = go = null; W = {state: 'none'}; removeEventListener('message', heard); screen.replaceChildren(); },
    // where the map editor opens this map: BeatLeader's, from the same copy
    editor(n, l, t) { return W.relay && navigator.gpu ? `${here()}/editor?${new URLSearchParams({mapLink: `${here()}/bsgen/library/${encodeURIComponent(n)}/map.zip`, difficulty: l, mode: 'Standard', ...(t > 0 ? {time: Math.round(t * 1000)} : {})})}` : null; },
    get ready() { return !!(W.relay && able() && (!played || W.state === 'ready')); },
  };
}
