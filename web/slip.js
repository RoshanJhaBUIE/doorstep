// The pen and the slip: one written line becomes a bill, a payment or an answer. The shop always sees what was understood before it is saved.
import { h, api, toast, busy, money, whatsapp, sms, qr, place, shown, ears, svg, canScan, scan, scale, plural, sum } from './lib.js';
import { desk, sheet, show, open, post, btn, field, choices, item, full, per, much, near, newKey, waiting, rupees, WAYS, byWay, owner } from './desk.js';
import { canWeigh, weigh } from './scale.js';

const EG = ['2 atta 5 kg, 4 maggi', 'mousumi paid 200 upi', 'electricity 840', '1.5 kg sugar, mousumi khata', 'arup baki 150', 'came 20 maggi at 44', 'who owes me?', 'amul 1200 diya'];
let eg = 0;

export function pen() {
  const input = h('input', { id: 'pen', type: 'text', autocomplete: 'off', enterkeyhint: 'go', maxlength: 600, placeholder: EG[eg++ % EG.length], 'aria-label': 'Write a bill, a payment, a cost or a question', oninput: hints });
  const list = h('div', { class: 'hints', hidden: true });
  function hints() {
    const last = input.value.split(',').pop(), hit = last.trim().length > 1 ? near(last, 5) : [];
    list.hidden = !hit.length;
    list.replaceChildren(...hit.map(i => h('button', { type: 'button', class: 'chip', onclick: () => {
      const n = last.trim().match(/^\d+(\.\d+)?\s/)?.[0] ?? '';
      input.value = [...input.value.split(',').slice(0, -1).map(x => x.trim()), `${n}${full(i)}`].join(', ') + ', ';
      list.hidden = true; input.focus();
    } }, full(i), h('b', {}, money(i.price)))));
  }
  const write = text => busy(form, async () => { await understand(text); input.value = ''; list.hidden = true; input.placeholder = EG[eg++ % EG.length]; });
  const form = h('form', { class: 'pen', onsubmit: e => { e.preventDefault(); const text = input.value.trim().replace(/,$/, ''); if (text) write(text); else bill({}); } },
    list, h('div', { class: 'penline' }, svg('pen'), input,
      canScan && h('button', { type: 'button', class: 'plain', 'aria-label': 'Scan a barcode', onclick: async () => { const code = await scan(); if (code) write(code); } }, svg('scan')),
      ears && h('button', { type: 'button', class: 'plain', 'aria-label': 'Speak', 'aria-pressed': 'false', onclick: e => ears(e.currentTarget, 'en-IN', text => { input.value = text; }, said => write(said.join(', '))) }, svg('mic')),
      h('button', { class: 'go' }, 'Write')));
  return form;
}

