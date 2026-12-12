const fs=require('fs');
const p='/home/void0x14/voidchrome/analysis/download_probe.js';
let s=fs.readFileSync(p,'utf8');
// cmd() oturum desteklesin: browser seviyesi (sid yok) + sayfa seviyesi (sid var)
s=s.replace(
`  const cmd = (method, params) => new Promise(r => {
    const i = ++id; pending.set(i, r);
    ws.send(JSON.stringify({ id: i, method, params: params || {} }));
  });`,
`  const cmd = (method, params, sid) => new Promise(r => {
    const i = ++id; pending.set(i, r);
    const msg = { id: i, method, params: params || {} };
    if (sid) msg.sessionId = sid;
    ws.send(JSON.stringify(msg));
  });`);
fs.writeFileSync(p,s);
console.log('oturum destegi eklendi');
