const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// DownloadProtectionService::SetEnabled -> koruma daima KAPALI.
// Kaynak: chrome/browser/safe_browsing/download_protection/download_protection_service.cc:174-183
//   void DownloadProtectionService::SetEnabled(bool enabled) {
//     DCHECK_CURRENTLY_ON(BrowserThread::UI);
//     if (enabled == enabled_) { return; }
//     enabled_ = enabled;
//     if (!enabled_) { CancelPendingRequests(); }
//   }
// Binary (9986d60):
//   9986d64: test %esi,%esi            ; enabled parametresi
//   9986d66: je 9986d71
//   9986d68: cmpb $0x1,0x90(%rdi)      ; enabled_ (ofset 0x90)
//   9986d73: movb $0x0,0x90(%rdi)      ; enabled_ = 0
//   9986d7a: pop rbp; jmp 9986d80      ; CancelPendingRequests()
// Patch: enabled_ (0x90) daima 0 -> tehlikeli indirme korumasi HIC BIR ZAMAN devreye girmez.
{
  const VA = 0x9986d60, EXP = '554889e585';
  const cur = b.slice(off(VA), off(VA) + 5).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'c6479000c3',
    why: 'GUVENLIK: Tehlikeli indirme korumasi kalici olarak devre disi -> DownloadProtectionService::enabled_ daima 0; hicbir indirme taranmaz, hicbir indirme engellenmez.',
    evidence: '9986d60 = DownloadProtectionService::SetEnabled (download_protection_service.cc:174-183; 9986d68: cmpb $0x1,0x90(%rdi) = enabled_ uyesi; 9986d73: movb $0x0,0x90(%rdi)) | c6 47 90 00 = movb $0x0,0x90(%rdi) | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/security8.json', JSON.stringify({
  agent: 'security8', target: B,
  notes: 'Tehlikeli indirme korumasi (DownloadProtectionService) kalici olarak devre disi birakildi.',
  patches: P
}, null, 1));
console.log('patches/security8.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
