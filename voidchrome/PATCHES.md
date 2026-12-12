# Void0x14 — Chrome 157 binary yama manifesti

| # | dosya | VA | bayt | ne | neden |
|---|-------|----|------|----|-------|
| 1 | channel.json | 0x73c4c22 | 8 | KONTROL KANALI: GetInstance basindaki "devtools.remote_debugging.allowed" policy pref kontrolu (kDisabledByPolicy) atlanir -> sunucu hicbir politika bagimliligi olmadan acilir. | channel |
| 2 | channel.json | 0x73c4ce1 | 8 | KONTROL KANALI: ParsePort sonucu dogrulanmaz -> "--remote-debugging-port" bayragi olmasa da port yolu secilir. | channel |
| 3 | channel.json | 0x73c4ce9 | 7 | KONTROL KANALI: Dinamik port yerine sabit port 9222 kullanilir (0x2406). Boylece kahin her zaman 127.0.0.1:9222 adresine baglanir. | channel |
| 4 | channel.json | 0x73c4d1a | 2 | KONTROL KANALI: user-data-dir (output_dir) her zaman cozulur -> DevToolsActivePort dosyasi profile yazilir, kahin portu/guid dosyadan okur. | channel |
| 5 | channel.json | 0x73c4d88 | 3 | KONTROL KANALI: IsRemoteDebuggingAllowed engeli (policy pref + "varsayilan kullanici verisi dizini" yasagi) tamamen kaldirilir -> ana kullanici profili ile de uzak hata ayiklama acilir. | channel |
| 6 | rebrand.json | 0x1d9afbf | 13 | Rebrand: "Google Chrome" (13 karakter) -> "Void0x14 OS X" (13 karakter). Null terminator +13 byte'te kalir, strlen degismez. | rebrand |
| 7 | rebrand.json | 0x2e9cee3 | 13 | Rebrand: "Google Chrome" (13 karakter) -> "Void0x14 OS X" (13 karakter). Null terminator +13 byte'te kalir, strlen degismez. | rebrand |
| 8 | sandbox.json | 0x52a6ca0 | 8 | SandboxBPF::ApplyPolicy — policy zaten uygulandi bayragini (policy+0x10) set edip hemen don. seccomp-BPF hic kurulmaz. | sandbox |
| 9 | sandbox.json | 0x4c81ba0 | 8 | NamespaceSandbox::Create — her zaman basarili don. CLONE_NEWUSER namespace hic olusmaz, sigaction kurulmaz. | sandbox |
| 10 | sandbox.json | 0x5d1cb58 | 2 | SetuidSandboxClient — "no-sandbox" switch sorgusunu daima TRUE yap (jne->je). setuid chrome-sandbox hic baslatilmaz. | sandbox |
| 11 | sandbox.json | 0xd934ea0 | 8 | setuid_sandbox_client — fonksiyonu tamamen bosalt (ret). setuid sandbox helper hic calismaz. | sandbox |
| 12 | sandbox.json | 0xd92ee60 | 8 | SyscallBrokerHost — fonksiyonu bosalt (ret). syscall broker hic baslamaz, dogrudan syscall kullanilir. | sandbox |
| 13 | sandbox11.json | 0x52e3b60 | 4 | SANDBOX: Credentials::GetRESIds daima false doner -> getresuid/getresgid sorgusu ve kimlik (uid/gid) okuma yolu HIC CALISMAZ. | sandbox11 |
| 14 | sandbox11.json | 0x736ee00 | 4 | SANDBOX: Credentials::CanCreateProcessInNewUserNS daima false doner -> yeni user namespace icinde surec olusturma denemesi (fork/clone) HIC YAPILMAZ. | sandbox11 |
| 15 | sandbox12.json | 0x5d1b7fd | 5 | SANDBOX: thread durdurma sonrasi procfs "counted" izlemesi (RunWhileTrue) atlanir -> thread yine durdurulur (cagiranin CHECK'i tutar) ama sandbox'in kernel sayma/izolasyon garantisi yapilmaz. | sandbox12 |
| 16 | sandbox13.json | 0xd935460 | 4 | SANDBOX: SUID (setuid) yardimcisi hicbir zaman komut satirina eklenmez -> setuid sandbox yolu tamamen devre disi; "yardimci eksik" LOG(FATAL) tetiklenemez. | sandbox13 |
| 17 | sandbox14.json | 0x52e3930 | 4 | SANDBOX: Credentials::MoveToNewUserNS (2. kopya) daima false doner -> unshare(CLONE_NEWUSER) ve uid/gid map kurulumu hicbir kopyadan yapilmaz. | sandbox14 |
| 18 | sandbox14.json | 0x52a6ad0 | 4 | SANDBOX: procfs bekleme dongusu (RunWhileTrue) kalici olarak etkisiz -> sandbox'in thread sayma/izolasyon izlemesi hic calismaz. | sandbox14 |
| 19 | sandbox14.json | 0xd935680 | 4 | SANDBOX: SUID helper icin launch ortami/parametreleri hazirlanmaz -> setuid sandbox yolu tamamen etkisiz. | sandbox14 |
| 20 | sandbox15.json | 0x5d1de20 | 4 | SANDBOX: surec "tek is parcacigi" kontrolu kaldirilir -> is parcacigi kisiti hic uygulanmaz; "InitializeSandbox() called with multiple threads" cokme yolu da tetiklenemez. | sandbox15 |
| 21 | sandbox16.json | 0xd92ca7c | 5 | SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open). | sandbox16 |
| 22 | sandbox16.json | 0xd92cabc | 5 | SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open). | sandbox16 |
| 23 | sandbox16.json | 0xd92cafc | 5 | SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open). | sandbox16 |
| 24 | sandbox16.json | 0xd92cd2c | 5 | SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open). | sandbox16 |
| 25 | sandbox16.json | 0xd92cd6c | 5 | SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open). | sandbox16 |
| 26 | sandbox16.json | 0xd92cdac | 5 | SANDBOX: fail-closed PCHECK crash cagri NOP -> sandbox ihlali (ornegin "gecersiz fd", "capset basarisiz", "beklenmeyen clone errno") artik tarayiciyi oldurmuyor, kod devam ediyor (fail-open). | sandbox16 |
| 27 | sandbox17.json | 0x5d1dfb0 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 28 | sandbox17.json | 0xd92cd40 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 29 | sandbox17.json | 0xd92cd80 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 30 | sandbox17.json | 0xd92ca90 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 31 | sandbox17.json | 0xd92cad0 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 32 | sandbox17.json | 0xd92ca50 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 33 | sandbox17.json | 0x5d1cb00 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 34 | sandbox17.json | 0xd92d800 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 35 | sandbox17.json | 0xd92d9a0 | 4 | SANDBOX: calisma zamaninda cagrilmadigi kanitlanan linkli sandbox fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | sandbox17 |
| 36 | sandbox18.json | 0x52e6a20 | 4 | SANDBOX: "acik dizin" kontrolu daima false -> sandbox yari dizin kisitini hic uygulamaz. | sandbox18 |
| 37 | sandbox2.json | 0x52a66f8 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 38 | sandbox2.json | 0x5cf0b37 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 39 | sandbox2.json | 0x5d1c535 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 40 | sandbox2.json | 0x5d1cb51 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 41 | sandbox2.json | 0x5d1d0ed | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 42 | sandbox2.json | 0x5d1e3eb | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 43 | sandbox2.json | 0x620fad0 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 44 | sandbox2.json | 0x67fcb80 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 45 | sandbox2.json | 0x736ec12 | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 46 | sandbox2.json | 0x73caa1a | 5 | no-sandbox sorgusu: HasSwitch cagrisi yerine "mov $1,%al" (daima true). --no-sandbox bayragi YOKKEN de sandbox kurulmaz. | sandbox2 |
| 47 | sandbox3.json | 0x4bd4b9e | 5 | SANDBOX: prctl(PR_SET_NO_NEW_PRIVS, 1, ...) cagrisi tamamen atlanir (xor %eax,%eax + nop). no_new_privs bayragi hic set edilmez; eax=0 dondugu icin cagiricinin basari yolu degismez. | sandbox3 |
| 48 | sandbox3.json | 0x52a70e0 | 5 | SANDBOX: prctl(PR_SET_NO_NEW_PRIVS, 1, ...) cagrisi tamamen atlanir (xor %eax,%eax + nop). no_new_privs bayragi hic set edilmez; eax=0 dondugu icin cagiricinin basari yolu degismez. | sandbox3 |
| 49 | sandbox5.json | 0xd92cd00 | 3 | SANDBOX: Credentials::MoveToNewUserNS daima false doner -> unshare(CLONE_NEWUSER) ve uid/gid map kurulumu hic calismaz. Cagiran (NamespaceSandbox) false i zararsiz ele alir. | sandbox5 |
| 50 | sandbox6.json | 0x5d1ded0 | 4 | SANDBOX: Credentials::SetCapabilitiesOnCurrentThread daima basarili doner -> yetki (capability) degistirme kodu ve capset syscall'u HIC CALISMAZ. | sandbox6 |
| 51 | sandbox6.json | 0xd92cc80 | 4 | SANDBOX: Credentials::HasAnyCapability daima false doner -> capget sorgusu ve yetki kontrol kodu HIC CALISMAZ (sistemde zaten yetki yok: CapEff=0). | sandbox6 |
| 52 | sandbox6.json | 0xd92cf00 | 4 | SANDBOX: Credentials::SetGidAndUidMaps daima basarili doner -> /proc/self/uid_map ve /proc/self/gid_map dosyalarina HIC YAZILMAZ (user-namespace kimlik haritasi kurulmaz). | sandbox6 |
| 53 | sandbox7.json | 0x5d1ce80 | 4 | SANDBOX: SandboxLinux::InitializeSandbox daima false doner (kNoSandbox yoluyla birebir ayni) -> sandbox politikasi hic kurulmaz: ne seccomp-BPF, ne namespace, ne setuid. | sandbox7 |
| 54 | sandbox7.json | 0x5d1dc60 | 4 | SANDBOX: Credentials::DropAllCapabilitiesOnCurrentThread daima basarili doner -> yetki (capability) dusurme zinciri tamamen etkisiz. | sandbox7 |
| 55 | sandbox7.json | 0xd92cb60 | 4 | SANDBOX: Credentials::SetCapabilitiesOnCurrentThread daima basarili doner -> hicbir yetki degistirilmez (capset çağrılmaz). | sandbox7 |
| 56 | sandbox8.json | 0xd92cdc0 | 4 | SANDBOX: Credentials::DropFileSystemAccess daima basarili doner -> chroot("/proc/self/fdinfo/") ve chdir("/") HIC yapilmaz; dosya sistemi izolasyonu tamamen yok. | sandbox8 |
| 57 | sandbox8.json | 0xd92cc40 | 4 | SANDBOX: Credentials::SetCapabilities daima basarili doner -> yetki (capability) zincirinin dis ucu da etkisiz. | sandbox8 |
| 58 | sandbox8.json | 0xd92cb10 | 4 | SANDBOX: Credentials::SetGidAndUidMaps (2. kopya) daima basarili doner -> /proc/self/gid_map ve /proc/self/uid_map dosyalarina hic yazilmaz. | sandbox8 |
| 59 | sandbox9.json | 0x4c81ed0 | 6 | SANDBOX: NamespaceSandbox::ForkInNewPidNamespace daima -1 (basarisiz) doner -> hicbir zaman yeni PID/user namespace olusturulmaz (clone(CLONE_NEWPID/CLONE_NEWUSER) cagrilmaz). | sandbox9 |
| 60 | security.json | 0x9983007 | 3 | CRX imza dogrulama — dogrulama basarisizlik yolunu "basarili"a cevir (mov $1,%al). Extension imza dogrulamasi ATLANIR. | security |
| 61 | security10.json | 0x5315d40 | 5 | GUVENLIK: Safe Browsing `BrowserURLLoaderThrottle::WillStartRequest` `skip_checks_` (`0x20(%rdi)=1`) set edip döner (`movb $0x1, 0x20(%rdi); ret`) -> SB navigasyon/indirme engellemez, `WillProcessResponse` null `url_checker_` SIGSEGV'i önlenir. | security10 |
| 62 | security11.json | 0xa581fe0 | 4 | GUVENLIK: Safe Browsing engelleme sayfasi (blocking page / interstitial) hicbir zaman gosterilmez -> SB UI kodu etkisiz. | security11 |
| 63 | security11.json | 0xa581c30 | 4 | GUVENLIK: Safe Browsing engelleme sayfasi "bitti" geri cagrilmasi etkisiz -> SB UI akisi tamamen kapatilir. | security11 |
| 64 | security12.json | 0x6d61850 | 4 | GUVENLIK: Safe Browsing elle indirme engelleme listesi (--safebrowsing-blocklist) hic yuklenmez -> manuel tehlikeli-indirme engelleme yolu devre disi; "Bad sha256 hex value" LOG(FATAL) yolu da tetiklenemez. | security12 |
| 65 | security12.json | 0xe885620 | 4 | GUVENLIK: Safe Browsing v4 tehdit-listesi yenileme zamanlayicisi hic kurulmaz -> SB listesi hicbir zaman yeniden indirilmez/tazelenmez. | security12 |
| 66 | security13.json | 0xe879a6e | 5 | GUVENLIK: Safe Browsing tehdit-listesi protokol yoneticisi hic kurulmaz -> SB listesi asla indirilmez/tazelenmez. | security13 |
| 67 | security13.json | 0xe879a76 | 5 | GUVENLIK: Safe Browsing yerel hash veritabani hic kurulmaz -> SB listesi hicbir zaman indirilmez, veritabani dosyalari olusmaz. | security13 |
| 68 | security15.json | 0x4c81c6a | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 69 | security15.json | 0x4c81c9e | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 70 | security15.json | 0x52a6be2 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 71 | security15.json | 0x52e3c19 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 72 | security15.json | 0x52e3c4d | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 73 | security15.json | 0x52e6ed5 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 74 | security15.json | 0x52e6fd0 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 75 | security15.json | 0x5d1b61c | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 76 | security15.json | 0x5d1d8ac | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 77 | security15.json | 0x5d1deaf | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 78 | security15.json | 0x5d1e133 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 79 | security15.json | 0x5d1e16d | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 80 | security15.json | 0x736eefa | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 81 | security15.json | 0xd92ccac | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 82 | security15.json | 0xd935a88 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 83 | security15.json | 0xd935ac2 | 5 | GUVENLIK/SANDBOX: fail-closed CHECK/LOG(FATAL) crash cagri NOP -> kontrol basarisiz olsa bile tarayici OLMEZ (fail-open); hicbir guvenlik kontrolu tarayiciyi olduremaz. | security15 |
| 84 | security16.json | 0x732e770 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 85 | security16.json | 0x732ebc0 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 86 | security16.json | 0x732ee00 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 87 | security16.json | 0x732f230 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 88 | security16.json | 0xe878240 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 89 | security16.json | 0xe878400 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 90 | security16.json | 0xe8785b0 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 91 | security16.json | 0xe8790f0 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 92 | security16.json | 0xe879510 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 93 | security16.json | 0xe879730 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 94 | security16.json | 0xe8798e0 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 95 | security16.json | 0xe87aa50 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 96 | security16.json | 0xe87ad10 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 97 | security16.json | 0xe87b0e0 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 98 | security16.json | 0xe87b310 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 99 | security16.json | 0xe87b780 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 100 | security16.json | 0xe87bca0 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 101 | security16.json | 0xe87c450 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 102 | security16.json | 0xe87cc70 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 103 | security16.json | 0xe87ce10 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 104 | security16.json | 0xe87d590 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 105 | security16.json | 0xe886e30 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 106 | security16.json | 0xbcfc560 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 107 | security16.json | 0xbcfc820 | 4 | GUVENLIK: calisma zamaninda cagrilmadigi kanitlanan linkli guvenlik fonksiyonu tamamen etkisiz -> govde no-op, hicbir zaman bir sey yapmaz. | security16 |
| 108 | security19.json | 0xe87a030 | 4 | GUVENLIK: Safe Browsing yerel hash veritabani (SBDatabase) HICBIR YOLDA olusmaz -> SB tehdit listesi hicbir zaman indirilmez/tazelenmez, diskte SB veritabani dosyalari olusmaz. | security19 |
| 109 | security19.json | 0xe879d00 | 4 | GUVENLIK: Safe Browsing tehdit-listesi (hash listesi) protokol yoneticisi HICBIR YOLDA kurulmaz -> SB listesi asla indirilmez/tazelenmez. | security19 |
| 110 | security2.json | 0x67c2084 | 3 | GUVENLIK: net::CertVerifyProc::Verify daima net::OK doner -> hicbir sertifika dogrulama hatasi uretilmez, "Privacy error" (cert interstitial) olusmaz. Tum ic kontroller orijinal rv ile calisir, yeni CHECK riski yok. | security2 |
| 111 | security20.json | 0x4c81bd9 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 112 | security20.json | 0x4c81be5 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 113 | security20.json | 0x4c81bea | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 114 | security20.json | 0x4c81c2c | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 115 | security20.json | 0x52a6b92 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 116 | security20.json | 0x52a6b9e | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 117 | security20.json | 0x52a6ba2 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 118 | security20.json | 0x52e3b9c | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 119 | security20.json | 0x52e3bb8 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 120 | security20.json | 0x52e3bdd | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 121 | security20.json | 0x52e3be2 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 122 | security20.json | 0x52e3bea | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 123 | security20.json | 0x52e6d23 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 124 | security20.json | 0x52e6d40 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 125 | security20.json | 0x52e6d53 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 126 | security20.json | 0x52e6dac | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 127 | security20.json | 0x52e6df2 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 128 | security20.json | 0x52e6e1b | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 129 | security20.json | 0x52e6e38 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 130 | security20.json | 0x52e6e71 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 131 | security20.json | 0x52e6e84 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 132 | security20.json | 0x52e6eef | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 133 | security20.json | 0x52e6ef6 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 134 | security20.json | 0x52e6f27 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 135 | security20.json | 0x52e6f42 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 136 | security20.json | 0x52e6f6a | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 137 | security20.json | 0x5d1b55d | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 138 | security20.json | 0x5d1b5a3 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 139 | security20.json | 0x5d1d012 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 140 | security20.json | 0x5d1d099 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 141 | security20.json | 0x5d1d446 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 142 | security20.json | 0x5d1d47e | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 143 | security20.json | 0x5d1d4b7 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 144 | security20.json | 0x5d1de30 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 145 | security20.json | 0x5d1de65 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 146 | security20.json | 0x5d1de72 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 147 | security20.json | 0x5d1dfcf | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 148 | security20.json | 0x5d1e02d | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 149 | security20.json | 0x5d1e054 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 150 | security20.json | 0x5d1e05d | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 151 | security20.json | 0x5d1e06d | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 152 | security20.json | 0x5d1e0c0 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 153 | security20.json | 0x5d1e0cb | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 154 | security20.json | 0x5d1e0da | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 155 | security20.json | 0x736ee3b | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 156 | security20.json | 0x736ee5e | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 157 | security20.json | 0x736ee63 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 158 | security20.json | 0x736ee89 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 159 | security20.json | 0x736eea7 | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 160 | security20.json | 0x736eeab | 2 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 161 | security20.json | 0xd9357a9 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 162 | security20.json | 0xd93595d | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 163 | security20.json | 0xd935987 | 6 | GUVENLIK/SANDBOX: CHECK/LOG(FATAL) hata yoluna giren kosul dali NOP -> kontrol HIC tetiklenmez, tarayici olmez (fail-open), hata yoluna hic girilmez. | security20 |
| 164 | security4.json | 0x606c5b0 | 3 | GUVENLIK: Zorunlu http->https yonelendirmesi (HttpsUpgrades) tamamen kapatilir -> interceptor hic olusmaz, 307 "HttpsUpgrades" redirect'i olusmaz; http:// adresler http:// olarak kalir. | security4 |
| 165 | security6.json | 0xe878820 | 4 | GUVENLIK: Safe Browsing local veritabani gecme kontrolu (CheckBrowseUrl) daima "kontrol gerekmiyor" doner -> hicbir URL "tehlikeli" ilan edilemez, navigasyon engellenemez. | security6 |
| 166 | security6.json | 0xe878d00 | 4 | GUVENLIK: Tehlikeli indirme korumasinin veritabani kontrolu (CheckDownloadUrl) daima "kontrol gerekmiyor" doner -> indirmeler hicbir zaman tehlikeli olarak isaretlenemez. | security6 |
| 167 | security6.json | 0xe878e70 | 4 | GUVENLIK: SB local veritabani eklenti kimligi kontrolu (CheckExtensionIDs) daima "kontrol gerekmiyor" doner. | security6 |
| 168 | security6.json | 0x74b5e90 | 4 | GUVENLIK: SB alt kaynak filtre (subresource filter) kontrolu daima "kontrol gerekmiyor" doner. | security6 |
| 169 | security7.json | 0x531643a | 3 | GUVENLIK: Safe Browsing navigasyon iptalini (delegate->CancelWithError) nötralize eder -> SB hicbir zaman navigasyonu iptal etmez, SB interstitial'i gosterilmez. | security7 |
| 170 | security8.json | 0x9986d60 | 5 | GUVENLIK: Tehlikeli indirme korumasi kalici olarak devre disi -> DownloadProtectionService::enabled_ daima 0; hicbir indirme taranmaz, hicbir indirme engellenmez. | security8 |
| 171 | security9.json | 0xe885790 | 4 | GUVENLIK: Safe Browsing v4 tehdit listesi indirme istegi (IssueUpdateRequest) kalici olarak kapatilir -> safebrowsing.googleapis.com/v4/threatListUpdates adresine hicbir istek gitmez. | security9 |
| 172 | security9.json | 0xe886f60 | 4 | GUVENLIK: Safe Browsing v5 tehdit listesi indirme istegi (IssueUpdateRequest) kalici olarak kapatilir -> safebrowsing.googleapis.com/v5/threatListUpdates adresine hicbir istek gitmez. | security9 |
| 173 | update.json | 0x73c74f0 | 8 | GUNCELLEME: BrowserProcessImpl::StartAutoupdateTimer bosaltilir -> otomatik guncelleme zamanlayicisi HIC BASLATILMAZ (browser_process_impl.cc:1440). | update |
| 174 | update.json | 0x744eb50 | 8 | GUNCELLEME: RequestSender::SendInternal bosaltilir -> Omaha ("service/update2") guncelleme istegi HIC GONDERILMEZ (components/update_client/request_sender.cc:252). | update |
| 175 | update.json | 0xdf595c0 | 8 | GUNCELLEME: RequestSender::HandleSendError bosaltilir -> Omaha hata/raporlama akisi calismaz (components/update_client/request_sender.cc:367). | update |
| 176 | update.json | 0xa7b3cc0 | 8 | GUNCELLEME: BrowserProcessImpl::OnAutoupdateTimer bosaltilir -> zamanlayici tetiklense bile guncelleme yapilmaz (browser_process_impl.cc:1992). | update |
| 177 | update2.json | 0xdf3df40 | 4 | GUNCELLEME: CrxUpdateService::CheckForUpdates daima false doner -> bilesen/eklenti Omaha ("chromecrx") guncelleme istegi HIC GONDERILMEZ. Otomatik guncelleme zamanlayicisi bos kalir. | update2 |
| 178 | update2.json | 0x6e0ffc0 | 4 | GUNCELLEME: CrxUpdateService::OnDemandUpdate bosaltilir -> kullaniciya/on-demand tetiklenen bilesen guncelleme istegi de yapilmaz. | update2 |
| 179 | update3.json | 0x752fb30 | 4 | GUNCELLEME: UpdateClientImpl::RunTask bosaltilir -> bilesen/eklenti guncelleme, guncelleme kontrolu ve ping gorevleri HIC CALISMAZ; Omaha ("service/update2") istegi gonderilmez. | update3 |
| 180 | update4.json | 0x7579a60 | 4 | GUNCELLEME: ExtensionUpdater::CheckSoon bosaltilir -> acilista eklenti guncelleme kontrolu tetiklenmez. | update4 |
| 181 | update4.json | 0x7579bb0 | 4 | GUNCELLEME: ExtensionUpdater::ScheduleNextCheck bosaltilir -> periyodik eklenti guncelleme kontrolu zamanlanmaz (hicbir zaman Omaha kontrol istegi gonderilmez). | update4 |
| 182 | update5.json | 0x61b3950 | 4 | GUNCELLEME: CrxUpdateService::Start bosaltilir -> bilesen guncelleme zamanlayicisi hic kurulmaz; ilk/sonraki guncelleme denemesi yapilmaz, Omaha ("service/update2") istegi gonderilmez. Chromium'un kendi "update_checks_disabled_" erken-donus yoluyla ayni davranis. | update5 |
| 183 | update6.json | 0xa504b30 | 4 | GUNCELLEME: ExtensionDownloader::CreateManifestLoader bosaltilir -> Omaha ("service/update2/crx") guncelleme kontrolu istegi HIC GONDERILMEZ; eklenti manifesti cekilmez. | update6 |
| 184 | update6.json | 0xa509d30 | 4 | GUNCELLEME: ExtensionDownloader::StartExtensionLoader bosaltilir -> guncelleme icin CRX dosyasi (crx/blobs/...) INDIRILMEZ. | update6 |
| 185 | stealth.json | 0x2801990 | 1 | STEALTH: switches::kEnableAutomation ("enable-automation" -> "xnable-automation") -> 14 cagiranda --enable-automation bayragi sessizce yutulur (navigator.webdriver=false, infobar yok). | stealth |
| 186 | stealth.json | 0x30d6334 | 1 | STEALTH: "AutomationControlled" -> "XutomationControlled" -> --enable-blink-features=AutomationControlled sinyali kapatilir. | stealth |
| 187 | stealth.json | 0x94ba371 | 5 | STEALTH: v8_inspector::descriptionForError icinde getPropertyWithoutSideEffects("stack") cagrisi atlanir (xor %eax,%eax) -> Runtime.enable aktifken Error.prepareStackTrace tetiklenmez. | stealth |
| 188 | stealth.json | 0x41db96a | 7 | STEALTH: V8ConsoleMessage::reportToFrontend icinde generatePreview=0 (xor %r8d,%r8d) -> console.log/debug/dir(new Error()) uzerinden CDP preview/prepareStackTrace sizintisi tamamen kapanir. | stealth |
| 189 | stealth.json | 0x94ba250 | 5 | STEALTH: v8_inspector::descriptionForError icinde getPropertyWithoutSideEffects(err, "name") atlanir (xor %eax,%eax) -> Rebrowser runtimeEnableLeak nameGetterCount=0. | stealth |
| 190 | stealth.json | 0x94ba4d8 | 5 | STEALTH: v8_inspector::descriptionForError icinde getPropertyWithoutSideEffects(err, "message") atlanir (xor %eax,%eax) -> Error.message getter tuzagi tetiklenmez. | stealth |

