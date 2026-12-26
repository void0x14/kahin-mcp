#!/usr/bin/env python3
"""VoidChrome --agent builder/linker."""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import tempfile
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
DEFAULT_BIN = Path("/opt/google/chrome/chrome")
MAGIC = b"agent\x00\x00\x00"

RX_VA = 0x11280000
HDR_VA = RX_VA + 0x800
CODE_VA = RX_VA + 0x1000
RW_VA = 0x11290000

PT_LOAD = 1
PT_PHDR = 6
PF_R = 4
PF_W = 2
PF_X = 1

# (name, va, len, is_direct_replace, island_sym, hook_sym, orig_hex_or_none)
# Direct-replace sites overwrite the entry/inline block without needing a resume island.
HOOKS = [
    ("user_data_dir", 0x05270090, 12, True,  None, "__agent_hook_get_default_user_data_dir", "554889e5534881ec28020000"),
    ("check_profile", 0x05270140, 11, True,  None, "__agent_hook_check_real_profile",        "554889e54881ec20020000"),
    ("cdp_port",      0x05271811, 17, True,  None, "__agent_hook_select_port",               "41bf0624000084c07407448bbdd0feffff"),
    ("on_json",       0x0533A0D0, 13, False, "__agent_orig_on_json_request",         "__agent_hook_on_json_request",       None),
    ("create_prof",   0x0A120290, 8,  False, "__agent_orig_create_multi_profile",    "__agent_hook_create_multi_profile",  "554889e541574156"),
    ("delete_prof",   0x0F483B70, 8,  False, "__agent_orig_delete_profile",          "__agent_hook_delete_profile",        "554889e541574156"),
    ("set_name",      0x0A1254C0, 8,  False, "__agent_orig_set_local_name",          "__agent_hook_set_local_name",        "554889e541574156"),
    ("set_avatar",    0x0A125CA0, 8,  False, "__agent_orig_set_avatar_icon",         "__agent_hook_set_avatar_icon",       "554889e541574156"),
    ("picker_show",   0x0F474BD0, 7,  False, "__agent_orig_picker_show",             "__agent_hook_picker_show",           "554889e5415653"),
    ("picker_switch", 0x0F475230, 8,  False, "__agent_orig_picker_switch",           "__agent_hook_picker_switch",         "554889e54883ec10"),
    ("file_url_1",    0x08C673BE, 5,  True,  None,                                   "__agent_hook_file_url_to_path",      "e80d863702"),
    ("file_url_2",    0x08C67AAE, 5,  True,  None,                                   "__agent_hook_file_url_to_path",      "e81d7f3702"),
    ("file_url_3",    0x08C6853A, 5,  True,  None,                                   "__agent_hook_file_url_to_path",      "e891743702"),
    ("file_url_4",    0x08C6936B, 5,  True,  None,                                   "__agent_hook_file_url_to_path",      "e860663702"),
]


def _parse_phdrs(data: bytes | bytearray) -> tuple[int, int, list[dict]]:
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize = struct.unpack_from("<H", data, 54)[0]
    e_phnum = struct.unpack_from("<H", data, 56)[0]
    if e_phentsize != 56:
        raise ValueError(f"Unexpected e_phentsize: {e_phentsize}")
    out = []
    for i in range(e_phnum):
        t, fl, off, va, pa, fsz, msz, al = struct.unpack_from("<IIQQQQQQ", data, e_phoff + i * 56)
        out.append(dict(type=t, flags=fl, offset=off, vaddr=va, paddr=pa, filesz=fsz, memsz=msz, align=al))
    return e_phoff, e_phnum, out


def _va_to_off(phdrs: list[dict], va: int) -> int:
    for p in phdrs:
        if p["type"] == PT_LOAD and (p["flags"] & PF_X) and p["vaddr"] <= va < p["vaddr"] + p["filesz"]:
            return p["offset"] + (va - p["vaddr"])
    raise ValueError(f"VA 0x{va:x} not inside executable PT_LOAD")


def _dump_sec(elf: Path, sec: str, out_file: Path) -> bytes:
    out_file.unlink(missing_ok=True)
    subprocess.run(
        ["llvm-objcopy", f"--dump-section={sec}={out_file}", str(elf), "/dev/null"],
        capture_output=True,
        check=False,
    )
    return out_file.read_bytes() if out_file.is_file() else b""