async function understand(text) {
  let x;
  try { x = await post('pen', { text }); } catch (e) {
    if (e.status) throw e;
    x = { do: 'bill', lines: text.split(',').map(w => ({ written: w.trim(), item: near(w, 1)[0]?.id ?? null, qty: +(w.trim().match(/^\d+/)?.[0] ?? 1) })) };     // no internet: match on this phone
    for (const l of x.lines) if (l.item && per(item(l.item)) > 1) l.qty *= 1000;
  }
  const who = (x.people ?? [])[0]?.name;
  const people = () => x.people.length > 1 ? choices('id', x.people.map(p => [p.id, `${p.name}${p.phone ? ' · ' + p.phone : ''}`])) : h('input', { type: 'hidden', name: 'id', value: x.people[0].id });
  const amount = () => field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal', value: x.amount }), way = () => h('fieldset', {}, h('legend', { class: 'small' }, 'From where?'), choices('way', WAYS, x.way));
  const did = async (path, body, said) => { await post(path, body); toast(said); };
  switch (x.do) {
    case 'bill': return bill({ lines: x.lines.map(l => (l.item ? { i: item(l.item), qty: l.qty, serials: l.serials } : { name: l.written, qty: 1, price: 0 })), who: x.people?.length === 1 ? x.people[0].id : null, ask: x.people?.length > 1 ? x.people : null, way: x.way });
    case 'paid': return open(x.people.length > 1 ? 'Who paid?' : `${who} paid`, [people(), amount(), byWay(WAYS.slice(0, 3), x.way)], f => did('person', { do: 'paid', ...f }, 'Written in the khata.'), 'Write it down');
    case 'due': return open(x.people.length > 1 ? 'Whose khata?' : `${who} owes from before`, [people(), amount()], f => did('person', { do: 'due', ...f }, 'Written in the khata.'), 'Write it down');
    case 'supplier': return open(`Paid to ${x.supplier.name}`, [amount(), byWay(WAYS, x.way)], f => did('supplier', { do: 'pay', id: x.supplier.id, ...f }, 'Written down.'), 'Write it down');
    case 'spent': return spend(x);
    case 'own': return open('Taken home', [amount(), way()], f => did('money', { what: 'own', ...f }, 'Written down.'), 'Write it down');
    case 'price': { const i = item(x.item); return open(`New price for ${full(i)}`, [h('p', { class: 'sub' }, `Now ${money(i.price)}${i.loose ? ' a ' + i.unit : ''}`), field('New price in ₹', 'price', { required: true, inputmode: 'decimal', value: x.amount })], f => did('item', { ...asForm(i), price: f.price }, 'The price is changed.')); }
    case 'came': { const i = item(x.item); return open(`${full(i)} came in`, [h('div', { class: 'pair' }, field(i.loose ? `How many ${i.unit}` : 'How many', 'qty', { required: true, inputmode: 'decimal', value: x.qty / per(i) }), field('You paid each, in ₹', 'cost', { inputmode: 'decimal', value: x.cost }), field('Expiry', 'expiry', { placeholder: '05/2027' })), field('From which supplier', 'name', { list: 'makers', maxlength: 80 }, 'With a supplier and a price, it is written as a bill you owe.'), h('datalist', { id: 'makers' }, desk.all.suppliers.map(s => h('option', { value: s.name })))],
      f => f.name && f.cost ? did('purchase', { name: f.name, lines: [{ item: i.id, qty: f.qty, total: (f.qty * f.cost).toFixed(2), expiry: f.expiry }] }, 'It is on the shelf.') : did('batch', { item: i.id, qty: f.qty, expiry: f.expiry }, 'It is on the shelf.'), 'Put it on the shelf'); }
    case 'code': return owner() ? import('./goods.js').then(g => g.itemForm({ code: x.code })) : toast('No item has this barcode.', true);
    case 'serial': return piece(x);
    case 'who': if (x.people.length === 1) location.hash = '#/people/' + x.people[0].id; else show(h('h2', { id: 'sheet-title' }, 'Which one?'), h('ul', { class: 'rowlist' }, x.people.map(p => h('li', {}, h('a', { href: '#/people/' + p.id, onclick: () => sheet.close() }, p.name), p.phone)))); return;
    case 'ask': location.hash = x.name ? `#/reports/${x.name}/${x.first}/${x.last}` : '#/reports'; return;
    default: return open('The pen did not understand that', [h('p', {}, `“${text}”`), h('p', { class: 'sub' }, 'Write it one of these ways:'), h('ul', { class: 'examples' }, EG.map(t => h('li', {}, t)))], null);
  }
}

// One piece with a serial number: when it was sold, to whom, and whether the warranty still runs.
function piece(x) {
  const runs = x.until && x.until >= desk.all.day;
  open(`${x.name} ${x.unit}`.trim(), [h('p', { class: 'said' }, x.no), x.ord ? h('p', {}, `Sold on ${shown(x.sold)}${x.who ? ` to ${x.who}` : ''}.`) : h('p', {}, x.gone === 'back' ? 'It went back to the supplier.' : 'It came back broken.'),
    x.ord && h('p', { class: runs ? null : 'warn' }, x.until ? (runs ? `Under warranty until ${shown(x.until)}.` : `The warranty ended on ${shown(x.until)}.`) : 'No warranty is written for this item.'), x.ord && btn('Open the bill', 'tool', () => busy(null, () => oldBill(x.ord)))], null);
}

