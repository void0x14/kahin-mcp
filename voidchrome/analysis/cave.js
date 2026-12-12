const fs=require('fs');
const b=fs.readFileSync('/opt/google/chrome/chrome');
const TEXT_OFF=0x33d2000, TEXT_LEN=0xe38dcc0, TEXT_VA=0x33d3000;

// 1) CODE CAVE: ardisik int3(0xcc)/ud2(0x0f0b) padding bloklari
const caves=[];
let i=TEXT_OFF, run=0, start=0;
for(; i<TEXT_OFF+TEXT_LEN; i++){
  const isPad = b[i]===0xcc || (b[i]===0x0f && b[i+1]===0x0b);
  if(isPad){ if(run===0) start=i; run++; }
  else { if(run>=64) caves.push({off:start, len:run, va:start-TEXT_OFF+TEXT_VA}); run=0; }
}
if(run>=64) caves.push({off:start,len:run,va:start-TEXT_OFF+TEXT_VA});
caves.sort((a,b)=>b.len-a.len);
console.log('=== CODE CAVE (>=64 bayt padding) ===');
console.log('toplam:',caves.length);
caves.slice(0,12).forEach(c=>console.log('  VA 0x'+c.va.toString(16),'fileoff 0x'+c.off.toString(16),'len',c.len));
const big=caves.filter(c=>c.len>=256).length;
const big512=caves.filter(c=>c.len>=512).length;
console.log('>=256 bayt:',big,' >=512 bayt:',big512);

// 2) SÜRTÜNME SWITCH'LERI: binary icindeki switch-name stringleri
function findAll(s){const out=[];let p=0;const n=Buffer.from(s,'latin1');
 while(true){p=b.indexOf(n,p);if(p<0)break;out.push(p);p++;}
 return out;}
const friction=['no-first-run','no-default-browser-check','disable-session-crashed-bubble',
'hide-crash-restore-bubble','disable-infobars','disable-features','disable-component-update',
'disable-background-networking','disable-sync','disable-features','no-service-autorun',
'no-default-browser-check','disable-search-engine-choice-screen','disable-popup-blocking',
'hide-crash-restore-bubble','disable-promo','disable-infobars','no-pings',
'disable-client-side-phishing-detection','safebrowsing-disable-auto-update',
'metrics-recording-only','disable-breakpad','no-crash-upload','disable-domain-reliability',
'disable-component-extensions-with-background-pages','disable-background-mode',
'no-zygote','disable-gpu','disable-software-rasterizer','disable-dev-shm-usage',
'disable-features=','enable-features','disable-ipc-flooding-protection',
'disable-background-timer-throttling','disable-renderer-backgrounding',
'disable-backgrounding-occluded-windows','force-device-scale-factor','lang=',
'disable-translate','disable-features=OptimizationHints','no-pings','no-service-autorun',
'disable-session-crashed-bubble','restore-last-session','disable-session-crashed-bubble'];
console.log('\n=== SÜRTÜNME / KALDIRILACAK SWITCH STRINGLERİ (binary içinde) ===');
for(const s of friction){
  const f=findAll(s).filter(o=>o<0x33d1b78);
  console.log('  '+s.padEnd(48), f.length?f.map(x=>'0x'+x.toString(16)).join(' '):'YOK');
}
