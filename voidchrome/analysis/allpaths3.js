const fs=require('fs');
const b=fs.readFileSync('/home/void0x14/voidchrome/bin/chrome');
const needle=Buffer.from('.cc','latin1');
const set=new Set(); let i=0;
while(true){ i=b.indexOf(needle,i); if(i<0)break;
  let s=i; while(s>0&&b[s-1]!==0)s--;
  let e=b.indexOf(0,i); if(e<0)e=b.length;
  const str=b.toString('latin1',s,e);
  if(/^[A-Za-z0-9_./+-]{4,120}$/.test(str)&&str.includes('/')) set.add(str);
  i+=3;}
fs.writeFileSync('/tmp/opencode/allpaths_full.txt',[...set].sort().join('\n'));
console.log('yazildi:',set.size);
