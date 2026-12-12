const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;
const F=JSON.parse(fs.readFileSync('/home/void0x14/voidchrome/analysis/sec_funcs.json','utf8'));
function funcEnd(fo){for(let o=fo+16;o<fo+0x8000;o++){if(b[o]===0xc3)return o+1;if(b[o]===0xcc&&b[o+1]===0x0f)return o;}return fo+0x200;}
const want=process.argv[2];
for(const g of Object.keys(F)){
  if(want && g!==want) continue;
  console.log('\n╔═══════════════════════════════ '+g);
  for(const fva of F[g]){
    const fo=fva-TEXT_VA+TEXT_OFF;
    const fe=funcEnd(fo);
    console.log('║ VA 0x'+fva.toString(16)+'  size '+(fe-fo)+'  off 0x'+fo.toString(16));
    const out=cp.execSync(`objdump -d --start-address=0x${fva.toString(16)} --stop-address=0x${(fva+Math.min(fe-fo,200)).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
    console.log(out.split('\n').slice(0,20).map(l=>'║  '+l.trim()).join('\n'));
  }
}
