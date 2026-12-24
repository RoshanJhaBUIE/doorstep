// Goods: the stock list, one item, counting, what expires, what to buy, deliveries from suppliers, shelf photos and ready lists.
import { h, api, toast, busy, money, plural, shown, smaller, stepper, ean13, sum, svg } from './lib.js';
import { desk, sheet, page, h1, btn, field, tick, pick, open, post, act, item, full, per, much, stockOf, pickItem, rupees, choices, WAYS, owner, near, pickRoom, roomOf } from './desk.js';
import { asForm, printOut } from './slip.js';

const TABS = [['', 'All goods'], ['expiry', 'Expiry'], ['buy', 'To buy'], ['rooms', 'Rooms'], ['photos', 'Shelf photos'], ['lists', 'Ready lists']];
export const tabs = (base, list, now) => h('nav', { class: 'tabs', 'aria-label': 'Parts of this page' }, list.map(([k, name]) => h('a', { href: `#/${base}${k && '/' + k}`, 'aria-current': k === now ? 'page' : null }, name)));

export function stock(part = '') {
  const known = TABS.some(([k]) => k === part) ? part : '';
  ({ '': goods, expiry, buy, rooms, photos, lists }[known])(owner() ? tabs('stock', TABS, known) : null);
}

const away = i => sum(i.batches.filter(b => b.room), b => b.qty);

function goods(nav) {
  const items = desk.all.items, ul = h('ul', { class: 'rowlist' }), me = owner(), fill = q => {
    const hit = q ? items.filter(i => [i.name, i.unit, i.grp, i.code, ...i.aliases].join(' ').toLowerCase().includes(q)) : items;
    ul.replaceChildren(...hit.slice(0, 200).map(i => { const n = stockOf({ item: i.id }); return h('li', {}, h(me ? 'button' : 'div', { type: me ? 'button' : null, class: 'rowbtn', onclick: me ? () => itemForm(i) : null }, i.photo ? h('img', { src: 'photos/' + i.photo, alt: '', loading: 'lazy' }) : null, h('span', {}, h('strong', {}, i.name), ' ', h('span', { class: 'meant' }, i.loose ? 'loose' : i.unit), h('span', { class: n ? 'sub' : 'warn' }, !i.active ? 'hidden from customers' : [n ? `${much(n, i)} on the shelf` : 'none on the shelf', away(i) > 0 && `${much(away(i), i)} of it in a store room`, i.batches[0]?.expiry && `next expiry ${shown(i.batches[0].expiry)}`].filter(Boolean).join(' · ')))),
      h('div', { class: 'row' }, h('b', {}, money(i.price), i.loose ? h('small', {}, ' /' + i.unit) : null), btn(me ? 'Stock' : 'Count', 'quiet strong', () => (me ? batches(i) : countOne(i))))); }));
    if (hit.length > 200) ul.append(h('li', {}, `${hit.length - 200} more. Search to see them.`));
    if (!hit.length && items.length) ul.append(h('li', {}, 'Nothing has that name.'));
  };
  fill('');
  const worth = me ? sum(items, i => sum(i.batches, b => (b.cost ?? i.cost) * b.qty / per(i))) : 0;
  page(h1('Stock', me && btn('A delivery came', 'go', () => delivery()), me && btn('Add an item', 'tool', () => itemForm({})), me && btn('Bring in a sheet', 'tool', importForm)), nav, worth > 0 && h('p', { class: 'sub' }, `${plural(items.length, 'item')}. The goods on the shelf cost you about ${money(Math.round(worth / 100) * 100)}.`),
    h('section', { class: 'paper' }, h('input', { type: 'search', 'aria-label': 'Find an item', placeholder: 'Find an item, a group or a barcode…', oninput: e => fill(e.target.value.trim().toLowerCase()) }), items.length ? ul : h('p', { class: 'sub' }, 'No items yet. Export the item list from your stock software and bring it in here.')));
}

