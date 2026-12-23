// Checks the published page and its backend from outside, as a stranger would:  node tools/check_live.mjs [address]
// It ends with an error when something is wrong, and GitHub then emails the owner.
import { ask, backend } from './snapshot.mjs';

const page = process.argv[2] || 'https://ameet2502.github.io/dealproof/live/', url = backend(), bad = [];
const test = async (name, f) => { try { const said = await f(); console.log('ok    ' + name + (said ? ': ' + said : '')); } catch (e) { bad.push(name); console.log('::error::' + name + ': ' + e.message); } };
const must = (ok, why) => { if (!ok) throw new Error(why); };
const get = async f => { const r = await fetch(new URL(f, page), { signal: AbortSignal.timeout(30000) }); must(r.ok, f + ' answered ' + r.status); return r.text(); };

await test('The page opens', async () => { const h = await get(''); must(/VC Daily/.test(h) && /Content-Security-Policy/.test(h), 'the page has changed'); for (const m of h.matchAll(/(?:src|href)="((?:app|config)\.\w+(?:\?v=\w+)?)"/g)) await get(m[1]); });
await test('The backend answers', async () => {
  const h = await ask(url, { do: 'health' }); must(h.ok && h.version, 'no health answer. Deploy the newest version of the script');
  must(h.ai, 'no AI key is saved'); must(h.search, 'no web search key is saved');
  // The run starts at about 7:48 in India and gets a second try. After 10:00 a missing day is a problem.
  const india = new Date(Date.now() + 5.5 * 36e5), due = new Date(india - (india.getUTCHours() < 10 ? 864e5 : 0)).toISOString().slice(0, 10);
  must(h.last >= due, 'the morning run last finished on ' + (h.last || 'no day yet') + '. Look at the Log tab');
  return 'version ' + h.version + ', last run ' + h.last;
});
await test('Guests see the list', async () => { const b = await ask(url, { do: 'board' }); if (b.closed) return 'the page is private'; must(b.startups.length, 'the list is empty'); must(!b.owner && !b.keys, 'guests get owner data'); const odd = b.startups.flatMap(Object.keys).filter(k => /note|status|AI View|Main Risk|Why Look/i.test(k)); must(!odd.length, 'guests can see ' + odd[0]); return b.startups.length + ' startups'; });
await test('Guests can change nothing', async () => { for (const body of [{ do: 'mark', company: 'x', status: 'Passed' }, { do: 'key', name: 'GROQ_API_KEY', value: '' }, { do: 'history' }, { do: 'undo' }, { do: 'makereport', company: 'x' }, { do: 'chat', text: 'x', token: '9999999999999.x' }]) { const r = await ask(url, body); must(r.signin && r.error, body.do + ' was not refused'); } });
await test('The saved copy is recent', async () => { let b; try { b = JSON.parse(await get('board.json')); } catch (e) { if ((await ask(url, { do: 'board' })).closed) return 'none, the page is private'; throw e; } const h = (Date.now() - new Date(b.saved)) / 36e5; must(h < 30, 'it is ' + Math.round(h) + ' hours old'); return Math.round(h) + ' hours old'; });
if (bad.length) { console.log('\n' + bad.length + ' problem(s). What to do is in docs/OPERATIONS.md'); process.exit(1); }
console.log('\nAll fine.');
