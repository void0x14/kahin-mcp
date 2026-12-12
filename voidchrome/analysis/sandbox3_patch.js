const fs=require('fs');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;
const off=va=>va-TEXT_VA+TEXT_OFF;

const P=[];

// prctl(PR_SET_NO_NEW_PRIVS=38, 1, 0,0,0) -> cagri YAPILMAZ.
// 5 baytlik `call prctl@plt` yerine `xor %eax,%eax` + 3 nop yazilir:
//   * no_new_privs bayragi hic set edilmez,
//   * eax=0 doner -> cagiricinin "basarili" yolu (test %eax,%eax; je) korunur,
//   * errno/EINVAL bagimliligi olmaz, hata logu hic olusmaz.
// (once arg2=0 ile denenmisti: kernel EINVAL donuyordu; Chromium bunu
//  tolere ediyordu ama cagri hic yapilmamasi daha saglam.)
for(const va of [0x4bd4b9e, 0x52a70e0]){
  const cur=b.slice(off(va),off(va)+5).toString('hex');
  if(cur.slice(0,2)!=='e8') throw new Error('call bekleniyordu, bulundu '+cur+' @0x'+va.toString(16));
  P.push({
    offset:off(va), offset_hex:'0x'+off(va).toString(16), va:'0x'+va.toString(16),
    original:cur, replacement:'31c0909090',
    why:'SANDBOX: prctl(PR_SET_NO_NEW_PRIVS, 1, ...) cagrisi tamamen atlanir (xor %eax,%eax + nop). no_new_privs bayragi hic set edilmez; eax=0 dondugu icin cagiricinin basari yolu degismez.',
    evidence:'bf 26 00 00 00 (mov $0x26,%edi=38) | be 01 00 00 00 (mov $1,%esi) | 31 d2 31 c9 45 31 c0 31 c0 | e8 .. .. .. .. (call prctl@plt) | 85 c0 (test %eax,%eax) | 74 .. (je basari)',
    confidence:'measured'
  });
}

fs.writeFileSync(ROOT+'/patches/sandbox3.json',JSON.stringify({
  agent:'sandbox3', target:B,
  notes:'no_new_privs kalintisi: zygote/child sureclerine PR_SET_NO_NEW_PRIVS artik set edilmiyor.',
  patches:P
},null,1));
console.log('patches/sandbox3.json yazildi:',P.length,'patch');
for(const p of P) console.log('  '+p.va+'  '+p.original+' -> '+p.replacement);
