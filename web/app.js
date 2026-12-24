// The customer's side: one sheet you write on, and everything that hangs from it.
import { $, h, api, toast, busy, money, scale, sum, clock, shown, whatsapp, place, qr, smaller, canPush, subscribe, stepper, say, keep, offline, svg, ears, hush, cloth } from './lib.js';
import { words, inWords, LANGS } from './i18n.js';

let lang = keep.get('lang', (navigator.language || 'en').slice(0, 2)), t = words(lang);
if (!LANGS[lang]) { lang = 'en'; t = words(lang); }
say.word = text => inWords(text, lang);
let shop, by = new Map(), list = keep.get('list', []), orderTimer;
const main = $('#main'), foot = $('#foot');
const calm = matchMedia('(prefers-reduced-motion: reduce)');

const newId = () => crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;
const save = () => { keep.set('list', list); drawFoot(); share(); };
const live = () => list.filter(l => !l.key || by.get(l.key)?.left);   // without what is sold out by now
const price = (i, qty) => scale(i.bulk_qty && qty >= i.bulk_qty && !i.expiry ? i.bulk_price : i.price, qty, i.per);
const goods = () => sum(live().filter(l => l.key), l => price(by.get(l.key), l.qty));
const ready = key => shop.items.filter(i => String(i.item) === String(key) && !i.expiry && i.left);
// Loose goods are counted in grams or millilitres.
const much = (n, x) => (x.per > 1 ? (n < 1000 ? `${n} ${x.unit === 'l' ? 'ml' : 'g'}` : `${+(n / 1000).toFixed(3)} ${x.unit}`) : String(n));
const pack = i => (i.per > 1 ? t('loose') : i.unit.replaceAll(' ', '\u00a0'));
const each = i => [money(i.price), i.per > 1 && h('small', {}, `/${i.unit}`)];
// "3 parle g" is three packets; "5 kg atta" is not five.
const wrote = (w, i) => (i.per === 1 && Math.min(i.left, +(w.match(/^\d{1,2}(?=\s+(?!kg|g\b|gm|gram|l\b|lit|ltr|ml))/i)?.[0] ?? 0))) || first(i);
const first = i => Math.min(i.left, i.per === 1 ? 1 : i.step === 50 ? 100 : 1000);
const count = (l, i, change) => stepper(l.qty, i.left, change, i.name, { less: t('less'), plus: t('plusone'), step: i.step, say: n => much(n, i) });

function put(key, qty, w) {
  const i = by.get(key), have = list.find(l => l.key === key);
  if (!i?.left) return false;
  qty ??= first(i);
  if (have) have.qty = Math.min(i.left, have.qty + qty);
  else list.push({ id: newId(), w: w ?? '', key, qty: Math.min(i.left, qty), at: Date.now() });
  save();
  return true;
}

function putAll(pairs) {
  let n = 0;
  for (const [item, qty] of pairs) { const i = ready(item)[0]; if (i && put(i.key, qty)) n++; }
  toast(n ? t('added', { n }) : t('soldout'), !n);
  location.hash = '#/';
  if (route()[0] === '') draw();
}

// ---- one list for the whole family: this phone sends what changed here and takes what changed elsewhere

const print1 = l => JSON.stringify([l.w, l.key ?? null, l.qty]);
const picture = lines => Object.fromEntries(lines.map(l => [l.id, print1(l)]));
let shareTimer, sharing = false;
function share(wait = 600) {
  clearTimeout(shareTimer);
  if (keep.get('me')) shareTimer = setTimeout(() => swap().catch(() => {}), wait);
}
async function swap() {
  if (sharing) return share();
  sharing = true;
  try {
    const known = keep.get('known', {}), before = picture(list);
    const lines = [...list.filter(l => known[l.id] !== print1(l)).map(({ id, w, key, qty }) => ({ id, w, key, qty })), ...Object.keys(known).filter(id => !before[id]).map(id => ({ id, gone: true, qty: 1 }))];
    const theirs = (await api('fridge', { me: keep.get('me'), lines })).lines, mine = new Map(list.map(l => [l.id, l]));
    const now = theirs.filter(l => mine.has(l.id) || !before[l.id]).map(l => { const m = mine.get(l.id); return m && (print1(m) !== before[l.id] || print1(m) === print1(l)) ? m : { ...l, key: l.key ?? null, at: m ? 0 : Date.now() }; });
    now.push(...list.filter(l => !before[l.id]));          // written while the answer was on its way
    const moved = JSON.stringify(picture(now)) !== JSON.stringify(picture(list));
    list = now;
    keep.set('known', picture(theirs)); keep.set('list', list);
    if (moved) { drawLines(); drawFoot(); }
  } finally { sharing = false; }
}

async function load() {
  shop = await api('front' + (keep.get('me') ? '?me=' + encodeURIComponent(keep.get('me')) : ''));
  by = new Map(shop.items.map(i => [i.key, i]));
  list = list.filter(l => !l.key || by.has(l.key)).map(l => ({ id: newId(), ...l, ...(l.key ? { qty: Math.min(l.qty, by.get(l.key).left || l.qty) } : {}) }));
  drawCloth();
}

// ---- the red cloth on top

function drawCloth() {
  document.documentElement.lang = lang;
  document.title = shop.shop.name;
  cloth(shop.shop.colour);
  const r = route()[0], tab = (to, name, on) => h('a', { href: to, 'aria-current': on ? 'page' : null }, name);
  $('#cloth').replaceChildren(
    h('div', { class: 'title' }, h('a', { class: 'shopname', href: '#/' }, shop.shop.name),
      h('label', { class: 'lang' }, h('span', { class: 'vh' }, 'Language'), h('select', { onchange: e => setLang(e.target.value) }, Object.entries(LANGS).map(([k, v]) => h('option', { value: k, selected: k === lang, lang: k }, v))))),
    h('nav', { 'aria-label': shop.shop.name }, tab('#/', t('list'), ['', 'send', 'order'].includes(r)), tab('#/shelf', t('shelf'), r === 'shelf'), tab('#/me', t('mine'), r === 'me'), tab('#/earn', t('refer'), r === 'earn')));
}

