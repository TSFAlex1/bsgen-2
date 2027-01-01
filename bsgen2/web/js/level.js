import {fill, h, api, oops, star, toast} from './lib.js';

// The stars that suit a player, from their ranked scores on BeatLeader.
const NAMES = {comfortable: ['Comfortable', 'You score well there'], challenging: ['Challenging', 'Where your best plays are'], practice: ['Practice', 'A little over what you finish now']};
export default function level(take) {
  const box = h('details', {class: 'mylevel'}), body = h('div'); let now = null, asked = false;
  const who = h('input', {type: 'text', id: 'level-id', spellcheck: false, placeholder: 'beatleader.com/u/…', 'aria-label': 'Your BeatLeader profile', onkeydown: e => { if (e.key === 'Enter') ask(who.value); }});
  async function ask(player) {
    fill(body, h('p', {class: 'dim'}, 'Reading the scores…'));
    try { now = (await api('level' + (player ? '?' + new URLSearchParams({player}) : ''))).player; } catch (e) { oops(e); now = null; }
    draw();
  }
  const form = text => h('div', {class: 'row'}, who, h('button', {class: 'quiet', onclick: () => ask(who.value)}, text));
  function draw() {
    if (!now) return fill(body, h('p', {class: 'dim'}, 'Paste the address of your BeatLeader profile. Its ranked scores say which stars suit you.'), form('Look'));
    const L = now.levels;
    fill(body, h('p', null, h('b', null, now.name), h('span', {class: 'dim'}, ` ${now.rank ? `#${now.rank.toLocaleString('en')}, ` : ''}${now.plays} ranked plays read${now.hardest ? `, hardest ${now.hardest.toFixed(1)}★` : ''}`)),
      L ? h('div', {class: 'plans hows'}, Object.entries(L).map(([k, v]) => h('button', {title: 'Use these stars', onclick: () => { take([[k === 'comfortable' ? 'Hard' : k === 'challenging' ? 'Expert' : 'ExpertPlus', v.stars]]); toast(`One difficulty at ${v.stars}★`); }}, h('b', null, NAMES[k][0], ' ', star(v.stars)), h('small', null, `${NAMES[k][1]}, about ${(v.acc * 100).toFixed(0)}% now`))),
        h('button', {onclick: () => { take([['Hard', L.comfortable.stars], ['Expert', L.challenging.stars], ['ExpertPlus', L.practice.stars]]); toast('Three difficulties at your level'); }}, h('b', null, 'All three'), h('small', null, 'As Hard, Expert and Expert+'))) : h('p', {class: 'dim'}, 'There are too few ranked scores to tell. Eight are needed.'),
      h('div', {class: 'row'}, h('button', {class: 'quiet', onclick: () => { now = null; draw(); who.focus(); }}, 'Another player')));
  }
  box.append(h('summary', null, 'Maps at your level'), body); box.ontoggle = () => { if (box.open && !asked) { asked = true; ask(''); } }; return box;
}
