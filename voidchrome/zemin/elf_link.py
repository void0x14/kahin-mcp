#!/usr/bin/env python3
"""Freestanding C++/ASM compiler and ELF64 segment linker for VoidChrome zemin."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import struct
import subprocess
import sys

ZEMIN_DEFAULT_STUB_TABLE_RVA = 0x000008A0

ZEMIN_BLOB_MAGIC = b"ZEMINv01"
ZEMIN_ABI_VERSION = 1

ZEMIN_STUB_PROLOGUE = 1
ZEMIN_STUB_CALLSITE = 2

PT_LOAD = 1
PT_PHDR = 6
PF_X = 0x1
PF_W = 0x2
PF_R = 0x4

SHT_PROGBITS = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_RELA = 4
SHT_NOBITS = 8

R_X86_64_64 = 1
R_X86_64_PC32 = 2
R_X86_64_PLT32 = 4
R_X86_64_32 = 10
R_X86_64_32S = 11


def align_up(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


def parse_elf64_phdrs(data: bytes | bytearray | memoryview) -> tuple[int, int, list[dict]]:
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError("Input is not a little-endian ELF64 binary")
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize = struct.unpack_from("<H", data, 54)[0]
    e_phnum = struct.unpack_from("<H", data, 56)[0]
    if e_phentsize != 56:
        raise ValueError(f"Unexpected Elf64_Phdr size: {e_phentsize}")
    phdrs: list[dict] = []
    for idx in range(e_phnum):
        off = e_phoff + idx * e_phentsize
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = (
            struct.unpack_from("<IIQQQQQQ", data, off)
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
    return e_phoff, e_phnum, phdrs


def va_to_file_offset(phdrs: list[dict], va: int, length: int) -> int:
    for ph in phdrs:
        if ph["type"] != PT_LOAD or (ph["flags"] & PF_X) == 0:
            continue
        start = ph["vaddr"]
        end = start + ph["filesz"]
        if start <= va and va + length <= end:
            return ph["offset"] + (va - start)
    raise ValueError(f"VA 0x{va:x}+0x{length:x} not within an executable PT_LOAD")


def disasm_window(binary: Path, start_va: int, span: int = 32) -> list[tuple[int, int, str]]:
    proc = subprocess.run(
        [
            "llvm-objdump",
            "-d",
            "--no-show-raw-insn",
            f"--start-address=0x{start_va:x}",
            f"--stop-address=0x{start_va + span:x}",
            str(binary),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    raw: list[tuple[int, str]] = []
    for line in proc.stdout.splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]+):\s+(.+)$", line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        body = m.group(2).split("#", 1)[0].strip()
        body = re.sub(r"\s*<[^>]+>\s*$", "", body).strip()
        raw.append((addr, body))
    out: list[tuple[int, int, str]] = []
    for i in range(len(raw) - 1):
        out.append((raw[i][0], raw[i + 1][0], raw[i][1]))
    if raw:
        out.append((raw[-1][0], start_va + span, raw[-1][1]))
    return out


def read_nm_symbols(elf_path: Path) -> dict[str, int]:
    proc = subprocess.run(["nm", "-n", str(elf_path)], capture_output=True, text=True, check=True)
    syms: dict[str, int] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] != "U":
            syms[parts[2]] = int(parts[0], 16)
    return syms


def dump_elf_section(elf_path: Path, sec_name: str, out_file: Path) -> bytes:
    out_file.unlink(missing_ok=True)
    subprocess.run(
        ["llvm-objcopy", f"--dump-section={sec_name}={out_file}", str(elf_path), "/dev/null"],
        capture_output=True,
        text=True,
        check=False,
    )
    return out_file.read_bytes() if out_file.is_file() else b""


def read_data_relocs(elf_path: Path, rx_end: int) -> list[int]:
    proc = subprocess.run(["readelf", "-rW", str(elf_path)], capture_output=True, text=True, check=True)
    data_vas: set[int] = set()
    in_alloc_rela = False
    for line in proc.stdout.splitlines():
        if line.startswith("Relocation section '"):
            in_alloc_rela = ".rela.zemin." in line
            continue
        if not in_alloc_rela:
            continue
        m = re.match(r"^\s*([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+(R_X86_64_\S+)", line)
        if not m:
            continue
        off = int(m.group(1), 16)
        rtype = m.group(2)
        if off < rx_end and rtype in ("R_X86_64_64", "R_X86_64_32", "R_X86_64_32S"):
            raise RuntimeError(f"Absolute relocation {rtype} at RX VA 0x{off:x}")
        if off >= rx_end and rtype == "R_X86_64_64":
            data_vas.add(off)
    return sorted(data_vas)


def load_hotpatch_ranges(zemin_dir: Path, base_binary: Path) -> list[tuple[int, int]]:
    parent = str(zemin_dir.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    import hotpatch

    _, pdir = hotpatch.resolve_versioned_patch_dir(str(base_binary), zemin_dir.parent / "patches")
    entries = hotpatch.load_patches(["all"], pdir)
    return [(e["file_offset"], e["file_offset"] + len(e["new"])) for e in entries]


@dataclass
class StubSpec:
    idx: int
    target_va: int
    file_off: int
    kind: int
    patch_len: int
    site_mnem: str
    island_asm: list[str]
    callsite_callee_va: int


def rewrite_displaced_insns(idx: int, target_va: int, patch_len: int, insns: list[tuple[int, int, str]]) -> list[str]:
    local_addrs = {a for a, _, _ in insns}
    out = [f"  .globl __zemin_prologue_island_{idx}", f"  .hidden __zemin_prologue_island_{idx}", f"__zemin_prologue_island_{idx}:"]
    terminated = False
    for addr, nxt, body in insns:
        out.append(f".Lzemin_isl_{idx}_{addr:x}:")
        mnem = body.split()[0]
        if mnem == "int3" and terminated:
            continue

        def repl_rip(m: re.Match) -> str:
            disp = int(m.group(1), 0) if m.group(1) else 0
            return f"(__chrome_pie_base + 0x{nxt + disp:x})(%rip)"

        rewritten = re.sub(r"(-?0x[0-9a-fA-F]+|-?\d+)?\(%rip\)", repl_rip, body)
        parts = rewritten.split(None, 1)
        if len(parts) == 2 and (parts[0].startswith("j") or parts[0].startswith("call")) and not parts[1].startswith("*"):
            tm = re.match(r"^(0x[0-9a-fA-F]+|[0-9a-fA-F]+)$", parts[1].strip())
            if tm:
                tva = int(tm.group(1), 16)
                dest = f".Lzemin_isl_{idx}_{tva:x}" if tva in local_addrs else f"(__chrome_pie_base + 0x{tva:x})"
                rewritten = f"{parts[0]} {dest}"
        out.append(f"  {rewritten}")
        if mnem in ("ret", "retq", "jmp", "jmpq", "ud2", "hlt"):
            terminated = True
    if not terminated:
        out.append(f"  jmp (__chrome_pie_base + 0x{target_va + patch_len:x})")
    return out


def plan_stubs(
    stubs_blob: bytes,
    base_binary: Path,
    base_bytes: memoryview,
    phdrs: list[dict],
    hotpatch_ranges: list[tuple[int, int]],
    dt_init_tail_va: int,
    dt_init_tail_len: int,
) -> list[StubSpec]:
    if len(stubs_blob) % 64 != 0:
        raise ValueError(f"Invalid .zemin.stubs size: {len(stubs_blob)}")
    specs: list[StubSpec] = []
    used = list(hotpatch_ranges)
    init_off = va_to_file_offset(phdrs, dt_init_tail_va, dt_init_tail_len)
    used.append((init_off, init_off + dt_init_tail_len))

    for idx in range(len(stubs_blob) // 64):
        rec = stubs_blob[idx * 64 : (idx + 1) * 64]
        target_va = struct.unpack_from("<Q", rec, 0)[0]
        kind, req_len = struct.unpack_from("<II", rec, 32)
        expected = rec[40:56]
        expected_len = struct.unpack_from("<I", rec, 56)[0]

        insns = disasm_window(base_binary, target_va, 32)
        if not insns or insns[0][0] != target_va:
            raise ValueError(f"Stub {idx} target 0x{target_va:x} is not at an instruction boundary")

        if kind == ZEMIN_STUB_CALLSITE:
            a0, a1, body = insns[0]
            actual_len = a1 - a0
            if actual_len != 5 or (req_len not in (0, 5)):
                raise ValueError(f"Callsite stub {idx} at 0x{target_va:x} is {actual_len} bytes, expected 5")
            parts = body.split(None, 1)
            if len(parts) != 2 or not (parts[0].startswith("call") or parts[0].startswith("jmp")):
                raise ValueError(f"Callsite stub {idx} at 0x{target_va:x} unexpected insn: {body}")
            callee_va = int(parts[1].strip(), 16)
            site_mnem = "callq" if parts[0].startswith("call") else "jmp"
            island_asm: list[str] = []
        elif kind == ZEMIN_STUB_PROLOGUE:
            min_len = max(5, req_len)
            chosen: list[tuple[int, int, str]] = []
            for a0, a1, body in insns:
                chosen.append((a0, a1, body))
                if (a1 - target_va) >= min_len:
                    break
            actual_len = chosen[-1][1] - target_va
            if req_len != 0 and actual_len != req_len:
                raise ValueError(f"Stub {idx} at 0x{target_va:x} boundary {actual_len} != requested {req_len}")
            if actual_len < 5 or actual_len > 20:
                raise ValueError(f"Stub {idx} patch length {actual_len} outside 5..20")
            site_mnem = "jmp"
            callee_va = 0
            island_asm = rewrite_displaced_insns(idx, target_va, actual_len, chosen)
        else:
            raise ValueError(f"Unknown ZeminStubKind {kind} at stub {idx}")

        file_off = va_to_file_offset(phdrs, target_va, actual_len)
        if expected_len > 0 and bytes(base_bytes[file_off : file_off + expected_len]) != expected[:expected_len]:
            raise ValueError(f"Stub {idx} at 0x{target_va:x} failed expected byte prefix check")
        for u_start, u_end in used:
            if not (file_off + actual_len <= u_start or file_off >= u_end):
                raise ValueError(f"Stub {idx} at 0x{file_off:x}+0x{actual_len:x} overlaps 0x{u_start:x}..0x{u_end:x}")
        used.append((file_off, file_off + actual_len))
        specs.append(StubSpec(idx, target_va, file_off, kind, actual_len, site_mnem, island_asm, callee_va))
    return specs


def emit_generated_sources(work_dir: Path, specs: list[StubSpec], rela_qwords: int) -> tuple[Path, Path]:
    asm_path = work_dir / "zemin_gen_stubs.S"
    cc_path = work_dir / "zemin_gen_runtime.cc"
    slot_cnt = max(1, len(specs))

    asm = [
        '  .section .zemin.text, "ax", @progbits',
        "  .globl __zemin_init_preserve_regs",
        "  .hidden __zemin_init_preserve_regs",
        "  .type __zemin_init_preserve_regs, @function",
        "__zemin_init_preserve_regs:",
        "  pushq %rbp",
        "  movq %rsp, %rbp",
        "  andq $-16, %rsp",
        "  subq $208, %rsp",
        "  movq %rax, 0(%rsp)",
        "  movq %rcx, 8(%rsp)",
        "  movq %rdx, 16(%rsp)",
        "  movq %rsi, 24(%rsp)",
        "  movq %rdi, 32(%rsp)",
        "  movq %r8, 40(%rsp)",
        "  movq %r9, 48(%rsp)",
        "  movq %r10, 56(%rsp)",
        "  movq %r11, 64(%rsp)",
        "  movdqu %xmm0, 80(%rsp)",
        "  movdqu %xmm1, 96(%rsp)",
        "  movdqu %xmm2, 112(%rsp)",
        "  movdqu %xmm3, 128(%rsp)",
        "  movdqu %xmm4, 144(%rsp)",
        "  movdqu %xmm5, 160(%rsp)",
        "  movdqu %xmm6, 176(%rsp)",
        "  movdqu %xmm7, 192(%rsp)",
        "  call __zemin_runtime_init",
        "  movdqu 192(%rsp), %xmm7",
        "  movdqu 176(%rsp), %xmm6",
        "  movdqu 160(%rsp), %xmm5",
        "  movdqu 144(%rsp), %xmm4",
        "  movdqu 128(%rsp), %xmm3",
        "  movdqu 112(%rsp), %xmm2",
        "  movdqu 96(%rsp), %xmm1",
        "  movdqu 80(%rsp), %xmm0",
        "  movq 64(%rsp), %r11",
        "  movq 56(%rsp), %r10",
        "  movq 48(%rsp), %r9",
        "  movq 40(%rsp), %r8",
        "  movq 32(%rsp), %rdi",
        "  movq 24(%rsp), %rsi",
        "  movq 16(%rsp), %rdx",
        "  movq 8(%rsp), %rcx",
        "  movq 0(%rsp), %rax",
        "  movq %rbp, %rsp",
        "  popq %rbp",
        "  ret",
    ]
    for sp in specs:
        asm.extend(
            [
                f"  .globl __zemin_stub_entry_{sp.idx}",
                f"  .hidden __zemin_stub_entry_{sp.idx}",
                f"__zemin_stub_entry_{sp.idx}:",
                "  cmpl $2, __zemin_init_state(%rip)",
                f"  jne .Lzemin_lazy_{sp.idx}",
                f".Lzemin_fast_{sp.idx}:",
                f"  jmp *(__zemin_handler_slots + {sp.idx * 8})(%rip)",
                f".Lzemin_lazy_{sp.idx}:",
                "  call __zemin_init_preserve_regs",
                f"  jmp .Lzemin_fast_{sp.idx}",
            ]
        )
        asm.extend(sp.island_asm)

    asm.extend(
        [
            '  .section .zemin.rela_blob, "a", @progbits',
            "  .p2align 3",
            "  .globl __zemin_rela_table",
            "  .hidden __zemin_rela_table",
            "__zemin_rela_table:",
            f"  .zero {max(4, rela_qwords) * 8}",
            '  .section .zemin.bss, "aw", @nobits',
            "  .p2align 3",
            "  .globl __zemin_init_state",
            "  .hidden __zemin_init_state",
            "__zemin_init_state:",
            "  .zero 8",
            "  .globl __zemin_handler_slots",
            "  .hidden __zemin_handler_slots",
            "__zemin_handler_slots:",
            f"  .zero {slot_cnt * 8}",
            '  .section .note.GNU-stack, "", @progbits',
        ]
    )
    asm_path.write_text("\n".join(asm) + "\n", encoding="utf-8")

    cc_path.write_text(
        '#include "zemin_abi.h"\n'
        'extern "C" {\n'
        'extern uint32_t __zemin_init_state __attribute__((visibility("hidden")));\n'
        'extern const uint64_t __zemin_rela_table[] __attribute__((visibility("hidden")));\n'
        'typedef void (*ZeminInitFn)(void);\n'
        'extern ZeminInitFn __zemin_init_array_start[] __attribute__((visibility("hidden")));\n'
        'extern ZeminInitFn __zemin_init_array_end[] __attribute__((visibility("hidden")));\n'
        '__attribute__((visibility("hidden"))) void __zemin_runtime_init(void) {\n'
        '  uint32_t st = __atomic_load_n(&__zemin_init_state, __ATOMIC_ACQUIRE);\n'
        '  if (st == 2U) return;\n'
        '  uint32_t expected = 0U;\n'
        '  if (!__atomic_compare_exchange_n(&__zemin_init_state, &expected, 1U, false,\n'
        '                                   __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {\n'
        '    while (__atomic_load_n(&__zemin_init_state, __ATOMIC_ACQUIRE) != 2U) {\n'
        '      __builtin_ia32_pause();\n'
        '    }\n'
        '    return;\n'
        '  }\n'
        '  uintptr_t base = zemin_pie_base();\n'
        '  uint64_t add_cnt = __zemin_rela_table[0];\n'
        '  uint64_t pair_cnt = __zemin_rela_table[1];\n'
        '  const uint64_t* p = &__zemin_rela_table[2];\n'
        '  for (uint64_t i = 0; i < add_cnt; ++i) {\n'
        '    *reinterpret_cast<uint64_t*>(base + p[i]) += base;\n'
        '  }\n'
        '  const uint64_t* pairs = p + add_cnt;\n'
        '  for (uint64_t i = 0; i < pair_cnt; ++i) {\n'
        '    uint64_t slot_va = pairs[i * 2 + 0];\n'
        '    uint64_t target_va = pairs[i * 2 + 1];\n'
        '    *reinterpret_cast<uint64_t*>(base + slot_va) = base + target_va;\n'
        '  }\n'
        '  for (ZeminInitFn* fn = __zemin_init_array_start; fn < __zemin_init_array_end; ++fn) {\n'
        '    if (*fn) (*fn)();\n'
        '  }\n'
        '  __atomic_store_n(&__zemin_init_state, 2U, __ATOMIC_RELEASE);\n'
        '}\n'
        '}\n',
        encoding="utf-8",
    )
    return asm_path, cc_path


def write_linker_script(lds_path: Path, lds_defs: str, code_start_va: int) -> None:
    lds_path.write_text(
        lds_defs
        + "SECTIONS {\n"
        f"  . = 0x{code_start_va:x};\n"
        "  .zemin.rx : ALIGN(16) {\n"
        "    __zemin_rx_start = .;\n"
        "    *(.zemin.text .zemin.text.* .text .text.*)\n"
        "    . = ALIGN(16);\n"
        "    *(.zemin.rodata .zemin.rodata.* .rodata .rodata.*)\n"
        "    . = ALIGN(8);\n"
        "    KEEP(*(.zemin.rela_blob))\n"
        "    __zemin_rx_end = .;\n"
        "  }\n"
        "  . = ALIGN(0x1000);\n"
        "  .zemin.data : ALIGN(16) {\n"
        "    __zemin_rw_start = .;\n"
        "    __zemin_stubs_start = .;\n"
        "    KEEP(*(.zemin.stubs .zemin.stubs.*))\n"
        "    __zemin_stubs_end = .;\n"
        "    . = ALIGN(8);\n"
        "    __zemin_init_array_start = .;\n"
        "    KEEP(*(.init_array .init_array.* .ctors .ctors.*))\n"
        "    __zemin_init_array_end = .;\n"
        "    . = ALIGN(16);\n"
        "    *(.zemin.data .zemin.data.* .data.rel.ro .data.rel.ro.* .data .data.*)\n"
        "    . = ALIGN(8);\n"
        "    __zemin_got_start = .;\n"
        "    *(.got .got.plt)\n"
        "    __zemin_got_end = .;\n"
        "    __zemin_rw_filesz_end = .;\n"
        "  }\n"
        "  .zemin.bss (NOLOAD) : ALIGN(16) {\n"
        "    *(.zemin.bss .zemin.bss.* .bss .bss.* COMMON)\n"
        "    . = ALIGN(16);\n"
        "    __zemin_rw_end = .;\n"
        "  }\n"
        "  /DISCARD/ : {\n"
        "    *(.eh_frame* .note.GNU-stack .comment .llvm_addrsig)\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )


def emit_partial_fallback(work_dir: Path) -> Path:
    fb = work_dir / "zemin_partial_fallback.cc"
    fb.write_text(
        '#include "zemin_abi.h"\n'
        'extern "C" {\n'
        "__attribute__((weak)) bool zemin_bridge_post_threadpool_task(void (*)(void*), void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_bridge_post_ui_task(void (*)(void*), void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_bridge_post_ui_delayed_task(void (*)(void*), void*, uint32_t) { return false; }\n"
        "__attribute__((weak)) size_t zemin_bridge_collect_frames(void*, ZeminFrameDesc*, size_t) { return 0; }\n"
        "__attribute__((weak)) void* zemin_bridge_primary_main_rfh(void*) { return nullptr; }\n"
        "__attribute__((weak)) bool zemin_bridge_is_loading(void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_eval_js_ui(void*, void*, const char*, size_t, void (*)(void*, int, const char*, size_t), void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_capturer_acquire_ui(void*) { return false; }\n"
        "__attribute__((weak)) void zemin_cap_capturer_release_ui(void*) {}\n"
        "__attribute__((weak)) bool zemin_cap_capture_rgba_ui(void*, int, int, int, int, void (*)(void*, int, const uint8_t*, int, int, float), void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_mouse_event_ui(void*, int, float, float, int, float, float) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_key_event_ui(void*, int, int, const char*) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_net_register_ui(void*, ZeminNetCallback, void*) { return false; }\n"
        "__attribute__((weak)) void zemin_cap_net_unregister_ui(void*) {}\n"
        "__attribute__((weak)) bool zemin_cap_net_resume_ui(void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_net_fulfill_ui(void*, int, const char*, const uint8_t*, size_t) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_cookies_get_ui(void*, const char*, void (*)(void*, int, const char*, size_t), void*) { return false; }\n"
        "__attribute__((weak)) bool zemin_cap_cookie_set_ui(void*, const char*, const char*, void (*)(void*, int), void*) { return false; }\n"
        "}\n",
        encoding="utf-8",
    )
    return fb


def compile_sources(
    zemin_dir: Path,
    work_dir: Path,
    rx_va: int,
    capability_src: Path | None,
    allow_partial: bool,
) -> tuple[list[str], list[Path]]:
    cxx_flags = [
        "clang++",
        "-std=c++20",
        "-O2",
        "-fPIC",
        "-fno-plt",
        "-fvisibility=hidden",
        "-fno-exceptions",
        "-fno-rtti",
        "-fno-threadsafe-statics",
        "-fno-stack-protector",
        "-mno-red-zone",
        "-DZEMIN_USE_RESOLVED_HEADER",
        f"-DZEMIN_SEG_RX_VA=0x{rx_va:x}ULL",
        f"-DZEMIN_BLOB_HDR_VA=0x{rx_va + 0x800:x}ULL",
        f"-I{work_dir}",
        f"-I{zemin_dir}",
    ]
    objs: list[Path] = []
    tramp_o = work_dir / "trampoline.o"
    subprocess.run(["clang", "-fPIC", "-c", str(zemin_dir / "trampoline.S"), "-o", str(tramp_o)], check=True)
    objs.append(tramp_o)

    if capability_src is None:
        solver_src = zemin_dir / "TamOtonomCaptchaSolver.cc"
        capability_src = solver_src if solver_src.is_file() else (zemin_dir / "capability_slot.cc")
    cc_list: list[tuple[str, Path]] = [
        ("zemin_core.o", zemin_dir / "zemin_core.cc"),
        ("zemin_scope.o", zemin_dir / "zemin_scope.cc"),
        ("capability_slot.o", capability_src),
    ]
    for bname in ("bridge_lifecycle.cc", "bridge_capabilities.cc"):
        bp = zemin_dir / bname
        if bp.is_file():
            cc_list.append((bname.replace(".cc", ".o"), bp))
        elif not allow_partial:
            raise FileNotFoundError(f"Required source missing: {bp}")

    if allow_partial:
        cc_list.append(("partial_fallback.o", emit_partial_fallback(work_dir)))

    for oname, src in cc_list:
        out_o = work_dir / oname
        subprocess.run([*cxx_flags, "-c", str(src), "-o", str(out_o)], check=True)
        objs.append(out_o)
    return cxx_flags, objs


def assemble_site_branches(
    work_dir: Path,
    dt_init_tail_va: int,
    dt_init_tail_len: int,
    init_target_va: int,
    specs: list[StubSpec],
    syms: dict[str, int],
) -> tuple[bytes, list[bytes]]:
    s_path = work_dir / "site_branches.S"
    o_path = work_dir / "site_branches.o"
    e_path = work_dir / "site_branches.elf"
    lds_path = work_dir / "site_branches.lds"

    asm = [
        '  .section .site_init, "ax", @progbits',
        "  jmp __target_init",
    ]
    lds_syms = [f"__target_init = 0x{init_target_va:x};"]
    site_lines = [(dt_init_tail_va, f"  .site_init 0x{dt_init_tail_va:x} : {{ *(.site_init) }}")]
    for sp in specs:
        entry_va = syms[f"__zemin_stub_entry_{sp.idx}"]
        lds_syms.insert(0, f"__target_{sp.idx} = 0x{entry_va:x};")
        site_lines.append((sp.target_va, f"  .site_{sp.idx} 0x{sp.target_va:x} : {{ *(.site_{sp.idx}) }}"))
        asm.append(f'  .section .site_{sp.idx}, "ax", @progbits')
        asm.append(f"  {sp.site_mnem} __target_{sp.idx}")
        if sp.patch_len > 5:
            asm.append(f"  .nops {sp.patch_len - 5}")
    asm.append('  .section .note.GNU-stack, "", @progbits')
    site_lines.sort(key=lambda item: item[0])
    lds = [
        *lds_syms,
        "SECTIONS {",
        *[line for _, line in site_lines],
        "  /DISCARD/ : { *(.note.GNU-stack .comment .eh_frame*) }",
        "}",
    ]

    s_path.write_text("\n".join(asm) + "\n", encoding="utf-8")
    lds_path.write_text("\n".join(lds) + "\n", encoding="utf-8")
    subprocess.run(["clang", "-c", str(s_path), "-o", str(o_path)], check=True)
    subprocess.run(["ld.lld", "--noinhibit-exec", "-e", "0", "-T", str(lds_path), str(o_path), "-o", str(e_path)], check=True)

    tmp_bin = work_dir / "site_tmp.bin"
    init_bytes = dump_elf_section(e_path, ".site_init", tmp_bin)
    if len(init_bytes) != dt_init_tail_len:
        raise RuntimeError(f"Unexpected .site_init size: {len(init_bytes)}")
    stub_bytes: list[bytes] = []
    for sp in specs:
        sb = dump_elf_section(e_path, f".site_{sp.idx}", tmp_bin)
        if len(sb) != sp.patch_len:
            raise RuntimeError(f"Unexpected .site_{sp.idx} size: {len(sb)} != {sp.patch_len}")
        stub_bytes.append(sb)
    return init_bytes, stub_bytes


def link_zemin_sections(
    zemin_dir: Path,
    base_binary: Path,
    base_view: memoryview,
    phdrs: list[dict],
    work_dir: Path,
    report: object,
    capability_src: Path | None,
    allow_partial: bool,
) -> tuple[bytes, bytes, dict[str, int], list[StubSpec]]:
    import sym_resolver

    sym_resolver.emit_header(report, work_dir / "zemin_syms_resolved.h")
    rx_va = report.rx_va
    code_start_va = rx_va + 0x1000
    cxx_flags, objs = compile_sources(zemin_dir, work_dir, rx_va, capability_src, allow_partial)
    merged_o = work_dir / "merged_base.o"
    subprocess.run(["ld.lld", "-r", *[str(o) for o in objs], "-o", str(merged_o)], check=True)

    stubs_blob = dump_elf_section(merged_o, ".zemin.stubs", work_dir / "stubs_raw.bin")
    hotpatch_ranges = load_hotpatch_ranges(zemin_dir, base_binary)
    specs = plan_stubs(
        stubs_blob, base_binary, base_view, phdrs, hotpatch_ranges,
        report.dt_init_tail_va, report.dt_init_tail_len,
    )

    lds_path = work_dir / "zemin.lds"
    write_linker_script(lds_path, sym_resolver.emit_lds_defs(report), code_start_va)

    asm1, cc1 = emit_generated_sources(work_dir, specs, rela_qwords=32)
    gen_s_o = work_dir / "zemin_gen_stubs.o"
    gen_c_o = work_dir / "zemin_gen_runtime.o"
    subprocess.run(["clang", "-fPIC", "-c", str(asm1), "-o", str(gen_s_o)], check=True)
    subprocess.run([*cxx_flags, "-c", str(cc1), "-o", str(gen_c_o)], check=True)

    pass1_elf = work_dir / "zemin_pass1.elf"
    subprocess.run(
        ["ld.lld", "-e", "0", "-T", str(lds_path), "--emit-relocs", "--no-undefined", str(merged_o), str(gen_s_o), str(gen_c_o), "-o", str(pass1_elf)],
        check=True,
    )
    syms1 = read_nm_symbols(pass1_elf)
    relocs1 = read_data_relocs(pass1_elf, syms1["__zemin_rw_start"])
    got_cnt1 = max(0, (syms1["__zemin_got_end"] - syms1["__zemin_got_start"]) // 8)
    needed_qwords = 2 + len(relocs1) + got_cnt1 + 4 * len(specs) + 8

    asm2, _ = emit_generated_sources(work_dir, specs, rela_qwords=needed_qwords)
    subprocess.run(["clang", "-fPIC", "-c", str(asm2), "-o", str(gen_s_o)], check=True)
    final_elf = work_dir / "zemin_final.elf"
    subprocess.run(
        ["ld.lld", "-e", "0", "-T", str(lds_path), "--emit-relocs", "--no-undefined", str(merged_o), str(gen_s_o), str(gen_c_o), "-o", str(final_elf)],
        check=True,
    )

    syms = read_nm_symbols(final_elf)
    rx_blob = bytearray(dump_elf_section(final_elf, ".zemin.rx", work_dir / "rx.bin"))
    rw_blob = bytearray(dump_elf_section(final_elf, ".zemin.data", work_dir / "rw.bin"))
    rw_start = syms["__zemin_rw_start"]

    reloc_set = set(read_data_relocs(final_elf, rw_start))
    for gva in range(syms["__zemin_got_start"], syms["__zemin_got_end"], 8):
        if struct.unpack_from("<Q", rw_blob, gva - rw_start)[0] != 0:
            reloc_set.add(gva)
    sorted_relocs = sorted(reloc_set)

    stubs_off = syms["__zemin_stubs_start"] - rw_start
    handler_slots_va = syms["__zemin_handler_slots"]
    pairs: list[tuple[int, int]] = []
    for sp in specs:
        h_va = struct.unpack_from("<Q", rw_blob, stubs_off + sp.idx * 64 + 8)[0]
        orig_slot_va = struct.unpack_from("<Q", rw_blob, stubs_off + sp.idx * 64 + 16)[0]
        orig_target_va = syms[f"__zemin_prologue_island_{sp.idx}"] if sp.kind == ZEMIN_STUB_PROLOGUE else sp.callsite_callee_va
        pairs.append((handler_slots_va + sp.idx * 8, h_va))
        if orig_slot_va != 0:
            pairs.append((orig_slot_va, orig_target_va))

    flat_qwords = [len(sorted_relocs), len(pairs), *sorted_relocs]
    for s_va, t_va in pairs:
        flat_qwords.extend((s_va, t_va))
    rela_off = syms["__zemin_rela_table"] - code_start_va
    struct.pack_into(f"<{len(flat_qwords)}Q", rx_blob, rela_off, *flat_qwords)
    return bytes(rx_blob), bytes(rw_blob), syms, specs


def pack_phdr_table(orig_phdrs: list[dict], rx_va: int, rx_size: int, rw_va: int, rw_filesz: int, rw_memsz: int) -> bytes:
    new_total = len(orig_phdrs) + 2
    phdr_bytes = new_total * 56
    entries: list[dict] = []
    inserted = False
    last_load_idx = max(i for i, p in enumerate(orig_phdrs) if p["type"] == PT_LOAD)
    for i, p in enumerate(orig_phdrs):
        cur = dict(p)
        if cur["type"] == PT_PHDR:
            cur["offset"] = rx_va
            cur["vaddr"] = rx_va
            cur["paddr"] = rx_va
            cur["filesz"] = phdr_bytes
            cur["memsz"] = phdr_bytes
        entries.append(cur)
        if i == last_load_idx and not inserted:
            entries.append(
                {
                    "type": PT_LOAD,
                    "flags": PF_R | PF_X,
                    "offset": rx_va,
                    "vaddr": rx_va,
                    "paddr": rx_va,
                    "filesz": rx_size,
                    "memsz": rx_size,
                    "align": 0x1000,
                }
            )
            entries.append(
                {
                    "type": PT_LOAD,
                    "flags": PF_R | PF_W,
                    "offset": rw_va,
                    "vaddr": rw_va,
                    "paddr": rw_va,
                    "filesz": rw_filesz,
                    "memsz": rw_memsz,
                    "align": 0x1000,
                }
            )
            inserted = True
    out = bytearray()
    for e in entries:
        out.extend(
            struct.pack(
                "<IIQQQQQQ",
                e["type"],
                e["flags"],
                e["offset"],
                e["vaddr"],
                e["paddr"],
                e["filesz"],
                e["memsz"],
                e["align"],
            )
        )
    return bytes(out)


def pack_blob_header(
    version: str,
    build_id_hex: str,
    orig_size: int,
    orig_phoff: int,
    orig_phnum: int,
    record_count: int,
    table_rva: int,
    payload_off: int,
    payload_size: int,
    rx_va: int,
    rx_size: int,
    rw_va: int,
    rw_filesz: int,
    rw_memsz: int,
) -> bytes:
    ver_padded = version.encode("ascii").ljust(28, b"\x00")[:28]
    bid_bytes = bytes.fromhex(build_id_hex.ljust(40, "0")[:40])
    head = ZEMIN_BLOB_MAGIC + struct.pack("<II", ZEMIN_ABI_VERSION, 0) + bid_bytes + ver_padded
    tail = struct.pack(
        "<QQHHIQQQQQQQ",
        orig_size,
        orig_phoff,
        orig_phnum,
        record_count,
        table_rva,
        payload_off,
        payload_size,
        rx_va,
        rx_size,
        rw_va,
        rw_filesz,
        rw_memsz,
    )
    return head + tail


def build_and_link(
    base_binary: Path,
    output_binary: Path,
    zemin_dir: Path,
    work_dir: Path,
    capability_src: Path | None = None,
    payload_path: Path | None = None,
    allow_partial: bool = False,
    resolved_report: object | None = None,
) -> dict[str, int]:
    if str(zemin_dir) not in sys.path:
        sys.path.insert(0, str(zemin_dir))
    import sym_resolver

    report = resolved_report if resolved_report is not None else sym_resolver.resolve_for_binary(base_binary)
    if not report.ok:
        raise RuntimeError(f"Symbol resolution incomplete: {len(report.unresolved)} unresolved")

    rx_va = report.rx_va
    blob_hdr_va = rx_va + 0x800
    code_start_va = rx_va + 0x1000
    dt_va = report.dt_init_tail_va
    dt_len = report.dt_init_tail_len

    work_dir.mkdir(parents=True, exist_ok=True)
    raw = bytearray(base_binary.read_bytes())
    orig_size = len(raw)
    orig_phoff, orig_phnum, orig_phdrs = parse_elf64_phdrs(raw)

    rx_blob, rw_blob, syms, specs = link_zemin_sections(
        zemin_dir=zemin_dir,
        base_binary=base_binary,
        base_view=memoryview(raw),
        phdrs=orig_phdrs,
        work_dir=work_dir,
        report=report,
        capability_src=capability_src,
        allow_partial=allow_partial,
    )
    init_bytes, stub_bytes = assemble_site_branches(
        work_dir=work_dir,
        dt_init_tail_va=dt_va,
        dt_init_tail_len=dt_len,
        init_target_va=syms["__zemin_dt_init_tail"],
        specs=specs,
        syms=syms,
    )

    init_off = va_to_file_offset(orig_phdrs, dt_va, dt_len)
    records = bytearray()
    records.extend(struct.pack("<QI20s", init_off, dt_len, bytes(raw[init_off : init_off + dt_len])))
    raw[init_off : init_off + dt_len] = init_bytes
    for sp, sb in zip(specs, stub_bytes):
        records.extend(struct.pack("<QI20s", sp.file_off, sp.patch_len, bytes(raw[sp.file_off : sp.file_off + sp.patch_len])))
        raw[sp.file_off : sp.file_off + sp.patch_len] = sb

    rec_cnt = 1 + len(specs)
    rx_end_code = code_start_va + len(rx_blob)
    if ZEMIN_DEFAULT_STUB_TABLE_RVA + len(records) <= 0x1000:
        table_rva = ZEMIN_DEFAULT_STUB_TABLE_RVA
        rx_size = rx_end_code - rx_va
    else:
        table_va = align_up(rx_end_code, 8)
        table_rva = table_va - rx_va
        rx_size = table_va + len(records) - rx_va

    rw_va = syms["__zemin_rw_start"]
    rw_filesz = len(rw_blob)
    rw_memsz = max(rw_filesz, syms["__zemin_rw_end"] - rw_va)

    payload_bytes = payload_path.read_bytes() if payload_path else b""
    payload_size = len(payload_bytes)
    payload_off = align_up(rw_va + rw_filesz, 0x1000) if payload_size > 0 else 0

    phdr_table = pack_phdr_table(orig_phdrs, rx_va, rx_size, rw_va, rw_filesz, rw_memsz)
    blob_hdr = pack_blob_header(
        report.version, report.build_id,
        orig_size, orig_phoff, orig_phnum, rec_cnt, table_rva,
        payload_off, payload_size, rx_va, rx_size, rw_va, rw_filesz, rw_memsz,
    )
    raw[32:40] = struct.pack("<Q", rx_va)
    raw[56:58] = struct.pack("<H", orig_phnum + 2)

    with output_binary.open("wb") as out_f:
        out_f.write(raw)
        out_f.seek(rx_va)
        out_f.write(phdr_table)
        out_f.seek(blob_hdr_va)
        out_f.write(blob_hdr)
        out_f.seek(rx_va + table_rva)
        out_f.write(records)
        out_f.seek(code_start_va)
        out_f.write(rx_blob)
        out_f.seek(rw_va)
        out_f.write(rw_blob)
        if payload_size > 0:
            out_f.seek(payload_off)
            out_f.write(payload_bytes)
    output_binary.chmod(0o755)
    return {
        "stub_count": rec_cnt,
        "rx_va": rx_va,
        "rx_size": rx_size,
        "rw_va": rw_va,
        "rw_filesz": rw_filesz,
        "rw_memsz": rw_memsz,
        "payload_off": payload_off,
        "payload_size": payload_size,
    }