async function setLang(to) {
  const old = main.querySelector('form'), typed = old ? [...new FormData(old)] : [];
  lang = to; t = words(lang); keep.set('lang', lang);
  if (keep.get('me')) api('me', { me: keep.get('me'), do: 'lang', lang }).catch(() => {});
  await draw();
  const form = main.querySelector('form');
  for (const [k, v] of typed) { const x = form?.elements[k]; if (x?.type === 'checkbox') x.checked = true; else if (x) x.value = v; }
  if (form?.querySelector('[hidden] :checked')) form.querySelector('.board button').click();
  form?.dispatchEvent(new Event('change'));
}

// ---- the sheet

const page = (...kids) => main.replaceChildren(...kids.flat(9).filter(Boolean));
const h1 = (text, cls) => h('h1', { tabindex: -1, class: cls }, text);

function lineRow(l) {
  const i = by.get(l.key);
  const gone = () => {
    const n = list.indexOf(l);
    list.splice(n, 1); save();
    const back = h('li', { class: 'line open' }, h('div', { class: 'what' }, h('s', { class: 'meant' }, l.w || i.name)), h('button', { type: 'button', class: 'quiet strong', onclick: () => { l.id = newId(); list.splice(n, 0, l); save(); back.replaceWith(lineRow(l)); drawEmpty(); } }, t('undo')));
    li.replaceWith(back); back.querySelector('button').focus(); drawEmpty();
  };
  const li = h('li', { class: i?.left ? 'line' : 'line open' }), remove = () => h('button', { type: 'button', class: 'quiet', 'aria-label': `${t('remove')} ${l.w || i.name}`, onclick: gone }, t('remove'));
  const choose = x => () => { Object.assign(l, { key: x.key, qty: i ? (x.per === i.per ? l.qty : first(x)) : wrote(l.w, x), at: Date.now(), check: false }); save(); li.replaceWith(lineRow(l)); $('#along')?.replaceWith(along()); };
  const chips = (items, yes) => (items.length > 0 || yes) && h('div', { class: 'chips' }, yes, items.map(x => h('button', { type: 'button', class: 'chip', onclick: choose(x) }, `${x.name} ${pack(x)}`, h('b', {}, each(x)))));
  const written = l.w && l.w.toLowerCase() !== i?.name.toLowerCase() ? l.w : '';
  if (i && !i.left) li.append(h('div', { class: 'what' }, h('span', { class: 'ink' }, written || i.name), h('span', { class: 'meant warn' }, t('soldout')), waitButton(i)), remove());
  else if (i) {
    const cost = h('span', { class: Date.now() - l.at < 1500 ? 'price fresh' : 'price' }), hint = h('span', { class: 'meant hint' });
    const fill = () => { cost.textContent = money(price(i, l.qty)); hint.textContent = i.bulk_qty && !i.expiry && l.qty < i.bulk_qty ? t('bulk', { n: much(i.bulk_qty, i), m: money(i.bulk_price) }) : ''; };
    li.append(h('div', { class: 'what' }, h('span', { class: 'ink' }, written || i.name), h('span', { class: 'meant' }, written ? i.name + ' ' : '', pack(i), i.expiry ? ` · ${t('by', { d: shown(i.expiry, lang) })}` : ''), hint),
      count(l, i, n => { if (!n) gone(); else { l.qty = n; save(); fill(); } }), cost);
    if (l.check) li.append(h('div', { class: 'look' }, h('span', { class: 'meant warn' }, t('check')), chips(near(l.w).filter(x => x !== i), h('button', { type: 'button', class: 'chip', onclick: choose(i) }, t('right')))));
    fill();
  } else {
    const ask = near(l.w);
    li.append(h('div', { class: 'what' }, h('span', { class: 'ink' }, l.w), h('span', { class: 'meant' }, ask.length ? t('which') : t('shopprice')), chips(ask)), remove());
  }
  return li;
}

function waitButton(i) {
  if (!shop.me || i.left || i.expiry) return null;
  const on = shop.me.waits.includes(i.item);
  const b = h('button', { type: 'button', class: 'quiet strong', 'aria-pressed': String(on), onclick: () => busy(b, async () => { await api('wait', { me: keep.get('me'), item: i.item, on: !on }); shop.me.waits = on ? shop.me.waits.filter(x => x !== i.item) : [...shop.me.waits, i.item]; b.replaceWith(waitButton(i)); }) }, t(on ? 'willtell' : 'tellme'));
  return b;
}

// What an unclear line could mean: items that share a word with it.
function near(w, max = 4) {
  const parts = w.toLowerCase().split(/[\s,.()\d]+/).filter(x => x.length > 1);
  if (!parts.length) return [];
  const score = i => { const all = [i.name, ...i.aliases].join(' ').toLowerCase(); return parts.reduce((s, p) => s + (all.split(/\s+/).some(x => x.startsWith(p)) ? 2 : p.length > 3 && all.includes(p) ? 1 : 0), 0); };
  return shop.items.filter(i => i.left && !i.expiry).map(i => [score(i), i]).filter(x => x[0]).sort((a, b) => b[0] - a[0]).slice(0, max).map(x => x[1]);
}

function drawEmpty() { main.querySelector('h1')?.classList.toggle('vh', list.length > 0); $('#lines')?.classList.toggle('bare', !list.length); }
function drawLines() { $('#lines')?.replaceChildren(...list.map(lineRow)); drawEmpty(); $('#along')?.replaceWith(along()); }

// Without internet the words are matched on this phone. Whatever stays open, the shop reads.
const alone = text => ({ lines: text.split('\n').map(w => w.trim()).filter(Boolean).map(w => ({ written: w, key: null, qty: 1 })) });

async function read(body, quiet) {
  const out = (await api('read', body).catch(e => { if (e.status || !body.text) throw e; return alone(body.text); })).lines;
  if (!out.length && !quiet) return toast(t('nothing'), true);
  for (const x of out) {
    if (x.key && list.some(l => l.key === x.key)) { put(x.key, x.qty); continue; }
    list.push({ id: newId(), w: x.written, key: x.key, qty: x.qty, at: Date.now(), ...(x.check && x.key ? { check: true } : {}) });
  }
  save();
  if (route()[0] === '') drawLines();
  if (!quiet) toast(t('added', { n: out.length }));
}

