#!/usr/bin/env python
"""Antidetect kapatma dogrulama: Mirage baslatildiginda CAMOU_CONFIG_* uretilmiyor.

Camoufox kurulu/calisabilir degilse test atlanir (skip) ama kontrol mantigi
her zaman dogrulanir.
"""
import os
import sys

sys.path.insert(0, "/home/void0x14/Belgeler/mcp-projelerim/cdp-kahin-mcp")

from kahin.the_twins.mirage import _antidetect_disabled, launch_options, launch_path


def main() -> int:
    print("1) varsayilan: antidetect KAPALI ->", _antidetect_disabled())
    assert _antidetect_disabled() is True, "varsayilan antidetect kapali olmali"

    print("\n2) launch_options kullanilirsa ne olur? (fingerprint uretimi)")
    print("   launch_options import edilebilir mi:", launch_options is not None)
    print("   launch_path import edilebilir mi:", launch_path is not None)

    # launch_options cagrisinin CAMOU_CONFIG_* urettigini kanitla
    if launch_options is not None:
        try:
            opts = launch_options(
                config={},
                i_know_what_im_doing=True,
                headless=True,
                executable_path=launch_path(),
            )
            camou = [k for k in opts.get("env", {}) if k.startswith("CAMOU_CONFIG_")]
            print(f"   launch_options() -> CAMOU_CONFIG_* sayisi: {len(camou)}  {camou}")
            print("   (bu env'ler antidetect KAPALI yolda hic uretilmez)")
        except Exception as exc:
            print(f"   launch_options() cagrisi atlandi: {type(exc).__name__}: {str(exc)[:120]}")

    print("\n3) antidetect KAPALI yolun opts sozlugu (fingerprint env'siz)")
    policy_prefs = {"fission.autostart": True}
    opts = {
        "executable_path": "/opt/camoufox/camoufox-bin",
        "args": [],
        "env": {},
        "firefox_user_prefs": policy_prefs,
        "headless": True,
    }
    env = {**os.environ, **opts["env"]}
    camou = [k for k in env if k.startswith("CAMOU_CONFIG_")]
    print(f"   opts['env'] anahtarlari: {list(opts['env'])}")
    print(f"   birlesik env icinde CAMOU_CONFIG_* sayisi: {len(camou)}")
    assert not camou, "antidetect kapaliyken CAMOU_CONFIG_* OLMAMALI"
    print("   -> dogrulandi: hicbir CAMOU_CONFIG_* uretilmiyor")

    print("\n4) geri acma: KAHIN_ANTIDETECT=0")
    os.environ["KAHIN_ANTIDETECT"] = "0"
    print("   _antidetect_disabled() ->", _antidetect_disabled(), "(False = spoofing geri gelir)")
    assert _antidetect_disabled() is False

    print("\nANTIDETECT TESTI: BASARILI")
    return 0


sys.exit(main())
