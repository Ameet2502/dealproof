'use strict';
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

async function load() {
  try {
    const got = await call({ do: 'board' });
    if (got.error) throw new Error(got.error);
    data = got;
  } catch (e) {
    $('state').hidden = false;
    $('state').replaceChildren(e.message + ' ', el('button', { on: ['click', () => { $('state').textContent = 'Loading the latest startups'; load(); }] }, 'Try again'));
    return;
  }
  const owner = !!data.owner;
  $('who').replaceChildren(owner ? el('button', { on: ['click', () => { keep(''); location.reload(); }] }, 'Sign out') : el('button', { on: ['click', () => { show('chat'); $('owner').open = true; $('pass').focus(); }] }, 'Owner sign-in'));
  const guest = !owner && !data.closed && data.ask > 0;
  $('ask').hidden = !owner && !guest; $('log').hidden = !!data.closed; $('owner').hidden = owner; $('terms').hidden = !guest;
  $('text').maxLength = owner ? 2000 : 400; $('text').placeholder = owner ? 'Ask, or tell it what to change' : 'Ask about these startups'; $('keytab').hidden = !owner; $('statusbox').hidden = !owner;
  if (data.closed) { $('state').hidden = false; $('state').textContent = 'This page is private. Enter the passcode to see it.'; $('board').hidden = true; $('owner').open = true; show('chat'); return; }
  $('state').hidden = true; $('board').hidden = false;
  draw();
  if (owner) { keys(); history(); } else if (!talk.length) welcome(guest);
}

function draw() {
  const all = data.startups, newest = all.length ? all[0].Date : '', today = all.filter(x => x.Date === newest).length;
  $('head').textContent = all.length ? count(today, 'new startup', 'new startups') + ' on ' + day(newest) : 'No startups yet';
  $('sub').textContent = (data.sectors.length ? 'Watching ' + data.sectors.join(', ') + '. ' : '') + (all.length ? count(all.length, 'startup', 'startups') + ' in the list.' : 'The first ones arrive after the next morning run.');
  const tally = {}; all.forEach(x => { const s = x.Sector || 'Not sorted yet'; tally[s] = (tally[s] || 0) + 1; });
  const sorted = Object.entries(tally).sort((a, b) => b[1] - a[1]), was = $('sector').value;
  $('sector').replaceChildren(el('option', { value: '' }, 'All sectors'), ...sorted.map(([s]) => el('option', { value: s }, s))); $('sector').value = tally[was] ? was : '';
  $('bars').replaceChildren(...(sorted.length > 1 ? [el('h2', {}, 'Startups by sector'), el('ul', {}, ...sorted.map(([s, n]) => el('li', {}, el('div', {}, s), bar(n / sorted[0][1]), el('span', {}, String(n)))))] : []));
  list();
  const news = {}; data.news.forEach(n => (news[n.Type || 'News'] = news[n.Type || 'News'] || []).push(n));
  $('news').replaceChildren(...(data.news.length ? Object.entries(news).flatMap(([k, v]) => [el('h2', {}, k), items(v.map(n => [n.Link, n.Headline, [n.Site, day(n.Date)]]))]) : [el('p', { className: 'soft' }, 'No news yet. It arrives with the next morning run.')]));
  $('openings').replaceChildren(...(data.openings.length ? [items(data.openings.map(o => [o.Link, o.Role, [o.Site, day(o.Date), o.Status && o.Status !== 'New' ? o.Status : '']]))] : [el('p', { className: 'soft' }, 'No openings yet. They need a web search key, then arrive with the next morning run.')]));
}
function bar(part) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), r = document.createElementNS(NS, 'rect');
  s.setAttribute('viewBox', '0 0 100 10'); s.setAttribute('preserveAspectRatio', 'none'); s.setAttribute('aria-hidden', 'true'); r.setAttribute('width', (part * 100).toFixed(1)); r.setAttribute('height', '10'); s.append(r); return s;
}
const items = rows => el('ul', { className: 'items' }, ...rows.map(([u, t, more]) => el('li', {}, link(u, t || site(u)), el('small', {}, more.filter(Boolean).join(', ')))));