const RATES = [0, .25, 1.5, 3, 5, 18, 40];
export function itemForm(i) {
  const groups = [...new Set(desk.all.items.map(x => x.grp).filter(Boolean))], v = i.id ? asForm(i) : { name: '', unit: '', price: '', aliases: '', ...i };
  const photo = i.id && h('div', { class: 'row' }, i.photo && h('img', { class: 'thumb', src: 'photos/' + i.photo, alt: full(i) }), h('label', { class: 'tool' }, h('input', { type: 'file', accept: 'image/*', class: 'vh', onchange: e => { const f = e.target.files[0]; if (f) busy(null, async () => { await post('item/photo', { id: i.id, photo: await smaller(f, 700) }); toast('The photo is saved.'); sheet.close(); await desk.refresh(); }); } }), i.photo ? 'Another photo' : 'Add a photo'), i.photo && btn('No photo', 'quiet', b => busy(b, async () => { await post('item/photo', { id: i.id }); sheet.close(); await desk.refresh(); })), btn('Price labels', 'tool', () => labels(i)));
  open(i.id ? full(i) : 'New item', [photo, field('Name', 'name', { required: true, value: v.name, maxlength: 80 }), h('div', { class: 'pair' }, field('Pack', 'unit', { value: v.unit, placeholder: '1 kg' }), field('You sell it for, in ₹', 'price', { required: true, inputmode: 'decimal', value: v.price }), field('MRP on the pack', 'mrp', { inputmode: 'decimal', value: v.mrp ?? '' }), field('It costs you', 'cost', { inputmode: 'decimal', value: v.cost ?? '' })),
    tick('Sold loose, by weight or litre. The price is for 1 kg or 1 l.', 'loose', i.loose), field('Other names people write', 'aliases', { value: v.aliases }, 'With commas between them: আটা, ata. The app also learns these from orders.'),
    !i.id && h('div', { class: 'pair' }, field('How many now', 'qty', { inputmode: 'decimal' }), field('Expiry', 'expiry', { placeholder: '05/2027' })),
    tick('Each piece has a serial number, such as a mixer or a phone', 'serial', i.serial),
    h('details', {}, h('summary', {}, 'Group, barcode, tax and more'), h('div', { class: 'inner' }, h('div', { class: 'pair' }, field('Group', 'grp', { value: v.grp ?? '', list: 'groups' }), field('Barcode', 'code', { value: v.code ?? '', inputmode: 'numeric' })), h('datalist', { id: 'groups' }, groups.map(g => h('option', { value: g }))),
      h('div', { class: 'pair' }, pick('GST', 'gst', RATES.map(r => [r, r + '%']), v.gst ?? 0), field('HSN code', 'hsn', { value: v.hsn ?? '', inputmode: 'numeric', maxlength: 8 })), h('div', { class: 'pair' }, field('From how many', 'bulk_qty', { inputmode: 'decimal', value: v.bulk_qty ?? '' }), field('the price is', 'bulk_price', { inputmode: 'decimal', value: v.bulk_price ?? '' }, 'A lower price each when they take more.')),
      h('div', { class: 'pair' }, field('Warranty in months', 'warranty', { inputmode: 'numeric', value: v.warranty || '' }), field('Its number on the weighing scale', 'plu', { inputmode: 'numeric', maxlength: 5, value: v.plu || '' })),
      field('About it, for customers', 'about', { value: v.about ?? '', maxlength: 300, rows: 2 }), tick('Goes off within days, such as milk or bread', 'fresh', i.fresh), tick('Medicine: remind the customer before it expires', 'med', i.med), h('p', { class: 'sub' }, 'Do not sell prescription medicines here. They need a chemist’s licence.'))),
    i.id && tick('Customers can see it', 'active', i.active)],
  f => post('item', { ...f, id: i.id, fresh: !!f.fresh, serial: !!f.serial, med: !!f.med, loose: !!f.loose, active: i.id ? !!f.active : true }));
}

