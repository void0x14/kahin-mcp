const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
// A) SBLocalDatabaseManager::CheckBrowseUrl -> daima true (kontrol yapilmaz).
//    Kaynak: components/safe_browsing/core/browser/db/sb_local_database_manager.cc:466-497
//      bool SBLocalDatabaseManager::CheckBrowseUrl(url, threat_types, client, check_type) {
//        ...
//        if (!enabled_ || !CanCheckUrl(url)) { return true; }   // 483-485
//        ... HandleCheck(...); return false;                     // 487-496
//      }
//    "true" = "kontrol gerekmiyor / guvenli" demektir. Bu patch ile local hash
//    veritabani HICBIR zaman bir URL kontrolu baslatmaz -> navigasyon engelleme
//    karari hicbir zaman "tehlikeli" olamaz.
{
  const VA = 0xe878820, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('A beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'b001c390',
    why: 'GUVENLIK: Safe Browsing local veritabani gecme kontrolu (CheckBrowseUrl) daima "kontrol gerekmiyor" doner -> hicbir URL "tehlikeli" ilan edilemez, navigasyon engellenemez.',
    evidence: 'e878820 = SBLocalDatabaseManager::CheckBrowseUrl (sb_local_database_manager.cc:466; :483-485 "if (!enabled_ || !CanCheckUrl(url)) return true;"; :487 HandleCheck) | bool donus | b0 01 = mov $1,%al | c3 = ret',
    confidence: 'measured'
  });
}

// B) SBLocalDatabaseManager::CheckDownloadUrl -> daima true.
//    Kaynak: ayni dosya, 499-519
//      bool SBLocalDatabaseManager::CheckDownloadUrl(url_chain, client) {
//        if (!enabled_ || url_chain.empty()) { return true; }
//        ... HandleCheck(...); return false;
//      }
//    Tehlikeli indirme korumasinin veritabani kismi hicbir zaman devreye girmez.
{
  const VA = 0xe878d00, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('B beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'b001c390',
    why: 'GUVENLIK: Tehlikeli indirme korumasinin veritabani kontrolu (CheckDownloadUrl) daima "kontrol gerekmiyor" doner -> indirmeler hicbir zaman tehlikeli olarak isaretlenemez.',
    evidence: 'e878d00 = SBLocalDatabaseManager::CheckDownloadUrl (sb_local_database_manager.cc:499; :508-510 "if (!enabled_ || url_chain.empty()) return true;") | bool donus | b0 01 = mov $1,%al | c3 = ret',
    confidence: 'measured'
  });
}

// C) SBLocalDatabaseManager::CheckExtensionIDs -> daima true.
//    Kaynak: ayni dosya, 521-...
{
  const VA = 0xe878e70, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('C beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'b001c390',
    why: 'GUVENLIK: SB local veritabani eklenti kimligi kontrolu (CheckExtensionIDs) daima "kontrol gerekmiyor" doner.',
    evidence: 'e878e70 = SBLocalDatabaseManager::CheckExtensionIDs (sb_local_database_manager.cc:521) | bool donus | b0 01 = mov $1,%al | c3 = ret',
    confidence: 'measured'
  });
}

// D) SBLocalDatabaseManager::CheckUrlForSubresourceFilter -> daima true.
//    Kaynak: ayni dosya, 611 (bool)
{
  const VA = 0x74b5e90, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('D beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'b001c390',
    why: 'GUVENLIK: SB alt kaynak filtre (subresource filter) kontrolu daima "kontrol gerekmiyor" doner.',
    evidence: '74b5e90 = SBLocalDatabaseManager::CheckUrlForSubresourceFilter (sb_local_database_manager.cc:611) | bool donus | b0 01 = mov $1,%al | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/security6.json', JSON.stringify({
  agent: 'security6', target: B,
  notes: 'Safe Browsing local veritabani kontrolleri kalici olarak etkisiz: hicbir URL/indirme "tehlikeli" ilan edilemez.',
  patches: P
}, null, 1));
console.log('patches/security6.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
