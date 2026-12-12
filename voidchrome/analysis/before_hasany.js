const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000, TEXT_LEN=0xe38dcc0;
const FILE=0x1e9a71c;

function isFuncStart(off){
  const w=b.slice(off,off+10);
  if(w[0]===0xf3&&w[1]===0x0f&&w[2]===0x1e&&w[3]===0xfa) return true;
  if(w[0]===0x55&&w[1]===0x48&&w[2]===0x89&&w[3]===0xe5) return true;
  if(w[0]===0x41&&[0x54,0x55,0x56,0x57].includes(w[1])) return true;
  if(w[0]===0x40&&[0x53,0x54,0x55,0x56,0x57].includes(w[1])) return true;
  return false;
}
// 0xd92cc80 (HasAnyCapability) oncesindeki tum fonksiyon baslangiclarini listele
const base=0xd92cc80-TEXT_VA+TEXT_OFF;
const starts=[];
for(let off=base-0x4000;off<base;off++){
  if(!isFuncStart(off)) continue;
  const p=b[off-1];
  if(p!==0xcc&&p!==0x0f&&p!==0x90&&p!==0xc3&&p!==undefined) continue;
  starts.push(off);
}
console.log('0xd92cc80 oncesi fonksiyon baslangiclari (son 6):');
for(const s of starts.slice(-6)){
  const va=s-TEXT_OFF+TEXT_VA;
  // satir numarasi ara: file-string lea sonrasi mov $imm,%edx
  const win=b.slice(s,s+0x120);
  let line=null;
  for(let i=0;i<0x120-6;i++){
    if(win[i]===0x48&&win[i+1]===0x8d){
      const disp=b.readInt32LE(s+i+3);
      const target=(s-TEXT_OFF+TEXT_VA)+i+7+disp;
      if(target===FILE){
        // sonraki 20 bayt icinde mov $imm,%edx
        for(let j=i;j<i+40&&j<0x120-5;j++){
          if(win[j]===0xba){ const im=b.readInt32LE(s+j+1); if(im>0&&im<900){ line=im; break; } }
        }
        break;
      }
    }
  }
  const out=cp.execSync(`objdump -d --start-address=0x${va.toString(16)} --stop-address=0x${(va+0x30).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log(`\n  VA 0x${va.toString(16)}  line=${line}`);
  console.log(out.split('\n').slice(0,9).map(l=>'     '+l.trim()).join('\n'));
}
