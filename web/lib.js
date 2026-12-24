// Shared by the customer pages and the shop. All text goes in as text, never as HTML.
import qrcode from './vendor/qrcode.mjs';

export const $ = s => document.querySelector(s);

// Several shops can live under one address, each at its own path, so what a phone keeps is filed under the path.
const HERE = location.pathname.replace(/[^/]*$/, '');
export const keep = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(HERE + k)) ?? d; } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(HERE + k, JSON.stringify(v)); } catch { /* full or private: the page still works */ } },
};
// Opens the page without internet from what this phone saw last.
export const offline = () => navigator.serviceWorker?.register('sw.js').catch(() => {});
export const forgetAll = async () => { for (const k of Object.keys(localStorage)) if (k.startsWith(HERE)) localStorage.removeItem(k); for (const k of await window.caches?.keys() ?? []) if (k.endsWith(HERE)) await caches.delete(k); };

export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter(k => k != null && k !== false));
  return el;
}

export async function api(path, body) {
  let r;
  try {
    r = await fetch('api/' + path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch {
    throw new Error('No connection. Check the internet and try again.');
  }
  const out = await r.json().catch(() => ({ error: 'The shop did not answer. Try again in a minute.' }));
  if (!r.ok) throw Object.assign(new Error(out.error), { status: r.status });
  return out;
}

// The shop's colour, also on the phone's own bar.
export function cloth(colour) {
  document.documentElement.dataset.colour = colour;
  $('meta[name=theme-color]').content = getComputedStyle($('#cloth')).backgroundColor;
}
$('.skip')?.addEventListener('click', e => { e.preventDefault(); $('#main').focus(); });

let gone;
const el = $('#toast');
export const say = { word: text => text };   // the customer page puts its language in here
export function toast(text, bad) {
  const top = $('dialog[open]') ?? document.body;    // an open dialog covers everything outside it
  if (el.parentElement !== top) top.append(el);
  requestAnimationFrame(() => { el.textContent = say.word(text); });      // a reader hears a change, not a move
  el.className = bad ? 'show bad' : 'show';
  clearTimeout(gone);
  gone = setTimeout(() => { el.className = ''; }, bad ? 7000 : 3500);
}

// Runs a button's work once at a time and shows what went wrong.
export async function busy(button, work) {
  if (button?.getAttribute('aria-busy') === 'true') return;
  button?.setAttribute('aria-busy', 'true');
  try {
    return await work();
  } catch (e) {
    toast(e.message, true);
  } finally {
    button?.removeAttribute('aria-busy');
  }
}

export const money = p => (p < 0 ? '−₹' : '₹') + new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: p % 100 ? 2 : 0 }).format(Math.abs(p) / 100);
// Money for a quantity. Loose goods are counted in grams or ml and priced by the kg or litre (per = 1000); half a paisa goes up, as on the server.
export const scale = (price, qty, per = 1) => Math.sign(price * qty) * Math.floor((2 * Math.abs(price * qty) + per) / (2 * per));
export const sum = (list, of) => list.reduce((n, x) => n + of(x), 0);
export const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
export const clock = t => { const [h, m] = t.split(':').map(Number); return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}`; };
export const shown = (d, lang = 'en') => new Intl.DateTimeFormat(lang === 'en' ? 'en-IN' : lang + '-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: typeof d === 'string' ? 'UTC' : undefined }).format(typeof d === 'string' ? new Date(d) : new Date(d * 1000));
export const whatsapp = (phone, text) => `https://wa.me/${phone ? '91' + phone : ''}?text=${encodeURIComponent(text)}`;
export const sms = (phone, text) => `sms:${phone ? '+91' + phone : ''}?body=${encodeURIComponent(text)}`;      // the phone's own SMS, sent by hand
export const place = hash => new URL('./' + hash, location.href.split('#')[0].replace(/shop\.html$/, '')).href;

export function qr(text, label) {
  const q = qrcode(0, 'M');
  q.addData(text);
  q.make();
  const n = q.getModuleCount(), ns = 'http://www.w3.org/2000/svg';
  let d = '';
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x)) d += `M${x + 2} ${y + 2}h1v1h-1z`;
  const svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', `0 0 ${n + 4} ${n + 4}`);
  svg.setAttribute('class', 'qr');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', label);
  path.setAttribute('d', d);
  svg.append(path);
  return svg;
}

// A photo from the phone, made small enough to send: JPEG, longest side 1600.
export async function smaller(file, side = 1600) {
  let img;
  try {
    img = await createImageBitmap(file, { imageOrientation: 'from-image' });
  } catch {
    throw new Error('That file is not a photo this phone can open.');
  }
  const k = Math.min(1, side / Math.max(img.width, img.height));
  const c = h('canvas', { width: Math.round(img.width * k), height: Math.round(img.height * k) });
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', .85).split(',')[1];
}

export const canPush = key => !!key && 'serviceWorker' in navigator && 'PushManager' in window;

export async function subscribe(key, send) {
  if (await Notification.requestPermission() !== 'granted') throw new Error('Notices are blocked for this page. Allow them in the browser settings.');
  const reg = await navigator.serviceWorker.register('sw.js');
  await navigator.serviceWorker.ready;
  const raw = Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: raw });
  const j = sub.toJSON();
  await send({ endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth });
}

