const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// SetuidSandboxHost::PrependWrapper -> hicbir sey yapma (SUID helper hic prepended edilmez).
// Kaynak: sandbox/linux/suid/client/setuid_sandbox_host.cc:158-179
//   void SetuidSandboxHost::PrependWrapper(base::CommandLine* cmd_line) {
//     std::string sandbox_binary(GetSandboxBinaryPath().value());
//     struct stat st;
//     if (sandbox_binary.empty() || stat(sandbox_binary.c_str(), &st) != 0) {
//       LOG(FATAL) << "The SUID sandbox helper binary is missing: " ... ;   // 161-168
//     }
//     if (access(...) != 0 || st.st_uid != 0 || (st.st_mode & S_ISUID) == 0 || ...) {
//       LOG(FATAL) << "The SUID sandbox helper binary was found, but is not
//                   configured correctly. ..." ;                             // 170-176
//     }
//     cmd_line->PrependWrapper(sandbox_binary);                             // 178
//   }
// Binary: 0xd935460 (satır 172 = ikinci LOG(FATAL)).
// Bu fonksiyon yalnizca setuid sandbox yolu secildiginde cagrilir; yardimci binary
// kopyadan silindigi icin bugun hic cagrilmaz (browser aciliyor, FATAL yok).
// Patch: yardimci binary yolu HIC kullanilmaz -> setuid sandbox hicbir zaman
// devreye girmez; "yardimci eksik" FATAL'i de tetiklenemez (cokmesiz form).
{
  const VA = 0xd935460, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + VA.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'SANDBOX: SUID (setuid) yardimcisi hicbir zaman komut satirina eklenmez -> setuid sandbox yolu tamamen devre disi; "yardimci eksik" LOG(FATAL) tetiklenemez.',
    evidence: 'd935460 = SetuidSandboxHost::PrependWrapper (setuid_sandbox_host.cc:158-179; :161-168 LOG(FATAL) "SUID sandbox helper binary is missing"; :170-176 LOG(FATAL) "not configured correctly"; :178 cmd_line->PrependWrapper(sandbox_binary)) | void donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/sandbox13.json', JSON.stringify({
  agent: 'sandbox13', target: B,
  notes: 'SUID yardimcisi komut satirina eklenmesi kalici olarak kapatildi (cokmesiz form: girisin tamami degil, yalnizca helper kullanimi).',
  patches: P
}, null, 1));
console.log('patches/sandbox13.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
