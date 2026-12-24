// Saves what guests see, so the page opens at once and still works when the backend is down:
//   node tools/snapshot.mjs site/live [https://address-of-the-published-page/]
// Only the public list and finished public reports are read. No passcode is used, so nothing private can end up here.
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const wait = ms => new Promise(r => setTimeout(r, ms));
export async function ask(url, body, tries = 3) {
  for (let i = 1; ; i++) {
    try {
      const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify(body), signal: AbortSignal.timeout(60000) });
      const out = JSON.parse(await r.text());
      if (out && typeof out === 'object') return out;
      throw new Error('not a list');
    } catch (e) { if (i >= tries) throw new Error('The backend did not answer: ' + e.message); await wait(i * 5000); }
  }
}
export const backend = () => (readFileSync(new URL('../page/config.js', import.meta.url), 'utf8').match(/https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec/) || [])[0];

export async function take(url, now = new Date()) {
  const b = await ask(url, { do: 'board' });
  if (b.closed) return { closed: true }; // the owner made the page private, so no copy is published
  if (!Array.isArray(b.startups) || b.owner || b.keys) throw new Error('That is not the guest list.');
  const board = { saved: now.toISOString(), sectors: b.sectors || [], startups: b.startups, timeline: b.timeline || [], reports: b.reports || [], news: b.news || [], openings: b.openings || [], vcs: b.vcs || [], funds: b.funds || [], deals: b.deals || [], rivals: b.rivals || [], where: b.where || '', stages: b.stages || '', last: b.last || '' };
  const reports = {};
  for (const name of board.reports.slice(0, 40)) {
    try { const r = await ask(url, { do: 'report', company: name }, 2); if (r.report) reports[name] = r.report; } catch (e) { console.log('::warning::Report on ' + name + ' was not saved. ' + e.message); }
  }
  return { board, reports };
}

async function main(folder, live) {
  let got;
  try { got = await take(backend()); } catch (e) {
    console.log('::warning::' + e.message + ' The last saved copy is kept.');
    try { // an outage must not replace a good copy with nothing. A copy older than a week is dropped
      const [board, reports] = await Promise.all(['board.json', 'reports.json'].map(async f => { const r = await fetch(new URL(f, live), { signal: AbortSignal.timeout(20000) }); if (!r.ok) throw new Error('no copy'); return r.json(); }));
      if (Date.now() - new Date(board.saved) < 7 * 864e5) got = { board, reports };
    } catch (x) { /* nothing to keep */ }
  }
  if (!got || got.closed) { console.log(got ? 'The page is private. No copy is published.' : 'No copy is available.'); return; }
  writeFileSync(join(folder, 'board.json'), JSON.stringify(got.board));
  writeFileSync(join(folder, 'reports.json'), JSON.stringify(got.reports));
  console.log('Saved ' + got.board.startups.length + ' startups and ' + Object.keys(got.reports).length + ' reports.');
}
if (import.meta.url === pathToFileURL(process.argv[1] || '').href) await main(process.argv[2] || 'site/live', process.argv[3] || 'https://ameet2502.github.io/dealproof/live/');