function drawList() {
  const guess = h('div', { class: 'chips guess' });
  const input = h('input', { type: 'text', id: 'write', placeholder: t('eg') + '…', autocomplete: 'off', enterkeyhint: 'done', maxlength: 120, oninput: () => {
    guess.replaceChildren(...(input.value.trim().length > 1 ? near(input.value) : []).map(i => h('button', { type: 'button', class: 'chip', onclick: () => {
      put(i.key); input.value = ''; guess.replaceChildren(); drawLines(); input.focus();
    } }, `${i.name} ${pack(i)}`, h('b', {}, each(i)))));
  }, onpaste: e => { const text = e.clipboardData.getData('text'); if (text.includes('\n')) { e.preventDefault(); busy(form, () => read({ text })); } } });
  const form = h('form', { class: 'write', onsubmit: e => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return input.focus();
    busy(form, async () => { await read({ text }, true); input.value = ''; guess.replaceChildren(); input.focus(); });
  } }, h('label', { for: 'write', class: 'vh' }, t('write')), svg('pen'), input, h('button', { class: 'quiet strong' }, t('add')));
  const file = h('input', { type: 'file', accept: 'image/*', class: 'vh', id: 'photo', onchange: () => {
    const f = file.files[0]; file.value = '';
    if (f) busy(camera, async () => { state.textContent = t('reading'); try { await read({ photo: await smaller(f) }); } finally { state.textContent = ''; } });
  } });
  const camera = h('label', { for: 'photo', class: 'tool' }, svg('camera'), t('photo'));
  const state = h('p', { class: 'state', role: 'status' });
  const word = h('span', {}, t('speak'));
  const mic = ears && h('button', { type: 'button', class: 'tool', 'aria-pressed': 'false', onclick: () => {
    word.textContent = t('listening');
    ears(mic, { en: 'en-IN', bn: 'bn-IN', hi: 'hi-IN' }[lang], text => { state.textContent = text; }, said => {
      word.textContent = t('speak');
      if (said.length) busy(mic, async () => { state.textContent = t('reading'); try { await read({ text: said.join('\n') }); } finally { state.textContent = ''; } });
    });
  } }, svg('mic'), word);
  const s = shop.shop;
  page(
    h1(t('write'), list.length ? 'vh' : null),
    !s.open && h('p', { class: 'notice' }, t('closed')),
    shop.old && h('p', { class: 'notice' }, t('offline')),
    h('section', { class: 'paper sheet' }, h('div', { class: 'ruled' }, h('ul', { id: 'lines', class: list.length ? null : 'bare' }, list.map(lineRow)), form), guess,
      h('div', { class: 'tools' }, shop.ai && [file, camera], mic), state),
    along(),
    shop.pools.length > 0 && h('section', { class: 'block' }, h('h2', {}, t('para')), h('p', { class: 'sub' }, t('paranote')), h('div', { class: 'cards' }, shop.pools.map(poolCard))),
    shop.sets.length > 0 && h('section', { class: 'block' }, h('h2', {}, t('ready')), h('ul', { class: 'sets' }, shop.sets.map(x => {
      const pairs = Object.entries(x.items), n = sum(pairs, ([i, q]) => (ready(i)[0] ? price(ready(i)[0], q) : 0));
      return h('li', {}, h('button', { type: 'button', onclick: () => putAll(pairs) }, h('strong', {}, x.name), h('span', {}, x.note || pairs.map(([i]) => ready(i)[0]?.name).filter(Boolean).slice(0, 3).join(', ')), h('span', { class: 'tally' }, t('items', { n: pairs.length }), h('b', {}, money(n)))));
    }))),
    h('footer', { class: 'sub shopline' }, s.stars && h('span', {}, `★ ${s.stars}, ${t('rated', { n: s.rated })}`), s.hours && h('span', {}, s.hours), s.address && h('span', {}, s.address), s.phone && h('a', { href: 'tel:+91' + s.phone }, t('call'))));
  share(0);
}

// What the family may have forgotten: things that run low, and what others buy with what is on the list.
function along() {
  const on = new Set(list.map(l => by.get(l.key)?.item).filter(Boolean)), usual = (shop.me?.usual ?? []).filter(i => ready(i).length && !on.has(i)).slice(0, 6);
  const also = [...new Set([...on].flatMap(i => shop.with[i] ?? []))].filter(i => ready(i).length && !on.has(i) && !usual.includes(i)).slice(0, 4);
  const part = (title, note, items) => items.length > 0 && h('section', { class: 'block' }, h('h2', {}, title), note && h('p', { class: 'sub' }, note), h('div', { class: 'chips' }, items.map(u => ready(u)[0]).map(i => h('button', { type: 'button', class: 'chip', onclick: () => { put(i.key); drawLines(); } }, `${i.name} ${pack(i)}`, h('b', {}, each(i))))));
  return h('div', { id: 'along', class: 'along' }, part(t('usual'), t('usualnote'), usual), part(t('goes'), null, also));
}

function poolCard(p) {
  const i = ready(p.item)[0], bar = h('i', {});
  bar.style.width = Math.min(100, p.have / p.need * 100) + '%';
  const x = { per: p.loose ? 1000 : 1, unit: p.unit };
  return h('article', { class: 'paper pool' }, h('div', { class: 'head' }, h('strong', {}, `${p.name} ${p.loose ? '' : p.unit}`), h('span', { class: 'price' }, h('s', {}, money(p.was)), money(p.price))),
    h('div', { class: 'meter', role: 'img', 'aria-label': t('pooled', { a: much(p.have, x), b: much(p.need, x) }) }, bar), h('div', { class: 'head' }, h('span', { class: 'sub' }, p.done ? t('reached') : t('pooled', { a: much(p.have, x), b: much(p.need, x) }), ' · ', t('until', { d: shown(p.last, lang) })), i && h('button', { type: 'button', class: 'quiet strong', onclick: () => { put(i.key); toast(t('added', { n: 1 })); drawLines(); } }, t('add'))));
}

