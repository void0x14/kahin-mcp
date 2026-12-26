#!/usr/bin/env python3
"""Bağımsız VoidChrome WhoUsingChromePenceresi ELF64 segment derleyici/bağlayıcısı (zemin dışı)."""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

WHO_DIR = Path(__file__).resolve().parent
AGENT_LINK_PY = WHO_DIR.parent / "agent_mode" / "agent_link.py"
AGENT_HDR_OFF = 0x11280800
AGENT_MAGIC = b"agent\x00\x00\x00"
DEFAULT_BIN = Path("/opt/google/chrome/chrome")
MAGIC = b"WHOUSE02"
HOOK_VA = 0x0533A0D0
HOOK_PROLOG_LEN = 13
HOOK_ORIG_HEX = "554889e5415741564155415453"
HOOK2_VA = 0x0F48E5A0
HOOK2_PROLOG_LEN = 11
HOOK2_ORIG_HEX = "554889e541574156415453"

RX_VA = 0x11200000
HDR_VA = RX_VA + 0x800
CODE_VA = RX_VA + 0x1000
RW_VA = 0x11210000

PT_LOAD = 1
PT_PHDR = 6
PF_R = 4
PF_W = 2
PF_X = 1


def _parse_phdrs(data: bytes | bytearray) -> tuple[int, int, list[dict]]:
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize = struct.unpack_from("<H", data, 54)[0]
    e_phnum = struct.unpack_from("<H", data, 56)[0]
    if e_phentsize != 56:
        raise ValueError(f"Beklenmeyen e_phentsize: {e_phentsize}")
    out = []
    for i in range(e_phnum):
        t, fl, off, va, pa, fsz, msz, al = struct.unpack_from("<IIQQQQQQ", data, e_phoff + i * 56)
        out.append(dict(type=t, flags=fl, offset=off, vaddr=va, paddr=pa, filesz=fsz, memsz=msz, align=al))
    return e_phoff, e_phnum, out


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
    d = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] != "U":
            d[parts[2]] = int(parts[0], 16)
    return d


def _hook_file_off(phdrs: list[dict], va: int) -> int:
    for p in phdrs:
        if p["type"] == PT_LOAD and (p["flags"] & PF_X) and p["vaddr"] <= va < p["vaddr"] + p["filesz"]:
            return p["offset"] + (va - p["vaddr"])
    raise ValueError(f"VA 0x{va:x} calistirilabilir PT_LOAD icinde degil")


def _atomic_write(target: Path, blob: bytes | bytearray) -> None:
    st = os.stat(target)
    tmp = Path(f"{target}.whoelf.tmp.{os.getpid()}")
    with open(tmp, "wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, st.st_mode & 0o7777)
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, target)


def _read_hdr(data: bytes | bytearray) -> dict | None:
    if len(data) < HDR_VA + 96:
        return None
    magic = data[HDR_VA : HDR_VA + 8]
    if magic == b"WHOUSE01":
        orig_size, orig_phoff, hook_va, orig_phnum, hook_len = struct.unpack_from("<QQQHH", data, HDR_VA + 8)
        orig_bytes = bytes(data[HDR_VA + 40 : HDR_VA + 40 + hook_len])
        return dict(
            orig_size=orig_size,
            orig_phoff=orig_phoff,
            orig_phnum=orig_phnum,
            hook_va=hook_va,
            hook_len=hook_len,
            orig_bytes=orig_bytes,
            hook2_va=0,
            hook2_len=0,
            orig2_bytes=b"",
        )
    if magic != MAGIC:
        return None
    orig_size, orig_phoff, hook_va, hook2_va, orig_phnum, hook_len, hook2_len = struct.unpack_from(
        "<QQQQHHH", data, HDR_VA + 8
    )
    orig_bytes = bytes(data[HDR_VA + 48 : HDR_VA + 48 + hook_len])
    orig2_bytes = bytes(data[HDR_VA + 72 : HDR_VA + 72 + hook2_len])
    return dict(
        orig_size=orig_size,
        orig_phoff=orig_phoff,
        orig_phnum=orig_phnum,
        hook_va=hook_va,
        hook_len=hook_len,
        orig_bytes=orig_bytes,
        hook2_va=hook2_va,
        hook2_len=hook2_len,
        orig2_bytes=orig2_bytes,
    )


