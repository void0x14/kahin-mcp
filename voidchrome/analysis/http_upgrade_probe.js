// HTTP -> HTTPS yonelendirmesi olcumu: hangi adresler zorlanip zorlanmiyor?
const http = require('http');
const fs = require('fs');
const net = require('net');
const crypto = require('crypto');
const { spawn } = require('child_process');

const ROOT = '/home/void0x14/voidchrome';
const T = '/tmp/opencode/httpprobe';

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
      if (!up) { const i = buf.indexOf('\r\n\r\n'); if (i < 0) return; up = true; buf = buf.slice(i + 4); resolve(api); }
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

async function main() {
  // yerel duz HTTP sunucusu (kontrol: localhost muaf mi?)
  const plain = http.createServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'text/html' });
    res.end('<h1>PLAIN_HTTP_OK</h1>');
  });
  await new Promise(r => plain.listen(0, '127.0.0.1', r));
  const pport = plain.address().port;

  fs.rmSync(T, { recursive: true, force: true });
  fs.mkdirSync(T + '/.config', { recursive: true });
  const extraArgs = (process.env.VC_ARGS || '').split(' ').filter(Boolean);

  // YAMALI CHROME kendi X ekraninda (:99) calisir -> :0'a pencere acmaz

  require('child_process').execSync('bash ' + require('path').join(__dirname,'xvfb_up.sh') + '', {stdio:'ignore'});
  const chrome = spawn(process.env.VC_BIN || (ROOT + '/testbuild/chrome'),
    ['--user-data-dir=' + T + '/ud', '--no-first-run', ...extraArgs],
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
    http.get(`http://127.0.0.1:${port}/json/version`, r => {
      let b = ''; r.on('data', d => b += d); r.on('end', () => res(JSON.parse(b)));
    }).on('error', rej);
  });
  const ws = await wsConnect(ver.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  ws.onMsg(s => { const m = JSON.parse(s); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  const cmd = (method, params, sid) => new Promise(r => {
    const i = ++id; pending.set(i, r);
    const msg = { id: i, method, params: params || {} }; if (sid) msg.sessionId = sid;
    ws.send(JSON.stringify(msg));
  });
  const tg = await cmd('Target.getTargets');
  const page = (tg.result.targetInfos || []).find(t => t.type === 'page');
  const at = await cmd('Target.attachToTarget', { targetId: page.targetId, flatten: true });
  const sid = at.result.sessionId;

  const URLS = [
    ['YEREL KONTROL (127.0.0.1)', `http://127.0.0.1:${pport}/`],
    ['example.com', 'http://example.com/'],
    ['example.org', 'http://example.org/'],
    ['example.net', 'http://example.net/'],
    ['wikipedia (http-only olmayan)', 'http://www.wikipedia.org/'],
  ];
  console.log('=== HTTP -> HTTPS ZORLAMA OLCUMU ===');
  const withTimeout = (pr, ms) => Promise.race([pr, new Promise(r => setTimeout(() => r({ timeout: true }), ms))]);
  for (const [label, url] of URLS) {
    const navRes = await withTimeout(cmd('Page.navigate', { url }, sid), 20000);
    if (navRes && navRes.timeout) { console.log(`  ${label} -> NAVIGASYON ZAMAN ASIMI (engel yok, sayfa yuklenmedi)`); continue; }
    await new Promise(r => setTimeout(r, 5000));
    const ev = await cmd('Runtime.evaluate', {
      expression: 'JSON.stringify({u:location.href,t:document.title})', returnByValue: true,
    }, sid);
    let v = {};
    try { v = JSON.parse(ev.result.result.value); } catch {}
    const up = String(v.u || '').startsWith('https:');
    console.log(`  ${label.padEnd(34)} ${String(v.u || '?').slice(0, 46).padEnd(46)} ${up ? 'ZORLANDI' : 'degismedi'}`);
  }

  ws.close(); kill(); plain.close();
  await new Promise(r => setTimeout(r, 400));
  return 0;
}
main().then(c => process.exit(c)).catch(e => { console.error('PROBE HATASI:', e.message); process.exit(1); });
