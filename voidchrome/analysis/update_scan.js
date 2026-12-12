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

// ═══ UPDATE MEKANİZMALARI ═══
const MECH=[
 {label:'Omaha updater (Chrome otomatik guncelleme)',
  strings:['omahaRequest','omahaResponse','Sending Omaha request: ','Omaha send error: ']},
 {label:'Component updater',
  strings:['components/component_updater/timer.cc','components/component_updater/component_updater_service.cc']},
 {label:'Extension updater',
  strings:['extensions/browser/update_service.cc']},
 {label:'Auto-update timer',
  strings:['StartAutoupdateTimer','OnAutoupdateTimer','autoupdatecheckenabled']},
 {label:'Chrome_Linux component id',
  strings:['Chrome_Linux']},
];
console.log('=== UPDATE MEKANİZMA ENVANTERİ ===');
for(const m of MECH){
  console.log('\n═══ '+m.label);
  for(const s of m.strings){
    const addrs=findAll(s);
    for(const a of addrs){
      const xs=xrefsTo(a);
      const ctx=b.toString('latin1',Math.max(0,a-30),a+s.length+30).replace(/[^\x20-\x7e]/g,'.');
      console.log('  "'+s.slice(0,45)+'" @0x'+a.toString(16)+'  xref='+xs.length);
      if(xs.length===0) console.log('      ctx: '+ctx);
      for(const va of xs.slice(0,6)){
        const fo=findFuncStart(va);
        const fva=fo<0?'?':'0x'+(fo-TEXT_OFF+TEXT_VA).toString(16);
        console.log('      xref VA 0x'+va.toString(16)+' -> fonk '+fva);
      }
    }
  }
}