def _build_segments(orig_bytes: bytes, orig2_bytes: bytes, work: Path) -> tuple[bytes, bytes, int, int, int]:
    # 1. C++ ve Trampoline derle
    cc_o = work / "who_native.o"
    as_o = work / "who_trampoline.o"
    is_o = work / "who_island.o"
    cxx = [
        "clang", "-std=c++20", "-O2", "-ffreestanding", "-fno-exceptions",
        "-fno-rtti", "-fno-stack-protector", "-fno-pie", "-fno-plt",
        "-fPIC", "-fno-builtin", "-Wall", "-Wextra",
        "-Wno-unused-function", "-Wno-unused-const-variable", "-Wno-unused-parameter",
    ]
    subprocess.run([*cxx, "-c", str(WHO_DIR / "who_native.cc"), "-o", str(cc_o)], check=True)
    subprocess.run(["clang", "-fPIC", "-c", str(WHO_DIR / "who_trampoline.S"), "-o", str(as_o)], check=True)

    # 2. Orijinal prolog adaları (HOOK_VA + 13 ve HOOK2_VA + 11'e döner)
    raw_hex = ", ".join(f"0x{b:02x}" for b in orig_bytes)
    raw2_hex = ", ".join(f"0x{b:02x}" for b in orig2_bytes)
    island_s = work / "who_island.S"
    island_s.write_text(
        f"""  .text
  .section .who.text, "ax", @progbits
  .globl __who_orig_on_json_request
  .hidden __who_orig_on_json_request
  .type __who_orig_on_json_request, @function
__who_orig_on_json_request:
  .byte {raw_hex}
  jmp __who_resume_on_json_request

  .globl __who_orig_build_signin_url
  .hidden __who_orig_build_signin_url
  .type __who_orig_build_signin_url, @function
__who_orig_build_signin_url:
  .byte {raw2_hex}
  jmp __who_resume_build_signin_url
""",
        encoding="utf-8",
    )
    subprocess.run(["clang", "-fPIC", "-c", str(island_s), "-o", str(is_o)], check=True)

    lds = work / "who.lds"
    lds.write_text(
        f"""
__chrome_pie_base = 0x0;
__who_resume_on_json_request = 0x{HOOK_VA + HOOK_PROLOG_LEN:x};
__who_resume_build_signin_url = 0x{HOOK2_VA + HOOK2_PROLOG_LEN:x};
SECTIONS {{
  . = 0x{CODE_VA:x};
  .who.rx : {{
    *(.text .text.* .who.text .who.text.*)
    *(.rodata .rodata.* .str1.* .lrodata .lrodata.*)
    . = ALIGN(16);
  }}
  . = 0x{RW_VA:x};
  .who.data : {{
    *(.data .data.* .who.data .who.data.*)
    . = ALIGN(16);
  }}
  .who.bss (NOLOAD) : {{
    *(.bss .bss.* COMMON)
    . = ALIGN(16);
  }}
  __who_rw_end = .;
  /DISCARD/ : {{ *(.eh_frame .comment .note.*) }}
}}
""",
        encoding="utf-8",
    )
    elf = work / "who_final.elf"
    subprocess.run(
        ["ld.lld", "-e", "0", "-T", str(lds), "--no-undefined", str(cc_o), str(as_o), str(is_o), "-o", str(elf)],
        check=True,
    )
    syms = _nm_syms(elf)
    rx = _dump_sec(elf, ".who.rx", work / "rx.bin")
    rw = _dump_sec(elf, ".who.data", work / "rw.bin")
    rw_end = syms["__who_rw_end"]
    rw_memsz = max(((rw_end - RW_VA) + 0xFFF) & ~0xFFF, ((len(rw) + 0xFFF) & ~0xFFF), 0x1000)
    if 0x1000 + len(rx) > (RW_VA - RX_VA):
        raise RuntimeError(f"RX segment tasti: {len(rx)}")
    return rx, rw, rw_memsz, syms["__who_hook_on_json_request"], syms["__who_hook_build_signin_url"]


def cmd_status(binary: Path) -> int:
    data = binary.read_bytes()
    hdr = _read_hdr(data)
    if not hdr:
        print(f"[WHO] {binary}: KURULU DEGIL")
        return 0
    _, _, phdrs = _parse_phdrs(data)
    hoff = _hook_file_off(phdrs, HOOK_VA)
    cur = data[hoff : hoff + HOOK_PROLOG_LEN].hex()
    cur2 = ""
    if hdr.get("hook2_va"):
        h2off = _hook_file_off(phdrs, hdr["hook2_va"])
        cur2 = f" hook2={data[h2off : h2off + hdr['hook2_len']].hex()}"
    print(f"[WHO] {binary}: KURULU (orig_size={hdr['orig_size']}, hook={cur}{cur2})")
    return 0


def _agent_active(binary: Path) -> bool:
    try:
        with binary.open("rb") as f:
            f.seek(AGENT_HDR_OFF)
            return f.read(8) == AGENT_MAGIC
    except OSError:
        return False


def cmd_revert(binary: Path) -> int:
    if _agent_active(binary) and AGENT_LINK_PY.is_file():
        subprocess.run([sys.executable, str(AGENT_LINK_PY), "revert", "--binary", str(binary)], check=True)
    data = bytearray(binary.read_bytes())
    hdr = _read_hdr(data)
    if not hdr:
        print(f"[WHO] {binary}: zaten temiz")
        return 0
    _, _, phdrs = _parse_phdrs(data)
    hoff = _hook_file_off(phdrs, hdr["hook_va"])
    data[hoff : hoff + hdr["hook_len"]] = hdr["orig_bytes"]
    if hdr.get("hook2_va"):
        h2off = _hook_file_off(phdrs, hdr["hook2_va"])
        data[h2off : h2off + hdr["hook2_len"]] = hdr["orig2_bytes"]
    struct.pack_into("<Q", data, 32, hdr["orig_phoff"])
    struct.pack_into("<H", data, 56, hdr["orig_phnum"])
    del data[hdr["orig_size"] :]
    _atomic_write(binary, data)
    print(f"[WHO] {binary}: GERI ALINDI (size={len(data)})")
    return 0


