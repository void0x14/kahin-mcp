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
import time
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
            ["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", str(SRC_PATH), "-o", str(SO_PATH), "-ldl", "-pthread"],
            check=True,
        )
    return SO_PATH


def load_profiles() -> list[dict]:
    return json.loads(PROFILES_PATH.read_text())["profiles"]


def select_profile(profiles: list[dict], profile_id: str | None, brand: str | None, tier: str | None,
                   custom_vendor: str | None, custom_renderer: str | None, is_random: bool,
                   form: str | None = None, search: str | None = None, year_min: int | None = None) -> dict:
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
            "max_3d_texture_size": 2048,
            "max_array_texture_layers": 2048,
            "max_samples": 8,
            "max_color_attachments": 8,
            "max_draw_buffers": 8,
            "max_vertex_attribs": 16,
            "max_texture_image_units": 32,
            "max_vertex_texture_image_units": 32,
            "max_combined_texture_image_units": 192,
            "max_vertex_uniform_vectors": 4096,
            "max_fragment_uniform_vectors": 4096,
            "max_varying_vectors": 31,
            "max_uniform_buffer_bindings": 72,
            "max_uniform_block_size": 65536,
            "max_vertex_uniform_blocks": 12,
            "max_fragment_uniform_blocks": 12,
            "max_combined_uniform_blocks": 60,
            "max_point_size": 2047,
            "max_line_width": 8.0,
            "max_anisotropy": 16.0,
        }
    if profile_id:
        for p in profiles:
            if p["id"] == profile_id:
                return p
        # Fallback: substring match on id/name
        q = profile_id.lower()
        for p in profiles:
            if q in p["id"] or q in p.get("name", "").lower():
                return p
        raise SystemExit(f"Unknown GPU profile: {profile_id}")
    pool = profiles
    if brand:
        pool = [p for p in pool if p["brand"].lower() == brand.lower()]
    if tier:
        pool = [p for p in pool if p.get("tier", "").lower() == tier.lower()]
    if form:
        pool = [p for p in pool if p.get("form", "").lower() == form.lower()]
    if search:
        q = search.lower()
        pool = [p for p in pool if q in p["id"] or q in p.get("name", "").lower() or q in p.get("renderer", "").lower() or q in p.get("chip", "").lower()]
    if year_min is not None:
        pool = [p for p in pool if p.get("year", 0) >= year_min]
    elif is_random and not search:
        modern = [p for p in pool if p.get("consumer_webgl2", False)]
        if modern:
            pool = modern
    if not pool:
        raise SystemExit(f"No GPU profiles match filters (brand={brand}, tier={tier}, form={form}, search={search}, year_min={year_min})")
    return random.choice(pool) if (is_random or not profile_id) else pool[0]


