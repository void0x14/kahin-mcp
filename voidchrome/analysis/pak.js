// DataPack v5 parser/writer (Chromium DataPack::LoadFromBuffer format)
const fs=require('fs');
function parse(b){
  const version=b.readUInt32LE(0), encoding=b.readUInt32LE(4), rc=b.readUInt16LE(8), ac=b.readUInt16LE(10);
  const eBase=12, aBase=12+(rc+1)*6;
  const entries=[];
  for(let i=0;i<=rc;i++) entries.push({id:b.readUInt16LE(eBase+i*6), off:b.readUInt32LE(eBase+i*6+2)});
  const aliases=[];
  for(let i=0;i<ac;i++) aliases.push({id:b.readUInt16LE(aBase+i*4), idx:b.readUInt16LE(aBase+i*4+2)});
  return {version,encoding,rc,ac,eBase,aBase,entries,aliases};
}
function resourcesOf(b,p){
  const out=[];
  for(let i=0;i<p.rc;i++) out.push(b.slice(p.entries[i].off, p.entries[i+1].off));
  return out;
}
function gapsOf(b,p){
  const g=[];
  for(let i=0;i<p.rc;i++) g.push(p.entries[i+1].off-p.entries[i].off-(p.entries[i+1].off-p.entries[i].off)); // placeholder
  return g;
}
function build(p,res){
  // res: array of Buffer, length p.rc ; entries offsets recomputed
  const dataStart=p.entries[0].off;
  const head=Buffer.alloc(dataStart);
  head.writeUInt32LE(p.version,0); head.writeUInt32LE(p.encoding,4);
  head.writeUInt16LE(p.rc,8); head.writeUInt16LE(p.ac,10);
  p.entries.forEach((e,i)=>{ if(i<p.rc) head.writeUInt16LE(e.id,p.eBase+i*6); });
  let cursor=dataStart;
  res.forEach((r,i)=>{ head.writeUInt32LE(cursor,p.eBase+i*6+2); cursor+=r.length; });
  head.writeUInt32LE(cursor,p.eBase+p.rc*6+2);
  p.aliases.forEach((a,i)=>{ head.writeUInt16LE(a.id,p.aBase+i*4); head.writeUInt16LE(a.idx,p.aBase+i*4+2); });
  return Buffer.concat([head,...res]);
}
module.exports={parse,resourcesOf,build};
