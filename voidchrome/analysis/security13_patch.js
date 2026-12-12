const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addNopCall(va, expectTarget, why, evidence) {
  const cur = b.slice(off(va), off(va) + 5).toString('hex');
  if (cur[0] !== 'e') throw new Error('call bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  const t = (va - TEXT_VA + TEXT_VA) + 5 + b.readInt32LE(off(va) + 1);
  if (t !== expectTarget) throw new Error('hedef bekleniyordu 0x' + expectTarget.toString(16) + ' bulundu 0x' + t.toString(16));
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: '9090909090',
    why, evidence, confidence: 'measured'
  });
}

// SBLocalDatabaseManager::StartOnUIThread (0xe8799a0) icindeki iki kurulum cagrisi
// NOP edilir:
//   0xe879a6e -> SetupUpdateProtocolManager (SB tehdit-listesi protokol yoneticisi)
//   0xe879a76 -> SetupDatabase            (SB yerel hash veritabani)
// Sonuc: SB veritabani ve tehdit-listesi protokol yoneticisi HIC OLUSMAZ.
addNopCall(0xe879a6e, 0xe879d00,
  'GUVENLIK: Safe Browsing tehdit-listesi protokol yoneticisi hic kurulmaz -> SB listesi asla indirilmez/tazelenmez.',
  'e8799a0 = SBLocalDatabaseManager::StartOnUIThread (sb_local_database_manager.cc:700-715; :708 SetupUpdateProtocolManager; :709 SetupDatabase; :711 enabled_=true; :714 current_local_database_manager_=this); 0xe879a6e: call 0xe879d00 (SetupUpdateProtocolManager) -> 5x NOP | ud2 probu: CAGRILDI (canli yoldan cagriliyor)');

addNopCall(0xe879a76, 0xe87a030,
  'GUVENLIK: Safe Browsing yerel hash veritabani hic kurulmaz -> SB listesi hicbir zaman indirilmez, veritabani dosyalari olusmaz.',
  'e8799a0 = SBLocalDatabaseManager::StartOnUIThread (sb_local_database_manager.cc:700-715; :709 SetupDatabase -> SBDatabase olusturur); 0xe879a76: call 0xe87a030 (SetupDatabase) -> 5x NOP; not: enabled_ bayragi (0xe879a7b) ve current_local_database_manager_ (0xe879a85) korunur, yasam dongusu bozulmaz');

fs.writeFileSync(ROOT + '/patches/security13.json', JSON.stringify({
  agent: 'security13', target: B,
  notes: 'Safe Browsing veritabani + tehdit-listesi protokol yoneticisi hic kurulmuyor (SB listesi hic indirilmiyor).',
  patches: P
}, null, 1));
console.log('patches/security13.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
