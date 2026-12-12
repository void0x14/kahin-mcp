const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function add(va, repl, why, evidence) {
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== '554889e5') throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  if (repl.length !== 8) throw new Error('replacement 4 bayt olmali');
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: repl, why, evidence, confidence: 'measured'
  });
}

// A) Credentials::SetCapabilitiesOnCurrentThread -> daima basarili, capset syscall HIC cagrilmaz.
//    Kaynak: sandbox/linux/services/credentials.cc:201-218
//      bool Credentials::SetCapabilitiesOnCurrentThread(const std::vector<Capability>& caps) {
//        struct cap_hdr hdr = {}; hdr.version = _LINUX_CAPABILITY_VERSION_3;
//        std::array<cap_data, _LINUX_CAPABILITY_U32S_3> data = {};
//        for (const Capability cap : caps) { ... }
//        return sys_capset(&hdr, data.data()) == 0; }
//    Bu, yetki (capability) degistirmenin TEK noktasidir. "mov $0x1,%al; ret" ->
//    fonksiyon "basarili" doner ama HICBIR yetki degistirilmez; capset syscall'u
//    (mov $0x7e,%edi ; call syscall) hic cagrilmaz.
add(0x5d1ded0, 'b001c390',
  'SANDBOX: Credentials::SetCapabilitiesOnCurrentThread daima basarili doner -> yetki (capability) degistirme kodu ve capset syscall\'u HIC CALISMAZ.',
  '5d1ded0 = Credentials::SetCapabilitiesOnCurrentThread (credentials.cc:201-218; 5d1dede: movq $0x20080522 = LINUX_CAPABILITY_VERSION_3; 5d1df35: mov $0x7e,%edi (sys_capset); 5d1df3c: call syscall; 5d1df41: test %eax,%eax; sete %al) | bool donus | b0 01 = mov $1,%al | c3 = ret');

// B) Credentials::HasAnyCapability -> daima false (sistemde zaten yetki yok).
//    Kaynak: sandbox/linux/services/credentials.cc:234-248
//      bool Credentials::HasAnyCapability() { ... PCHECK(sys_capget(&hdr, data.data()) == 0); ... }
//    capget sorgusu ve yetki kontrolu hic yapilmaz.
add(0xd92cc80, '31c0c390',
  'SANDBOX: Credentials::HasAnyCapability daima false doner -> capget sorgusu ve yetki kontrol kodu HIC CALISMAZ (sistemde zaten yetki yok: CapEff=0).',
  'd92cc80 = Credentials::HasAnyCapability (credentials.cc:239 PCHECK(sys_capget(&hdr, data.data()) == 0)) | bool donus | 31 c0 = xor %eax,%eax | c3 = ret');

// C) Credentials::SetGidAndUidMaps -> daima basarili, uid/gid map HIC YAZILMAZ.
//    Kaynak: sandbox/linux/services/credentials.cc:163-177
//      bool Credentials::SetGidAndUidMaps(gid_t gid, uid_t uid) {
//        ... NamespaceUtils::WriteToIdMapFile(kGidMapFile, gid) ... kUidMapFile ...
//        return true; }
//    Bu, user-namespace kurulumunda /proc/self/{uid,gid}_map dosyalarina yazan TEK fonksiyondur.
add(0xd92cf00, 'b001c390',
  'SANDBOX: Credentials::SetGidAndUidMaps daima basarili doner -> /proc/self/uid_map ve /proc/self/gid_map dosyalarina HIC YAZILMAZ (user-namespace kimlik haritasi kurulmaz).',
  'd92cf00 = Credentials::SetGidAndUidMaps (credentials.cc:163-177; d92cf1b: lea "/proc/self/uid_map" 0x1c59e2e; d92cf2e: lea "/proc/self/gid_map" 0x1c59e41) | bool donus | b0 01 = mov $1,%al | c3 = ret');

fs.writeFileSync(ROOT + '/patches/sandbox6.json', JSON.stringify({
  agent: 'sandbox6', target: B,
  notes: 'Yetki (capability) ve uid/gid map degistirme kodlari kalici olarak etkisiz: capset/capget syscall\'u ve id_map yazimi hic olmuyor.',
  patches: P
}, null, 1));
console.log('patches/sandbox6.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
