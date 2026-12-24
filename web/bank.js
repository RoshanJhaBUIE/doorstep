// Cheques and loans, and the three services of other companies.
import { h, api, money, plural, shown, sum, busy, toast } from './lib.js';
import { desk, page, h1, btn, field, pick, tick, open, post, act, choices, rupees, WAYS, long } from './desk.js';
import { tabs } from './goods.js';

const TABS = [['', 'Cheques'], ['loans', 'Loans']];

export async function bank(part = '') {
  const now = part === 'loans' ? part : '', all = await api('shop/bank'), nav = tabs('bank', TABS, now);
  const back = h('a', { class: 'back', href: '#/reports' }, '← Reports');
  return now ? loans(all.loans, nav, back) : cheques(all.cheques, nav, back);
}

// ---- cheques

const STATE = { in: { hand: 'with you', bank: 'at the bank', cleared: 'cleared', bounced: 'bounced', cancelled: 'given back' }, out: { hand: 'not cashed yet', cleared: 'cashed', bounced: 'bounced', cancelled: 'taken back' } };

function newCheque() {
  const { people, suppliers } = desk.all;
  open('Write a cheque', [h('fieldset', {}, h('legend', { class: 'small' }, 'Which way?'), choices('way', [['in', 'I got it'], ['out', 'I gave it']], 'in')), field('From or to whom', 'name', { required: true, maxlength: 60 }, 'For a family or a supplier, write it on their own page. Then their account moves too.'),
    h('div', { class: 'pair' }, field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal' }), field('Cheque number', 'no', { required: true, maxlength: 12 }), field('Bank', 'bank', { maxlength: 40 }), field('Date on it', 'day', { type: 'date', value: desk.all.day }))],
  f => {
    const same = f.way === 'in' ? people : suppliers;
    if (same.some(p => p.name.toLowerCase() === f.name.trim().toLowerCase()) && !confirm(`${f.name} has a page of their own. Written here, their account does not move. Continue?`)) return false;
    return post('cheque', { ...f, kind: 'other' });
  }, 'Write it down');
}

function cheque(x) {
  const go = (to, text, cls, sure) => btn(text, cls, b => (!sure || confirm(sure)) && act('cheque', { id: x.id, to })(b));
  const bounced = () => open(`Cheque ${x.no} bounced`, [h('p', {}, x.kind === 'other' ? 'No money moved.' : `${x.name} ${x.way === 'in' ? 'owes you' : 'is owed'} ${money(x.amount)} again.`), h('div', { class: 'pair' }, field('Bank charge, in ₹', 'fee', { inputmode: 'decimal' }), x.kind === 'customer' && field('Charge the family, in ₹', 'charge', { inputmode: 'decimal' }))], f => post('cheque', { id: x.id, to: 'bounced', ...f }), 'It bounced');
  const live = ['hand', 'bank'].includes(x.state), late = live && x.day <= desk.all.day;
  return h('li', { class: 'cheque' }, h('div', { class: 'head' }, h('strong', {}, x.name), h('b', {}, money(x.amount))), h('p', { class: x.state === 'bounced' || (late && x.state === 'hand' && x.way === 'in') ? 'warn' : 'sub' }, [`No. ${x.no}`, x.bank, !live ? shown(x.moved) : x.way === 'out' ? `dated ${shown(x.day)}` : x.state === 'bank' ? null : late ? 'can go to the bank now' : `can go to the bank from ${shown(x.day)}`, STATE[x.way][x.state]].filter(Boolean).join(' · ')),
    live && h('div', { class: 'row' }, [x.way === 'in' && x.state === 'hand' && go('bank', 'Taken to the bank', 'tool'), go('cleared', x.way === 'in' ? 'It cleared' : 'It was cashed', x.state === 'bank' || (x.way === 'out' && late) ? 'go' : 'tool', `Has ${money(x.amount)} moved on your bank account? This cannot be undone.`), btn('Bounced', 'quiet', bounced), x.state === 'hand' && go('cancelled', x.way === 'in' ? 'Give back' : 'Take back', 'quiet', 'The old due comes back. Continue?')]));
}

function cheques(all, nav, back) {
  const live = all.filter(x => ['hand', 'bank'].includes(x.state)), done = all.filter(x => !live.includes(x)), got = live.filter(x => x.way === 'in'), gave = live.filter(x => x.way === 'out');
  const part = (title, list, none) => h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, title), list.length > 0 && h('b', {}, money(sum(list, x => x.amount)))), list.length ? h('ul', { class: 'rowlist' }, list.map(cheque)) : h('p', { class: 'sub' }, none));
  page(back, h1('Cheques', btn('Write a cheque', 'tool', newCheque)), nav, h('p', { class: 'sub' }, 'A cheque lowers the khata on the day you get it. The money is in the bank only when it clears. If it bounces, the old due comes back by itself.'),
    h('div', { class: 'split' }, h('div', {}, part('You got', got, 'No open cheque. When a family pays by cheque, write it on their page with “They paid”.')), h('div', {}, part('You gave', gave, 'No open cheque. Pay a supplier with “I paid” and pick Cheque.'))),
    done.length > 0 && h('section', { class: 'paper' }, h('h2', {}, 'Done'), long('rowlist', done.map(cheque), 10)));
}

