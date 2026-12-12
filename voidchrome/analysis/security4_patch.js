const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// HttpsUpgradesInterceptor::MaybeCreateInterceptor -> daima nullptr (interceptor hic olusmaz)
// Kaynak: chrome/browser/ssl/https_upgrades_interceptor.cc:186-206
//   std::unique_ptr<HttpsUpgradesInterceptor>
//   HttpsUpgradesInterceptor::MaybeCreateInterceptor(
//       content::FrameTreeNodeId frame_tree_node_id,
//       content::NavigationUIData* navigation_ui_data) {
//     auto* web_contents = content::WebContents::FromFrameTreeNodeId(frame_tree_node_id);
//     if (!web_contents) return nullptr;
//     Profile* profile = Profile::FromBrowserContext(web_contents->GetBrowserContext());
//     if (!profile || !...IsValidProfile(profile)) return nullptr;
//     return std::make_unique<HttpsUpgradesInterceptor>(frame_tree_node_id, navigation_ui_data);
//   }
// Binary (606c5b0): obje 0xb0 bayt olarak 606c617'de olusturulur (constructor inline),
//   son donus: 606c72a: mov %r14,%rax ; ret  (unique_ptr rax ile doner).
//   606c743: nullptr donus yolu.
// Patch: fonksiyonun ilk 3 baytini "xor %eax,%eax ; ret" ile degistir -> interceptor
//   hic yaratilmaz, URLLoaderFactory zincirine girmez -> 307 "HttpsUpgrades" redirect'i
//   olusmaz -> http:// adresler http:// olarak kalir (sertifika/HSTS zorlamasi gibi
//   hicbir sey degismez, sadece zorlanan yonlendirme olmaz).
{
  const VA = 0x606c5b0, EXP = '554889';
  const cur = b.slice(off(VA), off(VA) + 3).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c3',
    why: 'GUVENLIK: Zorunlu http->https yonelendirmesi (HttpsUpgrades) tamamen kapatilir -> interceptor hic olusmaz, 307 "HttpsUpgrades" redirect\'i olusmaz; http:// adresler http:// olarak kalir.',
    evidence: '606c5b0 = HttpsUpgradesInterceptor::MaybeCreateInterceptor (https_upgrades_interceptor.cc:186-206; 606c617: mov $0xb0,%edi + operator new + lea 0x11c6a530 (vtable); 606c72a: mov %r14,%rax; ret; 606c743: nullptr donus yolu) | 55 48 89 -> 31 c0 c3 (xor %eax,%eax ; ret)',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/security4.json', JSON.stringify({
  agent: 'security4', target: B,
  notes: 'Zorunlu http->https zorlamasi (HttpsUpgradesInterceptor) tamamen kapatildi: interceptor hic olusmaz.',
  patches: P
}, null, 1));
console.log('patches/security4.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
