#!/usr/bin/env python3
"""Dynamic ELF64 symbol, vtable, and callgraph resolver for VoidChrome zemin."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

PT_LOAD = 1
PT_DYNAMIC = 2
PF_X = 0x1
PF_W = 0x2
PF_R = 0x4
DT_INIT = 12
R_X86_64_RELATIVE = 8

ZEMIN_DIR = Path(__file__).resolve().parent
VOIDCHROME_DIR = ZEMIN_DIR.parent
DEFAULT_SIG_DB = ZEMIN_DIR / "sig_db.json"


def align_up(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


@dataclass
class ResolveReport:
    ok: bool
    version: str
    build_id: str
    sha256: str
    phdrs: list[dict]
    rx_va: int
    dt_init_tail_va: int
    dt_init_tail_len: int
    symbols: dict[str, int] = field(default_factory=dict)
    unresolved: list[dict] = field(default_factory=list)
    from_cache: bool = False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def parse_elf_metadata(mm: mmap.mmap) -> tuple[list[dict], dict[str, tuple[int, int, int]]]:
    if mm[:4] != b"\x7fELF" or mm[4] != 2 or mm[5] != 1:
        raise ValueError("Input is not a 64-bit little-endian ELF")
    e_phoff = struct.unpack_from("<Q", mm, 32)[0]
    e_shoff = struct.unpack_from("<Q", mm, 40)[0]
    e_phentsize = struct.unpack_from("<H", mm, 54)[0]
    e_phnum = struct.unpack_from("<H", mm, 56)[0]
    e_shentsize = struct.unpack_from("<H", mm, 58)[0]
    e_shnum = struct.unpack_from("<H", mm, 60)[0]
    e_shstrndx = struct.unpack_from("<H", mm, 62)[0]

    phdrs: list[dict] = []
    for idx in range(e_phnum):
        off = e_phoff + idx * e_phentsize
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = (
            struct.unpack_from("<IIQQQQQQ", mm, off)
        )
        phdrs.append(
            {
                "type": p_type,
                "flags": p_flags,
                "offset": p_offset,
                "vaddr": p_vaddr,
                "paddr": p_paddr,
                "filesz": p_filesz,
                "memsz": p_memsz,
                "align": p_align,
            }
        )

    sections: dict[str, tuple[int, int, int]] = {}
    if e_shoff and e_shnum and e_shstrndx < e_shnum:
        str_hdr_off = e_shoff + e_shstrndx * e_shentsize
        sh_str_off, sh_str_sz = struct.unpack_from("<QQ", mm, str_hdr_off + 24)
        shstr = bytes(mm[sh_str_off : sh_str_off + sh_str_sz])
        for idx in range(e_shnum):
            soff = e_shoff + idx * e_shentsize
            sh_name = struct.unpack_from("<I", mm, soff)[0]
            sh_addr, sh_offset, sh_size = struct.unpack_from("<QQQ", mm, soff + 16)
            end = shstr.find(b"\x00", sh_name)
            name = shstr[sh_name:end].decode("ascii", "ignore") if end != -1 else ""
            if name:
                sections[name] = (sh_addr, sh_offset, sh_size)
    return phdrs, sections


def va_to_off(phdrs: list[dict], va: int) -> int:
    for ph in phdrs:
        if ph["type"] != PT_LOAD:
            continue
        if ph["vaddr"] <= va < ph["vaddr"] + ph["filesz"]:
            return ph["offset"] + (va - ph["vaddr"])
    return -1


def off_to_va(phdrs: list[dict], off: int) -> int:
    for ph in phdrs:
        if ph["type"] != PT_LOAD:
            continue
        if ph["offset"] <= off < ph["offset"] + ph["filesz"]:
            return ph["vaddr"] + (off - ph["offset"])
    return -1


def read_build_id(binary: Path) -> str:
    proc = subprocess.run(["readelf", "-n", str(binary)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return ""
    m = re.search(r"Build ID:\s*([0-9a-fA-F]+)", proc.stdout)
    return m.group(1).lower() if m else ""


def detect_version(mm: mmap.mmap) -> str:
    head = mm[: min(len(mm), 64 * 1024 * 1024)]
    m = re.search(rb"Chrome/(1[0-9]{2}\.[0-9]+\.[0-9]+\.[0-9]+)", head)
    if m:
        return m.group(1).decode("ascii", "ignore")
    m = re.search(rb"\x00(1[0-9]{2}\.0\.[0-9]{4,5}\.[0-9]+)\x00", head)
    return m.group(1).decode("ascii", "ignore") if m else ""


def disasm_bytes(raw: bytes, vma: int) -> list[tuple[int, bytes, str]]:
    with tempfile.NamedTemporaryFile() as tf:
        tf.write(raw)
        tf.flush()
        out = subprocess.check_output(
            ["objdump", "-D", "-b", "binary", "-m", "i386:x86-64", f"--adjust-vma=0x{vma:x}", tf.name],
            text=True,
        )
    insns: list[tuple[int, bytes, str]] = []
    for line in out.splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]+):\s+((?:[0-9a-fA-F]{2}\s)+)\s*(.*)$", line)
        if not m:
            continue
        insns.append((int(m.group(1), 16), bytes.fromhex(m.group(2)), m.group(3).strip()))
    return insns


def compute_rx_va(phdrs: list[dict], existing_rx_va: int = 0) -> int:
    loads = [p for p in phdrs if p["type"] == PT_LOAD]
    if existing_rx_va:
        loads = [p for p in loads if p["vaddr"] < existing_rx_va]
    max_end = max(p["vaddr"] + p["memsz"] for p in loads)
    return align_up(max_end, 0x100000)


def resolve_dt_init_tail(mm: mmap.mmap, phdrs: list[dict]) -> tuple[int, int]:
    dyn_ph = next((p for p in phdrs if p["type"] == PT_DYNAMIC), None)
    if not dyn_ph:
        raise ValueError("Missing PT_DYNAMIC segment")
    dt_init_va = 0
    for off in range(dyn_ph["offset"], dyn_ph["offset"] + dyn_ph["filesz"], 16):
        d_tag, d_val = struct.unpack_from("<qQ", mm, off)
        if d_tag == 0:
            break
        if d_tag == DT_INIT:
            dt_init_va = d_val
            break
    if not dt_init_va:
        raise ValueError("Missing DT_INIT entry in PT_DYNAMIC")
    foff = va_to_off(phdrs, dt_init_va)
    window = bytes(mm[foff : foff + 64])
    idx = window.find(b"\x48\x83\xc4\x08\xc3")
    if idx != -1:
        return dt_init_va + idx, 5
    insns = disasm_bytes(window, dt_init_va)
    for addr, raw, asm in insns:
        if len(raw) == 5 and asm.startswith("jmp"):
            return addr, 5
    raise ValueError(f"No 5-byte epilogue found in DT_INIT at 0x{dt_init_va:x}")


def mask_insns(insns: list[tuple[int, bytes, str]], stop_on_ret: bool = True) -> tuple[bytes, bytes]:
    pat = bytearray()
    mask = bytearray()
    branches = (
        "call", "jmp", "je", "jne", "jz", "jnz", "ja", "jb", "jg", "jl",
        "jae", "jbe", "jge", "jle", "js", "jns", "jo", "jno", "jp", "jnp",
    )
    for _addr, raw, asm in insns:
        ba = bytearray(raw)
        ma = bytearray([0xFF] * len(raw))
        if "(%rip)" in asm and len(raw) >= 6:
            for k in range(1, len(raw) - 3):
                if (raw[k] & 0xC7) == 0x05 and k + 5 <= len(raw):
                    for j in range(k + 1, k + 5):
                        ba[j] = 0
                        ma[j] = 0
                    break
        elif asm.startswith(branches) and "*" not in asm and len(raw) >= 5:
            for j in range(len(raw) - 4, len(raw)):
                ba[j] = 0
                ma[j] = 0
        pat.extend(ba)
        mask.extend(ma)
        if stop_on_ret and asm.startswith(("ret", "ud2")):
            break
    return bytes(pat), bytes(mask)


def longest_anchor(pat: bytes, mask: bytes) -> tuple[int, int]:
    best_s, best_l = 0, 0
    cur_s, cur_l = 0, 0
    for idx, m in enumerate(mask):
        if m == 0xFF:
            if cur_l == 0:
                cur_s = idx
            cur_l += 1
            if cur_l > best_l:
                best_s, best_l = cur_s, cur_l
        else:
            cur_l = 0
    return best_s, best_l


def scan_masked_pattern(
    mm: mmap.mmap,
    text_off: int,
    text_end: int,
    text_va_delta: int,
    pat: bytes,
    mask: bytes,
    anchor_off: int,
    anchor_len: int,
    max_hits: int = 8,
) -> list[int]:
    if anchor_len < 3:
        return []
    anchor = pat[anchor_off : anchor_off + anchor_len]
    hits: list[int] = []
    pos = mm.find(anchor, text_off, text_end)
    plen = len(pat)
    while pos != -1 and len(hits) < max_hits:
        cand_off = pos - anchor_off
        if text_off <= cand_off and cand_off + plen <= text_end:
            cand = mm[cand_off : cand_off + plen]
            if all((c & mk) == p for c, mk, p in zip(cand, mask, pat)):
                hits.append(cand_off + text_va_delta)
        pos = mm.find(anchor, pos + 1, text_end)
    return hits


def parse_dynamic_relocs_and_exports(binary: Path) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    got_glob: dict[str, int] = {}
    got_plt: dict[str, int] = {}
    exports: dict[str, int] = {}

    r_proc = subprocess.run(["readelf", "-rW", str(binary)], capture_output=True, text=True, check=True)
    for line in r_proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[2].startswith("R_X86_64_"):
            nm = parts[4].split("@")[0]
            addr = int(parts[0], 16)
            if parts[2] == "R_X86_64_GLOB_DAT":
                got_glob[nm] = addr
            elif parts[2] == "R_X86_64_JUMP_SLOT":
                got_plt[nm] = addr

    s_proc = subprocess.run(["nm", "-D", str(binary)], capture_output=True, text=True, check=True)
    for line in s_proc.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] != "U":
            exports[parts[2].split("@")[0]] = int(parts[0], 16)
    return got_glob, got_plt, exports


def build_rela_addend_index(mm: mmap.mmap, sections: dict[str, tuple[int, int, int]]) -> dict[int, list[int]]:
    if ".rela.dyn" not in sections:
        return {}
    _va, off, sz = sections[".rela.dyn"]
    by_addend: dict[int, list[int]] = {}
    for pos in range(off, off + sz, 24):
        r_off, r_info, r_add = struct.unpack_from("<QQq", mm, pos)
        if (r_info & 0xFFFFFFFF) == R_X86_64_RELATIVE and r_add > 0:
            by_addend.setdefault(r_add, []).append(r_off)
    return by_addend


def extract_calls(mm: mmap.mmap, phdrs: list[dict], fn_va: int, span: int) -> list[int]:
    foff = va_to_off(phdrs, fn_va)
    if foff < 0:
        return []
    insns = disasm_bytes(bytes(mm[foff : foff + span]), fn_va)
    callees: list[int] = []
    for addr, raw, asm in insns:
        if len(raw) == 5 and raw[0] == 0xE8:
            rel = struct.unpack_from("<i", raw, 1)[0]
            callees.append((addr + 5 + rel) & 0xFFFFFFFFFFFFFFFF)
        elif asm.startswith(("ret", "ud2")) and len(callees) > 0 and (addr - fn_va) > 16:
            pass
    return callees


def extract_rip_targets(mm: mmap.mmap, phdrs: list[dict], fn_va: int, span: int) -> list[int]:
    foff = va_to_off(phdrs, fn_va)
    if foff < 0:
        return []
    insns = disasm_bytes(bytes(mm[foff : foff + span]), fn_va)
    targets: list[int] = []
    for addr, raw, asm in insns:
        if "(%rip)" in asm and len(raw) >= 6:
            for k in range(1, len(raw) - 3):
                if (raw[k] & 0xC7) == 0x05 and k + 5 <= len(raw):
                    disp = struct.unpack_from("<i", raw, k + 1)[0]
                    targets.append((addr + len(raw) + disp) & 0xFFFFFFFFFFFFFFFF)
                    break
    return targets


def find_jt_stubs_to(mm: mmap.mmap, text_off: int, text_end: int, text_va_delta: int, target_va: int) -> list[int]:
    stubs: list[int] = []
    # Scan 8-byte aligned CFI jump-table stubs: e9 <rel32> cc cc cc
    pos = mm.find(b"\xcc\xcc\xcc", text_off + 5, text_end)
    while pos != -1:
        cand_off = pos - 5
        if (cand_off & 0x7) == 0 and mm[cand_off] == 0xE9:
            cand_va = cand_off + text_va_delta
            rel = struct.unpack_from("<i", mm, cand_off + 1)[0]
            if ((cand_va + 5 + rel) & 0xFFFFFFFFFFFFFFFF) == target_va:
                stubs.append(cand_va)
        pos = mm.find(b"\xcc\xcc\xcc", pos + 3, text_end)
    return stubs


def read_existing_zemin_rx_va(mm: mmap.mmap, phdrs: list[dict]) -> int:
    for ph in phdrs:
        if ph["type"] == 6:  # PT_PHDR
            hdr_off = ph["offset"] + 0x800
            if hdr_off + 16 <= len(mm) and mm[hdr_off : hdr_off + 8] == b"ZEMINv01":
                return ph["vaddr"]
    return 0


def default_cache_path(version: str, cache_root: Path | None = None) -> Path:
    root = cache_root if cache_root else (ZEMIN_DIR / "cache")
    return root / f"{version}.json"


def evaluate_rules(
    binary: Path,
    mm: mmap.mmap,
    phdrs: list[dict],
    sections: dict[str, tuple[int, int, int]],
    sig_db: dict,
) -> tuple[dict[str, int], list[dict]]:
    got_glob, got_plt, exports = parse_dynamic_relocs_and_exports(binary)
    text_ph = next((p for p in phdrs if p["type"] == PT_LOAD and (p["flags"] & PF_X) and p["vaddr"] < 0x10800000), None)
    if not text_ph:
        raise ValueError("Executable .text PT_LOAD not found")
    if ".text" in sections:
        text_va, text_off, text_sz = sections[".text"]
    else:
        text_va, text_off, text_sz = text_ph["vaddr"], text_ph["offset"], text_ph["filesz"]
    text_end = text_off + text_sz
    text_delta = text_va - text_off

    resolved: dict[str, int] = {}
    unresolved: list[dict] = []
    rela_by_addend: dict[int, list[int]] | None = None

    def fail(rule: dict, reason: str, candidates: list[int] | None = None) -> None:
        cands = candidates or []
        dis_lines: list[str] = []
        if cands:
            foff = va_to_off(phdrs, cands[0])
            if foff >= 0:
                for a, _r, s in disasm_bytes(bytes(mm[foff : foff + 64]), cands[0])[:12]:
                    dis_lines.append(f"0x{a:x}: {s}")
        unresolved.append(
            {
                "name": rule["name"],
                "kind": rule["kind"],
                "reason": reason,
                "candidates": [f"0x{x:x}" for x in cands[:6]],
                "disasm": dis_lines,
            }
        )

    for rule in sig_db.get("rules", []):
        name = rule["name"]
        kind = rule["kind"]
        if kind == "got":
            sym = rule["symbol"]
            if sym in got_glob:
                resolved[name] = got_glob[sym]
            else:
                fail(rule, f"GLOB_DAT symbol {sym!r} missing")
        elif kind == "gotplt":
            sym = rule["symbol"]
            val = got_plt.get(sym) or got_glob.get(sym)
            if val:
                resolved[name] = val
            else:
                fail(rule, f"JUMP_SLOT symbol {sym!r} missing")
        elif kind == "dynsym":
            sym = rule["symbol"]
            if sym in exports:
                resolved[name] = exports[sym]
            else:
                fail(rule, f"Dynamic export {sym!r} missing")
        elif kind == "masked_text":
            pat = bytes.fromhex(rule["pat"])
            msk = bytes.fromhex(rule["mask"])
            hits = scan_masked_pattern(
                mm, text_off, text_end, text_delta, pat, msk, rule["anchor_off"], rule["anchor_len"]
            )
            if len(hits) == 1:
                resolved[name] = hits[0]
            else:
                fail(rule, f"masked_text matched {len(hits)} sites", hits)
        elif kind == "call_edge":
            parent = resolved.get(rule["from"])
            if not parent:
                fail(rule, f"parent {rule['from']} unresolved")
                continue
            callees = extract_calls(mm, phdrs, parent, rule["span"])
            idx = rule["ordinal"]
            if idx < len(callees):
                resolved[name] = callees[idx]
            else:
                fail(rule, f"call ordinal {idx} out of range ({len(callees)})", callees)
        elif kind == "site_offset":
            parent = resolved.get(rule["from"])
            if not parent:
                fail(rule, f"parent {rule['from']} unresolved")
                continue
            cand = parent + rule["delta"]
            foff = va_to_off(phdrs, cand)
            if foff >= 0 and mm[foff] == rule["opcode"]:
                resolved[name] = cand
            else:
                fail(rule, f"expected opcode 0x{rule['opcode']:02x} at +0x{rule['delta']:x}", [cand])
        elif kind == "jt_to_target":
            tpat = bytes.fromhex(rule["target_pat"])
            tmsk = bytes.fromhex(rule["target_mask"])
            thits = scan_masked_pattern(
                mm, text_off, text_end, text_delta, tpat, tmsk, rule["anchor_off"], rule["anchor_len"]
            )
            if len(thits) != 1:
                fail(rule, f"JT target matched {len(thits)} sites", thits)
                continue
            stubs = find_jt_stubs_to(mm, text_off, text_end, text_delta, thits[0])
            ord_idx = rule.get("stub_index", 0)
            if ord_idx < len(stubs):
                resolved[name] = stubs[ord_idx]
            else:
                fail(rule, f"JT stub_index {ord_idx} missing for target 0x{thits[0]:x}", stubs)
        elif kind == "rip_target":
            parent = resolved.get(rule["from"])
            if not parent:
                fail(rule, f"parent {rule['from']} unresolved")
                continue
            rt = extract_rip_targets(mm, phdrs, parent, rule["span"])
            idx = rule["ordinal"]
            if idx < len(rt):
                resolved[name] = rt[idx] + rule.get("addend", 0)
            else:
                fail(rule, f"rip_target ordinal {idx} out of range ({len(rt)})", rt)
        elif kind == "vtable_from_method":
            m_va = resolved.get(rule["method"])
            if not m_va:
                fail(rule, f"method {rule['method']} unresolved")
                continue
            if rela_by_addend is None:
                rela_by_addend = build_rela_addend_index(mm, sections)
            slots = rela_by_addend.get(m_va, [])
            idx = rule.get("hit_index", 0)
            if idx < len(slots):
                resolved[name] = slots[idx] - rule["slot_off"]
            else:
                fail(rule, f"vtable slot for 0x{m_va:x} not in .rela.dyn", slots)
        elif kind == "struct_const":
            # ABI / layout offset verified against anchor instruction bytes when anchor_from is present
            if "verify_from" in rule:
                p_va = resolved.get(rule["verify_from"])
                if not p_va:
                    fail(rule, f"verify_from {rule['verify_from']} unresolved")
                    continue
                foff = va_to_off(phdrs, p_va)
                frag = bytes.fromhex(rule["verify_bytes"])
                if frag not in mm[foff : foff + rule["verify_span"]]:
                    fail(rule, f"offset encoding {rule['verify_bytes']} changed in {rule['verify_from']}", [p_va])
                    continue
            resolved[name] = rule["value"]
        else:
            fail(rule, f"unknown rule kind {kind!r}")
    return resolved, unresolved


def resolve_for_binary(
    binary: Path,
    use_cache: bool = True,
    cache_root: Path | None = None,
    sig_db_path: Path | None = None,
) -> ResolveReport:
    if not binary.is_file():
        return ResolveReport(False, "", "", "", [], 0x11000000, 0, 5, {}, [{"name": "BINARY", "kind": "file", "reason": f"missing: {binary}", "candidates": [], "disasm": []}])

    bid = read_build_id(binary)
    digest = sha256_file(binary)
    with binary.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        phdrs, sections = parse_elf_metadata(mm)
        ver = detect_version(mm)
        existing_rx = read_existing_zemin_rx_va(mm, phdrs)
        rx_va = existing_rx if existing_rx else compute_rx_va(phdrs)
        try:
            dt_va, dt_len = resolve_dt_init_tail(mm, phdrs)
        except Exception as exc:
            return ResolveReport(False, ver, bid, digest, phdrs, rx_va, 0, 5, {}, [{"name": "DT_INIT_TAIL", "kind": "dynamic", "reason": str(exc), "candidates": [], "disasm": []}])

        cpath = default_cache_path(ver, cache_root) if (ver and sig_db_path is None) else None
        if use_cache and cpath and cpath.is_file():
            try:
                cached = json.loads(cpath.read_text(encoding="utf-8"))
                if cached.get("build_id") == bid and cached.get("version") == ver and cached.get("symbols"):
                    syms = {k: int(v, 16) if isinstance(v, str) else int(v) for k, v in cached["symbols"].items()}
                    return ResolveReport(
                        ok=True,
                        version=ver,
                        build_id=bid,
                        sha256=digest,
                        phdrs=phdrs,
                        rx_va=int(cached.get("rx_va", f"0x{rx_va:x}"), 16) if isinstance(cached.get("rx_va"), str) else int(cached.get("rx_va", rx_va)),
                        dt_init_tail_va=int(cached.get("dt_init_tail_va", f"0x{dt_va:x}"), 16) if isinstance(cached.get("dt_init_tail_va"), str) else int(cached.get("dt_init_tail_va", dt_va)),
                        dt_init_tail_len=int(cached.get("dt_init_tail_len", dt_len)),
                        symbols=syms,
                        unresolved=[],
                        from_cache=True,
                    )
            except Exception:
                pass

        db_file = sig_db_path if sig_db_path else DEFAULT_SIG_DB
        if not db_file.is_file():
            return ResolveReport(False, ver, bid, digest, phdrs, rx_va, dt_va, dt_len, {}, [{"name": "SIG_DB", "kind": "config", "reason": f"missing {db_file}", "candidates": [], "disasm": []}])
        sig_db = json.loads(db_file.read_text(encoding="utf-8"))
        syms, unres = evaluate_rules(binary, mm, phdrs, sections, sig_db)

    ok = len(unres) == 0 and len(syms) > 0
    if ok and cpath is not None:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "voidchrome-zemin-syms/v1",
            "version": ver,
            "build_id": bid,
            "rx_va": f"0x{rx_va:x}",
            "dt_init_tail_va": f"0x{dt_va:x}",
            "dt_init_tail_len": dt_len,
            "symbols": {k: f"0x{v:x}" for k, v in sorted(syms.items())},
        }
        cpath.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return ResolveReport(
        ok=ok,
        version=ver,
        build_id=bid,
        sha256=digest,
        phdrs=phdrs,
        rx_va=rx_va,
        dt_init_tail_va=dt_va,
        dt_init_tail_len=dt_len,
        symbols=syms,
        unresolved=unres,
        from_cache=False,
    )


def emit_header(report: ResolveReport, out_h: Path) -> None:
    lines = [
        "#ifndef VOIDCHROME_ZEMIN_SYMS_RESOLVED_H_",
        "#define VOIDCHROME_ZEMIN_SYMS_RESOLVED_H_",
        "",
        f"// Auto-resolved for Chrome {report.version} (BuildID={report.build_id})",
        f"#define ZEMIN_SEG_RX_VA    0x{report.rx_va:x}ULL",
        f"#define ZEMIN_BLOB_HDR_VA  0x{report.rx_va + 0x800:x}ULL",
        f"#define ZEMIN_CODE_START_VA 0x{report.rx_va + 0x1000:x}ULL",
        "",
    ]
    for k, v in sorted(report.symbols.items()):
        lines.append(f"#define {k:<38s} 0x{v:x}ULL")
    lines.extend(["", "#endif  // VOIDCHROME_ZEMIN_SYMS_RESOLVED_H_", ""])
    out_h.write_text("\n".join(lines), encoding="utf-8")


def emit_lds_defs(report: ResolveReport) -> str:
    s = report.symbols
    mapping = [
        ("__chrome_pie_base", 0x0),
        ("__zemin_got_strlen", s["ZEMIN_GOT_STRLEN"]),
        ("__zemin_got_clock_gettime", s["ZEMIN_GOT_CLOCK_GETTIME"]),
        ("__zemin_got_memcmp", s["ZEMIN_GOT_MEMCMP"]),
        ("__zemin_got_getenv", s["ZEMIN_GOT_GETENV"]),
        ("__zemin_got_environ", s["ZEMIN_GOT_ENVIRON"]),
        ("__zemin_got_memcpy", s["ZEMIN_GOT_MEMCPY"]),
        ("__zemin_got_memset", s["ZEMIN_GOT_MEMSET"]),
        ("__zemin_got_memmove", s["ZEMIN_GOT_MEMMOVE"]),
        ("__zemin_gotplt_snprintf", s["ZEMIN_GOTPLT_SNPRINTF"]),
        ("__zemin_gotplt_vsnprintf", s["ZEMIN_GOTPLT_VSNPRINTF"]),
        ("__zemin_va_op_new", s["ZEMIN_VA_OP_NEW"]),
        ("__zemin_va_op_new_arr", s["ZEMIN_VA_OP_NEW_ARR"]),
        ("__zemin_va_op_del", s["ZEMIN_VA_OP_DEL"]),
        ("__zemin_va_op_del_sized", s["ZEMIN_VA_OP_DEL_SIZED"]),
        ("__zemin_va_malloc", s["ZEMIN_VA_MALLOC"]),
        ("__zemin_va_free", s["ZEMIN_VA_FREE"]),
        ("__zemin_va_realloc", s["ZEMIN_VA_REALLOC"]),
        ("__zemin_va_calloc", s["ZEMIN_VA_CALLOC"]),
    ]
    return "\n".join(f"{name} = 0x{val:x};" for name, val in mapping) + "\n"


def write_repair_prompt(
    binary: Path,
    report: ResolveReport,
    out_md: Path,
    extra_error: str = "",
) -> Path:
    loads = [p for p in report.phdrs if p["type"] == PT_LOAD]
    lines = [
        "# VoidChrome Zemin — Otomatik Sembol / Derleme Onarım İstemi",
        "",
        "VoidChrome mevcut 118 in-place yamasıyla çalışmaya devam ediyor (fail-open).",
        "Aşağıdaki yeni derleme farklarını çözüp `sudo python3 voidchrome/install.py` ile zemini aktif et:",
        "",
        "## 1. Hedef İkili Kimliği",
        f"- **Binary:** `{binary}`",
        f"- **Chrome Sürümü:** `{report.version or 'unknown'}`",
        f"- **ELF BuildID:** `{report.build_id or 'unknown'}`",
        f"- **SHA-256:** `{report.sha256}`",
        f"- **Seçilen `ZEMIN_SEG_RX_VA`:** `0x{report.rx_va:x}`",
        f"- **Çözülen `DT_INIT` kuyruğu:** `0x{report.dt_init_tail_va:x}` (`{report.dt_init_tail_len}` bayt)",
        f"- **Otomatik Çözülen Sembol:** `{len(report.symbols)}` | **Açık Sembol:** `{len(report.unresolved)}`",
        "",
        "## 2. ELF `PT_LOAD` Haritası",
        "| # | Offset | VAddr | FileSz | MemSz | `VA - Off` | Flags |",
        "|---|---|---|---|---|---|---|",
    ]
    for idx, ph in enumerate(loads):
        delta = ph["vaddr"] - ph["offset"]
        lines.append(
            f"| {idx} | `0x{ph['offset']:x}` | `0x{ph['vaddr']:x}` | `0x{ph['filesz']:x}` | "
            f"`0x{ph['memsz']:x}` | `0x{delta:x}` | `0x{ph['flags']:x}` |"
        )
    if extra_error:
        lines.extend(["", "## 3. Derleyici / Bağlayıcı Çıktısı", "```text", extra_error.strip(), "```"])

    if report.unresolved:
        lines.extend(["", "## 4. Çözülemeyen Semboller ve Adaylar"])
        for item in report.unresolved:
            cands = ", ".join(item.get("candidates", [])) or "none"
            lines.append(f"### `{item['name']}` (`{item['kind']}`)")
            lines.append(f"- **Neden:** `{item['reason']}`")
            lines.append(f"- **Aday VA'lar:** `{cands}`")
            if item.get("disasm"):
                lines.append("```asm")
                lines.extend(item["disasm"])
                lines.append("```")

    lines.extend(
        [
            "",
            "## 5. Tek Komut Doğrulama ve Uygulama",
            "1. `voidchrome/zemin/sig_db.json` veya `voidchrome/patches/"
            f"{report.version or '<surum>'}/zemin_syms.json` içindeki açık sembolleri güncelle.",
            f"2. Kontrol et: `python3 voidchrome/zemin/sym_resolver.py --no-cache --check --binary {binary}`",
            f"3. Diske ve canlı tarayıcı sürecine uygula: `sudo python3 voidchrome/install.py --binary {binary}`",
            "",
        ]
    )
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines), encoding="utf-8")
    return out_md


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="VoidChrome zemin dynamic ELF64 symbol resolver")
    ap.add_argument("--binary", default="/opt/google/chrome/chrome", help="Target VoidChrome binary")
    ap.add_argument("--no-cache", action="store_true", help="Force cold ELF resolution ignoring cache")
    ap.add_argument("--sig-db", help="Override sig_db.json path")
    ap.add_argument("--emit-header", help="Write resolved C header to path")
    ap.add_argument("--emit-prompt", help="Write AI repair prompt to path")
    ap.add_argument("--check", action="store_true", help="Exit non-zero if any symbol is unresolved")
    args = ap.parse_args()

    rep = resolve_for_binary(
        Path(args.binary),
        use_cache=not args.no_cache,
        sig_db_path=Path(args.sig_db) if args.sig_db else None,
    )
    print(
        f"[sym_resolver] binary={args.binary} version={rep.version} build_id={rep.build_id} "
        f"ok={rep.ok} resolved={len(rep.symbols)} unresolved={len(rep.unresolved)} cache={rep.from_cache}"
    )
    if args.emit_header and rep.ok:
        emit_header(rep, Path(args.emit_header))
    if args.emit_prompt or not rep.ok:
        out_p = Path(args.emit_prompt) if args.emit_prompt else (ZEMIN_DIR / "AI_REPAIR_PROMPT.md")
        if not rep.ok or args.emit_prompt:
            write_repair_prompt(Path(args.binary), rep, out_p)
            print(f"[sym_resolver] repair_prompt={out_p}")
    if args.check and not rep.ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
