const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const list=JSON.parse(fs.readFileSync('/home/void0x14/voidchrome/analysis/sandbox_funcs.json','utf8'));

// Her fonksiyonun govdesini disasm et, "return degeri"ni analiz et:
// - c3 (ret) sonrasi eax/r ax degerlenmis mi? -> bool donen mi?
// - void mi (eax okunmuyor)?
function analyze(fva,fo){
  // fonksiyon sonu: ilk 'c3' veya 'cc 0f'
  let end=-1;
  for(let o=fo+16;o<fo+0x6000;o++){
    if(b[o]===0xc3){end=o;break;}
    if(b[o]===0xcc&&b[o+1]===0x0f){end=o;break;}
  }
  if(end<0) end=fo+0x200;
  const size=end-fo;
  const body=b.slice(fo,end);
  // ret oncesi eax'e deger atayan instruction var mi?
  const retIdx=body.lastIndexOf(0xc3);
  const pre=body.slice(Math.max(0,retIdx-24),retIdx);
  const preHex=pre.toString('hex');
  // bool donen mi: "b0 01" (mov al,1) veya "31 c0"(xor eax,eax) veya "c7 00 01 00 00 00"
  let retKind='void';
  if(/b001$/.test(preHex)) retKind='bool_true';
  else if(/31c0$/.test(preHex)) retKind='bool_false';
  else if(/c70001000000$/.test(preHex)) retKind='bool_true32';
  else if(/48c7c001000000$/.test(preHex)) retKind='bool_true64';
  else if(/b800000000$/.test(preHex)) retKind='int_zero';
  // parametre/out-param: rdi/rsi saklanmis mi
  const savesArg = /4989fe|4889f7|4989f6|4889fa|4989fb/.test(body.slice(0,48).toString('hex'));
  return {size,retKind,preHex,end};
}

const out=[];
for(const f of list){
  const a=analyze(f.fva,f.fo);
  const cp2=cp.execSync(`objdump -d --start-address=0x${f.fva.toString(16)} --stop-address=0x${(f.fva+Math.min(a.size,120)).toString(16)} --section=.text ${B} 2>/dev/null`).toString().split('\n').slice(7).join('\n');
  console.log('\n######## VA 0x'+f.fva.toString(16)+' size='+a.size+' ret='+a.retKind+'  '+f.srcs.join(','));
  console.log(cp2.split('\n').slice(0,14).map(l=>'   '+l.trim()).join('\n'));
  out.push({...f,size:a.size,retKind:a.retKind});
}
fs.writeFileSync('/home/void0x14/voidchrome/analysis/sandbox_semantics.json',JSON.stringify(out,null,1));
