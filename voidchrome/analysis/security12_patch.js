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

// A) DownloadProtectionService::ParseManualBlocklistFlag -> hicbir sey yapma.
//    Kaynak: chrome/browser/safe_browsing/download_protection/download_protection_service.cc:185-203
//      void DownloadProtectionService::ParseManualBlocklistFlag() {
//        if (!command_line->HasSwitch(kSbManualDownloadBlocklist)) return;
//        ... manual_blocklist_hashes_.insert(...) ...
//        else LOG(FATAL) << "Bad sha256 hex value ..."
//      }
//    Elle yazilan tehlikeli-indirme engelleme listesi hic yuklenmez -> bu guvenlik
//    yolu tamamen devre disi. (ud2 probu ile CAGRILDI kanitlandi)
addVoid(0x6d61850,
  'GUVENLIK: Safe Browsing elle indirme engelleme listesi (--safebrowsing-blocklist) hic yuklenmez -> manuel tehlikeli-indirme engelleme yolu devre disi; "Bad sha256 hex value" LOG(FATAL) yolu da tetiklenemez.',
  '6d61850 = DownloadProtectionService::ParseManualBlocklistFlag (download_protection_service.cc:185-203; :187 HasSwitch(kSbManualDownloadBlocklist); :197 manual_blocklist_hashes_.insert; :199 LOG(FATAL) "Bad sha256 hex value"); ud2 probu: CAGRILDI (runtime\'da gercekten cagriliyor) | void donus | 31 c0 = xor %eax,%eax | c3 = ret');

// B) V4UpdateProtocolManager::ScheduleNextUpdateAfterInterval -> hicbir sey yapma.
//    Kaynak: components/safe_browsing/core/browser/db/v4_update_protocol_manager.cc:124
//      void V4UpdateProtocolManager::ScheduleNextUpdateAfterInterval(base::TimeDelta interval) {
//        update_timer_.Start(FROM_HERE, interval, this, &V4UpdateProtocolManager::StartUpdate);
//      }
//    SB tehdit-listesi (hash veritabani) yenileme zamanlayicisi hic kurulmaz.
//    (ud2 probu: CAGRILDI)
addVoid(0xe885620,
  'GUVENLIK: Safe Browsing v4 tehdit-listesi yenileme zamanlayicisi hic kurulmaz -> SB listesi hicbir zaman yeniden indirilmez/tazelenmez.',
  'e885620 = V4UpdateProtocolManager::ScheduleNextUpdateAfterInterval (v4_update_protocol_manager.cc:124; update_timer_.Start(FROM_HERE, interval, this, &V4UpdateProtocolManager::StartUpdate)); ud2 probu: CAGRILDI | void donus | 31 c0 = xor %eax,%eax | c3 = ret');

fs.writeFileSync(ROOT + '/patches/security12.json', JSON.stringify({
  agent: 'security12', target: B,
  notes: 'SB elle indirme engelleme listesi ve v4 tehdit-listesi zamanlayicisi kalici olarak etkisiz.',
  patches: P
}, null, 1));
console.log('patches/security12.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