def write_display_profile(disp: str, prof: dict, seed: int | None = None) -> tuple[Path, int]:
    p = cfg_path(disp)
    if seed is None:
        seed = random.SystemRandom().randint(1, (1 << 62) - 1)
    lines = [
        f"PROFILE_ID={prof['id']}",
        f"VENDOR={prof['vendor']}",
        f"RENDERER={prof['renderer']}",
        f"SEED={seed}",
        f"MAX_TEXTURE_SIZE={prof.get('max_texture_size', 16384)}",
        f"MAX_VIEWPORT_DIM={prof.get('max_viewport_dim', 16384)}",
        f"MAX_RENDERBUFFER_SIZE={prof.get('max_renderbuffer_size', 16384)}",
        f"MAX_CUBE_MAP_TEXTURE_SIZE={prof.get('max_cube_map_texture_size', 16384)}",
        f"MAX_3D_TEXTURE_SIZE={prof.get('max_3d_texture_size', 2048)}",
        f"MAX_ARRAY_TEXTURE_LAYERS={prof.get('max_array_texture_layers', 2048)}",
        f"MAX_SAMPLES={prof.get('max_samples', 8)}",
        f"MAX_COLOR_ATTACHMENTS={prof.get('max_color_attachments', 8)}",
        f"MAX_DRAW_BUFFERS={prof.get('max_draw_buffers', 8)}",
        f"MAX_VERTEX_ATTRIBS={prof.get('max_vertex_attribs', 16)}",
        f"MAX_TEXTURE_IMAGE_UNITS={prof.get('max_texture_image_units', 32)}",
        f"MAX_VERTEX_TEXTURE_IMAGE_UNITS={prof.get('max_vertex_texture_image_units', 32)}",
        f"MAX_COMBINED_TEXTURE_IMAGE_UNITS={prof.get('max_combined_texture_image_units', 192)}",
        f"MAX_VERTEX_UNIFORM_VECTORS={prof.get('max_vertex_uniform_vectors', 4096)}",
        f"MAX_FRAGMENT_UNIFORM_VECTORS={prof.get('max_fragment_uniform_vectors', 4096)}",
        f"MAX_VARYING_VECTORS={prof.get('max_varying_vectors', 31)}",
        f"MAX_UNIFORM_BUFFER_BINDINGS={prof.get('max_uniform_buffer_bindings', 72)}",
        f"MAX_UNIFORM_BLOCK_SIZE={prof.get('max_uniform_block_size', 65536)}",
        f"MAX_VERTEX_UNIFORM_BLOCKS={prof.get('max_vertex_uniform_blocks', 12)}",
        f"MAX_FRAGMENT_UNIFORM_BLOCKS={prof.get('max_fragment_uniform_blocks', 12)}",
        f"MAX_COMBINED_UNIFORM_BLOCKS={prof.get('max_combined_uniform_blocks', 60)}",
        f"MAX_POINT_SIZE={prof.get('max_point_size', 2047)}",
        f"MAX_LINE_WIDTH={prof.get('max_line_width', 8.0)}",
        f"MAX_ANISOTROPY={prof.get('max_anisotropy', 16.0)}",
    ]
    p.write_text("\n".join(lines) + "\n")
    return p, seed


def respawn_gpu_for_display(disp: str) -> list[int]:
    killed = []
    pid_file = Path(f"{cfg_path(disp)}.pid")
    if pid_file.exists():
        try:
            pid = int(pid_file.read_text().strip())
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "ignore")
            if "--type=gpu-process" in cmd:
                os.kill(pid, signal.SIGTERM)
                killed.append(pid)
                return killed
        except Exception:
            pass
    want_cfg = f"VOIDGPU_CONFIG={cfg_path(disp)}"
    want_disp = f"DISPLAY={disp}"
    want_wl = f"WAYLAND_DISPLAY={disp}"
    targets = {want_disp, want_wl, want_cfg}
    for cm in glob.glob("/proc/[0-9]*/cmdline"):
        pid = int(cm.split("/")[2])
        try:
            cmd = Path(cm).read_bytes().decode("utf-8", "ignore")
            if "--type=gpu-process" not in cmd:
                continue
            envs = set()
            cur = pid
            for _ in range(4):
                if cur <= 1:
                    break
                try:
                    envs |= set(Path(f"/proc/{cur}/environ").read_bytes().decode("utf-8", "ignore").split("\x00"))
                    if envs & targets:
                        break
                except Exception:
                    pass
                try:
                    st = Path(f"/proc/{cur}/status").read_text(errors="ignore")
                    nxt = 0
                    for line in st.splitlines():
                        if line.startswith("PPid:"):
                            nxt = int(line.split()[1])
                            break
                    cur = nxt
                except Exception:
                    break
            if envs & targets:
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


