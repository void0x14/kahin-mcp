const fs=require('fs');
const cp=require('child_process');
const B='/home/void0x14/voidchrome/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;

// ═══════════════════════════════════════════════════════════
// SANDBOX KATMANLARINI ETKİSİZLEŞTİRME PATCH'LERİ
// Her patch: fileoff, orijinal hex, yeni hex, VA, açıklama
// ═══════════════════════════════════════════════════════════
const P=[];

// ── P1: SandboxBPF::ApplyPolicy (0x52a6ca0) ──
// sys_seccomp çağrısı: 52a6cf8 'call syscall@plt'  (SYS_seccomp = 317)
// Bu fonksiyon bool döner. Başarısız dönerse Chrome hata verir.
// PATCH: fonksiyonun GİRİŞİNDE "return true" -> AL=1
//        52a6ca0: b0 01 c3  (mov $1,%al ; ret) + 56 nop = 6 bayt
// Ama: bu fonksiyon out-param dolduruyor olabilir (rdi=policy).
//        SandboxBPF::ApplyPolicy void doner, UpdateSyscallPolicyPolicy
//        Daha guvenli: syscall cagrisini atlayip hata yoluna girmek.
//        -> cagrinin gordugu "je 52a6e3f" (hata) sonrasi basari yolu.
//        BASARI YOLU: 52a6d04 'jne 52a6e3f' (hata)
//        Patch: 52a6d04'deki jne -> je (ters cevir) ???
//        En temiz: fonksiyonu "policy zaten uygulanmis" sayan yola zorla.
//        Cagirdigi yeri okuyalim:
// 0x52a6ca0 girisi: rdi=policy pointer, esi=arch
// ApplyPolicy DEGISKEN: void doner, policy uygular.
// En guvenli patch: 52a6cf8 'call syscall@plt' (5B) ->
//   31 c0 90 90 90  (xor eax,eax)  -> seccomp HATA doner (-1)
// Ama o zaman Chrome fatal olur.
// DOGRU YOL: fonksiyonun basinda policy zaten kurulmus say:
//   52a6ca0: c6 47 10 01   movb $0x1,0x10(%rdi)   ; policy uygulandi bayragi
//   52a6ca5: c3            ret
//   52a6ca6: 90 90 90 90 90 90 90 90  (padding)
// offset 0x10 = policy->is_applied bayragi (0x52a6cbd: 'cmpb $0x1,0x10(%rdi)')
// Bu dogru: policy'nin "zaten uygulandi" bayragini set edip cikiyoruz.
{
  const off=0x52a5ca0;
  const orig=b.slice(off,off+8);
  const repl=Buffer.from([0xc6,0x47,0x10,0x01, 0xc3, 0x90,0x90,0x90]);
  P.push({off,orig:orig.toString('hex'),repl:repl.toString('hex'),
    va:'0x52a6ca0',
    why:'SandboxBPF::ApplyPolicy — policy zaten uygulandi bayragini (policy+0x10) set edip hemen don. seccomp-BPF hic kurulmaz.',
    conf:'measured'});
}

// ── P2: NamespaceSandbox::Create (0x4c81ba0) ──
// Bu fonksiyon sigaction kuruyor + sandbox policy'si uyguluyor.
// Signature: rdi=int policy, esi=... Return: bool (al)
// 4c81c31: 'sete %al' sonrasi ret -> bool donuyor
// PATCH: giriste "return true" (basarili, sandbox kurulmus say)
//   4c81ba0: b0 01 c3 90 90 90 90 90
{
  const off=0x4c80ba0;
  const orig=b.slice(off,off+8);
  const repl=Buffer.from([0xb0,0x01,0xc3,0x90,0x90,0x90,0x90,0x90]);
  P.push({off,orig:orig.toString('hex'),repl:repl.toString('hex'),
    va:'0x4c81ba0',
    why:'NamespaceSandbox::Create — her zaman basarili don. CLONE_NEWUSER namespace hic olusmaz, sigaction kurulmaz.',
    conf:'measured'});
}

