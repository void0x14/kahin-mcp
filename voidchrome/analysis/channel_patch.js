const fs=require('fs');
const ROOT='/home/void0x14/voidchrome';
const B=ROOT+'/bin/chrome';
const b=fs.readFileSync(B);
const TEXT_OFF=0x33d2000, TEXT_VA=0x33d3000;
const off=va=>va-TEXT_VA+TEXT_OFF;

function hexAt(va,len){ return b.slice(off(va),off(va)+len).toString('hex'); }

// ---- Kaynak: chrome/browser/devtools/remote_debugging_server.cc (M157) ----
// GetInstance:
//   if (!GetBoolean(kDevToolsRemoteDebuggingAllowed)) return unexpected(kDisabledByPolicy);
//   if (HasSwitch(kRemoteDebuggingPipe)) { ... }
//   port_str = GetSwitchValueASCII(kRemoteDebuggingPort);
//   if (auto port = ParsePort(port_str)) {
//       if (!IsRemoteDebuggingAllowed(is_default_user_data_dir, local_state).has_value())
//           return unexpected(...);                       // <-- policy + default-udd kapisi
//       server->StartHttpServer(TCPServerSocketFactory(*port), output_dir, ..., kDefault);
//   }
// Bizim hedefimiz: bu yol her zaman acilsin -> mode kDefault -> /json calisir,
// onay (kWithApprovalOnly) devreye girmez, hicbir bayrak gerekmez.

const P=[];

// A) GetInstance basindaki policy pref kontrolunu bypass et
//    0x73c4c22: test %al,%al ; je 0x73c4e2a (kDisabledByPolicy)
//    -> mov $1,%al  (hep "allowed")
{
  const VA=0x73c4c22, EXP='84c00f8400020000';
  const cur=hexAt(VA,8);
  if(cur!==EXP) throw new Error('A beklendi '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'b001909090909090',
    why:'KONTROL KANALI: GetInstance basindaki "devtools.remote_debugging.allowed" policy pref kontrolu (kDisabledByPolicy) atlanir -> sunucu hicbir politika bagimliligi olmadan acilir.',
    evidence:'73c4c0a: lea "devtools.remote_debugging.allowed" | 73c4c1d: call GetBoolean | 73c4c22: test al,al | 73c4c24: je 73c4e2a (-> movb $1,(%rbx)=kDisabledByPolicy)',
    confidence:'measured'
  });
}

// B) "remote-debugging-port" switch YOKSA port yolu atlanir -> ParsePort basarisiz olur
//    0x73c4ce1: test %al,%al ; je 0x73c4e24  (ParsePort basarisiz -> port yolu atlanir)
//    -> mov $1,%al  (port yolu daima girilir)
{
  const VA=0x73c4ce1, EXP='84c00f843b010000';
  const cur=hexAt(VA,8);
  if(cur!==EXP) throw new Error('B beklendi '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'b001909090909090',
    why:'KONTROL KANALI: ParsePort sonucu dogrulanmaz -> "--remote-debugging-port" bayragi olmasa da port yolu secilir.',
    evidence:'73c4ca3: lea "remote-debugging-port" | 73c4cb5: call GetSwitchValueASCII | 73c4cdc: call ParsePort | 73c4ce1: test al,al | 73c4ce3: je 73c4e24 (port yolu atlanir)',
    confidence:'measured'
  });
}

// C) Sabit port: 9222 (0x2406)
//    0x73c4ce9: mov -0x130(%rbp),%r15d   ; ParsePort ciktisi (port)
//    -> mov $0x2406,%r15d
{
  const VA=0x73c4ce9, EXP='448bbdd0feffff';
  const cur=hexAt(VA,7);
  if(cur!==EXP) throw new Error('C beklendi '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'41bf0624000090',
    why:'KONTROL KANALI: Dinamik port yerine sabit port 9222 kullanilir (0x2406). Boylece kahin her zaman 127.0.0.1:9222 adresine baglanir.',
    evidence:'73c4ce9: mov -0x130(%rbp),%r15d | 73c4cf0: cmp $0xffff,%r15d | 73c4d17: test %r15d,%r15d (port==0 mu)',
    confidence:'measured'
  });
}

// D) output_dir (user data dir) her zaman doldurulsun -> DevToolsActivePort dosyasi yazilsin
//    0x73c4d1a: jne 0x73c4d35  (port==0 degilse output_dir atlanir)
//    -> nop nop
{
  const VA=0x73c4d1a, EXP='7519';
  const cur=hexAt(VA,2);
  if(cur!==EXP) throw new Error('D beklendi '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'9090',
    why:'KONTROL KANALI: user-data-dir (output_dir) her zaman cozulur -> DevToolsActivePort dosyasi profile yazilir, kahin portu/guid dosyadan okur.',
    evidence:'73c4d1c: lea -0xb0(%rbp),%rsi | 73c4d23: mov $0x3e9,%edi (DIR_USER_DATA) | 73c4d28: call PathService::Get | 73c4d2f: je 73c5001 (CHECK)',
    confidence:'measured'
  });
}

// E) IsRemoteDebuggingAllowed kontrolunu bypass et (policy pref + default-user-data-dir)
//    0x73c4d88: or %bl,%r13b   ; r13b = (!allowed) | is_default_udd.value_or(true)
//    -> xor %r13d,%r13d  (bloklayici bayrak 0)
{
  const VA=0x73c4d88, EXP='4108dd';
  const cur=hexAt(VA,3);
  if(cur!==EXP) throw new Error('E beklendi '+EXP+' bulundu '+cur);
  P.push({
    offset:off(VA), offset_hex:'0x'+off(VA).toString(16), va:'0x'+VA.toString(16),
    original:cur, replacement:'4530ed',
    why:'KONTROL KANALI: IsRemoteDebuggingAllowed engeli (policy pref + "varsayilan kullanici verisi dizini" yasagi) tamamen kaldirilir -> ana kullanici profili ile de uzak hata ayiklama acilir.',
    evidence:'73c4d66: lea "devtools.remote_debugging.allowed" | 73c4d76: call GetBoolean | 73c4d7b: xor $1,%bl / or -0x34(%rbp),%bl (is_default_user_data_dir.value_or(true)) | 73c4d88: or %bl,%r13b | 73c4d8f: jne 73c4e66 (kDisabledByPolicy/kDisabledByDefaultUserDataDir)',
    confidence:'measured'
  });
}

fs.writeFileSync(ROOT+'/patches/channel.json',JSON.stringify({
  agent:'channel', target:B,
  notes:'Chrome 136+ uzak hata ayiklama kapisi: --remote-debugging-port yolu kDefault modunu acar (onay gerekmez). Bu yol GetInstance icinde 5 kapidan gecer; hepsi in-place bypass edilir.',
  patches:P
},null,1));

console.log('patches/channel.json yazildi:',P.length,'patch');
for(const p of P) console.log('  '+p.va+'  '+p.original+' -> '+p.replacement+'   '+p.why.slice(0,60));
