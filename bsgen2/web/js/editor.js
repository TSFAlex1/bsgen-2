import {h, agree, toast, oops} from './lib.js';

// BeatLeader's map editor over the whole window. "Save" takes the map out of it and puts it back in the library, where "Undo" brings the old one back.
export default function edit(name, title, url, changed) {
  if (!url) { toast(navigator.gpu ? 'The editor isn’t ready yet. Try again in a moment.' : 'The editor needs WebGPU. Open the app in a current Chrome or Edge.', true); return; }
  let now = {}, done = false, saving = null, lost = false; // lost: the editor thinks it saved, but the library didn't take it
  const said = h('span', {role: 'status'}, 'Opening the map'), save = h('button', {class: 'primary', disabled: true, onclick: () => { keep(); }}, 'Save'), frame = h('iframe', {src: url, title: 'Map editor', allow: 'autoplay; fullscreen; clipboard-read; clipboard-write'});
  const box = h('dialog', {class: 'editor', oncancel: e => { e.preventDefault(); leave(); }, onclose: () => { removeEventListener('message', heard); box.remove(); if (done) changed(); }},
    h('header', null, h('b', null, title), said, save, h('button', {onclick: () => leave()}, 'Close')), frame);
  const dirty = () => now.unsaved || lost;
  function show() { save.disabled = !now.open || !!saving || !dirty(); said.textContent = saving ? 'Saving' : !now.open ? 'Opening the map' : dirty() ? 'Not saved yet' : done ? 'Saved' : 'Nothing changed yet'; }
  function keep() {
    if (saving) return saving.promise;
    let end; const promise = new Promise(r => { end = r; }), late = setTimeout(() => { lost = true; end(false); saving = null; show(); toast('The editor didn’t answer. Try again.', true); }, 60000);
    saving = {promise, end: ok => { clearTimeout(late); saving = null; end(ok); show(); }}; show();
    frame.contentWindow.postMessage({type: 'bsgen:save'}, new URL(url).origin); return promise;
  }
  async function leave() { if (!saving && (!dirty() || await agree('Close without saving? Your changes since the last save would be lost.'))) box.close(); }
  async function heard(e) {
    if (e.source !== frame.contentWindow) return;
    if (e.data?.type === 'bsgen:editor') { now = e.data; show(); }
    if (e.data?.type !== 'bsgen:map') return;
    try {
      const r = await fetch(`api/library/${encodeURIComponent(name)}/edited`, {method: 'POST', body: e.data.zip, headers: {'Content-Type': 'application/zip'}});
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'The map couldn’t be saved.');
      lost = false; done = true; toast('Saved. Undo on the map’s page brings the old one back.'); saving?.end(true); show();
    } catch (x) { lost = true; oops(x); saving?.end(false); show(); }
  }
  addEventListener('message', heard); document.body.append(box); box.showModal();
}
