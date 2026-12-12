// Tehlikeli indirme korumasi + zorunlu HTTPS yonlendirmesi olcumu.
// Indirme: CDP Browser.setDownloadBehavior + Browser.downloadWillBegin/downloadProgress
// event'leri -> 'interrupted' (dangerous) mi 'completed' mi?
const http = require('http');
const https = require('https');
const fs = require('fs');
const net = require('net');
const crypto = require('crypto');
const { spawn } = require('child_process');

const ROOT = '/home/void0x14/voidchrome';
const T = '/tmp/opencode/probe3';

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
  // indirme sunucusu: .exe / .zip / .jar uzantilari
  const dl = http.createServer((req, res) => {
    const ext = (req.url.match(/\.(\w+)$/) || [])[1] || 'bin';
    res.writeHead(200, {
      'Content-Type': 'application/octet-stream',
      'Content-Disposition': `attachment; filename="payload.${ext}"`,
    });
    res.end(Buffer.alloc(4096, 0x4d));
  });
  await new Promise(r => dl.listen(0, '127.0.0.1', r));
  const dlPort = dl.address().port;

  fs.rmSync(T, { recursive: true, force: true });
  fs.mkdirSync(T + '/.config', { recursive: true });
  fs.mkdirSync(T + '/dl', { recursive: true });

  // YAMALI CHROME kendi X ekraninda (:99) calisir -> :0'a pencere acmaz

  require('child_process').execSync('bash ' + require('path').join(__dirname,'xvfb_up.sh') + '', {stdio:'ignore'});
  const chrome = spawn(ROOT + '/testbuild/chrome',
    ['--user-data-dir=' + T + '/ud', '--no-first-run'],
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
  ws.onMsg(s => {
    const m = JSON.parse(s);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    else if (m.method) events.push(m);
  });
  const cmd = (method, params, sid) => new Promise(r => {
    const i = ++id; pending.set(i, r);
    const msg = { id: i, method, params: params || {} };
    if (sid) msg.sessionId = sid;
    ws.send(JSON.stringify(msg));
  });

  const tg = await cmd('Target.getTargets');
  const page = (tg.result.targetInfos || []).find(t => t.type === 'page');
  const at = await cmd('Target.attachToTarget', { targetId: page.targetId, flatten: true });
  const sid = at.result.sessionId;

  // 1) indirme davranisi: izin ver, yola yaz
  await cmd('Browser.setDownloadBehavior', {
    behavior: 'allowAndName', downloadPath: T + '/dl', eventsEnabled: true,
  });

  const EXTS = ['exe', 'zip', 'jar', 'bin', 'txt'];
  console.log('=== TEHLIKELI INDIRME KORUMASI ===');
  for (const ext of EXTS) {
    events.length = 0;
    await cmd('Page.navigate', { url: `http://127.0.0.1:${dlPort}/payload.${ext}` }, sid);
    await new Promise(r => setTimeout(r, 4000));
    const began = events.find(e => e.method === 'Browser.downloadWillBegin');
    const prog = events.filter(e => e.method === 'Browser.downloadProgress').pop();
    const state = prog ? prog.params.state : '?';
    const danger = prog && prog.params.dangerous ? 'DANGEROUS' : '';
    const fname = began ? began.params.suggestedFilename : '-';
    console.log(`  .${ext.padEnd(4)} state=${String(state).padEnd(12)} ${danger} dosya=${fname}`);
  }
  const files = fs.existsSync(T + '/dl') ? fs.readdirSync(T + '/dl') : [];
  console.log('  indirilen dosyalar:', files.length ? files.join(', ') : '(yok)');

  // 2) zorunlu HTTPS yonlendirmesi (https olmayan host)
  console.log('\n=== ZORUNLU HTTPS YONLENDIRMESI ===');
  for (const u of ['http://neverssl.com/', 'http://example.com/']) {
    try {
      const nav = await cmd('Page.navigate', { url: u }, sid);
      await new Promise(r => setTimeout(r, 4000));
      const ev = await cmd('Runtime.evaluate', { expression: 'location.href', returnByValue: true }, sid);
      const final = ev.result.result.value;
      const upgraded = final.startsWith('https:');
      console.log(`  ${u.padEnd(24)} -> ${String(final).slice(0, 60)}  ${upgraded ? 'YUKSELTILDI (engel)' : 'degismedi'}`);
      if (nav.error) console.log('     navError:', JSON.stringify(nav.error));
    } catch (e) {
      console.log(`  ${u} -> HATA ${e.message}`);
    }
  }

  ws.close(); kill(); dl.close();
  await new Promise(r => setTimeout(r, 400));
  return 0;
}
main().then(c => process.exit(c)).catch(e => { console.error('PROBE HATASI:', e.message); process.exit(1); });
