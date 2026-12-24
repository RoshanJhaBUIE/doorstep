// People: the families and their khata, whom to write to, suppliers, and those who refer others.
import { h, api, money, plural, shown, whatsapp, sms, place, sum, busy, toast } from './lib.js';
import { desk, page, h1, btn, field, open, post, act, item, much, long, choices, rupees, pick, WAYS, DAYS, byWay, states, owner } from './desk.js';
import { bill, oldBill } from './slip.js';
import { delivery, tabs } from './goods.js';

const TABS = [['', 'Families'], ['write', 'Write to'], ['suppliers', 'Suppliers'], ['referrals', 'Referrals']];

export async function people(part = '', id) {
  if (/^\d+$/.test(part)) return person(part);
  if (part === 'suppliers' && id) return supplier(id);
  const now = TABS.some(([k]) => k === part) ? part : '';
  ({ '': families, write, suppliers, referrals }[now])(tabs('people', owner() ? TABS : TABS.slice(0, 2), now));
}

function families(nav) {
  const all = desk.all.people, ul = h('ul', { class: 'rowlist' }), fill = q => ul.replaceChildren(...all.filter(p => !q || `${p.name} ${p.phone} ${p.address}`.toLowerCase().includes(q)).slice(0, 200).map(p => h('li', {}, h('a', { class: 'rowbtn', href: '#/people/' + p.id }, h('span', {}, h('strong', {}, p.name), h('span', { class: 'sub' }, `${plural(p.orders, 'bill')}${p.last ? ` · last ${shown(p.last)}` : ''}`))), p.due > 0 ? h('b', { class: 'meant' }, `${money(p.due)} due`) : p.due < 0 ? h('b', { class: 'sub' }, `${money(-p.due)} ahead`) : null)));
  fill('');
  page(h1('People', btn('Add a family', 'go', () => open('A family', [field('Name', 'name', { required: true, maxlength: 60 }), field('Mobile number', 'phone', { type: 'tel', inputmode: 'numeric' }), field('Address', 'address', { maxlength: 300 }), field('They owe from before, in ₹', 'due', { inputmode: 'decimal' })], async f => { const r = await post('person/add', f); location.hash = '#/people/' + r.id; }, 'Write them in'))), nav,
    h('div', { class: 'stats' }, h('p', {}, h('b', {}, String(all.length)), h('span', {}, 'families')), h('p', {}, h('b', {}, money(sum(all, p => Math.max(0, p.due)))), h('span', {}, 'open in khata'))),
    h('section', { class: 'paper' }, h('input', { type: 'search', 'aria-label': 'Find a family', placeholder: 'Find a family…', oninput: e => fill(e.target.value.trim().toLowerCase()) }), all.length ? ul : h('p', { class: 'sub' }, 'Families appear here with their first order, or you write them in from your old khata.')));
}

