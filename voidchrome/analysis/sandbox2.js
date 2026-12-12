const fs=require('fs');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

// "no-sandbox" LEA -> sonraki 5-13 bayt icinde 'call' (e8) bul.
// call'i 'mov $1,%al; nop;nop;nop' (5B) ile degistir -> HasSwitch yerine TRUE.
// Boylece --no-sandbox bayragi YOKKEN de hep "sandbox yok" moduna girer.

const STR=0x2dfad1b;   // "no-sandbox"
function findAll(s){const o=[];let i=0;const n=Buffer.from(s,'latin1');while(true){i=b.indexOf(n,i);if(i<0)break;o.push(i);i++;}return o;}
function xrefsTo(a){
  const hits=[];
  for(let off=TEXT_OFF;off<TEXT_OFF+0xe38dcc0-10;off++){
    let p=off; if(b[p]>=0x40&&b[p]<=0x4f)p++;
    const op=b[p],m=b[p+1];
    if(m===undefined||(m&0xc7)!==0x05)continue;
    const ok=(op>=0x00&&op<=0x3b)||op===0x63||(op>=0x84&&op<=0x8f)||op===0xc6||op===0xc7||op===0xd1||op===0xd3||op===0xf6||op===0xf7||op===0xfe||op===0xff;
    if(!ok)continue;
    const len=(p+2+4)-off, instrVA=off-TEXT_OFF+TEXT_VA;
    if(instrVA+len+b.readInt32LE(p+2)===a) hits.push(instrVA);
  }
  return hits;
}

const sites=new Set();
for(const a of findAll('no-sandbox')) if(a<0x33d1b78) for(const v of xrefsTo(a)) sites.add(v);

const P=[];
const seenCall=new Set();
console.log('=== no-sandbox call site patchleri ===');
for(const va of [...sites].sort((x,y)=>x-y)){
  const o=va-TEXT_VA+TEXT_OFF;
  // LEA 7 bayt: 48 8d 35 xx xx xx xx  (veya 8d 35 = 6 bayt)
  const leaLen = (b[o]===0x48)?7:6;
  // call'i ara: leaLen + [1-3 bayt mov] sonra e8
  let callOff=-1;
  for(let k=o+leaLen;k<o+leaLen+8;k++){
    if(b[k]===0xe8){ callOff=k; break; }
    if(b[k]===0xba) { k+=4; continue; }        // mov edx,imm32 (5 bayt)
    if(b[k]===0xbe) { k+=4; continue; }        // mov esi,imm32
    if(b[k]===0xbf) { k+=4; continue; }        // mov edi,imm32
    if(b[k]===0xb9) { k+=4; continue; }        // mov ecx,imm32
    if(b[k]===0x4c||b[k]===0x48||b[k]===0x49){ // mov r*,r*
      if(b[k+1]===0x89||b[k+1]===0x8b){ k+=2; continue; }
    }
  }
  if(callOff<0){ console.log('  VA 0x'+va.toString(16)+' -> call bulunamadi'); continue; }
  const callKey=callOff;
  if(seenCall.has(callKey)) continue;
  seenCall.add(callKey);
  // call 5 bayt: e8 xx xx xx xx -> b0 01 90 90 90
  const orig=b.slice(callOff,callOff+5).toString('hex');
  const repl=Buffer.from([0xb0,0x01,0x90,0x90,0x90]).toString('hex');
  P.push({off:callOff, orig, repl, va:'0x'+(callOff+0x1000).toString(16),
    why:'no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz.'});
  console.log('  VA 0x'+va.toString(16)+'  call@0x'+(callOff-TEXT_VA+TEXT_OFF).toString(16)+'  '+orig+' -> '+repl);
}
console.log('\ntoplam: '+P.length+' patch');

fs.writeFileSync(ROOT+'/patches/sandbox2.json',JSON.stringify({
  agent:'sandbox2',target:B,
  patches:P.map(p=>({offset:p.off,offset_hex:'0x'+p.off.toString(16),original:p.orig,replacement:p.repl,
    va:p.va,why:p.why,evidence:'no-sandbox LEA xref + call analizi ile belirlendi',confidence:'measured'}))
},null,1));
console.log('patches/sandbox2.json yazildi');
