// Orders and rounds, the reports, and everything that is set once: offers, helpers, settings.
import { h, api, toast, busy, money, plural, clock, shown, whatsapp, sms, place, keep, qr, canPush, subscribe, stepper, scale, sum } from './lib.js';
import { desk, main, page, h1, btn, field, tick, pick, open, post, act, item, full, per, much, stockOf, pickItem, rupees, choices, newKey, DAYS, states, owner } from './desk.js';
import { oldBill } from './slip.js';
import { tabs } from './goods.js';
import { courier, services } from './bank.js';
import { canWeigh, weigh, forget } from './scale.js';

// ---- orders

const NAMES = { new: 'New', asking: 'Waiting for the customer', accepted: 'Packing', out: 'On the way', delivered: 'Delivered', rejected: 'Declined', cancelled: 'Cancelled' };
const PAY = { cash: 'Cash', upi: 'UPI', card: 'Online', khata: 'Khata' };
const drafts = new Map(), PARTS = [['', 'Orders'], ['rounds', 'Rounds']];

export function orders(part = '') {
  if (desk.all.role === 'rider') return rounds(null);
  const now = part === 'rounds' ? part : '', nav = tabs('orders', PARTS, now);
  return now ? rounds(nav) : board(nav);
}

function orderCard(o) {
  const live = o.status === 'new', want = drafts.get(o.id) ?? new Map(o.lines.map(l => [l.id, { id: l.id, qty: l.qty, item: l.item }]));
  drafts.set(o.id, want);
  const round = desk.all.allrounds.find(r => r.id === o.round), total = h('b', {}, money(o.due));
  const go = h('button', { type: 'button', class: 'go' }), why = h('p', { class: 'meant warn' }, 'First pick what the handwritten line is, or lower it to 0.');
  const label = () => {
    const swapped = o.lines.some(l => { const w = want.get(l.id); return w.qty && w.item && w.item !== l.item; }), blank = o.lines.some(l => { const w = want.get(l.id); return w.qty && !w.item; });
    go.textContent = swapped ? 'Ask the customer' : 'Accept'; go.disabled = blank; why.hidden = !blank || !live;
    if (live) total.textContent = money(sum(o.lines, l => { const w = want.get(l.id), i = w.item !== l.item && item(w.item); return i ? scale(i.price, w.qty * (per(l) > 1 ? 1 : per(i)), per(i)) : scale(l.price, w.qty, l.per); }) + o.fee - o.disc);
  };
  go.addEventListener('click', () => busy(go, async () => { const out = await post('order', { do: 'accept', id: o.id, lines: [...want.values()].map(w => { const l = o.lines.find(x => x.id === w.id), i = item(w.item); return w.item !== l.item && per(i) > 1 && l.per === 1 ? { ...w, qty: w.qty * 1000 } : w; }) }); drafts.delete(o.id); toast(out.status === 'asking' ? 'Sent to the customer. You can also call them.' : 'Accepted. Pack it now.'); await desk.refresh(); }));
  const lines = o.lines.map(l => {
    const w = want.get(l.id);
    if (!live) return h('li', { class: 'pickline' }, h('span', {}, h('strong', {}, l.name), ' ', h('span', { class: 'meant' }, l.per > 1 ? '' : l.unit, l.was && ` for “${l.was}”`)), h('b', {}, l.per > 1 ? much(l.qty, l) : `× ${l.qty}`));
    const swap = pickItem('swap', w.item !== l.item ? w.item : null, l.item ? 'Offer something else' : 'What is this?', { onchange: e => { w.item = e.target.value ? +e.target.value : l.item; label(); } });
    return h('li', { class: 'pickline' }, h('span', {}, h('strong', {}, l.name), ' ', h('span', { class: 'meant' }, l.item ? `${l.per > 1 ? '' : l.unit + ' · '}${much(stockOf(l), item(l.item) ?? l)} on the shelf` : 'written by hand')), stepper(w.qty, l.item ? l.qty : 99, n => { w.qty = n; label(); }, l.name, { step: l.per > 1 ? 250 : 1, say: n => much(n, l) }), (!l.item || stockOf(l) < l.qty) && swap);
  });
  label();
  const change = (what, text, cls, sure) => btn(text, cls, b => (!sure || confirm(sure)) && act('order', { do: what, id: o.id })(b));
  return h('article', { class: o.trouble ? 'paper order sad' : 'paper order' },
    h('h2', {}, h('span', {}, o.name), h('span', { class: live ? 'tag hot' : 'tag' }, NAMES[o.status])),
    h('p', { class: 'sub' }, `Order ${o.id}`, o.first && ' · first order', o.kind === 'pickup' ? ' · picks it up' : round ? ` · ${round.area} ${clock(round.time)}, ${shown(o.day)}` : ' · home delivery'),
    o.trouble && h('p', { class: 'notice' }, `“${o.trouble}”`), o.kind === 'home' && h('p', {}, o.address), o.note && h('p', { class: 'said' }, o.note), h('ul', {}, lines),
    h('p', { class: 'big' }, h('span', {}, o.paid ? (o.paid < o.due ? `${money(o.paid)} paid online` : 'Paid online') : PAY[o.pay], o.disc > 0 && h('small', {}, ` ${money(o.disc)} off`)), total), why, o.parcel && h('p', { class: 'parcel' }, h('b', {}, o.parcel.courier), ' ', o.parcel.link ? h('a', { target: '_blank', rel: 'noopener', href: o.parcel.link }, o.parcel.awb) : o.parcel.awb, o.parcel.status && h('span', { class: 'sub' }, ` · ${o.parcel.status}`)),
    h('div', { class: 'row' }, live && [go, change('reject', 'Decline', 'quiet', `Decline the order of ${o.name}?`)], o.status === 'asking' && change('agreed', 'They said yes', 'go'), o.status === 'accepted' && change('out', o.kind === 'home' ? 'Send it out' : 'Ready to pick up', 'go'), o.status === 'out' && btn('Delivered', 'go', () => delivered(o)), o.kind === 'home' && !o.parcel && ['accepted', 'out'].includes(o.status) && btn('By courier', 'quiet strong', b => busy(b, async () => courier(o, await states(), desk.refresh))),
      o.parcel?.link.includes('shiprocket') && ['out', 'delivered'].includes(o.status) && btn('Where is it?', 'quiet strong', b => busy(b, async () => { const r = await post('parcel', { do: 'track', id: o.id }); toast(r.said); await desk.refresh(); })),
      o.due > 50000_00 && ['accepted', 'out'].includes(o.status) && owner() && desk.all.settings.gst !== 'none' && btn('Tax papers', 'quiet strong', b => busy(b, async () => (await import('./papers.js')).papers(await api('shop/bill?id=' + o.id)))),
      o.trouble && [btn('It is put right', 'go', act('sorted', { id: o.id })), btn('Goods came back', 'quiet strong', () => busy(null, () => oldBill(o.id)))],
      ['accepted', 'out', 'asking'].includes(o.status) && change('cancel', 'Cancel', 'quiet', 'Cancel this order? The goods go back to stock.'), h('a', { class: 'quiet strong', href: 'tel:+91' + o.phone }, 'Call'), o.status !== 'new' && h('a', { class: 'quiet strong', target: '_blank', rel: 'noopener', href: whatsapp(o.phone, `${desk.all.settings.name}, order ${o.id}: ${NAMES[o.status].toLowerCase()}. ${place('#/order/' + o.token)}`) }, 'WhatsApp'), o.status !== 'new' && h('a', { class: 'quiet strong', href: sms(o.phone, `${desk.all.settings.name}, order ${o.id}: ${NAMES[o.status].toLowerCase()}. ${place('#/order/' + o.token)}`) }, 'SMS')));
}

