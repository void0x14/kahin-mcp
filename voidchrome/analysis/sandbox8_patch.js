const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addTrue(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: 'b001c390',
    why, evidence, confidence: 'measured'
  });
}

// A) Credentials::DropFileSystemAccess -> daima "basarili" (chroot/chdir HIC yapilmaz).
//    Kaynak: sandbox/linux/services/credentials.cc:344-352
//      bool Credentials::DropFileSystemAccess(int proc_fd) {
//        CHECK_LE(0, proc_fd);
//        CHECK(sys_chroot("/proc/self/fdinfo/") == 0);   // 349
//        CHECK(chdir("/") == 0);                          // 350
//        return true;
//      }
//    Bu, namespace sandbox'in dosya sistemi izolasyonudur (chroot). Artik hic
//    chroot yapilmaz -> hicbir dosya sistemi izolasyonu yok.
addTrue(0xd92cdc0,
  'SANDBOX: Credentials::DropFileSystemAccess daima basarili doner -> chroot("/proc/self/fdinfo/") ve chdir("/") HIC yapilmaz; dosya sistemi izolasyonu tamamen yok.',
  'd92cdc0 = Credentials::DropFileSystemAccess (credentials.cc:344-352; CHECK("sys_chroot(\\"/proc/self/fdinfo/\\") == 0") + CHECK(chdir("/") == 0)) | bool donus | b0 01 = mov $1,%al | c3 = ret');

// B) Credentials::SetCapabilities -> daima "basarili".
//    Kaynak: sandbox/linux/services/credentials.cc:221-232
//      bool Credentials::SetCapabilities(int proc_fd, const std::vector<Capability>& caps) {
//        DCHECK_LE(0, proc_fd);
//        CHECK(ThreadHelpers::IsSingleThreaded(proc_fd));
//        return SetCapabilitiesOnCurrentThread(caps);
//      }
addTrue(0xd92cc40,
  'SANDBOX: Credentials::SetCapabilities daima basarili doner -> yetki (capability) zincirinin dis ucu da etkisiz.',
  'd92cc40 = Credentials::SetCapabilities (credentials.cc:221-232; 0xd92cc60: call d92cb60 = SetCapabilitiesOnCurrentThread) | bool donus | b0 01 = mov $1,%al | c3 = ret');

// C) Credentials::SetGidAndUidMaps (ikinci kopya) -> daima "basarili".
//    Kaynak: sandbox/linux/services/credentials.cc:163-177
//      bool Credentials::SetGidAndUidMaps(gid_t gid, uid_t uid) {
//        ... NamespaceUtils::WriteToIdMapFile(kGidMapFile, gid) / kUidMapFile ...
//      }
//    Bu kopya 0xd92cb10'da; birinci kopya (0xd92cf00) sandbox6'da zaten yamalandi.
//    Ikisi de etkisizlenince /proc/self/{uid,gid}_map hic yazilmaz.
addTrue(0xd92cb10,
  'SANDBOX: Credentials::SetGidAndUidMaps (2. kopya) daima basarili doner -> /proc/self/gid_map ve /proc/self/uid_map dosyalarina hic yazilmaz.',
  'd92cb10 = Credentials::SetGidAndUidMaps kopyasi (credentials.cc:163-177; 0xd92cb2e: lea "/proc/self/gid_map" 0x2dfa960; 0xd92cb41: lea "/proc/self/uid_map" 0x2dfa980) | bool donus | b0 01 = mov $1,%al | c3 = ret');

fs.writeFileSync(ROOT + '/patches/sandbox8.json', JSON.stringify({
  agent: 'sandbox8', target: B,
  notes: 'Dosya sistemi izolasyonu (chroot) ve kalan yetki kimlik-haritasi yollari etkisizlestirildi.',
  patches: P
}, null, 1));
console.log('patches/sandbox8.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