export function spend(x = {}) {
  open('Money spent', [h('div', { class: 'pair' }, field('For what', 'who', { required: true, list: 'costs', value: x.who ?? '' }), field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal', value: x.amount ?? '' })), h('datalist', { id: 'costs' }, ['Rent', 'Electricity', 'Wages', 'Transport', 'Tea and food', 'Repairs', 'Packing', 'Other'].map(v => h('option', { value: v }))), field('Note', 'note', { value: x.note ?? '', maxlength: 120 }), choices('way', WAYS, x.way ?? 'cash')],
    async f => { await post('money', { what: 'spent', ...f }); toast('Written down.'); }, 'Write it down');
}

// An item with all its fields, as the form sends it.
export const asForm = i => ({ ...i, aliases: i.aliases.join(', '), price: rupees(i.price) || '0', mrp: rupees(i.mrp), cost: rupees(i.cost), bulk_price: rupees(i.bulk_price), bulk_qty: i.bulk_qty ? String(i.bulk_qty / per(i)) : '', qty: '', active: !!i.active });

const rate = (i, qty) => (i.bulk_qty && qty >= i.bulk_qty ? i.bulk_price : i.price);

// ---- the bill

export function bill({ lines = [], who = null, ask = null, way = null, kind }) {
  const b = { key: newKey(), lines: lines.map(l => (l.i ? { ...l, price: rate(l.i, l.qty) } : l)), who, disc: 0, points: false };
  const person = () => desk.all.people.find(p => p.id === b.who);
  const goods = () => sum(b.lines, l => scale(l.price, l.qty, per(l.i)));
  const spend = () => (b.points ? Math.min(person()?.points ?? 0, goods()) : 0);
  const due = () => Math.round((goods() - b.disc - spend()) / 100) * 100;
  const ul = h('ul', { class: 'billlines' }), total = h('b', { class: 'grand' }), foot = h('div', { class: 'billfoot' }), family = h('div', { class: 'billwho' }), stage = h('div', { class: 'stage' });

  const row = l => {
    const paid = h('b', { class: 'price' }), put = () => { paid.textContent = l.price ? money(scale(l.price, l.qty, per(l.i))) : ''; count(); };
    const loose = per(l.i) > 1;
    const qty = h('input', { class: 'qty', inputmode: 'decimal', 'aria-label': `How many ${l.i ? full(l.i) : l.name}`, value: String(l.qty / per(l.i)), onfocus: e => e.target.select(), oninput: e => { l.qty = Math.round((parseFloat(e.target.value.replace(',', '.')) || 0) * per(l.i)); if (l.i && !l.own) { l.price = rate(l.i, l.qty); price.value = rupees(l.price); } put(); } });
    const price = h('input', { class: 'each', inputmode: 'decimal', 'aria-label': `Price of ${l.i ? full(l.i) : l.name} in ₹`, value: rupees(l.price), placeholder: 'price', onfocus: e => e.target.select(), oninput: e => { l.own = true; l.price = Math.round((parseFloat(e.target.value) || 0) * 100); put(); } });
    const li = h('li', {}, h('div', { class: 'what' }, h('strong', {}, l.i ? l.i.name : l.name), h('span', { class: 'calc' }, qty, h('span', {}, loose ? `${l.i.unit} × ₹` : l.i?.unit ? `× ${l.i.unit} at ₹` : '× ₹'), price)), paid, btn('×', 'plain', () => { b.lines.splice(b.lines.indexOf(l), 1); li.remove(); count(); }));
    li.lastChild.setAttribute('aria-label', `Remove ${l.i ? full(l.i) : l.name}`);
    if (loose && canWeigh) li.querySelector('.calc').append(h('button', { type: 'button', class: 'quiet strong', onclick: e => busy(e.currentTarget, async () => { const g = await weigh(); if (g) { l.qty = g; qty.value = String(g / 1000); qty.dispatchEvent(new Event('input')); } }) }, 'Weigh'));
    if (l.i?.serial && kind !== 'estimate') {
      const known = h('datalist', { id: 'serials' + l.i.id }), nos = h('input', { class: 'nos', list: known.id, 'aria-label': `Serial number of ${full(l.i)}`, placeholder: 'serial number', autocomplete: 'off', spellcheck: 'false', value: (l.serials ?? []).join(', '), oninput: e => { l.serials = e.target.value.split(',').map(x => x.trim()).filter(Boolean); } });
      api('shop/serials?item=' + l.i.id).then(list => known.replaceChildren(...list.map(x => h('option', { value: x.no })))).catch(() => {});
      li.querySelector('.what').append(nos, known);
    }
    if (!l.i) li.classList.add('open');
    put();
    return li;
  };
  const add = h('input', { type: 'text', placeholder: b.lines.length ? 'add another…' : 'what do they take?', 'aria-label': 'Add to the bill', autocomplete: 'off', enterkeyhint: 'done', oninput: () => hint(add.value) });
  const chips = h('div', { class: 'chips' });
  const take = l => { if (l.serials && b.lines.some(x => x.i === l.i && l.serials.every(n => x.serials?.some(m => m.toLowerCase() === n.toLowerCase())))) { add.value = ''; return toast('This piece is on the bill already.', true); } const have = l.i && b.lines.find(x => x.i === l.i && !x.own); if (have) { have.qty += l.qty; if (l.serials) have.serials = [...new Set([...(have.serials ?? []), ...l.serials])]; } else b.lines.push({ ...l, price: l.i ? rate(l.i, l.qty) : 0 }); draw(); add.value = ''; chips.replaceChildren(); add.focus(); };
  const hint = text => chips.replaceChildren(...(text.trim().length > 1 ? near(text, 5) : []).map(i => btn([full(i), ' ', h('b', {}, money(i.price))], 'chip', () => take({ i, qty: (+(text.trim().match(/^\d+(\.\d+)?/)?.[0] ?? 1)) * per(i) }))));
  const more = h('form', { class: 'addline', onsubmit: e => {
    e.preventDefault();
    const text = add.value.trim();
    if (!text) return stage.querySelector('button')?.focus();
    busy(more, async () => {
      const x = await post('pen', { text }).catch(err => { if (err.status) throw err; return { do: 'bill', lines: [{ written: text, item: near(text, 1)[0]?.id, qty: per(near(text, 1)[0]) }] }; });
      if (x.do === 'serial') throw new Error(`${x.no} is not in the shop any more${x.bill ? `. It was sold on bill ${x.bill}` : ''}.`);
      if (x.do === 'who' && x.people.length === 1) { b.who = x.people[0].id; draw(); add.value = ''; return; }
      for (const l of x.lines ?? [{ written: text }]) take(l.item ? { i: item(l.item), qty: l.qty, serials: l.serials } : { name: l.written, qty: 1 });
      if (x.people?.length === 1) { b.who = x.people[0].id; draw(); }
    });
  } }, add, canScan && h('button', { type: 'button', class: 'plain', 'aria-label': 'Scan a barcode', onclick: async () => { const code = await scan(); if (code) { add.value = code; more.requestSubmit(); } } }, svg('scan')), h('button', { class: 'quiet strong' }, 'Add'));

  const count = () => { total.textContent = money(due()); };
  const nameless = () => {
    const list = h('datalist', { id: 'families' }, desk.all.people.map(p => h('option', { value: p.phone || p.name }, p.name)));
    const input = h('input', { type: 'text', list: 'families', placeholder: 'name or number', 'aria-label': 'Whose bill is it?', autocomplete: 'off', onchange: () => { const v = input.value.trim().toLowerCase(), hit = desk.all.people.filter(p => p.phone === v || p.name.toLowerCase() === v || (v.length > 2 && p.name.toLowerCase().startsWith(v))); if (hit.length === 1) { b.who = hit[0].id; draw(); } else if (/^\d{10}$/.test(v)) { b.phone = v; input.setCustomValidity(''); } else if (v) toast(hit.length ? 'More than one family has that name. Pick the number.' : 'Not in the book yet. Write their 10-digit number to add them.', true); } });
    return [input, list];
  };
  const draw = () => {
    ul.replaceChildren(...b.lines.map(row));
    const p = person();
    family.replaceChildren(...(p ? [h('div', {}, h('strong', {}, p.name), h('span', { class: 'meant' }, [p.due > 0 && `owes ${money(p.due)}`, p.points > 0 && `${money(p.points)} in points`].filter(Boolean).join(' · '))), btn('Change', 'quiet', () => { b.who = null; b.points = false; draw(); })] : ask ? ask.map(x => btn(x.name, 'chip', () => { b.who = x.id; ask = null; draw(); })) : nameless()));
    foot.replaceChildren(h('label', { class: 'mini' }, 'Discount ₹', h('input', { inputmode: 'decimal', value: rupees(b.disc), oninput: e => { b.disc = Math.round((parseFloat(e.target.value) || 0) * 100); count(); } })),
      ...(p?.points > 0 ? [h('label', { class: 'mini' }, h('input', { type: 'checkbox', checked: b.points, onchange: e => { b.points = e.target.checked; count(); } }), `Use ${money(p.points)} points`)] : []));
    count();
    pay();
  };

  const body = part => ({ key: b.key, customer: b.who ?? undefined, phone: b.who ? undefined : b.phone, name: b.phone, kind, lines: b.lines.map(l => (l.i ? { item: l.i.id, qty: l.qty, serials: l.serials, ...(l.own ? { price: rupees(l.price) || '0' } : {}) } : { name: l.name, qty: l.qty, price: rupees(l.price) || '0' })), disc: rupees(b.disc) || 0, points: b.points, ...part });
  const save = part => x => busy(x, async () => {
    if (!b.lines.length) throw new Error('The bill is empty.');
    const blank = b.lines.find(l => !l.price);
    if (blank && kind !== 'estimate') throw new Error(`Write a price for “${blank.i?.name ?? blank.name}”.`);
    let out;
    try { out = await post('bill', body(part)); } catch (e) {
      if (e.status || kind) throw e;
      waiting.add(body(part));
      toast('No internet. The bill is kept on this phone and sent later.');
      sheet.close(); desk.draw();
      return;
    }
    done(out);
    desk.refresh();
  });
  const pay = () => stage.replaceChildren(...(kind === 'estimate' ? [btn('Write the estimate', 'go wide', save({}))] : [
    h('div', { class: 'ways' }, btn('Cash', way === 'cash' || !way ? 'go' : 'tool', save({})), btn('UPI', way === 'upi' ? 'go' : 'tool', upi), btn('Card', way === 'card' ? 'go' : 'tool', card), btn('Khata', way === 'khata' ? 'go' : 'tool', x => { if (!b.who) { toast('Say whose khata it is.', true); family.querySelector('input')?.focus(); return; } save({ khata: rupees(due()) })(x); }), btn('Split', 'tool', split))]));
  const upi = () => {
    const s = desk.all.settings;
    if (!s.upi) return save({ upi: rupees(due()) })(stage);
    const u = `upi://pay?pa=${encodeURIComponent(s.upi)}&pn=${encodeURIComponent(s.name)}&am=${(due() / 100).toFixed(2)}&cu=INR`;
    stage.replaceChildren(h('div', { class: 'scanme' }, qr(u, `UPI code for ${money(due())}`), h('div', {}, h('p', {}, 'They scan this and pay ', h('b', {}, money(due())), '.'), h('p', { class: 'sub' }, 'Wait for the sound or message of your UPI app. This page cannot see the payment.'), h('div', { class: 'row' }, btn('It came', 'go', save({ upi: rupees(due()) })), btn('Back', 'quiet', pay)))));
    stage.scrollIntoView({ block: 'end' });
  };
  const card = () => {
    stage.replaceChildren(h('div', {}, h('div', {}, h('p', {}, 'Take ', h('b', {}, money(due())), ' on your card machine.'), h('p', { class: 'sub' }, 'The app does not talk to the machine. Wait for its slip.'), h('div', { class: 'row' }, btn('It went through', 'go', save({ card: rupees(due()) })), btn('Back', 'quiet', pay)))));
    stage.scrollIntoView({ block: 'end' });
  };
  const split = () => {
    const f = h('form', { class: 'pair', onsubmit: e => { e.preventDefault(); save(Object.fromEntries(['upi', 'card', 'khata'].map(k => [k, f.elements[k].value || 0])))(f); }, oninput: () => { const left = due() - sum(['upi', 'card', 'khata'], k => Math.round(100 * (+f.elements[k].value || 0))); rest.textContent = left < 0 ? `too much by ${money(-left)}` : money(left); } }, field('UPI in ₹', 'upi', { inputmode: 'decimal' }), field('Card in ₹', 'card', { inputmode: 'decimal' }), field('Khata in ₹', 'khata', { inputmode: 'decimal' }), h('p', { class: 'big' }, h('span', {}, 'Cash'), h('b', {}, '')), h('div', { class: 'row' }, h('button', { class: 'go' }, 'Save'), btn('Back', 'quiet', pay)));
    const rest = f.querySelector('p b');
    rest.textContent = money(due());
    stage.replaceChildren(f);
    f.elements.upi.focus();
  };

  show(h('div', { class: 'slip' }, h('div', { class: 'head' }, h('h2', { id: 'sheet-title' }, kind === 'estimate' ? 'Estimate' : 'Bill'), btn('Close', 'quiet', () => { if (!b.lines.length || confirm('Throw this slip away?')) sheet.close(); })), family, ul, more, chips, foot, h('p', { class: 'grandline' }, h('span', {}, 'To pay'), total), stage));
  sheet.className = 'bill';
  draw();
  if (b.lines.length && b.lines.every(l => l.price) && !ask) stage.querySelector('.go')?.focus(); else (ul.querySelector('.open .each') ?? add).focus();
}

function done(o) {
  const link = o.token && place('#/order/' + o.token);
  show(h('div', { class: 'slip done' }, h('div', { class: 'stamp', 'aria-hidden': 'true' }, o.kind === 'estimate' ? 'Estimate' : o.khata >= o.due && o.due > 0 ? 'Khata' : 'Paid'), h('h2', { id: 'sheet-title' }, `${o.title} ${o.no}`), h('p', { class: 'grandline' }, h('span', {}, o.name || plural(o.lines.length, 'item')), h('b', { class: 'grand' }, money(o.due))),
    h('div', { class: 'row' }, h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: whatsapp(o.phone, sayBill(o, link)) }, 'WhatsApp'), o.phone && h('a', { class: 'tool', href: sms(o.phone, shortBill(o, link)) }, 'SMS'), btn('Print', 'tool', () => printBill(o)), btn('Next', 'go', () => { sheet.close(); document.querySelector('#pen')?.focus(); }))));
  sheet.className = 'bill';
  sheet.querySelector('.go').focus();
}