function labels(i) {
  const s = desk.all.settings, code = /^\d{12,13}$/.test(i.code) ? i.code : null;
  const one = () => h('div', { class: 'label' }, h('b', {}, i.name), h('span', {}, i.loose ? `per ${i.unit}` : i.unit), h('strong', {}, money(i.price)), i.mrp > i.price && h('span', {}, `MRP ${money(i.mrp)}`), code && [ean13(code), h('small', {}, code)]);
  open('Price labels', [h('div', { class: 'preview' }, one()), !code && h('p', { class: 'sub' }, i.code ? 'This barcode is not a 13-digit one, so only the price is printed.' : 'Without a barcode only the price is printed. For your own packing you can give it one.'), !i.code && btn('Give it a barcode', 'tool', b => busy(b, async () => { const n = `2${String(i.id).padStart(11, '0')}`, full13 = ean13(n).getAttribute('aria-label'); await post('item', { ...asForm(i), code: full13 }); await desk.refresh(); labels(item(i.id)); })), field('How many', 'n', { type: 'number', min: 1, max: 200, value: 12, required: true })],
    f => { printOut(h('div', { class: 'labels' }, h('p', { class: 'vh' }, s.name), Array.from({ length: Math.min(200, +f.n) }, one)), 'size: A4; margin: 10mm'); return false; }, 'Print');
}

function batches(i) {
  const row = b => { const q = field('Quantity', 'q' + b.id, { inputmode: 'decimal', value: b.qty / per(i) }), e = field('Expiry', 'e' + b.id, { value: b.expiry?.split('-').reverse().join('/') ?? '', placeholder: 'none' }), p = field('Lower price in ₹', 'p' + b.id, { inputmode: 'decimal', value: rupees(b.price), placeholder: 'none' });
    return h('div', { class: 'pair' }, b.room && h('p', { class: 'where' }, roomOf(b.room)), q, e, p, btn('Save', 'quiet strong', x => busy(x, async () => { await post('batch', { id: b.id, had: b.qty / per(i), qty: q.control.value, expiry: e.control.value, price: p.control.value }); toast('Saved.'); await desk.refresh(); }))); };
  open(full(i), [i.batches.length > 0 && h('p', { class: 'sub' }, 'Give a lower price if this batch must go soon. Set the quantity to 0 to take it off the shelf.'), i.batches.map(row), h('h3', {}, 'New stock came in'), h('div', { class: 'pair' }, field(i.loose ? `How many ${i.unit}` : 'How many', 'qty', { inputmode: 'decimal', required: true }), field('Expiry', 'expiry', { placeholder: '05/2027' }, 'As on the pack. Empty if it has none.'), desk.all.rooms.length > 0 && pickRoom('Where is it?', 'room')), h('div', { class: 'row' }, desk.all.rooms.length > 0 && i.batches.length > 0 && btn('Move to another room', 'quiet strong', () => moveForm(i)), i.serial ? btn('Serial numbers', 'quiet strong', b => busy(b, () => serials(i))) : null)], f => post('batch', { item: i.id, qty: f.qty, expiry: f.expiry, room: f.room }), 'Add to stock');
}

// ---- store rooms

const mover = (i, from) => { const b = btn('Move', 'quiet strong', () => moveForm(i, from)); b.setAttribute('aria-label', `Move ${full(i)}`); return b; };

function moveForm(i, from) {
  const at = r => sum(i.batches.filter(b => (b.room ?? '') === r), b => b.qty), start = from ?? (at('') ? '' : i.batches[0]?.room), left = h('p', { class: 'sub' });
  const say = r => { left.textContent = `${much(at(r), i)} ${r ? 'in ' + roomOf(r) : 'in the shop'} now.`; };
  const a = pickRoom('From', 'from', start), z = pickRoom('To', 'to', start ? '' : desk.all.rooms[0]?.id);
  a.querySelector('select').addEventListener('change', e => say(+e.target.value || ''));
  say(start || '');
  open(`Move ${full(i)}`, [h('div', { class: 'pair' }, a, z, field(i.loose ? `How many ${i.unit}` : 'How many', 'qty', { required: true, inputmode: 'decimal' })), left], async f => { const r = await post('move', { ...f, item: i.id }); toast(`${r.said} moved.`); }, 'Move it');
}

