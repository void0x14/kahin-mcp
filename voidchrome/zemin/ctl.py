#!/usr/bin/env python3
"""Build, live process sync, status, and atomic revert controller for VoidChrome zemin."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time

ZEMIN_DIR = Path(__file__).resolve().parent
VOIDCHROME_DIR = ZEMIN_DIR.parent
HOTPATCH_PY = VOIDCHROME_DIR / "hotpatch.py"
DEFAULT_BINARY = "/opt/google/chrome/chrome"
REPAIR_PROMPT_PATH = ZEMIN_DIR / "AI_REPAIR_PROMPT.md"
DEFAULT_CAPABILITY_SRC = ZEMIN_DIR / "TamOtonomCaptchaSolver.cc"
WHO_LINK_PY = VOIDCHROME_DIR / "who_using_chrome" / "who_link.py"
WHO_HDR_OFF = 0x11200800
WHO_MAGIC = b"WHOUSE02"


def foreign_appended_active(binary: Path) -> bool:
    """True when a foreign native module (e.g. WhoUsingChromePenceresi) is appended after zemin."""
    try:
        with binary.open("rb") as f:
            f.seek(WHO_HDR_OFF)
            return f.read(8) == WHO_MAGIC
    except OSError:
        return False


def detach_foreign_appended(binary: Path) -> bool:
    """Restore + truncate an appended foreign module before zemin rebuild/truncation."""
    if not foreign_appended_active(binary) or not WHO_LINK_PY.is_file():
        return False
    subprocess.run([sys.executable, str(WHO_LINK_PY), "revert", "--binary", str(binary)], check=True)
    return True


def attach_foreign_appended(binary: Path) -> bool:
    if not WHO_LINK_PY.is_file():
        return False
    subprocess.run([sys.executable, str(WHO_LINK_PY), "apply", "--binary", str(binary)], check=True)
    return True

ZEMIN_BLOB_MAGIC = b"ZEMINv01"
PT_LOAD = 1
PT_PHDR = 6

PTRACE_PEEKTEXT = 1
PTRACE_GETREGS = 12
PTRACE_SETREGS = 13
PTRACE_SYSCALL = 24
PTRACE_DETACH = 17
PTRACE_SEIZE = 0x4206
PTRACE_INTERRUPT = 0x4207

SYS_MMAP = 9
SYS_MPROTECT = 10
PROT_READ = 0x1
PROT_WRITE = 0x2
PROT_EXEC = 0x4
MAP_PRIVATE = 0x02
MAP_ANONYMOUS = 0x20
MAP_FIXED_NOREPLACE = 0x100000


class UserRegsStruct(ctypes.Structure):
    _fields_ = [
        ("r15", ctypes.c_ulonglong),
        ("r14", ctypes.c_ulonglong),
        ("r13", ctypes.c_ulonglong),
        ("r12", ctypes.c_ulonglong),
        ("rbp", ctypes.c_ulonglong),
        ("rbx", ctypes.c_ulonglong),
        ("r11", ctypes.c_ulonglong),
        ("r10", ctypes.c_ulonglong),
        ("r9", ctypes.c_ulonglong),
        ("r8", ctypes.c_ulonglong),
        ("rax", ctypes.c_ulonglong),
        ("rcx", ctypes.c_ulonglong),
        ("rdx", ctypes.c_ulonglong),
        ("rsi", ctypes.c_ulonglong),
        ("rdi", ctypes.c_ulonglong),
        ("orig_rax", ctypes.c_ulonglong),
        ("rip", ctypes.c_ulonglong),
        ("cs", ctypes.c_ulonglong),
        ("eflags", ctypes.c_ulonglong),
        ("rsp", ctypes.c_ulonglong),
        ("ss", ctypes.c_ulonglong),
        ("fs_base", ctypes.c_ulonglong),
        ("gs_base", ctypes.c_ulonglong),
        ("ds", ctypes.c_ulonglong),
        ("es", ctypes.c_ulonglong),
        ("fs", ctypes.c_ulonglong),
        ("gs", ctypes.c_ulonglong),
    ]


def align_up(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def parse_pt_load(binary: Path) -> list[tuple[int, int, int, int]]:
    with binary.open("rb") as f:
        ehdr = f.read(64)
        if ehdr[:4] != b"\x7fELF" or ehdr[4] != 2:
            raise ValueError(f"Not an ELF64 binary: {binary}")
        e_phoff = struct.unpack_from("<Q", ehdr, 32)[0]
        e_phentsize = struct.unpack_from("<H", ehdr, 54)[0]
        e_phnum = struct.unpack_from("<H", ehdr, 56)[0]
        segs: list[tuple[int, int, int, int]] = []
        f.seek(e_phoff)
        for _ in range(e_phnum):
            ph = f.read(e_phentsize)
            p_type, p_flags, p_off, p_vaddr, _p_paddr, p_filesz = struct.unpack_from("<IIQQQQ", ph, 0)
            if p_type == PT_LOAD:
                segs.append((p_off, p_vaddr, p_filesz, p_flags))
        return segs


def file_off_to_va(segs: list[tuple[int, int, int, int]], file_off: int) -> int:
    for p_off, p_va, p_filesz, _pf in segs:
        if p_off <= file_off < p_off + p_filesz:
            return p_va + (file_off - p_off)
    raise ValueError(f"File offset 0x{file_off:x} outside PT_LOAD")


def read_zemin_header(binary: Path) -> dict | None:
    if not binary.is_file() or binary.stat().st_size < 64:
        return None
    with binary.open("rb") as f:
        ehdr = f.read(64)
        if ehdr[:4] != b"\x7fELF" or ehdr[4] != 2:
            return None
        e_phoff = struct.unpack_from("<Q", ehdr, 32)[0]
        e_phentsize = struct.unpack_from("<H", ehdr, 54)[0]
        e_phnum = struct.unpack_from("<H", ehdr, 56)[0]
        cand_offs = [0x11000800]
        if e_phoff + e_phnum * e_phentsize <= binary.stat().st_size:
            f.seek(e_phoff)
            for _ in range(e_phnum):
                ph = f.read(e_phentsize)
                p_type, _pf, p_off = struct.unpack_from("<IIQ", ph, 0)
                if p_type == PT_PHDR:
                    cand_offs.insert(0, p_off + 0x800)
                    break
        raw = b""
        for hdr_off in cand_offs:
            if hdr_off + 144 <= binary.stat().st_size:
                f.seek(hdr_off)
                probe = f.read(144)
                if len(probe) == 144 and probe[:8] == ZEMIN_BLOB_MAGIC:
                    raw = probe
                    break
        if not raw:
            return None

    abi_ver, flags = struct.unpack_from("<II", raw, 8)
    build_id = raw[16:36].hex()
    ver_str = raw[36:64].split(b"\x00", 1)[0].decode("ascii", "ignore")
    (
        orig_file_size,
        orig_phoff,
        orig_phnum,
        stub_count,
        stub_table_rva,
        payload_off,
        payload_sz,
        rx_va,
        rx_size,
        rw_va,
        rw_filesz,
        rw_memsz,
    ) = struct.unpack_from("<QQHHIQQQQQQQ", raw, 64)
    return {
        "abi_version": abi_ver,
        "flags": flags,
        "build_id": build_id,
        "chrome_version": ver_str,
        "orig_file_size": orig_file_size,
        "orig_phoff": orig_phoff,
        "orig_phnum": orig_phnum,
        "stub_count": stub_count,
        "stub_table_rva": stub_table_rva,
        "payload_file_offset": payload_off,
        "payload_byte_size": payload_sz,
        "rx_va": rx_va,
        "rx_size": rx_size,
        "rw_va": rw_va,
        "rw_filesz": rw_filesz,
        "rw_memsz": rw_memsz,
    }


def read_stub_records(binary: Path, hdr: dict) -> list[dict]:
    segs = parse_pt_load(binary)
    records: list[dict] = []
    with binary.open("rb") as f:
        f.seek(hdr["rx_va"] + hdr["stub_table_rva"])
        raw_recs = [f.read(32) for _ in range(hdr["stub_count"])]
        for idx, rec in enumerate(raw_recs):
            file_off, length = struct.unpack_from("<QI", rec, 0)
            orig_b = bytes(rec[12 : 12 + length])
            f.seek(file_off)
            new_b = f.read(length)
            records.append(
                {
                    "idx": idx,
                    "file_off": file_off,
                    "va": file_off_to_va(segs, file_off),
                    "len": length,
                    "orig": orig_b,
                    "new": new_b,
                }
            )
    return records

def read_capability_name(binary: Path, hdr: dict) -> str | None:
    """Native capability name embedded in the zemin RX segment (.rodata)."""
    marker = b"TamOtonomCaptchaSolver"
    try:
        with binary.open("rb") as f:
            f.seek(hdr["rx_va"])
            blob = f.read(hdr["rx_size"])
    except OSError:
        return None
    idx = blob.find(marker)
    if idx < 0:
        return None
    end = blob.find(b"\x00", idx)
    if end < 0:
        end = idx + len(marker)
    return blob[idx:end].decode("ascii", "ignore")


def atomic_replace_file(src: Path, dst: Path) -> None:
    st = dst.stat() if dst.exists() else src.stat()
    tmp = dst.with_name(f".{dst.name}.zemin.tmp.{os.getpid()}")
    shutil.copyfile(src, tmp)
    with tmp.open("r+b") as f:
        os.fsync(f.fileno())
    os.chmod(tmp, st.st_mode & 0o7777)
    try:
        os.chown(tmp, st.st_uid, st.st_gid)
    except OSError:
        pass
    os.replace(tmp, dst)


def restore_from_embedded_table(binary: Path, out_path: Path) -> bool:
    hdr = read_zemin_header(binary)
    if hdr is None:
        return False
    data = bytearray(binary.read_bytes())
    with binary.open("rb") as f:
        f.seek(hdr["rx_va"] + hdr["stub_table_rva"])
        for _ in range(hdr["stub_count"]):
            rec = f.read(32)
            file_off, length = struct.unpack_from("<QI", rec, 0)
            data[file_off : file_off + length] = rec[12 : 12 + length]
    struct.pack_into("<Q", data, 32, hdr["orig_phoff"])
    struct.pack_into("<H", data, 56, hdr["orig_phnum"])
    del data[hdr["orig_file_size"] :]
    tmp = out_path.with_name(f".{out_path.name}.rev.{os.getpid()}")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o755)
    atomic_replace_file(tmp, out_path)
    tmp.unlink(missing_ok=True)
    return True


def find_browser_pids(binary: Path, only_pids: list[int] | None = None) -> list[int]:
    raw_p = str(binary)
    norm_p = os.path.realpath(raw_p)
    valid_exes = {raw_p, norm_p, f"{raw_p} (deleted)", f"{norm_p} (deleted)"}
    pids: list[int] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        if only_pids is not None and pid not in only_pids:
            continue
        try:
            exe = os.readlink(f"/proc/{pid}/exe")
            if exe not in valid_exes:
                continue
            cmdline_raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            continue
        if b"--type=" in cmdline_raw:
            continue
        pids.append(pid)
    return sorted(pids)


def parse_pid_maps(pid: int, binary: Path) -> tuple[int | None, list[tuple[int, int, str, str]]]:
    raw_p = str(binary)
    norm_p = os.path.realpath(raw_p)
    targets = {raw_p, norm_p, f"{raw_p} (deleted)", f"{norm_p} (deleted)"}
    pie_base: int | None = None
    vmas: list[tuple[int, int, str, str]] = []
    try:
        for line in Path(f"/proc/{pid}/maps").read_text(encoding="utf-8").splitlines():
            parts = line.strip().split(None, 5)
            if len(parts) < 5:
                continue
            rng, perms, off_hex = parts[0], parts[1], parts[2]
            path = parts[5].strip() if len(parts) >= 6 else ""
            s_hex, e_hex = rng.split("-")
            s_va, e_va = int(s_hex, 16), int(e_hex, 16)
            vmas.append((s_va, e_va, perms, path))
            if pie_base is None and int(off_hex, 16) == 0 and path in targets:
                pie_base = s_va
    except OSError:
        return None, []
    return pie_base, vmas


def wait_threads_stopped(pid: int, timeout_s: float = 0.5) -> bool:
    deadline = time.monotonic() + timeout_s
    task_dir = f"/proc/{pid}/task"
    while time.monotonic() < deadline:
        try:
            tids = os.listdir(task_dir)
        except OSError:
            return False
        ok = True
        for tid in tids:
            try:
                st = Path(f"{task_dir}/{tid}/stat").read_text(encoding="utf-8")
                state = st[st.rfind(")") + 2]
                if state not in ("T", "t", "Z"):
                    ok = False
                    break
            except OSError:
                continue
        if ok:
            return True
        time.sleep(0.002)
    return False


def find_remote_syscall_insn(pid: int, vmas: list[tuple[int, int, str, str]]) -> int:
    fd = os.open(f"/proc/{pid}/mem", os.O_RDONLY)
    try:
        for s_va, e_va, perms, path in vmas:
            if "x" not in perms:
                continue
            if "libc.so" in path or "vdso" in path or "ld-linux" in path:
                span = min(e_va - s_va, 512 * 1024)
                buf = os.pread(fd, span, s_va)
                idx = buf.find(b"\x0f\x05")
                if idx != -1:
                    return s_va + idx
    finally:
        os.close(fd)
    raise RuntimeError(f"No syscall gadget found in pid={pid}")


def remote_map_segments_in_pid(
    pid: int,
    pie_base: int,
    vmas: list[tuple[int, int, str, str]],
    hdr: dict,
    rx_image: bytes,
    rw_image: bytes,
    map_rx: bool = True,
    map_rw: bool = True,
) -> None:
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    libc.ptrace.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    libc.ptrace.restype = ctypes.c_long

    def pt(req: int, addr: int = 0, data: int = 0) -> int:
        ctypes.set_errno(0)
        res = libc.ptrace(req, pid, ctypes.c_void_p(addr), ctypes.c_void_p(data))
        err = ctypes.get_errno()
        if res == -1 and err != 0:
            raise OSError(err, f"ptrace({req}) on pid={pid}: {os.strerror(err)}")
        return res

    sc_va = find_remote_syscall_insn(pid, vmas)
    pt(PTRACE_SEIZE, 0, 0)
    attached = True
    try:
        pt(PTRACE_INTERRUPT, 0, 0)
        os.waitpid(pid, 0)
        saved = UserRegsStruct()
        pt(PTRACE_GETREGS, 0, ctypes.addressof(saved))

        # Preserve kernel syscall restart state if main thread was inside a blocking syscall
        restore = UserRegsStruct.from_buffer_copy(saved)
        rax_signed = ctypes.c_longlong(restore.rax).value
        if rax_signed == -516:
            restore.rax = 219  # __NR_restart_syscall
            restore.rip -= 2
        elif -514 <= rax_signed <= -512:
            restore.rax = restore.orig_rax
            restore.rip -= 2

        def run_syscall(nr: int, a1: int = 0, a2: int = 0, a3: int = 0, a4: int = 0, a5: int = 0, a6: int = 0) -> int:
            regs = UserRegsStruct.from_buffer_copy(saved)
            regs.rax = nr
            regs.rdi = a1 & 0xFFFFFFFFFFFFFFFF
            regs.rsi = a2 & 0xFFFFFFFFFFFFFFFF
            regs.rdx = a3 & 0xFFFFFFFFFFFFFFFF
            regs.r10 = a4 & 0xFFFFFFFFFFFFFFFF
            regs.r8 = a5 & 0xFFFFFFFFFFFFFFFF
            regs.r9 = a6 & 0xFFFFFFFFFFFFFFFF
            regs.rip = sc_va
            pt(PTRACE_SETREGS, 0, ctypes.addressof(regs))
            # Step syscall entry + syscall exit
            for _ in range(2):
                pt(PTRACE_SYSCALL, 0, 0)
                _, st = os.waitpid(pid, 0)
                if not os.WIFSTOPPED(st):
                    raise RuntimeError(f"Unexpected wait status 0x{st:x} during remote syscall")
            out = UserRegsStruct()
            pt(PTRACE_GETREGS, 0, ctypes.addressof(out))
            return ctypes.c_longlong(out.rax).value

        rx_target = pie_base + hdr["rx_va"]
        rx_map_len = align_up(hdr["rx_size"], 0x1000)
        rw_target = pie_base + hdr["rw_va"]
        rw_map_len = align_up(hdr["rw_memsz"], 0x1000)
        flags = MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE

        if map_rx:
            r1 = run_syscall(SYS_MMAP, rx_target, rx_map_len, PROT_READ | PROT_WRITE, flags, -1, 0)
            if r1 != rx_target:
                raise RuntimeError(f"remote mmap RX returned 0x{r1 & 0xFFFFFFFFFFFFFFFF:x}, expected 0x{rx_target:x}")
        if map_rw:
            r2 = run_syscall(SYS_MMAP, rw_target, rw_map_len, PROT_READ | PROT_WRITE, flags, -1, 0)
            if r2 != rw_target:
                raise RuntimeError(f"remote mmap RW returned 0x{r2 & 0xFFFFFFFFFFFFFFFF:x}, expected 0x{rw_target:x}")

        mem_fd = os.open(f"/proc/{pid}/mem", os.O_RDWR)
        try:
            if map_rx:
                os.pwrite(mem_fd, rx_image, rx_target)
            if map_rw:
                os.pwrite(mem_fd, rw_image, rw_target)
        finally:
            os.close(mem_fd)

        if map_rx:
            r3 = run_syscall(SYS_MPROTECT, rx_target, rx_map_len, PROT_READ | PROT_EXEC)
            if r3 != 0:
                raise RuntimeError(f"remote mprotect RX failed: {r3}")

        pt(PTRACE_SETREGS, 0, ctypes.addressof(restore))
        pt(PTRACE_DETACH, 0, 0)
        attached = False
    finally:
        if attached:
            try:
                pt(PTRACE_DETACH, 0, 0)
            except Exception:
                pass


def live_sync_pid(
    pid: int,
    binary_for_pid_match: Path,
    zemin_elf_on_disk: Path | None,
    hdr: dict | None,
    records: list[dict] | None,
    mode: str,
) -> dict[str, int]:
    res = {"applied": 0, "reverted": 0, "already": 0, "inactive": 0, "errors": 0}
    pie_base, vmas = parse_pid_maps(pid, binary_for_pid_match)
    if pie_base is None:
        return res

    if hdr is None or not records:
        res["inactive"] += 1
        return res

    rx_target = pie_base + hdr["rx_va"]
    rx_mapped = any(s <= rx_target < e and "x" in perms for s, e, perms, _p in vmas)
    # Index 0 is DT_INIT epilogue (one-shot at startup); indices 1..N are runtime .text hooks
    live_recs = records[1:] if len(records) > 1 else records

    mem_flags = os.O_RDONLY if mode == "status" else os.O_RDWR
    try:
        fd = os.open(f"/proc/{pid}/mem", mem_flags)
    except OSError as exc:
        print(f"  [zemin-live] pid={pid} mem open failed: {exc}", file=sys.stderr)
        res["errors"] += 1
        return res

    try:
        cur_sites = [os.pread(fd, r["len"], pie_base + r["va"]) for r in live_recs]
        all_new = all(c == r["new"] for c, r in zip(cur_sites, live_recs))
        all_orig = all(c == r["orig"] for c, r in zip(cur_sites, live_recs))

        rx_img = rw_img = None
        if zemin_elf_on_disk is not None:
            with zemin_elf_on_disk.open("rb") as zf:
                zf.seek(hdr["rx_va"])
                rx_img = zf.read(hdr["rx_size"])
                zf.seek(hdr["rw_va"])
                rw_img = zf.read(hdr["rw_filesz"])
        rw_target = pie_base + hdr["rw_va"]
        rw_mapped = any(s <= rw_target < e for s, e, perms, _p in vmas)
        blob_same = True
        if rx_mapped and rx_img is not None:
            blob_same = (os.pread(fd, len(rx_img), rx_target) == rx_img)

        if mode == "status":
            if rx_mapped and all_new and blob_same and rw_mapped:
                res["already"] = len(live_recs)
            elif all_orig and blob_same:
                res["inactive"] = len(live_recs)
            else:
                print(f"  [zemin-live] pid={pid} blob={'current' if blob_same else 'STALE'} rw={'mapped' if rw_mapped else 'MISSING'}",
                      file=sys.stderr)
                res["errors"] = 1
            return res

        if mode == "apply":
            if rx_mapped and all_new and blob_same and rw_mapped:
                res["already"] = len(live_recs)
                return res
            os.close(fd)
            fd = -1
            if not rx_mapped:
                if zemin_elf_on_disk is None or rx_img is None:
                    raise RuntimeError("zemin ELF required to map segments into live process")
                remote_map_segments_in_pid(pid, pie_base, vmas, hdr, rx_img, rw_img)
            elif not rw_mapped and rw_img is not None:
                # rx zaten eşli, ama rw taşınmış: yeni rw'yi canlıya eşle
                remote_map_segments_in_pid(pid, pie_base, vmas, hdr, rx_img, rw_img,
                                           map_rx=False, map_rw=True)

            os.kill(pid, signal.SIGSTOP)
            stopped = True
            try:
                wait_threads_stopped(pid, timeout_s=0.5)
                fd = os.open(f"/proc/{pid}/mem", os.O_RDWR)
                if rx_img is not None and not blob_same:
                    # Yetenek kodu (blob) canlı sürece yazılır; eski kod anında düşer
                    os.pwrite(fd, rx_img, rx_target)
                    if os.pread(fd, len(rx_img), rx_target) != rx_img:
                        raise RuntimeError("live rx blob write failed")
                for r in live_recs:
                    vaddr = pie_base + r["va"]
                    cur = os.pread(fd, r["len"], vaddr)
                    if cur == r["new"]:
                        res["already"] += 1
                        continue
                    os.pwrite(fd, r["new"], vaddr)
                    if os.pread(fd, r["len"], vaddr) == r["new"]:
                        res["applied"] += 1
                    else:
                        res["errors"] += 1
            finally:
                if stopped:
                    os.kill(pid, signal.SIGCONT)
            return res

        if mode == "revert":
            if all_orig:
                res["already"] = len(live_recs)
                return res
            os.kill(pid, signal.SIGSTOP)
            stopped = True
            try:
                wait_threads_stopped(pid, timeout_s=0.5)
                for r in live_recs:
                    vaddr = pie_base + r["va"]
                    cur = os.pread(fd, r["len"], vaddr)
                    if cur == r["orig"]:
                        res["already"] += 1
                        continue
                    os.pwrite(fd, r["orig"], vaddr)
                    if os.pread(fd, r["len"], vaddr) == r["orig"]:
                        res["reverted"] += 1
                    else:
                        res["errors"] += 1
            finally:
                if stopped:
                    os.kill(pid, signal.SIGCONT)
            return res
    except Exception as exc:
        print(f"  [zemin-live] pid={pid} error: {exc}", file=sys.stderr)
        res["errors"] += 1
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
    return res


def sync_all_live_pids(
    target_bin: Path,
    zemin_elf: Path | None,
    hdr: dict | None,
    records: list[dict] | None,
    mode: str,
    only_pids: list[int] | None = None,
) -> tuple[int, dict[str, int]]:
    pids = find_browser_pids(target_bin, only_pids=only_pids)
    totals = {"applied": 0, "reverted": 0, "already": 0, "inactive": 0, "errors": 0}
    for pid in pids:
        r = live_sync_pid(pid, target_bin, zemin_elf, hdr, records, mode)
        for k, v in r.items():
            totals[k] += v
    return len(pids), totals


def cmd_status(args: argparse.Namespace) -> int:
    import sym_resolver

    binary = Path(args.binary)
    hdr = read_zemin_header(binary)
    rep = sym_resolver.resolve_for_binary(binary)
    print(
        f"[zemin] binary={binary} version={rep.version} build_id={rep.build_id} "
        f"symbols_ok={rep.ok} ({len(rep.symbols)} resolved)"
    )
    if hdr is None:
        print("[zemin] disk=INACTIVE")
        records = None
    else:
        print(
            f"[zemin] disk=ACTIVE capability={read_capability_name(binary, hdr) or 'none'} "
            f"stubs={hdr['stub_count']} "
            f"rx=0x{hdr['rx_va']:x}+0x{hdr['rx_size']:x} "
            f"rw=0x{hdr['rw_va']:x}+0x{hdr['rw_memsz']:x} "
            f"payload=0x{hdr['payload_file_offset']:x}+0x{hdr['payload_byte_size']:x}"
        )
        records = read_stub_records(binary, hdr)
    if not args.disk_only:
        npids, totals = sync_all_live_pids(binary, binary if hdr else None, hdr, records, "status", args.pid)
        print(f"[zemin] live_browsers={npids}: {totals}")
    return 0 if rep.ok else (1 if args.strict else 0)


def cmd_revert(args: argparse.Namespace) -> int:
    binary = Path(args.binary)
    hdr = read_zemin_header(binary)
    records = read_stub_records(binary, hdr) if hdr else None

    if not args.disk_only and hdr and records:
        npids, totals = sync_all_live_pids(binary, binary, hdr, records, "revert", args.pid)
        print(f"[zemin] live revert ({npids} browser pid(s)): {totals}")

    if not args.live_only:
        detach_foreign_appended(binary)
        if args.backup and Path(args.backup).is_file():
            atomic_replace_file(Path(args.backup), binary)
            print(f"[zemin] disk reverted from {args.backup} (sha256={sha256_file(binary)})")
        elif restore_from_embedded_table(binary, binary):
            print(f"[zemin] disk reverted from embedded restore table (sha256={sha256_file(binary)})")
        else:
            print(f"[zemin] disk already at VoidChrome baseline ({binary})")
    return 0


def handle_fail_open(
    src_bin: Path,
    out_bin: Path,
    in_place: bool,
    report: object,
    extra_err: str,
    args: argparse.Namespace,
) -> int:
    import sym_resolver

    prompt_file = sym_resolver.write_repair_prompt(src_bin, report, REPAIR_PROMPT_PATH, extra_error=extra_err)
    # Keep all 118 VoidChrome patches active on the target binary
    if in_place and read_zemin_header(src_bin) is not None:
        restore_from_embedded_table(src_bin, src_bin)
    elif not in_place and src_bin.is_file() and (args.fallback_copy or not out_bin.exists()):
        shutil.copyfile(src_bin, out_bin)
        if read_zemin_header(out_bin) is not None:
            restore_from_embedded_table(out_bin, out_bin)
        os.chmod(out_bin, 0o755)

    print(
        f"[zemin] FAIL-OPEN: VoidChrome active with existing binary patches; "
        f"AI repair prompt -> {prompt_file}",
        file=sys.stderr,
    )
    if args.launch_on_fallback or args.launch_args:
        target = str(out_bin if out_bin.is_file() else src_bin)
        os.execv(target, [target, *args.launch_args])
    return 1 if args.strict else 0


def cmd_build_or_apply(args: argparse.Namespace) -> int:
    import elf_link
    import sym_resolver

    src_bin = Path(args.binary)
    out_bin = Path(args.output) if args.output else src_bin
    in_place = out_bin.resolve() == src_bin.resolve()
    work_src = src_bin
    foreign_detached_in_place = False
    capability_src = Path(args.capability_src) if args.capability_src else None
    if capability_src is None and DEFAULT_CAPABILITY_SRC.is_file():
        capability_src = DEFAULT_CAPABILITY_SRC

    if args.live_only:
        hdr = read_zemin_header(src_bin)
        if hdr is None:
            print(f"[zemin] ERROR: --live-only requires zemin-linked {src_bin}", file=sys.stderr)
            return 1
        recs = read_stub_records(src_bin, hdr)
        npids, totals = sync_all_live_pids(src_bin, src_bin, hdr, recs, "apply", args.pid)
        print(f"[zemin] live apply ({npids} browser pid(s)): {totals}")
        return 1 if totals["errors"] > 0 else 0

    tmp_ctx = tempfile.TemporaryDirectory(prefix="zemin-build-") if not args.work_dir else None
    work_dir = Path(args.work_dir) if args.work_dir else Path(tmp_ctx.name)

    if foreign_appended_active(src_bin) and WHO_LINK_PY.is_file():
        if in_place:
            detach_foreign_appended(src_bin)
            foreign_detached_in_place = True
            print("[zemin] foreign appended module detached before rebuild (will be re-attached)")
        else:
            detached_copy = work_dir / "chrome.foreign_detached"
            shutil.copyfile(src_bin, detached_copy)
            detach_foreign_appended(detached_copy)
            work_src = detached_copy

    try:
        base_input = work_src
        if read_zemin_header(work_src) is not None:
            clean_base = work_dir / "chrome.clean_base"
            shutil.copyfile(work_src, clean_base)
            restore_from_embedded_table(clean_base, clean_base)
            base_input = clean_base

        if args.backup and in_place and not Path(args.backup).is_file():
            atomic_replace_file(base_input, Path(args.backup))

        report = sym_resolver.resolve_for_binary(
            base_input,
            sig_db_path=Path(args.sig_db) if args.sig_db else None,
        )
        if not report.ok:
            return handle_fail_open(src_bin, out_bin, in_place, report, "Unresolved ELF symbols", args)

        staged = work_dir / f"chrome.staged.{os.getpid()}"
        try:
            info = elf_link.build_and_link(
                base_binary=base_input,
                output_binary=staged,
                zemin_dir=ZEMIN_DIR,
                work_dir=work_dir / "obj",
                capability_src=capability_src,
                payload_path=Path(args.payload) if args.payload else None,
                allow_partial=args.allow_partial,
                resolved_report=report,
            )
            hp = subprocess.run(
                [sys.executable, str(HOTPATCH_PY), "--binary", str(staged), "--disk-only", "status", "all"],
                capture_output=True,
                text=True,
                check=False,
            )
            if hp.returncode != 0 or "'mismatch': 0" not in hp.stdout:
                raise RuntimeError(f"VoidChrome patch check failed: {hp.stdout} {hp.stderr}")

            atomic_replace_file(staged, out_bin)
            staged.unlink(missing_ok=True)
            REPAIR_PROMPT_PATH.unlink(missing_ok=True)
            print(
                f"[zemin] LINKED {out_bin} (version={report.version}, stubs={info['stub_count']}, "
                f"rx=0x{info['rx_va']:x}+0x{info['rx_size']:x}, "
                f"rw=0x{info['rw_va']:x}+0x{info['rw_memsz']:x}, "
                f"payload=0x{info['payload_off']:x}+0x{info['payload_size']:x})"
            )
        except Exception as exc:
            staged.unlink(missing_ok=True)
            return handle_fail_open(src_bin, out_bin, in_place, report, str(exc), args)

        if foreign_detached_in_place:
            attach_foreign_appended(out_bin)
            foreign_detached_in_place = False
            print(f"[zemin] foreign appended module re-attached ({out_bin})")

        if args.action == "apply" and not args.disk_only and in_place:
            hdr = read_zemin_header(out_bin)
            recs = read_stub_records(out_bin, hdr) if hdr else None
            npids, totals = sync_all_live_pids(out_bin, out_bin, hdr, recs, "apply", args.pid)
            print(f"[zemin] LIVE {npids} browser process(es): {totals}")
            if totals["errors"] > 0:
                return 1
        return 0
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome zemin build, live sync, and revert controller")
    ap.add_argument("action", choices=["apply", "build", "status", "revert"])
    ap.add_argument("--binary", default=DEFAULT_BINARY, help="Target VoidChrome binary")
    ap.add_argument("--output", help="Output binary path (defaults to in-place --binary)")
    ap.add_argument("--backup", help="Optional explicit baseline copy path")
    ap.add_argument("--capability-src", help="Override capability source path (default: TamOtonomCaptchaSolver.cc, else capability_slot.cc)")
    ap.add_argument("--payload", help="Optional embedded file-backed payload path")
    ap.add_argument("--sig-db", help="Override sig_db.json path")
    ap.add_argument("--work-dir", help="Optional persistent scratch directory")
    ap.add_argument("--disk-only", action="store_true", help="Only update disk ELF (skip live browser PIDs)")
    ap.add_argument("--live-only", action="store_true", help="Only sync live browser PIDs (skip disk)")
    ap.add_argument("--pid", type=int, action="append", help="Restrict live sync to specific browser PID(s)")
    ap.add_argument("--allow-partial", action="store_true", help="Provide weak stubs for missing bridge files")
    ap.add_argument("--fallback-copy", action="store_true", help="Copy baseline VoidChrome to --output on fail-open")
    ap.add_argument("--launch-on-fallback", action="store_true", help="Exec VoidChrome binary on fail-open")
    ap.add_argument("--strict", action="store_true", help="Return non-zero exit code on fail-open")
    ap.add_argument("launch_args", nargs="*", help="Arguments passed when launching on fail-open")
    args = ap.parse_args()

    sys.path.insert(0, str(ZEMIN_DIR))
    if args.action == "status":
        return cmd_status(args)
    if args.action == "revert":
        return cmd_revert(args)
    return cmd_build_or_apply(args)


if __name__ == "__main__":
    raise SystemExit(main())
