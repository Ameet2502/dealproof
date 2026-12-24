'use strict';
window.addEventListener('error', () => { const s = document.getElementById('state'); if (s && document.getElementById('board').hidden) { s.hidden = false; s.textContent = 'This page didn\'t load properly. Reload it, and if that doesn\'t help, try again in 10 minutes.'; } });
const $ = id => document.getElementById(id);
let data = null, busy = false, token = '', talk = [];
try { token = localStorage.getItem('vc-token') || ''; } catch (e) { /* private window: stay signed in for this visit only */ }

function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) { if (k === 'on') e.addEventListener(v[0], v[1]); else if (k in e && k !== 'list') e[k] = v; else e.setAttribute(k, v); }
  e.append(...kids.filter(k => k !== null && k !== undefined && k !== ''));
  return e;
}
const safe = u => /^https?:\/\/[^\s]+$/i.test(u || '') ? u : '';
const link = (u, text) => safe(u) ? el('a', { href: u, target: '_blank', rel: 'noopener noreferrer' }, text) : document.createTextNode(text);
const site = u => String(u).replace(/^https?:\/\/(www\.)?/, '').split(/[/?#]/)[0];
const day = d => { const t = new Date(d + 'T00:00:00'); return isNaN(t) ? String(d || '') : t.toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' }); };
const count = (n, one, many) => n + ' ' + (n === 1 ? one : many);

async function call(ask, seconds = 45) {
  if (!/^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(window.BACKEND || '')) throw new Error('This page isn\'t connected to its Sheet yet.');
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), seconds * 1000);
  try {
    // Plain text keeps the browser from asking the backend for permission first, which Google's servers don't answer.
    const r = await fetch(window.BACKEND, { method: 'POST', credentials: 'omit', redirect: 'follow', signal: stop.signal, headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify({ ...ask, token }) });
    const got = await r.json();
    if (got.signin && token) { keep(''); await load(); }
    return got;
  } catch (e) {
    throw new Error(e.name === 'AbortError' ? 'It took too long. Try again.' : 'The page couldn\'t reach its backend. Check your connection, then try again.');
  } finally { clearTimeout(timer); }
}
function keep(t) { token = t; try { if (t) localStorage.setItem('vc-token', t); else localStorage.removeItem('vc-token'); } catch (e) { /* this visit only */ } }

// The page first shows the copy that was saved with it, then the live list. If the backend is down, the copy stays.
let saved = null, once = false;
async function copy(file) { const r = await fetch(file, { credentials: 'omit', signal: AbortSignal.timeout(8000) }); if (!r.ok) throw new Error('no copy'); return r.json(); }
const same = (a, b) => ['sectors', 'startups', 'timeline', 'reports', 'news', 'openings', 'vcs', 'funds', 'deals', 'rivals', 'where', 'stages'].every(k => JSON.stringify(a[k]) === JSON.stringify(b[k]));
async function load() {
  let done = false;
  const early = copy('board.json').then(b => { if (Array.isArray(b.startups) && b.saved) { saved = b; if (!token && !done && !data) { data = b; paint(); } } }).catch(() => { /* no copy was published */ });
  try {
    const got = await call({ do: 'board' });
    if (got.error) throw new Error(got.error);
    done = true; const before = data; data = got; $('stale').hidden = true;
    paint(before && !before.closed && !before.owner && !got.owner && !got.closed && same(before, got));
  } catch (e) {
    done = true; await early;
    const again = el('button', { on: ['click', e2 => { e2.target.disabled = true; e2.target.textContent = 'Trying'; load(); }] }, 'Try again');
    if (saved) { data = saved; paint(); $('stale').hidden = false; $('stale').replaceChildren('Showing the list saved on ' + new Date(saved.saved).toLocaleString('en-IN', { day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' }) + '. The live part isn\'t answering, so the chat and sign-in are off for now. ', again); return; }
    $('state').hidden = false; $('state').replaceChildren(e.message + ' ', again);
  }
}

function paint(quiet) { // quiet: the list is already on screen, so nothing the reader opened is closed again
  const owner = !!data.owner;
  $('who').replaceChildren(owner ? el('button', { on: ['click', () => { keep(''); location.reload(); }] }, 'Sign out') : el('button', { on: ['click', () => { show('chat'); $('owner').open = true; $('pass').focus(); }] }, 'Owner sign-in'));
  const guest = !owner && !data.closed && data.ask > 0;
  $('ask').hidden = !owner && !guest; $('log').hidden = !!data.closed; $('owner').hidden = owner; $('terms').hidden = !guest;
  $('text').maxLength = owner ? 2000 : 400; $('text').placeholder = owner ? 'Ask, or tell it what to change' : 'Ask about these startups'; $('keytab').hidden = !owner;
  if (data.closed) { $('state').hidden = false; $('state').textContent = 'This page is private. Enter the passcode to see it.'; $('board').hidden = true; $('owner').open = true; show('chat'); return; }
  $('state').hidden = true; $('board').hidden = false;
  if (!quiet) draw(); else list.ask();
  if (owner) { keys(); earlier(); } else if (!talk.length) welcome(guest, data === saved);
  if (!once) { once = true; const name = new URLSearchParams(location.search).get('report'); if (name) openReport(name.slice(0, 80), el('button'), $('state')).then(() => { if ($('state').textContent) $('state').hidden = false; }); }
}

function draw() {
  const all = data.startups, newest = all.length ? all[0].Date : '', today = all.filter(x => x.Date === newest).length;
  $('head').textContent = all.length ? count(today, 'new startup', 'new startups') + ' on ' + day(newest) : 'No startups yet';
  $('sub').textContent = (data.sectors.length ? 'Watching ' + data.sectors.join(', ') + (data.where ? ', ' + (data.where === 'Global' ? 'worldwide' : 'in ' + data.where) : '') + (data.stages ? ', ' + data.stages : '') + '. ' : '') + (all.length ? count(all.length, 'startup', 'startups') + ' in the list.' : 'The first ones arrive after the next morning run.');
  const tally = {}; all.forEach(x => { const s = x.Sector || 'Not sorted yet'; tally[s] = (tally[s] || 0) + 1; });
  const sorted = Object.entries(tally).sort((a, b) => b[1] - a[1]);
  choices(sorted);
  $('bars').replaceChildren(...(sorted.length > 1 ? [el('h2', {}, 'Startups by sector'), el('ul', {}, ...sorted.map(([s, n]) => el('li', {}, el('div', {}, s), bar(n / sorted[0][1]), el('span', {}, String(n)))))] : []));
  list(); investors(); rivals();
  const news = {}; data.news.forEach(n => (news[n.Type || 'News'] = news[n.Type || 'News'] || []).push(n));
  $('news').replaceChildren(...(data.news.length ? Object.entries(news).flatMap(([k, v]) => [el('h2', {}, k), items(v.map(n => [n.Link, n.Headline, [n.Site, day(n.Date)]]))]) : [el('p', { className: 'soft' }, 'No news yet. It arrives with the next morning run.')]));
  $('openings').replaceChildren(...(data.openings.length ? [items(data.openings.map(o => [o.Link, o.Role, [o.Site, day(o.Date), o.Status && o.Status !== 'New' ? o.Status : '']]))] : [el('p', { className: 'soft' }, 'No openings yet. They need a web search key, then arrive with the next morning run.')]));
}
function bar(part) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), r = document.createElementNS(NS, 'rect');
  s.setAttribute('viewBox', '0 0 100 10'); s.setAttribute('preserveAspectRatio', 'none'); s.setAttribute('aria-hidden', 'true'); r.setAttribute('width', (part * 100).toFixed(1)); r.setAttribute('height', '10'); s.append(r); return s;
}
const items = rows => el('ul', { className: 'items' }, ...rows.map(([u, t, more]) => el('li', {}, link(u, t || site(u)), el('small', {}, more.filter(Boolean).join(', ')))));

// ---- filters: each person picks what to see. The choice stays in their browser, and in the link they copy.
const RATE = { '₹': 1, '$': 92, '€': 105, '£': 122 }; // rupees in each, only to put rounds into size groups
const PICKS = ['type', 'stage', 'size', 'country', 'city', 'found', 'status'], TICKS = ['rev', 'rep'];
const start = () => ({ q: '', sector: [], sort: '', type: '', stage: '', size: '', country: '', city: '', found: '', status: '', rev: '', rep: '' });
let pick = start(), shown = [];
const sectorOf = x => x.Sector || 'Not sorted yet';
function crore(t) { // "$26M", "$1.9 million" or "₹150 crore", in crore rupees
  const m = String(t || '').replace(/,/g, '').match(/^([₹$€£])\s*([\d.]+)\s*(crore|cr|lakh|million|mn|m|billion|bn|b)?\b/i); if (!m) return null;
  const n = Number(m[2]) * ({ cr: 1e7, la: 1e5, mi: 1e6, mn: 1e6, m: 1e6, bi: 1e9, bn: 1e9, b: 1e9 }[(m[3] || '').toLowerCase().slice(0, 2)] || 1);
  return n * RATE[m[1]] / 1e7;
}
const stageOf = x => { const s = String(x['Company Stage'] || ''), n = (s.match(/series\s+([a-z])/i) || [])[1]; return n ? (/a/i.test(n) ? 'Series A' : 'Series B or later') : /seed|angel/i.test(s) ? 'Seed or earlier' : s ? 'Other' : 'Not stated'; };
const sizeOf = x => { const n = crore(x['Latest Round Amount']); return n === null ? 'Not public' : n < 25 ? 'Under ₹25 crore' : n <= 100 ? '₹25 to 100 crore' : 'Over ₹100 crore'; };
const known = x => !!x['Annual Revenue or Profit'] && !/^not public$/i.test(x['Annual Revenue or Profit']);
const age = x => (Date.now() - new Date(x.Date + 'T00:00:00')) / 864e5;
const TESTS = {
  q: (x, v) => v.toLowerCase().split(/\s+/).every(w => Object.values(x).join(' ').toLowerCase().includes(w)), sector: (x, v) => v.includes(sectorOf(x)), type: (x, v) => x.Subsector === v, stage: (x, v) => stageOf(x) === v, size: (x, v) => sizeOf(x) === v,
  country: (x, v) => x.Country === v, city: (x, v) => x.City === v, found: (x, v) => age(x) < Number(v), status: (x, v) => v === 'Not passed' ? x.Status !== 'Passed' : (x.Status || 'New') === v, rev: known, rep: x => hasReport(x),
};
const active = () => Object.keys(TESTS).filter(k => pick[k].length && (k !== 'status' || data.owner));
const fits = (x, skip) => active().every(k => k === skip || TESTS[k](x, pick[k]));

function readPick() { // a link wins over what this browser remembers
  const from = new URLSearchParams(location.search), keys = Object.keys(pick); let old = {};
  try { old = JSON.parse(localStorage.getItem('vc-view') || '{}') || {}; } catch (e) { /* nothing remembered */ }
  const linked = keys.some(k => from.has(k)), got = k => linked ? from.get(k) || '' : old[k];
  keys.forEach(k => { const v = got(k); if (k === 'sector') pick[k] = (Array.isArray(v) ? v : String(v || '').split('|')).filter(t => typeof t === 'string' && t).slice(0, 12); else if (typeof v === 'string') pick[k] = v.slice(0, 80); });
}
function address() { const u = new URLSearchParams(); Object.keys(pick).forEach(k => { if (pick[k].length && k !== 'status') u.set(k, k === 'sector' ? pick[k].join('|') : pick[k]); }); return location.pathname + (String(u) ? '?' + u : ''); }
function savePick() {
  try { const keep = { ...pick, q: '' }; localStorage.setItem('vc-view', JSON.stringify(keep)); } catch (e) { /* this visit only */ }
  try { window.history.replaceState(null, '', address()); } catch (e) { /* the filters still work */ }
}
function choices(sorted) { // offers only what is really in the list, with how many
  pick.sector = pick.sector.filter(s => sorted.some(([t]) => t === s));
  $('sectors').replaceChildren(...sorted.map(([s]) => { const n = data.startups.filter(x => sectorOf(x) === s && fits(x, 'sector')).length; const on = pick.sector.includes(s); return el('button', { type: 'button', 'aria-pressed': String(on), on: ['click', () => { pick.sector = pick.sector.includes(s) ? pick.sector.filter(t => t !== s) : [...pick.sector, s]; pick.type = ''; change(s); }] }, s + ' ', el('span', {}, String(n))); }));
  const fill = (id, any, order, of) => {
    const n = Object.create(null); data.startups.forEach(x => { if (id === 'type' && pick.sector.length && !pick.sector.includes(sectorOf(x))) return; const v = of(x); if (v) n[v] = (n[v] || 0) + (fits(x, id) ? 1 : 0); });
    const keys = (order || Object.keys(n).sort()).filter(k => k in n); if (pick[id] && !(pick[id] in n)) pick[id] = '';
    $(id).replaceChildren(el('option', { value: '' }, any), ...keys.map(k => el('option', { value: k }, k + ' (' + n[k] + ')'))); $(id).value = pick[id]; $(id).closest('label').hidden = !keys.length;
  };
  fill('type', 'All types', null, x => x.Subsector); fill('country', 'All countries', null, x => x.Country); fill('city', 'All cities', null, x => x.City);
  fill('stage', 'All stages', ['Seed or earlier', 'Series A', 'Series B or later', 'Other', 'Not stated'], stageOf);
  fill('size', 'Any size', ['Under ₹25 crore', '₹25 to 100 crore', 'Over ₹100 crore', 'Not public'], sizeOf);
  const plain = (id, rows) => { $(id).replaceChildren(...rows.map(([v, t]) => el('option', { value: v }, t))); if (!rows.some(r => r[0] === pick[id])) pick[id] = ''; $(id).value = pick[id]; };
  plain('found', [['', 'Any day'], ['7', 'Last 7 days'], ['30', 'Last 30 days']]);
  plain('status', [['', 'All'], ['Not passed', 'All except passed'], ...['New', 'Shortlisted', 'Passed', 'Contacted'].map(s => [s, s])]);
  $('statusbox').hidden = !data.owner; $('sort').value = pick.sort; if (!$('sort').value) $('sort').value = pick.sort = '';
  if ($('q').value.trim() !== pick.q) $('q').value = pick.q;
  TICKS.forEach(k => { $(k).checked = !!pick[k]; });
}
function change(focus) { savePick(); draw(); if (focus) { const b = [...$('sectors').children].find(e => e.firstChild.textContent.trim() === focus); if (b) b.focus(); } }
function openMore(on) { $('more').hidden = !on; $('moretoggle').setAttribute('aria-expanded', String(on)); }

function list() {
  const hits = shown = data.startups.filter(x => fits(x)), all = data.startups.length, used = active(), hidden = used.filter(k => PICKS.includes(k) || TICKS.includes(k)).length;
  if (pick.sort === 'big') hits.sort((a, b) => (crore(b['Latest Round Amount']) || 0) - (crore(a['Latest Round Amount']) || 0)); else if (pick.sort === 'az') hits.sort((a, b) => a['Company Name'].localeCompare(b['Company Name']));
  const out = []; let last = null;
  hits.forEach(x => { if (!pick.sort && x.Date !== last) { last = x.Date; out.push(el('h2', { className: 'day' }, day(last))); } out.push(row(x)); });
  $('list').replaceChildren(...(out.length ? out : [el('p', { className: 'soft' }, all ? 'No startup fits all of these filters. Take one off, or clear them.' : 'Nothing here yet.')]));
  $('shown').textContent = !all ? '' : used.length ? 'Showing ' + hits.length + ' of ' + all : 'Showing all ' + all;
  $('moretoggle').textContent = 'More filters' + (hidden ? ' (' + hidden + ' on)' : '');
  $('clear').hidden = !used.length; $('copy').hidden = !used.length && !pick.sort; $('copy').textContent = 'Copy link to this view';
  list.ask();
}
list.ask = () => { $('askshown').hidden = $('ask').hidden || !active().length || shown.length < 2 || shown.length > 8; };
const when = d => { const p = String(d).split('-').map(Number), t = new Date(p[0], (p[1] || 1) - 1, p[2] || 1); return !p[0] || isNaN(t) ? String(d || '') : t.toLocaleDateString('en-IN', p[2] ? { day: 'numeric', month: 'short', year: 'numeric' } : { month: 'short', year: 'numeric' }); };
function past(x) { // its dated history, newest first
  const mine = (data.timeline || []).filter(t => t['Company Name'] === x['Company Name']).sort((a, b) => String(a.When) < String(b.When) ? 1 : -1);
  return mine.length ? el('div', { className: 'past' }, el('h3', {}, 'Over time'), el('ol', {}, ...mine.map(t => el('li', { className: t.Type === 'Trouble' ? 'alert' : '' }, el('span', { className: 'soft' }, when(t.When)), el('div', {}, link(t.Source, t['What happened']), el('small', {}, t.Type)))))) : '';
}
function row(x) {
  const facts = [['Founders', x.Founders], ['Round', [x['Latest Round Amount'], x['Company Stage']].filter(Boolean).join(', ')], ['Lead investor', x['Lead Investor']], ['Investors', x.Investors && x.Investors !== x['Lead Investor'] ? x.Investors : ''], ['Sector', [x.Sector, x.Subsector].filter(Boolean).join(', ')], ['Based in', [x.City, x.Country].filter(Boolean).join(', ')],
    ['Accounts', x['Annual Revenue or Profit'] && (safe(x['Accounts Source']) ? link(x['Accounts Source'], x['Annual Revenue or Profit']) : x['Annual Revenue or Profit'])], ['Deck', safe(x.Deck) ? link(x.Deck, 'Public deck') : x.Deck], ['Source', safe(x.Source) && link(x.Source, site(x.Source))],
    ['DealProof', [x['DealProof View'], x['DealProof Why']].filter(Boolean).join('. ')], ['AI view', x['AI View']], ['Why look', x['Why Look']], ['Main risk', x['Main Risk']], ['Ask the founder', x['Ask The Founder']], ['Reading order', x['Reading Order'] !== undefined && x.Why ? x['Reading Order'] + ' of 100: ' + x.Why : ''], ['Last checked', x['Last Checked'] && when(x['Last Checked'])], ['My notes', x['My Notes']]].filter(f => f[1]);
  const status = x.Status && x.Status !== 'New' ? el('span', { className: 'tag ' + x.Status }, x.Status) : '';
  const wrong = el('p', { className: 'bad', role: 'alert' });
  const mark = to => el('button', { on: ['click', async e => {
    e.target.disabled = true; wrong.textContent = '';
    try { const r = await call({ do: 'mark', company: x['Company Name'], status: to }); if (r.error) throw new Error(r.error); x.Status = to; draw(); } catch (err) { e.target.disabled = false; wrong.textContent = err.message; }
  }] }, { Shortlisted: 'Shortlist', Passed: 'Pass', Contacted: 'Mark contacted', New: 'Back to new' }[to]);
  return el('details', {}, el('summary', {}, el('span', { className: 'name' }, x['Company Name'], status), el('span', { className: 'round' }, x['Latest Round Amount'] || ''), el('span', { className: 'what' }, x.Overview ? whole(x.Overview) : [x.Sector, x.Subsector].filter(Boolean).join(', ') || 'What it does isn\'t clear from the story')),
    el('dl', { className: 'facts' }, ...facts.flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, v)])), past(x),
    reportBar(x, wrong),
    data.owner ? el('div', { className: 'acts' }, ...['Shortlisted', 'Passed', 'Contacted', 'New'].filter(s => s !== (x.Status || 'New')).map(mark)) : '');
}