def _nm_syms(elf: Path) -> dict[str, int]:
    out = subprocess.check_output(["nm", "-n", str(elf)], text=True)
    syms: dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] != "U":
            syms[parts[2]] = int(parts[0], 16)
    return syms


def _atomic_write(target: Path, blob: bytes | bytearray) -> None:
    st = os.stat(target)
    tmp = Path(f"{target}.agentelf.tmp.{os.getpid()}")
    with open(tmp, "wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, st.st_mode & 0o7777)
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, target)


def _read_hdr(data: bytes | bytearray) -> dict | None:
    if len(data) < HDR_VA + 32:
        return None
    if data[HDR_VA : HDR_VA + 8] != MAGIC:
        return None
    orig_size, orig_phoff, orig_phnum, count = struct.unpack_from("<QQHH", data, HDR_VA + 8)
    entries = []
    pos = HDR_VA + 32
    for _ in range(count):
        va, length = struct.unpack_from("<QH", data, pos)
        orig_bytes = bytes(data[pos + 10 : pos + 10 + length])
        entries.append((va, length, orig_bytes))
        pos += 32
    return dict(orig_size=orig_size, orig_phoff=orig_phoff, orig_phnum=orig_phnum, entries=entries)


def _build_segments(orig_map: dict[str, bytes], on_json_chain_va: int, work: Path) -> tuple[bytes, bytes, int, dict[str, int]]:
    cc_o = work / "agent_native.o"
    as_o = work / "agent_trampoline.o"
    is_o = work / "agent_island.o"
    cxx = [
        "clang", "-std=c++20", "-O2", "-ffreestanding", "-fno-exceptions",
        "-fno-rtti", "-fno-stack-protector", "-fno-pie", "-fno-plt",
        "-fPIC", "-fno-builtin", "-Wall", "-Wextra",
        "-Wno-unused-function", "-Wno-unused-const-variable", "-Wno-unused-parameter",
    ]
    subprocess.run([*cxx, "-c", str(AGENT_DIR / "agent_native.cc"), "-o", str(cc_o)], check=True)
    subprocess.run(["clang", "-fPIC", "-c", str(AGENT_DIR / "agent_trampoline.S"), "-o", str(as_o)], check=True)

    island_lines = [
        "  .text",
        '  .section .agent.text, "ax", @progbits',
        "  .globl __agent_orig_on_json_request",
        "  .hidden __agent_orig_on_json_request",
        "  .type __agent_orig_on_json_request, @function",
        "__agent_orig_on_json_request:",
        "  jmp __agent_chain_on_json_request",
        "",
    ]
    lds_syms = [
        "__chrome_pie_base = 0x0;",
        f"__agent_chain_on_json_request = 0x{on_json_chain_va:x};",
    ]
    for name, va, length, is_direct, island_sym, _hook_sym, _orig_hex in HOOKS:
        if is_direct or name == "on_json":
            continue
        raw_hex = ", ".join(f"0x{b:02x}" for b in orig_map[name])
        resume_sym = f"__agent_resume_{name}"
        lds_syms.append(f"{resume_sym} = 0x{va + length:x};")
        island_lines += [
            f"  .globl {island_sym}",
            f"  .hidden {island_sym}",
            f"  .type {island_sym}, @function",
            f"{island_sym}:",
            f"  .byte {raw_hex}",
            f"  jmp {resume_sym}",
            "",
        ]

    island_s = work / "agent_island.S"
    island_s.write_text("\n".join(island_lines), encoding="utf-8")
    subprocess.run(["clang", "-fPIC", "-c", str(island_s), "-o", str(is_o)], check=True)

    lds = work / "agent.lds"
    lds.write_text(
        "\n".join(lds_syms)
        + f"""
SECTIONS {{
  . = 0x{CODE_VA:x};
  .agent.rx : {{
    *(.text .text.* .agent.text .agent.text.*)
    *(.rodata .rodata.* .str1.* .lrodata .lrodata.*)
    . = ALIGN(16);
  }}
  . = 0x{RW_VA:x};
  .agent.data : {{
    *(.data .data.* .agent.data .agent.data.*)
    . = ALIGN(16);
  }}
  .agent.bss (NOLOAD) : {{
    *(.bss .bss.* COMMON)
    . = ALIGN(16);
  }}
  __agent_rw_end = .;
  /DISCARD/ : {{ *(.eh_frame .comment .note.*) }}
}}
""",
        encoding="utf-8",
    )
    elf = work / "agent_final.elf"
    subprocess.run(
        ["ld.lld", "-e", "0", "-T", str(lds), "--no-undefined", str(cc_o), str(as_o), str(is_o), "-o", str(elf)],
        check=True,
    )
    syms = _nm_syms(elf)
    rx = _dump_sec(elf, ".agent.rx", work / "rx.bin")
    rw = _dump_sec(elf, ".agent.data", work / "rw.bin")
    rw_end = syms["__agent_rw_end"]
    rw_memsz = max(((rw_end - RW_VA) + 0xFFF) & ~0xFFF, ((len(rw) + 0xFFF) & ~0xFFF), 0x1000)
    if 0x1000 + len(rx) > (RW_VA - RX_VA):
        raise RuntimeError(f"RX segment overflow: {len(rx)}")
    return rx, rw, rw_memsz, syms


