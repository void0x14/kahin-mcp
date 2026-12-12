// Calisma zamani guvenlik engeli probu.
// Yerel self-signed HTTPS sunucusu + Safe Browsing test sayfasi acilir;
// Chrome'un interstitial (guvenlik engeli) koyup koymadigi CDP uzerinden olculur.
const https = require('https');
const fs = require('fs');
const net = require('net');
const crypto = require('crypto');
const { spawn } = require('child_process');

const ROOT = '/home/void0x14/voidchrome';
const T = '/tmp/opencode/probe';
let HTTPS_PORT = 0;

/* ---------- minimal CDP WebSocket istemcisi ---------- */
function wsConnect(url) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const key = crypto.randomBytes(16).toString('base64');
    const sock = net.connect(+u.port, u.hostname, () => {
      sock.write(`GET ${u.pathname}${u.search} HTTP/1.1\r\nHost: ${u.host}\r\n` +
        `Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${key}\r\n` +
        `Sec-WebSocket-Version: 13\r\n\r\n`);
    });
    let buf = Buffer.alloc(0), up = false;
    const handlers = {};
    sock.on('data', d => {
      buf = Buffer.concat([buf, d]);
      if (!up) {
        const i = buf.indexOf('\r\n\r\n');
        if (i < 0) return;
        if (!/101/.test(buf.slice(0, i).toString().split('\r\n')[0])) return reject(new Error('handshake'));
        up = true; buf = buf.slice(i + 4); resolve(api);
      }
      while (buf.length >= 2) {
        const op = buf[0] & 0x0f;
        let len = buf[1] & 0x7f, off = 2;
        if (len === 126) { if (buf.length < 4) return; len = buf.readUInt16BE(2); off = 4; }
        else if (len === 127) { if (buf.length < 10) return; len = Number(buf.readBigUInt64BE(2)); off = 10; }
        if (buf.length < off + len) return;
        const payload = buf.slice(off, off + len);
        buf = buf.slice(off + len);
        if (op === 1 && handlers.msg) handlers.msg(payload.toString());
        else if (op === 8) sock.end();
      }
    });
    sock.on('error', reject);
    function send(str) {
      const p = Buffer.from(str, 'utf8'), len = p.length;
      let head;
      if (len < 126) { head = Buffer.alloc(2); head[1] = 0x80 | len; }
      else { head = Buffer.alloc(4); head[1] = 0x80 | 126; head.writeUInt16BE(len, 2); }
      head[0] = 0x81;
      const mask = crypto.randomBytes(4);
      const m = Buffer.alloc(len);
      for (let i = 0; i < len; i++) m[i] = p[i] ^ mask[i % 4];
      sock.write(Buffer.concat([head, mask, m]));
    }
    const api = { send, onMsg: f => { handlers.msg = f; }, close: () => sock.end() };
  });
}

async function main() {
  // 1) yerel self-signed HTTPS sunucusu
  const server = https.createServer({
    key: fs.readFileSync('/tmp/opencode/key.pem'),
    cert: fs.readFileSync('/tmp/opencode/cert.pem'),
  }, (req, res) => { res.writeHead(200, { 'Content-Type': 'text/html' }); res.end('<h1>LOCAL_OK</h1>'); });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  HTTPS_PORT = server.address().port;   // dinamik: hicbir portu kaplamayalim
  console.log(`yerel self-signed HTTPS sunucusu: 127.0.0.1:${HTTPS_PORT}`);

  // 2) temiz profil
  fs.rmSync(T, { recursive: true, force: true });
  fs.mkdirSync(T + '/.config', { recursive: true });

  // 3) yamalı Chrome

  // YAMALI CHROME kendi X ekraninda (:99) calisir -> :0'a pencere acmaz

  require('child_process').execSync('bash ' + require('path').join(__dirname,'xvfb_up.sh') + '', {stdio:'ignore'});
  const chrome = spawn(ROOT + '/testbuild/chrome',
    ['--user-data-dir=' + T + '/ud', '--no-first-run'], {
    env: { ...process.env, DISPLAY: ':99', HOME: T }, stdio: 'ignore',
  });
  const kill = () => { try { chrome.kill('SIGKILL'); } catch {} };
  process.on('exit', kill);

  let port = null;
  for (let i = 0; i < 40; i++) {
    await new Promise(r => setTimeout(r, 500));
    try {
      const p = fs.readFileSync(T + '/ud/DevToolsActivePort', 'utf8').trim().split('\n');
      if (p[0]) { port = p[0]; break; }
    } catch {}
  }
  if (!port) { console.log('Chrome CDP acilmadi'); kill(); server.close(); return 1; }

  const http = require('http');
  const ver = await new Promise((res, rej) => {
    http.get(`http://127.0.0.1:${port}/json/version`, r => {
      let b = ''; r.on('data', d => b += d); r.on('end', () => res(JSON.parse(b)));
    }).on('error', rej);
  });
  const ws = await wsConnect(ver.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  ws.onMsg(s => {
    const m = JSON.parse(s);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  });
  const cmd = (method, params, sessionId) => new Promise(r => {
    const i = ++id; pending.set(i, r);
    const msg = { id: i, method, params: params || {} };
    if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });

  const targets = await cmd('Target.getTargets');
  const page = (targets.result.targetInfos || []).find(t => t.type === 'page');
  const at = await cmd('Target.attachToTarget', { targetId: page.targetId, flatten: true });
  const sid = at.result.sessionId;

  const probes = [
    ['YEREL SELF-SIGNED HTTPS', `https://127.0.0.1:${HTTPS_PORT}/`],
    ['SAFE BROWSING TEST', 'https://testsafebrowsing.appspot.com/s/malware.html'],
    ['DUZ HTTP', 'http://example.com/'],
  ];

  for (const [label, url] of probes) {
    const nav = await cmd('Page.navigate', { url }, sid);
    await new Promise(r => setTimeout(r, 3000));
    const ev = await cmd('Runtime.evaluate', {
      expression: 'JSON.stringify({t:document.title,u:location.href,b:(document.body?document.body.innerText:"").slice(0,90)})',
      returnByValue: true,
    }, sid);
    let info = {};
    try { info = JSON.parse(ev.result.result.value); } catch {}
    const blocked = /error|blocked|dangerous|not secure|privacy|warning|interstitial/i.test(info.t + ' ' + info.b);
    console.log(`\n--- ${label}`);
    console.log(`    url      : ${url}`);
    console.log(`    navError : ${nav.error ? JSON.stringify(nav.error) : 'yok'}`);
    console.log(`    title    : ${info.t}`);
    console.log(`    finalUrl : ${info.u}`);
    console.log(`    body     : ${(info.b || '').replace(/\s+/g, ' ').slice(0, 90)}`);
    console.log(`    ENGEL    : ${blocked ? 'VAR (interstitial)' : 'yok'}`);
  }

  ws.close(); kill(); server.close();
  await new Promise(r => setTimeout(r, 500));
  return 0;
}

main().then(c => process.exit(c)).catch(e => { console.error('PROBE HATASI:', e.message); process.exit(1); });
