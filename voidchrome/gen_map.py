#!/usr/bin/env python3
"""Generate machine-readable voidchrome/MAP.json from patches/150.0.7871.114."""

from __future__ import annotations

import glob
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = "150.0.7871.114"
PATCH_DIR = ROOT / "patches" / VERSION
OUT_PATH = ROOT / "MAP.json"
HTML_PATH = ROOT.parent / "docs" / "map.html"
HTML_MARKER = "/*__VOIDCHROME_MAP_DATA__*/"


def _infer_target(rel: str, data: dict) -> str:
    if isinstance(data.get("hedef"), str):
        return data["hedef"]
    if isinstance(data.get("target"), str):
        return data["target"]
    if "optguide" in rel:
        return "~/.config/google-chrome/OptGuideOnDeviceModel/.../liboptimization_guide_internal.so"
    if "soda" in rel:
        return "~/.config/google-chrome/SODA/1.2.12/SODAFiles/libsoda.so"
    return "/opt/google/chrome/chrome"


def build_map() -> dict:
    groups = []
    total = 0
    for path in sorted(glob.glob(str(PATCH_DIR / "**" / "*.json"), recursive=True)):
        rel = os.path.relpath(path, PATCH_DIR)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        patches = data.get("patches") or []
        total += len(patches)
        notes = data.get("notlar") or data.get("notes") or ""
        if isinstance(notes, list):
            notes = " | ".join(str(x) for x in notes[:3])
        items = []
        for p in patches:
            off = p.get("offset")
            why = p.get("why") or p.get("aciklama") or p.get("desc") or p.get("note") or p.get("name") or ""
            items.append({
                "offset": hex(off) if isinstance(off, int) else str(off),
                "va": p.get("va") or "",
                "len": len(p.get("original", "")) // 2,
                "why": str(why)[:140],
            })
        groups.append({
            "file": rel,
            "name": Path(rel).stem,
            "target": _infer_target(rel, data),
            "count": len(patches),
            "notes": str(notes)[:220],
            "patches": items,
        })

    return {
        "schema": "voidchrome-map/v1",
        "chrome_version": VERSION,
        "binary": "/opt/google/chrome/chrome",
        "elf_layout": {
            "chrome": {
                "LOAD0_rodata": {"off": "0x0", "va": "0x0", "size": "0x2f9f660", "delta": "0x0"},
                "LOAD1_text": {"off": "0x2fa0000", "va": "0x2fa1000", "size": "0xd0d4b50", "delta": "+0x1000"},
                "LOAD2_rw": {"off": "0x10074b60", "va": "0x10076b60"},
                "LOAD3_rw": {"off": "0x10b84000", "va": "0x10b87000"},
            },
            "libsoda": {
                "path": "~/.config/google-chrome/SODA/1.2.12/SODAFiles/libsoda.so",
                "LOAD0_rx": {"off": "0x0", "va": "0x0", "size": "0x67c3030", "delta": "0x0"},
            },
        },
        "invariants": [
            "Tum yamalar IN-PLACE (len(original) == len(replacement), dosya boyutu degismez).",
            "Disk + canli surec (/proc/<pid>/mem) zero-restart uygulama: sudo python3 voidchrome/hotpatch.py apply <dosya.json>",
            "Chrome'da --disable-gpu ve --user-data-dir yasak; gercek acik Chrome 127.0.0.1:9222 uzerinden kullanilir.",
            "Runtime hata/ozellik analizinde ONCE canli dinamik olcum (sudo gdb), sonra nokta atisi statik.",
        ],
        "total_groups": len(groups),
        "total_patches": total,
        "groups": groups,
    }


def main() -> None:
    payload = build_map()
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size} bytes, {payload['total_groups']} groups, {payload['total_patches']} patches)")
    if HTML_PATH.is_file():
        html = HTML_PATH.read_text(encoding="utf-8")
        if HTML_MARKER in html:
            import re
            embedded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            updated = re.sub(
                r"const MAP_DATA = /\*__VOIDCHROME_MAP_DATA__\*/.*?;\n",
                lambda _: f"const MAP_DATA = {HTML_MARKER}{embedded};\n",
                html,
                count=1,
                flags=re.S,
            )
            HTML_PATH.write_text(updated, encoding="utf-8")
            print(f"Synced {HTML_PATH} ({HTML_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
