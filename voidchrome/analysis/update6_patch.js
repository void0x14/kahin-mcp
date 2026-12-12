const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function add(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur + ' @0x' + va.toString(16));
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: 'c3909090',
    why, evidence, confidence: 'measured'
  });
}

// ExtensionDownloader::CreateManifestLoader -> bos (void)
// Kaynak: extensions/browser/updater/extension_downloader.cc:489
//   VLOG(2) << "Fetching " << active_request->full_url() << " for " << id_list;
//   ... traffic_annotation "extension_manifest_fetcher" ...
//   resource_request->url = active_request->full_url();   <- Omaha "updates.xml" adresi
// Bu fonksiyon Omaha "service/update2/crx" ADRESINI (https://clients2.google.com/...)
// cektiren manifest istegini olusturur. Bosaltilinca hicbir guncelleme kontrolu
// istegi gonderilmez ve CRX indirilmez.
add(0xa504b30,
  'GUNCELLEME: ExtensionDownloader::CreateManifestLoader bosaltilir -> Omaha ("service/update2/crx") guncelleme kontrolu istegi HIC GONDERILMEZ; eklenti manifesti cekilmez.',
  'a504b30 = ExtensionDownloader::CreateManifestLoader (extension_downloader.cc:489 VLOG(2) << "Fetching " << active_request->full_url() << " for " << id_list; traffic annotation "extension_manifest_fetcher"; resource_request->url = active_request->full_url()) | void donus | c3 = ret');

// ExtensionDownloader::StartExtensionLoader -> bos (void)
// Kaynak: extensions/browser/updater/extension_downloader.cc:1258-1278
//   extension_loader_ = network::SimpleURLLoader::Create(...);
//   extension_loader_->DownloadToTempFile(...);
add(0xa509d30,
  'GUNCELLEME: ExtensionDownloader::StartExtensionLoader bosaltilir -> guncelleme icin CRX dosyasi (crx/blobs/...) INDIRILMEZ.',
  'a509d30 = ExtensionDownloader::StartExtensionLoader (extension_downloader.cc:1258 network::SimpleURLLoader::Create + :1275 DownloadToTempFile) | void donus | c3 = ret');

fs.writeFileSync(ROOT + '/patches/update6.json', JSON.stringify({
  agent: 'update6', target: B,
  notes: 'Eklenti guncelleme ag trafigi tamamen kesildi: manifest (Omaha kontrol) istegi ve CRX indirmesi yapilmaz.',
  patches: P
}, null, 1));
console.log('patches/update6.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