function delivered(o) {
  const due = o.due - o.paid;
  if (due <= 0) return open(`Order ${o.id}`, h('p', {}, `They paid ${money(o.due)} online. Nothing to collect.`), () => post('order', { do: 'delivered', id: o.id }), 'Delivered');
  open(`Order ${o.id}: ${money(due)}`, [o.pay === 'card' && h('p', { class: 'notice' }, 'They wanted to pay online, but the money has not come.'), h('fieldset', {}, h('legend', { class: 'small' }, 'How was it paid?'), choices('pay', [['cash', 'Cash'], ['upi', 'UPI'], ['card', 'Card'], ['khata', 'Write in khata']], o.pay === 'card' ? 'cash' : o.pay)), desk.all.settings.upi && h('details', {}, h('summary', {}, 'Show a UPI code'), qr(`upi://pay?pa=${encodeURIComponent(desk.all.settings.upi)}&pn=${encodeURIComponent(desk.all.settings.name)}&am=${(due / 100).toFixed(2)}&cu=INR`, `UPI code for ${money(due)}`))], f => post('order', { do: 'delivered', id: o.id, pay: f.pay }), 'Delivered');
}

function board(nav) {
  const all = desk.all.orders, live = all.filter(o => ['new', 'asking', 'accepted', 'out'].includes(o.status)), sad = all.filter(o => o.trouble && !live.includes(o)), done = all.filter(o => !live.includes(o) && !o.trouble);
  for (const id of drafts.keys()) if (!all.some(o => o.id === id && o.status === 'new')) drafts.delete(id);
  const group = (title, list) => list.length > 0 && h('section', { class: 'block' }, h('h2', {}, title), h('div', { class: 'cards' }, list.map(orderCard)));
  page(h1('Orders', btn('Write an order', 'go', phoneOrder)), nav, !live.length && !sad.length && h('p', { class: 'sub' }, 'No open orders. New ones appear here by themselves, with a sound while this page is open.'),
    group('Not happy', sad), group('Waiting for you', live.filter(o => ['new', 'asking'].includes(o.status)).reverse()), group('Packing', live.filter(o => o.status === 'accepted')), group('On the way', live.filter(o => o.status === 'out')),
    done.length > 0 && h('details', { class: 'paper', open: !!main.querySelector('details.paper')?.open }, h('summary', {}, `Last 3 days: ${done.length} closed`), h('ul', { class: 'rowlist' }, done.map(o => h('li', {}, h('button', { type: 'button', class: 'rowbtn', onclick: () => busy(null, () => oldBill(o.id)) }, h('span', {}, h('strong', {}, o.name), h('span', { class: 'sub' }, `${o.id} · ${NAMES[o.status]}`, o.stars && ` · ${'★'.repeat(o.stars)}`, o.said && ` “${o.said}”`))), h('b', {}, money(o.due)))))));
}

