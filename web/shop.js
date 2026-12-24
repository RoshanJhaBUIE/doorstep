// The shop's side is one book. This file is its cover, today's page and the pen; the other pages are in goods.js, people.js and office.js.
import { $, h, api, toast, busy, money, plural, keep, offline, forgetAll, svg, sum, cloth } from './lib.js';
import { desk, main, sheet, route, page, btn, h1, field, post, item, full, waiting, show, owner, leave } from './desk.js';
import { pen, oldBill, spend } from './slip.js';
import { stock, countSlip } from './goods.js';
import { people } from './people.js';
import { orders, reports, more } from './office.js';
import { bank } from './bank.js';

let dirty = false, seen = null, last = null, drawn = 0;
const open_ = () => desk.all.orders.filter(o => ['new', 'asking'].includes(o.status)).length;

// ---- the page of a day

const longDay = d => new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(d));
const turn = (d, n) => { const x = new Date(d); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
const at = t => new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' }).format(new Date(t * 1000));
const FROM = { cash: 'cash', upi: 'UPI', card: 'card', bank: 'bank', khata: 'khata' };

const line = (t, text, note, amount, go, cls) => h('li', { class: cls }, h(go ? 'button' : 'div', { type: go ? 'button' : null, class: 'entry', onclick: go }, h('time', {}, at(t)), h('span', { class: 'what' }, h('strong', {}, text), note && h('span', {}, note)), h('b', { class: 'amount' }, amount)));

// The newest lines stand at the bottom, next to the pen. Older ones fold away.
function lines(list, empty) {
  const ul = h('ul', { class: 'entries' }), few = Math.max(4, Math.min(12, Math.floor((innerHeight - (innerWidth > 960 ? 480 : 600)) / 50)));      // so that the total is on the first screen
  const fill = everything => ul.replaceChildren(...(list.length > few && !everything ? [h('li', { class: 'fold' }, btn(`${plural(list.length - few, 'earlier line')}`, 'quiet strong', () => fill(true)))] : []), ...(everything ? list : list.slice(-few)));
  fill(false);
  if (!list.length) ul.append(h('li', { class: 'blank' }, empty));
  return ul;
}

async function book(day) {
  const all = desk.all, now = all.day, d = await api('shop/day' + (day ? '?day=' + day : '')), mine = d.day === now, me = owner(), n = ++drawn;
  const sold = sum(d.sales.filter(s => s.kind !== 'estimate' && s.status !== 'cancelled'), s => s.due);
  const came = [...d.sales.map(s => [s.t, line(s.t, s.name || s.what || 'Sale', [s.kind === 'estimate' ? 'estimate' : s.kind === 'return' ? 'came back' : s.name && s.what, s.n > 3 && `+${s.n - 3} more`, s.status === 'cancelled' ? 'cancelled' : FROM[s.pay]].filter(Boolean).join(' · '), money(s.due), () => oldBill(s.id), s.status === 'cancelled' ? 'gone' : null)]),
    ...d.money.filter(m => m.amount > 0 && m.what !== 'move').map(m => [m.t, line(m.t, { khata: `${m.who} paid`, income: m.who, own: 'Put in by you' }[m.what] ?? m.who, [m.note, FROM[m.way]].filter(Boolean).join(' · '), money(m.amount), null, 'in')])].sort((a, b) => a[0] - b[0]).map(x => x[1]);
  const atOnce = b => d.money.some(m => m.what === 'supplier' && m.ref === b.supplier && m.t === b.t && -m.amount === b.total);          // bought and paid in one go: one line
  const went = [...d.money.filter(m => m.amount < 0).map(m => [m.t, line(m.t, { supplier: m.who, own: 'Taken home', move: `Moved ${m.who}`, referral: `${m.who}, referrals` }[m.what] ?? m.who, [m.note, FROM[m.way]].filter(Boolean).join(' · '), money(-m.amount))]),
    ...d.bought.filter(b => !atOnce(b)).map(b => [b.t, line(b.t, b.name, b.kind === 'return' ? 'goods sent back' : 'goods came in, on their bill', money(b.total), () => { location.hash = '#/people/suppliers/' + b.supplier; }, 'owed')])].sort((a, b) => a[0] - b[0]).map(x => x[1]);
  const paidOut = sum(d.money.filter(m => m.amount < 0 && m.what !== 'move'), m => -m.amount);
  if (n !== drawn) return;            // another page was opened while this one was on its way
  page(
    h('header', { class: 'date' }, me && h('a', { class: 'turn', href: '#/book/' + turn(d.day, -1), 'aria-label': 'The day before' }, svg('left')), h('h1', { tabindex: -1 }, longDay(d.day)), me && (mine ? null : h('a', { class: 'turn', href: turn(d.day, 1) === now ? '#/book' : '#/book/' + turn(d.day, 1), 'aria-label': 'The next day' }, svg('right'))),
      me && h('input', { type: 'date', class: 'jump', 'aria-label': 'Go to a day', value: d.day, max: now, onchange: e => { if (e.target.value) location.hash = '#/book/' + e.target.value; } })),
    mine && !all.items.length ? start() : mine && slips(),
    h('div', { class: me ? 'spread' : 'spread one' },
      h('section', { class: 'leaf' }, h('h2', {}, 'Came in'), lines(came, mine ? 'Nothing sold yet today. Write the first line below.' : 'Nothing was written on this day.'),
        h('div', { class: 'sumline' }, h('span', {}, 'Sold'), h('b', {}, money(sold))), me && h('p', { class: 'split3' }, [['Cash', d.got.cash], ['UPI', d.got.upi], ['Card', d.got.card], ['Khata', d.khata]].filter(x => x[1]).map(([k, v]) => h('span', {}, k, ' ', h('b', {}, money(v)))))),
      me && h('section', { class: 'leaf' }, h('h2', {}, 'Went out'), lines(went, 'No money went out.'),
        h('div', { class: 'sumline' }, h('span', {}, 'Paid out'), h('b', {}, money(paidOut))), d.closed ? h('p', { class: d.closed.gap ? 'closed off' : 'closed' }, `Drawer counted at ${at(d.closed.t)}: ${money(d.closed.real)}. `, h('b', {}, d.closed.gap ? `${money(Math.abs(d.closed.gap))} ${d.closed.gap < 0 ? 'short' : 'over'}` : 'It matched.')) : null,
        mine && h('div', { class: 'drawer' }, h('p', {}, h('span', {}, 'In the drawer now'), h('b', {}, money(d.drawer))), h('div', { class: 'row' }, btn('Count and close', 'tool', () => close(d.drawer)), btn('Money out', 'quiet strong', () => spend()), btn('Move money', 'quiet strong', move), h('a', { class: 'quiet strong', href: '#/bank' }, 'Cheques'))))),
    me && mine && ahead());
}

function start() {
  return h('section', { class: 'paper begin' }, h('h2', {}, 'A new book'), h('p', {}, 'Bring in your items first. After that, one written line makes a bill.'), h('div', { class: 'row' }, h('a', { class: 'go', href: '#/stock' }, 'Bring in items'), h('a', { class: 'quiet strong', href: '#/more' }, 'Write the shop’s details')));
}

function slips() {
  const all = desk.all, me = owner(), trouble = all.orders.filter(o => o.trouble).length, near = all.expiring.filter(b => b.days <= (item(b.item)?.fresh ? 0 : 30)).length, wait = waiting.all().length, refused = keep.get('refused', []);
  const slip = (n, text, go, cls) => n > 0 && h(typeof go === 'string' ? 'a' : 'button', { class: 'note ' + (cls ?? ''), ...(typeof go === 'string' ? { href: go } : { type: 'button', onclick: go }) }, h('b', {}, String(n)), h('span', {}, text));
  const list = [slip(open_(), open_() === 1 ? 'order waits for you' : 'orders wait for you', '#/orders', 'hot'), slip(trouble, trouble === 1 ? 'family is not happy' : 'families are not happy', '#/orders', 'hot'),
    slip(wait, 'written without internet', () => busy(null, async () => { const n = await waiting.send(); toast(n ? `${plural(n, 'bill')} sent.` : 'Still no internet.', !n); await desk.refresh(); }), 'hot'),
    slip(refused.length, 'could not be sent', () => show(h('h2', { id: 'sheet-title' }, 'These bills were refused'), refused.map(b => h('p', {}, b.lines.map(l => l.name ?? full(item(l.item))).join(', '), h('br'), h('span', { class: 'warn' }, b.why))), h('div', { class: 'row end' }, btn('Clear the list', 'quiet', () => { keep.set('refused', []); sheet.close(); desk.draw(); }), btn('Close', 'go', () => sheet.close()))), 'hot'),
    slip(all.after.length, all.after.length === 1 ? 'family to write to' : 'families to write to', '#/people/write'), slip(near, 'expire within a month', '#/stock/expiry'), slip(all.count.length, 'to count today', countSlip), slip(all.cheques.length, all.cheques.length === 1 ? 'cheque for the bank' : 'cheques for the bank', '#/bank'), me && slip(all.reorder.length + all.tomorrow.length, 'to buy soon', '#/stock/buy')].filter(Boolean);
  return list.length > 0 && h('nav', { class: 'notes', 'aria-label': 'Waiting for you' }, list);
}

function close(has) {
  const notes = [500, 200, 100, 50, 20, 10, 1], form = h('form', { onsubmit: e => { e.preventDefault(); busy(form, async () => {
    const r = await post('close', { amount: form.elements.amount.value, note: form.elements.note.value });
    show(h('div', { class: 'slip done' }, h('div', { class: 'stamp', 'aria-hidden': 'true' }, 'Closed'), h('h2', { id: 'sheet-title' }, r.gap ? `${money(Math.abs(r.gap))} ${r.gap < 0 ? 'short' : 'over'}` : 'It matches'), h('p', {}, r.gap ? 'The difference is written in the book, so tomorrow starts right.' : 'The drawer and the book say the same.'), h('div', { class: 'row' }, btn('Good', 'go', () => sheet.close()))));
    await desk.refresh();
  }); } }, h('h2', { id: 'sheet-title' }, 'Count the drawer'), h('p', { class: 'sub' }, 'Count first. The book shows its number after that.'),
  h('div', { class: 'cash' }, notes.map(v => h('label', {}, h('span', {}, v === 1 ? 'Coins in ₹' : `₹${v} ×`), h('input', { inputmode: 'numeric', 'data-v': v, oninput: () => { form.elements.amount.value = sum([...form.querySelectorAll('[data-v]')], x => (+x.value || 0) * x.dataset.v) || ''; } })))), field('In the drawer, in ₹', 'amount', { required: true, inputmode: 'decimal' }), field('Note', 'note', { maxlength: 120 }), h('div', { class: 'row end' }, btn('Close', 'quiet', () => sheet.close()), h('button', { class: 'go' }, 'Compare with the book')));
  show(form);
}

function move() {
  import('./desk.js').then(({ open, choices, WAYS }) => open('Move money', [h('p', { class: 'sub' }, 'To the bank, into the drawer, or home.'), field('Amount in ₹', 'amount', { required: true, inputmode: 'decimal' }), h('fieldset', {}, h('legend', { class: 'small' }, 'From'), choices('way', WAYS, 'cash')), h('fieldset', {}, h('legend', { class: 'small' }, 'To'), choices('to', [...WAYS, ['own', 'Taken home']], 'bank')), h('details', {}, h('summary', {}, 'From card or online: their fee'), field('The company kept, in ₹', 'fee', { inputmode: 'decimal' }, 'Write what arrived above, and their fee here.'))],
    f => post('money', { ...f, what: f.to === 'own' ? 'own' : 'move' }), 'Move it'));
}

// Two weeks ahead: a line of what is left, and the days on which money must go out.
function ahead() {
  const box = h('section', { class: 'paper ahead', hidden: true });
  api('shop/ahead').then(({ days }) => {
    if (!days) return;
    const low = days.reduce((a, b) => (b.left < a.left ? b : a)), top = Math.max(1, ...days.map(d => Math.abs(d.left)));
    const day = d => new Intl.DateTimeFormat('en-IN', { weekday: 'short', day: 'numeric', timeZone: 'UTC' }).format(new Date(d));
    box.hidden = false;
    box.append(h('div', { class: 'head' }, h('h2', {}, 'The next two weeks'), h('p', { class: low.left < 0 ? 'warn' : 'sub' }, low.left < 0 ? `Money may run out on ${longDay(low.day)}.` : `Lowest on ${longDay(low.day)}: about ${money(Math.round(low.left / 10000) * 10000)}.`)),
      h('ol', { class: 'fall' }, days.map(d => { const bar = h('i', { class: d.left < 0 ? 'neg' : d === low ? 'low' : null }); bar.style.height = Math.max(3, Math.abs(d.left) / top * 100) + '%'; return h('li', { 'aria-label': `${longDay(d.day)}: about ${money(d.left)} left${d.out.map(o => `, ${o.who} ${money(o.amount)}`).join('')}` }, h('span', { class: 'bar' }, bar), h('span', { class: d.out.length ? 'day due' : 'day' }, day(d.day))); })),
      days.some(d => d.out.length) && h('ul', { class: 'rowlist' }, days.flatMap(d => d.out.map(o => h('li', {}, h('div', {}, h('strong', {}, o.who), h('p', { class: 'meant' }, longDay(d.day))), h('b', {}, money(o.amount)))))),
      h('p', { class: 'sub' }, 'An estimate from your last weeks, the suppliers’ due days and the costs that come every month.'));
  }).catch(() => {});
  return box;
}

// ---- the cover

const PAGES = { book: ['Book', 'book', book], orders: ['Orders', 'bag', orders], stock: ['Stock', 'box', stock], people: ['People', 'people', people], reports: ['Reports', 'chart', reports], more: ['More', 'more', more], bank: ['Cheques and loans', '', bank] };
const MAY = { owner: Object.keys(PAGES), counter: ['book', 'orders', 'stock', 'people', 'more'], rider: ['orders', 'more'] };
const here = () => (MAY[desk.all.role].includes(route()[0]) ? route()[0] : MAY[desk.all.role][0]);

function cover() {
  const s = desk.all.settings, n = open_(), now = here();
  document.title = (n ? `(${n}) ` : '') + s.name;
  cloth(s.colour);
  $('#cloth').replaceChildren(...[h('a', { class: 'shopname', href: '#/' }, s.name), (!s.open || desk.away) && h('span', { class: 'n' }, desk.away ? 'no internet' : 'closed'),
    h('nav', { 'aria-label': 'Shop' }, MAY[desk.all.role].filter(k => k !== 'bank').map(k => h('a', { href: '#/' + k, 'aria-current': k === now || (k === 'reports' && now === 'bank') ? 'page' : null }, svg(PAGES[k][1]), h('span', {}, PAGES[k][0]), k === 'orders' && n > 0 && h('span', { class: 'n' }, String(n))))), desk.all.who && desk.all.role !== 'owner' && h('p', { class: 'whoami' }, desk.all.who)].filter(Boolean));
}

desk.draw = async moved => {
  dirty = false;
  cover();
  const [, ...rest] = route()[0] === here() ? route() : [here()];
  try { await PAGES[here()][2](...rest); } catch (e) { page(h1(e.message), btn('Try again', 'go', () => desk.draw())); }
  if (moved) { scrollTo(0, 0); main.querySelector('h1')?.focus({ preventScroll: true }); }
};

function bell() {
  try {
    const a = new AudioContext(), g = a.createGain();
    g.connect(a.destination); g.gain.setValueAtTime(.25, a.currentTime); g.gain.exponentialRampToValueAtTime(.001, a.currentTime + 1);
    for (const [f, t] of [[880, 0], [1320, .16]]) { const o = a.createOscillator(); o.frequency.value = f; o.connect(g); o.start(a.currentTime + t); o.stop(a.currentTime + 1); }
  } catch { /* the browser wants a tap on the page before it plays a sound */ }
}

desk.refresh = async quiet => {
  let next;
  try { next = await api('shop/all'); desk.away = false; } catch (e) {
    if (e.status || !desk.all) throw e;
    if (!desk.away) { desk.away = true; cover(); }
    return;
  }
  desk.away ||= !!next.old;              // the page came from this phone's memory
  if (!desk.away && waiting.all().length) { const n = await waiting.send(); if (n) toast(`The internet is back. ${plural(n, 'bill')} sent.`); }
  const text = JSON.stringify(next), ids = next.orders.filter(o => o.status === 'new').map(o => o.id);
  if (seen && ids.some(i => !seen.has(i))) { bell(); toast('A new order came in.'); }
  seen = new Set([...(seen ?? []), ...ids]);
  if (quiet && last === text) return;
  last = text;
  desk.all = next;
  // someone who is typing or choosing keeps their page; it is drawn again on the next change
  if (quiet && (sheet.open || dirty || main.contains(document.activeElement) && document.activeElement.matches('input, select, textarea'))) { last = null; cover(); return; }
  await desk.draw();
};

function signin() {
  document.body.classList.add('outside');
  const name = field('Your name', 'name', { autocomplete: 'username', maxlength: 30 }), helper = btn('I help in the shop', 'quiet strong', () => { name.hidden = false; helper.remove(); name.querySelector('input').focus(); });
  name.hidden = true;
  const f = h('form', { class: 'paper signin', onsubmit: e => { e.preventDefault(); busy(f, async () => { await api('signin', { name: f.elements.name.value, password: f.elements.password.value }); await begin(); }); } }, h('h1', {}, 'Open the book'), name, field('Password', 'password', { type: 'password', autocomplete: 'current-password', required: true }), h('button', { class: 'go wide' }, 'Open'), helper);
  page(f);
  f.elements.password.focus();
}

desk.leave = async () => {
  if (waiting.all().length && !confirm('Some bills were not sent yet. They are lost when you sign out. Sign out?')) return;
  await api('signout', {});
  await forgetAll();
  location.href = 'shop.html';
  location.reload();
};

async function begin() {
  try {
    await desk.refresh();
    document.body.classList.remove('outside');
    if (desk.all.role !== 'rider' && !$('#pen')) $('#dock').replaceChildren(pen());
    clearInterval(begin.timer);
    begin.timer = setInterval(() => document.visibilityState === 'visible' && desk.refresh(true).catch(e => e.status === 401 && location.reload()), 10000);
  } catch (e) {
    if (e.status === 401) signin(); else page(h1(e.message), btn('Try again', 'go', begin));
  }
}

main.addEventListener('input', e => { dirty ||= e.target.matches('input, textarea') && !e.target.matches('[type=search]'); });
addEventListener('hashchange', e => {
  if (sheet.open && !leave()) return history.pushState(null, '', e.oldURL);
  sheet.close();
  if (desk.all) desk.draw(true);
});
addEventListener('online', () => desk.all && desk.refresh(true).catch(() => {}));
// "/" puts the cursor on the pen, from anywhere
addEventListener('keydown', e => { if (e.key === '/' && !e.target.matches('input, textarea, select') && !sheet.open) { e.preventDefault(); $('#pen')?.focus(); } });
offline();
begin();