// ---- investors: worked out from the rounds and funds that were read
const vpick = { vq: '', vsort: '', vsector: '', vstage: '', vcountry: '', vfund: '' };
const low = t => String(t || '').toLowerCase();
function investors() {
  const deals = data.deals || [], funds = data.funds || [], on = f => el('li', {}, link(f.Source, f['VC Name'] + ': ' + [f.Fund, f.Size === 'Not public' ? '' : f.Size].filter(Boolean).join(', ')), el('small', {}, [f.Progress, when(f.Date), f.Focus && 'Invests in: ' + f.Focus].filter(Boolean).join('. ')));
  const first = funds.slice(0, 6), rest = funds.slice(6);
  $('funds').replaceChildren(el('h2', {}, 'VCs that raised a fund'), ...(funds.length ? [el('ul', { className: 'items' }, ...first.map(on)), rest.length ? el('details', { className: 'rest' }, el('summary', {}, 'Show ' + count(rest.length, 'more fund', 'more funds')), el('ul', { className: 'items' }, ...rest.map(on))) : ''].filter(Boolean) : [el('p', { className: 'soft' }, 'None found yet. New ones arrive with the morning run.')]));
  const sectors = d => d.Sector, fill = (id, any, of, order) => { const n = {}; deals.forEach(d => { const v = of(d); if (v) n[v] = 1; }); const keys = (order || Object.keys(n).sort()).filter(k => n[k]); if (!n[vpick[id]]) vpick[id] = ''; $(id).replaceChildren(el('option', { value: '' }, any), ...keys.map(k => el('option', { value: k }, k))); $(id).value = vpick[id]; $(id).closest('label').hidden = !keys.length; };
  fill('vsector', 'All sectors', sectors); fill('vstage', 'All stages', d => stageOf({ 'Company Stage': d.Stage }).replace(/^(Not stated|Other)$/, ''), ['Seed or earlier', 'Series A', 'Series B or later']); fill('vcountry', 'All countries', d => d.Country);
  vclist();
}
function vclist() {
  const by = {}, get = n => (by[n] = by[n] || { name: n, deals: [], funds: [], row: {} });
  (data.vcs || []).forEach(v => { get(v['VC Name']).row = v; }); (data.deals || []).forEach(d => get(d['VC Name']).deals.push(d)); (data.funds || []).forEach(f => get(f['VC Name']).funds.push(f));
  const all = Object.values(by), fit = d => (!vpick.vsector || d.Sector === vpick.vsector) && (!vpick.vstage || stageOf({ 'Company Stage': d.Stage }) === vpick.vstage) && (!vpick.vcountry || d.Country === vpick.vcountry);
  const narrow = vpick.vsector || vpick.vstage || vpick.vcountry, words = low(vpick.vq).split(/\s+/).filter(Boolean), last = v => [v.deals[0]?.Date, v.funds[0]?.Date].filter(Boolean).sort().pop() || '';
  const hits = all.map(v => ({ ...v, fits: v.deals.filter(fit) })).filter(v => (!narrow || v.fits.length) && (!vpick.vfund || v.funds.length) && words.every(w => low(v.name + ' ' + v.deals.map(d => d['Company Name']).join(' ')).includes(w)));
  hits.sort(vpick.vsort === 'az' ? (a, b) => a.name.localeCompare(b.name) : vpick.vsort === 'many' ? (a, b) => b.fits.length - a.fits.length || a.name.localeCompare(b.name) : (a, b) => String(last(b)).localeCompare(String(last(a))) || b.fits.length - a.fits.length);
  $('vclist').replaceChildren(...(hits.length ? hits.slice(0, 120).map(v => vcrow(v)) : [el('p', { className: 'soft' }, all.length ? 'No VC fits these filters. Take one off, or clear them.' : 'No VC yet. They come from the rounds in the news, starting with the next morning run.')]));
  const used = narrow || vpick.vfund || words.length;
  $('vshown').textContent = !all.length ? '' : used ? 'Showing ' + hits.length + ' of ' + all.length : count(all.length, 'investor', 'investors') + ' seen so far'; $('vclear').hidden = !used;
}
function vcrow(v) {
  const top = list => { const n = {}; list.filter(Boolean).forEach(k => { n[k] = (n[k] || 0) + 1; }); return Object.keys(n).sort((a, b) => n[b] - n[a]).slice(0, 3).join(', '); };
  const facts = [['Rounds led', String(v.deals.filter(d => d.Role === 'Led').length)], ['Sectors', top(v.deals.map(d => d.Sector))], ['Countries', top(v.deals.map(d => d.Country))], ['My notes', v.row['My Notes']]].filter(f => f[1]);
  return el('details', {}, el('summary', {}, el('span', { className: 'name' }, v.name), el('span', { className: 'round' }, v.deals.length ? count(v.deals.length, 'deal', 'deals') : ''), el('span', { className: 'what' }, v.deals.length ? 'Invested in ' + v.deals.slice(0, 3).map(d => d['Company Name']).join(', ') + (v.deals.length > 3 ? ' and ' + (v.deals.length - 3) + ' more' : '') + (v.funds.length ? '. Raised a fund' : '') : 'Raised a fund' + (/\d/.test(v.funds[0]?.Size) ? ' of ' + v.funds[0].Size : ''))),
    el('dl', { className: 'facts' }, ...facts.flatMap(([k, t]) => [el('dt', {}, k), el('dd', {}, t)])),
    v.deals.length ? el('ul', { className: 'items' }, ...v.deals.slice(0, 20).map(d => el('li', {}, link(d.Source, d['Company Name']), el('small', {}, [d.Role === 'Led' ? 'Led the round' : 'Joined the round', d['Round Amount'], d.Stage, d.Sector, d.Country, when(d.Date)].filter(Boolean).join(', '))))) : '',
    v.funds.length ? el('ul', { className: 'items' }, ...v.funds.slice(0, 5).map(f => el('li', {}, link(f.Source, [f.Fund, f.Size].join(', ')), el('small', {}, [f.Progress, when(f.Date)].filter(Boolean).join(', '))))) : '');
}