function drawFoot() {
  const r = route()[0], n = live().length;
  document.body.classList.toggle('footed', n > 0 && ['', 'shelf'].includes(r));
  if (!n || !['', 'shelf'].includes(r)) return foot.replaceChildren();
  const open = list.some(l => !l.key);
  foot.replaceChildren(h('div', { class: 'bar' }, h('p', {}, h('b', { class: 'sum' }, money(goods())), h('span', {}, open ? t('plus') : t('items', { n }))), h('a', { class: 'go', href: '#/send' }, t('next'))));
}

// ---- the shelf

function lift(spot, photo, i) {
  if (!put(i.key)) return;
  toast(t('added', { n: 1 }));
  if (calm.matches) return;
  const box = spot.getBoundingClientRect(), img = photo.getBoundingClientRect(), to = foot.getBoundingClientRect(), fly = h('div', { class: 'fly', 'aria-hidden': 'true' });
  Object.assign(fly.style, { left: box.left + 'px', top: box.top + 'px', width: box.width + 'px', height: box.height + 'px', backgroundImage: `url("${photo.src}")`, backgroundSize: `${img.width}px ${img.height}px`, backgroundPosition: `${img.left - box.left}px ${img.top - box.top}px` });
  document.body.append(fly);
  fly.animate([{ transform: 'none' }, { transform: 'translateY(-14px) scale(1.06)', offset: .35 }, { transform: `translate(${to.left + 40 - box.left}px, ${to.top - box.top}px) scale(.2)`, opacity: .2 }], { duration: 300, easing: 'cubic-bezier(.77, 0, .175, 1)' }).onfinish = () => fly.remove();
}

function itemRow(i) {
  const have = () => list.find(l => l.key === i.key);
  const li = h('li', { class: i.left ? 'item' : 'item out' });
  const set = n => { const l = have(); if (l && !n) list.splice(list.indexOf(l), 1); else if (l) l.qty = n; save(); if (!n) fill(); };
  const fill = () => li.replaceChildren(h('div', { class: 'what' }, i.photo && h('img', { src: 'photos/' + i.photo, alt: '', loading: 'lazy' }), h('span', { class: 'ink' }, i.name), h('span', { class: 'meant' }, pack(i), i.bulk_qty && !i.expiry ? ` · ${t('bulk', { n: much(i.bulk_qty, i), m: money(i.bulk_price) })}` : '', i.expiry ? ` · ${t('by', { d: shown(i.expiry, lang) })}` : ''), i.about && h('span', { class: 'about' }, i.about)),
    h('span', { class: 'price' }, (i.full ?? i.mrp) > i.price && h('s', {}, money(i.full ?? i.mrp)), each(i)),
    !i.left ? waitButton(i) ?? h('span', { class: 'meant' }, t('soldout')) : have() ? count(have(), i, set) : h('button', { type: 'button', class: 'quiet strong', 'aria-label': `${t('add')} ${i.name} ${i.unit}`, onclick: () => { put(i.key); fill(); li.querySelector('.stepper button:last-child').focus(); } }, t('add')));
  fill();
  return li;
}

function drawShelf() {
  const soon = shop.items.filter(i => i.expiry), rest = shop.items.filter(i => !i.expiry), groups = [...new Set(rest.map(i => i.grp))];
  const all = h('div', {});
  const fill = q => {
    const hit = q ? near(q, 40) : rest;
    all.replaceChildren(...(q ? [hit.length ? h('ul', { class: 'items' }, hit.map(itemRow)) : h('p', { class: 'sub' }, t('nofind'))] : groups.flatMap(g => [g && h('h3', {}, g), h('ul', { class: 'items' }, rest.filter(i => i.grp === g).map(itemRow))].filter(Boolean))));
  };
  fill('');
  const offers = h('div', { class: 'along' });
  const find = h('input', { type: 'search', 'aria-label': t('find'), placeholder: t('find') + '…', autocomplete: 'off', oninput: () => { const q = find.value.trim(); offers.hidden = !!q; fill(q); } });
  offers.append(...[
    shop.shelves.length > 0 && [h('p', { class: 'sub' }, t('tap')), h('div', { class: 'shelves' }, shop.shelves.map(s => {
      const photo = h('img', { src: 'photos/' + s.file, alt: s.name, loading: 'lazy' });
      return h('figure', {}, h('div', { class: 'photo' }, photo, s.spots.map(p => {
        const i = shop.items.find(x => x.item === p.item && !x.expiry);
        if (!i) return null;
        const b = h('button', { type: 'button', class: i.left ? 'spot' : 'spot out', 'aria-label': `${i.name} ${pack(i)}, ${i.left ? money(i.price) : t('soldout')}`, onclick: () => lift(b, photo, i) }, h('span', {}, i.left ? money(i.price) : t('soldout')));
        b.disabled = !i.left;
        Object.assign(b.style, { left: p.x * 100 + '%', top: p.y * 100 + '%', width: p.w * 100 + '%', height: p.h * 100 + '%' });
        return b;
      })), h('figcaption', {}, s.name));
    }))],
    shop.pools.length > 0 && h('section', { class: 'block' }, h('h2', {}, t('para')), h('div', { class: 'cards' }, shop.pools.map(poolCard))),
    soon.length > 0 && h('section', { class: 'paper soon' }, h('h2', {}, t('soon')), h('ul', { class: 'items' }, soon.map(itemRow)))].flat().filter(Boolean));
  page(h1(t('shelf')), find, offers, h('section', { class: 'paper' }, h('h2', {}, t('all')), all));
}

// ---- choosing the round and sending

const field = (label, props, extra) => h('label', { class: 'field' }, h('span', {}, label), h(props.rows ? 'textarea' : 'input', { autocomplete: 'off', ...props }), extra);
const choice = (name, value, on, ...kids) => h('label', { class: 'choice' }, h('input', { type: 'radio', name, value, checked: on, required: true }), h('span', { class: 'mark' }), ...kids);