function phoneOrder() {
  const list = [], ul = h('ul', {}), draw = () => ul.replaceChildren(...list.map(l => h('li', { class: 'pickline' }, h('span', {}, full(l.i)), stepper(l.qty, 99 * per(l.i), n => { l.qty = n; if (!n) { list.splice(list.indexOf(l), 1); draw(); } }, l.i.name, { step: per(l.i) > 1 ? 250 : 1, say: n => much(n, l.i) }))));
  const add = pickItem('item', null, 'Add an item', { onchange: e => { const i = item(e.target.value); if (i && !list.some(l => l.i === i)) list.push({ i, qty: per(i) }); e.target.value = ''; draw(); } });
  const names = h('datalist', { id: 'known' }, desk.all.people.filter(p => p.phone).map(p => h('option', { value: p.phone }, p.name))), key = newKey();
  const who = field('Mobile number', 'phone', { type: 'tel', inputmode: 'numeric', required: true, list: 'known', onchange: e => { const p = desk.all.people.find(x => x.phone === e.target.value); if (p) { form.elements.name.value = p.name; form.elements.address.value = p.address; } } });
  const form = open('An order by phone', [who, names, field('Name', 'name', { required: true, maxlength: 60 }), field('Address', 'address', { rows: 2 }, 'Leave empty when they pick it up.'), h('div', { class: 'field' }, h('span', {}, 'Items'), ul, add), field('Code', 'code', { maxlength: 20 }, 'A coupon, or a referral code of a family who is new.')],
    async f => { if (!list.length) throw new Error('Add at least one item.'); await post('phone', { key, name: f.name, phone: f.phone, address: f.address, code: f.code, kind: f.address ? 'home' : 'pickup', items: list.map(l => ({ key: String(l.i.id), qty: l.qty })) }); location.hash = '#/orders'; }, 'Write it down');
}

// ---- rounds