// ---- competitors: found on request, each one named on a page that was read
let rfor = '';
function rivals() {
  const all = data.rivals || [], subjects = [...new Set(all.map(x => x['Checked For']))], where = $('rwhere').value;
  $('rform').hidden = !data.owner;
  $('rsectors').replaceChildren(...['AI', 'Fintech', 'Consumer', 'Legal tech'].map(n => el('button', { type: 'button', on: ['click', e => findRivals(n, '', e.target)] }, n)));
  if (!subjects.includes(rfor)) rfor = subjects[0] || '';
  $('rpick').hidden = !subjects.length;
  $('rfor').replaceChildren(...subjects.map(n => el('option', { value: n }, n === 'Law' ? 'Legal tech' : n))); $('rfor').value = rfor;
  const mine = all.filter(x => x['Checked For'] === rfor && (!where || x.Where === where)), out = [];
  ['India', 'Global', 'Country not shown'].forEach(g => {
    const rows = mine.filter(x => x.Where === g); if (!rows.length) return;
    out.push(el('h2', {}, (g === 'Global' ? 'Rest of the world' : g) + ' (' + rows.length + ')'), el('ul', { className: 'items' }, ...rows.map(x => el('li', {}, link(x.Source, x['Company Name']), el('div', {}, x['What It Does'] || ''), el('small', {}, [x.Country ? x.Country !== 'India' && x.Country : 'Country not confirmed', x['Money Raised'] && 'Raised ' + x['Money Raised'], site(x.Source)].filter(Boolean).join(', '))))));
  });
  $('rlist').replaceChildren(...(out.length ? [el('p', { className: 'soft' }, 'Checked on ' + when(mine[0].Date) + '. Only companies named on a public page are listed, so some rivals can be missing.'), ...out] : [el('p', { className: 'soft' }, subjects.length ? 'None in this part of the world.' : 'No check has been made yet.')]));
}
async function findRivals(name, what, button) {
  const wrong = $('rwrong'); wrong.textContent = '';
  if (busy) { wrong.textContent = 'Wait until the chat or the report has finished.'; return; }
  const label = button.textContent; busy = true; button.disabled = true; button.textContent = 'Searching the web';
  const poll = setInterval(async () => { try { const s = await call({ do: 'step' }, 15); if (s.step && busy) button.textContent = s.step; } catch (e) { /* still working */ } }, 4000);
  try { const r = await call({ do: 'rivals', company: name, what }, 340); if (r.error) throw new Error(r.error); rfor = r.name; $('rwhere').value = ''; await refresh(); $('rfor').focus(); } catch (e) { wrong.textContent = e.message; }
  clearInterval(poll); busy = false; button.disabled = false; button.textContent = label;
}

