// SANDBOX FAIL-OPEN: sandbox CHECK/PCHECK basarisizliginda tarayiciyi olduren
// crash cagrilarini NOP eder.
//
// Chromium'te `PCHECK(...)` / `CHECK(...)` basarisizliginda:
//   call 0x38e82f0   ; LogMessage(file, line) kurar
//   call 0xc495040   ; LogMessage::Fail() -> 0x4ee4e50 -> ImmediateCrash
// Ikinci cagri 5 baytlik `call` komutudur; 5x NOP ile degistirilirse CHECK
// "fail-open" olur: ihlal olsa bile tarayici OLMEZ, kod devam eder.
//
// Bu, sandbox'in "browser'i oldurerek engel koy" fail-closed davranisini kaldirir.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

// Gercekten canli olan cold reporter fragment'leri (zaten yamali olanların
// crash cagrilari erisilemez kod -> harcalanmayacak).
const TARGETS = [
  { frag: 0xd92ca50, line: 57, file: 'thread_helpers.cc', desc: 'PCHECK(ENOENT == errno) (IsThreadPresentInProcFS)' },
  { frag: 0xd92ca90, line: 29, file: 'proc_util.cc', desc: 'PCHECK(0 == closedir(d)) (DIRCloser)' },
  { frag: 0xd92cad0, line: 39, file: 'proc_util.cc', desc: 'PCHECK(directory_fd.is_valid()) (OpenDirectory)' },
  { frag: 0xd92cd00, line: 340, file: 'credentials.cc', desc: 'PCHECK(SetGidAndUidMaps(...)) (MoveToNewUserNS)' },
  { frag: 0xd92cd40, line: 365, file: 'credentials.cc', desc: 'PCHECK(DropAllCapabilitiesOnCurrentThread()) (ForkAndDropCapabilitiesInChild)' },
  { frag: 0xd92cd80, line: 131, file: 'credentials.cc', desc: 'PCHECK(error == EPERM || EUSERS || EINVAL || ENOSPC) (CheckCloneNewUserErrno)' },
];

const P = [];
for (const t of TARGETS) {
  const fo = off(t.frag);
  let callAt = -1;
  for (let i = fo; i < fo + 0x40; i++) {
    if (b[i] !== 0xe8) continue;
    const target = (i - TEXT_OFF + TEXT_VA) + 5 + b.readInt32LE(i + 1);
    if (target === 0xc495040) { callAt = i; break; }
  }
  if (callAt < 0) throw new Error('crash cagri bulunamadi @0x' + t.frag.toString(16));
  const orig = b.slice(callAt, callAt + 5).toString('hex');
  P.push({
    offset: callAt, offset_hex: '0x' + callAt.toString(16),
    va: '0x' + (callAt - TEXT_OFF + TEXT_VA).toString(16),
    original: orig, replacement: '9090909090',
    why: 'SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open).',
    evidence: t.file + ':' + t.line + ' cold reporter fragmenti VA 0x' + t.frag.toString(16) + ' -> ' + t.desc + '; call 0xc495040 (LogMessage::Fail -> ImmediateCrash) yerine 5x NOP; bayt sayisi degismiyor',
    confidence: 'measured',
  });
}

fs.writeFileSync(ROOT + '/patches/sandbox16.json', JSON.stringify({
  agent: 'sandbox16', target: B,
  notes: 'Sandbox fail-closed CHECK/PCHECK crash cagrilari NOP: sandbox ihlali artik tarayiciyi oldurmuyor.',
  patches: P
}, null, 1));
console.log('patches/sandbox16.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement + '  [' + p.evidence.slice(0, 80) + ']');
