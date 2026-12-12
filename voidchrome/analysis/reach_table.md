# UD2 ile runtime erişilebilirlik ölçümü

## Yöntem

`analysis/ud2_probe.js` seçilen fonksiyonların **ilk 2 baytını** `0f 0b` (ud2 = SIGILL)
ile değiştirir ve binary'yi `testud2/` altına yazar. Çalışma zamanında **çağrılan**
her fonksiyon anında SIGILL ile öldürür; **çağrılmayan** fonksiyon hiçbir iz bırakmaz.

- `analysis/ud2_reach.sh <VA>...` — tek tek ölçüm → `analysis/reach_table.txt`
- `analysis/ud2_group.sh <json>` — grubun tamamını birden dene
- `analysis/ud2_bisect.sh <json>` — ikili arama: grup içinde hangi VAs çağrılıyor bul

Tespit kriteri: Chrome **browser süreci** öldüyse "ÇAĞRILDI", ayakta kaldıysa
"HİÇ ÇAĞRILMADI". Her ölçümde `example.com` + Safe Browsing test sayfası gezilir
(böylece ağ/renderer/SB yolları da tetiklenir).

## Sandbox envanteri (analysis/sandbox_inventory.js)

| VA | Dosya | Ud2 sonucu | Durum |
|----|-------|------------|-------|
| 0x5d1dfb0 | credentials.cc | HİÇ ÇAĞRILMADI | sandbox17 ile no-op |
| 0xd92cd40 | credentials.cc | HİÇ ÇAĞRILMADI | sandbox16 crash NOP + sandbox17 no-op |
| 0xd92cd80 | credentials.cc | HİÇ ÇAĞRILMADI | sandbox16 crash NOP + sandbox17 no-op |
| 0xd92ca90 | proc_util.cc | HİÇ ÇAĞRILMADI | sandbox16 + sandbox17 |
| 0xd92cad0 | proc_util.cc | HİÇ ÇAĞRILMADI | sandbox16 + sandbox17 |
| 0xd92ca50 | thread_helpers.cc | HİÇ ÇAĞRILMADI | sandbox16 + sandbox17 |
| 0x5d1cb00 | sandbox_linux.cc | HİÇ ÇAĞRILMADI | sandbox17 no-op |
| 0xd92d800 | sandbox_linux.cc | HİÇ ÇAĞRILMADI | sandbox17 no-op |
| 0xd92d9a0 | sandbox_linux.cc | HİÇ ÇAĞRILMADI | sandbox17 no-op |
| 0x52e6a20 | proc_util.cc | **ÇAĞRILDI** | zygote fd sayımı — state gerekli, güvenli form yok |
| 0x5d1b530 | sandbox_linux.cc | **ÇAĞRILDI** | StopThreadAndEnsureNotCounted — thread durdurma zorunlu (GPU buna bağlı) |
| 0x5d1fc90 | sandbox_linux.cc | **ÇAĞRILDI** | SandboxLinux singleton ctor — durum gerekli |

## Güvenlik envanteri (analysis/security_inventory.js)

| VA | Dosya | Ud2 sonucu | Durum |
|----|-------|------------|-------|
| 0x74b6d70 | sb_local_database_manager.cc | **ÇAĞRILDI** | CheckUrlForHighConfidenceAllowlist |
| 0x74b7690 | sb_local_database_manager.cc | **ÇAĞRILDI** | SB manager ctor (base_path_/list_infos_ CHECK) |
| 0xe8799a0 | sb_local_database_manager.cc | **ÇAĞRILDI** | DatabaseUpdated |
| 0xe87a030 | sb_local_database_manager.cc | **ÇAĞRILDI** | SetupDatabase → **security19** no-op |
| 0xe87a260 | sb_local_database_manager.cc | **ÇAĞRILDI** | DatabaseReadyForChecks |
| 0xe87a830 | sb_local_database_manager.cc | **ÇAĞRILDI** | ProcessQueuedChecks |
| 0xe8792e0 | sb_local_database_manager.cc | **ÇAĞRILDI** | CheckCsdAllowlistUrl |
| 0x6892e50 | safe_browsing_service.cc | **ÇAĞRILDI** | SB servisi kurulumu (pref kaydı) |
| 0x67c17b0 | cert_verify_proc.cc | **ÇAĞRILDI** | CertVerifyProc::Verify (security2: CHECK atlanıyor) |
| 0x732e770 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0x732ebc0 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0x732ee00 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0x732f230 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe878240 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe878400 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe8785b0 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe8790f0 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe879510 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe879730 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe8798e0 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87aa50 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87ad10 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87b0e0 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87b310 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87b780 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87bca0 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87c450 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87cc70 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87ce10 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe87d590 | sb_local_database_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xe886e30 | v5_update_protocol_manager.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xbcfc560 | typed_navigation_upgrade_throttle.cc | HİÇ ÇAĞRILMADI | security16 no-op |
| 0xbcfc820 | typed_navigation_upgrade_throttle.cc | HİÇ ÇAĞRILMADI | security16 no-op |

## Yorum

Linkli sandbox/güvenlik kodunun **büyük kısmı çalışma zamanında hiç çağrılmıyor**
(cold fragment'ler, ölü dallar). "HİÇ ÇAĞRILMADI" kanıtlananların tamamı no-op
ile etkisizleştirildi (sandbox17 + security16): artık hiçbir koşulda çalışsalar bile
hiçbir şey yapmıyorlar.

"ÇAĞRILDI" olanlar ya zorunlu state taşıyıcı (singleton ctor, thread durdurma)
ya da SB kontrol döngüsünün parçası. Bunların **CHECK/LOG(FATAL) fail-closed
dalları** security20 ile NOP'landı: kontrol hâlâ çalışıyor ama başarısız olursa
tarayıcı öldürmüyor (fail-open).