async function person(id) {
  const p = await api('shop/person?id=' + id), me = owner(), link = place('#/hello/' + p.token);
  const amount = (title, what) => () => open(title, [field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal', value: what === 'paid' && p.due > 0 ? p.due / 100 : what === 'refund' ? -p.due / 100 : '' }), what === 'paid' ? byWay(WAYS.slice(0, 3), 'cash') : what === 'refund' && choices('way', WAYS, 'cash')], f => post('person', { do: what, id: p.id, ...f }));
  const details = async () => { const all = await states(); open('Their details', [field('Name', 'name', { required: true, value: p.name, maxlength: 60 }), field('Mobile number', 'phone', { type: 'tel', value: p.phone ?? '' }), field('Address', 'address', { value: p.address ?? '', maxlength: 300 }), h('div', { class: 'pair' }, field('Khata limit in ₹', 'cap', { inputmode: 'decimal', value: rupees(p.cap) }, 'Empty means no limit.'), field('GSTIN', 'gstin', { value: p.gstin ?? '', maxlength: 15 }, 'Only if they are a business.')), h('details', { open: !!(p.gstin || p.pin) }, h('summary', {}, 'For couriers and tax papers'), h('div', { class: 'pair inner' }, field('Town', 'place', { value: p.place, maxlength: 30 }), field('PIN code', 'pin', { value: p.pin, inputmode: 'numeric', maxlength: 6 }), pick('State', 'state', [['', 'As the shop'], ...all], p.state)))], f => post('person', { do: 'details', id: p.id, ...f })); };
  page(h('a', { class: 'back', href: '#/people' }, '← People'), h1(p.name, btn('New bill', 'go', () => bill({ who: p.id })), p.phone && h('a', { class: 'tool', href: 'tel:+91' + p.phone }, 'Call'), p.phone && h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: whatsapp(p.phone, `${desk.all.settings.name}: ${link}`) }, 'Send their page')),
    p.stranger && h('p', { class: 'notice' }, 'Someone also ordered with this number from another phone. Call the family. If it was them, make a new page link below and send that one.'),
    h('p', { class: 'sub' }, [p.phone, p.address, p.ref && `came through ${p.ref}`, p.remind ? 'wants reminders' : 'no reminders', p.points > 0 && `${money(p.points)} in points`].filter(Boolean).join(' · ')),
    h('div', { class: 'split' }, h('div', {},
      h('section', { class: 'paper' }, h('h2', {}, 'Khata'), h('p', { class: 'owed' }, p.due < 0 ? `${money(-p.due)} ahead` : money(p.due)), h('div', { class: 'row' }, btn('They paid', 'go', amount('They paid', 'paid')), p.due > 0 && p.phone && h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: whatsapp(p.phone, letter({ ...p, kind: 'due' })) }, 'Remind them'), p.due > 0 && p.phone && (desk.all.services.msg91.sms?.due ? btn('Send an SMS', 'quiet strong', b => busy(b, async () => { await post('remind', { id: p.id }); toast('The SMS is sent.'); })) : h('a', { class: 'quiet strong', href: sms(p.phone, letter({ ...p, kind: 'due' })) }, 'SMS')), me && p.due < 0 && btn('Give money back', 'quiet strong', amount('Give money back', 'refund')), me && btn('Add an old due', 'quiet strong', amount('Add an old due', 'due'))), me && h('label', { class: 'tick' }, h('input', { type: 'checkbox', checked: !!p.credit, onchange: e => act('person', { do: 'credit', id: p.id, on: e.target.checked })(e.target) }), h('span', {}, 'This family may buy on khata', p.cap > 0 && `, up to ${money(p.cap)}`)), long('ledger', p.ledger.map(l => h('li', {}, shown(l.t), h('span', {}, { order: 'Bill', paid: 'Paid', due: 'Old due', return: 'Came back', para: 'Para price', online: 'Paid online', prepaid: 'Order, paid before', refund: 'Given back', cheque: 'Cheque', bounced: 'Cheque came back', charge: 'Charge for the cheque' }[l.what]), h('b', { class: l.amount < 0 ? 'in' : null }, money(Math.abs(l.amount))))))),
      h('section', { class: 'paper' }, h('h2', {}, 'Bills'), long('rowlist', p.orders.map(o => h('li', {}, h('button', { type: 'button', class: 'rowbtn', onclick: () => busy(null, () => oldBill(o.id)) }, h('span', {}, h('strong', {}, shown(o.created)), h('span', { class: 'sub' }, o.lines.map(l => `${l.name} × ${much(l.qty, l)}`).join(', ')))), h('b', {}, money(o.due))))))),
    h('div', {}, h('section', { class: 'paper' }, h('h2', {}, 'Buys again and again'), p.habits.length ? h('ul', { class: 'rowlist' }, p.habits.map(x => h('li', {}, h('div', {}, h('strong', {}, x.name), h('p', { class: 'sub' }, `every ${plural(x.every, 'day')}`)), h('span', { class: x.days <= 2 ? 'warn' : 'meant' }, x.days < 0 ? `${plural(-x.days, 'day')} late` : x.days ? `in ${plural(x.days, 'day')}` : 'today')))) : h('p', { class: 'sub' }, 'Known after three bills with the same item.')),
      p.standing.length > 0 && h('section', { class: 'paper' }, h('h2', {}, 'Standing orders'), h('ul', { class: 'rowlist' }, p.standing.map(s => h('li', {}, h('div', {}, h('strong', {}, `${s.name} × ${much(s.qty, item(s.item) ?? s)}`), h('p', { class: 'sub' }, s.days.length === 7 ? 'every day' : [...s.days].map(d => DAYS[d]).join(', '), s.away && `, away until ${shown(s.away)}`)))))),
      p.meds.length > 0 && h('section', { class: 'paper' }, h('h2', {}, 'Medicines at home'), h('ul', { class: 'rowlist' }, p.meds.map(m => h('li', {}, m.name, h('span', { class: m.days < 31 ? 'warn' : 'meant' }, shown(m.expiry)))))),
      me && h('div', { class: 'row' }, btn('Change details', 'quiet strong', details), btn('Make a new page link', 'quiet strong', b => confirm('Use this when they lost their phone. The old link stops working. Continue?') && act('person', { do: 'newlink', id: p.id }, 'Now send them the new link.')(b)), btn('Take them out of the book', 'quiet', b => confirm('Their name, number and address are erased. The bills stay without a name. This cannot be undone. Continue?') && busy(b, async () => { await post('person', { do: 'forget', id: p.id }); location.hash = '#/people'; await desk.refresh(); }))))));
}

