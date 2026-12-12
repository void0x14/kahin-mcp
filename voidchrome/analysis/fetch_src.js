// Chromium kaynak dosyalarini googlesource aynasindan cek (base64).
const https = require('https');
const fs = require('fs');
const path = require('path');
const SRC = '/home/void0x14/voidchrome/src';
const TAG = '157.0.8103.38';
const FILES = process.argv.slice(2);

function get(url) {
  return new Promise((res, rej) => {
    https.get(url, r => {
      if (r.statusCode === 302 || r.statusCode === 301) return res(get(r.headers.location));
      let b = [];
      r.on('data', d => b.push(d));
      r.on('end', () => res({ code: r.statusCode, body: Buffer.concat(b) }));
    }).on('error', rej);
  });
}

(async () => {
  for (const f of FILES) {
    const url = `https://chromium.googlesource.com/chromium/src/+/refs/tags/${TAG}/${f}?format=TEXT`;
    const r = await get(url);
    if (r.code !== 200) { console.log(`  ${r.code}  ${f}`); continue; }
    const out = path.join(SRC, f.replace(/\//g, '_'));
    fs.writeFileSync(out, Buffer.from(r.body.toString('utf8'), 'base64'));
    console.log(`  200  ${f}  (${fs.statSync(out).size} bayt)`);
  }
})();