function rounds(nav) {
  const { orders: all, rounds: table, allrounds, affiliates } = desk.all, live = all.filter(o => ['accepted', 'out'].includes(o.status) && o.kind === 'home'), groups = new Map(), me = owner();
  for (const o of live) { const k = o.round ? `${o.day}|${o.round}` : 'none'; groups.set(k, [...(groups.get(k) ?? []), o]); }
  page(h1('Rounds', me && btn('Add a round', 'go', () => roundForm({}))), nav,
    [...groups].sort().map(([, os]) => {
      const r = allrounds.find(x => x.id === os[0].round), bag = new Map();
      for (const l of os.flatMap(o => o.lines)) { const k = `${l.name} ${l.per > 1 ? '' : l.unit}`, was = bag.get(k)?.qty ?? 0; bag.set(k, { ...l, qty: was + l.qty }); }
      const packed = os.filter(o => o.status === 'accepted');
      return h('section', { class: 'paper' }, h('div', { class: 'leaves' }, r ? [h('b', { class: 'time' }, clock(r.time)), h('span', {}, `${r.area}, ${shown(os[0].day)}`)] : h('h2', {}, 'Without a round')),
        h('div', { class: 'split' }, h('div', {}, h('ol', { class: 'rowlist stops' }, os.map(o => h('li', {}, h('div', {}, h('strong', {}, o.name), h('p', { class: 'sub' }, o.address), o.note && h('p', { class: 'said' }, o.note)), h('div', { class: 'row' }, h('b', {}, o.paid >= o.due ? 'paid online' : `${money(o.due - o.paid)} ${{ cash: 'cash', upi: 'UPI', card: 'online', khata: 'khata' }[o.pay]}`), o.status === 'accepted' && h('span', { class: 'sub' }, 'not sent out yet'), h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${o.address}, ${desk.all.settings.address.split(',').pop().trim()}`)}` }, 'Map'), h('a', { class: 'tool', href: 'tel:+91' + o.phone }, 'Call'), o.status === 'out' && btn('Delivered', 'go', () => delivered(o))))))),
          h('div', {}, h('div', {}, h('h3', {}, 'Take from the shelf'), h('ul', { class: 'rowlist' }, [...bag].map(([n, l]) => h('li', {}, n, h('b', {}, l.per > 1 ? much(l.qty, l) : `× ${l.qty}`))))))),
        packed.length > 0 && desk.all.role !== 'rider' && h('div', { class: 'row' }, btn(`Send out ${plural(packed.length, 'order')}`, 'go', b => busy(b, async () => { for (const o of packed) await post('order', { do: 'out', id: o.id }); await desk.refresh(); }))));
    }), !groups.size && h('p', { class: 'sub' }, 'Accepted home deliveries gather here, grouped by the round they leave with.'),
    desk.all.role !== 'rider' && h('section', { class: 'paper' }, h('h2', {}, 'Your timetable'), table.length ? h('ul', { class: 'rowlist' }, table.map(r => h('li', {}, h('div', { class: 'row' }, h('b', { class: 'time' }, clock(r.time)), h('div', {}, h('strong', {}, r.area), h('p', { class: 'meant' }, r.days.length === 7 ? 'every day' : [...r.days].map(d => DAYS[d]).join(', '), ` · ${r.places} places`, r.host && me && ` · host ${affiliates.find(a => a.id === r.host)?.name}`))), me && btn('Change', 'quiet strong', () => roundForm(r))))) : h('p', { class: 'sub' }, 'Without rounds, customers ask for delivery and you send it when you can. With rounds, they pick a time and one trip serves many doors.')));
}

function roundForm(r) {
  const days = r.days ?? '0123456';
  open(r.id ? 'Change the round' : 'New round', [field('Area', 'area', { required: true, value: r.area ?? '', maxlength: 60 }), h('div', { class: 'pair' }, field('Leaves at', 'time', { type: 'time', required: true, value: r.time ?? '' }), field('Places', 'places', { type: 'number', min: 1, required: true, value: r.places ?? 10 })),
    h('fieldset', {}, h('legend', { class: 'small' }, 'Days'), h('div', { class: 'days' }, DAYS.map((d, n) => tick(d, 'd' + n, days.includes(n))))), pick('Host', 'host', [['', 'Nobody'], ...desk.all.affiliates.filter(a => a.status === 'active').map(a => [a.id, a.name])], r.host ?? ''), h('p', { class: 'sub' }, 'A referrer who fills this round. They earn on its orders when nobody else referred the family.')],
  f => post('round', { ...f, id: r.id, days: DAYS.map((_, n) => f['d' + n] ? n : '').join('') }), 'Save', r.id && (() => post('round', { id: r.id, remove: true })));
}

