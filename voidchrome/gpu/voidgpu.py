#!/usr/bin/env python3
"""VoidChrome Virtual Display GPU Allocator & Real-Time Profile Manager."""
import argparse
import glob
import json
import os
import random
import re
import signal
import subprocess
import sys
from pathlib import Path

GPU_DIR = Path(__file__).resolve().parent
PROFILES_PATH = GPU_DIR / "profiles.json"
SO_PATH = GPU_DIR / "libvoidgpu.so"
SRC_PATH = GPU_DIR / "libvoidgpu.c"


def sanitize_display(disp: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]", "", disp or "default")
    return s or "default"


def cfg_dir() -> Path:
    d = Path(f"/run/user/{os.getuid()}/voidchrome-gpu")
    d.mkdir(parents=True, exist_ok=True)
    return d


def cfg_path(disp: str) -> Path:
    return cfg_dir() / f"{sanitize_display(disp)}.env"


def ensure_so() -> Path:
    if not SO_PATH.exists() or SRC_PATH.stat().st_mtime > SO_PATH.stat().st_mtime:
        subprocess.run(
            ["gcc", "-shared", "-fPIC", "-O2", str(SRC_PATH), "-o", str(SO_PATH), "-ldl", "-pthread"],
            check=True,
        )
    return SO_PATH


def load_profiles() -> list[dict]:
    return json.loads(PROFILES_PATH.read_text())["profiles"]


def select_profile(profiles: list[dict], profile_id: str | None, brand: str | None, tier: str | None,
                   custom_vendor: str | None, custom_renderer: str | None, is_random: bool) -> dict:
    if custom_vendor and custom_renderer:
        return {
            "id": "custom",
            "brand": custom_vendor.lower(),
            "tier": "custom",
            "vendor": custom_vendor,
            "renderer": custom_renderer,
            "max_texture_size": 16384,
            "max_viewport_dim": 16384,
            "max_renderbuffer_size": 16384,
            "max_cube_map_texture_size": 16384,
            "max_vertex_attribs": 16,
            "max_texture_image_units": 32,
            "max_combined_texture_image_units": 192,
        }
    if profile_id:
        for p in profiles:
            if p["id"] == profile_id:
                return p
        raise SystemExit(f"Unknown GPU profile: {profile_id}")
    pool = profiles
    if brand:
        pool = [p for p in pool if p["brand"].lower() == brand.lower()]
    if tier:
        pool = [p for p in pool if p["tier"].lower() == tier.lower()]
    if not pool:
        raise SystemExit(f"No GPU profiles match brand={brand} tier={tier}")
    return random.choice(pool) if (is_random or not profile_id) else pool[0]


def write_display_profile(disp: str, prof: dict) -> Path:
    p = cfg_path(disp)
    lines = [
        f"PROFILE_ID={prof['id']}",
        f"VENDOR={prof['vendor']}",
        f"RENDERER={prof['renderer']}",
        f"MAX_TEXTURE_SIZE={prof.get('max_texture_size', 16384)}",
        f"MAX_VIEWPORT_DIM={prof.get('max_viewport_dim', 16384)}",
        f"MAX_RENDERBUFFER_SIZE={prof.get('max_renderbuffer_size', 16384)}",
        f"MAX_CUBE_MAP_TEXTURE_SIZE={prof.get('max_cube_map_texture_size', 16384)}",
        f"MAX_VERTEX_ATTRIBS={prof.get('max_vertex_attribs', 16)}",
        f"MAX_TEXTURE_IMAGE_UNITS={prof.get('max_texture_image_units', 32)}",
        f"MAX_COMBINED_TEXTURE_IMAGE_UNITS={prof.get('max_combined_texture_image_units', 192)}",
    ]
    p.write_text("\n".join(lines) + "\n")
    return p