function drawSend() {
  if (!live().length) { location.hash = '#/'; return; }
  const s = shop.shop, me = shop.me ?? keep.get('who', {}), dayName = d => t(['today', 'tomorrow', 'after'][d]);
  const below = goods() < s.min && !list.some(l => !l.key);
  const rounds = shop.rounds.map(r => { const c = choice('how', `${r.id}|${r.day}`, false, h('span', { class: 'time' }, clock(r.time)), h('span', { class: 'where' }, h('b', {}, r.area), h('span', {}, `${dayName(r.in)} · ${r.left ? t('places', { n: r.left }) : t('full')}`))); c.querySelector('input').disabled = !r.left || below; return c; });
  if (!rounds.length) { const c = choice('how', 'home', !below, h('span', { class: 'where' }, h('b', {}, t('asap')), h('span', {}, t('asapnote')))); c.querySelector('input').disabled = below; rounds.push(c); }
  if (s.pickup) rounds.push(choice('how', 'pickup', below, h('span', { class: 'where' }, h('b', {}, t('pickup')), h('span', {}, s.address))));
  const near4 = shop.rounds.length > 5 ? 4 : 99, late = rounds.slice(near4, shop.rounds.length);
  late.forEach(x => { x.hidden = true; });
  const more = late.length > 0 && h('button', { type: 'button', class: 'quiet strong', onclick: () => { late.forEach(x => { x.hidden = false; }); more.remove(); late[0].querySelector('input').focus(); } }, t('later'));
  const key = keep.get('key') ?? crypto.randomUUID?.() ?? String(Math.random()).slice(2) + Date.now();
  keep.set('key', key);
  let off = 0, coupon = '';
  const total = h('div', { class: 'totals' }), go = h('button', { class: 'go wide' }, t('send'));
  const count = () => {
    const home = form.elements.how.value !== 'pickup', fee = home && !(s.free_over && goods() >= s.free_over) ? s.fee : 0;
    form.elements.address.closest('label').hidden = !home;
    form.elements.address.required = home;
    const n = goods(), points = form.elements.points?.checked ? Math.min(me.points, n) : 0, disc = Math.min(n, off + points), line = (k, v) => h('p', {}, h('span', {}, k), h('span', {}, v));
    total.replaceChildren(...[line(t('goods'), money(n)), home && line(t('fee'), fee ? money(fee) : t('free')), disc > 0 && line(t('off'), money(-disc)), h('p', { class: 'big' }, h('span', {}, t('total')), h('b', {}, money(n + fee - disc))), list.some(l => !l.key) && h('p', { class: 'meant' }, t('plus'))].filter(Boolean));
  };
  // a code is checked as soon as it is written, so the total is right before sending
  const tryCode = async () => {
    const x = form.elements.code.value.trim().toUpperCase();
    if (x === coupon) return;
    coupon = x; off = 0;
    if (x) await api('code', { code: x, goods: goods() }).then(r => { off = r.off; if (off) toast(t('codeok', { m: money(off) })); }, e => toast(e.message, true));
    count();
  };
  const form = h('form', { class: 'send', onchange: e => (e.target.name === 'code' ? tryCode() : count()), onsubmit: e => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(form));
    if (!f.how) return toast(below ? t('small', { m: money(s.min) }) : t('full'), true);   // every choice is closed
    const [round, day] = f.how.split('|');
    busy(go, async () => {
      const who = { name: f.name, phone: f.phone, address: f.address || me.address || '' };
      const out = await api('order', { key, me: keep.get('me'), lang, ...who, note: f.note, pay: f.pay, code: f.code, points: !!f.points, remind: !!f.remind, kind: f.how === 'pickup' ? 'pickup' : 'home', ...(day ? { round, day } : {}), goods: goods(), items: live().filter(l => l.key).map(({ key: k, qty }) => ({ key: k, qty })), notes: list.filter(l => !l.key).map(l => l.w) })
        .catch(async err => { await load().catch(() => {}); save(); throw err; });
      if (out.me) keep.set('me', out.me);
      keep.set('who', who); keep.set('key', null); keep.set('code', null);
      list = []; save();
      await swap().catch(() => {});
      await load();
      location.hash = '#/order/' + out.token;
    });
  } },
  h('fieldset', { class: 'board' }, h('legend', {}, t('how')), below && h('p', { class: 'notice' }, t('small', { m: money(s.min) })), rounds.slice(0, near4), more, rounds.slice(near4)),
  h('fieldset', {}, h('legend', {}, t('who')),
    field(t('name'), { name: 'name', required: true, autocomplete: 'name', maxlength: 60, value: me.name ?? '' }), field(t('phone'), { name: 'phone', type: 'tel', inputmode: 'numeric', required: true, autocomplete: 'tel-national', value: me.phone ?? '' }),
    field(t('address'), { name: 'address', rows: 2, autocomplete: 'street-address', maxlength: 300, value: me.address ?? '' }), field(t('note'), { name: 'note', maxlength: 300 })),
  h('fieldset', {}, h('legend', {}, t('pay')), h('div', { class: 'pays' }, choice('pay', 'cash', true, t('cash')), choice('pay', 'upi', false, t('upi')), shop.online ? choice('pay', 'card', false, t('online')) : null, shop.me?.credit ? choice('pay', 'khata', false, t('khata')) : null),
    shop.me?.points > 0 && h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'points' }), h('span', {}, t('usepoints', { m: money(shop.me.points) })))),
  h('fieldset', {}, field(t(shop.me ? 'coupon' : 'code'), { name: 'code', maxlength: 20, autocapitalize: 'characters', spellcheck: 'false', value: keep.get('code') ?? '' }), !shop.me && h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'remind' }), h('span', {}, t('remindme')))),
  total, go);
  page(h('a', { href: '#/', class: 'back' }, '← ', t('back')), h1(t('next')), h('div', { class: 'paper plain' }, form));
  count();
  if (form.elements.code.value) tryCode();
}

// ---- an order on its way