// ---- reports

const REPORTS = { Money: [['profit', 'Profit', 'What is left for you after goods and costs'], ['days', 'Sales by day', 'Every day, with its profit'], ['cash', 'Money in and out', 'Each rupee, and where it is'], ['spent', 'What you spent', 'Rent, electricity, wages'], ['worth', 'What you own and owe', 'The shop on one page']],
  Goods: [['items', 'Best sellers', 'Money and margin of every item'], ['groups', 'Sales by group', ''], ['stock', 'Stock and its value', 'At what you paid and what you ask'], ['sleeping', 'Money asleep', 'Not sold for 45 days'], ['rooms', 'Goods in each room', ''], ['serials', 'Serial numbers', 'Each piece, its bill and its warranty'], ['losses', 'Lost, broken, expired', ''], ['bought', 'What you bought', '']],
  People: [['people', 'Best families', ''], ['dues', 'Who owes you', 'And for how long'], ['suppliers', 'Whom you owe', ''], ['staff', 'Sales by person', ''], ['hours', 'Busy hours', '']],
  'Tax and records': [['bills', 'All bills', ''], ['gst', 'GST summary', 'For GSTR-3B'], ['b2b', 'Bills to GST numbers', 'For GSTR-1'], ['hsn', 'Sales by HSN', 'For GSTR-1'], ['log', 'Who did what', 'Every change, with a name']] };

const say = (v, kind) => v == null || v === '' ? '' : kind === 'money' ? money(v) : kind === 'date' ? shown(v) : kind === 'pct' ? v + '%' : String(v);