function rooms(nav) {
  const all = desk.all.rooms, name = r => open(r.id ? r.name : 'A new room', field('Name', 'name', { required: true, value: r.name ?? '', maxlength: 40, placeholder: 'Godown' }), f => post('room', { ...f, id: r.id }), 'Save', r.id && (() => post('room', { id: r.id, remove: true })));
  const fetch_ = desk.all.items.filter(i => i.active && away(i) > 0 && !i.batches.some(b => !b.room && b.qty > 0));
  page(h1('Store rooms', btn('Add a room', 'go', () => name({})), all.length > 0 && btn('Count a room', 'tool', countRoom)), nav, h('p', { class: 'sub' }, 'A godown, a second shop, a cold box. A sale takes from the shop first. Customers can order what stands in any room.'),
    fetch_.length > 0 && h('section', { class: 'paper' }, h('h2', {}, 'Bring to the shop'), h('p', { class: 'sub' }, 'The shelf is empty, but a store room has some.'), h('ul', { class: 'rowlist' }, fetch_.map(i => h('li', {}, h('div', {}, h('strong', {}, full(i)), h('p', { class: 'sub' }, i.batches.filter(b => b.room).map(b => `${much(b.qty, i)} in ${roomOf(b.room)}`).join(', '))), mover(i))))),
    all.map(r => { const here = desk.all.items.map(i => [i, sum(i.batches.filter(b => b.room === r.id), b => b.qty)]).filter(x => x[1] > 0);
      return h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, r.name), btn('Change', 'quiet strong', () => name(r))), here.length ? h('ul', { class: 'rowlist' }, here.map(([i, n]) => h('li', {}, h('strong', {}, full(i)), h('div', { class: 'row' }, h('b', {}, much(n, i)), mover(i, r.id))))) : h('p', { class: 'sub' }, 'Nothing here yet. Pick this room when a delivery comes, or move goods into it from Stock.')); }));
}

function countRoom() {
  open('Count a room', [pickRoom('Which room?', 'room', desk.all.rooms[0].id), pickItem('item', null, 'Pick an item', { required: true }), field('How many are there? Loose goods in kg or l', 'qty', { required: true, inputmode: 'decimal' })], async f => { const r = await post('count', f); toast(r.gap ? `${r.said} ${r.gap > 0 ? 'missing' : 'more than the book said'}. Written down.` : 'The book was right.'); }, 'Save the count');
}

// ---- serial numbers of one item

async function serials(i) {
  const have = await api('shop/serials?item=' + i.id);
  open(`Serial numbers: ${full(i)}`, [h('p', { class: 'sub' }, have.length ? 'In the shop now:' : 'None is written yet.'), have.length > 0 && h('ul', { class: 'rowlist' }, have.map(x => h('li', {}, h('strong', {}, x.no), btn('Remove', 'quiet', b => confirm(`Take ${x.no} out of the book?`) && busy(b, async () => { await post('serial', { do: 'drop', id: x.id }); await serials(i); }))))), field('Add numbers', 'nos', { rows: 3, required: true, spellcheck: 'false' }, 'One on each line. A barcode scanner writes them here.')], async f => { await post('serial', { do: 'add', item: i.id, nos: f.nos }); toast('Written down.'); }, 'Add them');
}

function importForm() {
  const text = h('textarea', { name: 'text', rows: 8, required: true, spellcheck: 'false', placeholder: 'Item Name\tPack\tMRP\tStock\tExpiry' });
  const file = h('input', { type: 'file', accept: '.csv,.txt,.tsv,text/csv', 'aria-label': 'CSV file', onchange: async () => { text.value = await file.files[0]?.text() ?? ''; } });
  let sure = '';
  open('Bring in a sheet', [h('p', {}, 'In Excel, Vyapar or your stock software, copy the rows with their headings and paste them here, or pick a CSV file.'), file, h('label', { class: 'field' }, h('span', {}, 'Rows'), text, h('small', {}, 'It needs name, price and quantity. Expiry, pack and group are used when they are there.')),
    h('fieldset', {}, h('legend', { class: 'small' }, 'What is this sheet?'), choices('mode', [['count', 'My full stock count. It replaces the quantities here.'], ['add', 'A delivery that came in. It is added.']], 'count'))],
  async f => {
    const now = f.mode + f.text;
    if (sure !== now) {
      const r = await post('import', { ...f, look: true });
      sure = now;
      toast(`${plural(r.new, 'new item')}, ${r.known} known, ${plural(r.pieces, 'piece')}.${r.missing ? ` ${plural(r.missing, 'item')} in the app ${r.missing === 1 ? 'is' : 'are'} not in this sheet and will not change.` : ''} Press again to bring them in.`);
      return false;
    }
    await post('import', f);
    toast('The sheet is in.');
  }, 'Check and bring in');
}