// ---- loans

function newLoan() {
  open('A loan', [field('Who lent it', 'name', { required: true, maxlength: 60, placeholder: 'SBI Mudra' }), tick('An old loan. Write only what is left to pay.', 'old'),
    h('div', { class: 'pair' }, field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal' }), field('Interest in % a year', 'rate', { required: true, inputmode: 'decimal' }), field('Months to pay it back', 'months', { inputmode: 'numeric' }), field('Or the instalment in ₹', 'emi', { inputmode: 'decimal' }, 'As the bank wrote it. Leave it empty and the app works it out.')),
    h('div', { class: 'pair' }, field('Date taken (old loan: last paid)', 'start', { type: 'date', value: desk.all.day, max: desk.all.day }), pick('The money went to', 'way', WAYS.filter(([w]) => w !== 'card'), 'bank'))], f => post('loan', { ...f, old: !!f.old }), 'Write it down');
}

function loan(x) {
  const paid = () => open(`Paid to ${x.name}`, [h('div', { class: 'pair' }, field('Paid in ₹', 'amount', { required: true, inputmode: 'decimal', value: rupees(x.pay) }), field('Of that, interest in ₹', 'interest', { inputmode: 'decimal', value: rupees(x.part) }, 'Worked out for one month. The bank’s statement is right when it says something else. Write 0 when you pay back extra.')), choices('way', WAYS.filter(([w]) => w !== 'card'), 'bank')], f => post('loan', { do: 'pay', id: x.id, ...f }), 'I have paid it');
  const share = h('i', {});
  share.style.width = `${Math.round(100 * (x.amount - x.left) / x.amount)}%`;
  return h('section', { class: 'paper' }, h('div', { class: 'head' }, h('h2', {}, x.name), x.left > 0 ? btn('I paid', 'go', paid) : h('span', { class: 'tag' }, 'Paid back')),
    h('p', { class: 'owed' }, money(x.left)), h('div', { class: 'meter', role: 'img', 'aria-label': `${money(x.amount - x.left)} of ${money(x.amount)} paid back` }, share),
    h('p', { class: 'sub' }, [`of ${money(x.amount)}`, `${x.rate}% a year`, x.emi > 0 && `${money(x.emi)} a month`, x.next && x.emi > 0 && `next on ${shown(x.next)}`, x.interest > 0 && `${money(x.interest)} interest so far`].filter(Boolean).join(' · ')),
    x.pays.length > 0 && h('details', {}, h('summary', {}, plural(x.pays.length, 'payment')), h('ul', { class: 'ledger' }, x.pays.map(p => h('li', {}, shown(p.t), h('span', {}, p.interest ? `${money(p.interest)} of it interest` : ''), h('b', {}, money(p.principal + p.interest)))))));
}

function loans(all, nav, back) {
  page(back, h1('Loans', btn('Write in a loan', 'go', newLoan)), nav, h('div', { class: 'stats' }, h('p', {}, h('b', {}, money(sum(all, x => x.left))), h('span', {}, 'still to pay back'))), all.length ? h('div', { class: 'cards' }, all.map(loan)) : h('p', { class: 'sub' }, 'A loan is not income. The app keeps what is left, splits each payment into loan and interest, and counts only the interest as a cost.'));
}

// ---- services, on the page More

const TEXTS = { accepted: ['When you accept an order', 'Your order ##VAR2## is being packed. ##VAR1##'], out: ['When it leaves', 'Your order ##VAR2## is on its way. To pay: ##VAR3##. ##VAR1##'], due: ['Khata reminder', 'Your khata shows ##VAR2##. Please pay when it suits you. ##VAR1##'] };
const SERVICES = {
  razorpay: ['Card and online payment', 'Razorpay', 'Customers pay an order by card, UPI or bank on Razorpay’s own page. The app asks Razorpay whether the money came and writes it down. They keep a fee.', x => h('div', { class: 'pair' }, field('Key id', 'user', { required: true, value: x.user, spellcheck: 'false', placeholder: 'rzp_live_…' }), secret('Key secret', x))],
  msg91: ['SMS', 'MSG91', 'In India every SMS text must be registered first (DLT). Register these texts, add them at MSG91, and write the template numbers here. What you leave empty is not sent.', x => [secret('Auth key', x), Object.entries(TEXTS).map(([k, [when, text]]) => field(when, k, { value: x.sms?.[k] ?? '', spellcheck: 'false', placeholder: 'template number' }, text))]],
  shiprocket: ['Couriers', 'Shiprocket', 'Compare couriers and book one for an order far away. Booking takes money from your Shiprocket wallet: when you fill the wallet, write that down as money spent. Without it, you can write in any courier by hand.', x => [h('div', { class: 'pair' }, field('E-mail of the API user', 'user', { type: 'email', required: true, value: x.user, spellcheck: 'false' }), secret('Password', x)), field('Pickup place', 'pickup', { required: true, value: x.pickup }, 'Its short name, as in your Shiprocket account.')]] };
const secret = (label, x) => field(label, 'password', { type: 'password', autocomplete: 'new-password', required: !x.on, placeholder: x.on ? 'saved, leave empty to keep it' : '' });

export function services() {
  const now = desk.all.services;
  return h('section', { class: 'paper' }, h('h2', {}, 'Connected services'), h('p', { class: 'sub' }, 'Each needs your own account with that company. The keys stay on the server and are never shown again.'), h('ul', { class: 'rowlist' }, Object.entries(SERVICES).map(([name, [title, who, about, form]]) => {
    const x = now[name], set = () => open(title, [h('p', { class: 'sub' }, about), form(x)], async f => { await post('service', { name, ...f }); toast('Saved.'); }, 'Switch it on', x.on && (() => post('service', { name, remove: true })));
    const b = btn(x.on ? 'Change' : 'Set up', 'quiet strong', set);
    b.setAttribute('aria-label', `${x.on ? 'Change' : 'Set up'}: ${title}`);
    return h('li', {}, h('div', {}, h('strong', {}, title), h('p', { class: 'sub' }, `${who} · ${x.on ? 'on' : 'off'}`)), b);
  })));
}

// ---- the parcel of one order

export async function courier(o, states, refresh) {
  const p = await api('shop/person?id=' + o.customer), s = desk.all.settings, home = s.gstin.slice(0, 2) || s.state;
  const where = () => [h('div', { class: 'pair' }, field('Town', 'place', { required: true, maxlength: 30, value: p.place }), field('PIN code', 'pin', { required: true, inputmode: 'numeric', maxlength: 6, value: p.pin }), pick('State', 'state', states, p.state || home)), h('div', { class: 'pair' }, field('Weight in kg', 'weight', { required: true, inputmode: 'decimal' }), field('Long, cm', 'long', { inputmode: 'numeric', value: 20 }), field('Wide, cm', 'wide', { inputmode: 'numeric', value: 15 }), field('High, cm', 'high', { inputmode: 'numeric', value: 10 }))];
  const hand = () => open(`Order ${o.id}: by courier`, [h('p', { class: 'sub' }, 'Write what stands on the receipt. The family sees it on their order.'), h('div', { class: 'pair' }, field('Courier', 'courier', { required: true, list: 'couriers', maxlength: 40 }), field('Number', 'awb', { required: true, maxlength: 40, spellcheck: 'false' })), h('datalist', { id: 'couriers' }, ['India Post', 'DTDC', 'Delhivery', 'Blue Dart', 'Professional Couriers'].map(v => h('option', { value: v }))), field('Link to follow it', 'link', { type: 'url', maxlength: 300, placeholder: 'https://' })], f => post('parcel', { do: 'hand', id: o.id, ...f }), 'It is on its way');
  if (!desk.all.services.shiprocket.on) return hand();
  const form = open(`Order ${o.id}: by courier`, [h('p', { class: 'sub' }, o.address), where()], async f => {
    const got = await post('parcel', { do: 'prices', id: o.id, ...f });
    open('Which courier?', [got.cod && h('p', { class: 'sub' }, 'They collect the cash at the door.'), choices('courier', got.list.map(x => [x.id, `${x.name}, ${money(x.rate)}${x.days ? `, about ${plural(+x.days, 'day')}` : ''}`]), got.list[0].id), h('p', { class: 'sub' }, 'Booking takes this amount from your Shiprocket wallet.')],
      async g => { const done = await post('parcel', { do: 'book', id: o.id, ...f, courier: +g.courier, rate: got.list.find(x => x.id === +g.courier).rate / 100 }); toast(`${done.awb}. ${done.said}`); await refresh?.(); }, 'Book it');
    return false;
  }, 'Compare prices');
  form.querySelector('.row.end').prepend(btn('Write one by hand', 'quiet strong', b => busy(b, async () => hand())));
}
