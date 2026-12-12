const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// ---------------------------------------------------------------- security5
// Safe Browsing: senkron kontrol sonucu "tehlikeli" olsa bile navigasyon ASLA
// iptal edilmez; loader "devam et" yolundan gecer.
// Kaynak: components/safe_browsing/content/browser/browser_url_loader_throttle.cc:474-518
//   void BrowserURLLoaderThrottle::OnCompleteSyncCheck(
//       UrlCheckerHolder::OnCompleteCheckResult result) {
//     ...
//     if (result.proceed) {
//       if (pending_sync_checks_ == 0 && deferred_) {
//         deferred_ = false; delegate_->Resume(); MaybeTransferAsyncChecker();
//       }
//     } else {
//       BlockUrlLoader(result.showed_interstitial);   // <- engelleme yolu
//     }
//   }
// Binary (5315d40 = OnCompleteSyncCheck):
//   5315de5: mov -0x38(%rbp),%rax
//   5315de9: cmpb $0x1,0x78(%rax)
//   5315ded: je 5316250          ; "devam et" -> resume yolu
//   5315df3: <engelleme yolu>     ; ... 5315ea3/5315ec9: call *%rcx (CancelWithError)
//            5315eac: movb $0x1,0x20(%rax)  ; blocked_ = true
//   5316250: mov -0x38(%rbp),%rax ; 5316254: mov 0x90(%rax),%rax  (delegate)
//            531625b: test %rax,%rax ; 531625e: je 53167f3 (int3, derleyici: imkansiz)
//            5316264: mov 0x4(%rax),%al  ; delegate->deferred_
//            5316269: jne 53167f3 (int3, imkansiz)
//            53162aa: call *0x90(%rax) ; delegate->Resume()
// Patch: engelleme yolunun basi (5315df3) "devam et" yoluna (5316250) atlanir.
//   5 bayt: 45 31 e4 48 8d  ->  e9 58 04 00 00   (jmp 5316250)
// Not: resume yolundaki iki denetim (delegate null / deferred_ false) derleyici
//   tarafindan int3 ile "imkansiz" isaretlenmis; senkron kontrol yolunda
//   delegate daima var ve loader her zaman deferred -> bu denetimler tutar.
{
  const VA = 0x5315df3, EXP = '4531e4488d';
  const cur = b.slice(off(VA), off(VA) + 5).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'e958040000',
    why: 'GUVENLIK: Safe Browsing senkron kontrol sonucu "tehlikeli" olsa bile navigasyon iptal edilmez; loader "devam et" yolundan gecer -> SB hicbir zaman engel/interstitial uretemez.',
    evidence: '5315d40 = BrowserURLLoaderThrottle::OnCompleteSyncCheck; 5315de9: cmpb $0x1,0x78(%rax); 5315ded: je 5316250 (devam et -> Resume); 5315df3: engelleme yolu (5315ea3/5315ec9: call *%rcx = CancelWithError; 5315eac: blocked_=true); 5316250: resume yolu (5316264: delegate->deferred_ denetimi, 53162aa: call *0x90(%rax) = Resume) | 45 31 e4 48 8d -> e9 58 04 00 00',
    confidence: 'measured'
  });
}

// ----------------------------------------------------------------- sandbox7
// SandboxLinux::InitializeSandbox -> daima false.
// Kaynak: sandbox/policy/linux/sandbox_linux.cc:345-522
//   bool SandboxLinux::InitializeSandbox(sandbox_type, hook, options) {
//     ...
//     if (sandbox_type == sandbox::mojom::Sandbox::kNoSandbox) {
//       return false;              // 521-522
//     }
//     ... seccomp-bpf / namespace / setuid kurulumu ...
//   }
// "no-sandbox" bayragi her zaman TRUE oldugu icin sandbox turu DAIMA kNoSandbox'dir
// ve bu fonksiyon zaten 521-522'de false donmektedir. Patch bunu acikca sabitler:
// sandbox politikasi hicbir zaman kurulmaz (BPF/namespace/setuid yok).
{
  const VA = 0x5d1ce80, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('B beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'SANDBOX: SandboxLinux::InitializeSandbox daima false doner (kNoSandbox yoluyla ayni) -> sandbox politikasi hic kurulmaz: ne seccomp-BPF, ne namespace, ne setuid.',
    evidence: '5d1ce80 = SandboxLinux::InitializeSandbox (sandbox_linux.cc:345; :521-522 "if (sandbox_type == kNoSandbox) return false;") | bool donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

// NOT: namespace_sandbox.cc icindeki sinyal isleyici kurulumu (0x4c80ba0) ZATEN
// sandbox.json tarafindan etkisizlestirildi (b001c390) -> burada tekrar edilmedi.

fs.writeFileSync(ROOT + '/patches/security5.json', JSON.stringify({
  agent: 'security5', target: B,
  notes: 'Safe Browsing senkron kontrol engellemesi kapatildi (navigasyon her zaman devam eder) + kalan iki sandbox giris noktasi etkisizlestirildi.',
  patches: P
}, null, 1));
console.log('patches/security5.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