def cmd_apply(binary: Path) -> int:
    had_agent = _agent_active(binary) and AGENT_LINK_PY.is_file()
    if had_agent:
        subprocess.run([sys.executable, str(AGENT_LINK_PY), "revert", "--binary", str(binary)], check=True)
    orig_data = bytearray(binary.read_bytes())
    if _read_hdr(orig_data):
        # Yeniden uygula: once temizle
        cmd_revert(binary)
        orig_data = bytearray(binary.read_bytes())
    orig_size = len(orig_data)
    if orig_size > RX_VA:
        raise RuntimeError(f"Binary boyutu (0x{orig_size:x}) RX_VA (0x{RX_VA:x}) ustunde!")

    orig_phoff, orig_phnum, phdrs = _parse_phdrs(orig_data)
    hoff = _hook_file_off(phdrs, HOOK_VA)
    orig_prolog = bytes(orig_data[hoff : hoff + HOOK_PROLOG_LEN])
    if orig_prolog.hex() != HOOK_ORIG_HEX:
        raise RuntimeError(f"0x{HOOK_VA:x} prolog uyusmuyor: {orig_prolog.hex()} != {HOOK_ORIG_HEX}")
    h2off = _hook_file_off(phdrs, HOOK2_VA)
    orig2_prolog = bytes(orig_data[h2off : h2off + HOOK2_PROLOG_LEN])
    if orig2_prolog.hex() != HOOK2_ORIG_HEX:
        raise RuntimeError(f"0x{HOOK2_VA:x} prolog uyusmuyor: {orig2_prolog.hex()} != {HOOK2_ORIG_HEX}")

    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="who_elf_") as td:
        rx, rw, rw_memsz, hook_fn_va, hook2_fn_va = _build_segments(orig_prolog, orig2_prolog, Path(td))

    # Dosyayi RW_VA + len(rw) (+ sayfa hizalama) boyutuna uzat
    rx_filesz = 0x1000 + len(rx)
    rw_filesz = len(rw)
    total_size = RW_VA + ((rw_filesz + 0xFFF) & ~0xFFF)
    if total_size < RW_VA + 0x1000:
        total_size = RW_VA + 0x1000

    out = bytearray(orig_data)
    out.extend(b"\x00" * (total_size - len(out)))

    # 1. Yeni PHDR tablosu (eski 14 + 2 yeni LOAD = 16 -> RX_VA = 0x11200000)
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

    # 2. Metadata / revert basligi (HDR_VA = 0x11200800)
    out[HDR_VA : HDR_VA + 8] = MAGIC
    struct.pack_into(
        "<QQQQHHH", out, HDR_VA + 8, orig_size, orig_phoff, HOOK_VA, HOOK2_VA, orig_phnum, HOOK_PROLOG_LEN, HOOK2_PROLOG_LEN
    )
    out[HDR_VA + 48 : HDR_VA + 48 + HOOK_PROLOG_LEN] = orig_prolog
    out[HDR_VA + 72 : HDR_VA + 72 + HOOK2_PROLOG_LEN] = orig2_prolog

    # 3. RX ve RW govdelerini yaz
    out[CODE_VA : CODE_VA + len(rx)] = rx
    out[RW_VA : RW_VA + len(rw)] = rw

    # 4. Ehdr guncelle (e_phoff, e_phnum)
    struct.pack_into("<Q", out, 32, RX_VA)
    struct.pack_into("<H", out, 56, new_phnum)

    # 5. 0x533a0d0 prologuna jmp rel32 __who_hook_on_json_request + NOP
    disp = hook_fn_va - (HOOK_VA + 5)
    tramp = b"\xe9" + struct.pack("<i", disp) + b"\x90" * (HOOK_PROLOG_LEN - 5)
    out[hoff : hoff + HOOK_PROLOG_LEN] = tramp

    # 6. 0xf48e5a0 prologuna jmp rel32 __who_hook_build_signin_url + NOP
    disp2 = hook2_fn_va - (HOOK2_VA + 5)
    tramp2 = b"\xe9" + struct.pack("<i", disp2) + b"\x90" * (HOOK2_PROLOG_LEN - 5)
    out[h2off : h2off + HOOK2_PROLOG_LEN] = tramp2

    _atomic_write(binary, out)
    print(
        f"[WHO] {binary}: UYGULANDI (rx={len(rx)}B rw={len(rw)}B hook=0x{hook_fn_va:x} "
        f"hook2=0x{hook2_fn_va:x} size={len(out)} phnum={new_phnum})"
    )
    if had_agent:
        subprocess.run([sys.executable, str(AGENT_LINK_PY), "apply", "--binary", str(binary)], check=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="VoidChrome WhoUsingChromePenceresi native ELF bağlayıcı")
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
