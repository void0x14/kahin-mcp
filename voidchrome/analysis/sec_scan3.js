const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;

function findAll(s){const out=[];let i=0;const n=Buffer.from(s,'latin1');
 while(true){i=b.indexOf(n,i);if(i<0)break;out.push(i);i++;}return out;}
// kaynak yolu string'inin TAM adresi (geriye tara)
function srcAddr(path){
  const idxs=findAll(path);
  const out=[];
  for(const i of idxs){
    let st=i; while(st>0 && b[st-1]>=0x20 && b[st-1]<0x7f) st--;
    if(b.toString('latin1',st,i+path.length).endsWith(path)) out.push(st);
  }
  return out;
}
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

// ═══ GUVENLIK KATMANLARININ KAYNAK DOSYALARI ═══
const GROUPS={
 'safe_browsing':[
  'chrome/browser/safe_browsing/safe_browsing_service.cc',
  'chrome/browser/safe_browsing/safe_browsing_ui_delegate.cc',
  'chrome/browser/safe_browsing/safe_browsing_interstitial.cc',
  'chrome/browser/safe_browsing/safe_browsing_blocking_page.cc',
  'chrome/browser/safe_browsing/safe_browsing_navigation_error_page.cc',
  'safe_browsing/safe_browsing_service.cc',
 ],
 'extension_verify':[
  'extensions/common/extension_verifier.cc',
  'extensions/browser/install_verifier.cc',
  'extensions/browser/extension_install_interceptor.cc',
  'extensions/common/extension.cc',
 ],
 'cert_verifier':[
  'net/cert/cert_verifier.cc',
  'net/cert/cert_verify_proc.cc',
  'chrome/browser/ui/web_contents/interstitial_page/tab_restore_interstitial.cc',
 ],
 'interstitial':[
  'chrome/browser/ui/web_contents/interstitial_page/interstitial_page_tab_helper.cc',
  'chrome/browser/ui/web_contents/interstitial_page/typed_interstitial_controller.cc',
 ],
 'automation_infobar':[
  'chrome/browser/ui/automation/automation_infobar_delegate.cc',
  'chrome/browser/devtools/devtools_window.cc',
 ],
 'first_run':[
  'chrome/browser/ui/startup/first_run_utils.cc',
  'chrome/browser/ui/startup/default_browser_utils.cc',
 ],
 'policy':[
  'chrome/browser/policy/pref_policy_handler.cc',
  'chrome/browser/policy/managed_user_policy_store.cc',
 ],
 'download_protection':[
  'chrome/browser/download/download_protection_check.cc',
 ],
 'password_protection':[
  'chrome/browser/password_manager/password_manager_service.cc',
 ],
 'domain_reliability':[
  'chrome/browser/domain_reliability/domain_reliability_service.cc',
 ],
};
const result={};
for(const [g,paths] of Object.entries(GROUPS)){
  const funcs=new Set();
  console.log('\n═══ '+g);
  for(const p of paths){
    const addrs=srcAddr(p);
    for(const a of addrs){
      const xs=xrefsTo(a);
      if(xs.length===0){ continue; }
      const fl=new Set();
      for(const va of xs){ const fo=findFuncStart(va); if(fo>=0) fl.add(fo-TEXT_OFF+TEXT_VA); }
      if(fl.size){ console.log('  '+p+' -> '+fl.size+' fonk'); [...fl].forEach(f=>funcs.add(f)); }
    }
  }
  console.log('  TOPLAM: '+funcs.size+' fonksiyon');
  result[g]=[...funcs].sort((a,b)=>a-b);
}
fs.writeFileSync('/home/void0x14/voidchrome/analysis/sec_funcs.json',JSON.stringify(result,null,1));
console.log('\nKaydedildi.');