// ---- five items a day, so the count is always nearly right

function countOne(i, then) {
  open(`Count: ${full(i)}`, [h('p', { class: 'sub' }, desk.all.rooms.length ? 'Count what is in the shop. The store rooms are counted on their own.' : 'Count all of it: shelf, back room and counter.'), field(i.loose ? `How many ${i.unit} are there?` : 'How many are there?', 'qty', { required: true, inputmode: 'decimal' })], async f => {
    const r = await post('count', { item: i.id, qty: f.qty });
    toast(r.gap ? `${r.said} ${r.gap > 0 ? 'missing' : 'more than the book said'}. Written down.` : 'The book was right.');
    if (then) { await desk.refresh(); then(); return false; }
  }, 'That is all');
}
export function countSlip() {
  const next = desk.all.count[0];
  if (!next) { toast('All counted for today.'); return sheet.close(); }
  countOne(item(next.id), countSlip);
}

// ---- what expires

function expRow(b) {
  const i = item(b.item);
  return h('li', {}, h('div', {}, h('strong', {}, b.name), ' ', h('span', { class: 'meant' }, b.unit), h('p', { class: b.days <= 30 ? 'warn' : 'sub' }, b.days < 0 ? `expired ${shown(b.expiry)}` : b.days ? `${plural(b.days, 'day')} left` : 'last day today', ` · ${much(b.qty, i)} on the shelf`, b.price != null && ` · on the use-soon shelf at ${money(b.price)}`)),
    b.days < 0 ? btn('Taken off', 'quiet strong', x => confirm(`Take ${much(b.qty, i)} ${b.name} out of stock?`) && act('batch', { id: b.id, qty: 0, expiry: b.expiry })(x)) : btn('Lower price', 'quiet strong', () => open(`${b.name}: ${plural(b.days, 'day')} left`, [h('p', {}, 'These packs move to “Use soon, pay less”, with their date shown to the customer. The rest keeps its price.'), field('Price in ₹', 'price', { required: true, inputmode: 'decimal', value: Math.round(i.price * .8 / 100) }, `Normal price ${money(i.price)}${i.cost ? `, it cost you ${money(i.cost)}` : ''}`)], f => post('batch', { id: b.id, had: b.qty / per(i), qty: String(b.qty / per(i)), expiry: b.expiry, price: f.price }))));
}

function expiry(nav) {
  const part = (title, list, note) => list.length > 0 && h('section', { class: 'paper' }, h('h2', {}, title), note && h('p', { class: 'sub' }, note), h('ul', { class: 'rowlist' }, list.map(expRow)));
  const e = desk.all.expiring;
  page(h1('Expiry'), nav, !e.length && h('p', { class: 'sub' }, 'Nothing expires in the next 90 days.'), part('Take off the shelf', e.filter(b => b.days < 0), 'Customers can no longer buy these.'), part('Within 30 days', e.filter(b => b.days >= 0 && b.days <= 30), 'Lower the price, or send them back on the supplier’s page.'), part('Within 60 days', e.filter(b => b.days > 30 && b.days <= 60)), part('Within 90 days', e.filter(b => b.days > 60)));
}

// ---- what to buy, and what came

function buy(nav) {
  const { reorder, tomorrow, suppliers, settings: s } = desk.all, by = new Map();
  for (const i of reorder) by.set(i.supplier ?? 0, [...(by.get(i.supplier ?? 0) ?? []), i]);
  page(h1('To buy', btn('A delivery came', 'go', () => delivery())), nav,
    tomorrow.length > 0 && h('section', { class: 'paper' }, h('h2', {}, 'For tomorrow’s standing orders'), h('ul', { class: 'rowlist' }, tomorrow.map(i => h('li', {}, h('strong', {}, full(i)), h('b', {}, much(i.n, i)))))),
    !reorder.length && h('p', { class: 'sub' }, 'Nothing runs out this week at the pace you sell.'),
    [...by].map(([id, list]) => { const m = suppliers.find(x => x.id === id), text = `${s.name}\nPlease send:\n${list.map(i => `${full(i)}: ${much(i.buy, i)}`).join('\n')}`;
      return h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, m?.name ?? 'No supplier yet'), h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: `https://wa.me/${m?.phone.length === 10 ? '91' + m.phone : ''}?text=${encodeURIComponent(text)}` }, 'Order on WhatsApp')), h('ul', { class: 'rowlist' }, list.map(i => h('li', {}, h('div', {}, h('strong', {}, full(i)), h('p', { class: 'meant' }, `${much(i.left, i)} left, ${i.days < 1 ? 'gone today' : `about ${plural(i.days, 'day')}`}`)), h('b', {}, `buy ${much(i.buy, i)}`))))); }));
}

