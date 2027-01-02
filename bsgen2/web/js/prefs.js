import {h, api, oops, toast, store, prefs} from './lib.js';

// Settings of the app. `on: 'app'` ones are kept by the server because it acts on them, the others by this browser.
const seg = (...o) => o.map(([value, label]) => ({value, label}));
export const GROUPS = [
  {id: 'simple', title: 'Simple mode', items: [
    {key: 'simple', label: 'Simple mode', help: 'Not recommended: you have less control over the map and training. The studio only asks for a song and how hard it should be, and the Train page has one button. Your own settings are kept for when you turn it off.', type: 'switch', default: false}]},
  {id: 'look', title: 'Look', items: [
    {key: 'theme', label: 'Background', help: 'Black saves power on OLED screens.', type: 'seg', default: 'dark', options: seg(['dark', 'Dark'], ['black', 'Black'], ['slate', 'Slate'], ['night', 'Night blue'])},
    {key: 'accent', label: 'Main color', help: 'Buttons, switches and progress bars.', type: 'swatch', default: '', options: seg(['', 'White'], ['#f0607a', 'Red'], ['#5b9dff', 'Blue'], ['#b184f5', 'Violet'], ['#3fb6a6', 'Teal'], ['#e8b04a', 'Amber'], ['#7cc46a', 'Green'])},
    {key: 'left', label: 'Left hand', help: 'Its color in charts and maps’ reports. The preview keeps the game’s colors.', type: 'color', default: '#f0405f'},
    {key: 'right', label: 'Right hand', help: 'Its color in charts and maps’ reports.', type: 'color', default: '#3d8bff'},
    {key: 'zoom', label: 'Size of everything', help: 'Text, buttons and charts together.', type: 'seg', default: 1, options: seg([.9, '90%'], [1, '100%'], [1.1, '110%'], [1.25, '125%'])},
    {key: 'wide', label: 'Page width', help: 'How much of a wide screen the pages use.', type: 'seg', default: 'normal', options: seg(['narrow', 'Narrow'], ['normal', 'Normal'], ['full', 'Full'])},
    {key: 'tight', label: 'Compact', help: 'Less space between things, so more fits on the screen.', type: 'switch', default: false},
    {key: 'still', label: 'No animations', help: 'Also off by itself when your system asks for less motion.', type: 'switch', default: false},
    {key: 'clock', label: 'Clock', help: 'For the times something will be done.', type: 'seg', default: 'auto', options: seg(['auto', 'As the system'], ['24', '24 hours'], ['12', 'am and pm'])},
    {key: 'card', label: 'Graphics card in the top bar', help: 'Its name and how full its memory is.', type: 'switch', default: true}]},
  {id: 'done', title: 'When something finishes', items: [
    {key: 'sound', label: 'Play a sound', help: 'When a map, or training, is done. A lower one when it failed.', type: 'seg', default: '', options: seg(['', 'None'], ['chime', 'Chime'], ['saber', 'Two hits'], ['soft', 'Soft'])},
    {key: 'volume', label: 'How loud', help: 'Let go to hear it.', type: 'range', min: 5, max: 100, step: 5, unit: '%', default: 50},
    {key: 'notify', label: 'Show a notification', help: 'From your browser, when this tab is in the background. It asks you to allow it first.', type: 'switch', default: false},
    {key: 'title', label: 'Progress in the tab’s name', help: 'So you see how far a map is from another tab.', type: 'switch', default: true},
    {key: 'openmap', label: 'Open the report', help: 'Goes to a finished map by itself if you’re still in the studio.', type: 'switch', default: false},
    {key: 'awake', label: 'Keep the screen on', help: 'While a map is made or a model trains, as long as this tab is in front. On Windows the computer never sleeps during training either way.', type: 'switch', default: false},
    {key: 'toast', label: 'Messages stay for', help: 'The short messages at the bottom. Errors stay twice as long.', type: 'range', min: 2, max: 12, step: .5, unit: ' s', default: 3.5}]},
  {id: 'around', title: 'Getting around', items: [
    {key: 'home', label: 'Page to start with', help: 'When you open the app without a page in the address.', type: 'select', default: 'studio', options: seg(['studio', 'Studio'], ['library', 'Library'], ['replays', 'Replays'], ['models', 'Models'], ['train', 'Train'], ['last', 'The one I had open'])},
    {key: 'keys', label: 'Keyboard shortcuts', help: '1 to 8 open the pages, / goes to the search field.', type: 'switch', default: true},
    {key: 'sort', label: 'Library order', help: 'How your maps are sorted when you open the library.', type: 'seg', default: 'made', options: seg(['made', 'Newest'], ['stars', 'Hardest'], ['title', 'Title'])},
    {key: 'played', old: true, label: 'Previews start with', help: 'Every note cut perfectly, or the bot’s replay. With the bot, opening a map makes its replay if there is none.', type: 'seg', default: false, options: seg([false, 'Perfect'], [true, 'AI bot'])},
    {key: 'viewer', label: 'Viewer', help: 'What shows maps and replays in the app. BeatLeader’s needs a current Chrome or Edge. ChroViewer also runs in browsers without WebGPU. You can switch under every preview too.', type: 'seg', default: 'beatleader', options: seg(['beatleader', 'BeatLeader'], ['chro', 'ChroViewer'])},
    {key: 'site', old: true, label: 'Rules shown first', help: 'On the report of a map that wasn’t made for one of the two sites.', type: 'seg', default: 'beatleader', options: seg(['beatleader', 'BeatLeader'], ['scoresaber', 'ScoreSaber'])}]},
  {id: 'maps', title: 'Maps', items: [
    {key: 'game_folder', on: 'app', label: 'Beat Saber’s folder', help: 'The game’s folder, or CustomLevels inside it. For Quest, use the zip.', type: 'folder', default: ''},
    {key: 'game_copy', on: 'app', label: 'Put finished maps into the game', help: 'Every new map is unpacked there as well. Maps that are already there are never written over.', type: 'switch', default: false},
    {key: 'credit', on: 'app', label: 'Your name on maps', help: 'Shown as the mapper with “+ bsgen 2 (AI-generated)” after it, so nobody is misled.', type: 'text', placeholder: 'Only bsgen 2', default: ''},
    {key: 'bl_id', on: 'app', label: 'BeatLeader profile on replays', help: 'Whose name BeatLeader’s own site shows when you open a downloaded .bsor there. In this app it’s always BSGen bot. The number in your profile’s address.', type: 'text', default: '76561199847092427'},
    {key: 'sites', on: 'app', label: 'Look up ranked maps', help: 'Replay statistics ask BeatLeader and ScoreSaber if the map is ranked. Without it there are no pp.', type: 'switch', default: true}]},
  {id: 'machine', title: 'This computer', items: [
    {key: 'threads', on: 'app', label: 'Processor threads', help: 'For the work the graphics card doesn’t do. Fewer leave more for other programs, and take longer. Used from the next map or training step on.', type: 'range', min: 0, max: 16, step: 1, zero: 'Auto', default: 0},
    {key: 'polite', on: 'app', label: 'Training gives way', help: 'Other programs get the processor first. It doesn’t change how the graphics card is shared.', type: 'switch', default: false},
    {key: 'open_browser', on: 'app', label: 'Open the browser at the start', help: 'When you start the app.', type: 'switch', default: true},
    {key: 'port', on: 'app', label: 'Port', help: 'The number in the app’s address. Used from the next start on. --port still goes first.', type: 'number', min: 1024, max: 65000, default: 7860},
    {key: 'uploads_days', on: 'app', label: 'Delete added songs', help: 'Only the app’s own copies of songs you added, never your files or your maps. Happens when the app starts.', type: 'seg', default: 0, options: seg([0, 'Never'], [7, 'After a week'], [30, 'A month'], [90, '3 months'])}]},
];
export const DEFS = Object.fromEntries(GROUPS.flatMap(g => g.items).map(d => [d.key, d]));
const mine = Object.values(DEFS).filter(d => d.on !== 'app');

