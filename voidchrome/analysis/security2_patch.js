const fs=require('fs');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;
const off=va=>va-TEXT_VA+TEXT_OFF;

const P=[];

// net::CertVerifyProc::Verify (net/cert/cert_verify_proc.cc) -> daima net::OK doner.
// 67c2084: mov -0x2c(%rbp),%eax   ; eax = rv (net::Error)
// 67c2087: add $0x148,%rsp ... 67c2098: ret   (fonksiyonun TEK ret'i)
// rv yalnizca son anda okunur; icerdeki tum kontroller (CHECK'ler dahil)
// orijinal rv ile calisir -> crash riski yok. Sonuc: hicbir sertifika hatasi
// uretilmez -> "Privacy error" interstitial'i olusmaz.
{
  const VA=0x67c2084, EXP='8b45d4';
  const cur=b.slice(off(VA),off(VA)+3).toString('hex');
  if(cur!==EXP) throw new Error('beklenen '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'31c090',
    why:'GUVENLIK: net::CertVerifyProc::Verify daima net::OK doner -> hicbir sertifika dogrulama hatasi uretilmez, "Privacy error" (cert interstitial) olusmaz. Tum ic kontroller orijinal rv ile calisir, yeni CHECK riski yok.',
    evidence:'67c17b0 = CertVerifyProc::Verify (cert_verify_proc.cc:458 CHECK) | 67c1dd7: call *0x30(%rax) = VerifyInternal | 67c2084: mov -0x2c(%rbp),%eax (rv) | 67c2087..67c2098: epilog + ret (tek ret)',
    confidence:'measured'
  });
}

fs.writeFileSync(ROOT+'/patches/security2.json',JSON.stringify({
  agent:'security2', target:B,
  notes:'Sertifika dogrulama hatalari bastan kaldirilir: Chrome artik "Privacy error" gostermez.',
  patches:P
},null,1));
console.log('patches/security2.json yazildi:',P.length,'patch');
for(const p of P) console.log('  '+p.va+'  '+p.original+' -> '+p.replacement);
