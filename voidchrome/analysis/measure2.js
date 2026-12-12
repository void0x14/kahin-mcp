const fs=require('fs');
const b=fs.readFileSync('/home/void0x14/voidchrome/bin/chrome');
for(const o of [0x1d9afbf,0x2e9cee3]){
  console.log('=== off 0x'+o.toString(16)+' ===');
  // 6 bayt once ve 6 bayt sonra
  console.log('  once :', b.slice(o-6,o).toString('hex').match(/../g).join(' '), JSON.stringify(b.toString('latin1',o-6,o)));
  console.log('  burada:', b.slice(o,o+6).toString('hex').match(/../g).join(' '));
  console.log('  sonra:', b.slice(o+6,o+12).toString('hex').match(/../g).join(' '), JSON.stringify(b.toString('latin1',o+6,o+12)));
  // tam string: geriye tara, ileriye tara
  let st=o; while(st>0 && b[st-1]>=0x20 && b[st-1]<0x7f) st--;
  let en=o; while(en<b.length && b[en]>=0x20 && b[en]<0x7f) en++;
  const full=b.toString('latin1',st,en);
  console.log('  TAM STRING: "'+full+'"  st=0x'+st.toString(16)+' len='+full.length);
  console.log('  -> aranan "Google Chrome" st ile en arasinda mi:', full.includes('Google Chrome'));
  console.log();
}
