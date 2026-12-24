// Files for the government's portals: e-invoice and e-way bill. The owner uploads them; the numbers that come back are printed on the bill.
import { h, api, toast, busy } from './lib.js';
import { desk, open, post, btn, field } from './desk.js';
import { oldBill } from './slip.js';

function save({ name, file }) {
  const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify(file, null, 1)], { type: 'application/json' })), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  toast(`${name} is saved on this device.`);
}

// The file the e-invoice portal gives back, whatever it is wrapped in.
function find(x, name) {
  if (!x || typeof x !== 'object') return '';
  const hit = Object.entries(x).find(([k, v]) => k.toLowerCase() === name && v && typeof v !== 'object');
  return hit ? String(hit[1]) : Object.values(x).map(v => find(v, name)).find(Boolean) ?? '';
}

export function papers(o) {
  const p = o.papers ?? {}, trip = JSON.parse(p.trip || '{}'), regular = desk.all.settings.gst === 'regular';
  const eway = () => open(`E-way bill for ${o.name || o.no}`, [h('p', { class: 'sub' }, 'Needed when goods worth more than ₹50,000 travel. Ask your accountant when you are not sure.'), h('div', { class: 'pair' }, field('Number of the vehicle', 'vehicle', { value: trip.vehicle ?? '', placeholder: 'WB30A1234', autocapitalize: 'characters' }), field('Distance in km', 'far', { inputmode: 'numeric', required: true, value: trip.far || '' }, 'By road, from your shop to the buyer.')), h('div', { class: 'pair' }, field('Transporter', 'carrier', { value: trip.carrier ?? '', maxlength: 25 }), field('Transporter’s GSTIN', 'carrier_id', { value: trip.carrier_id ?? '', maxlength: 15 }))],
    async f => { save(await post('paper', { do: 'eway', id: o.id, ...f })); await again(); return false; }, 'Make the file');
  const again = async () => papers(await api('shop/bill?id=' + o.id));
  const read = h('label', { class: 'tool' }, h('input', { type: 'file', accept: '.json,application/json', class: 'vh', onchange: e => { const f = e.target.files[0]; if (f) busy(null, async () => {
    let x;
    try { x = JSON.parse(await f.text()); } catch { throw new Error('That is not the file from the portal.'); }
    const el = form.elements, got = { irn: find(x, 'irn'), ack: find(x, 'ackno'), ack_day: find(x, 'ackdt'), qr: find(x, 'signedqrcode'), ewb: find(x, 'ewbno') || find(x, 'ewaybillno') };
    if (!got.irn && !got.ewb) throw new Error('There is no IRN and no e-way bill number in that file.');
    for (const [k, v] of Object.entries(got)) if (v) el[k].value = v;
    form.querySelector('details').open = true;
  }); } }), 'Read the portal’s file');
  const form = open('Tax papers', [h('ol', { class: 'steps' }, h('li', {}, h('p', {}, 'Make the file here.'), h('div', { class: 'row' }, regular && o.gstin && btn('E-invoice file', 'tool', b => busy(b, async () => save(await post('paper', { do: 'einvoice', id: o.id })))), o.kind !== 'return' && btn('E-way bill file', 'tool', eway)), regular && !o.gstin && h('p', { class: 'sub' }, 'An e-invoice is only for a buyer with a GSTIN.')),
    h('li', {}, h('p', {}, 'Upload it on the government’s page, with your own sign-in.'), h('div', { class: 'row' }, h('a', { class: 'quiet strong', target: '_blank', rel: 'noopener', href: 'https://einvoice1.gst.gov.in/' }, 'E-invoice portal'), h('a', { class: 'quiet strong', target: '_blank', rel: 'noopener', href: 'https://ewaybillgst.gov.in/' }, 'E-way bill portal'))),
    h('li', {}, h('p', {}, 'Write down what you got back. It is printed on the bill.'), read)),
  h('details', { open: !!(p.irn || p.ewb) }, h('summary', {}, 'Numbers from the portal'), h('div', { class: 'inner' }, field('IRN', 'irn', { value: p.irn ?? '', spellcheck: 'false' }), h('div', { class: 'pair' }, field('Ack number', 'ack', { value: p.ack ?? '' }), field('Ack date', 'ack_day', { value: p.ack_day ?? '' })), field('Signed QR code', 'qr', { value: p.qr ?? '', rows: 2, spellcheck: 'false' }), h('div', { class: 'pair' }, field('E-way bill number', 'ewb', { value: p.ewb ?? '', inputmode: 'numeric' }), field('Its date', 'ewb_day', { value: p.ewb_day ?? '' })))),
  h('p', { class: 'sub' }, 'An e-invoice is a must when your sales went above ₹5 crore in any year since 2017-18. Below that you do not need one.')],
  async f => { await post('paper', { do: 'numbers', id: o.id, ...f }); toast('Written on the bill.'); await oldBill(o.id); return false; }, 'Save the numbers');
}