const sayBill = (o, link) => `${desk.all.settings.name}\n${o.title} ${o.no}\n${o.lines.map(l => `${l.name} ${l.per > 1 ? much(l.qty, { per: 2, unit: l.unit }) : `${l.unit} × ${l.qty}`}: ${money(scale(l.price, l.qty, l.per))}`).join('\n')}\nTotal ${money(o.due)}\n${link ?? ''}`;

const shortBill = (o, link) => `${desk.all.settings.name}: ${o.title} ${o.no}, ${money(o.due)}. ${link ?? ''}`;

// ---- an old bill

export async function oldBill(id) {
  const o = await api('shop/bill?id=' + id);
  const link = o.token && place('#/order/' + o.token), closed = o.status === 'delivered' && !['return', 'estimate'].includes(o.kind);
  show(h('div', { class: 'slip' }, h('div', { class: 'head' }, h('h2', { id: 'sheet-title' }, `${o.title} ${o.no ?? ''}`), btn('Close', 'quiet', () => sheet.close())), h('p', { class: 'sub' }, [o.name, shown(o.done ?? o.created), o.by && `written by ${o.by}`, o.status === 'cancelled' && 'cancelled'].filter(Boolean).join(' · ')), paper(o),
    h('div', { class: 'row' }, h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: whatsapp(o.phone, sayBill(o, link)) }, 'WhatsApp'), o.phone && h('a', { class: 'tool', href: sms(o.phone, shortBill(o, link)) }, 'SMS'), btn('Print', 'tool', () => printBill(o)), closed && o.lines.some(l => l.serial) && btn('Serial numbers', 'quiet strong', () => serials(o)), o.kind !== 'estimate' && o.status !== 'cancelled' && owner() && desk.all.settings.gst !== 'none' && btn('Tax papers', 'quiet strong', () => import('./papers.js').then(p => p.papers(o))), closed && btn('Goods came back', 'quiet strong', () => comeBack(o)),
      o.kind === 'estimate' && btn('Make it a bill', 'go', () => bill({ who: o.customer, lines: o.lines.map(l => (l.item ? { i: item(l.item), qty: l.qty } : { name: l.name, qty: l.qty, price: l.price })) })),
      closed && o.kind === 'counter' && owner() && btn('Cancel the bill', 'quiet', x => confirm('Cancel this bill? The goods go back to stock and the money is taken out of the book.') && busy(x, async () => { await post('void', { id: o.id }); toast('Cancelled. Its number stays used.'); sheet.close(); await desk.refresh(); })))));
  sheet.className = 'bill';
}