export function delivery(from = {}) {
  const lines = (from.lines ?? []).map(x => ({ ...x })), ul = h('div', { class: 'came' }), total = h('b', {}, ''), state = h('p', { class: 'sub', role: 'status' });
  const count = () => { const n = sum(lines, l => Math.round((+l.amount || 0) * 100)); total.textContent = money(n); state.textContent = from.total ? (Math.abs(n - from.total * 100) < 100 ? 'The lines add up to the total on the bill.' : `The bill says ${money(Math.round(from.total * 100))}. Check the lines.`) : ''; state.className = state.textContent.includes('Check') ? 'warn' : 'sub'; };
  const input = (l, k, label, props = {}) => h('label', { class: 'field' }, h('span', {}, label), h('input', { autocomplete: 'off', inputmode: 'decimal', value: l[k] || '', oninput: e => { l[k] = e.target.value; count(); }, ...props }));
  const draw = focus => {
    ul.replaceChildren(...lines.map(l => {
      const i = item(l.item), box = h('div', { class: i ? 'came1' : 'came1 fresh' }), first = input(l, 'qty', i?.loose ? `How many ${i.unit}` : 'How many', { required: true });
      const which = h('select', { 'aria-label': 'Which item is it?', onchange: e => { l.item = +e.target.value || null; draw(); } }, h('option', { value: '' }, 'New item'), desk.all.items.map(x => h('option', { value: x.id, selected: x.id === l.item }, full(x))));
      box.append(h('div', { class: 'what' }, h('strong', {}, i ? full(i) : l.new ?? l.written ?? 'New item'), h('span', { class: 'meant' }, i ? l.written : 'new here')), first, input(l, 'amount', 'Amount in ₹', { required: true }), btn('Remove', 'quiet', () => { lines.splice(lines.indexOf(l), 1); draw(); }),
        h('details', { open: !i || !!i.serial }, h('summary', {}, l.expiry ? `Expiry ${l.expiry}, price and item` : 'Expiry, price and item'),
          h('div', { class: 'pair' }, !i && input(l, 'new', 'Name', { inputmode: 'text', value: l.new ?? l.written ?? '', required: true }), !i && input(l, 'unit', 'Pack', { inputmode: 'text', value: l.unit ?? l.size ?? '' }), input(l, 'price', 'You sell for', { placeholder: i ? rupees(i.price) : '', required: !i }), input(l, 'expiry', 'Expiry', { inputmode: 'text', placeholder: 'none' }), h('label', { class: 'field' }, h('span', {}, 'Item'), which)), i?.serial ? h('label', { class: 'field' }, h('span', {}, 'Serial numbers, one on each line'), h('textarea', { rows: 2, spellcheck: 'false', oninput: e => { l.serials = e.target.value; } }, l.serials ?? '')) : null));
      const cost = l.qty > 0 && l.amount > 0 ? l.amount / l.qty * 100 : 0, sell = l.price > 0 ? l.price * 100 : i?.price;
      if (i && cost && sell && cost > sell) box.append(h('p', { class: 'warn' }, `Each costs you ${money(Math.round(cost))} and you sell it for ${money(sell)}.`));
      else if (i?.cost && cost > i.cost * 1.05) box.append(h('p', { class: 'warn' }, `Dearer than last time: ${money(Math.round(cost))} each, it was ${money(i.cost)}.`));
      if (l === focus) requestAnimationFrame(() => first.querySelector('input').focus());
      return box;
    }));
    count();
  };
  const guess = h('div', { class: 'chips guess' }), what = h('input', { 'aria-label': 'What came?', placeholder: 'What came? Write its name', autocomplete: 'off', maxlength: 80, oninput: () => {
    guess.replaceChildren(...near(what.value, 5).map(i => btn(full(i), 'chip', () => put({ item: i.id }))));
  }, onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); add(); } } });
  const put = l => { lines.push(l); what.value = ''; guess.replaceChildren(); draw(l); };
  const add = () => { const text = what.value.trim(), hit = near(text, 2); if (!text) return what.focus(); put(hit.length === 1 ? { item: hit[0].id } : hit.find(i => full(i).toLowerCase() === text.toLowerCase()) ? { item: hit.find(i => full(i).toLowerCase() === text.toLowerCase()).id } : { new: text }); };
  const file = h('label', { class: 'tool' }, h('input', { type: 'file', accept: 'image/*', class: 'vh', onchange: e => { const f = e.target.files[0]; if (f) busy(file, async () => { toast('Reading the bill…'); const got = await post('purchase/photo', { photo: await smaller(f) }); delivery(got); toast(got.adds_up ? 'The lines add up. Check them and save.' : 'The lines do not add up to the total. Check them against the paper.', !got.adds_up); }); } }), 'Photo of the bill');
  const maker = desk.all.suppliers.find(s => s.id === from.supplier_id);
  open('A delivery came', [desk.all.ai && h('div', { class: 'row' }, file, h('span', { class: 'sub' }, 'The app fills in the lines. You check them.')),
    h('div', { class: 'pair' }, field('Supplier', 'name', { required: true, list: 'makers', value: maker?.name ?? from.supplier ?? '', maxlength: 80 }), field('Bill number', 'no', { value: from.no ?? '', maxlength: 40 }), field('Date of the bill', 'day', { value: from.day ?? '', placeholder: 'today' }), field('Pay by', 'due', { placeholder: '15/01/2027' })), h('datalist', { id: 'makers' }, desk.all.suppliers.map(s => h('option', { value: s.name }))),
    ul, h('div', { class: 'write' }, svg('pen'), what, btn('Add', 'quiet strong', add)), guess, h('p', { class: 'sum' }, 'Total ', total), state, h('div', { class: 'pair' }, field('Paid now, in ₹', 'paid', { inputmode: 'decimal' }), pick('From', 'way', WAYS, 'cash'), desk.all.rooms.length > 0 && pickRoom('Put it in', 'room'))],
  async f => {
    if (what.value.trim()) add();
    if (!lines.length) throw new Error('Write what came first.');
    await post('purchase', { ...f, gstin: from.gstin, lines: lines.map(l => ({ item: l.item || undefined, new: l.item ? undefined : l.new ?? l.written, unit: l.unit ?? l.size, qty: String(l.qty ?? ''), total: String(l.amount ?? ''), expiry: l.expiry, serials: l.serials, price: l.price || undefined, mrp: l.mrp || undefined, gst: RATES.includes(l.gst) ? l.gst : 0, hsn: l.hsn })) });
    toast('The goods are on the shelf, and the bill is in the book.');
  }, 'Put it on the shelf');
  sheet.classList.add('broad');
  if (lines.length) sheet.dataset.typed = '1';
  draw();
}