def cmd_status(binary: Path) -> int:
    data = binary.read_bytes()
    hdr = _read_hdr(data)
    if not hdr:
        print(f"[AGENT] {binary}: KURULU DEGIL")
        return 0
    _, _, phdrs = _parse_phdrs(data)
    print(f"[AGENT] {binary}: KURULU (orig_size={hdr['orig_size']}, hooks={len(hdr['entries'])})")
    for va, length, _orig in hdr["entries"]:
        off = _va_to_off(phdrs, va)
        print(f"  0x{va:08x} ({length}B): {data[off:off+length].hex()}")
    return 0


def cmd_revert(binary: Path) -> int:
    data = bytearray(binary.read_bytes())
    hdr = _read_hdr(data)
    if not hdr:
        print(f"[AGENT] {binary}: zaten temiz")
        return 0
    _, _, phdrs = _parse_phdrs(data)
    for va, length, orig_bytes in hdr["entries"]:
        off = _va_to_off(phdrs, va)
        data[off : off + length] = orig_bytes
    struct.pack_into("<Q", data, 32, hdr["orig_phoff"])
    struct.pack_into("<H", data, 56, hdr["orig_phnum"])
    del data[hdr["orig_size"] :]
    _atomic_write(binary, data)
    print(f"[AGENT] {binary}: GERI ALINDI (size={len(data)})")
    return 0