export function stepper(value, max, change, name, { less = 'One less', plus = 'One more', step = 1, say: speak = String } = {}) {
  const out = h('output', {}, speak(value));
  const move = d => { value = Math.max(0, Math.min(max, value + d)); out.textContent = speak(value); more.disabled = value >= max; change(value); };
  const more = h('button', { type: 'button', 'aria-label': `${plus} ${name}`, onclick: () => move(step) }, '+');
  more.disabled = value >= max;
  return h('span', { class: step > 1 ? 'stepper loose' : 'stepper' }, h('button', { type: 'button', 'aria-label': `${less} ${name}`, onclick: () => move(-step) }, '−'), out, more);
}

const PATHS = {
  camera: 'M4 8h3l2-3h6l2 3h3v11H4zM12 16.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z', mic: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM6 11a6 6 0 0 0 12 0M12 17v4', scan: 'M3 8V4h4M17 4h4v4M21 16v4h-4M7 20H3v-4M7 8v8M10.5 8v8M13.5 8v8M17 8v8',
  pen: 'M4 20l1.2-4.6L16.6 4a2 2 0 0 1 2.8 0l.6.6a2 2 0 0 1 0 2.8L8.6 18.8zM14.5 6.1l3.4 3.4', book: 'M12 6c-2-1.5-5-2-8-1.500v13c3-.5 6 0 8 1.500 2-1.500 5-2 8-1.500v-13c-3-.5-6 0-8 1.500zM12 6v13', bag: 'M5 8h14l-1 12H6zM9 8V6a3 3 0 0 1 6 0v2', box: 'M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8', people: 'M9 11a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM3 20c0-4 2.500-6 6-6s6 2 6 6M16 4.500a3.500 3.500 0 0 1 0 6.200M18 14.500c2 .8 3 2.700 3 5.500',
  chart: 'M5 20V11M12 20V4M19 20v-6', more: 'M5 7h14M5 12h14M5 17h14', left: 'M15 5l-7 7 7 7', right: 'M9 5l7 7-7 7', heart: 'M12 20S4 15 4 9.500A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 8 2.500C20 15 12 20 12 20z',
};
export function svg(name) {
  const ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), p = document.createElementNS(ns, 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', 'icon'); p.setAttribute('d', PATHS[name]); s.append(p);
  return s;
}

// Speech to text, where the browser has it. A second tap on the button stops it.
const Ear = window.SpeechRecognition ?? window.webkitSpeechRecognition;
let hearing;
export const hush = () => hearing?.abort();
export const ears = Ear && ((button, lang, now, done) => {
  if (hearing) return hearing.stop();
  const said = [];
  hearing = Object.assign(new Ear(), { lang, continuous: true, interimResults: true });
  hearing.onresult = e => { let live = ''; for (let i = e.resultIndex; i < e.results.length; i++) { if (e.results[i].isFinal) said.push(e.results[i][0].transcript.trim()); else live += e.results[i][0].transcript; } now([...said, live].filter(Boolean).join(', ')); };
  hearing.onerror = e => { if (!['no-speech', 'aborted'].includes(e.error)) toast(e.error === 'not-allowed' ? 'Allow the microphone for this page first.' : 'Speech does not work here. Type your list.', true); };
  hearing.onend = () => { hearing = null; button.setAttribute('aria-pressed', 'false'); done(said); };
  hearing.start();
  button.setAttribute('aria-pressed', 'true');
});

// The phone's camera as a barcode scanner, where the browser can read codes.
export const canScan = 'BarcodeDetector' in window && !!navigator.mediaDevices;
export async function scan() {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }); } catch { toast('Allow the camera for this page first.', true); return null; }
  const video = h('video', { autoplay: true, playsinline: true, muted: true }), box = h('dialog', { class: 'scanner', 'aria-label': 'Scan a barcode' }, video, h('button', { type: 'button', class: 'go', onclick: () => box.close() }, 'Stop'));
  video.srcObject = stream;
  document.body.append(box);
  box.showModal();
  const reader = new window.BarcodeDetector();
  let code = null;
  while (box.open && !code) { await new Promise(r => setTimeout(r, 150)); code = (await reader.detect(video).catch(() => []))[0]?.rawValue ?? null; }
  stream.getTracks().forEach(t => t.stop());
  box.remove();
  return code;
}

// EAN-13, the barcode on a pack.
export function ean13(code) {
  if (!/^\d{12,13}$/.test(code)) return null;
  const d = [...code.slice(0, 12)].map(Number), check = (10 - sum(d.map((x, i) => x * (i % 2 ? 3 : 1)), x => x) % 10) % 10;
  if (code.length === 13 && +code[12] !== check) return null;
  d.push(check);
  const L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011'], R = L.map(x => [...x].map(b => 1 - b).join('')), G = R.map(x => [...x].reverse().join(''));
  const odd = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'][d[0]];
  const bits = '101' + d.slice(1, 7).map((x, i) => (odd[i] === 'L' ? L : G)[x]).join('') + '01010' + d.slice(7).map(x => R[x]).join('') + '101';
  const ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), p = document.createElementNS(ns, 'path');
  s.setAttribute('viewBox', `0 0 ${bits.length + 18} 40`); s.setAttribute('class', 'ean'); s.setAttribute('role', 'img'); s.setAttribute('aria-label', d.join(''));
  s.setAttribute('preserveAspectRatio', 'none'); p.setAttribute('d', [...bits].map((b, i) => (b === '1' ? `M${i + 9} 0h1v40h-1z` : '')).join('')); s.append(p);
  return s;
}
