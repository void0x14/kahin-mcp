#!/usr/bin/env python3
"""VoidChrome autonomous installer — applies all binary/.so patches and builds libvoidgpu.so.

Usage:
    sudo python3 voidchrome/install.py           # Apply all Chrome + library patches + build libvoidgpu.so
    sudo python3 voidchrome/install.py --status  # Check status of all patches without modifying anything
    sudo python3 voidchrome/install.py --revert  # Revert all applied patches cleanly
"""

from __future__ import annotations

import argparse
import glob
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
HOTPATCH = ROOT / "hotpatch.py"
GEN_MAP = ROOT / "gen_map.py"
VOIDGPU = ROOT / "gpu" / "voidgpu.py"
DEFAULT_CHROME = "/opt/google/chrome/chrome"


def _real_user_home() -> Path:
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user:
        try:
            import pwd
            return Path(pwd.getpwnam(sudo_user).pw_dir)
        except KeyError:
            pass
    return Path.home()


def _detect_chrome_version(binary: str) -> str:
    out = subprocess.check_output([binary, "--version"], text=True, stderr=subprocess.DEVNULL).strip()
    for token in out.split():
        if token[0].isdigit() and token.count(".") >= 2:
            return token
    raise RuntimeError(f"Cannot parse Chrome version from: {out!r}")


def _find_library_targets(home: Path) -> list[tuple[str, str]]:
    """Locate SODA and OptGuide shared libraries under the user's Chrome config."""
    cfg = home / ".config" / "google-chrome"
    targets: list[tuple[str, str]] = []
    soda_hits = sorted(glob.glob(str(cfg / "SODA" / "*" / "SODAFiles" / "libsoda.so")))
    if soda_hits:
        targets.append(("kutuphane/soda_yetki.json", soda_hits[-1]))
    opt_hits = sorted(glob.glob(str(cfg / "OptGuideOnDeviceModel" / "**" / "liboptimization_guide_internal.so"), recursive=True))
    if opt_hits:
        targets.append(("kutuphane/log_susturma_optguide.json", opt_hits[-1]))
    return targets


def _run(cmd: list[str], *, check: bool = True) -> int:
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command failed (rc={proc.returncode}): {' '.join(cmd)}")
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome autonomous patch & GPU shim installer")
    ap.add_argument("--binary", default=DEFAULT_CHROME, help="Path to Chrome binary")
    ap.add_argument("--status", action="store_true", help="Inspect patch status only")
    ap.add_argument("--revert", action="store_true", help="Revert all patches")
    ap.add_argument("--no-gpu", action="store_true", help="Skip building voidchrome/gpu/libvoidgpu.so")
    args = ap.parse_args()

    action = "status" if args.status else ("revert" if args.revert else "apply")
    chrome_bin = args.binary
    if not Path(chrome_bin).is_file():
        print(f"ERROR: Chrome binary not found at {chrome_bin}", file=sys.stderr)
        return 1

    version = _detect_chrome_version(chrome_bin)
    patch_dir = ROOT / "patches" / version
    print(f"[VoidChrome] binary={chrome_bin} version={version} action={action}")
    if not patch_dir.is_dir():
        available = sorted(p.name for p in (ROOT / "patches").iterdir() if p.is_dir())
        print(f"ERROR: No patch set for {version}. Available: {available}", file=sys.stderr)
        return 1

    # 1. Apply/check/revert all main Chrome binary patches (disk + live processes)
    _run([sys.executable, str(HOTPATCH), "--binary", chrome_bin, action, "all"])

    # 2. Apply/check/revert library patches (libsoda.so, liboptimization_guide_internal.so)
    home = _real_user_home()
    for rel_json, lib_path in _find_library_targets(home):
        jpath = patch_dir / rel_json
        if jpath.is_file():
            _run([sys.executable, str(HOTPATCH), "--binary", lib_path, action, str(jpath)], check=False)

    # 3. Ensure libvoidgpu.so is compiled for this machine
    if action == "apply" and not args.no_gpu and VOIDGPU.is_file():
        _run([sys.executable, str(VOIDGPU), "build"], check=False)

    # 4. Refresh machine-readable MAP.json & interactive docs/map.html
    if action == "apply" and GEN_MAP.is_file():
        _run([sys.executable, str(GEN_MAP)], check=False)

    print(f"[VoidChrome] {action.upper()} complete for {version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