const fits = (d, v) => d.options ? d.options.some(o => o.value === v) : d.type === 'color' ? /^#[0-9a-f]{6}$/i.test(v) : typeof v === typeof d.default && (d.type !== 'range' || v >= d.min && v <= d.max);
export function read() {
  const have = store.get('prefs', {});
  for (const d of mine) { const v = d.old ? store.get(d.key, d.default) : have[d.key]; prefs[d.key] = fits(d, v) ? v : d.default; }
}
export function set(key, v) {
  const d = DEFS[key]; prefs[key] = v == null || !fits(d, v) ? d.default : v;
  if (d.old) store.set(key, prefs[key]);
  else store.set('prefs', Object.fromEntries(mine.filter(x => !x.old && prefs[x.key] !== x.default).map(x => [x.key, prefs[x.key]])));
  apply();
}
export function apply() {
  const r = document.documentElement, put = (k, v) => v ? r.style.setProperty(k, v) : r.style.removeProperty(k);
  Object.assign(r.dataset, {theme: prefs.theme, wide: prefs.wide, tight: prefs.tight ? 1 : 0, still: prefs.still ? 1 : 0, card: prefs.card ? 1 : 0, simple: prefs.simple ? 1 : 0});
  put('--accent', prefs.accent); put('--accent-over', prefs.accent && `color-mix(in srgb,${prefs.accent} 82%,#fff)`);
  put('--red', prefs.left !== DEFS.left.default && prefs.left); put('--blue', prefs.right !== DEFS.right.default && prefs.right); put('--zoom', prefs.zoom !== 1 && String(prefs.zoom));
}
read(); apply();

