const fs=require('fs');
const path=require('path');
const cp=require('child_process');
const ROOT='/home/void0x14/voidchrome';
const LOCDIR=ROOT+'/chrome-tree/locales';
const OLD='Google Chrome';
const NEW="Void0x14 OS X";  // 13 karakter = eskisiyle ayni uzunluk -> offset tablosu degismez

// Pak v5 layout (Chromium data_pack.cc):
//  uint32 version=5
//  uint32 encoding
//  uint16 resource_count
//  uint16 alias_count
//  Entry[rc+1]: uint16 resource_id, uint32 file_offset   (6 bayt)
//  Alias[ac]:  uint16 resource_id, uint16 entry_index    (4 bayt)
//  data...
function parsePak(buf){
  if(buf.length<12) return null;
  const version=buf.readUInt32LE(0);
  if(version!==5) return null;
  const rc=buf.readUInt16LE(8), ac=buf.readUInt16LE(10);
  const entryBase=12, aliasBase=entryBase+(rc+1)*6;
  const dataStart=aliasBase+ac*4;
  if(dataStart>buf.length) return null;
  const entries=[];
  for(let i=0;i<=rc;i++){
    const o=entryBase+i*6;
    entries.push({id:buf.readUInt16LE(o), off:buf.readUInt32LE(o+2)});
  }
  // butunluk kontrolu: offset'ler monotonik ve sonda data
  for(let i=0;i<rc;i++) if(entries[i].off>entries[i+1].off) return null;
  if(entries[rc].off>buf.length) return null;
  return {rc,ac,entries,aliasBase,dataStart};
}

let changed=0, total=0, events=0, files=0, failed=[];
const filesList=fs.readdirSync(LOCDIR).filter(f=>f.endsWith('.pak'));
for(const f of filesList){
  const p=path.join(LOCDIR,f);
  const buf=fs.readFileSync(p);
  const pak=parsePak(buf);
  if(!pak){ failed.push(f+': parse'); continue; }
  total++;
  const out=Buffer.from(buf);
  let fileEvents=0;
  for(let i=0;i<pak.rc;i++){
    const s=pak.entries[i].off, e=pak.entries[i+1].off;
    if(e<=s||e>buf.length) continue;
    // kaynak parcasinda OLD string ara
    let pos=-1, count=0;
    const chunk=buf.subarray(s,e);
    while((pos=chunk.indexOf(OLD,pos+1))>=0){
      const abs=s+pos;
      if(abs+OLD.length<=buf.length){
        Buffer.from(NEW,'latin1').copy(out,abs);
        count++;
      }
    }
    fileEvents+=count;
  }
  if(fileEvents>0){
    fs.writeFileSync(p,out);
    changed++; events+=fileEvents; files++;
    console.log('  '+f.padEnd(28)+' '+fileEvents+' olay');
  }
}
console.log('\n=== LOCALE REBRAND SONUCU ===');
console.log('  toplam pak dosyasi :',total);
console.log('  degistirilen dosya :',files);
console.log('  toplam olay        :',events);
if(failed.length) console.log('  parse edilemeyen    :',failed.length,failed.slice(0,5));