// ---- whom to write to

function letter(p) {
  const name = p.name.split(' ')[0], shop = desk.all.settings.name, u = place('#/hello/' + p.token), due = p.due ? money(p.due) : '';
  const L = {
    en: { med: `Hello ${name}, your ${p.what} ${p.days < 0 ? 'has expired. Please do not use it.' : `expires in ${p.days} days.`} Shall we send a new one?`, back: `Hello ${name}, ${p.what} is back in the shop. Shall we send it?`, low: `Hello ${name}, you may be running low on: ${p.what}. Shall we send them?`, quiet: `Hello ${name}, we have not seen you for a while. Is everything all right? Send us your list any time.`, first: `Hello ${name}, thank you for your first order. Was everything as you wanted?`, due: `Hello ${name}, your khata shows ${due}. Please pay when it suits you.`, haal: `Hello ${name}, please join us for Haal Khata on ${p.day && shown(p.day)}. Sweets are waiting.${p.due > 0 ? ` Your khata shows ${due}.` : ''}` },
    bn: { med: `নমস্কার ${name}, আপনার ${p.what} ${p.days < 0 ? 'এর মেয়াদ শেষ। দয়া করে আর ব্যবহার করবেন না।' : `এর মেয়াদ আর ${p.days} দিন।`} নতুন একটা পাঠাব?`, back: `নমস্কার ${name}, ${p.what} আবার দোকানে এসেছে। পাঠিয়ে দেব?`, low: `নমস্কার ${name}, এগুলো হয়তো ফুরিয়ে আসছে: ${p.what}। পাঠিয়ে দেব?`, quiet: `নমস্কার ${name}, অনেক দিন আপনার খবর নেই। সব ভালো তো? যখন খুশি ফর্দ পাঠাবেন।`, first: `নমস্কার ${name}, প্রথম অর্ডারের জন্য ধন্যবাদ। সব ঠিকঠাক পেয়েছেন তো?`, due: `নমস্কার ${name}, আপনার খাতায় ${due} বাকি আছে। সুবিধামতো দিয়ে দেবেন।`, haal: `নমস্কার ${name}, ${p.day && shown(p.day, 'bn')} আমাদের হালখাতায় আপনার নিমন্ত্রণ। মিষ্টিমুখ করে যাবেন।${p.due > 0 ? ` খাতায় ${due} বাকি আছে।` : ''}` },
    hi: { med: `नमस्ते ${name}, आपकी ${p.what} ${p.days < 0 ? 'एक्सपायर हो चुकी है। कृपया इस्तेमाल न करें।' : `${p.days} दिन में एक्सपायर होगी।`} नई भेज दें?`, back: `नमस्ते ${name}, ${p.what} फिर दुकान में आ गया है। भेज दें?`, low: `नमस्ते ${name}, शायद ये ख़त्म हो रहे हैं: ${p.what}। भेज दें?`, quiet: `नमस्ते ${name}, काफ़ी दिनों से आपसे बात नहीं हुई। सब ठीक है न? जब चाहें लिस्ट भेजिए।`, first: `नमस्ते ${name}, पहले ऑर्डर के लिए धन्यवाद। सब ठीक मिला?`, due: `नमस्ते ${name}, आपके खाते में ${due} बाक़ी है। सुविधा से दे दीजिएगा।`, haal: `नमस्ते ${name}, ${p.day && shown(p.day, 'hi')} को हमारे हालखाता में आपका न्योता है। मिठाई ज़रूर खाइएगा।${p.due > 0 ? ` खाते में ${due} बाक़ी है।` : ''}` },
  }[p.lang ?? 'en'];
  return `${L[p.kind]}\n${['med', 'back', 'low', 'quiet'].includes(p.kind) ? u + '\n' : ''}${shop}`;
}
const WHY = { med: p => p.days < 0 ? `${p.what} has expired` : `${p.what} expires in ${plural(p.days, 'day')}`, back: p => `Waited for ${p.what}, it is here again`, haal: () => 'Invite to Haal Khata', low: p => `Running low: ${p.what}`, due: p => `${money(p.due)} due for ${plural(p.days, 'day')}`, quiet: p => `No order for ${plural(p.days, 'day')}`, first: () => 'First order just delivered' };