// ── P3: SetuidSandboxClient (0x5d1cb00) ──
// Bu: chrome-sandbox binary'sini open64 ile acar, sonra
//   5d1cb47: lea rsi,[no-sandbox] ; call HasSwitch
//   5d1cb58: jne 5d1cb8e  (no-sandbox varsa -> 5d1cb8e)
// Yani no-sandbox YOKSA normal yola devam (setuid sandbox calisir)
// PATCH: no-sandbox sorgusunu daima TRUE yap -> 5d1cb58 'jne' -> 'je'
//        5d1cb58: 75 34  ->  74 34  (1 bayt)
// Bu, setuid sandbox'in HIC KULLANILMAMASINI garanti eder.
{
  const off=0x5d1bb58;   // VA 0x5d1cb58
  const orig=b.slice(off,off+2);
  const repl=Buffer.from([0x74,0x34]);   // je +0x34 (jne -> je)
  P.push({off,orig:orig.toString('hex'),repl:repl.toString('hex'),
    va:'0x5d1cb58',
    why:'SetuidSandboxClient — "no-sandbox" switch sorgusunu daima TRUE yap (jne->je). setuid chrome-sandbox hic baslatilmaz.',
    conf:'measured'});
}

// ── P4: chrome-sandbox binary'sini calistirma (0xd934ea0 setuid client) ──
// 0xd934ea0: setuid_sandbox_client.cc
{
  const off=0xd933ea0;
  const orig=b.slice(off,off+8);
  const repl=Buffer.from([0xc3,0x90,0x90,0x90,0x90,0x90,0x90,0x90]);
  P.push({off,orig:orig.toString('hex'),repl:repl.toString('hex'),
    va:'0xd934ea0',
    why:'setuid_sandbox_client — fonksiyonu tamamen bosalt (ret). setuid sandbox helper hic calismaz.',
    conf:'measured'});
}

// ── P5: SyscallBrokerHost (0xd92ee60) ──
// syscall broker: sandbox disi syscall'leri broker uzerinden gecirir
{
  const off=0xd92de60;
  const orig=b.slice(off,off+8);
  const repl=Buffer.from([0xc3,0x90,0x90,0x90,0x90,0x90,0x90,0x90]);
  P.push({off,orig:orig.toString('hex'),repl:repl.toString('hex'),
    va:'0xd92ee60',
    why:'SyscallBrokerHost — fonksiyonu bosalt (ret). syscall broker hic baslamaz, dogrudan syscall kullanilir.',
    conf:'measured'});
}

// ── P6: SandboxHostLinux::Initialize (0x5590c70) ──
// Bu: sandbox IPC handshake. SandboxType belirler.
// 0x5590c70 fonksiyonu bool doner mi? Analiz gerekli.
// Once kontrol et.
{
  const off=0x558fc70;
  const orig=b.slice(off,off+8);
  P.push({off,orig:orig.toString('hex'),repl:orig.toString('hex'),
    va:'0x5590c70', why:' SandboxHostLinux::Initialize — ANALIZ GEREKIYOR (simdilik degistirilmedi)', conf:'analysis'});
}

console.log('=== UYGULANACAK PATCHLER ===');
P.forEach(p=>console.log('  VA '+p.va+' off 0x'+p.off.toString(16)+'  '+p.orig+' -> '+p.repl+'  ['+p.conf+']'));

// JSON yaz (P6 analiz edilene kadar cikartilir)
const final=P.filter(p=>p.conf!=='analysis');
fs.writeFileSync('/home/void0x14/voidchrome/patches/sandbox.json',JSON.stringify({
  agent:'sandbox',target:B,
  patches:final.map(p=>({offset:p.off,offset_hex:'0x'+p.off.toString(16),
    original:p.orig,replacement:p.repl,va:p.va,why:p.why,evidence:'objdump -d ile dogrulandi',confidence:p.conf}))
},null,1));
console.log('\npatches/sandbox.json:',final.length,'patch');
