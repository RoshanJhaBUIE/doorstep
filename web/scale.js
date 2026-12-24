// A weighing scale on this computer's serial port or USB cable (Chrome and Edge). It sends its weight as text many times a second.
import { keep, toast } from './lib.js';

export const canWeigh = 'serial' in navigator;
let port = null, told = null;

// 'ST,GS,+  1.235kg' or '01235 g' or just '1.235' -> grams. A number without a unit is kg when it has a point.
export function grams(line) {
  const m = line.match(/([-+]?)\s*(\d+(?:\.\d+)?)\s*(kg|g)?(?![a-z\d])/i);
  if (!m || m[1] === '-') return null;
  return Math.round(+m[2] * ((m[3] ? m[3].toLowerCase() === 'kg' : m[2].includes('.')) ? 1000 : 1));
}

async function open(ask) {
  if (port?.readable) return port;
  [port] = await navigator.serial.getPorts();
  if (!port && ask) port = await navigator.serial.requestPort();
  if (!port) return null;
  await port.open({ baudRate: keep.get('baud', 9600) });
  return port;
}

export async function forget() {
  for (const p of await navigator.serial.getPorts()) { await p.close().catch(() => {}); await p.forget?.(); }
  port = null;
}

// The weight once it stands still: the same number three times.
export async function weigh(ask = true) {
  if (told) return null;
  let reader, late;
  try {
    if (!await open(ask)) return null;
    reader = port.readable.getReader();
    const words = new TextDecoder(), seen = [];
    let text = '';
    late = setTimeout(() => { told = 'late'; reader.cancel().catch(() => {}); }, 6000);
    told = 'busy';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      text += words.decode(value, { stream: true });
      const lines = text.split(/[\r\n]+/);
      text = lines.pop().slice(-200);
      for (const n of lines.map(grams)) {
        if (n === null) continue;
        seen.push(n);
        if (n > 0 && seen.slice(-3).length === 3 && seen.slice(-3).every(x => x === n)) return n;
      }
    }
    toast(seen.length ? 'The weight does not stand still. Try again.' : 'The scale sends nothing. Check the cable and the speed under More.', true);
  } catch (e) {
    if (e.name !== 'NotFoundError') toast('The scale could not be read. Pull out the cable, put it back and try again.', true);      // NotFoundError: nothing was picked
  } finally {
    clearTimeout(late);
    told = null;
    try { await reader?.cancel(); reader?.releaseLock(); } catch { port = null; }
  }
  return null;
}