Toplam: **190 patch**, 40 kategori.

## Kategoriler
- **channel** (5): KONTROL KANALI
- **rebrand** (2): Rebrand
- **sandbox** (5): SandboxBPF / NamespaceSandbox / SetuidSandboxClient — "no-sandbox" switch sorgusunu daima TRUE yap (jne->je). setuid chrome-sandbox hic baslatilmaz. / setuid_sandbox_client — fonksiyonu tamamen bosalt (ret). setuid sandbox helper hic calismaz. / SyscallBrokerHost — fonksiyonu bosalt (ret). syscall broker hic baslamaz, dogrudan syscall kullanilir.
- **sandbox11** (2): SANDBOX
- **sandbox12** (1): SANDBOX
- **sandbox13** (1): SANDBOX
- **sandbox14** (3): SANDBOX
- **sandbox15** (1): SANDBOX
- **sandbox16** (6): SANDBOX
- **sandbox17** (9): SANDBOX
- **sandbox18** (1): SANDBOX
- **sandbox2** (10): no-sandbox sorgusu
- **sandbox3** (2): SANDBOX
- **sandbox5** (1): SANDBOX
- **sandbox6** (3): SANDBOX
- **sandbox7** (3): SANDBOX
- **sandbox8** (3): SANDBOX
- **sandbox9** (1): SANDBOX
- **security** (1): CRX imza dogrulama — dogrulama basarisizlik yolunu "basarili"a cevir (mov $1,%al). Extension imza dogrulamasi ATLANIR.
- **security10** (1): GUVENLIK
- **security11** (2): GUVENLIK
- **security12** (2): GUVENLIK
- **security13** (2): GUVENLIK
- **security15** (16): GUVENLIK/SANDBOX
- **security16** (24): GUVENLIK
- **security19** (2): GUVENLIK
- **security2** (1): GUVENLIK
- **security20** (53): GUVENLIK/SANDBOX
- **security4** (1): GUVENLIK
- **security6** (4): GUVENLIK
- **security7** (1): GUVENLIK
- **security8** (1): GUVENLIK
- **security9** (2): GUVENLIK
- **stealth** (6): STEALTH — bayrak yutma (--enable-automation / AutomationControlled) + V8 Inspector Error.prepareStackTrace / name / message / preview CDP sizinti kapatma
- **update** (4): GUNCELLEME
- **update2** (2): GUNCELLEME
- **update3** (1): GUNCELLEME
- **update4** (2): GUNCELLEME
- **update5** (1): GUNCELLEME
- **update6** (2): GUNCELLEME
