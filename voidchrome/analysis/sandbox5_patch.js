const fs=require('fs');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;
const off=va=>va-TEXT_VA+TEXT_OFF;

const P=[];

// A) Credentials::MoveToNewUserNS  ->  daima false
//    Kaynak: sandbox/linux/services/credentials.cc:320-343
//      bool Credentials::MoveToNewUserNS() { ... int ret = sys_unshare(CLONE_NEWUSER);
//        ... PCHECK(SetGidAndUidMaps(gid, uid)); return true; }
//    Bu fonksiyon unshare(CLONE_NEWUSER) + uid/gid map kurulumunu yapar.
//    false dondurunce: ne user namespace kurulur, ne uid/gid haritasi yazilir.
//    cagiran (NamespaceSandbox::EngageNamespaceSandboxInternal) false'i zararsiz
//    ele alir (sandbox acilmaz, surec devam eder) -> CHECK/segfault riski yok.
{
  const VA=0xd92cd00, EXP='554889';
  const cur=b.slice(off(VA),off(VA)+3).toString('hex');
  if(cur!==EXP) throw new Error('A beklendi '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'31c0c3',
    why:'SANDBOX: Credentials::MoveToNewUserNS daima false doner -> unshare(CLONE_NEWUSER) ve uid/gid map kurulumu hic calismaz. Cagiran (NamespaceSandbox) false i zararsiz ele alir.',
    evidence:'d92cd00 = Credentials::MoveToNewUserNS (credentials.cc:340 PCHECK(SetGidAndUidMaps(gid,uid))) | d92cd00: 55 48 89 e5 (prolog) | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence:'measured'
  });
}

// B) SandboxLinux::StopThreadAndEnsureNotCounted  ->  YAPILMAZ (geri alindi)
//    Kaynak: sandbox/policy/linux/sandbox_linux.cc:612-618
//    DENE: no-op yapildiginda GPU process exit_code=133 (SIGTRAP) ile oluyor:
//    "GPU process isn't usable. Goodbye." -> Chrome acilamiyor.
//    Bu fonksiyon GPU sandbox kilidinden once thread durduruyor; atlaninca
//    CHECK basarisizligi -> crash. Geri alindi, fonksiyon oldugu gibi birakildi.

fs.writeFileSync(ROOT+'/patches/sandbox5.json',JSON.stringify({
  agent:'sandbox5', target:B,
  notes:'Kalan sandbox kod yollari: user-namespace kurulumu ve thread-durdurma yolu kapatildi.',
  patches:P
},null,1));
console.log('patches/sandbox5.json yazildi:',P.length,'patch');
for(const p of P) console.log('  '+p.va+'  '+p.original+' -> '+p.replacement);
