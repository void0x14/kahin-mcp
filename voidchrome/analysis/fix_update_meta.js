const fs = require('fs');
const p = '/home/void0x14/voidchrome/patches/update.json';
const d = JSON.parse(fs.readFileSync(p, 'utf8'));
const FIX = {
  '0x73c74f0': {
    why: 'GUNCELLEME: BrowserProcessImpl::StartAutoupdateTimer bosaltilir -> otomatik guncelleme zamanlayicisi HIC BASLATILMAZ (browser_process_impl.cc:1440).',
    evidence: '73c74f0 = BrowserProcessImpl::StartAutoupdateTimer (browser_process_impl.cc:1440 autoupdate_timer_.Start(FROM_HERE, base::Hours(kUpdateCheckIntervalHours), this, &BrowserProcessImpl::OnAutoupdateTimer)) | void donus | c3 = ret',
  },
  '0x744eb50': {
    why: 'GUNCELLEME: RequestSender::SendInternal bosaltilir -> Omaha ("service/update2") guncelleme istegi HIC GONDERILMEZ (components/update_client/request_sender.cc:252).',
    evidence: '744eb50 = RequestSender::SendInternal (request_sender.cc:252 VLOG(2) << "Sending Omaha request: "; ardindan network::SimpleURLLoader::Create + Start) | void donus | c3 = ret',
  },
  '0xdf595c0': {
    why: 'GUNCELLEME: RequestSender::HandleSendError bosaltilir -> Omaha hata/raporlama akisi calismaz (components/update_client/request_sender.cc:367).',
    evidence: 'df595c0 = RequestSender::HandleSendError (request_sender.cc:367 VLOG(2) << __func__) | void donus | c3 = ret',
  },
  '0xa7b3cc0': {
    why: 'GUNCELLEME: BrowserProcessImpl::OnAutoupdateTimer bosaltilir -> zamanlayici tetiklense bile guncelleme yapilmaz (browser_process_impl.cc:1992).',
    evidence: 'a7b3cc0 = BrowserProcessImpl::OnAutoupdateTimer (browser_process_impl.cc:1992) | void donus | c3 = ret',
  },
};
let n = 0;
for (const q of d.patches) {
  const f = FIX[q.va];
  if (!f) continue;
  q.why = f.why; q.evidence = f.evidence; n++;
}
fs.writeFileSync(p, JSON.stringify(d, null, 1));
console.log('update.json metadata duzeltildi:', n, 'patch');
