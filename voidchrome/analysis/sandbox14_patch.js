const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// A) Credentials::MoveToNewUserNS (ikinci kopya) -> daima false.
//    Kaynak: sandbox/linux/services/credentials.cc:320-343
//      bool Credentials::MoveToNewUserNS() {
//        ... int ret = sys_unshare(CLONE_NEWUSER); ...
//        VLOG(1) << "Looks like unprivileged CLONE_NEWUSER may not be available ...";
//        ...
//      }
//    Bu kopya (0x52e3930) birinci kopyayi (0xd92cd00, sandbox5'te yamalandi) cagirir;
//    yine de dogrudan kapatilir.
{
  const VA = 0x52e3930, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('A beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'SANDBOX: Credentials::MoveToNewUserNS (2. kopya) daima false doner -> unshare(CLONE_NEWUSER) ve uid/gid map kurulumu hicbir kopyadan yapilmaz.',
    evidence: '52e3930 = Credentials::MoveToNewUserNS kopyasi (credentials.cc:320-343; :332 VLOG "Looks like unprivileged CLONE_NEWUSER may not be available"; 0x52e3a16: call d92cd00 = MoveToNewUserNS ana kopyasi, zaten false) | bool donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

// B) ThreadHelpers::RunWhileTrue -> hicbir sey yapma (procfs polling yapilmaz).
//    Kaynak: sandbox/linux/services/thread_helpers.cc:101-... (procfs bekleme dongusu)
//    Bu yalnizca "thread /proc'ta kaybolsun" izlemesinde kullanilir; izleme zaten
//    sandbox12'de atlandi -> burada da dongu hic calismaz.
{
  const VA = 0x52a6ad0, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('B beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'SANDBOX: procfs bekleme dongusu (RunWhileTrue) kalici olarak etkisiz -> sandbox\'in thread sayma/izolasyon izlemesi hic calismaz.',
    evidence: '52a6ad0 = ThreadHelpers::RunWhileTrue (thread_helpers.cc; 0x5d1b7fd: call 52a6ad0 = ChangeThreadStateAndWatchProcFS icindeki bekleme; 0x52a6ae7: xor %ebx,%ebx -> dongu) | void donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

// C) SetuidSandboxHost::SetupLaunchEnvironment/Options -> hicbir sey yapma.
//    Kaynak: sandbox/linux/suid/client/setuid_sandbox_host.cc:181-206
//    SUID helper icin ortam degiskenleri/launch secenekleri hazirlar; helper binary
//    kopyadan silindigi icin bu yol hic kullanilmaz -> kalici olarak etkisiz.
{
  const VA = 0xd935680, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('C beklendi ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: '31c0c390',
    why: 'SANDBOX: SUID helper icin launch ortami/parametreleri hazirlanmaz -> setuid sandbox yolu tamamen etkisiz.',
    evidence: 'd935680 = SetuidSandboxHost::SetupLaunchEnvironment/SetupLaunchOptions (setuid_sandbox_host.cc:181-206; 0xd93569b: movb $1,0x58(%rsi) = helper bayragi; 0xd93569f: lea 0x2dfb4f3 = "CHROME_DEVEL_SANDBOX" ortam degiskeni) | void donus | 31 c0 = xor %eax,%eax | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/sandbox14.json', JSON.stringify({
  agent: 'sandbox14', target: B,
  notes: 'Kalan sandbox kopyalari ve bekleme dongusu kapatildi (MoveToNewUserNS 2. kopya, RunWhileTrue, SUID launch ortami).',
  patches: P
}, null, 1));
console.log('patches/sandbox14.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