const whole = t => t[0].toUpperCase() + (t.length > 134 && !/[.!?)]$/.test(t) ? t.slice(1).replace(/[\s,;:(]+\S*$/, '') + '...' : t.slice(1)); // older rows were cut inside a word
const hasReport = x => (data.reports || []).includes(x['Company Name']);
function reportBar(x, wrong) {
  if (!hasReport(x) && !data.owner) return '';
  const read = hasReport(x) ? el('button', { className: 'main', on: ['click', e => openReport(x['Company Name'], e.target, wrong)] }, 'Read the full report') : '';
  const make = data.owner ? el('button', { className: read ? '' : 'main', on: ['click', e => makeReport(x['Company Name'], e.target, wrong)] }, read ? 'Write it again' : 'Write a full report') : '';
  return el('div', { className: 'acts' }, read, make, wrong);
}
async function openReport(name, button, wrong) {
  const label = button.textContent; button.disabled = true; button.textContent = 'Opening'; wrong.textContent = '';
  try {
    let r; try { r = await call({ do: 'report', company: name }, 20); } catch (e) { const all = await copy('reports.json').catch(() => ({})); if (!Object.hasOwn(all, name)) throw e; r = { report: all[name] }; } // the backend is down
    if (r.error) throw new Error(r.error); showReport(r.report);
  } catch (e) { wrong.textContent = e.message; }
  button.disabled = false; button.textContent = label;
}
async function makeReport(name, button, wrong) {
  if (busy) { wrong.textContent = 'Wait until the chat has answered.'; return; }
  const label = button.textContent; busy = true; button.disabled = true; button.textContent = 'Searching the web'; wrong.textContent = '';
  const poll = setInterval(async () => { try { const s = await call({ do: 'step' }, 15); if (s.step && busy) button.textContent = s.step; } catch (e) { /* still working */ } }, 4000);
  try { const r = await call({ do: 'makereport', company: name }, 340); if (r.error) throw new Error(r.error); await refresh(); showReport(r.report); } catch (e) { wrong.textContent = e.message; }
  clearInterval(poll); busy = false; button.disabled = false; button.textContent = label;
}
function showReport(o) {
  const refs = l => l.src.map(n => el('a', { className: 'ref', href: '#src' + n, title: o.sources[n - 1] ? o.sources[n - 1].title : '', on: ['click', e => { e.preventDefault(); const t = document.getElementById('src' + n); if (t) t.scrollIntoView({ block: 'center' }); }] }, String(n)));
  const facts = (title, list, none) => [el('h2', {}, title), list.length ? el('ul', {}, ...list.map(l => el('li', {}, l.name ? el('b', {}, l.name + ': ') : '', l.text, ' ', ...refs(l)))) : el('p', { className: 'soft' }, none)];
  const plainList = (title, list) => list.length ? [el('h2', {}, title), el('ul', {}, ...list.map(t => el('li', {}, t)))] : [];
  const m = o.sums || { stake: [] };
  $('report').replaceChildren(el('div', { className: 'acts noprint' }, el('button', { on: ['click', () => { show('startups'); scrollTo(0, 0); }] }, 'Back to the list'), el('button', { on: ['click', () => print()] }, 'Print or save as PDF'), el('button', { on: ['click', e => share(location.origin + location.pathname + '?report=' + encodeURIComponent(o.name), e.target, 'Copy link to this report')] }, 'Copy link to this report')),
    el('h1', { tabIndex: -1, id: 'rtitle' }, o.name), el('p', { className: 'soft' }, 'Report of ' + day(o.day) + ', from ' + count(o.sources.length, 'public page', 'public pages') + '. The small numbers lead to the source of each fact.'),
    o.view ? el('div', { className: 'verdict ' + o.view }, el('b', {}, o.view), el('p', {}, o.why)) : '',
    ...plainList('Reasons to be interested', o.good),
    ...facts('What it does', o.about, 'Nothing checked was found.'), ...facts('Team', o.team, 'The public pages don\'t say who runs it.'), ...facts('Money', o.money, 'No round or revenue was found on a public page.'), ...facts('Customers and growth', o.traction, 'Not public. Ask the founder.'),
    ...facts(o.land === undefined ? 'Market in India' : o.land ? 'Market in ' + o.land : 'Market', o.market, 'No checked market figure was found.'), ...facts('Competitors', o.rivals, 'No competitor was named on the pages.'), ...(o.rules.length ? facts('Rules that matter', o.rules, '') : []),
    ...price(m, el), o.risks.length ? el('h2', {}, 'Risks') : '', o.risks.length ? el('table', {}, el('thead', {}, el('tr', {}, ...['Risk', 'Level', 'Why'].map(h => el('th', { scope: 'col' }, h)))), el('tbody', {}, ...o.risks.map(k => el('tr', {}, el('td', {}, k.kind), el('td', { className: 'lv ' + k.level }, k.level), el('td', {}, k.text))))) : '',
    ...plainList('Questions for the founder', o.asks), el('h2', {}, 'Sources'), el('ol', { className: 'sources' }, ...o.sources.map((x, i) => el('li', { id: 'src' + (i + 1) }, link(x.url, !x.title || /^https?:/.test(x.title) ? 'Document from ' + site(x.url) : x.title), ' ', el('small', {}, site(x.url))))),
    el('p', { className: 'soft' }, (o.missing.length ? 'Not found in public: ' + o.missing.join(', ') + '. ' : '') + (o.dropped ? count(o.dropped, 'line was', 'lines were') + ' left out because the source didn\'t prove it. ' : '') + 'The view, risks and questions are an AI\'s opinion, not investment advice.'));
  show('report'); scrollTo(0, 0); $('rtitle').focus({ preventScroll: true }); place(o.name); document.title = o.name + ', full report: VC Daily';
}
function price(m, el) {
  if (!m.stake.length && !m.paths) return [];
  const out = [el('h2', {}, 'What the numbers imply'), el('p', { className: 'soft' }, 'Arithmetic on assumptions, not facts about the company.')];
  if (m.stake.length) out.push(el('p', {}, 'If the round of ' + m.round + ' bought this share, the company would be worth:'), el('table', { className: 'slim' }, el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Share sold'), el('th', { scope: 'col' }, 'Worth after the round'))), el('tbody', {}, ...m.stake.map(x => el('tr', {}, el('td', {}, x.share + '%'), el('td', {}, x.worth))))),
    el('p', {}, 'At the 20% case and a price of 5 to 10 times yearly revenue, it would need ' + m.need + ' of revenue to be worth that.' + (m.times ? ' Its reported revenue is ' + m.paths.from + ', so the 20% case is a price of ' + m.times + ' times revenue.' : m.paths ? '' : ' No yearly revenue figure was found, so there is no projection.')));
  if (m.paths) out.push(el('p', {}, 'Revenue was ' + m.paths.from + ' in FY' + m.paths.year + '. If it grew every year by the rate shown:'), lines(m.paths), el('table', { className: 'slim' }, el('thead', {}, el('tr', {}, ...['Case', 'Growth a year', 'FY' + (m.paths.year + 5)].map(h => el('th', { scope: 'col' }, h)))), el('tbody', {}, ...m.paths.rows.map(r => el('tr', {}, el('td', {}, r.name), el('td', {}, Math.round((r.times - 1) * 100) + '%'), el('td', {}, r.end))))));
  return out;
}
function lines(p) { // three paths from one real number
  const NS = 'http://www.w3.org/2000/svg', mk = (t, a, text) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (text) e.textContent = text; return e; };
  const W = Math.min(560, Math.max(300, innerWidth - 32)), H = 240, L = 10, R = 150, T = 16, B = 30, max = Math.max(...p.rows.flatMap(r => r.values)), X = i => L + i * (W - L - R) / 5, Y = v => H - B - v / max * (H - T - B);
  const s = mk('svg', { viewBox: `0 0 ${W} ${H}`, class: 'paths', role: 'img', 'aria-label': p.rows.map(r => r.name + ' growth reaches ' + r.end).join(', ') });
  s.append(mk('line', { x1: L, x2: W - R, y1: H - B, y2: H - B, class: 'axis' }));
  for (let i = 0; i < 6; i++) s.append(mk('text', { x: X(i), y: H - 8, 'text-anchor': i ? 'middle' : 'start', class: 'tick' }, 'FY' + String(p.year + i).slice(2)));
  const ends = p.rows.map(r => ({ r, y: Y(r.values[5]) })).sort((a, b) => b.y - a.y); for (let i = 1; i < ends.length; i++) ends[i].y = Math.min(ends[i].y, ends[i - 1].y - 20);
  ends.forEach(({ r, y }) => { s.append(mk('polyline', { points: r.values.map((v, i) => X(i) + ',' + Y(v)).join(' '), class: 'path' }), mk('circle', { cx: X(5), cy: Y(r.values[5]), r: 4, class: 'dot' }), mk('text', { x: X(5) + 12, y: y + 5, class: 'end' }, r.name + ', ' + r.end)); });
  return s;
}