export async function reports(name, first = '', last = '') {
  if (!name) return page(h1('Reports', h('a', { class: 'tool', href: '#/bank' }, 'Cheques'), h('a', { class: 'tool', href: '#/bank/loans' }, 'Loans'), h('a', { class: 'tool', href: 'api/shop/export', download: '' }, 'Take everything with you')), Object.entries(REPORTS).map(([group, list]) => h('section', { class: 'block' }, h('h2', {}, group), h('ul', { class: 'shelfof' }, list.map(([k, title, note]) => h('li', {}, h('a', { href: '#/reports/' + k }, h('strong', {}, title), note && h('span', {}, note))))))), h('p', { class: 'sub' }, 'You can also ask with the pen: “how much did I sell last week?” or “who owes me?”'));
  const r = await api(`shop/report?name=${name}&first=${first}&last=${last}`), go = (a, b) => { location.hash = `#/reports/${name}/${a}/${b}`; };
  const day = desk.all.day, back = n => { const d = new Date(day); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); }, month = back(new Date(day).getUTCDate()), quick = [['Today', day, day], ['7 days', back(6), day], ['This month', day.slice(0, 8) + '01', day], ['Last month', month.slice(0, 8) + '01', month], ['Year', `${+day.slice(0, 4) - (day.slice(5, 7) < '04')}-04-01`, day]];
  const from = h('input', { type: 'date', 'aria-label': 'From', value: r.first ?? '', max: day }), to = h('input', { type: 'date', 'aria-label': 'Until', value: r.last, max: day });
  for (const x of [from, to]) x.addEventListener('change', () => from.value && to.value && go(from.value, to.value));
  const num = k => (['money', 'num', 'pct'].includes(k) ? 'num' : null), body = h('tbody', {}), top = r.cols.findIndex(c => c[1] === 'money'), most = top < 0 ? 0 : Math.max(...r.rows.map(x => Math.abs(x[top] ?? 0))), bars = ['days', 'items', 'groups', 'people', 'hours', 'staff', 'dues', 'suppliers', 'sleeping'].includes(name);
  const fill = q => { const hit = r.rows.filter(x => !q || x.some(v => String(v).toLowerCase().includes(q))); body.replaceChildren(...hit.slice(0, 500).map((x, n) => h('tr', { class: ['profit', 'worth'].includes(name) && n === r.rows.length - 1 ? 'last' : null }, x.map((v, c) => { const td = h(c ? 'td' : 'th', { class: num(r.cols[c][1]), scope: c ? null : 'row', 'data-head': r.cols[c][0] }, say(v, r.cols[c][1])); if (bars && c === top && most) { td.classList.add('bar'); td.style.setProperty('--w', Math.abs(v) / most); } if (r.cols[c][1] === 'money' && v < 0) td.classList.add('minus'); return td; })))); };
  fill('');
  const csv = () => { const cell = v => { let s = String(v ?? ''); if (/^[=+\-@]/.test(s) && Number.isNaN(+s)) s = "'" + s; return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s; }, text = '\ufeff' + [r.cols.map(c => c[0]), ...r.rows.map(x => x.map((v, c) => (r.cols[c][1] === 'money' && v != null ? v / 100 : v)))].map(x => x.map(cell).join(',')).join('\n'); const a = h('a', { href: URL.createObjectURL(new Blob([text], { type: 'text/csv' })), download: `${name}-${r.last}.csv` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); };
  page(h('a', { class: 'back', href: '#/reports' }, '← Reports'), h1(r.title, btn('Excel sheet', 'tool', csv), btn('Print', 'tool', () => print())),
    r.first && h('div', { class: 'span' }, h('div', { class: 'chips' }, quick.map(([t, a, b]) => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(a === r.first && b === r.last), onclick: () => go(a, b) }, t))), h('div', { class: 'row' }, from, h('span', {}, 'to'), to)),
    r.rows.length ? h('section', { class: 'paper report' }, r.rows.length > 12 && h('input', { type: 'search', 'aria-label': 'Find in this report', placeholder: 'Find…', oninput: e => fill(e.target.value.trim().toLowerCase()) }), h('table', {}, h('thead', {}, h('tr', {}, r.cols.map(c => h('th', { class: num(c[1]), scope: 'col' }, c[0])))), body, r.sums && h('tfoot', {}, h('tr', {}, r.sums.map((v, c) => h(c ? 'td' : 'th', { class: num(r.cols[c][1]) }, c ? say(v, r.cols[c][1]) : 'Together')))))) : h('p', { class: 'sub' }, 'Nothing to show for these days.'),
    r.note && h('p', { class: 'sub' }, r.note), r.rows.length > 500 && h('p', { class: 'sub' }, 'The first 500 lines are shown. The Excel sheet has them all.'));
}

// ---- more

// The scale hangs on one computer, so its settings stay there.
function scaleBox() {
  if (!canWeigh) return null;
  const said = h('p', { class: 'sub', role: 'status' }, 'With a cable to this computer, the bill gets a button “Weigh” beside loose goods.');
  const speed = h('select', { 'aria-label': 'Speed of the scale', onchange: async e => { keep.set('baud', +e.target.value); await forget(); } }, [1200, 2400, 4800, 9600, 19200, 38400, 115200].map(v => h('option', { value: v, selected: v === keep.get('baud', 9600) }, `${v} baud`)));
  return h('section', { class: 'paper' }, h('h2', {}, 'Weighing scale'), said, h('div', { class: 'row' }, btn('Connect and weigh', 'tool', b => busy(b, async () => { const g = await weigh(); if (g) said.textContent = `It works: ${g / 1000} kg.`; })), speed));
}