async function drawOrder(token, again) {
  const o = await api('order?token=' + encodeURIComponent(token));
  if (route()[1] !== token) return;
  if (again && drawOrder.last === JSON.stringify(o)) return;
  drawOrder.last = JSON.stringify(o);
  const home = o.kind === 'home', steps = ['new', 'accepted', ...(home ? ['out'] : ['ready']), 'delivered'], at = { new: 0, asking: 0, accepted: 1, out: 2, delivered: 3 }[o.status];
  const now = o.status === 'out' && !home ? 'ready' : o.status, dead = at === undefined, due = o.due;
  const reply = (what, btn) => busy(btn, async () => { await api('order/answer', { token, do: what }); await load(); await drawOrder(token); });
  const swapped = o.lines.filter(l => l.was), b = (what, text, cls, sure) => { const x = h('button', { type: 'button', class: cls, onclick: () => (!sure || confirm(sure)) && reply(what, x) }, text); return x; };
  page(h1(t('s_' + now)),
    o.round && !dead && o.status !== 'delivered' && h('p', { class: 'leaves' }, h('span', {}, t('leaves', { a: o.round.area })), h('b', { class: 'time' }, clock(o.round.time)), h('span', {}, shown(o.day, lang))),
    !dead && h('ol', { class: 'strip at' + at }, steps.map((s, n) => h('li', { class: n < at ? 'done' : n === at ? 'now' : null, 'aria-current': n === at ? 'step' : null }, t(s === 'new' ? 'got' : 's_' + s)))),
    o.status === 'asking' && h('div', { class: 'paper plain ask' }, h('p', {}, t('askline')), h('div', { class: 'row' }, b('yes', t('yes'), 'go'), b('without', t('without'), 'quiet strong', swapped.length === o.lines.length ? t('sure') : t('leaveout', { x: swapped.map(l => l.name).join(', ') })))),
    h('section', { class: 'paper slip' }, h('ul', { class: 'lines' }, o.lines.map(l => h('li', { class: l.was ? 'line changed' : 'line' }, h('div', { class: 'what' }, h('span', { class: l.was ? 'ink theirs' : 'ink' }, l.name), h('span', { class: 'meant' }, l.per > 1 ? '' : l.unit, l.was && ` ${t('youwrote', { x: l.was })}`)), h('span', { class: 'times' }, l.per > 1 ? much(l.qty, l) : l.item || l.price ? `× ${l.qty}` : ''), h('span', { class: 'price' }, l.item || l.price ? money(scale(l.price, l.qty, l.per)) : '')))),
      h('div', { class: 'totals' }, home && h('p', {}, h('span', {}, t('fee')), h('span', {}, o.fee ? money(o.fee) : t('free'))), o.disc !== 0 && h('p', {}, h('span', {}, t('off')), h('span', {}, money(-o.disc))), h('p', { class: 'big' }, h('span', {}, t('total')), h('b', {}, money(due))), o.lines.some(l => !l.item && !l.price) && h('p', { class: 'meant' }, t('plus'))), o.no && h('p', { class: 'sub' }, `${o.shop.name} · ${t('bill')} ${o.no} · ${shown(o.done, lang)}${o.shop.gst !== 'none' ? ` · GSTIN ${o.shop.gstin}` : ''}`)),
    o.status === 'delivered' && verdict(o, token),
    o.parcel && h('section', { class: 'paper plain' }, h('h2', {}, t('parcel')), h('p', {}, h('b', {}, o.parcel.courier), ' ', o.parcel.awb), o.parcel.link && h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: o.parcel.link }, t('follow'))),
    o.paid > 0 && h('p', { class: 'notice' }, t('paidonline', { m: money(o.paid) })),
    h('div', { class: 'row' },
      shop.online && ['accepted', 'out'].includes(o.status) && o.paid < due && h('button', { type: 'button', class: o.pay === 'card' ? 'go' : 'tool', onclick: e => busy(e.currentTarget, async () => { const r = await api('order/pay', { token, here: place('') }); if (!r.url) return drawOrder(token); keep.set('paying', token); location.href = r.url; }) }, t('payonline', { m: money(due - o.paid) })),
      o.pay === 'upi' && !o.paid && o.shop.upi && ['accepted', 'out'].includes(o.status) && h('a', { class: 'go', href: `upi://pay?pa=${encodeURIComponent(o.shop.upi)}&pn=${encodeURIComponent(o.shop.name)}&am=${(due / 100).toFixed(2)}&cu=INR&tn=${encodeURIComponent('Order ' + o.id)}` }, t('payupi', { m: money(due) })),
      o.shop.phone && h('a', { class: 'quiet strong', href: 'tel:+91' + o.shop.phone }, t('call')), o.no && h('button', { type: 'button', class: 'quiet strong', onclick: () => print() }, t('printbill')), ['new', 'asking'].includes(o.status) && b('cancel', t('cancel'), 'quiet', t('sure'))),
    noticeButton());
}

// Five stars, or "something is wrong", which the shop sees at the top of its orders.
function verdict(o, token) {
  if (Date.now() / 1000 - o.done > 14 * 86400) return null;
  if (o.trouble) return h('p', { class: 'notice' }, t('toldshop'));
  const send = (body, from) => busy(from, async () => { await api('order/verdict', { token, ...body }); toast(t('thanks')); await drawOrder(token); });
  const stars = h('div', { class: 'stars', role: 'group', 'aria-label': t('howwas') }, [1, 2, 3, 4, 5].map(n => { const b = h('button', { type: 'button', class: n <= o.stars ? 'on' : null, 'aria-pressed': String(n === o.stars), 'aria-label': t('nstars', { n }), onclick: () => send({ stars: n, said: said.elements.said.value }, b) }, '★'); return b; }));
  const said = h('form', { class: 'inline', onsubmit: e => { e.preventDefault(); if (said.elements.said.value.trim()) send({ trouble: said.elements.said.value }, said); } }, field(t('words'), { name: 'said', maxlength: 300 }), h('button', { class: 'quiet strong' }, t('wrong')));
  return h('section', { class: 'paper plain' }, h('h2', {}, t('howwas')), stars, said);
}

