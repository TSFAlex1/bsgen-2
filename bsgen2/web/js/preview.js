import {fill, h, api, store, icon, I} from './lib.js';

// A map in BeatLeader's replayer, which runs from this computer (see relay.py). It shows the map straight from its zip, with every note
// cut at its best. "Played" shows a replay instead, made once by a model of how people play. Nothing loads or plays before Play is pressed.
export default function preview({cover, onstate} = {}) {
  const screen = h('div', {class: 'screen'}), bar = h('div', {class: 'under'}), box = h('section', {class: 'preview', 'aria-label': 'Map preview'}, screen, bar), wait = ms => new Promise(r => setTimeout(r, ms));
  let W = {state: 'none'}, name = null, level = null, turn = 0, frame = null, shown = null, played = false, loaded = false, go = null; // go: null waits for Play, 'play' starts, 'still' opens paused at a moment
  const here = () => `${location.protocol}//${location.hostname}:${W.relay}`, at = p => `${here()}/bsgen/${encodeURIComponent(name)}/${p}`;
  const link = () => { const q = new URLSearchParams(played ? {map: at('map.zip'), bsor: at('replay/' + W.replay.split('/').pop())} : {mapLink: at('map.zip'), difficulty: level, mode: 'Standard'}); return `${here()}/?${q}`; };
  const curtain = (...kids) => { shown = frame = null; loaded = false; fill(screen, cover && h('img', {class: 'back', src: cover(name), alt: '', onerror: e => e.target.remove()}), h('div', {class: 'curtain'}, kids)); onstate?.(); };
  const say = m => frame?.contentWindow.postMessage({version: 1, ...m}, here());
  function under() {
    const pick = (on, text, title) => h('button', {'aria-pressed': String(played === on), title, onclick: () => { if (played !== on) { played = on; go = null; store.set('played', on); run(); } }}, text);
    fill(bar, h('div', {class: 'seg2', role: 'group', 'aria-label': 'How it is played'}, pick(false, 'Perfect', 'Every note is cut at its best'), pick(true, 'Played', 'By a model of how people play, with their timing and misses')),
      frame && h('a', {href: link(), target: '_blank', rel: 'noopener'}, 'Open in a tab'));
  }
  function draw() {
    if (!W.relay) curtain(h('b', null, 'The preview couldn’t start'), h('p', null, 'No free port was found next to the app’s own. Close other programs, or start the app with another --port.'));
    else if (!navigator.gpu) curtain(h('b', null, 'This browser can’t show the preview'), h('p', null, isSecureContext ? 'It needs WebGPU. Open the app in a current Chrome or Edge, or turn on graphics acceleration in the browser’s settings.' : 'Browsers only allow it on the computer the app runs on, at http://127.0.0.1.'));
    else if (!played || W.state === 'ready') {
      const to = link();
      if (!go) curtain(h('button', {class: 'playbig', 'aria-label': played ? 'Play the replay' : 'Play the map', onclick: () => { go = 'play'; draw(); }}, icon(I.play, 30)), h('p', null, played ? 'The replay is ready' : 'Every note cut at its best'));
      else if (shown !== to) { shown = to; loaded = false; frame = h('iframe', {src: `${to}&autoplay=${go === 'play'}`, title: 'Map preview', allow: 'autoplay; fullscreen'}); fill(screen, frame); onstate?.(); }
    } else if (W.state === 'failed') curtain(h('b', null, 'The replay didn’t work'), h('p', null, W.error), h('button', {onclick: () => run(true)}, 'Try again'));
    else curtain(h('b', null, 'Playing the map'), h('p', null, W.part ? `${Math.round(W.part * 100)}% done` : 'A model of how people play makes a replay of it once.'), h('div', {class: 'bar'}, h('i', {style: {width: (W.part || 0) * 100 + '%'}})));
    under();
  }
  async function run(again) {
    const me = ++turn, url = `library/${encodeURIComponent(name)}/watch/${level}`;
    try {
      let w = await (again ? api(url, {}) : api(url));
      if (me !== turn) return;
      if (played && w.state === 'none') w = await api(url, {});
      while (me === turn) {
        W = w; draw();
        if (!played || W.state !== 'playing') return;
        await wait(700); if (me !== turn || !box.isConnected) return;
        w = await api(url);
      }
    } catch (e) { if (me === turn) curtain(h('b', null, 'The preview didn’t work'), h('p', null, e.message)); }
  }
  let next = null;
  const heard = e => {
    if (!frame || e.source !== frame.contentWindow || !/^replayx:/.test(e.data?.type || '')) return;
    if (e.data.type !== 'replayx:state') return;
    const was = loaded; loaded = e.data.status === 'ready';
    if (loaded && next != null) { say({type: 'replayx:transport', transport: {time: next}}); next = null; }
    if (was !== loaded) { onstate?.(); if (loaded) reached(); }
  };
  // the shapes of the notes come from BeatLeader the first time, and without them the map would look empty
  async function reached() {
    const me = turn, w = await api(`library/${encodeURIComponent(name)}/watch/${level}`).catch(() => null);
    if (me === turn && w?.cut_off) { curtain(h('b', null, 'BeatLeader can’t be reached'), h('p', null, 'The preview gets its notes and stages from there the first time, and keeps them. Connect to the internet and try again.'), h('button', {onclick: () => run()}, 'Try again')); under(); }
  }
  addEventListener('message', heard);
  return {
    box,
    show(n, l) { if (n === name && l === level) return; name = n; level = l; next = go = null; played = store.get('played', false); run(); },
    seek(t) { if (!this.ready) return; if (!frame) { go = 'still'; next = t; draw(); } else if (loaded) say({type: 'replayx:transport', transport: {time: t}}); else next = t; box.scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'nearest'}); },
    close() { turn++; frame = go = null; W = {state: 'none'}; removeEventListener('message', heard); screen.replaceChildren(); },
    get ready() { return !!(W.relay && navigator.gpu && (!played || W.state === 'ready')); },
  };
}