function keys() {
  $('keys').replaceChildren(el('h2', {}, 'Your keys'), el('p', { className: 'soft' }, 'Paste a key and save it. It goes straight to your Google script and is never shown again. Groq or Gemini gives the agent its reasoning, and Tavily or Exa gives it web search.'), ...data.keys.map(k => {
    const box = el('input', { type: 'password', autocomplete: 'off', placeholder: k.saved ? 'Saved. Paste a new one to replace it' : 'Paste the key' }), said = el('p', { role: 'status' }), go = el('button', { className: 'main' }, 'Save');
    return el('form', { className: 'key', on: ['submit', async e => {
      e.preventDefault(); if (!box.value.trim()) return; go.disabled = true; said.textContent = '';
      try { const r = await call({ do: 'key', name: k.name, value: box.value }); if (r.error) throw new Error(r.error); k.saved = true; box.value = ''; box.placeholder = 'Saved. Paste a new one to replace it'; said.className = 'ok'; said.textContent = 'Saved.'; } catch (err) { said.className = 'bad'; said.textContent = err.message; }
      go.disabled = false;
    }] }, el('label', {}, el('b', {}, k.label), box), go, said);
  }));
}

const log = $('log'), bottom = () => { log.scrollTop = log.scrollHeight; if (document.body.dataset.view === 'chat' && log.lastChild) log.lastChild.scrollIntoView({ block: 'nearest' }); };
function say(text, mine) {
  const p = el('p', { className: mine ? 'me' : '' }); let at = 0;
  if (mine) p.textContent = text; else { for (const m of text.matchAll(/https?:\/\/[^\s)\]"']+/g)) { p.append(text.slice(at, m.index), link(m[0], site(m[0]))); at = m.index + m[0].length; } p.append(text.slice(at)); }
  log.append(p); bottom(); return p;
}
const chips = list => el('div', { className: 'try' }, ...list.map(t => el('button', { on: ['click', () => send(t)] }, t)));
function welcome(open, off) {
  if (off) { log.replaceChildren(el('p', {}, 'The chat starts when the live list has loaded.')); return; }
  log.replaceChildren(el('p', {}, open ? 'Ask about the startups, their investors, new VC funds, the news or the openings on this page.' : 'Today\'s questions for visitors are used up. They start again tomorrow.'));
  if (open) log.append(chips(['Which startups here work on fintech?', 'Which VCs raised a new fund?', 'Which one looks most promising, and why?'].filter(t => !/fund/.test(t) || (data.funds || []).length)));
}
async function earlier() {
  let h; try { h = await call({ do: 'history' }); } catch (e) { return; }
  if (h.error || busy) return;
  log.replaceChildren();
  if (!h.ready) log.append(el('p', {}, 'Add an AI key first. ', el('button', { on: ['click', () => show('keys')] }, 'Open Keys')));
  else if (!h.web) log.append(el('p', {}, 'Web search is off, so I can only use what is already in the list. ', el('button', { on: ['click', () => show('keys')] }, 'Add a search key')));
  h.old.forEach(m => say(m.text, m.me));
  if (h.old.length) log.append(el('p', {}, el('button', { on: ['click', async () => { try { await call({ do: 'clear' }); } catch (e) { /* it shows again next time */ } earlier(); }] }, 'Clear chat')));
  else log.append(chips(['Find 5 seed fintech startups in India', 'Find AI startups anywhere that raised this month', 'Which VCs raised a new fund lately?', 'Which new startup should I meet first, and why?', 'Write a full report on ' + ((data.startups[0] || {})['Company Name'] || 'the newest startup')]));
  bottom();
}
async function send(text) {
  text = text.trim(); if (!text || busy) return;
  busy = true; $('send').disabled = true; $('text').value = ''; log.querySelector('.try')?.remove(); say(text, true);
  const wait = say('Working on it'); wait.className = 'soft';
  const owner = !!data.owner, poll = !owner ? 0 : setInterval(async () => { try { const s = await call({ do: 'step' }, 15); if (s.step && busy) wait.textContent = s.step; } catch (e) { /* the answer is still coming */ } }, 4000);
  try {
    const r = await call(owner ? { do: 'chat', text } : { do: 'chat', text, past: talk.slice(-4) }, owner ? 340 : 110);
    wait.remove(); say(r.say || r.error || 'No answer came back. Try again.');
    if (r.choices && r.choices.length) { log.append(chips(r.choices)); bottom(); }
    const made = (r.changed || []).map(c => (c.match(/^Wrote a full report on (.+)$/) || [])[1]).filter(Boolean)[0]; if (made) log.append(el('p', {}, el('button', { on: ['click', e => openReport(made, e.target, el('p'))] }, 'Read the report on ' + made)));
    if (!owner) {
      if (r.say) talk.push({ me: true, text }, { text: r.say });
      if (r.left !== undefined) { data.ask = r.left; if (r.left < 1) { $('ask').hidden = $('terms').hidden = true; if (r.say) say('That was the last question for visitors today. They start again tomorrow.'); } else if (r.left < 6) $('terms').textContent = count(r.left, 'visitor question', 'visitor questions') + ' left today. Your question goes to an AI service, so leave out anything private.'; }
    }
    if (r.changed && r.changed.length) {
      const box = el('div', { className: 'done' }, ...r.changed.map(c => el('p', {}, c)));
      if (r.undo) box.append(el('button', { on: ['click', async e => { e.target.disabled = true; try { const u = await call({ do: 'undo' }); e.target.textContent = u.say || u.error; await refresh(); } catch (err) { e.target.disabled = false; e.target.textContent = 'Undo didn\'t work. Try again'; } }] }, 'Undo'));
      log.append(box); bottom(); await refresh();
    }
  } catch (e) { wait.remove(); say(e.message); }
  clearInterval(poll); busy = false; $('send').disabled = false; $('text').focus();
}
async function refresh() { try { const got = await call({ do: 'board' }); if (got.startups) { data = got; draw(); } } catch (e) { /* the old list stays */ } }

// The address follows what is open, so a report can be shared, reloaded and left with the browser's Back button.
function place(name) { const want = name ? location.pathname + '?report=' + encodeURIComponent(name) : address(); try { if (location.pathname + location.search !== want) window.history[name ? 'pushState' : 'replaceState'](null, '', want); } catch (e) { /* the page still works */ } }
window.addEventListener('popstate', () => { const name = new URLSearchParams(location.search).get('report'); if (name) openReport(name, el('button'), el('p')); else show('startups'); });
async function share(link, button, label) { try { await navigator.clipboard.writeText(link); button.textContent = 'Link copied'; setTimeout(() => { button.textContent = label; }, 3000); } catch (e) { window.prompt('Copy this link', link); } }

function show(view) {
  if (document.body.dataset.view === 'report' && view !== 'report') { document.title = 'VC Daily'; place(''); }
  document.body.dataset.view = view;
  document.querySelectorAll('.tabs button').forEach(b => { if (b.dataset.go === (view === 'report' ? 'startups' : view)) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
  if (view === 'chat') bottom();
}
document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => show(b.dataset.go)));
$('tools').addEventListener('submit', e => e.preventDefault());
const ready = () => data && data.startups;
$('q').addEventListener('input', () => { if (ready()) { pick.q = $('q').value.trim(); savePick(); list(); } });
[...PICKS, 'sort'].forEach(id => $(id).addEventListener('change', () => { if (ready()) { pick[id] = $(id).value; change(); } }));
TICKS.forEach(id => $(id).addEventListener('change', () => { if (ready()) { pick[id] = $(id).checked ? 'yes' : ''; change(); } }));
$('moretoggle').addEventListener('click', () => openMore($('more').hidden));
$('clear').addEventListener('click', () => { const sort = pick.sort; pick = start(); pick.sort = sort; change(); $('q').focus(); });
Object.keys(vpick).forEach(id => $(id).addEventListener(id === 'vq' ? 'input' : 'change', () => { if (ready()) { vpick[id] = id === 'vfund' ? ($(id).checked ? 'yes' : '') : $(id).value.trim(); vclist(); } }));
$('vclear').addEventListener('click', () => { Object.keys(vpick).forEach(id => { if (id === 'vsort') return; vpick[id] = ''; if (id === 'vfund') $(id).checked = false; else $(id).value = ''; }); vclist(); $('vq').focus(); });
$('vctools').addEventListener('submit', e => e.preventDefault());
$('rfor').addEventListener('change', () => { rfor = $('rfor').value; rivals(); });
$('rwhere').addEventListener('change', () => { if (ready()) rivals(); });
$('rform').addEventListener('submit', e => { e.preventDefault(); const n = $('rname').value.trim(); if (n) findRivals(n, $('rwhat').value.trim(), $('rgo')); else { $('rwrong').textContent = 'Type a company name, or choose a sector.'; $('rname').focus(); } });
$('copy').addEventListener('click', () => share(location.origin + address(), $('copy'), 'Copy link to this view'));
$('askshown').addEventListener('click', () => { const text = 'Compare these startups and say which looks strongest, and why: ' + shown.map(x => x['Company Name']).join(', '); show('chat'); $('text').value = text.slice(0, $('text').maxLength); $('text').focus(); });
$('ask').addEventListener('submit', e => { e.preventDefault(); send($('text').value); });
$('text').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($('text').value); } });
$('enter').addEventListener('submit', async e => {
  e.preventDefault(); const go = e.submitter; $('wrong').textContent = ''; if (!$('pass').value.trim()) return; if (go) go.disabled = true;
  try { const r = await call({ do: 'signin', passcode: $('pass').value }); if (r.error) throw new Error(r.error); keep(r.token); $('pass').value = ''; await load(); } catch (err) { $('wrong').textContent = err.message; }
  if (go) go.disabled = false;
});
readPick(); openMore(PICKS.concat(TICKS).some(k => pick[k]));
show('startups');
load();