function serials(o) {
  open('Serial numbers', o.lines.filter(l => l.serial).map(l => field(`${l.name} ${l.unit} × ${l.qty}`, 'l' + l.id, { value: l.serials.join(', '), spellcheck: 'false' }, 'With commas between them.')), async f => {
    for (const l of o.lines.filter(x => x.serial)) if (f['l' + l.id] !== l.serials.join(', ')) await post('serial', { do: 'line', id: l.id, nos: f['l' + l.id] });
    toast('Written on the bill.');
  });
}

export function comeBack(o) {
  open(`What came back from ${o.no}?`, [o.lines.filter(l => l.qty > 0).map(l => [field(`${l.name} ${l.unit}`, 'q' + l.id, { inputmode: 'decimal', placeholder: `0 of ${l.per > 1 ? l.qty / 1000 : l.qty}` }), l.serials.length > 0 && l.qty > 1 && field('Which serial numbers?', 's' + l.id, { placeholder: l.serials.join(', '), spellcheck: 'false' })]), choices('way', [['cash', 'Cash back'], ['upi', 'UPI back'], ['card', 'Card back'], ...(o.customer ? [['khata', 'Off their khata']] : [])], o.khata > 0 ? 'khata' : 'cash'), tick2()],
    async f => { const r = await post('return', { id: o.id, way: f.way, shelf: !!f.shelf, lines: o.lines.map(l => ({ id: l.id, qty: Math.round((parseFloat(f['q' + l.id]) || 0) * (l.per > 1 ? 1000 : 1)), serials: f['s' + l.id] })).filter(l => l.qty) }); toast(`${r.title} ${r.no}: ${money(-r.due)} back.`); }, 'Take it back');
}
const tick2 = () => h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'shelf', checked: true }), h('span', {}, 'It is good and goes back on the shelf'));