export async function more() {
  const all = desk.all.role === 'owner' && await states(), { settings: s, role, ai, push: key, coupons, pools, staff } = desk.all, link = place('');
  const alerts = canPush(key) ? btn('Get order alerts on this phone', 'tool', b => busy(b, async () => { await subscribe(key, x => post('push', x)); toast('This phone now gets order and expiry alerts.'); })) : h('p', { class: 'sub' }, key ? 'This browser can’t show alerts. On an iPhone, add this page to the home screen first.' : 'Alerts are not switched on at the server.');
  const phone = h('section', { class: 'paper' }, h('h2', {}, 'This phone'), alerts), out = btn('Sign out', 'quiet', b => busy(b, desk.leave));
  if (role !== 'owner') return page(h1('More', out), phone, role === 'counter' && scaleBox());
  const f2 = (k, label, props, hint) => field(label, k, { value: s[k], ...props }, hint), cash = (k, label, hint) => f2(k, label, { inputmode: 'decimal', value: rupees(s[k]) }, hint);
  const form = h('form', { class: 'paper', onsubmit: e => { e.preventDefault(); const f = Object.fromEntries(new FormData(form)); busy(form, async () => { await post('settings', { ...f, open: f.open ? 1 : 0, pickup: f.pickup ? 1 : 0 }); toast('Saved.'); await desk.refresh(); }); } },
    h('h2', {}, 'The shop'), tick('Taking orders', 'open', s.open), tick('Customers may pick up', 'pickup', s.pickup), f2('name', 'Shop name', { required: true }), h('div', { class: 'pair' }, f2('phone', 'Phone', { type: 'tel' }), f2('upi', 'UPI ID', { spellcheck: 'false' })), f2('address', 'Address'), h('div', { class: 'pair' }, f2('place', 'Town'), f2('pin', 'PIN code', { inputmode: 'numeric', maxlength: 6 }), pick('State', 'state', [['', 'Pick one'], ...all], s.state)), f2('hours', 'Open hours', { placeholder: '8 am to 9 pm, closed on Thursday afternoon' }),
    h('fieldset', {}, h('legend', { class: 'small' }, 'Colour of the cloth'), h('div', { class: 'cloths' }, ['red', 'green', 'blue', 'plum', 'ink'].map(c => h('label', { class: 'cloth ' + c }, h('input', { type: 'radio', name: 'colour', value: c, checked: s.colour === c, 'aria-label': c, onchange: () => { document.documentElement.dataset.colour = c; } }))))),
    h('h2', {}, 'Delivery'), h('div', { class: 'pair' }, cash('fee', 'Charge in ₹'), cash('free_over', 'Free from ₹'), cash('min', 'Smallest order in ₹')), f2('cutoff', 'Rounds close how many minutes before', { inputmode: 'numeric' }),
    h('h2', {}, 'Bills and tax'), h('div', { class: 'pair' }, pick('GST', 'gst', [['none', 'Not registered'], ['composition', 'Composition'], ['regular', 'Regular']], s.gst), f2('gstin', 'GSTIN', { maxlength: 15 }), pick('Printer', 'paper', [[58, '58 mm roll'], [80, '80 mm roll'], [210, 'A4 page']], s.paper)),
    h('h2', {}, 'Bringing people back'), h('div', { class: 'pair' }, f2('points_pct', 'Points on each bill, in %', { inputmode: 'decimal' }, '0 switches points off.'), f2('ref_pct', 'Referral commission in %', { inputmode: 'decimal' }), f2('ref_orders', 'On the first … orders', { inputmode: 'numeric' })),
    h('details', { open: !!s.scale }, h('summary', {}, 'Labels from a weighing scale'), h('p', { class: 'sub' }, 'A scale that prints labels puts the item’s number and the weight, or the price, in the barcode. Give each loose item its number under Stock. Then a scan writes the line.'), h('div', { class: 'pair inner' }, pick('In the barcode is', 'scale', [['', 'Not used'], ['weight', 'the weight in grams'], ['price', 'the price, with paise']], s.scale), pick('It begins with', 'scale_flag', [21, 22, 23, 24, 25, 26, 27, 28, 29].map(v => [v, v]), s.scale_flag))),
    h('details', {}, h('summary', {}, 'The rest'), h('div', { class: 'pair inner' }, f2('haal', 'Haal Khata, month-day'), f2('evening', 'Evening summary at hour', { inputmode: 'numeric' }), f2('ai_daily', 'Photos and lists read by AI a day', { inputmode: 'numeric' }))), h('button', { class: 'go' }, 'Save'));
  const roles = { counter: 'counter: bills, orders, khata payments', rider: 'rider: deliveries only' };
  page(h1('More', out), h('div', { class: 'split' }, h('div', {}, form), h('div', {},
    h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, 'Para price'), btn('Start one', 'quiet strong', () => poolForm())), h('p', { class: 'sub' }, 'When the neighbourhood buys enough of one thing, everyone pays less, also those who bought before.'), h('ul', { class: 'rowlist' }, pools.filter(p => p.last >= desk.all.day).map(p => h('li', {}, h('div', {}, h('strong', {}, full(p)), h('p', { class: 'sub' }, p.done ? `Reached. ${money(p.price)} until ${shown(p.last)}` : `${much(p.have, p)} of ${much(p.need, p)} bought, then ${money(p.price)}, until ${shown(p.last)}`)), btn('Stop', 'quiet', b => confirm('Stop this offer? The normal price comes back.') && act('pool', { id: p.id, remove: true })(b)))))),
    h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, 'Coupons'), btn('New code', 'quiet strong', couponForm)), h('ul', { class: 'rowlist' }, coupons.map(c => h('li', {}, h('div', {}, h('strong', {}, c.code), h('p', { class: 'sub' }, [c.pct ? `${c.pct}% off` : `${money(c.off)} off`, c.min && `from ${money(c.min)}`, c.last && `until ${shown(c.last)}`, c.most && `first ${c.most} orders`].filter(Boolean).join(' · '))), btn('Stop', 'quiet', act('coupon', { code: c.code, remove: true })))))),
    h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, 'Who helps you'), btn('Add a helper', 'quiet strong', () => open('A helper', [field('Name', 'name', { required: true, maxlength: 30 }), h('fieldset', {}, h('legend', { class: 'small' }, 'What do they do?'), choices('role', [['counter', 'Counter: bills, orders, khata payments'], ['rider', 'Rider: sees and closes deliveries']], 'counter')), field('Their password', 'password', { type: 'text', required: true, minlength: 8, spellcheck: 'false' }, 'They sign in on this page with their name and this password.')], f => post('staff', f)))), h('p', { class: 'sub' }, 'A helper never sees your buying prices, profit or the drawer. Every bill carries the name of who wrote it.'), h('ul', { class: 'rowlist' }, staff.map(k => h('li', {}, h('div', {}, h('strong', {}, k.name), h('p', { class: 'sub' }, k.active ? roles[k.role] : 'stopped')), btn(k.active ? 'Stop' : 'Let in again', 'quiet', act('staff', { id: k.id, on: !k.active })))))),
    services(), phone, scaleBox(), h('section', { class: 'paper' }, h('h2', {}, 'For your counter'), qr(link, link), h('p', { class: 'sub' }, link), btn('Print the poster', 'tool', () => poster(link))), h('p', { class: 'sub' }, ai ? 'Reading photos with AI is on.' : 'Reading photos with AI is off. Typed lists still work.'))));
}