// ---- shelf photos and ready lists

function photos(nav) {
  const { shelves, ai } = desk.all;
  const file = h('input', { type: 'file', accept: 'image/*', class: 'vh', id: 'photo', onchange: () => { const f = file.files[0]; file.value = ''; if (f) busy(label, async () => { if (ai) toast('Looking for your items in the photo…'); const out = await post('shelf', { photo: await smaller(f), name: 'Shelf ' + (shelves.length + 1) }); await desk.refresh(); toast(ai && !out.unread ? 'Check the boxes and correct them.' : 'Now mark the items: drag a box around each one.'); }); } });
  const label = h('label', { class: 'go', for: 'photo' }, 'Photo of a shelf');
  page(h1('Shelf photos', file, label), nav, h('p', { class: 'sub' }, 'Customers tap a packet in the photo to buy it. Drag across a packet to mark it, tap a mark to change it.'), h('div', { class: 'cards' }, shelves.map(mapper)));
}

function mapper(s) {
  const box = h('div', { class: 'photo mapper' }, h('img', { src: 'photos/' + s.file, alt: s.name, draggable: 'false' })), send = spots => post('shelf', { id: s.id, spots });
  const lay = (el, p) => Object.assign(el.style, { left: p.x * 100 + '%', top: p.y * 100 + '%', width: p.w * 100 + '%', height: p.h * 100 + '%' });
  const edit = (spot, n) => open('What is this?', pickItem('item', spot.item), f => { if (!f.item) throw new Error('Pick an item.'); const next = [...s.spots]; next[n ?? next.length] = { ...spot, item: +f.item }; return send(next); }, 'Save', n != null && (() => send(s.spots.filter((_, x) => x !== n))));
  s.spots.forEach((p, n) => { const b = h('button', { type: 'button', class: 'spot', onclick: () => edit(p, n) }, h('span', {}, item(p.item)?.name ?? '?')); lay(b, p); box.append(b); });
  let from, mark;
  const at = e => { const r = box.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))]; };
  const spot = ([x, y]) => ({ x: Math.min(x, from[0]), y: Math.min(y, from[1]), w: Math.abs(x - from[0]), h: Math.abs(y - from[1]) });
  box.addEventListener('pointerdown', e => { if (e.target.closest('.spot') || !e.isPrimary) return; from = at(e); mark = h('div', { class: 'drawing' }); box.append(mark); box.setPointerCapture(e.pointerId); });
  box.addEventListener('pointermove', e => { if (from) lay(mark, spot(at(e))); });
  const end = e => { if (!from) return; const p = spot(at(e)); mark.remove(); from = null; if (e.type === 'pointerup' && p.w > .02 && p.h > .02) edit(p); };
  box.addEventListener('pointerup', end); box.addEventListener('pointercancel', end);
  return h('figure', { class: 'paper' }, box, h('div', { class: 'row' }, h('span', { class: 'sub' }, plural(s.spots.length, 'item marked', 'items marked')), btn('Mark without dragging', 'quiet strong', () => edit({ x: .4, y: .4, w: .2, h: .2 })), btn('Remove photo', 'quiet', b => confirm('Remove this photo?') && act('shelf', { id: s.id, remove: true })(b))));
}