def build_wayland_env(sock: str, so_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env["WAYLAND_DISPLAY"] = sock
    env.pop("DISPLAY", None)
    prev = env.get("LD_PRELOAD", "").strip()
    env["LD_PRELOAD"] = f"{so_path}:{prev}" if prev else str(so_path)
    env["VOIDGPU_CONFIG"] = str(cfg_path(sock))
    return env


def chrome_gpu_flags(backend: str = "weston-x11") -> list[str]:
    if backend == "weston":
        return [
            "--ozone-platform=wayland",
            "--use-gl=angle",
            "--use-angle=gl-egl",
            "--ignore-gpu-blocklist",
            "--disable-gpu-process-crash-limit",
        ]
    if backend == "weston-x11":
        return [
            "--use-gl=angle",
            "--use-angle=gl-egl",
            "--ignore-gpu-blocklist",
            "--disable-gpu-process-crash-limit",
        ]
    return [
        "--use-gl=angle",
        "--use-angle=gl",
        "--ignore-gpu-blocklist",
        "--disable-gpu-process-crash-limit",
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome hardware-GPU virtual display & live profile manager")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List available GPU profiles (3,203 TechPowerUp GPUs)")
    p_list.add_argument("--brand")
    p_list.add_argument("--tier")
    p_list.add_argument("--form")
    p_list.add_argument("--search")
    p_list.add_argument("--year-min", type=int, default=None)
    p_list.add_argument("--limit", type=int, default=40, help="Max rows to print (0 = all)")

    for name in ("assign", "switch"):
        p_as = sub.add_parser(name, help="Assign or live-switch a GPU profile for a display")
        p_as.add_argument("display", help="Display/socket name, e.g. vc-01 or :98")
        p_as.add_argument("--profile", help="Profile ID or substring from profiles.json")
        p_as.add_argument("--brand", help="Filter by brand (nvidia|amd|intel|ati|...)")
        p_as.add_argument("--tier", help="Filter by tier (high|mid|entry)")
        p_as.add_argument("--form", help="Filter by form (desktop|laptop|igpu)")
        p_as.add_argument("--search", help="Substring search across name/chip/renderer")
        p_as.add_argument("--year-min", type=int, default=None, help="Minimum release year (0 = all 1986-2026)")
        p_as.add_argument("--random", action="store_true", help="Pick randomly from matching pool")
        p_as.add_argument("--custom", nargs=2, metavar=("VENDOR", "RENDERER"), help="Custom vendor + renderer")
        p_as.add_argument("--seed", type=int, default=None, help="Deterministic WebGL pixel seed (0=off, omit=unique)")
        p_as.add_argument("--no-respawn", action="store_true", help="Do not respawn active Chrome GPU process")

    p_st = sub.add_parser("status", help="Show active display GPU assignments")
    p_st.add_argument("display", nargs="?")

    p_ln = sub.add_parser("launch", help="Launch hardware-GPU virtual display (weston --xwayland /dev/dri/renderD128) + VoidChrome")
    p_ln.add_argument("display", help="Virtual display/socket name, e.g. vc-01 (weston-x11/weston) or :98 (xvfb)")
    p_ln.add_argument("--backend", choices=["weston-x11", "weston", "xvfb"], default="weston-x11", help="Default: weston-x11 (real hardware GPU + X11 core pointer)")
    p_ln.add_argument("--profile", help="GPU profile ID or substring")
    p_ln.add_argument("--brand", help="Filter by brand (nvidia|amd|intel|ati|...)")
    p_ln.add_argument("--tier", help="Filter by tier (high|mid|entry)")
    p_ln.add_argument("--form", help="Filter by form (desktop|laptop|igpu)")
    p_ln.add_argument("--search", help="Substring search across name/chip/renderer")
    p_ln.add_argument("--year-min", type=int, default=None, help="Minimum release year (0 = all 1986-2026)")
    p_ln.add_argument("--random", action="store_true", help="Pick random GPU profile")
    p_ln.add_argument("--custom", nargs=2, metavar=("VENDOR", "RENDERER"))
    p_ln.add_argument("--seed", type=int, default=None, help="Deterministic WebGL pixel seed (0=off, omit=unique)")
    p_ln.add_argument("--user-data-dir", default=None, help="Chrome profile dir (default: /tmp/voidgpu-<display>)")
    p_ln.add_argument("--port", type=int, default=None, help="Explicit CDP port (default: 9222 via channel.json)")
    p_ln.add_argument("--binary", default="/opt/google/chrome/chrome", help="Chrome binary path")
    p_ln.add_argument("--url", default="about:blank")
    p_ln.add_argument("--width", type=int, default=1920)
    p_ln.add_argument("--height", type=int, default=1080)

    sub.add_parser("build", help="Compile libvoidgpu.so")

    args = ap.parse_args()
    if args.cmd == "build":
        so = ensure_so()
        print(f"BUILT: {so}")
        return 0

    profiles = load_profiles()
    if args.cmd == "list":
        matched = []
        for p in profiles:
            if args.brand and p["brand"] != args.brand.lower():
                continue
            if args.tier and p.get("tier") != args.tier.lower():
                continue
            if args.form and p.get("form") != args.form.lower():
                continue
            if args.year_min is not None and p.get("year", 0) < args.year_min:
                continue
            if args.search:
                q = args.search.lower()
                if q not in p["id"] and q not in p.get("name", "").lower() and q not in p.get("renderer", "").lower():
                    continue
            matched.append(p)
        print(f"Total matching: {len(matched)} / {len(profiles)} (TechPowerUp DB)")
        shown = matched if args.limit == 0 else matched[:args.limit]
        for p in shown:
            print(f"{p['id']:36s} [{p['brand']:6s}/{p.get('form','?'):7s}/{p.get('tier','?'):5s}/{p.get('year',0):4d}] {p['vendor']} | {p['renderer']}")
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
        prof = select_profile(profiles, args.profile, args.brand, args.tier, cv, cr, args.random,
                              form=args.form, search=args.search, year_min=args.year_min)
        p, seed = write_display_profile(args.display, prof, args.seed)
        respawned = [] if (args.cmd == "assign" or args.no_respawn) else respawn_gpu_for_display(args.display)
        print(json.dumps({
            "display": args.display,
            "config": str(p),
            "profile": prof["id"],
            "vendor": prof["vendor"],
            "renderer": prof["renderer"],
            "year": prof.get("year", 0),
            "seed": seed,
            "respawned_gpu_pids": respawned,
        }, indent=2))
        return 0

    if args.cmd == "launch":
        so = ensure_so()
        cv, cr = (args.custom[0], args.custom[1]) if args.custom else (None, None)
        prof = select_profile(profiles, args.profile, args.brand, args.tier, cv, cr, args.random or not args.profile,
                              form=args.form, search=args.search, year_min=args.year_min)
        cfg, seed = write_display_profile(args.display, prof, args.seed)
        user_data_dir = args.user_data_dir or f"/tmp/voidgpu-{re.sub(r'[^A-Za-z0-9_.-]+', '_', args.display)}"
        Path(user_data_dir).mkdir(parents=True, exist_ok=True)
        x_disp = None
        if args.backend == "weston-x11":
            rt = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
            w_env = os.environ.copy()
            w_env["XDG_RUNTIME_DIR"] = rt
            before = set(glob.glob("/tmp/.X11-unix/X*"))
            w = subprocess.Popen(
                ["weston", "--backend=headless-backend.so", f"--width={args.width}", f"--height={args.height}", f"--socket={args.display}", "--xwayland"],
                env=w_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for _ in range(30):
                after = set(glob.glob("/tmp/.X11-unix/X*"))
                diff = sorted(after - before)
                if diff:
                    x_disp = ":" + diff[0].split("/tmp/.X11-unix/X", 1)[1]
                    break
                time.sleep(0.1)
            if not x_disp:
                w.terminate()
                raise SystemExit("weston --xwayland did not create an X11 display")
            env = build_launch_env(x_disp, so)
            env["VOIDGPU_CONFIG"] = str(cfg)
        elif args.backend == "weston":
            rt = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
            w_env = os.environ.copy()
            w_env["XDG_RUNTIME_DIR"] = rt
            w = subprocess.Popen(
                ["weston", "--backend=headless-backend.so", f"--width={args.width}", f"--height={args.height}", f"--socket={args.display}"],
                env=w_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(0.6)
            env = build_wayland_env(args.display, so)
        else:
            w = subprocess.Popen(
                ["Xvfb", args.display, "-screen", "0", f"{args.width}x{args.height}x24", "+extension", "GLX", "+render", "-noreset"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(0.5)
            env = build_launch_env(args.display, so)
        port_flag = [f"--remote-debugging-port={args.port}"] if args.port is not None else []
        c = subprocess.Popen(
            [args.binary, f"--user-data-dir={user_data_dir}", "--no-first-run", "--no-default-browser-check",
             "--password-store=basic",
             f"--window-size={min(args.width, 1440)},{min(args.height, 900)}"] + port_flag + chrome_gpu_flags(args.backend) + [args.url],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        print(json.dumps({
            "backend": args.backend, "display": args.display, "x11_display": x_disp, "display_pid": w.pid, "chrome_pid": c.pid,
            "port": args.port or 9222, "user_data_dir": user_data_dir,
            "profile": prof["id"], "vendor": prof["vendor"], "renderer": prof["renderer"], "seed": seed, "config": str(cfg),
        }, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
