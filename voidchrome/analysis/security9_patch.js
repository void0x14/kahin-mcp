const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// SB tehdit listesi (hash veritabani) indirme istekleri kalici olarak kapatildi.
// Kaynak: components/safe_browsing/core/browser/db/v4_update_protocol_manager.cc:252 ve
//         components/safe_browsing/core/browser/db/v5_update_protocol_manager.cc:206
//   void V4UpdateProtocolManager::IssueUpdateRequest() { ... SimpleURLLoader::Create(...) ... }
//   void V5UpdateProtocolManager::IssueUpdateRequest() { ... }
// Bu, "https://safebrowsing.googleapis.com/v4|v5/threatListUpdates:fetch" adresine
// giden TEK istegi yapan fonksiyondur (olcum: netlog'da 19 istek goruldu).
// Bosaltilir -> SB listesi hic indirilmez, SB hicbir ag istegi yapmaz.
function addVoid(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va), va: '0x' + va.toString(16),
    original: cur, replacement: 'c3909090',
    why, evidence, confidence: 'measured'
  });
}

addVoid(0xe885790,
  'GUVENLIK: Safe Browsing v4 tehdit listesi indirme istegi (IssueUpdateRequest) kalici olarak kapatilir -> safebrowsing.googleapis.com/v4/threatListUpdates adresine hicbir istek gitmez.',
  'e885790 = V4UpdateProtocolManager::IssueUpdateRequest (v4_update_protocol_manager.cc:252; network::SimpleURLLoader::Create -> "https://safebrowsing.googleapis.com/v4") | void donus | c3 = ret');

addVoid(0xe886f60,
  'GUVENLIK: Safe Browsing v5 tehdit listesi indirme istegi (IssueUpdateRequest) kalici olarak kapatilir -> safebrowsing.googleapis.com/v5/threatListUpdates adresine hicbir istek gitmez.',
  'e886f60 = V5UpdateProtocolManager::IssueUpdateRequest (v5_update_protocol_manager.cc:206; network::SimpleURLLoader::Create -> "https://safebrowsing.googleapis.com/v5") | void donus | c3 = ret');

fs.writeFileSync(ROOT + '/patches/security9.json', JSON.stringify({
  agent: 'security9', target: B,
  notes: 'Safe Browsing tehdit listesi (hash DB) indirme istekleri kapatildi: SB artik hicbir ag istegi yapmiyor.',
  patches: P
}, null, 1));
console.log('patches/security9.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