function noticeButton() {
  if (!keep.get('me') || !canPush(shop.push) || Notification.permission === 'granted') return null;
  const x = h('button', { type: 'button', class: 'tool', onclick: () => busy(x, async () => { await subscribe(shop.push, s => api('me/push', { ...s, me: keep.get('me') })); toast(t('notifyon')); x.remove(); }) }, t('notify'));
  return x;
}

// ---- the family's page

function drawMe() {
  const me = shop.me;
  if (!me) return page(h1(t('hello')), h('p', { class: 'sub' }, t('hellonote')), h('a', { class: 'go', href: '#/' }, t('start')));
  const act = (body, btn) => busy(btn, async () => { shop.me = await api('me', { me: keep.get('me'), ...body }); drawMe(); });
  const add = h('form', { class: 'inline', onsubmit: e => { e.preventDefault(); act({ do: 'med', ...Object.fromEntries(new FormData(add)) }, add); } }, field(t('name'), { name: 'name', required: true, maxlength: 80 }), field(t('expiry'), { name: 'expiry', required: true, placeholder: '05/2027' }), h('button', { class: 'quiet strong' }, t('save')));
  const what = { order: 'order', paid: 'paid', due: 'olddue', return: 'returned', para: 'para', online: 'l_online', prepaid: 'l_prepaid', refund: 'l_refund', cheque: 'l_cheque', bounced: 'l_bounced', charge: 'l_charge' }, link = place('#/hello/' + keep.get('me'));
  page(h1(me.name),
    (me.credit || me.due > 0 || me.ledger.length > 0) && h('section', { class: 'paper' }, h('h2', {}, t('due')), h('p', { class: 'owed' }, me.due > 0 ? money(me.due) : me.due < 0 ? t('ahead', { m: money(-me.due) }) : t('clear')), few(me.ledger.map(l => h('li', {}, h('span', {}, shown(l.t, lang)), h('span', {}, t(what[l.what])), h('b', { class: l.amount < 0 ? 'in' : null }, money(Math.abs(l.amount))))), 6, 'ledger')),
    me.points > 0 && h('p', { class: 'big' }, h('b', {}, money(me.points)), ' ', t('inpoints')),
    standing(me),
    h('section', { class: 'block' }, h('h2', {}, t('athome')), h('p', { class: 'sub' }, t('athomenote')), h('a', { class: 'tool', target: '_blank', rel: 'noopener', href: whatsapp('', t('athometext', { u: link })) }, t('sharehome'))),
    h('section', { class: 'paper' }, h('h2', {}, t('meds')), h('p', { class: 'sub' }, t('mednote')), h('ul', { class: 'ledger' }, me.meds.map(m => { const x = h('button', { type: 'button', class: 'quiet', 'aria-label': `${t('remove')} ${m.name}`, onclick: () => act({ do: 'unmed', id: m.id }, x) }, t('remove')); return h('li', {}, h('span', { class: 'grow' }, h('strong', {}, m.name), h('span', { class: m.days < 31 ? 'meant warn' : 'meant' }, m.days < 0 ? t('expired') : `${shown(m.expiry, lang)} · ${t('daysleft', { n: m.days })}`)), x); })), add),
    h('section', { class: 'block' }, h('h2', {}, t('remind')), h('label', { class: 'tick' }, h('input', { type: 'checkbox', checked: !!me.remind, onchange: e => act({ do: 'remind', on: e.target.checked }) }), h('span', {}, t('remindme'))), me.remind ? noticeButton() : null),
    me.orders.length > 0 && h('section', { class: 'block' }, h('h2', {}, t('lists')), few(me.orders.map(o => h('li', {}, h('a', { href: '#/order/' + o.token }, h('strong', {}, shown(o.created, lang)), h('span', {}, o.lines.map(l => l.name).join(', ')), h('b', {}, money(o.due))), h('button', { type: 'button', class: 'quiet strong', onclick: () => putAll(o.lines.filter(l => l.item).map(l => [l.item, l.qty])) }, t('again')))), 5, 'past')));
}

// A long list shows its first rows until asked for the rest.
function few(rows, n, cls) {
  const ul = h('ul', { class: cls }, rows.slice(0, n)), more = rows.length > n && h('button', { type: 'button', class: 'quiet strong', onclick: () => { ul.append(...rows.slice(n)); more.remove(); rows[n].querySelector('a, button')?.focus(); } }, t('older'));
  return [ul, more];
}

// The same things on the same days, such as milk every morning.
function standing(me) {
  const send = (body, from) => busy(from, async () => { shop.me = await api('standing', { me: keep.get('me'), ...body }); drawMe(); });
  const days = [...Array(7).keys()], short = n => new Intl.DateTimeFormat(lang + '-IN', { weekday: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(2027, 0, 4 + n)));      // 4 January 2027 is a Monday
  const goods = shop.items.filter(i => !i.expiry), pick = (name, label, rows) => h('label', { class: 'field' }, h('span', {}, label), h('select', { name }, rows.map(([v, text]) => h('option', { value: v }, text))));
  const amount = h('span', { class: 'field' }), item = pick('item', t('what'), goods.map(i => [i.item, `${i.name} ${pack(i)}`]));
  let qty = 1;
  const fill = () => { const i = goods.find(x => x.item === +item.control.value); qty = i.per > 1 ? 1000 : 1; amount.replaceChildren(h('span', {}, t('howmuch')), stepper(qty, 30 * i.per, n => { qty = n; }, i.name, { less: t('less'), plus: t('plusone'), step: i.step, say: n => much(n, i) })); };
  const times = [...new Map(shop.rounds.map(r => [r.id, r])).values()];
  const form = h('form', { class: 'plain more', onsubmit: e => { e.preventDefault(); const f = new FormData(form); send({ do: 'add', item: f.get('item'), qty, days: f.getAll('day').join(''), round: f.get('round') || undefined }, form); } }, item, amount,
    h('fieldset', {}, h('legend', { class: 'small' }, t('whichdays')), h('div', { class: 'days' }, days.map(n => h('label', { class: 'day' }, h('input', { type: 'checkbox', name: 'day', value: n, checked: true }), h('span', {}, short(n)))))),
    times.length > 0 && pick('round', t('whatround'), times.map(r => [r.id, `${clock(r.time)}, ${r.area}`])), h('button', { class: 'go' }, t('addstanding')));
  if (goods.length) { item.querySelector('select').addEventListener('change', fill); fill(); }
  const away = me.standing.find(s => s.away)?.away, until = h('input', { type: 'date', 'aria-label': t('awayuntil'), onchange: e => e.target.value && send({ do: 'away', until: e.target.value }, until) });
  return h('section', { class: 'paper' }, h('h2', {}, t('standing')), h('p', { class: 'sub' }, t('standingnote')),
    me.standing.length > 0 && [h('ul', { class: 'ledger' }, me.standing.map(s => { const x = h('button', { type: 'button', class: 'quiet', 'aria-label': `${t('remove')} ${s.name}`, onclick: () => send({ do: 'drop', id: s.id }, x) }, t('remove')), i = { per: s.loose ? 1000 : 1, unit: s.unit }; return h('li', {}, h('span', { class: 'grow' }, h('strong', {}, `${s.name} ${s.loose ? much(s.qty, i) : `${s.unit} × ${s.qty}`}`), h('span', { class: 'meant' }, s.days.length === 7 ? t('everyday') : [...s.days].map(d => short(+d)).join(', '))), x); })),
      h('div', { class: 'row' }, away ? [h('span', {}, t('paused', { d: shown(away, lang) })), h('button', { type: 'button', class: 'quiet strong', onclick: e => send({ do: 'away' }, e.currentTarget) }, t('goon'))] : h('label', { class: 'mini' }, t('awayuntil'), until))],
    goods.length > 0 && h('details', {}, h('summary', {}, t('newstanding')), form));
}

