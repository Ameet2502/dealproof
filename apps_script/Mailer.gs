/**
 * DealProof mailer. It lives in the Google account that founders should hear from, and sends one email at a time
 * when a person presses "Send this email" in DealProof. It starts switched OFF.
 *
 * Set up: script.google.com in that account, New project, paste this file, Save.
 *   1. Run "setup" and allow it.
 *   2. Deploy, New deployment, Web app. Execute as: Me. Who has access: Anyone. Deploy.
 *   3. Run "connection". Copy the line from the log into DealProof's setting VC_MAIL_RELAY.
 *   4. Nothing can be sent until you run "turnOn" here AND switch sending on in DealProof. "turnOff" stops it at once.
 */
const MOST_PER_DAY = 25;
const store = function () { return PropertiesService.getScriptProperties(); };

function setup() {
  if (!store().getProperty('KEY')) store().setProperty('KEY', (Utilities.getUuid() + Utilities.getUuid()).replace(/-/g, ''));
  if (!store().getProperty('ON')) store().setProperty('ON', 'NO');
  console.log('Ready, and switched ' + (store().getProperty('ON') === 'YES' ? 'ON' : 'OFF') + '. It would send from ' + me() + '. Emails Google still allows today: ' + MailApp.getRemainingDailyQuota());
}
function turnOn() { store().setProperty('ON', 'YES'); console.log('ON. DealProof can now send from ' + me()); }
function turnOff() { store().setProperty('ON', 'NO'); console.log('OFF. Nothing can be sent.'); }
function newKey() { store().deleteProperty('KEY'); setup(); connection(); } // the old line stops working
function connection() {
  const url = ScriptApp.getService().getUrl();
  if (!url || !/\/exec$/.test(url)) { console.log('Deploy it as a web app first, then run this again.'); return; }
  console.log('Keep this private. Paste it into VC_MAIL_RELAY:\n' + url + '|' + store().getProperty('KEY'));
}
function me() { return Session.getEffectiveUser().getEmail(); }

function doPost(e) {
  let out;
  try { out = handle(JSON.parse(String((e && e.postData && e.postData.contents) || '{}'))); } catch (x) { console.log(x.message); out = { error: 'The mailer could not send it.' }; }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

function handle(m) {
  const key = store().getProperty('KEY'), on = store().getProperty('ON') === 'YES';
  if (!m || !key || !same(String(m.key || ''), key)) return { error: 'Wrong key.' };
  if (m.do === 'hello') return { from: me(), on: on };
  if (!on) return { error: 'The mailer is switched off in its own Google account.' };
  const to = String(m.to || '').trim(), subject = String(m.subject || '').replace(/\s+/g, ' ').trim().slice(0, 200), body = String(m.body || '').slice(0, 5000), id = String(m.id || '');
  if (!/^[A-Za-z0-9._%+'-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/.test(to)) return { error: 'Send to one valid address.' };
  if (!subject || !body.trim() || !/^\w{8,64}$/.test(id)) return { error: 'The email is not complete.' };
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(10000)) return { error: 'Busy. Try again in a minute.' };
  try {
    const today = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd');
    let log = JSON.parse(store().getProperty('SENT') || '{}');
    const ids = (log.ids || []);
    if (ids.indexOf(id) >= 0) return { ok: true, again: true }; // a repeated request never sends twice
    const n = log.day === today ? log.n : 0;
    if (n >= MOST_PER_DAY) return { error: 'The limit of ' + MOST_PER_DAY + ' emails a day is reached.' };
    store().setProperty('SENT', JSON.stringify({ day: today, n: n + 1, ids: ids.concat(id).slice(-150) })); // written first, so a crash can't lead to two emails
    try {
      MailApp.sendEmail({ to: to, subject: subject, body: body, name: String(m.name || '').replace(/[\r\n"<>]/g, ' ').trim().slice(0, 80), replyTo: me() });
    } catch (x) { // it did not go, so the same email may be tried again
      store().setProperty('SENT', JSON.stringify({ day: today, n: n, ids: ids }));
      return { error: 'Google did not send it: ' + String(x.message).slice(0, 120) };
    }
    return { ok: true };
  } finally { lock.releaseLock(); }
}

function same(a, b) { let d = a.length ^ b.length; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i % (b.length || 1)); return d === 0; }
