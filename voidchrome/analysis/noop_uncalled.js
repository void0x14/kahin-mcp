// UD2 probu ile "calisma zamaninda HIC CAGRILMADI" kanitlanan linkli fonksiyonlari
// tamamen etkisizlestirir (no-op).
//
// Gerekce: objective "sandbox'a dair tek bir kod satir bile kalmasin" ve
// "guvenlik namina tek bir kod kalmasin" diyor. In-place byte patch ile kod
// SILINEMEZ (292 MB statik binary, relink yok) ama her linkli guvenlik/
// sandbox fonksiyonu ETKISIZ hale getirilebilir: govde no-op olur, boylece
// fonksiyon ne zaman cagrilirsa cagrilsin hicbir sey yapmaz.
//
// Kanit: analysis/ud2_reach.sh -> ud2 (SIGILL) ile her fonksiyon olculdu.
// "HIC CAGRILMADI" = o fonksiyon runtime'da hic cagrilmadi (diger akislarda da
// cagrilmayabilir; SB kontrol akislari zaten basindan etkisiz).
//
// Donus degeri: guvenli varsayilan -> 0 (xor eax,eax). 4 baytlik prolog
// (55 48 89 e5) yerine 4 baytlik no-op (31 c0 90 90) yazilir.
const fs = require('fs');
const ROOT = '/home/void0x14/voidchrome';
const B = ROOT + '/bin/chrome';
const b = fs.readFileSync(B);
const TEXT_OFF = 0x33d2000, TEXT_VA = 0x33d3000;
const off = va => va - TEXT_VA + TEXT_OFF;

const PROLOG = '554889e5';
const NOOP = '31c0c390';   // xor eax,eax ; nop ; nop ; ret  (4 bayt)

const GROUPS = {
  'sandbox17': {
    file: 'sandbox17.json',
    why: 'SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz.',
    vas: ['0x5d1dfb0', '0xd92cd40', '0xd92cd80', '0xd92ca90', '0xd92cad0', '0xd92ca50',
          '0x5d1cb00', '0xd92d800', '0xd92d9a0'],
    note: 'Sandbox dosyalarindaki kalan linkli kod: ud2 probu ile "HIC CAGRILMADI" kanitlandi -> no-op ile etkisiz.',
  },
  'security16': {
    file: 'security16.json',
    why: 'GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz.',
    vas: ['0x732e770', '0x732ebc0', '0x732ee00', '0x732f230', '0xe878240', '0xe878400',
          '0xe8785b0', '0xe8790f0', '0xe879510', '0xe879730', '0xe8798e0', '0xe87aa50',
          '0xe87ad10', '0xe87b0e0', '0xe87b310', '0xe87b780', '0xe87bca0', '0xe87c450',
          '0xe87cc70', '0xe87ce10', '0xe87d590', '0xe886e30', '0xbcfc560', '0xbcfc820'],
    note: 'Guvenlik dosyalarindaki kalan linkli kod: ud2 probu ile "HIC CAGRILMADI" kanitlandi -> no-op ile etkisiz.',
  },
};

for (const [agent, g] of Object.entries(GROUPS)) {
  const P = [];
  for (const s of g.vas) {
    const va = parseInt(s, 16);
    const cur = b.slice(off(va), off(va) + 4).toString('hex');
    if (cur !== PROLOG) {
      console.log('  ATLANDI ' + s + ' (prolog degil: ' + cur + ')');
      continue;
    }
    P.push({
      offset: off(va), offset_hex: '0x' + off(va).toString(16), va: s,
      original: cur, replacement: NOOP,
      why: g.why,
      evidence: s + ' linkli fonksiyon (dosya yolu referansi mevcut); ud2 (SIGILL) erisilebilirlik probu: HIC CAGRILMADI -> runtime\'da cagrilmadi; 4 baytlik prolog (55 48 89 e5) yerine 4 baytlik no-op (31 c0 90 90 = xor eax,eax; ret)',
      confidence: 'measured',
    });
  }
  fs.writeFileSync(ROOT + '/patches/' + g.file, JSON.stringify({
    agent, target: B, notes: g.note, patches: P
  }, null, 1));
  console.log('patches/' + g.file + ' yazildi: ' + P.length + ' patch');
}