function write(nav) {
  const { after, people: all, settings: s } = desk.all;
  const nudge = p => { const text = letter(p), done = act('person', { do: 'nudged', id: p.customer, kind: p.kind }); return h('li', {}, h('div', {}, h('strong', {}, p.name), h('p', { class: 'meant' }, WHY[p.kind](p))), h('p', { class: 'draft', lang: p.lang }, text), h('div', { class: 'row' }, h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: whatsapp(p.phone, text) }, 'WhatsApp'), btn('Sent', 'quiet strong', done), btn('Not now', 'quiet', done))); };
  const wants = all.filter(p => p.remind && p.phone), text = h('textarea', { rows: 3, 'aria-label': 'Your message', maxlength: 600 }, `Shubho Noboborsho from ${s.name}!`), ul = h('ul', { class: 'rowlist' });
  const fill = () => ul.replaceChildren(...wants.map(p => h('li', {}, p.name, h('a', { class: 'quiet strong', target: '_blank', rel: 'noopener', href: whatsapp(p.phone, text.value), onclick: e => e.currentTarget.replaceChildren('Opened') }, 'Send'))));
  text.addEventListener('input', fill);
  fill();
  page(h1('Whom to write to'), nav, h('section', { class: 'paper' }, h('h2', {}, 'Today'), after.length ? h('ul', { class: 'people' }, after.slice(0, 12).map(nudge)) : h('p', { class: 'sub' }, 'Nobody needs a message today. Families appear here when something runs low, a medicine is about to expire, a due gets old, or they have been away for a while.'), after.length > 12 && h('p', { class: 'sub' }, `${after.length - 12} more after these.`)),
    h('section', { class: 'paper' }, h('h2', {}, 'A greeting or an offer'), h('p', { class: 'sub' }, `For the ${plural(wants.length, 'family', 'families')} who asked for messages. WhatsApp opens for each one, and you press send.`), text, ul));
}

// ---- suppliers

const makerForm = (s = {}) => open(s.id ? s.name : 'A supplier', [field('Name', 'name', { required: true, value: s.name ?? '', maxlength: 80 }), h('div', { class: 'pair' }, field('Phone', 'phone', { type: 'tel', value: s.phone ?? '' }), field('GSTIN', 'gstin', { value: s.gstin ?? '', maxlength: 15 })), !s.id && field('You owe from before, in ₹', 'due', { inputmode: 'decimal' })], f => post('supplier', { ...f, id: s.id }));

function suppliers(nav) {
  const all = desk.all.suppliers;
  page(h1('Suppliers', btn('A delivery came', 'go', () => delivery()), btn('Add a supplier', 'tool', () => makerForm())), nav, h('div', { class: 'stats' }, h('p', {}, h('b', {}, money(sum(all, s => Math.max(0, s.due)))), h('span', {}, 'you owe'))),
    all.length ? h('section', { class: 'paper' }, h('ul', { class: 'rowlist' }, all.map(s => h('li', {}, h('a', { class: 'rowbtn', href: '#/people/suppliers/' + s.id }, h('span', {}, h('strong', {}, s.name), h('span', { class: 'sub' }, s.phone))), h('b', { class: 'meant' }, money(s.due)))))) : h('p', { class: 'sub' }, 'A supplier is written in with the first delivery.'));
}