// told when a map or training is done
let ctx;
const NOTES = {chime: [[659, 0], [880, .13], [1319, .26]], saber: [[180, 0], [240, .16]], soft: [[523, 0]]};
export function play(ok = true, kind = prefs.sound) {
  if (!kind) return;
  ctx ||= new AudioContext(); ctx.resume();
  for (const [f, at] of NOTES[kind]) {
    const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + at + .02;
    o.type = kind === 'saber' ? 'sawtooth' : 'sine'; o.frequency.setValueAtTime(ok ? f : f / 2, t); if (kind === 'saber') o.frequency.exponentialRampToValueAtTime(f / 3, t + .14);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(prefs.volume / 100 * .5, t + .012); g.gain.exponentialRampToValueAtTime(.0001, t + (kind === 'soft' ? 1.4 : kind === 'saber' ? .16 : .55));
    o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 1.5);
  }
}
export function finished(title, text, ok, to) {
  play(ok);
  if (prefs.notify && document.hidden && window.Notification?.permission === 'granted') { const n = new Notification(title, {body: text, icon: 'icon.svg'}); n.onclick = () => { focus(); location.hash = to; n.close(); }; }
}
export async function mayNotify() {
  if (!window.Notification) throw new Error('This browser can’t show notifications here. Open the app at 127.0.0.1.');
  if (await Notification.requestPermission() !== 'granted') throw new Error('The browser didn’t allow it. Allow notifications for this page in its settings, then turn this on again.');
}
let lock = null, wanted = false, asking = false;
export async function awake(busy = wanted) {
  wanted = busy; const want = busy && prefs.awake && !document.hidden;
  if (!want) { lock?.release(); lock = null; return; }
  if (lock || asking) return;
  asking = true; try { lock = await navigator.wakeLock?.request('screen'); lock?.addEventListener('release', () => { lock = null; }); } catch {} finally { asking = false; }
}
document.addEventListener('visibilitychange', () => awake());

// on the pages simple mode changes
export const simpleBar = less => prefs.simple && h('div', {class: 'simplebar'}, h('p', null, h('b', null, 'Simple mode is on. '), less), h('button', {class: 'quiet', onclick: () => { set('simple', false); dispatchEvent(new Event('hashchange')); }}, 'Turn it off'));

// unpacks a map into the game's folder
export const toGame = (name, app) => h('button', {class: 'quiet athome', title: 'Unpacks it into Beat Saber’s CustomLevels', onclick: async e => {
  const b = e.currentTarget; b.disabled = true;
  try {
    if (!(await api('options')).options.game_folder) { toast('Choose the game’s folder first, then come back.'); app.go('more/settings/maps'); return; }
    const r = await api(`library/${encodeURIComponent(name)}/game`, {}); toast(r.new ? 'It’s in the game now. Refresh the song list there.' : 'It’s already in the game.');
  } catch (x) { oops(x); } finally { b.disabled = false; } }}, 'Add to Beat Saber');