def cmd_apply(binary: Path) -> int:
    orig_data = bytearray(binary.read_bytes())
    if _read_hdr(orig_data):
        cmd_revert(binary)
        orig_data = bytearray(binary.read_bytes())
    orig_size = len(orig_data)
    if orig_size > RX_VA:
        raise RuntimeError(f"Binary size (0x{orig_size:x}) exceeds RX_VA (0x{RX_VA:x})")

    orig_phoff, orig_phnum, phdrs = _parse_phdrs(orig_data)
    max_va_end = max(p["vaddr"] + p["memsz"] for p in phdrs if p["type"] == PT_LOAD)
    if RX_VA < max_va_end:
        raise RuntimeError(f"RX_VA 0x{RX_VA:x} overlaps existing PT_LOAD end 0x{max_va_end:x}")
    orig_map: dict[str, bytes] = {}
    on_json_chain_va = 0
    for name, va, length, _is_direct, _island_sym, _hook_sym, expected_hex in HOOKS:
        off = _va_to_off(phdrs, va)
        cur = bytes(orig_data[off : off + length])
        if expected_hex is not None and cur.hex() != expected_hex:
            raise RuntimeError(f"{name} @ 0x{va:x} mismatch: {cur.hex()} != {expected_hex}")
        if name == "on_json":
            if cur[0] != 0xE9:
                raise RuntimeError(f"on_json @ 0x{va:x} expected WHOUSE02 jmp rel32, got {cur.hex()}")
            disp = struct.unpack_from("<i", cur, 1)[0]
            on_json_chain_va = va + 5 + disp
        orig_map[name] = cur

    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="agent_elf_") as td:
        rx, rw, rw_memsz, syms = _build_segments(orig_map, on_json_chain_va, Path(td))

    rx_filesz = 0x1000 + len(rx)
    rw_filesz = len(rw)
    total_size = RW_VA + ((rw_filesz + 0xFFF) & ~0xFFF)
    if total_size < RW_VA + 0x1000:
        total_size = RW_VA + 0x1000

    out = bytearray(orig_data)
    out.extend(b"\x00" * (total_size - len(out)))

    new_phnum = orig_phnum + 2
    phdr_bytes = new_phnum * 56
    new_phdrs = []
    last_load = max(i for i, p in enumerate(phdrs) if p["type"] == PT_LOAD)
    for i, p in enumerate(phdrs):
        c = dict(p)
        if c["type"] == PT_PHDR:
            c.update(offset=RX_VA, vaddr=RX_VA, paddr=RX_VA, filesz=phdr_bytes, memsz=phdr_bytes)
        new_phdrs.append(c)
        if i == last_load:
            new_phdrs.append(dict(type=PT_LOAD, flags=PF_R | PF_X, offset=RX_VA, vaddr=RX_VA, paddr=RX_VA, filesz=rx_filesz, memsz=rx_filesz, align=0x1000))
            new_phdrs.append(dict(type=PT_LOAD, flags=PF_R | PF_W, offset=RW_VA, vaddr=RW_VA, paddr=RW_VA, filesz=rw_filesz, memsz=rw_memsz, align=0x1000))
    for i, e in enumerate(new_phdrs):
        struct.pack_into("<IIQQQQQQ", out, RX_VA + i * 56, e["type"], e["flags"], e["offset"], e["vaddr"], e["paddr"], e["filesz"], e["memsz"], e["align"])

    # Header + restore table (32B per entry: u64 va, u16 len, 22B orig)
    out[HDR_VA : HDR_VA + 8] = MAGIC
    struct.pack_into("<QQHH", out, HDR_VA + 8, orig_size, orig_phoff, orig_phnum, len(HOOKS))
    pos = HDR_VA + 32
    for name, va, length, _is_direct, _island_sym, _hook_sym, _expected in HOOKS:
        if length > 22:
            raise RuntimeError(f"Hook {name} len {length} > 22")
        struct.pack_into("<QH", out, pos, va, length)
        out[pos + 10 : pos + 10 + length] = orig_map[name]
        pos += 32

    out[CODE_VA : CODE_VA + len(rx)] = rx
    out[RW_VA : RW_VA + len(rw)] = rw
    struct.pack_into("<Q", out, 32, RX_VA)
    struct.pack_into("<H", out, 56, new_phnum)

    # Patch hook sites
    for name, va, length, _is_direct, _island_sym, hook_sym, _expected in HOOKS:
        off = _va_to_off(phdrs, va)
        tgt = syms[hook_sym]
        if name == "cdp_port":
            # movzbl %al, %edi (3B) + mov -0x130(%rbp), %esi (6B) + call rel32 (5B) + mov %eax, %r15d (3B) = 17B
            call_disp = tgt - (va + 3 + 6 + 5)
            stub = b"\x0f\xb6\xf8\x8b\xb5\xd0\xfe\xff\xff\xe8" + struct.pack("<i", call_disp) + b"\x41\x89\xc7"
            assert len(stub) == length
            out[off : off + length] = stub
        elif name.startswith("file_url_"):
            disp = tgt - (va + 5)
            out[off : off + length] = b"\xe8" + struct.pack("<i", disp)
        else:
            disp = tgt - (va + 5)
            tramp = b"\xe9" + struct.pack("<i", disp) + b"\x90" * (length - 5)
            out[off : off + length] = tramp

    _atomic_write(binary, out)
    print(f"[AGENT] {binary}: UYGULANDI (rx={len(rx)}B rw={len(rw)}B hooks={len(HOOKS)} chain_on_json=0x{on_json_chain_va:x} size={len(out)} phnum={new_phnum})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome native --agent mode ELF builder/linker")
    ap.add_argument("action", choices=["status", "apply", "revert"])
    ap.add_argument("--binary", default=str(DEFAULT_BIN))
    args = ap.parse_args()
    b = Path(args.binary)
    if args.action == "status":
        return cmd_status(b)
    if args.action == "revert":
        return cmd_revert(b)
    return cmd_apply(b)


if __name__ == "__main__":
    raise SystemExit(main())
