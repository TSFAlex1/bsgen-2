import {fill, $, h, api, oops, agree, toast, bytes, count, fix, store, prefs, icon, I} from './lib.js';
import qr from './qr.js';
import {GROUPS, DEFS, read, set, play, mayNotify, awake} from './prefs.js';

export const WIKI = 'https://wiki.bsgen2.beatvault.co.uk/';
const TABS = {howto: ['How to use', 'From a song to a map in your game, step by step.'], settings: ['Settings', 'For the whole app. Settings for a map are in the studio, and those for training on the Train page.'], about: ['About', 'What this is, how it works and what it sends where.']};
export default async function more(root, app, [tab, at]) {
  tab = TABS[tab] ? tab : 'settings';
  root.append(h('header', {class: 'pagehead'}, h('div', {class: 'grow'}, h('h1', null, TABS[tab][0]), h('p', null, TABS[tab][1])),
    h('nav', {class: 'seg links', 'aria-label': 'More'}, Object.entries(TABS).map(([k, [t]]) => h('a', {href: '#more/' + k, 'aria-current': k === tab ? 'page' : null}, t)), h('a', {href: WIKI, target: '_blank', rel: 'noopener'}, 'Wiki ↗'))));
  await ({howto, about, settings})[tab](root, app, at);
}