function poolForm() {
  open('A para price', [pickItem('item'), h('div', { class: 'pair' }, field('The lower price in ₹', 'price', { required: true, inputmode: 'decimal' }), field('When this many are bought', 'need', { required: true, inputmode: 'decimal' }), field('Until', 'last', { type: 'date', required: true, min: desk.all.day })), h('p', { class: 'sub' }, 'Those who already paid the normal price get the difference in their khata. Do not sell below what it costs you.')], f => { const i = item(f.item); if (i?.cost && f.price * 100 < i.cost && !confirm(`It costs you ${money(i.cost)}. Sell it for less?`)) return false; return post('pool', f); }, 'Start');
}
function couponForm() {
  open('A new code', [field('Code', 'code', { required: true, maxlength: 20, placeholder: 'PUJA10', autocapitalize: 'characters' }), h('div', { class: 'pair' }, field('Percent off', 'pct', { inputmode: 'decimal' }), field('or ₹ off', 'off', { inputmode: 'decimal' }), field('From a list of ₹', 'min', { inputmode: 'decimal' })), h('div', { class: 'pair' }, field('From day', 'first', { type: 'date' }), field('Until day', 'last', { type: 'date' }), field('Only the first … orders', 'most', { inputmode: 'numeric' })), h('p', { class: 'sub' }, 'Each family can use a code once.')], f => post('coupon', f));
}

function poster(link) {
  const p = h('div', { class: 'poster' }, h('h1', {}, desk.all.settings.name), h('p', { lang: 'bn' }, 'ফর্দ লিখুন, আমরা বাড়িতে পৌঁছে দেব'), h('p', {}, 'Write your list. We bring it home.'), qr(link, link), h('p', {}, desk.all.settings.phone));
  document.body.append(p);
  document.body.classList.add('posting');
  print();
  document.body.classList.remove('posting');
  p.remove();
}
