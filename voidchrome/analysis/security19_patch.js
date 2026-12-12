const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addVoid(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: '31c0c390',
    why, evidence, confidence: 'measured'
  });
}

// A) SBLocalDatabaseManager::SetupDatabase -> hicbir sey yapma.
//    Kaynak: components/safe_browsing/core/browser/db/sb_local_database_manager.cc:1488
//      void SBLocalDatabaseManager::SetupDatabase() {
//        CHECK(!base_path_.empty(), base::NotFatalUntil::M162);
//        CHECK(!list_infos_.empty(), base::NotFatalUntil::M162);
//        ... SBDatabase olusturur ...
//      }
//    Onemli: SetupDatabase() VIRTUAL'dir; taban sinif
//    SafeBrowsingDatabaseManager::StartOnUIThread() sanal cagri ile buraya
//    duser. Bu yuzden CAĞRI NOKTASI degil, FONKSIYONUN KENDISI etkisiz
//    kilinir -> SB hash veritabani HICBIR YOLDA olusmaz.
addVoid(0xe87a030,
  'GUVENLIK: Safe Browsing yerel hash veritabani (SBDatabase) HICBIR YOLDA olusmaz -> SB tehdit listesi hicbir zaman indirilmez/tazelenmez, diskte SB veritabani dosyalari olusmaz.',
  'e87a030 = SBLocalDatabaseManager::SetupDatabase (sb_local_database_manager.cc:1488; :1488 CHECK(!base_path_.empty()); :1489 CHECK(!list_infos_.empty()); sanal fonksiyon -> taban sinif SafeBrowsingDatabaseManager::StartOnUIThread sanal cagri ile buraya duser); void donus | 31 c0 = xor %eax,%eax | c3 = ret');

// B) SBLocalDatabaseManager::SetupUpdateProtocolManager -> hicbir sey yapma.
//    Kaynak: components/safe_browsing/core/browser/db/sb_local_database_manager.cc
//      void SBLocalDatabaseManager::SetupUpdateProtocolManager(...) {
//        ... v4/v5 tehdit-listesi protokol yoneticisi olusturur ...
//      }
//    Bu olmadan SB tehdit-listesi (hash listesi) indirilmez/tazelenmez.
addVoid(0xe879d00,
  'GUVENLIK: Safe Browsing tehdit-listesi (hash listesi) protokol yoneticisi HICBIR YOLDA kurulmaz -> SB listesi asla indirilmez/tazelenmez.',
  'e879d00 = SBLocalDatabaseManager::SetupUpdateProtocolManager (sb_local_database_manager.cc; StartOnUIThread:708 sanal cagri ile buraya duser; v4/v5_update_protocol_manager olusturur); void donus | 31 c0 = xor %eax,%eax | c3 = ret');

fs.writeFileSync(ROOT + '/patches/security19.json', JSON.stringify({
  agent: 'security19', target: B,
  notes: 'SB veritabani + tehdit-listesi protokol yoneticisi FONKSIYON seviyesinde etkisiz (sanal cagri yolu da kapatilir).',
  patches: P
}, null, 1));
console.log('patches/security19.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
