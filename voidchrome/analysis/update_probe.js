// Otomatik guncelleme mekanizmalarinin CALISMA ZAMANI kaniti.
// Net-log (--log-net-log) ile 60 saniye boyunca yapilan TUM ag istekleri kaydedilir;
// guncelleme/Omaha uclari icin istek var mi diye bakilir.
// Not: --log-net-log sadece OLCEM icin kullanilir; kontrol kanali bayraksiz kalir.
const fs = require('fs');
const { spawn } = require('child_process');

const ROOT = '/home/void0x14/voidchrome';
const T = '/tmp/opencode/updprobe';
const NETLOG = T + '/netlog.json';

function kill_voidchrome() {
  for (const p of fs.readdirSync('/proc').filter(x => /^\d+$/.test(x))) {
    let exe = '';
    try { exe = fs.readlinkSync(`/proc/${p}/exe`); } catch {}
    if (exe.includes('/voidchrome/')) { try { process.kill(+p, 'SIGKILL'); } catch {} }
  }
}

async function main() {
  kill_voidchrome();
  await new Promise(r => setTimeout(r, 2500));
  fs.rmSync(T, { recursive: true, force: true });
  fs.mkdirSync(T + '/.config', { recursive: true });


  // YAMALI CHROME kendi X ekraninda (:99) calisir -> :0'a pencere acmaz


  require('child_process').execSync('bash ' + require('path').join(__dirname,'xvfb_up.sh') + '', {stdio:'ignore'});

  const chrome = spawn(ROOT + '/testbuild/chrome', [
    '--user-data-dir=' + T + '/ud',
    '--no-first-run',
    '--log-net-log=' + NETLOG,
    '--net-log-capture-mode=IncludeSensitive',
  ], { env: { ...process.env, DISPLAY: ':99', HOME: T }, stdio: 'ignore' });
  const kill = () => { try { chrome.kill('SIGKILL'); } catch {} };
  process.on('exit', kill);

  // 70 saniye bekle: autoupdate timer + Omaha denemeleri bu sure icinde olur
  console.log('Chrome acildi, 70 saniye ag trafigi izleniyor...');
  await new Promise(r => setTimeout(r, 70000));
  kill();
  await new Promise(r => setTimeout(r, 1500));

  if (!fs.existsSync(NETLOG)) { console.log('HATA: netlog olusmadi'); return 1; }
  const raw = fs.readFileSync(NETLOG, 'utf8');
  console.log(`netlog boyutu: ${(raw.length / 1048576).toFixed(2)} MB`);

  // Guncelleme ile ilgili URL'ler
  const MARKS = [
    'update.googleapis.com',
    'clients2.google.com',
    'tools.google.com',
    'edgedl.me.gvt1.com',
    'omaha',
    ' OmahaClient',
    'Autoupdate',
    'update_check',
    'appupdate',
    'dl.google.com',
  ];
  console.log('\n=== GUNCELLEME UC ADRESLERI (netlog icinde) ===');
  let found = 0;
  for (const m of MARKS) {
    let n = 0, i = 0;
    const q = Buffer.from(m, 'latin1');
    while ((i = raw.indexOf(q, i)) >= 0) { n++; i++; }
    console.log(`  ${m.padEnd(24)} adet: ${n}`);
    if (n) found++;
  }

  // Netlog'daki tum http(s) URL'leri (host'lar)
  console.log('\n=== NETLOG ICINDEKI TUM HOSTLAR ===');
  const hosts = new Map();
  const re = /"host"\s*:\s*"([^"]+)"/g;
  let mm;
  while ((mm = re.exec(raw)) !== null) {
    hosts.set(mm[1], (hosts.get(mm[1]) || 0) + 1);
  }
  const sorted = [...hosts.entries()].sort((a, b) => b[1] - a[1]);
  for (const [h, n] of sorted.slice(0, 25)) console.log(`  ${String(n).padStart(4)}  ${h}`);
  console.log(`  toplam farkli host: ${hosts.size}`);

  console.log('\n=== SONUC ===');
  const updHosts = [...hosts.keys()].filter(h => /update|omaha|googleapis|appupdate/i.test(h));
  if (updHosts.length === 0) {
    console.log('  GUNCELLEME UCUNA HICBIR ISTEK YOK -> guncelleme mekanizmasi calismiyor ✓');
  } else {
    console.log('  GUNCELLEME UCUNA ISTEK VAR: ' + updHosts.join(', '));
  }
  return 0;
}
main().then(c => process.exit(c)).catch(e => { console.error('PROBE HATASI:', e.message); process.exit(1); });
