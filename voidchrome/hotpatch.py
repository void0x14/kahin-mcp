#!/usr/bin/env python3
"""
VoidChrome Live Hot-Patcher (zero-restart apply / revert / update / sync).

Patches BOTH on-disk binary (atomic copy+replace to avoid ETXTBSY) AND every
running Chrome process matching the target executable (including `(deleted)`
inodes after an on-disk swap) via ELF PT_LOAD translation + SIGSTOP/SIGCONT
+ /proc/<pid>/mem.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import signal
import struct
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple


DEFAULT_BINARY = "/opt/google/chrome/chrome"
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PATCH_DIR = SCRIPT_DIR / "patches"


def resolve_versioned_patch_dir(binary_path: str, base_patch_dir: Path) -> Tuple[Optional[str], Path]:
    """Auto-detect Chrome version from ELF rodata and select patches/<version>/ if present."""
    if not base_patch_dir.is_dir():
        return None, base_patch_dir
    subdirs = [d for d in sorted(base_patch_dir.iterdir()) if d.is_dir() and any(d.glob("*.json"))]
    if not subdirs:
        return None, base_patch_dir
    # Read first 64 MiB (covers entire .rodata on Chrome 130-170) to match exact version string
    with open(binary_path, "rb") as f:
        head = f.read(64 * 1024 * 1024)
    for d in subdirs:
        needle = b"\x00" + d.name.encode("ascii", "ignore") + b"\x00"
        if needle in head:
            return d.name, d
    return None, base_patch_dir


def parse_elf_pt_load(binary_path: str) -> List[Tuple[int, int, int, int]]:
    """Return list of (p_offset, p_vaddr, p_filesz, p_flags) for PT_LOAD segments."""
    with open(binary_path, "rb") as f:
        ehdr = f.read(64)
        if ehdr[:4] != b"\x7fELF" or ehdr[4] != 2:
            raise ValueError(f"Not a 64-bit ELF: {binary_path}")
        e_phoff = struct.unpack_from("<Q", ehdr, 32)[0]
        e_phentsize = struct.unpack_from("<H", ehdr, 54)[0]
        e_phnum = struct.unpack_from("<H", ehdr, 56)[0]
        segs = []
        f.seek(e_phoff)
        for _ in range(e_phnum):
            ph = f.read(e_phentsize)
            p_type, p_flags, p_offset, p_vaddr, _p_paddr, p_filesz = struct.unpack_from(
                "<IIQQQQ", ph, 0
            )
            if p_type == 1:  # PT_LOAD
                segs.append((p_offset, p_vaddr, p_filesz, p_flags))
        return segs


def file_offset_to_vaddr(
    segs: List[Tuple[int, int, int, int]], file_offset: int
) -> Tuple[int, int]:
    """Translate ELF file offset -> (relative_vaddr, p_flags)."""
    for p_offset, p_vaddr, p_filesz, p_flags in segs:
        if p_offset <= file_offset < p_offset + p_filesz:
            return p_vaddr + (file_offset - p_offset), p_flags
    raise ValueError(f"File offset 0x{file_offset:x} not in any PT_LOAD segment")


def load_patches(specs: List[str], patch_dir: Path) -> List[Dict]:
    files: List[Path] = []
    for spec in specs:
        if spec == "all":
            files.extend(sorted(patch_dir.glob("*.json")))
        else:
            p = Path(spec)
            if not p.exists():
                p = patch_dir / spec
            if not p.exists() and not spec.endswith(".json"):
                p = patch_dir / f"{spec}.json"
            if not p.exists():
                raise FileNotFoundError(f"Patch file not found: {spec}")
            files.append(p)
    entries: List[Dict] = []
    seen = set()
    for fp in files:
        rp = fp.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        data = json.loads(rp.read_text(encoding="utf-8"))
        for idx, p in enumerate(data.get("patches", [])):
            raw_off = p.get("file_offset") or p.get("offset")
            if raw_off is None:
                raise KeyError(f"{fp.name}[{idx}]: missing file_offset/offset")
            off = int(raw_off, 16) if isinstance(raw_off, str) else int(raw_off)
            raw_old = p.get("original") or p.get("old") or p.get("expected")
            raw_new = p.get("replacement") or p.get("new") or p.get("patch") or p.get("patched")
            old_b = bytes.fromhex(raw_old.replace(" ", ""))
            new_b = bytes.fromhex(raw_new.replace(" ", ""))
            if len(old_b) != len(new_b):
                raise ValueError(f"{fp.name}[{idx}]: old/new length mismatch")
            entries.append(
                {
                    "file": fp.name,
                    "index": idx,
                    "file_offset": off,
                    "va_doc": p.get("va", ""),
                    "old": old_b,
                    "new": new_b,
                    "description": p.get("description", ""),
                }
            )
    return entries


def find_target_pids(binary_path: str, only_pids: Optional[List[int]] = None) -> List[int]:
    """Find all running PIDs whose /proc/<pid>/exe or mapped shared library matches binary_path."""
    norm = os.path.realpath(binary_path)
    prefixes = {binary_path, norm, f"{binary_path} (deleted)", f"{norm} (deleted)"}
    is_shared_lib = ".so" in os.path.basename(norm)
    pids: List[int] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        if only_pids is not None and pid not in only_pids:
            continue
        try:
            exe = os.readlink(f"/proc/{pid}/exe")
        except OSError:
            continue
        if exe in prefixes:
            pids.append(pid)
            continue
        if is_shared_lib and find_elf_base(pid, binary_path) is not None:
            pids.append(pid)
    return sorted(pids)


def find_elf_base(pid: int, binary_path: str) -> Optional[int]:
    """Find base virtual address of binary_path mapping (offset 0) in /proc/<pid>/maps."""
    norm = os.path.realpath(binary_path)
    targets = {binary_path, norm, f"{binary_path} (deleted)", f"{norm} (deleted)"}
    try:
        with open(f"/proc/{pid}/maps", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split(None, 5)
                if len(parts) < 6:
                    continue
                addr_range, _perms, offset_hex, _dev, _inode, path = parts
                if offset_hex == "00000000" and path.strip() in targets:
                    return int(addr_range.split("-")[0], 16)
    except OSError:
        return None
    return None


def wait_threads_stopped(pid: int, timeout_s: float = 0.5) -> bool:
    deadline = time.monotonic() + timeout_s
    task_dir = f"/proc/{pid}/task"
    while time.monotonic() < deadline:
        try:
            tids = os.listdir(task_dir)
        except OSError:
            return False
        all_stopped = True
        for tid in tids:
            try:
                stat = Path(f"{task_dir}/{tid}/stat").read_text()
                # state is the char right after the last ')'
                state = stat[stat.rfind(")") + 2]
                if state not in ("T", "t", "Z"):
                    all_stopped = False
                    break
            except OSError:
                continue
        if all_stopped:
            return True
        time.sleep(0.002)
    return False


def live_patch_pid(
    pid: int,
    binary_path: str,
    segs: List[Tuple[int, int, int, int]],
    entries: List[Dict],
    mode: str,  # "apply" | "revert" | "status"
    force_update: bool = False,
) -> Dict[str, int]:
    base = find_elf_base(pid, binary_path)
    if base is None:
        return {"skipped_no_map": 1}

    counts = {
        "applied": 0,
        "reverted": 0,
        "already": 0,
        "original": 0,
        "mismatch": 0,
        "errors": 0,
    }

    mem_flags = os.O_RDONLY if mode == "status" else os.O_RDWR
    try:
        fd = os.open(f"/proc/{pid}/mem", mem_flags)
    except OSError as exc:
        print(f"  [ERR] pid={pid}: cannot open /proc/{pid}/mem: {exc}", file=sys.stderr)
        counts["errors"] += 1
        return counts

    stopped = False
    try:
        # First pass (read-only): determine what actually needs writing
        todo: List[Tuple[int, bytes, bytes, Dict]] = []
        for e in entries:
            vrel, _pflags = file_offset_to_vaddr(segs, e["file_offset"])
            vaddr = base + vrel
            cur = os.pread(fd, len(e["old"]), vaddr)
            if mode == "status":
                if cur == e["new"]:
                    counts["already"] += 1
                elif cur == e["old"]:
                    counts["original"] += 1
                else:
                    counts["mismatch"] += 1
            elif mode == "apply":
                if cur == e["new"]:
                    counts["already"] += 1
                elif cur == e["old"] or force_update:
                    todo.append((vaddr, cur, e["new"], e))
                else:
                    counts["mismatch"] += 1
                    print(
                        f"  [MISMATCH] pid={pid} {e['file']}[{e['index']}] @0x{vaddr:x}: "
                        f"live={cur.hex()} expected_old={e['old'].hex()}",
                        file=sys.stderr,
                    )
            elif mode == "revert":
                if cur == e["old"]:
                    counts["already"] += 1
                elif cur == e["new"] or force_update:
                    todo.append((vaddr, cur, e["old"], e))
                else:
                    counts["mismatch"] += 1
                    print(
                        f"  [MISMATCH] pid={pid} {e['file']}[{e['index']}] @0x{vaddr:x}: "
                        f"live={cur.hex()} expected_new={e['new'].hex()}",
                        file=sys.stderr,
                    )

        if todo:
            os.kill(pid, signal.SIGSTOP)
            stopped = True
            wait_threads_stopped(pid, timeout_s=0.5)
            for vaddr, _cur, target_bytes, e in todo:
                written = os.pwrite(fd, target_bytes, vaddr)
                if written != len(target_bytes):
                    counts["errors"] += 1
                    continue
                verify = os.pread(fd, len(target_bytes), vaddr)
                if verify != target_bytes:
                    counts["errors"] += 1
                else:
                    if mode == "apply":
                        counts["applied"] += 1
                    else:
                        counts["reverted"] += 1
    except OSError as exc:
        print(f"  [ERR] pid={pid}: {exc}", file=sys.stderr)
        counts["errors"] += 1
    finally:
        if stopped:
            try:
                os.kill(pid, signal.SIGCONT)
            except OSError:
                pass
        os.close(fd)

    return counts


def disk_patch_binary(
    binary_path: str, entries: List[Dict], mode: str, force_update: bool = False
) -> Dict[str, int]:
    """Patch binary on disk atomically (copy -> patch -> fsync -> os.replace)."""
    counts = {
        "applied": 0,
        "reverted": 0,
        "already": 0,
        "original": 0,
        "mismatch": 0,
    }
    p = Path(binary_path)
    data = bytearray(p.read_bytes())
    changed = False

    for e in entries:
        off = e["file_offset"]
        n = len(e["old"])
        cur = bytes(data[off : off + n])
        if mode == "status":
            if cur == e["new"]:
                counts["already"] += 1
            elif cur == e["old"]:
                counts["original"] += 1
            else:
                counts["mismatch"] += 1
        elif mode == "apply":
            if cur == e["new"]:
                counts["already"] += 1
            elif cur == e["old"] or force_update:
                data[off : off + n] = e["new"]
                counts["applied"] += 1
                changed = True
            else:
                counts["mismatch"] += 1
        elif mode == "revert":
            if cur == e["old"]:
                counts["already"] += 1
            elif cur == e["new"] or force_update:
                data[off : off + n] = e["old"]
                counts["reverted"] += 1
                changed = True
            else:
                counts["mismatch"] += 1

    if changed and mode in ("apply", "revert"):
        st = os.stat(binary_path)
        tmp = f"{binary_path}.hotpatch.tmp.{os.getpid()}"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, st.st_mode & 0o7777)
        os.chown(tmp, st.st_uid, st.st_gid)
        os.replace(tmp, binary_path)
    return counts


def main() -> int:
    ap = argparse.ArgumentParser(
        description="VoidChrome zero-restart live hot-patcher (disk + running PIDs)"
    )
    ap.add_argument("action", choices=["apply", "revert", "status"])
    ap.add_argument(
        "patches",
        nargs="+",
        help="Patch json file(s) (e.g. stealth.json, patches/stealth.json, or 'all')",
    )
    ap.add_argument("--binary", default=DEFAULT_BINARY, help="Target Chrome binary path")
    ap.add_argument(
        "--patch-dir", default=str(DEFAULT_PATCH_DIR), help="Directory containing patch JSONs"
    )
    ap.add_argument(
        "--live-only", action="store_true", help="Only patch running PIDs (skip disk)"
    )
    ap.add_argument(
        "--disk-only", action="store_true", help="Only patch disk binary (skip running PIDs)"
    )
    ap.add_argument(
        "--pid",
        type=int,
        action="append",
        help="Restrict live hot-patching to specific PID(s)",
    )
    ap.add_argument(
        "--force-update",
        action="store_true",
        help="Overwrite live/disk bytes even if they differ from old/new (for patch updates)",
    )
    args = ap.parse_args()

    base_dir = Path(args.patch_dir)
    if args.patch_dir == str(DEFAULT_PATCH_DIR):
        det_ver, resolved_dir = resolve_versioned_patch_dir(args.binary, base_dir)
    else:
        det_ver, resolved_dir = None, base_dir
    if det_ver:
        print(f"[VERSION] {args.binary} -> {det_ver} (patch_dir={resolved_dir})")
    entries = load_patches(args.patches, resolved_dir)
    segs = parse_elf_pt_load(args.binary)

    if not args.live_only:
        d_res = disk_patch_binary(
            args.binary, entries, args.action, force_update=args.force_update
        )
        print(f"[DISK] {args.binary}: {d_res}")

    if not args.disk_only:
        pids = find_target_pids(args.binary, only_pids=args.pid)
        if not pids:
            print(f"[LIVE] No running processes matched {args.binary}")
        else:
            totals: Dict[str, int] = {}
            for pid in pids:
                res = live_patch_pid(
                    pid,
                    args.binary,
                    segs,
                    entries,
                    args.action,
                    force_update=args.force_update,
                )
                for k, v in res.items():
                    totals[k] = totals.get(k, 0) + v
            print(f"[LIVE] {len(pids)} process(es) ({pids[0]}..{pids[-1]}): {totals}")
            if totals.get("errors", 0) > 0:
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
