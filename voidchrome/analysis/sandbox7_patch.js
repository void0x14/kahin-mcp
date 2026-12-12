const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addBoolTrue(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: 'b001c390',
    why, evidence, confidence: 'measured'
  });
}

// A) SandboxLinux::InitializeSandbox -> daima false (kNoSandbox yoluyla ayni).
//    Kaynak: sandbox/policy/linux/sandbox_linux.cc:345, 521-522
//      bool SandboxLinux::InitializeSandbox(sandbox_type, hook, options) {
//        ...
//        if (sandbox_type == mojom::Sandbox::kNoSandbox) { return false; }
//        ... seccomp-bpf / namespace / setuid kurulumu ...
//      }
//    "no-sandbox" her zaman TRUE oldugu icin tur DAIMA kNoSandbox'dir; patch
//    bunu acikca sabitler: sandbox politikasi (BPF/namespace/setuid) hic kurulmaz.
// NOT: InitializeSandbox icin "false" dondurmek dogru olan: kNoSandbox yolunda
// gercek kod da false doner (sandbox_linux.cc:521-522) -> davranis degismez.
{
  const VA = 0x5d1ce80, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('A beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'SANDBOX: SandboxLinux::InitializeSandbox daima false doner (kNoSandbox yoluyla birebir ayni) -> sandbox politikasi hic kurulmaz: ne seccomp-BPF, ne namespace, ne setuid.',
    evidence: '5d1ce80 = SandboxLinux::InitializeSandbox (sandbox_linux.cc:345; :521-522 "if (sandbox_type == kNoSandbox) return false;") | bool donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

// B) Credentials::DropAllCapabilitiesOnCurrentThread -> daima "basarili".
//    Kaynak: sandbox/linux/services/credentials.cc:196-198
//      bool Credentials::DropAllCapabilitiesOnCurrentThread() {
//        return SetCapabilitiesOnCurrentThread(std::vector<Capability>());
//      }
//    Capset syscall'u zaten 5d1ded0'da atlandi; bu da zincirin dis ucu.
addBoolTrue(0x5d1dc60,
  'SANDBOX: Credentials::DropAllCapabilitiesOnCurrentThread daima basarili doner -> yetki (capability) dusurme zinciri tamamen etkisiz.',
  '5d1dc60 = Credentials::DropAllCapabilitiesOnCurrentThread (credentials.cc:196-198; 5d1ded0 = icteki SetCapabilitiesOnCurrentThread, capset syscall\'u orada) | bool donus | b0 01 = mov $1,%al | c3 = ret');

// C) Credentials::SetCapabilitiesOnCurrentThread -> daima "basarili".
//    Kaynak: sandbox/linux/services/credentials.cc:201-218
//      bool Credentials::SetCapabilitiesOnCurrentThread(const std::vector<Capability>& caps) {
//        ... return sys_capset(&hdr, data.data()) == 0;
//      }
addBoolTrue(0xd92cb60,
  'SANDBOX: Credentials::SetCapabilitiesOnCurrentThread daima basarili doner -> hicbir yetki degistirilmez (capset çağrılmaz).',
  'd92cb60 = Credentials::SetCapabilitiesOnCurrentThread (credentials.cc:201-218; 0xd92cb8a: call 5d1ded0 = icteki capset yolu) | bool donus | b0 01 = mov $1,%al | c3 = ret');

fs.writeFileSync(ROOT + '/patches/sandbox7.json', JSON.stringify({
  agent: 'sandbox7', target: B,
  notes: 'Kalan sandbox giris noktalari: InitializeSandbox ve yetki (capability) yonetim zinciri tamamen etkisiz.',
  patches: P
}, null, 1));
console.log('patches/sandbox7.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
