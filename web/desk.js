// What every page of the shop's side shares: the data, the forms, and the way changes are sent.
import { $, h, api, toast, busy, keep } from './lib.js';

export const desk = { all: null, refresh: null };       // shop.js fills both in
export const main = $('#main'), sheet = $('#sheet');
export const route = () => location.hash.replace(/^#\/?/, '').split('?')[0].split('/');
export const page = (...kids) => main.replaceChildren(...kids.flat(9).filter(Boolean));
export const btn = (text, cls, fn) => { const b = h('button', { type: 'button', class: cls, onclick: () => fn(b) }, text); return b; };
export const h1 = (text, ...more) => h('div', { class: 'head' }, h('h1', { tabindex: -1 }, text), more.length > 0 && h('div', { class: 'row' }, more));
export const field = (label, name, props = {}, hint) => h('label', { class: 'field' }, h('span', {}, label), h(props.rows ? 'textarea' : 'input', { name, autocomplete: 'off', ...props }), hint && h('small', {}, hint));
export const tick = (label, name, on, props = {}) => h('label', { class: 'tick' }, h('input', { type: 'checkbox', name, checked: !!on, ...props }), h('span', {}, label));
export const pick = (label, name, options, value, props = {}) => h('label', { class: 'field' }, h('span', {}, label), h('select', { name, ...props }, options.map(([v, text]) => h('option', { value: v, selected: String(v) === String(value) }, text))));
export const choices = (name, options, value) => h('div', { class: 'pays' }, options.map(([v, text]) => h('label', { class: 'choice' }, h('input', { type: 'radio', name, value: v, checked: v === value, required: true }), h('span', { class: 'mark' }), text)));
export const rupees = p => (p ? String(p / 100) : '');
export const WAYS = [['cash', 'Cash'], ['upi', 'UPI'], ['card', 'Card'], ['bank', 'Bank']];
// How money changes hands. A cheque has a number, a bank and a date of its own.
export function byWay(options, value) {
  const more = h('div', { class: 'pair', hidden: true }, field('Cheque number', 'no', { maxlength: 12 }), field('Bank', 'bank', { maxlength: 40 }), field('Date on it', 'day', { type: 'date', value: desk.all.day }));
  return h('div', { class: 'byway', onchange: e => { if (e.target.name === 'way') { more.hidden = e.target.value !== 'cheque'; more.querySelector('input').required = !more.hidden; } } }, h('fieldset', {}, h('legend', { class: 'small' }, 'How was it paid?'), choices('way', [...options, ['cheque', 'Cheque']], value)), more);
}
export const states = async () => (desk.states ??= Object.entries(await api('shop/states')).sort((a, b) => a[1].localeCompare(b[1])));
export const roomOf = id => desk.all.rooms.find(r => r.id === id)?.name ?? 'The shop';
export const pickRoom = (label, name, value = '') => pick(label, name, [['', 'The shop'], ...desk.all.rooms.map(r => [r.id, r.name])], value ?? '');
export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export const owner = () => desk.all.role === 'owner';

export const item = id => desk.all.items.find(i => i.id === +id);
export const full = i => [i.name, i.unit && !i.loose ? i.unit : ''].filter(Boolean).join(' ');
export const per = i => (i?.loose || i?.per > 1 ? 1000 : 1);
export const much = (n, i) => (per(i) > 1 ? `${+(n / 1000).toFixed(3)} ${i.unit}` : String(n));
export const stockOf = l => (item(l.item)?.batches ?? []).filter(b => (l.batch ? b.id === l.batch : b.price == null) && (!b.expiry || b.expiry >= desk.all.day)).reduce((s, b) => s + b.qty, 0);
export const pickItem = (name, value, first = 'Pick an item', props = {}) => h('select', { name, 'aria-label': first, ...props }, h('option', { value: '' }, first), desk.all.items.filter(i => i.active).map(i => h('option', { value: i.id, selected: i.id === value }, full(i))));

// Items that share the beginning of a word with what is typed. Quick, and it works without the internet.
export function near(text, max = 6) {
  const parts = text.toLowerCase().split(/[\s,.()]+/).filter(x => x && !/^\d+$/.test(x));
  if (!parts.length) return [];
  const score = i => { const words = [i.name, i.unit, ...i.aliases].join(' ').toLowerCase().split(/\s+/); return parts.every(p => words.some(w => w.startsWith(p))) ? 2 : parts.some(p => p.length > 2 && words.some(w => w.startsWith(p))) ? 1 : 0; };
  return desk.all.items.filter(i => i.active).map(i => [score(i), i]).filter(x => x[0]).sort((a, b) => b[0] - a[0]).slice(0, max).map(x => x[1]);
}

// A long list starts with its newest lines.
export function long(cls, rows, few = 12) {
  const ul = h('ul', { class: cls }, rows.slice(0, few));
  if (rows.length > few) ul.append(h('li', {}, btn(`Show all ${rows.length}`, 'quiet strong', () => ul.replaceChildren(...rows))));
  return ul;
}

// One form on a slip of paper. `save` gets the fields; when it returns false the slip stays.
export function open(title, kids, save, label = 'Save', remove) {
  const form = h('form', { onsubmit: e => {
    e.preventDefault();
    busy(form, async () => { if (await save(Object.fromEntries(new FormData(form))) !== false) { sheet.close(); await desk.refresh(); } });
  } }, h('h2', { id: 'sheet-title' }, title), kids, h('div', { class: 'row end' },
    remove && btn('Remove', 'quiet', b => confirm('Remove this?') && busy(b, async () => { await remove(); sheet.close(); await desk.refresh(); })),
    btn('Close', 'quiet', () => sheet.close()), save && h('button', { class: 'go' }, label)));
  show(form);
  return form;
}
export function show(...kids) {
  sheet.className = '';
  delete sheet.dataset.typed;
  sheet.setAttribute('aria-labelledby', 'sheet-title');
  sheet.replaceChildren(...kids);
  if (!sheet.open) sheet.showModal();
}

// Nothing written is lost by a tap beside the slip, Escape or the phone's Back.
export const leave = () => !(sheet.dataset.typed || sheet.matches('.bill')) || confirm('Throw this slip away?');
sheet.addEventListener('input', () => { sheet.dataset.typed = '1'; });
sheet.addEventListener('cancel', e => { if (e.target === sheet && !leave()) e.preventDefault(); });
sheet.addEventListener('click', e => { if (e.target === sheet && leave()) sheet.close(); });

// A form whose answer got lost goes out with the same key when it is sent again, so nothing is written twice.
const unsure = new Map();
export async function post(path, body) {
  const form = path + JSON.stringify(body), once = unsure.get(form) ?? newKey();
  unsure.set(form, once);
  try {
    const out = await api('shop/' + path, { ...body, once });
    unsure.delete(form);
    return out;
  } catch (e) {
    if (e.status && e.status < 500) unsure.delete(form);
    throw e;
  }
}
export const act = (path, body, done) => b => busy(b, async () => { const out = await post(path, body); if (done) toast(done); await desk.refresh(); return out; });
export const newKey = () => crypto.randomUUID?.() ?? Date.now() + '-' + Math.random().toString(36).slice(2);

// Bills written without internet wait on this phone, each with its own key, and are sent when it is back. The key makes sure none is written twice.
export const waiting = {
  all: () => keep.get('bills', []),
  add(b) { keep.set('bills', [...this.all(), b]); },
  async send() {
    let sent = 0;
    for (const b of this.all()) {
      try { await post('bill', b); sent++; } catch (e) {
        if (!e.status || e.status === 401) break;              // still no internet, or not signed in: keep it
        keep.set('refused', [...keep.get('refused', []), { ...b, why: e.message }]);
      }
      keep.set('bills', this.all().filter(x => x.key !== b.key));
    }
    return sent;
  },
};
