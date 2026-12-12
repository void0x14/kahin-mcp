const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

function findAll(s){const out=[];let i=0;const n=Buffer.from(s,'latin1');
 while(true){i=b.indexOf(n,i);if(i<0)break;out.push(i);i++;}return out;}
function xrefsTo(strAddr){
  const hits=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+TEXT_LEN-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off, instrVA=off-TEXT_OFF+TEXT_VA;
    if(instrVA+len+b.readInt32LE(p+2)===strAddr) hits.push(instrVA);
  }
  return hits;
}
function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
function findFuncStart(va,maxBack=0x8000){
  const off0=va-TEXT_VA+TEXT_OFF;
  for(let d=0;d<maxBack;d++){const o=off0-d;if(o<TEXT_OFF)break;
    if(isFuncStart(o)){const p=b[o-1];if(p===0xcc||p===0x0f||p===0x90||p===0xc3||p===undefined)return o;}}
  return -1;
}

// ═══ HEDEFLI GUVENLIK NOKTALARI ═══
// Her biri: hedef davranis + onu kesin anahtar (unique) string
const TARGETS=[
 // Safe Browsing interstitial: "site tehlikeli" sayfasi
 {id:'sb-interstitial', strs:['This site is dangerous','Deceptive site ahead','safebrowsing-interstitial',
   'chrome/browser/resources/safety_check/','Safety check failed'],
  why:'Safe Browsing interstitial sayfalari -> guvenli sayfa gosterilir'},
 // Extension dogrulama
 {id:'crx-verify', strs:['extensions/common/extension_verifier.cc','extensions/browser/install_verifier.cc',
   'Extension signature verification failed','CRX_INVALID_SIGNATURE'],
  why:'Extension CRX imza dogrulamasi'},
 // Sertifika interstitial
 {id:'cert-interstitial', strs:['net::ERR_CERT','CERT_AUTHORITY_INVALID',
   'net/cert/cert_verifier.cc','chrome/browser/ui/web_contents/interstitial_page/'],
  why:'Sertifika hata ekrani (interstitial)'},
 // "controlled by automated test software" infobari
 {id:'automation-infobar', strs:['automated_testing','controlled by automated test software',
   'Chrome is being controlled by automated test software'],
  why:'Otomatik test infobari'},
 // Ilk calistirma / onboarding
 {id:'first-run', strs:['chrome/browser/ui/startup/','First Run','first_run'],
  why:'Ilk calistirma akisi'},
 // Managed policy engelleri
 {id:'policy-block', strs:['managed_prefs','ManagedPreferenceProvider','PrefPolicyHandler'],
  why:'Yonetici politikasi kisitlamalari'},
];

console.log('=== HEDEFLI GUVENLIK NOKTASI TARAMASI ===');
const foundAll={};
for(const t of TARGETS){
  console.log('\n═══ '+t.id+' :: '+t.why);
  const funcs=new Set();
  for(const s of t.strs){
    for(const a of findAll(s)){
      if(a>0x33d1b78) continue;
      const xs=xrefsTo(a);
      if(xs.length===0) continue;
      console.log('  "'+s.slice(0,42)+'" @0x'+a.toString(16)+' xref='+xs.length);
      for(const va of xs.slice(0,10)){
        const fo=findFuncStart(va);
        if(fo<0) continue;
        const fva=fo-TEXT_OFF+TEXT_VA;
        funcs.add(fva);
      }
    }
  }
  console.log('  -> '+funcs.size+' fonksiyon');
  foundAll[t.id]=[...funcs].sort((a,b)=>a-b);
}
fs.writeFileSync('/home/void0x14/voidchrome/analysis/sec_funcs.json',JSON.stringify(foundAll,null,1));
console.log('\nKaydedildi: analysis/sec_funcs.json');
