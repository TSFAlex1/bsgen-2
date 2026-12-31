// The map in the video, as a zip for BeatLeader's replayer. The song isn't ours to publish, so it isn't in this repository:
// it comes from a map on BeatSaver (4c34d, the same recording) when somebody opens the replay.
import {readFile} from 'node:fs/promises';

const SONG = 'https://r2cdn.beatsaver.com/7bc15d627ceb2d357e26ecff1b336a1b6ed0a1b2.zip';
const NAME = new TextEncoder().encode('song.egg');

// where the list of files starts, how many there are, and what each one says about itself
function list(zip) {
  const v = new DataView(zip.buffer, zip.byteOffset, zip.byteLength);
  let end = zip.length - 22;
  while (end >= 0 && v.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error('not a zip');
  const start = v.getUint32(end + 16, true), size = v.getUint32(end + 12, true), files = [];
  for (let at = start, n = v.getUint16(end + 10, true); n--;) {
    const name = v.getUint16(at + 28, true), local = v.getUint32(at + 42, true), packed = v.getUint32(at + 20, true);
    const from = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
    files.push({name: new TextDecoder().decode(zip.subarray(at + 46, at + 46 + name)), method: v.getUint16(at + 10, true), crc: v.getUint32(at + 16, true), full: v.getUint32(at + 24, true), data: zip.subarray(from, from + packed)});
    at += 46 + name + v.getUint16(at + 30, true) + v.getUint16(at + 32, true);
  }
  return {start, size, files};
}

// the map's zip with the song added as one more file; the song stays packed the way it came
export function join(map, song) {
  const m = list(map), s = list(song).files.find(f => /\.(egg|ogg)$/i.test(f.name));
  if (!s) throw new Error('no song in the zip');
  const fields = (v, at) => { v.setUint16(at, 20, true); v.setUint16(at + 4, s.method, true); v.setUint16(at + 8, 0x21, true); v.setUint32(at + 10, s.crc, true); v.setUint32(at + 14, s.data.length, true); v.setUint32(at + 18, s.full, true); v.setUint16(at + 22, NAME.length, true); };
  const local = new Uint8Array(30 + NAME.length), l = new DataView(local.buffer);
  l.setUint32(0, 0x04034b50, true); fields(l, 4); local.set(NAME, 30);
  const entry = new Uint8Array(46 + NAME.length), e = new DataView(entry.buffer);
  e.setUint32(0, 0x02014b50, true); e.setUint16(4, 20, true); fields(e, 6); e.setUint32(42, m.start, true); entry.set(NAME, 46);
  const tail = new Uint8Array(22), t = new DataView(tail.buffer), count = m.files.length + 1;
  t.setUint32(0, 0x06054b50, true); t.setUint16(8, count, true); t.setUint16(10, count, true);
  t.setUint32(12, m.size + entry.length, true); t.setUint32(16, m.start + local.length + s.data.length, true);
  return [map.subarray(0, m.start), local, s.data, map.subarray(m.start, m.start + m.size), entry, tail];
}

export async function GET() {
  try {
    const [map, answer] = await Promise.all([readFile(new URL('../replay/map.zip', import.meta.url)), fetch(SONG, {signal: AbortSignal.timeout(20000)})]);
    if (!answer.ok) throw new Error(`BeatSaver answered ${answer.status}`);
    const parts = join(new Uint8Array(map), new Uint8Array(await answer.arrayBuffer())), STEP = 1 << 18;
    let part = 0, at = 0;
    // sent in pieces, because Vercel only allows an answer this big as a stream
    const body = new ReadableStream({pull(c) {
      if (part === parts.length) return c.close();
      c.enqueue(parts[part].slice(at, at + STEP)); at += STEP;
      if (at >= parts[part].length) { part++; at = 0; }
    }});
    return new Response(body, {headers: {'Content-Type': 'application/zip', 'Cache-Control': 'public, max-age=86400, s-maxage=2592000'}});
  } catch (e) {
    console.error(e);
    return new Response('The song could not be fetched from BeatSaver. Try again later.', {status: 502, headers: {'Cache-Control': 'no-store'}});
  }
}
