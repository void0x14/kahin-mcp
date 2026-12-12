// HSTS PRELOAD olcumu: net tarafi "should_upgrade_to_ssl" (HSTS preload) zorlamasi
// hala aktif mi? Preload'lu bir alan adina http:// ile gidin:
//   - ISTEMCI yonelendirmesi -> netlog'da http:// istegi HIC gorunmez,
//     sadece https:// istegi olur + should_upgrade_to_ssl=true
//   - SUNUCU yonelendirmesi -> netlog'da http:// istek gorunur, sonra 301 gelir
const fs = require('fs');
const net = require('net');
const crypto = require('crypto');
const { spawn } = require('child_process');

const ROOT = '/home/void0x14/voidchrome';
const T = '/tmp/opencode/hsts';
const NETLOG = T + '/netlog.json';

function wsConnect(url) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const key = crypto.randomBytes(16).toString('base64');
    const sock = net.connect(+u.port, u.hostname, () => {
      sock.write(`GET ${u.pathname}${u.search} HTTP/1.1\r\nHost: ${u.host}\r\n` +
        `Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${key}\r\n` +
        `Sec-WebSocket-Version: 13\r\n\r\n`);
    });
    let buf = Buffer.alloc(0), up = false; const h = {};
    sock.on('data', d => {
      buf = Buffer.concat([buf, d]);
      if (!up) {
        const i = buf.indexOf('\r\n\r\n'); if (i < 0) return;
        up = true; buf = buf.slice(i + 4); resolve(api);
      }
      while (buf.length >= 2) {
        const op = buf[0] & 0x0f; let len = buf[1] & 0x7f, off = 2;
        if (len === 126) { if (buf.length < 4) return; len = buf.readUInt16BE(2); off = 4; }
        else if (len === 127) { if (buf.length < 10) return; len = Number(buf.readBigUInt64BE(2)); off = 10; }
        if (buf.length < off + len) return;
        const pl = buf.slice(off, off + len); buf = buf.slice(off + len);
        if (op === 1 && h.msg) h.msg(pl.toString());
      }
    });
    sock.on('error', reject);
    function send(str) {
      const p = Buffer.from(str), len = p.length; let head;
      if (len < 126) { head = Buffer.alloc(2); head[1] = 0x80 | len; }
      else { head = Buffer.alloc(4); head[1] = 0x80 | 126; head.writeUInt16BE(len, 2); }
      head[0] = 0x81; const mask = crypto.randomBytes(4); const m = Buffer.alloc(len);
      for (let i = 0; i < len; i++) m[i] = p[i] ^ mask[i % 4];
      sock.write(Buffer.concat([head, mask, m]));
    }
    const api = { send, onMsg: f => { h.msg = f; }, close: () => sock.end() };
  });
}

const HOSTS = [
  ['www.google.com', 'preloadlu'],
  ['www.facebook.com', 'preloadlu'],
  ['github.com', 'preloadlu'],
  ['example.com', 'preloadlu DEGIL'],
  ['neverssl.com', 'preloadlu DEGIL'],
];

async function main() {
  fs.rmSync(T, { recursive: true, force: true });
  fs.mkdirSync(T + '/.config', { recursive: true });

  // YAMALI CHROME kendi X ekraninda (:99) calisir -> :0'a pencere acmaz

  require('child_process').execSync('bash ' + require('path').join(__dirname,'xvfb_up.sh') + '', {stdio:'ignore'});
  const chrome = spawn(ROOT + '/testbuild/chrome',
    ['--user-data-dir=' + T + '/ud', '--no-first-run', '--log-net-log=' + NETLOG],
    { env: { ...process.env, DISPLAY: ':99', HOME: T }, stdio: 'ignore' });
  const kill = () => { try { chrome.kill('SIGKILL'); } catch {} };
  process.on('exit', kill);

  let port = null;
  for (let i = 0; i < 40; i++) {
    await new Promise(r => setTimeout(r, 500));
    try { const p = fs.readFileSync(T + '/ud/DevToolsActivePort', 'utf8').trim().split('\n'); if (p[0]) { port = p[0]; break; } } catch {}
  }
  if (!port) { console.log('Chrome CDP acilmadi'); kill(); return 1; }

  const ver = await new Promise((res, rej) => {
    require('http').get(`http://127.0.0.1:${port}/json/version`, r => {
      let b = ''; r.on('data', d => b += d); r.on('end', () => res(JSON.parse(b)));
    }).on('error', rej);
  });
  const ws = await wsConnect(ver.webSocketDebuggerUrl);
  let id = 0; const pending = new Map(); const events = [];
  ws.onMsg(s => { const m = JSON.parse(s); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } else if (m.method) events.push(m); });
  const cmd = (method, params, sid) => new Promise(r => {
    const i = ++id; pending.set(i, r);
    const msg = { id: i, method, params: params || {} }; if (sid) msg.sessionId = sid;
    ws.send(JSON.stringify(msg));
    setTimeout(() => { if (pending.has(i)) { pending.delete(i); r({ timeout: true }); } }, 15000);
  });
  const tg = await cmd('Target.getTargets');
  const page = (tg.result.targetInfos || []).find(t => t.type === 'page');
  const at = await cmd('Target.attachToTarget', { targetId: page.targetId, flatten: true });
  const sid = at.result.sessionId;

  console.log('=== HSTS PRELOAD / ZORUNLU HTTPS ZORLAMASI OLCUMU ===');
  for (const [host, note] of HOSTS) {
    events.length = 0;
    await cmd('Network.enable', {}, sid);
    await cmd('Page.navigate', { url: 'http://' + host + '/' }, sid);
    await new Promise(r => setTimeout(r, 7000));
    const ev = await cmd('Runtime.evaluate', { expression: 'location.href', returnByValue: true }, sid);
    const final = (ev.result && ev.result.result) ? ev.result.result.value : (ev.timeout ? '(zaman asimi)' : '?');
    const reqs = events.filter(e => e.method === 'Network.requestWillBeSent')
      .map(e => e.params.request.url).filter(u => u.startsWith('http://' + host));
    const httpSeen = reqs.length > 0;
    const red = events.filter(e => e.method === 'Network.requestWillBeSent' && e.params.redirectResponse)
      .map(e => e.params.redirectResponse.status);
    console.log(`  ${host.padEnd(18)} (${note})`);
    console.log(`     son URL        : ${final}`);
    console.log(`     http istek     : ${httpSeen ? 'VAR (' + reqs.length + ') -> SUNUCU yonelendirmesi olabilir' : 'YOK -> ISTEMCI zorlamasi (HSTS preload)'}`);
    if (red.length) console.log(`     redirect       : ${red.join(',')}`);
  }

  kill();
  await new Promise(r => setTimeout(r, 1200));
  const raw = fs.readFileSync(NETLOG, 'utf8');
  const t = (raw.match(/"should_upgrade_to_ssl":true/g) || []).length;
  const f = (raw.match(/"should_upgrade_to_ssl":false/g) || []).length;
  console.log(`\n  netlog STS: should_upgrade_to_ssl=true ${t} | false ${f}`);
  console.log(`  (true > 0 => net tarafinda HSTS preload zorlamasi AKTIF)`);
  return 0;
}
main().then(c => process.exit(c)).catch(e => { console.error('PROBE HATASI:', e.message); process.exit(1); });
