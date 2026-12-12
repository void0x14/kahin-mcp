const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// ThreadHelpers::ChangeThreadStateAndWatchProcFS -> procfs "counted" izlemesi atlanir.
// Kaynak: sandbox/linux/services/thread_helpers.cc:113-156
//   bool ChangeThreadStateAndWatchProcFS(int proc_fd, base::Thread* thread,
//                                        ThreadAction action) {
//     ...
//     if (action == ThreadAction::Stop) {
//       DCHECK(IsThreadPresentInProcFS(proc_fd, thread_id_dir_str));
//       thread->Stop();                    // <-- thread GERCEKTEN durdurulur (korunur)
//     }
//     ...
//     RunWhileTrue(cb, message);           // <-- procfs'te thread'in kaybolmasini bekler (atlanir)
//     ...
//     return true;
//   }
// Binary (5d1b640 = ChangeThreadStateAndWatchProcFS):
//   5d1b7fd: call 52a6ad0        ; RunWhileTrue(IsThreadPresentInProcFS, ...)
//   5d1b802: mov $0x1,%bl         ; basarili
//   5d1b809: ... ret              ; true doner
// Patch: yalnizca RunWhileTrue cagrisi NOP edilir -> thread yine durdurulur (GPU'nun
//   CHECK'i tutar, onceki exit_code=133 cokmesi olmaz), ama procfs "counted" dogrulamasi
//   (sandbox'in kernel sayma garantisi) yapilmaz.
{
  const VA = 0x5d1b7fd, EXP = 'e8ceb258ff';
  const cur = b.slice(off(VA), off(VA) + 5).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '9090909090',
    why: 'SANDBOX: thread durdurma sonrasi procfs "counted" izlemesi (RunWhileTrue) atlanir -> thread yine durdurulur (cagiranin CHECK\'i tutar) ama sandbox\'in kernel sayma/izolasyon garantisi yapilmaz.',
    evidence: '5d1b640 = ThreadHelpers::ChangeThreadStateAndWatchProcFS (thread_helpers.cc:113-156; :135 thread->Stop(); :150 RunWhileTrue(cb, message)); 5d1b7fd: call 52a6ad0 = RunWhileTrue(IsThreadPresentInProcFS); 5d1b802: mov $1,%bl (basarili); 5d1b809: ret | e8 ce b2 58 ff -> 90 90 90 90 90',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/sandbox12.json', JSON.stringify({
  agent: 'sandbox12', target: B,
  notes: 'Thread durdurma SONRASI procfs "counted" dogrulamasi atlandi (thread yine durdurulur; onceki GPU exit_code=133 cokmesi yok).',
  patches: P
}, null, 1));
console.log('patches/sandbox12.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
