const fs=require('fs');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
// LOAD3: off 0x117656c0 -> va 0x117676c0 (delta 0x1000)
const VT_VA=0x118f3738;
const off=va=>va-0x1000;
console.log('vtable VA 0x'+VT_VA.toString(16)+' fileoff 0x'+off(VT_VA).toString(16));
const slot=0x30;
const ptr=b.readBigUInt64LE(off(VT_VA)+slot);
console.log(`vtable[0x${slot.toString(16)}] -> VA 0x${ptr.toString(16)}`);
// vtable'in tum slotlarini yaz (hangi slot ne)
for(let i=0;i<0x60;i+=8){
  const p=b.readBigUInt64LE(off(VT_VA)+i);
  console.log(`   slot 0x${i.toString(16).padStart(2,'0')} -> 0x${p.toString(16)}`);
}