// ---- referring neighbours

async function drawEarn(token) {
  token ??= keep.get('earn') ?? shop.me?.affiliate;
  const s = shop.shop;
  if (!token) {
    const who = shop.me ?? keep.get('who', {});
    const f = h('form', { class: 'paper plain', onsubmit: e => { e.preventDefault(); busy(f, async () => { const out = await api('join', Object.fromEntries(new FormData(f))); keep.set('earn', out.token); await drawEarn(out.token); }); } },
      field(t('name'), { name: 'name', required: true, autocomplete: 'name', maxlength: 60, value: who.name ?? '' }), field(t('phone'), { name: 'phone', type: 'tel', inputmode: 'numeric', required: true, autocomplete: 'tel-national', value: who.phone ?? '' }), field(t('upiid'), { name: 'upi', maxlength: 60, placeholder: 'name@bank', spellcheck: 'false' }), h('button', { class: 'go wide' }, t('getcode')));
    return page(h1(t('earn', { p: s.ref_pct })), h('p', { class: 'sub' }, t('earnnote', { p: s.ref_pct, n: s.ref_orders })), f);
  }
  const a = await api('affiliate?token=' + encodeURIComponent(token)), link = place('#/from/' + a.code);
  keep.set('earn', token);
  const stat = (v, k) => h('p', {}, h('b', {}, v), h('span', {}, k));
  page(h1(t('earn', { p: a.pct })), a.status !== 'active' && h('p', { class: 'notice' }, t(a.status === 'waiting' ? 'waiting' : 'stopped')),
    h('section', { class: 'paper code' }, h('div', {}, h('span', { class: 'meant' }, t('codeis')), h('p', { class: 'thecode' }, a.code), a.status === 'active' && h('a', { class: 'go', target: '_blank', rel: 'noopener', href: whatsapp('', t('sharetext', { s: a.shop, u: link })) }, t('share'))), a.status === 'active' && qr(link, link)),
    h('div', { class: 'stats' }, stat(a.people, t('families')), stat(money(a.earned), t('earned')), stat(money(a.earned - a.paid), t('topay'))),
    h('p', { class: 'sub' }, t('earnnote', { p: a.pct, n: a.ref_orders })),
    a.payouts.length > 0 && h('section', { class: 'paper' }, h('h2', {}, t('payouts')), h('ul', { class: 'ledger' }, a.payouts.map(p => h('li', {}, h('span', {}, shown(p.t, lang)), h('b', { class: 'in' }, money(p.amount)))))));
}

// ---- finding the way

const route = () => location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);

async function draw(moved) {
  clearInterval(orderTimer);
  hush();
  let [r, x] = route();
  if (r === 'hello' && x) { if (keep.get('me') !== x) keep.set('known', {}); keep.set('me', x); history.replaceState(null, '', '#/me'); shop = null; r = 'me'; }
  if (r === 'from' && x) { keep.set('code', x); history.replaceState(null, '', '#/'); r = ''; }
  if (location.search.includes('razorpay_payment_link_id')) {          // back from the payment page. The shop asks Razorpay itself whether the money came
    const token = keep.get('paying');
    keep.set('paying', null);
    if (token) await api('order/paid', { token }).catch(() => {});
    history.replaceState(null, '', location.pathname + (token ? '#/order/' + token : ''));
    [r, x] = route();
  }
  try {
    if (!shop) await load(); else drawCloth();
    if (r === 'me' && moved) { await load().catch(() => {}); if (route()[0] !== r) return; }   // the khata may have changed since
    if (r === 'shelf') drawShelf();
    else if (r === 'send') drawSend();
    else if (r === 'me') drawMe();
    else if (r === 'earn') await drawEarn(x);
    else if (r === 'order' && x) { await drawOrder(x); orderTimer = setInterval(() => document.visibilityState === 'visible' && drawOrder(x, true).catch(() => {}), 15000); }
    else drawList();
  } catch (e) {
    page(h1(say.word(e.message)), h('button', { type: 'button', class: 'go', onclick: () => draw() }, t('retry')));
  }
  drawFoot();
  if (moved) { scrollTo(0, 0); main.querySelector('h1')?.focus({ preventScroll: true }); }
}

addEventListener('hashchange', () => draw(true));
main.append(h('p', { class: 'sub' }, t('loading')));
offline();
setInterval(() => document.visibilityState === 'visible' && route()[0] === '' && shop && share(0), 8000);
draw();
