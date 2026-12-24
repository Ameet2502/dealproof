// Checks a hosted DealProof from outside:  DEALPROOF_URL=https://... node tools/check_dealproof.mjs
const home = (process.env.DEALPROOF_URL || '').trim().replace(/\/+$/, '');
if (!home) { console.log('No DealProof address is set, so there is nothing to check.'); process.exit(0); }
const bad = [], wait = ms => new Promise(r => setTimeout(r, ms));
const get = (path, more = {}) => fetch(home + path, { redirect: 'manual', signal: AbortSignal.timeout(120000), ...more });
const test = async (name, f) => { try { console.log('ok    ' + name + ': ' + (await f() || 'fine')); } catch (e) { bad.push(name); console.log('::error::' + name + ': ' + String(e.message).replaceAll(home, 'the site')); } };
const must = (ok, why) => { if (!ok) throw new Error(why); };

await test('DealProof wakes up', async () => { for (let i = 0; ; i++) { try { const r = await get('/health'); if (r.ok) return; must(i < 8, 'answered ' + r.status); } catch (e) { if (i >= 8) throw e; } await wait(15000); } });
await test('Database and worker', async () => { const h = await (await get('/health?deep=1')).json(); must(h.database, 'the database does not answer'); must(h.ok, 'decks have been waiting for ' + h.oldest_minutes + ' minutes'); return h.waiting + ' decks waiting'; });
await test('Strangers see nothing', async () => { for (const p of ['/', '/deals', '/queue', '/queue.csv', '/backup.zip', '/activity', '/fund']) { const r = await get(p); must(r.status === 303 && /\/login$/.test(r.headers.get('location') || ''), p + ' answered ' + r.status); } });
if (bad.length) { console.log('\n' + bad.length + ' problem(s). What to do is in docs/OPERATIONS.md'); process.exit(1); }
