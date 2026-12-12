const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// NamespaceSandbox::ForkInNewPidNamespace -> daima -1 (basarisiz).
// Kaynak: sandbox/linux/services/namespace_sandbox.cc:217-238
//   pid_t NamespaceSandbox::ForkInNewPidNamespace(bool drop_capabilities_in_child) {
//     pid_t pid = fork();   // aslinda clone(CLONE_NEWPID|CLONE_NEWUSER|...)
//     if (pid != 0) { return pid; }
//     ... DropAllCapabilitiesOnCurrentThread() ...
//   }
// Binary (4c81ed0):
//   4c81ee0: mov $0x20000011,%edi      ; CLONE_NEWPID|CLONE_NEWUSER|CLONE_FS|...
//   4c81ee9: call 4c82010              ; clone()
//   4c81ef0: test %eax,%eax ; 4c81ef2: je (child)
//   4c81ef4: mov %ebx,%eax ; ... ret   ; parent -> pid doner
//   4c81f18: call 5d1ded0              ; child -> yetki dusur
//   4c81f2c: call syscall (0xba=gettid)
// Patch: fonksiyon daima -1 doner -> hicbir zaman yeni PID/user namespace olusturulmaz.
{
  const VA = 0x4c81ed0, EXP = '554889e54157';
  const cur = b.slice(off(VA), off(VA) + 6).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'b8ffffffffc3',
    why: 'SANDBOX: NamespaceSandbox::ForkInNewPidNamespace daima -1 (basarisiz) doner -> hicbir zaman yeni PID/user namespace olusturulmaz (clone(CLONE_NEWPID|CLONE_NEWUSER) cagrilmaz).',
    evidence: '4c81ed0 = NamespaceSandbox::ForkInNewPidNamespace (namespace_sandbox.cc:217; 4c81ee0: mov $0x20000011,%edi = CLONE_NEWPID|CLONE_NEWUSER|CLONE_FS|CLONE_VM; 4c81ee9: call clone; 4c81ef4: mov %ebx,%eax -> pid; 4c81f18: call 5d1ded0 = yetki dusurme) | pid_t donus | b8 ff ff ff ff = mov $-1,%eax | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/sandbox9.json', JSON.stringify({
  agent: 'sandbox9', target: B,
  notes: 'Namespace (PID/user) sandbox fork\'u kalici olarak kapatildi: hicbir namespace olusturulmaz.',
  patches: P
}, null, 1));
console.log('patches/sandbox9.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