function list() {
  const q = $('q').value.trim().toLowerCase(), sec = $('sector').value, st = data.owner ? $('status').value : '';
  const hits = data.startups.filter(x => (!sec || (x.Sector || 'Not sorted yet') === sec) && (!st || (x.Status || 'New') === st) && (!q || Object.values(x).join(' ').toLowerCase().includes(q)));
  const out = []; let last = null;
  hits.forEach(x => { if (x.Date !== last) { last = x.Date; out.push(el('h2', { className: 'day' }, day(last))); } out.push(row(x)); });
  $('list').replaceChildren(...(out.length ? out : [el('p', { className: 'soft' }, data.startups.length ? 'Nothing matches. Try fewer words or another sector.' : 'Nothing here yet.')]));
}
const when = d => { const p = String(d).split('-').map(Number), t = new Date(p[0], (p[1] || 1) - 1, p[2] || 1); return !p[0] || isNaN(t) ? String(d || '') : t.toLocaleDateString('en-IN', p[2] ? { day: 'numeric', month: 'short', year: 'numeric' } : { month: 'short', year: 'numeric' }); };
function past(x) { // its dated history, newest first
  const mine = (data.timeline || []).filter(t => t['Company Name'] === x['Company Name']).sort((a, b) => String(a.When) < String(b.When) ? 1 : -1);
  return mine.length ? el('div', { className: 'past' }, el('h3', {}, 'Over time'), el('ol', {}, ...mine.map(t => el('li', { className: t.Type === 'Trouble' ? 'alert' : '' }, el('span', { className: 'soft' }, when(t.When)), el('div', {}, link(t.Source, t['What happened']), el('small', {}, t.Type)))))) : '';
}
function row(x) {
  const facts = [['Founders', x.Founders], ['Round', [x['Latest Round Amount'], x['Company Stage']].filter(Boolean).join(', ')], ['Lead investor', x['Lead Investor']], ['Sector', [x.Sector, x.Subsector].filter(Boolean).join(', ')], ['City', x.City],
    ['Accounts', x['Annual Revenue or Profit'] && (safe(x['Accounts Source']) ? link(x['Accounts Source'], x['Annual Revenue or Profit']) : x['Annual Revenue or Profit'])], ['Deck', safe(x.Deck) ? link(x.Deck, 'Public deck') : x.Deck], ['Source', safe(x.Source) && link(x.Source, site(x.Source))],
    ['AI view', x['AI View']], ['Why look', x['Why Look']], ['Main risk', x['Main Risk']], ['Ask the founder', x['Ask The Founder']], ['Reading order', x['Reading Order'] !== undefined && x.Why ? x['Reading Order'] + ' of 100: ' + x.Why : ''], ['Last checked', x['Last Checked'] && when(x['Last Checked'])], ['My notes', x['My Notes']]].filter(f => f[1]);
  const status = x.Status && x.Status !== 'New' ? el('span', { className: 'tag ' + x.Status }, x.Status) : '';
  const wrong = el('p', { className: 'bad', role: 'alert' });
  const mark = to => el('button', { on: ['click', async e => {
    e.target.disabled = true; wrong.textContent = '';
    try { const r = await call({ do: 'mark', company: x['Company Name'], status: to }); if (r.error) throw new Error(r.error); x.Status = to; draw(); } catch (err) { e.target.disabled = false; wrong.textContent = err.message; }
  }] }, { Shortlisted: 'Shortlist', Passed: 'Pass', Contacted: 'Mark contacted', New: 'Back to new' }[to]);
  return el('details', {}, el('summary', {}, el('span', { className: 'name' }, x['Company Name'], status), el('span', { className: 'round' }, x['Latest Round Amount'] || ''), el('span', { className: 'what' }, x.Overview ? x.Overview[0].toUpperCase() + x.Overview.slice(1) : [x.Sector, x.Subsector].filter(Boolean).join(', ') || 'What it does isn\'t clear from the story')),
    el('dl', { className: 'facts' }, ...facts.flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, v)])), past(x),
    data.owner ? el('div', { className: 'acts' }, ...['Shortlisted', 'Passed', 'Contacted', 'New'].filter(s => s !== (x.Status || 'New')).map(mark), wrong) : '');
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
function welcome(open) {
  log.replaceChildren(el('p', {}, open ? 'Ask about the startups, their history, the news or the openings on this page.' : 'Today\'s questions for visitors are used up. They start again tomorrow.'));
  if (open) log.append(chips(['Which startups here work on fintech?', 'What has changed at Metafin over time?', 'Which one looks most promising, and why?'].filter(t => !/Metafin/.test(t) || data.startups.some(x => x['Company Name'] === 'Metafin'))));
}
async function history() {
  let h; try { h = await call({ do: 'history' }); } catch (e) { return; }
  if (h.error || busy) return;
  log.replaceChildren();
  if (!h.ready) log.append(el('p', {}, 'Add an AI key first. ', el('button', { on: ['click', () => show('keys')] }, 'Open Keys')));
  else if (!h.web) log.append(el('p', {}, 'Web search is off, so I can only use what is already in the list. ', el('button', { on: ['click', () => show('keys')] }, 'Add a search key')));
  h.old.forEach(m => say(m.text, m.me));
  if (h.old.length) log.append(el('p', {}, el('button', { on: ['click', async () => { try { await call({ do: 'clear' }); } catch (e) { /* it shows again next time */ } history(); }] }, 'Clear chat')));
  else log.append(chips(['Find 5 seed lending startups in Bengaluru and add them', 'Which new startup should I meet first, and why?', 'What changed at my startups this month?']));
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

function show(view) {
  document.body.dataset.view = view;
  document.querySelectorAll('.tabs button').forEach(b => { if (b.dataset.go === view) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
  if (view === 'chat') bottom();
}
document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => show(b.dataset.go)));
$('tools').addEventListener('submit', e => e.preventDefault());
['q', 'sector', 'status'].forEach(id => $(id).addEventListener('input', () => data && data.startups && list()));
$('ask').addEventListener('submit', e => { e.preventDefault(); send($('text').value); });
$('text').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($('text').value); } });
$('enter').addEventListener('submit', async e => {
  e.preventDefault(); const go = e.submitter; $('wrong').textContent = ''; if (!$('pass').value.trim()) return; if (go) go.disabled = true;
  try { const r = await call({ do: 'signin', passcode: $('pass').value }); if (r.error) throw new Error(r.error); keep(r.token); $('pass').value = ''; await load(); } catch (err) { $('wrong').textContent = err.message; }
  if (go) go.disabled = false;
});
show('startups');
load();
