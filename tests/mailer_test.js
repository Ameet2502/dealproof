// Runs apps_script/Mailer.gs against a pretend Google:  node tests/mailer_test.js
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const props = {}, mail = [], logs = []; let down = false;
const box = { console: { log: t => logs.push(t) }, JSON, String, Math, RegExp, Date,
  PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] ?? null, setProperty: (k, v) => { props[k] = v; }, deleteProperty: k => { delete props[k]; } }) },
  Utilities: { getUuid: () => require('crypto').randomUUID(), formatDate: () => box.day }, day: '2026-12-24',
  MailApp: { getRemainingDailyQuota: () => 100, sendEmail: m => { if (down) throw new Error('quota'); mail.push(m); } },
  ScriptApp: { getService: () => ({ getUrl: () => 'https://script.google.com/macros/s/ABC/exec' }) }, Session: { getEffectiveUser: () => ({ getEmail: () => 'iic@example.com' }) },
  LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock() {} }) }, ContentService: { MimeType: {}, createTextOutput: t => ({ text: t, setMimeType() { return this; } }) } };
vm.createContext(box); vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'apps_script', 'Mailer.gs'), 'utf8'), box);
const post = x => JSON.parse(box.doPost({ postData: { contents: typeof x === 'string' ? x : JSON.stringify(x) } }).text);
box.setup(); const key = props.KEY, good = (n = 1, more = {}) => ({ do: 'send', key, id: 'draft' + String(n).padStart(6, '0'), to: 'asha@demo.example', subject: 'Hello', body: 'A note', name: 'Ameet', ...more });
assert.equal(key.length, 64);
assert(/switched off/.test(post(good()).error), 'off until its owner turns it on'); assert.deepEqual(post({ do: 'hello', key }), { from: 'iic@example.com', on: false });
box.turnOn();
for (const bad of ['', 'x', 'null', '[]', good(1, { key: 'no' }), good(1, { key: '' }), good(1, { key: undefined })]) assert(post(bad).error);
for (const bad of [{ to: 'a@x.example, b@x.example' }, { to: 'a@x.example\nBcc: b@x.example' }, { to: '' }, { body: ' ' }, { subject: '' }, { id: '' }]) assert(post(good(1, bad)).error, JSON.stringify(bad));
assert.equal(mail.length, 0);
assert(post(good(1, { subject: 'Hi\r\nBcc: x@y.z', name: 'A"<x>\n' })).ok); assert.equal(mail[0].subject, 'Hi Bcc: x@y.z'); assert(!/["<>\n]/.test(mail[0].name)); assert.equal(mail[0].replyTo, 'iic@example.com'); assert(!mail[0].htmlBody && !mail[0].bcc);
assert(post(good(1)).again && mail.length === 1, 'the same email never goes twice');
down = true; assert(/did not send/.test(post(good(2)).error)); down = false; assert(post(good(2)).ok && mail.length === 2, 'a failed one can be tried again');
for (let i = 3; i < 40; i++) post(good(i)); assert.equal(mail.length, 25, 'at most 25 a day'); box.day = '2026-12-25'; assert(post(good(50)).ok);
box.turnOff(); assert(post(good(51)).error); box.turnOn(); box.newKey(); assert.equal(post(good(52)).error, 'Wrong key.');
console.log('PASS  mailer');
