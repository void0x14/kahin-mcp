const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addFalse(va, why, evidence) {
  const EXP = '554889e5';
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== EXP) throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: '31c0c390',
    why, evidence, confidence: 'measured'
  });
}

// A) Credentials::GetRESIds -> daima false.
//    Kaynak: sandbox/linux/services/credentials.cc:149-160
//      bool Credentials::GetRESIds(uid_t* resuid, gid_t* resgid) {
//        PCHECK(sys_getresuid(&ruid, &euid, &suid) == 0);
//        PCHECK(sys_getresgid(&rgid, &egid, &sgid) == 0);
//        const bool uids_are_equal = ...;
//        if (!uids_are_equal) return false;
//        ...
//      }
//    Cagrilari: MoveToNewUserNS (zaten false), CanCreateProcessInNewUserNS,
//    SetGidAndUidMaps (sadece DCHECK) -> hepsi "false" yolunu guvenli ele alir.
//    Etki: getresuid/getresgid sorgusu hic yapilmaz.
addFalse(0x52e3b60,
  'SANDBOX: Credentials::GetRESIds daima false doner -> getresuid/getresgid sorgusu ve kimlik (uid/gid) okuma yolu HIC CALISMAZ.',
  '52e3b60 = Credentials::GetRESIds (credentials.cc:149-160; PCHECK(sys_getresuid...) + PCHECK(sys_getresgid...)); cagrilari: 0x52e3930 (MoveToNewUserNS, zaten false), 0x736ee00 (CanCreateProcessInNewUserNS), 0x736ebf0 | bool donus | 31 c0 = xor %eax,%eax | c3 = ret');

// B) Credentials::CanCreateProcessInNewUserNS -> daima false.
//    Kaynak: sandbox/linux/services/credentials.cc:267-300
//      bool Credentials::CanCreateProcessInNewUserNS() {
//        ... GetRESIds(&uid, &gid) ... fork/clone denemesi ...
//      }
//    Etki: "yeni user namespace icinde surec olusturulabilir mi" sorgusu ve
//    denemesi hic yapilmaz.
addFalse(0x736ee00,
  'SANDBOX: Credentials::CanCreateProcessInNewUserNS daima false doner -> yeni user namespace icinde surec olusturma denemesi (fork/clone) HIC YAPILMAZ.',
  '736ee00 = Credentials::CanCreateProcessInNewUserNS (credentials.cc:267-300; 0x736ee1b: call 52e3b60 = GetRESIds; 0x736ec2d: call 52e3b60) | bool donus | 31 c0 = xor %eax,%eax | c3 = ret');

fs.writeFileSync(ROOT + '/patches/sandbox11.json', JSON.stringify({
  agent: 'sandbox11', target: B,
  notes: 'Kalan credentials.cc sorgu yollari (uid/gid okuma, yeni user namespace testi) etkisizlestirildi.',
  patches: P
}, null, 1));
console.log('patches/sandbox11.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