// settings
async function settings(root, app, at) {
  const [O, S] = await Promise.all([api('options'), api('system?sizes=0')]);
  let have = O.options; read(); // the preview and the report change two of them
  const value = d => d.on === 'app' ? have[d.key] : prefs[d.key], panels = h('div', {class: 'stack'}), rows = {};
  DEFS.threads.max = O.cpu;
  async function put(d, v) {
    if (d.key === 'notify' && v) await mayNotify();
    if (d.on === 'app') have = (await api('options', {[d.key]: v ?? d.default})).options; else set(d.key, v);
    if (d.key === 'awake') awake();
    if (d.key === 'sound') play();
    if (d.key === 'game_folder' && !have.game_folder && have.game_copy) { have = (await api('options', {game_copy: false})).options; }
  }
  const redraw = d => { const old = rows[d.key], n = control(d); old.replaceWith(n); return n; };
  function control(d) {
    const id = 'app-' + d.key, v = value(d), row = h('div', {class: 'set is-' + d.type + (['game_folder', 'game_copy', 'open_browser', 'port'].includes(d.key) ? ' athome' : ''), 'data-find': `${d.label} ${d.help}`.toLowerCase()});
    const again = focus => { const n = redraw(d); if (focus) $('input:checked,input,select', n)?.focus(); };
    const save = async x => { try { await put(d, x); row.classList.toggle('changed', value(d) !== d.default); if (d.key === 'game_folder') { again(); redraw(DEFS.game_copy); } return true; } catch (e) { oops(e); again(true); } };
    const reset = h('button', {class: 'reset', title: 'Back to the default', 'aria-label': `Reset ${d.label}`, onclick: async () => { if (await save(d.default)) again(true); }}, icon(I.redo, 14));
    let body;
    if (d.type === 'seg' || d.type === 'swatch') body = h('div', {class: d.type === 'seg' ? 'seg' : 'swatches', role: 'radiogroup', 'aria-label': d.label}, d.options.map(o => h('label', d.type === 'swatch' ? {title: o.label} : null, h('input', {type: 'radio', name: id, checked: v === o.value, 'aria-label': o.label, onchange: () => save(o.value)}), d.type === 'swatch' ? h('span', {style: {background: o.value || 'var(--ink)'}}) : h('span', null, o.label))));
    else if (d.type === 'switch') body = h('label', {class: 'switch'}, h('input', {type: 'checkbox', id, checked: v, onchange: e => save(e.target.checked)}), h('i'));
    else if (d.type === 'select') body = h('select', {id, onchange: e => save(e.target.value)}, d.options.map(o => h('option', {value: o.value, selected: o.value === v}, o.label)));
    else if (d.type === 'color') body = h('input', {type: 'color', id, value: v, onchange: e => save(e.target.value)});
    else if (d.type === 'range') {
      const out = h('output', {for: id}), r = h('input', {type: 'range', id, min: d.min, max: d.max, step: d.step, value: v, onchange: async e => { await save(+e.target.value); if (d.key === 'volume') play(true, prefs.sound || 'chime'); }});
      const show = () => { out.textContent = d.zero && +r.value === 0 ? d.zero : r.value + (d.unit || ''); r.style.setProperty('--p', (r.value - d.min) / (d.max - d.min) * 100 + '%'); }; r.oninput = show; show(); body = [r, out];
    } else if (d.type === 'folder') {
      const field = h('input', {type: 'text', id, value: v, placeholder: 'Not set', spellcheck: false, onchange: e => save(e.target.value.trim())}), found = h('div', {class: 'found'});
      body = [field, h('div', {class: 'row'}, h('button', {class: 'quiet', onclick: async () => { try { const g = await api('options/game'); g.length === 1 ? await save(g[0]) && toast('Found Beat Saber') : fill(found, g.length ? g.map(p => h('button', {class: 'quiet', onclick: () => save(p)}, p)) : h('p', {class: 'dim'}, 'It wasn’t found where Steam and Meta put it. Paste the folder above.')); } catch (e) { oops(e); } }}, 'Find it'), v && h('button', {class: 'quiet', onclick: () => open('game')}, 'Open')), found];
    } else body = h('input', {type: d.type, id, value: v, min: d.min, max: d.max, placeholder: d.placeholder || '', maxLength: d.type === 'text' ? 60 : null, onchange: e => save(d.type === 'number' ? e.target.value === '' ? d.default : Math.round(+e.target.value) : e.target.value.trim())});
    row.append(h('div', {class: 'what'}, h('div', null, h('label', {for: ['seg', 'swatch'].includes(d.type) ? null : id}, d.label), reset), h('p', null, d.help)), h('div', {class: 'how'}, body));
    row.classList.toggle('changed', v !== d.default);
    return rows[d.key] = row;
  }
  const open = what => api('options/show/' + what, {}).catch(oops);
  const doing = (label, help, ...how) => h('div', {class: 'set', 'data-find': `${label} ${help}`.toLowerCase()}, h('div', {class: 'what'}, h('div', null, h('label', null, label)), h('p', null, help)), h('div', {class: 'how'}, how));
  const btn = (label, go, bad) => h('button', {class: 'quiet' + (bad ? ' danger' : ''), onclick: async () => { try { await go(); } catch (e) { oops(e); } }}, label);
  const sizes = api('system').catch(() => ({})), size = what => { const o = h('output', {class: 'waiting'}, '…'); sizes.then(s => { o.textContent = bytes(s[what]); }); return o; };
  const place = (label, help, what) => doing(label, help, size(what), h('span', {class: 'athome'}, btn('Open folder', () => api('options/show/' + what, {}))));
  const reload = said => { store.set('said', said); location.reload(); };

  // everything one can set, as one file
  const STUDIO = ['settings', 'levels', 'preset'], ALL = ['prefs', 'played', 'site', ...STUDIO, 'train'];
  const bring = h('input', {type: 'file', accept: '.json', class: 'sr', id: 'bring', onchange: async e => {
    const f = e.target.files[0]; e.target.value = ''; if (!f) return;
    try {
      let d; try { d = JSON.parse(await f.text()); } catch {}
      if (d?.kind !== 'bsgen2 settings' || typeof d.browser !== 'object') throw new Error('That isn’t a settings file from this app.');
      const {game_folder, game_copy, phone, ...rest} = d.app || {}; // the folder belongs to the other computer
      await api('options', rest); for (const k of ALL) if (d.browser?.[k] != null) store.set(k, d.browser[k]);
      reload('Settings loaded');
    } catch (x) { oops(x); } }});
  const save = () => { const d = {kind: 'bsgen2 settings', app: have, browser: Object.fromEntries(ALL.map(k => [k, store.get(k, null)]).filter(x => x[1] != null))}, a = h('a', {href: URL.createObjectURL(new Blob([JSON.stringify(d, null, 1)], {type: 'application/json'})), download: 'bsgen2-settings.json'}); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
  const forget = (keys, ask, said) => async () => { if (!await agree(ask)) return; if (keys.includes('prefs')) await api('options', O.defaults); keys.forEach(k => localStorage.removeItem('bsgen2.' + k)); reload(said); };

  // letting other devices in
  function phone() {
    const box = h('div', {class: 'phonebox', 'data-find': 'phone quest tablet wifi wi-fi network code device other devices'}); let timer = null, last = '';
    const ask = body => api('phone', body).then(draw).catch(oops);
    function draw(d) {
      const now = JSON.stringify(d); if (now === last) return; last = now;
      const url = d.urls[0], full = url && d.code ? `${url}#${d.code}` : url;
      fill(box, h('div', {class: 'set is-switch'}, h('div', {class: 'what'}, h('div', null, h('label', {for: 'phone-on'}, 'Let other devices in')), h('p', null, 'Off by default. They see the maps in your library and can have maps made, nothing else: no settings, no training, no deleting. Each one needs the code once.')),
          h('div', {class: 'how'}, h('label', {class: 'switch'}, h('input', {type: 'checkbox', id: 'phone-on', checked: d.on, onchange: e => ask({on: e.target.checked})}), h('i')))),
        d.error && h('p', {class: 'note bad'}, d.error),
        d.on && !url && h('p', {class: 'note bad'}, 'This computer has no address in a network. Connect it to your Wi-Fi or router.'),
        d.on && url && h('div', {class: 'pairing'}, qr(full), h('div', null, h('p', null, 'Scan this with the phone’s camera. In the Quest’s browser, type the address and then the code.'), h('b', {class: 'url'}, url), h('b', {class: 'code', 'aria-label': 'Code'}, d.code ? d.code.replace(/(...)(...)/, '$1 $2') : 'Too many wrong codes. A new one comes in a minute.'),
          d.urls.length > 1 && h('p', {class: 'dim'}, `If that doesn’t open: ${d.urls.slice(1).join(' or ')}`), h('p', {class: 'dim'}, 'Both have to be in the same network. If Windows asks about its firewall, allow private networks. A code lets one device in, then there is a new one. Only use it in networks you trust: the connection isn’t encrypted.'))),
        d.devices.length > 0 && h('ul', {class: 'devices'}, d.devices.map(x => h('li', null, h('span', null, h('b', null, x.name), h('small', null, `let in ${new Date(x.since * 1000).toLocaleDateString()}, last here ${new Date(x.seen * 1000).toLocaleDateString()}`)), h('button', {class: 'quiet', onclick: () => ask({forget: x.id})}, 'Remove'))), d.devices.length > 1 && h('li', null, h('button', {class: 'quiet', onclick: () => ask({forget: 'all'})}, 'Remove all'))));
    }
    const look = async () => { try { draw(await api('phone')); } catch {} clearTimeout(timer); timer = setTimeout(() => box.isConnected && look(), 3000); };
    look(); return box;
  }
  const uploads = doing('Songs you added', 'Copies the app works with. Maps you made keep their own.', size('uploads'), btn('Delete copies', async () => { if (!await agree('Delete the app’s copies of all songs you added? Your own files and finished maps stay.')) return; const r = await api('options/clear-songs', {}); app.song = null; $('output', uploads).textContent = 'None left'; toast(`Freed ${bytes(r.freed)}`); }, true));
  // a settings file from BeatLeader's viewer, for the viewer in here
  const pick = h('input', {type: 'file', accept: '.json,application/json', class: 'sr', id: 'viewerfile', onchange: async e => {
    const f = e.target.files[0]; e.target.value = ''; if (!f) return; const d = new FormData(); d.append('file', f);
    try { told(await api('viewer-settings', d)); } catch (x) { oops(x); } }});
  const mine = h('span', {class: 'dim'}), back = btn('Use the app’s own', async () => told(await api('viewer-settings', undefined, 'DELETE')));
  const told = r => { mine.textContent = r.name ? r.name : 'The app’s own'; back.hidden = !r.name; };
  const looks = doing('Viewer settings file', 'Colors, camera, volume and everything else of BeatLeader’s viewer, from a file you saved there with “Export” in its settings. Used the next time a map or replay is opened. ChroViewer takes the volume and colors from it.', mine, pick, h('label', {class: 'button quiet athome', for: 'viewerfile'}, 'Load a file'), back);
  api('viewer-settings').then(told).catch(() => told({}));
  const extra = [
    {id: 'disk', title: 'Disk space', note: `${bytes(S.disk_free)} free. Everything is in ${S.home}`, items: [place('Library', 'Your maps, with their replays and reports. Delete them one by one on the Library page.', 'library'), uploads, place('Trained models', 'Delete saved ones on the Models page.', 'runs'), place('Training set', 'Maps, prepared for training. Remove them on the Train page.', 'dataset')]},
    {id: 'backup', title: 'Back up and reset', items: [doing('Save all settings', 'The app’s, the studio’s and the training ones, in one file. Models are exported on the Models page.', btn('Save to a file', save), bring, h('label', {class: 'button quiet', for: 'bring'}, 'Load a file')),
      doing('Reset this page', 'Every setting here back to how it came.', btn('Reset', forget(['prefs', 'played', 'site'], 'Reset all settings on this page?', 'Settings are back to how they came'), true)),
      doing('Reset the studio', 'Difficulties, presets and all settings for maps.', btn('Reset', forget(STUDIO, 'Reset the studio’s difficulties and settings?', 'The studio is back to how it came'), true)),
      doing('Reset the Train page', 'Its options and filters. Models and maps stay.', btn('Reset', forget(['train'], 'Reset the options and filters on the Train page?', 'The Train page is back to how it came'), true))]}];

  const all = [...GROUPS.map(g => ({...g, items: g.items.flatMap(d => d.key === 'viewer' ? [control(d), looks] : [control(d)])})), ...(app.meta.colab ? [] : [{id: 'phone', title: 'Phone and Quest', note: 'Add songs and get maps from another device in your Wi-Fi. This computer does the work.', items: [phone()]}]), ...extra];
  fill(panels, all.map(g => h('section', {class: 'panel sets', id: 'more-' + g.id}, h('header', null, h('h2', null, g.title), g.note && h('p', null, g.note)), g.items)));
  const to = id => { $('#more-' + id, panels)?.scrollIntoView({behavior: 'smooth', block: 'start'}); };
  const none = h('p', {class: 'dim', hidden: true}, 'No setting matches that.');
  const find = h('input', {type: 'search', placeholder: 'Find a setting', 'aria-label': 'Find a setting', oninput: () => { const q = find.value.trim().toLowerCase(); let any = false; for (const p of panels.children) { let n = 0; for (const s of p.querySelectorAll('.set')) n += !(s.hidden = !!q && !s.dataset.find.includes(q)); p.hidden = !n; any ||= n > 0; } none.hidden = any; }});
  root.append(h('div', {class: 'sided'}, h('nav', {class: 'index', 'aria-label': 'Groups of settings'}, find, h('div', null, all.map(g => h('button', {onclick: () => { find.value = ''; find.oninput?.(); find.dispatchEvent(new Event('input')); to(g.id); }}, g.title)))), h('div', {class: 'stack'}, panels, none)));
  if (at) setTimeout(() => to(at), 50);
}

// how to use
function howto(root) {
  const go = (to, t) => h('a', {href: '#' + to}, t);
  const panel = (title, note, ...kids) => h('section', {class: 'panel'}, h('header', null, h('h2', null, title), note && h('p', null, note)), kids);
  const steps = rows => h('ol', {class: 'steps8'}, rows.map(([k, ...v]) => h('li', null, h('div', null, h('b', null, k), h('p', null, v)))));
  const words = rows => h('dl', {class: 'words'}, rows.map(([k, ...v]) => h('div', null, h('dt', null, k), h('dd', null, v))));
  const simple = () => h('label', {class: 'switch'}, h('input', {type: 'checkbox', checked: prefs.simple, onchange: e => { set('simple', e.target.checked); toast(e.target.checked ? 'Simple mode is on' : 'Simple mode is off'); }}), h('i'), h('b', null, 'Simple mode'));
  root.append(h('div', {class: 'trio two'},
    h('div', {class: 'stack'},
      panel('Your first map', null, steps([
        ['Add a song', 'Open the ', go('studio', 'Studio'), ' and drop in an MP3 or another audio file, or paste a YouTube link. The app finds the tempo by itself.'],
        ['Choose the difficulties', 'Turn on the ones you want and press “All auto”, so the stars fit the song. More stars mean harder. If you’re new to the game, start with Easy and Normal.'],
        ['Leave the settings', 'The defaults are a good start. Presets such as Tech or Dance change the style in one click.'],
        ['Press “Make the map”', 'The time left is shown while it works. You can go to other pages, but keep the app open.'],
        ['Watch it first', 'Press Play on the finished map to see it in the browser. This needs a current Chrome or Edge.'],
        ['Play it', 'On a PC, press “Add to Beat Saber” on the map’s page. The first time, it asks for the game’s folder. For Quest, download the zip and add it with the tool you use for custom songs. The game needs mods for custom songs on both.']])),
      panel('Train your own model', 'You don’t have to. The app makes maps without it.', steps([
        ['Check your computer', 'The ', go('system', 'System'), ' page says if your graphics card can be used. Training without an NVIDIA card isn’t practical.'],
        ['Choose how long', 'On the ', go('train', 'Train'), ' page, pick Evening for a first try or Night for a better one.'],
        ['Press “Train everything”', 'It downloads maps by people and trains step by step. Leave the app open and the computer on. You can pause it to play.'],
        ['See if it got better', 'Your model is tested on songs it hasn’t seen, and it’s only used if it did better than the original.']]))),
    h('div', {class: 'stack'},
      panel('If a map isn’t right', null, words([
        ['Too hard or too easy', 'Turn Auto off for that difficulty and move its stars.'],
        ['One part is bad', 'Open its report from the ', go('library', 'Library'), ', drag over that part of the song and press “Rewrite this part”. Undo brings the old one back.'],
        ['Notes miss the beat', 'Type the song’s BPM under Timing in the studio and make it again.'],
        ['A few notes are wrong', 'Press “Edit” on its page to move, add or delete single notes, then “Save”.'],
        ['It’s listed under “Worth a look”', 'Press “Fix weak spots” there. Only those beats are written again.'],
        ['Not your style', 'Pick a mapper you like under “Map like” in the studio, or try another preset.'],
        ['The notes follow the wrong thing', 'Choose the vocals, drums, bass or melody at “Notes follow” under Rhythm, for the whole song or a part of it.'],
        ['The same thing keeps bothering you', 'Change it in the editor each time. The app remembers and does it less. What it learned is on the ', go('models', 'Models'), ' page.'],
        ['You want it ranked', 'Use the BeatLeader or ScoreSaber preset. People still decide, so tell them it’s AI-made.']])),
      panel('More you can do', null, words([
        ['Maps at your level', 'In the studio, under the difficulties. It reads your BeatLeader scores and sets the stars.'],
        ['Practise one thing', '“Practise” in the studio makes a map that trains streams, crossovers, wide jumps or wrist angles, step by step.'],
        ['Mix mappers', 'Under “Map like”, press “Mix in another” and set how much of each.'],
        ['Work overnight', '“Start later, overnight” beside the song: maps wait for a time, training can follow, and the computer sleeps at the end.'],
        ['From your phone', 'Turn it on in ', go('more/settings/phone', 'Settings'), ' and scan the code.'],
        ['Share a map', '“Publish” on its page checks it and gets the zip and the texts for BeatSaver ready. You upload it yourself.']]), h('p', {class: 'under-table'}, 'Everything in detail is in the ', h('a', {href: WIKI, target: '_blank', rel: 'noopener'}, 'wiki'), '.')),
      panel('If something doesn’t work', null, words([
        ['YouTube refuses', 'Open “YouTube login” under the link box, or add the audio file instead.'],
        ['The preview stays empty', 'Open the app in Chrome or Edge at 127.0.0.1, with graphics acceleration on. Or pick ChroViewer under the preview, which needs less.'],
        ['It’s very slow', 'It may be running on the processor. The ', go('system', 'System'), ' page shows why and how to fix it.'],
        ['A word is unclear', 'The ', go('more/about', 'About'), ' page explains the words mappers use.']])),
      panel('Simple mode', 'Not recommended: you have less control over the map and training.', h('p', {class: 'dim'}, 'The studio then only asks for a song and how hard it should be, and the Train page has one button. It’s fine for a first try. Your own settings are kept for when you turn it off.'), simple()))));
}

// about
const STEPS = [['Listening', 'Finds the tempo to three decimals, the beat grid, how loud and busy each part is, and the stars the song suits.'], ['Rhythm', 'The rhythm model hears the whole song and decides when notes come.'], ['Plan', 'A pattern plan says what each part should feel like, from the style you chose.'],
  ['Notes', 'The map model places notes, bombs, walls and arcs, 32 beats at a time. Moves nobody can play are never on offer, and a hand only resets where bombs show it.'], ['Playtest', 'Several drafts are written for each part, and the one that plays best is kept.'], ['Stars', 'A star model rates the result. If it’s far from what you asked for, it’s made again.'],
  ['Repairs', 'Spots that still play badly are written again. Surprise resets and misleading bombs that are left are fixed, and with ranked rules on, everything those rules forbid.'], ['Lights', 'The lighting model writes the show, and the map is packed as a zip.']];
const SENT = [['PyPI and pytorch.org', 'First start', 'Nothing. The Python packages are installed'], ['Hugging Face', 'First start, and the first step of training', 'Nothing. The released models and a list of maps are downloaded'], ['Deezer, Apple Music, MusicBrainz, Cover Art Archive', 'Adding a song or making a map, unless “Find name and cover online” is off in the studio', 'Title and artist'], ['YouTube', 'Making a map from a link', 'The link, with your browser’s login if you chose one'],
  ['BeatLeader', 'The first previews, replay statistics, training the replay model', 'Which difficulty of which map you look at'], ['BeatLeader', 'When you use “Maps at your level”', 'The profile you typed'], ['pytorch.org', 'The first time notes follow one sound', 'Nothing. The model that splits songs is downloaded'], ['ScoreSaber', 'Replay statistics', 'Which difficulty of which map you look at'], ['BeatSaver', 'Adding a map by its key, downloading maps to train on, picking a mapper to map like', 'The keys of those maps, and what you search for'], ['GitHub', 'When you press “Check for updates” or “Update”, and the first time ChroViewer shows a stage', 'Nothing about you. The name of that stage']];
const WORDS = [['Reset', 'Swinging the same way twice, with the saber brought back in between.'], ['Surprise reset', 'A reset nothing announces. Bombs where the saber rests are the usual sign.'], ['Parity', 'Which way a hand is ready to swing next, forehand or backhand.'], ['NJS', 'Note jump speed: how fast notes come at you, in meters a second.'], ['Jump offset', 'How much earlier or later notes appear.'], ['eBPM', 'How fast one hand swings, as the tempo of a steady stream.'], ['Held-back songs', 'Songs a model never learns from, so that it can be tested on them.'],
  ['Draft', 'One try at 32 beats. Several are written and the best is kept.'], ['Critic', 'A model that tells how human a phrase reads.'], ['Stars', 'How hard a difficulty is. BeatLeader’s and ScoreSaber’s numbers differ.'], ['pp', 'Points a score on a ranked map earns on those two sites.'], ['.bsor', 'BeatLeader’s file for one replay.']];
const CREDITS = [['bsgen', 'cata02222', 'AGPL-3.0', 'The engine and the released 1.5 models this is built on', 'https://github.com/cata02222/bsgen'], ['BeatLeader Replayer', 'BeatLeader', 'GPL-3.0', 'The preview and the note editor', 'https://github.com/BeatLeader/BeatLeader-Replayer'], ['ChroViewer', 'Umbranoxio', 'GPL-2.0', 'The other viewer, changed to open maps from here', 'https://github.com/Umbranoxio/ChroViewer'], ['BeatLeader website', 'BeatLeader', 'GPL-3.0', 'The pp formula', 'https://github.com/BeatLeader/beatleader-website'], ['PyTorch', 'PyTorch contributors', 'BSD-3-Clause', 'Runs and trains the models', 'https://github.com/pytorch/pytorch'], ['Hybrid Demucs', 'Meta, packaged by torchaudio', 'MIT', 'Splitting a song into vocals, drums, bass and melody', 'https://github.com/facebookresearch/demucs'], ['librosa', 'librosa contributors', 'ISC', 'Listening to songs', 'https://github.com/librosa/librosa'],
  ['FFmpeg', 'FFmpeg contributors', 'LGPL or GPL', 'Reading and writing audio', 'https://ffmpeg.org'], ['yt-dlp', 'yt-dlp contributors', 'Unlicense', 'Songs from YouTube', 'https://github.com/yt-dlp/yt-dlp'], ['FastAPI', 'Sebastián Ramírez', 'MIT', 'The server behind this page', 'https://github.com/fastapi/fastapi'], ['Barlow', 'Jeremy Tribby', 'OFL-1.1', 'The typeface', 'https://github.com/jpt/barlow']];

async function about(root, app) {
  const [A, S, M] = await Promise.all([api('about'), api('system?sizes=0'), api('models')]), B = A.build, away = (href, t) => h('a', {href, target: '_blank', rel: 'noopener'}, t);
  const panel = (title, note, ...kids) => h('section', {class: 'panel'}, h('header', null, h('h2', null, title), note && h('p', null, note)), kids);
  const table = (heads, rows) => h('div', {class: 'scroll'}, h('table', {class: 'sheet'}, h('thead', null, h('tr', null, heads.map(x => h('th', {scope: 'col'}, x)))), h('tbody', null, rows.map(r => h('tr', null, r.map((c, i) => h(i ? 'td' : 'th', i ? null : {scope: 'row'}, c)))))));
  const words = rows => h('dl', {class: 'words'}, rows.map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v))));
  const tile = (k, v, note) => h('div', null, h('span', null, k), h('b', null, v), note && h('small', null, note));
  const said = h('p', {class: 'dim', role: 'status'}), fresh = h('div', {class: 'fresh'}), check = h('button');
  // check, update, restart: one button after the other
  const stage = (label, busy, go, main) => { check.textContent = label; check.className = main ? 'primary' : ''; check.disabled = false; check.onclick = async () => { check.disabled = true; said.textContent = busy; try { await go(); } catch (e) { said.textContent = e.message; check.disabled = false; } }; };
  const listed = list => fill(fresh, list?.length > 0 && [h('h3', null, 'What’s new'), h('ul', null, list.slice(0, 8).map(x => h('li', null, x))), list.length > 8 && h('p', {class: 'dim'}, `and ${list.length - 8} more`)]);
  const look = () => stage('Check for updates', 'Asking GitHub…', async () => { const r = await api('update-check', {}); said.textContent = r.say; listed(r.news); if (r.state === 'newer') ready(); else check.disabled = false; });
  const ready = () => stage('Update', 'Updating. This can take a minute…', async () => { const r = await api('update', {}); listed(r.news); updated(); }, true);
  const updated = () => { said.textContent = 'Updated. Restart the app to use it. Until then, nothing new can be started.'; stage('Restart', 'Restarting…', async () => { const r = await api('restart', {}); await back(r); }, true); };
  async function back({id, port}) {
    const to = new URL(location.href), same = !!app.meta.colab || String(port) === location.port, t0 = Date.now(); to.port = port;
    for (;;) {
      await new Promise(f => setTimeout(f, 1000)); if (!said.isConnected) return;
      try { if (same) { if ((await (await fetch('api/alive', {cache: 'no-store'})).json()).id === id) continue; } else await fetch(new URL('/api/alive', to), {mode: 'no-cors', cache: 'no-store'});
        store.set('said', 'The app was restarted'); return same ? location.reload() : location.assign(to); } catch {}
      if (Date.now() - t0 > 40000) said.textContent = `Still starting. New packages may be getting installed. ${S.platform === 'win32' ? 'The minimised window in the taskbar' : 'The terminal the app runs in'} shows what it’s doing, and this page opens again by itself.`;
    }
  }
  A.updated ? updated() : look();
  const now = m => m.now === 'base' && m.kind === 'critic' ? 'Off' : m.options.find(o => o.value === m.now)?.label || m.using;
  const facts = [['BSGen', A.version + (B.commit ? ` (${B.commit}, ${B.date})` : '')], ['System', S.platform], ['Python', S.python], ['PyTorch', S.torch], ['Graphics card', S.cuda ? `${S.name}, ${bytes(S.total)}` : S.nvidia ? 'NVIDIA, not usable by PyTorch' : 'None'], ['Processor threads', S.cpu], ['ffmpeg', S.ffmpeg ? 'Found' : 'Missing'], ['Fast rules', S.fast_rules ? 'Yes' : 'No'], ...M.models.map(m => [m.name, now(m)])];
  const copy = h('button', {class: 'quiet', title: 'Versions and hardware, for a bug report. No names or folders.', onclick: () => navigator.clipboard.writeText([...facts, ['Browser', navigator.userAgent]].map(x => x.join(': ')).join('\n')).then(() => toast('Copied'), () => toast('Couldn’t copy', true))}, 'Copy details for a bug report');
  root.append(
    h('section', {class: 'panel hello'}, h('img', {src: 'icon.svg', alt: '', width: 84, height: 87}), h('div', {class: 'grow'}, h('h2', null, 'BSGen 2'), h('p', null, 'Makes Beat Saber maps from any song, on your own computer. An independent fork of bsgen 1.5.3 by cata02222.'),
      h('p', {class: 'dim'}, `Version ${A.version}`, B.commit && ` · ${B.commit} from ${B.date}`, B.branch && ` · ${B.branch}`), h('div', {class: 'row'}, check, copy, h('a', {class: 'button quiet', href: 'https://github.com/TSFAlex1/bsgen-2', target: '_blank', rel: 'noopener'}, 'Source code'), h('a', {class: 'button quiet', href: WIKI, target: '_blank', rel: 'noopener'}, 'Wiki')), said, fresh)),
    h('div', {class: 'tiles'}, tile('Maps in your library', count(A.maps)), tile('Settings for a map', A.settings, `${A.presets} presets`), tile('App settings', Object.keys(DEFS).length), tile('Maps to train on', count(A.learned), A.learned ? 'on this computer' : 'none downloaded yet'), tile('Music in them', `${fix(A.hours, 0)} h`), tile('Pattern rules', A.patterns.length, 'checked in every map')),
    h('div', {class: 'trio two'},
      h('div', {class: 'stack'}, panel('How a map is made', null, h('ol', {class: 'steps8'}, STEPS.map(([k, v]) => h('li', null, h('div', null, h('b', null, k), h('p', null, v)))))),
        panel('This computer', null, h('dl', {class: 'plan'}, facts.slice(1, 8).map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, String(v))))), h('p', {class: 'under-table'}, h('a', {href: '#system'}, 'More on the System page')))),
      h('div', {class: 'stack'},
        panel('What patterns mean', 'Training teaches the map model these. While it writes, surprise resets are blocked, and every map is read again at the end. SS is ScoreSaber’s criteria, BL is BeatLeader’s.', table(['Not allowed', 'Where it says so'], A.patterns.map(p => [p.name, p.ref || 'Neither site; our own rule']))),
        panel('Models in use', null, table(['Model', 'Version', 'What it does'], M.models.map(m => [m.name, now(m), m.does])), h('p', {class: 'under-table'}, h('a', {href: '#models'}, 'Change them on the Models page'))))),
    panel('What goes over the internet', 'Songs, maps, replays and models are never uploaded. There is no account and nothing is counted. As with any website, these see your IP address.', app.meta.colab && h('p', null, 'You’re running it on Google Colab, so the songs you add and the maps you make are on Google’s computer, and in your Google Drive if you chose that.'), table(['Where', 'When', 'What it’s told'], SENT)),
    h('div', {class: 'trio two'}, A.sites.map(s => panel(`Left to ${s.name}’s judges`, 'What no program can check for you before a map is ranked.', h('ul', {class: 'plain'}, s.hand.map(x => h('li', null, x))), h('p', {class: 'under-table'}, away(s.url, `${s.name}’s criteria`))))),
    h('p', {class: 'dim'}, A.note),
    h('div', {class: 'trio two'}, h('div', {class: 'stack'}, panel('Words', null, words(WORDS)),
      panel('Keyboard', prefs.keys ? null : 'Turned off in Settings.', words([['1 to 8', 'Open Studio, Map report, Library, Replays, Models, Train, System and More'], ['/', 'Go to the search field on this page'], ['Tab, Enter', 'Reach and press everything']]))),
      panel('Licence and credit', 'AGPL-3.0-or-later. You may use, change and share it, and must share changes under the same licence.', table(['What', 'Licence', 'Used for'], CREDITS.map(([n, , l, w, u]) => [away(u, n), l, w])), h('p', {class: 'under-table dim'}, 'Not affiliated with Beat Games, BeatLeader, ScoreSaber or BeatSaver. Only publish maps of songs you may share.'))));
}