def respawn_gpu_for_display(disp: str) -> list[int]:
    killed = []
    want_cfg = f"VOIDGPU_CONFIG={cfg_path(disp)}"
    want_disp = f"DISPLAY={disp}"
    for env_file in glob.glob("/proc/[0-9]*/environ"):
        pid = int(env_file.split("/")[2])
        try:
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "ignore")
            if "--type=gpu-process" not in cmd:
                continue
            env_raw = Path(env_file).read_bytes().decode("utf-8", "ignore").split("\x00")
            if want_disp in env_raw or want_cfg in env_raw:
                os.kill(pid, signal.SIGTERM)
                killed.append(pid)
        except Exception:
            continue
    return killed


def build_launch_env(disp: str, so_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["DISPLAY"] = disp
    prev = env.get("LD_PRELOAD", "").strip()
    env["LD_PRELOAD"] = f"{so_path}:{prev}" if prev else str(so_path)
    env["VOIDGPU_CONFIG"] = str(cfg_path(disp))
    return env


def chrome_gpu_flags(backend: str = "weston") -> list[str]:
    if backend == "weston":
        return [
            "--ozone-platform=wayland",
            "--use-gl=angle",
            "--use-angle=gl-egl",
            "--ignore-gpu-blocklist",
        ]
    return [
        "--use-gl=angle",
        "--use-angle=gl",
        "--ignore-gpu-blocklist",
    ]


def build_wayland_env(sock: str, so_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env["WAYLAND_DISPLAY"] = sock
    env.pop("DISPLAY", None)
    prev = env.get("LD_PRELOAD", "").strip()
    env["LD_PRELOAD"] = f"{so_path}:{prev}" if prev else str(so_path)
    env["VOIDGPU_CONFIG"] = str(cfg_path(sock))
    return env


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome virtual-display GPU allocator & live switcher")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List available GPU profiles")
    p_list.add_argument("--brand")
    p_list.add_argument("--tier")

    for name in ("assign", "switch"):
        p_as = sub.add_parser(name, help="Assign or live-switch a GPU profile for a display")
        p_as.add_argument("display", help="X11 display, e.g. :98 or :99")
        p_as.add_argument("--profile", help="Profile ID from profiles.json")
        p_as.add_argument("--brand", help="Filter by brand (nvidia|amd|intel)")
        p_as.add_argument("--tier", help="Filter by tier (high|mid|entry)")
        p_as.add_argument("--random", action="store_true", help="Pick randomly from matching pool")
        p_as.add_argument("--custom", nargs=2, metavar=("VENDOR", "RENDERER"), help="Custom vendor + renderer")
        p_as.add_argument("--no-respawn", action="store_true", help="Do not respawn active Chrome GPU process")

    p_st = sub.add_parser("status", help="Show active display GPU assignments")
    p_st.add_argument("display", nargs="?")

    sub.add_parser("build", help="Compile libvoidgpu.so")

    args = ap.parse_args()
    if args.cmd == "build":
        so = ensure_so()
        print(f"BUILT: {so}")
        return 0

    profiles = load_profiles()
    if args.cmd == "list":
        for p in profiles:
            if args.brand and p["brand"] != args.brand.lower():
                continue
            if args.tier and p["tier"] != args.tier.lower():
                continue
            print(f"{p['id']:22s} [{p['brand']:6s}/{p['tier']:5s}] {p['vendor']} | {p['renderer']}")
        return 0

    if args.cmd == "status":
        files = [cfg_path(args.display)] if args.display else sorted(cfg_dir().glob("*.env"))
        for f in files:
            if f.exists():
                print(f"=== {f.name} ===")
                print(f.read_text().strip())
        return 0

    if args.cmd in ("assign", "switch"):
        ensure_so()
        cv, cr = (args.custom[0], args.custom[1]) if args.custom else (None, None)
        prof = select_profile(profiles, args.profile, args.brand, args.tier, cv, cr, args.random)
        p = write_display_profile(args.display, prof)
        respawned = [] if (args.cmd == "assign" or args.no_respawn) else respawn_gpu_for_display(args.display)
        print(json.dumps({
            "display": args.display,
            "config": str(p),
            "profile": prof["id"],
            "vendor": prof["vendor"],
            "renderer": prof["renderer"],
            "respawned_gpu_pids": respawned,
        }, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