function lists(nav) {
  page(h1('Ready lists', btn('New list', 'go', () => setForm({}))), nav, h('p', { class: 'sub' }, 'One tap puts a whole list on the customer’s sheet: a first basket for new families, a month of basics, the puja list.'), desk.all.sets.length > 0 && h('section', { class: 'paper' }, h('ul', { class: 'rowlist' }, desk.all.sets.map(s => h('li', {}, h('div', {}, h('strong', {}, s.name), h('p', { class: 'sub' }, [plural(Object.keys(s.items).length, 'item'), s.first && `from ${shown(s.first)}`, s.last && `until ${shown(s.last)}`].filter(Boolean).join(' · '))), btn('Change', 'quiet strong', () => setForm(s)))))));
}

function setForm(s) {
  const items = { ...s.items }, ul = h('ul', {}), draw = () => ul.replaceChildren(...Object.entries(items).map(([id, n]) => { const i = item(id); return h('li', { class: 'pickline' }, i ? full(i) : 'gone', stepper(n / per(i), 99, v => { if (v) items[id] = v * per(i); else { delete items[id]; draw(); } }, i?.name)); }));
  draw();
  open(s.id ? 'Change the list' : 'New list', [field('Name', 'name', { required: true, value: s.name ?? '', maxlength: 60, placeholder: 'Durga Puja list' }), field('Note', 'note', { value: s.note ?? '', maxlength: 160 }), h('div', { class: 'pair' }, field('Show from', 'first', { type: 'date', value: s.first ?? '' }), field('Show until', 'last', { type: 'date', value: s.last ?? '' })), h('div', { class: 'field' }, h('span', {}, 'Items'), ul, pickItem('', null, 'Add an item', { onchange: e => { if (e.target.value) items[e.target.value] ??= per(item(e.target.value)); e.target.value = ''; draw(); } }))],
    f => post('set', { ...f, id: s.id, items }), 'Save', s.id && (() => post('set', { id: s.id, remove: true })));
}
