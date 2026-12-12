const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// ThreadHelpers::IsSingleThreadedImpl -> daima true (tek is parcacigi).
// Kaynak: sandbox/linux/services/thread_helpers.cc:37-49
//   bool IsSingleThreadedImpl(int proc_fd) {
//     CHECK_LE(0, proc_fd);
//     struct stat task_stat;
//     int fstat_ret = fstatat(proc_fd, "self/task/", &task_stat, 0);
//     PCHECK(0 == fstat_ret);
//     CHECK_LE(3UL, task_stat.st_nlink);
//     return task_stat.st_nlink == 3;
//   }
// Bu, surecin "tek is parcacigi mi" kontroludur:
//   * sandbox_linux.cc:622  CHECK(IsSingleThreaded())      -> cokmez (dogru donus)
//   * sandbox_linux.cc:363  const bool has_threads = !IsSingleThreaded();
//       -> has_threads=false -> "InitializeSandbox() called with multiple threads" FATAL yolu atlanir
//   * sandbox_linux.cc:326  options.allow_threads_during_sandbox_init && !IsSingleThreaded()
//       -> kisitlama yok sayilir
//   * credentials.cc:228    CHECK(ThreadHelpers::IsSingleThreaded(proc_fd)) -> gecer
// Yani "her zaman tek is parcacigi" demek: hem cokme yolu kapatilir hem de
// is parcacigi kisiti ortadan kalkar. Bool donus (al) -> ABI guvenli.
{
  const VA = 0x5d1de20, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'b001c390',
    why: 'SANDBOX: surec "tek is parcacigi" kontrolu kaldirilir -> is parcacigi kisiti hic uygulanmaz; "InitializeSandbox() called with multiple threads" cokme yolu da tetiklenemez.',
    evidence: '5d1de20 = ThreadHelpers::IsSingleThreadedImpl (thread_helpers.cc:37-49; :40 fstatat(proc_fd,"self/task/"); :44 CHECK_LE(3UL, st_nlink); :48 return st_nlink == 3); kullanicilar: 0x5d1de10 (IsMultiThreaded), 0xd92d910, 0x5d1e3a0; kaynak kullanimlari: sandbox_linux.cc:622 CHECK(IsSingleThreaded()), :363 has_threads = !IsSingleThreaded(), :326 allow_threads && !IsSingleThreaded(), credentials.cc:228 CHECK(IsSingleThreaded(proc_fd)); ud2 probu: CAGRILDI (canli yoldan cagriliyor) | bool donus | b0 01 = mov $1,%al | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/sandbox15.json', JSON.stringify({
  agent: 'sandbox15', target: B,
  notes: 'Surec tek-is-parcacigi kontrolu kaldirildi (is parcacigi kisiti yok).',
  patches: P
}, null, 1));
console.log('patches/sandbox15.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
