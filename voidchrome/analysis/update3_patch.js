const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const P = [];

// UpdateClientImpl::RunTask -> hicbir guncelleme görevi CALISMAZ.
// Kaynak: components/update_client/update_client.cc:155-162
//   void UpdateClientImpl::RunTask(scoped_refptr<Task> task) {
//     DCHECK_CALLED_ON_VALID_SEQUENCE(sequence_checker_);
//     VLOG(2) << __func__;
//     base::SequencedTaskRunner::GetCurrentDefault()->PostTask(
//         FROM_HERE, base::BindOnce(&UpdateClientImpl::StartTask, this, task));
//     tasks_.insert(task); }
// RunTask, hem "Update" (bilesen/eklenti guncelleme) hem "CheckForUpdate"
// hem de ping görevlerinin TEK çalıştırma hunisidir:
//   UpdateClientImpl::Update (127)      -> RunOrEnqueueTask -> RunTask
//   UpdateClientImpl::CheckForUpdate(141)-> RunOrEnqueueTask -> RunTask
// RunTask bosaltilinca hicbir Omaha ("service/update2") istegi gonderilmez.
{
  const VA = 0x752fb30, EXP = '554889e5';
  const cur = b.slice(off(VA), off(VA) + 4).toString('hex');
  if (cur !== EXP) throw new Error('beklenen ' + EXP + ' bulundu ' + cur);
  P.push({
    offset: off(VA), offset_hex: '0x' + off(VA).toString(16), va: '0x' + VA.toString(16),
    original: cur, replacement: 'c3909090',
    why: 'GUNCELLEME: UpdateClientImpl::RunTask bosaltilir -> bilesen/eklenti guncelleme, guncelleme kontrolu ve ping gorevleri HIC CALISMAZ; Omaha ("service/update2") istegi gonderilmez.',
    evidence: '752fb30 = UpdateClientImpl::RunTask (update_client.cc:157 VLOG(2) << __func__; dosya string ref 0x1e92b46) | Update:127 ve CheckForUpdate:141 -> RunOrEnqueueTask:180 -> RunTask:155 | void donus | c3 = ret',
    confidence: 'measured'
  });
}

fs.writeFileSync(ROOT + '/patches/update3.json', JSON.stringify({
  agent: 'update3', target: B,
  notes: 'Omaha guncelleme hattinin tek calistirma hunisi kapatildi: hicbir guncelleme/ping gorevi baslamaz.',
  patches: P
}, null, 1));
console.log('patches/update3.json yazildi:', P.length, 'patch');
for (const p of P) console.log('  ' + p.va + '  ' + p.original + ' -> ' + p.replacement);
