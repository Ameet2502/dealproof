// The real backend script with a pretend Sheet and invented figures, plus the page's own files, for tests/check_page.py.
// Company names from public news are used, but every number here is made up.
const fs = require('fs'), Path = require('path'), path = Path.join(__dirname, 'apps_script_test.js');
let src = fs.readFileSync(path, 'utf8'); src = src.slice(0, src.indexOf('const tests = {'));
const mod=new (require('module'))(path);mod.filename=path;mod.paths=module.paths;const script=[];global.SCRIPT=script;
mod._compile(src+`
const w=world({keys:{EXA_API_KEY:'b',GROQ_API_KEY:'c'},web:(u,o,res)=>{if(u.includes('groq')){const n=global.SCRIPT.shift()||{say:'Metafin first. It has a lead investor and named founders (https://yourstory.com/x).'};return res(200,{choices:[{message:{content:JSON.stringify(n)}}]})}return web(u,o,res)}});
w.box.setup();w.box.savePasscode('correct horse battery');
const D='2026-12-23',D2='2026-12-22',R=(d,n,a,s,ss,c,f,st,am,l,ac,acu,o,why,v,lk,rk,q,status,notes)=>[d,n,a,s,ss,c,f,st,am,l,ac||'Not public',acu||'','No public deck','https://yourstory.com/2026/12/'+n.toLowerCase(),o,why||'in your sectors',v||'',lk||'',rk||'',q||'',status||'New',notes||''];
w.tabs.Startups.rows.push(R(D,'Metafin','financing solutions to rural customers for installation of energy products such as rooftop solar panels, electric vehicles, solar pumps','Fintech','Lending','','Sandeep Chopra and Aditya Shah','Series B','₹150 crore','Lightrock','Revenue ₹90 crore in FY2026','https://inc42.com/x',70,'in your sectors, accounts reported','Meet','Named lead investor and a clear rural niche','Loan losses are not public','What share of loans is more than 90 days late?','Shortlisted','Call on Monday'),
R(D,'Traya','personalised hair loss treatment plans combining dermatology, Ayurveda and nutrition','','','','Saloni Anand and Altaf Saiyed','Series C','$54 million','Verlinvest','','',35),R(D,'Zouk','','','','','','Series C','₹75 crore','Tata Capital','','',20),
R(D2,'WealthQ','','Fintech','Wealth and broking','Mumbai','','Seed','₹22 crore','Chiratae Ventures','','',60),R(D2,'Prozo <b>x</b>','supply chain platform for brands','Industry and supply chain','Logistics','','','Series C','₹330 crore','L Catterton','','',40,'','','','','','Passed'));
w.tabs.Timeline.rows.push(["'2026-12-22",'Metafin','Round','Metafin raises Rs 150 crore in Series B led by Lightrock','₹150 crore','https://yourstory.com/2026/12/metafin',D],["'2026-03",'Metafin','Accounts','Revenue ₹90 crore in FY2026','₹90 crore','https://inc42.com/x',D],["'2025-08-04",'Metafin','Trouble','Metafin lays off 40 people as solar loans slow','','https://inc42.com/y',D],["'2024-05",'Metafin','Round','Raised ₹45 crore, series a','₹45 crore','https://inc42.com/z',D]);
w.tabs.News.rows.push([D,'Rules','SEBI Halves Minimum SME IPO Application Size To ₹1 Lakh','inc42.com','https://inc42.com/a'],[D,'Funds','Blume Ventures closes fifth fund at $260 Mn','entrackr.com','https://entrackr.com/b'],[D,'Exits','Acko files IPO draft papers','yourstory.com','javascript:alert(1)']);
w.tabs.Openings.rows.push([D,'Investment Analyst, Sample Ventures','jobs.example','https://jobs.example/1','New','']);
/*REPORT_DEMO*/ const O={name:'Metafin',day:D,about:[{text:'Metafin lends to rural customers for rooftop solar, electric vehicles and solar pumps.',src:[1]}],team:[{text:'Sandeep Chopra and Aditya Shah founded it.',src:[1]}],money:[{text:'It raised Rs 150 crore in a Series B round led by Lightrock in December 2026.',src:[1,2]},{text:'Revenue was Rs 90 crore in FY2026.',src:[2]}],traction:[],market:[{text:'The Indian rooftop solar loan market is forecast to reach Rs 60,000 crore by 2030.',src:[3]}],rivals:[{name:'Ecofy',text:'Lends for rooftop solar and electric vehicles.',src:[3]}],rules:[{text:'RBI digital lending rules require loans to go straight to the borrower.',src:[4]}],risks:[{kind:'Money',level:'High',text:'Loan losses are not public, and rural lending can turn quickly.'},{kind:'Market',level:'Medium',text:'Banks may cut solar loan rates.'}],asks:['What share of loans is more than 90 days late?','Who funds the loans, and at what rate?'],good:['A named lead investor and a clear rural niche'],view:'Meet',why:'It has real revenue and a focused market. Loan quality is the open question.',missing:['customers'],dropped:2,sources:[{title:'Metafin raises Rs 150 crore',url:'https://yourstory.com/x'},{title:'Metafin accounts',url:'https://inc42.com/x'},{title:'Solar loans in India',url:'https://market.example/x'},{title:'RBI rules',url:'https://rbi.example/x'}]};O.sums=w.box.sums({amount:'₹150 crore',accounts:'Revenue ₹90 crore in FY2026'},O);w.tabs.Reports.rows.push([D,'Metafin','Meet','x',JSON.stringify(O)]);
module.exports=b=>w.box.doPost({postData:{contents:b}}).text;
`,path);

const answer = mod.exports, root = Path.join(__dirname, '..', 'page'), fonts = Path.join(__dirname, '..', 'dealproof', 'static');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2', '.json': 'application/json' };
const guest = JSON.parse(answer('{"do":"board"}')), copies = {
  '/board.json': JSON.stringify({ ...guest, ask: undefined, saved: '2026-12-23T08:40:00.000Z' }),
  '/reports.json': JSON.stringify(Object.fromEntries(guest.reports.map(n => [n, JSON.parse(answer(JSON.stringify({ do: 'report', company: n }))).report]))),
};
require('http').createServer((q, r) => {
  const p = new URL(q.url, 'http://x').pathname; let b = '';
  q.on('data', c => { b += c; }); q.on('end', () => {
    if (q.method === 'POST') { r.writeHead(200, { 'Content-Type': 'application/json' }); return r.end(answer(b)); }
    if (copies[p]) { r.writeHead(200, { 'Content-Type': 'application/json' }); return r.end(copies[p]); }
    const file = [root, fonts].map(d => Path.join(d, Path.basename(p === '/' ? 'index.html' : p))).find(f => fs.existsSync(f));
    r.writeHead(file ? 200 : 404, { 'Content-Type': TYPES[Path.extname(file || '')] || 'text/plain' }); r.end(file ? fs.readFileSync(file) : 'none');
  });
}).listen(8770, '127.0.0.1', () => console.log('up'));