async function supplier(id) {
  const s = await api('shop/supplier?id=' + id);
  const back = (p, l) => open(`Send ${l.name} back`, [field(l.per > 1 ? `How many ${l.unit}` : 'How many', 'qty', { required: true, inputmode: 'decimal', value: l.qty / l.per }), l.serials > 0 && field('Which serial numbers?', 'serials', { spellcheck: 'false' }, 'With commas. Empty when all of them go.')], f => post('purchase/back', { id: p.id, line: l.id, ...f }), 'It goes back');
  page(h('a', { class: 'back', href: '#/people/suppliers' }, '← Suppliers'), h1(s.name, btn('A delivery came', 'go', () => delivery({ supplier_id: s.id, supplier: s.name })), s.phone && h('a', { class: 'tool', href: 'tel:' + s.phone }, 'Call'), btn('Change', 'quiet strong', () => makerForm(s))),
    h('div', { class: 'split' }, h('div', {}, h('section', { class: 'paper' }, h('h2', {}, 'Bills'), long('rowlist', s.purchases.map(p => h('li', {}, h('details', {}, h('summary', {}, h('strong', {}, `${p.kind === 'return' ? 'Sent back ' : ''}${shown(p.day)}`), p.no && ` · ${p.no}`, p.due && h('span', { class: 'meant' }, ` pay by ${shown(p.due)}`)), h('ul', { class: 'inner' }, p.lines.map(l => h('li', { class: 'pickline' }, h('span', {}, `${l.name} ${l.unit} × ${l.qty / l.per}`), h('span', { class: 'row' }, h('b', {}, money(l.cost)), p.kind === 'bill' && btn('Send back', 'quiet', () => back(p, l))))))), h('b', {}, money(p.total))))))),
      h('div', {}, h('section', { class: 'paper' }, h('h2', {}, 'You owe'), h('p', { class: 'owed' }, money(s.due)), btn('I paid', 'go', () => open(`Paid to ${s.name}`, [field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal', value: s.due > 0 ? s.due / 100 : '' }), byWay(WAYS, 'bank')], f => post('supplier', { do: 'pay', id: s.id, ...f }), 'Write it down')), long('ledger', s.ledger.map(l => h('li', {}, shown(l.t), h('span', {}, { bill: 'Bill', paid: 'Paid', due: 'From before', return: 'Sent back', cheque: 'Cheque', bounced: 'Cheque came back' }[l.what]), h('b', { class: l.amount < 0 ? 'in' : null }, money(Math.abs(l.amount))))))))));
}

// ---- referrals

function referrals(nav) {
  const { affiliates: all, settings: s } = desk.all, owe = sum(all, a => a.earned - a.paid);
  page(h1('Referrals', btn('Add a person', 'go', () => open('Someone who refers customers', [field('Name', 'name', { required: true }), field('Mobile number', 'phone', { type: 'tel', inputmode: 'numeric', required: true }), field('UPI ID', 'upi', { spellcheck: 'false' })], f => post('affiliate', { ...f, do: 'add' }), 'Give them a code'))), nav,
    h('p', { class: 'sub' }, `A referrer earns a part of the first ${s.ref_orders} delivered orders of every family who is new to the shop and uses their code. New referrers get ${s.ref_pct}%. You change both under More.`),
    h('div', { class: 'stats' }, h('p', {}, h('b', {}, String(sum(all, a => a.people))), h('span', {}, 'families brought')), h('p', {}, h('b', {}, money(owe)), h('span', {}, 'you still owe'))),
    all.length ? h('div', { class: 'cards' }, all.map(a => {
      const left = a.earned - a.paid, link = place('#/earn/' + a.token);
      return h('article', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, a.name), h('span', { class: a.status === 'waiting' ? 'tag hot' : 'tag' }, { waiting: 'Asks to join', active: a.code, stopped: 'Stopped' }[a.status])),
        h('p', {}, `${plural(a.people, 'family', 'families')}, ${plural(a.orders, 'order')}. Earned ${money(a.earned)}, paid ${money(a.paid)}.`), h('p', { class: 'sub' }, [a.phone, a.upi, a.pct + '%'].filter(Boolean).join(' · ')),
        h('div', { class: 'row' }, a.status === 'waiting' && btn('Say yes', 'go', act('affiliate', { do: 'status', id: a.id, on: true })), left > 0 && btn(`Pay ${money(left)}`, 'go', () => open(`Pay ${a.name}`, [h('p', {}, `Send it ${a.upi ? `to ${a.upi} ` : ''}yourself, by UPI or cash. Then write it down here.`), field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal', value: left / 100 }), choices('way', WAYS, 'upi')], f => post('affiliate', { do: 'pay', id: a.id, ...f }), 'I have paid it')),
          h('a', { class: 'quiet strong', target: '_blank', rel: 'noopener', href: whatsapp(a.phone, `${s.name}: ${link}`) }, 'Send their page'), btn('Change %', 'quiet strong', () => open(a.name, field('Commission in percent', 'pct', { required: true, inputmode: 'decimal', value: a.pct }), f => post('affiliate', { do: 'pct', id: a.id, pct: f.pct }))), a.status !== 'waiting' && btn(a.status === 'active' ? 'Stop' : 'Start again', 'quiet', act('affiliate', { do: 'status', id: a.id, on: a.status !== 'active' }))));
    })) : h('p', { class: 'sub' }, 'Nobody refers customers yet. People can ask for a code on the Refer page, or you add them here.'));
}
