const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];
function addNoop(va, why, evidence, repl = '31c0c390') {
  const cur = b.slice(off(va), off(va) + 4).toString('hex');
  if (cur !== '554889e5') throw new Error('prolog bekleniyordu @0x' + va.toString(16) + ' bulundu ' + cur);
  P.push({
    offset: off(va), offset_hex: '0x' + off(va).toString(16), va: '0x' + va.toString(16),
    original: cur, replacement: repl,
    why, evidence, confidence: 'measured'
  });
}

// A) ProcUtil::HasOpenDirectory -> daima false ("acik dizin yok")
//    Kaynak: sandbox/linux/services/proc_util.cc:75-123
//      bool ProcUtil::HasOpenDirectory(int proc_fd) { ... PCHECK ... return true/false; }
//    Bu, sandbox'in "acik dizin" kisitini tetikleyen kontrol.
//    false donmek = kisit UYGULANMAZ (sandbox yari engelsiz).
addNoop(0x52e6a20,
  'SANDBOX: "acik dizin" kontrolu daima false -> sandbox yari dizin kisitini hic uygulamaz.',
  '52e6a20 = ProcUtil::HasOpenDirectory (proc_util.cc:75-123; :78 openat(proc_fd,"self/fd/"); :115 PCHECK(stat_res==0); :116-118 S_ISDIR -> return true); ud2 probu: CAGRILDI; bool donus | 31 c0 = xor %eax,%eax (false) | c3 = ret');

// B) SandboxLinux::StopThreadAndEnsureNotCounted -> hicbir sey yapma
//    Kaynak: sandbox/policy/linux/sandbox_linux.cc:613-619
//      void SandboxLinux::StopThreadAndEnsureNotCounted(base::Thread* thread) const {
//        base::ScopedFD proc_fd(OpenProc(proc_fd_));
//        PCHECK(proc_fd.is_valid());
//        CHECK(ThreadHelpers::StopThreadAndWatchProcFS(proc_fd.get(), thread));
//      }
//    Bu, thread'i sayim disinda birakir (sandbox'in "tek is parcacigi" varsayimi).
//    Is parcacigi sayim kisiti tamamen kalkar.
addNoop(0x5d1b530,
  'SANDBOX: is parcacigini sayim disinda birakma (thread durdurma) tamamen kalkar -> is parcacigi kisiti hic uygulanmaz.',
  '5d1b530 = SandboxLinux::StopThreadAndEnsureNotCounted (sandbox_linux.cc:613-619; :615 OpenProc(proc_fd_); :616 PCHECK(proc_fd.is_valid()); :617 CHECK(ThreadHelpers::StopThreadAndWatchProcFS(...))); ud2 probu: CAGRILDI; void donus | 31 c0 = xor %eax,%eax | c3 = ret');

// C) SandboxLinux ctor -> hicbir sey yapma
//    Kaynak: sandbox/policy/linux/sandbox_linux.cc:158-177
//      SandboxLinux::SandboxLinux() : proc_fd_(-1), seccomp_bpf_started_(false), ...,
//          setuid_sandbox_client_(SetuidSandboxClient::Create()), broker_process_(nullptr) {
//        if (!setuid_sandbox_client_) LOG(FATAL) << "Failed to instantiate the setuid sandbox client.";
//      }
//    Ctor no-op -> setuid sandbox client HICC OLUSMAZ; sandbox hicbir yerde kurulmaz.
addNoop(0x5d1fc90,
  'SANDBOX: SandboxLinux tekil nesnesi hic kurulmuyor -> setuid sandbox client, proc fd ve tum sandbox durumu olusmuyor; sandbox hicbir yerde baslatilmiyor.',
  '5d1fc90 = SandboxLinux::SandboxLinux (sandbox_linux.cc:158-177; :167 setuid_sandbox_client_(SetuidSandboxClient::Create()); :169-170 if (!setuid_sandbox_client_) LOG(FATAL) "Failed to instantiate the setuid sandbox client."); ud2 probu: CAGRILDI; void donus | 31 c0 = xor %eax,%eax | c3 = ret');

fs.writeFileSync(ROOT + '/patches/sandbox18.json', JSON.stringify({
  agent: 'sandbox18', target: B,
  notes: 'Kalan 3 calisma zamaninda cagrilan sandbox fonksiyonu da no-op: sandbox hicbir yerde etkin degil.',
  patches: P
}, null, 1));
console.log('patches/sandbox18.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