// ---- paper

function paper(o) {
  const s = desk.all.settings, reg = o.tax.some(t => t.tax);
  return h('div', { class: 'receipt' }, h('div', { class: 'rhead' }, h('b', {}, s.name), s.address && h('span', {}, s.address), s.phone && h('span', {}, s.phone), o.title !== 'Bill' && s.gstin && h('span', {}, `GSTIN ${s.gstin}`)),
    h('p', { class: 'rmeta' }, h('span', {}, `${o.title} ${o.no ?? ''}`), h('span', {}, shown(o.done ?? o.created))), o.name && h('p', { class: 'rmeta' }, h('span', {}, o.name), h('span', {}, o.gstin || o.phone || '')),
    h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, 'Item'), h('th', {}, 'Qty'), h('th', {}, 'Price'), h('th', {}, 'Total'))), h('tbody', {}, o.lines.map(l => h('tr', {}, h('td', {}, `${l.name}${l.per > 1 ? '' : ' ' + l.unit}`, reg && l.hsn && h('small', {}, ` · HSN ${l.hsn}`), l.serials.length > 0 && h('small', { class: 'sn' }, `S/N ${l.serials.join(', ')}${l.until ? `, warranty until ${shown(l.until)}` : ''}`)), h('td', {}, l.per > 1 ? `${l.qty / 1000} ${l.unit}` : String(l.qty)), h('td', {}, rupees(l.price)), h('td', {}, (scale(l.price, l.qty, l.per) / 100).toFixed(2)))))),
    o.fee > 0 && h('p', { class: 'rmeta' }, h('span', {}, 'Delivery'), h('span', {}, money(o.fee))), o.disc !== 0 && h('p', { class: 'rmeta' }, h('span', {}, 'Discount and rounding'), h('span', {}, money(-o.disc))),
    h('p', { class: 'rmeta rtotal' }, h('span', {}, 'Total'), h('b', {}, money(o.due))), o.khata > 0 && h('p', { class: 'rmeta' }, h('span', {}, 'Written in khata'), h('span', {}, money(o.khata))), o.online > 0 && h('p', { class: 'rmeta' }, h('span', {}, 'Paid online'), h('span', {}, money(o.online))),
    reg && h('table', { class: 'rtax' }, h('thead', {}, h('tr', {}, ['GST', 'Value', 'CGST', 'SGST', 'IGST'].map(x => h('th', {}, x)))), h('tbody', {}, o.tax.map(t => h('tr', {}, [`${t.rate}%`, ...[t.value, t.cgst, t.sgst, t.igst].map(v => (v / 100).toFixed(2))].map(v => h('td', {}, v)))))),
    o.parcel && h('p', { class: 'rmeta' }, h('span', {}, o.parcel.courier), h('span', {}, o.parcel.awb)), o.papers?.ewb && h('p', { class: 'rmeta' }, h('span', {}, 'E-way bill'), h('span', {}, o.papers.ewb)),
    o.papers?.irn && h('div', { class: 'irn' }, o.papers.qr && qr(o.papers.qr, 'Signed code of the e-invoice'), h('p', {}, `IRN ${o.papers.irn}`), o.papers.ack && h('p', {}, `Ack ${o.papers.ack}${o.papers.ack_day ? ', ' + o.papers.ack_day : ''}`)),
    s.gst === 'composition' && h('p', { class: 'rnote' }, 'Composition taxable person, not eligible to collect tax on supplies.'), h('p', { class: 'rnote' }, reg ? 'Prices include GST.' : '', ' Thank you. Come again.'));
}

const PAPER = { 58: 'size: 58mm auto; margin: 2mm', 80: 'size: 80mm auto; margin: 3mm', 210: 'size: A4; margin: 15mm' };
export function printOut(el, rule) {
  const css = new CSSStyleSheet();
  css.replaceSync(`@page { ${rule} }`);
  document.adoptedStyleSheets = [css];
  const box = h('div', { class: 'printing' }, el);
  document.body.append(box);
  document.body.classList.add('toprint');
  print();
  document.body.classList.remove('toprint');
  document.adoptedStyleSheets = [];
  box.remove();
}
export const printBill = o => { const p = paper(o), w = desk.all.settings.paper; p.classList.add('w' + w); printOut(p, PAPER[w] ?? PAPER[58]); };
