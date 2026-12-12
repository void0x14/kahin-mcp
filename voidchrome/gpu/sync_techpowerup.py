#!/usr/bin/env python3
"""Build complete, architecture-accurate VoidChrome GPU DB from TechPowerUp (1986-2026)."""
import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

DATASET_URL = "https://raw.githubusercontent.com/RonnyMuthomi/GPUs-Specs/main/gpu_1986-2026.csv"
OUT_PATH = Path(__file__).resolve().parent / "profiles.json"

COMPUTE_ONLY_RE = re.compile(
    r"\b(tesla|instinct|cmp|grid|hgx|dgx|b200|b100|h200|h100|a100|a800|a30|a16|a10|a2|v100|p100|p40|p4|t4|l40s?|l4|mi\d{2,3}|quadro sync|mining|crypto)\b",
    re.I,
)


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "gpu"


def parse_year(row: dict) -> int:
    for col in ("Graphics Card__Release Date", "Mobile Graphics__Release Date", "Integrated Graphics__Release Date",
                "Graphics Card__Announced", "Mobile Graphics__Announced", "Integrated Graphics__Announced"):
        m = re.search(r"\b(19\d{2}|20\d{2})\b", (row.get(col) or ""))
        if m:
            return int(m.group(1))
    return 0


def parse_gl_version(row: dict) -> float:
    m = re.search(r"(\d+\.\d+)", (row.get("Graphics Features__OpenGL") or ""))
    return float(m.group(1)) if m else 0.0


def parse_memory_mb(row: dict) -> int:
    val = (row.get("Top__MEMORY SIZE") or row.get("Memory__Memory Size") or "").strip()
    m = re.search(r"([\d.]+)\s*(GB|MB|KB)", val, re.I)
    if not m:
        return 0
    num, unit = float(m.group(1)), m.group(2).upper()
    if unit == "GB":
        return int(round(num * 1024))
    if unit == "MB":
        return int(round(num))
    return 0


def detect_form(row: dict) -> str:
    if (row.get("Mobile Graphics__Release Date") or row.get("Mobile Graphics__Generation") or "").strip():
        return "laptop"
    if (row.get("Integrated Graphics__Release Date") or row.get("Integrated Graphics__Generation") or "").strip():
        return "igpu"
    name = (row.get("Name") or "").lower()
    if any(k in name for k in ("laptop", "mobile", "max-q", "go ")):
        return "laptop"
    if any(k in name for k in ("uhd ", "hd graphics", "iris", "igp", "integrated")):
        return "igpu"
    return "desktop"


def detect_tier(mem_mb: int, name: str, form: str) -> str:
    low = name.lower()
    if form == "igpu":
        return "entry"
    if mem_mb >= 12288 or any(k in low for k in ("5090", "5080", "4090", "4080", "3090", "3080", "7900", "7800", "6950", "6900", "6800", "titan")):
        return "high"
    if mem_mb >= 6144 or any(k in low for k in ("4070", "4060", "3070", "3060", "2080", "2070", "2060", "7700", "7600", "6700", "6600", "5700", "a770", "a750", "a580")):
        return "mid"
    return "entry"


def is_consumer_webgl2(brand: str, name: str, year: int, gl_ver: float, vulkan: str, outputs: str) -> bool:
    if brand.lower() not in ("nvidia", "amd", "intel"):
        return False
    if year < 2016 or gl_ver < 4.5 or not vulkan:
        return False
    if COMPUTE_ONLY_RE.search(name):
        return False
    if "no outputs" in (outputs or "").lower():
        return False
    # Exclude obscure embedded/OEM/workstation-only SKUs from random consumer pool
    low = name.lower()
    if any(k in low for k in ("embedded", "mxm", "barco", "nvs ", "quadro ", "rtx a", "rtx pro", "firepro", "radeon pro", "w6", "w7", "w5", "d300", "d500", "d700")):
        return False
    return True


def format_renderer_and_limits(brand: str, name: str, chip: str, arch: str, gl_ver: float) -> tuple[str, str, dict]:
    b = brand.strip()
    bl = b.lower()
    al = (arch or "").lower()
    clean_name = name.strip()
    chip_clean = re.sub(r"[^a-zA-Z0-9 _-]", "", chip or "").strip()

    if bl == "nvidia":
        full = clean_name if clean_name.lower().startswith("nvidia") else f"NVIDIA {clean_name}"
        renderer = f"{full}/PCIe/SSE2"
        if gl_ver >= 4.5 and any(k in al for k in ("blackwell", "ada", "ampere", "turing", "volta", "pascal")):
            max_tex, unif, vary, pts = 32768, 4096, 31, 2047
        elif gl_ver >= 4.3:
            max_tex, unif, vary, pts = 16384, 4096, 31, 1898
        else:
            max_tex, unif, vary, pts = 8192, 1024, 15, 63
        return "NVIDIA", renderer, {
            "max_texture_size": max_tex, "max_viewport_dim": max_tex, "max_renderbuffer_size": max_tex,
            "max_cube_map_texture_size": max_tex, "max_vertex_attribs": 16,
            "max_texture_image_units": 32 if gl_ver >= 4.3 else 16,
            "max_vertex_texture_image_units": 32 if gl_ver >= 4.3 else 16,
            "max_combined_texture_image_units": 192 if gl_ver >= 4.3 else 80,
            "max_vertex_uniform_vectors": unif, "max_fragment_uniform_vectors": unif,
            "max_varying_vectors": vary, "max_point_size": pts,
        }

    if bl in ("amd", "ati"):
        full = clean_name if clean_name.lower().startswith(("amd", "ati")) else f"{b} {clean_name}"
        chip_tag = slugify(chip_clean).replace("-", "") if chip_clean else "gpu"
        if any(k in al for k in ("rdna", "gcn", "cdna")):
            drv = f"radeonsi {chip_tag} ACO" if gl_ver >= 4.5 else f"radeonsi {chip_tag} LLVM"
            max_tex, unif, vary, pts = 16384, 4096, 32, 2048
        elif "terascale" in al:
            drv = f"r600 {chip_tag}"
            max_tex, unif, vary, pts = 16384, 1024, 32, 256
        else:
            drv = chip_tag
            max_tex, unif, vary, pts = 4096, 256, 15, 64
        renderer = f"{full} ({drv})"
        return ("AMD" if bl == "amd" else "ATI"), renderer, {
            "max_texture_size": max_tex, "max_viewport_dim": max_tex, "max_renderbuffer_size": max_tex,
            "max_cube_map_texture_size": max_tex, "max_vertex_attribs": 16,
            "max_texture_image_units": 32 if gl_ver >= 4.5 else 16,
            "max_vertex_texture_image_units": 32 if gl_ver >= 4.5 else 16,
            "max_combined_texture_image_units": 192 if gl_ver >= 4.5 else 80,
            "max_vertex_uniform_vectors": unif, "max_fragment_uniform_vectors": unif,
            "max_varying_vectors": vary, "max_point_size": pts,
        }

    if bl == "intel":
        full = clean_name if "intel" in clean_name.lower() else f"Intel(R) {clean_name}"
        suffix = f" ({chip_clean})" if chip_clean else ""
        renderer = f"Mesa {full}{suffix}"
        max_tex = 16384 if gl_ver >= 4.3 else 8192
        unif = 4096 if gl_ver >= 4.5 else 1024
        return "Intel", renderer, {
            "max_texture_size": max_tex, "max_viewport_dim": max_tex, "max_renderbuffer_size": max_tex,
            "max_cube_map_texture_size": max_tex, "max_vertex_attribs": 16,
            "max_texture_image_units": 32 if gl_ver >= 4.5 else 16,
            "max_vertex_texture_image_units": 32 if gl_ver >= 4.5 else 16,
            "max_combined_texture_image_units": 192 if gl_ver >= 4.5 else 80,
            "max_vertex_uniform_vectors": unif, "max_fragment_uniform_vectors": unif,
            "max_varying_vectors": 32 if gl_ver >= 4.5 else 16, "max_point_size": 255,
        }

    renderer = f"{b} {clean_name}" if not clean_name.lower().startswith(bl) else clean_name
    return b, renderer, {
        "max_texture_size": 8192, "max_viewport_dim": 8192, "max_renderbuffer_size": 8192,
        "max_cube_map_texture_size": 8192, "max_vertex_attribs": 16, "max_texture_image_units": 16,
        "max_vertex_texture_image_units": 16, "max_combined_texture_image_units": 80,
        "max_vertex_uniform_vectors": 1024, "max_fragment_uniform_vectors": 1024,
        "max_varying_vectors": 16, "max_point_size": 255,
    }


def main() -> int:
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/tpu_gpus.csv")
    if not csv_path.exists():
        urllib.request.urlretrieve(DATASET_URL, csv_path)

    profiles = []
    seen_ids: dict[str, int] = {}
    consumer_count = 0
    with csv_path.open(newline="", encoding="utf-8", errors="ignore") as f:
        for row in csv.DictReader(f):
            brand = (row.get("Brand") or "").strip()
            name = (row.get("Name") or "").strip()
            if not brand or not name:
                continue
            chip = (row.get("Graphics Processor__GPU Name") or row.get("Top__GRAPHICS PROCESSOR") or "").strip()
            arch = (row.get("Graphics Processor__Architecture") or "").strip()
            year = parse_year(row)
            gl_ver = parse_gl_version(row)
            vulkan = (row.get("Graphics Features__Vulkan") or "").strip()
            outputs = (row.get("Board Design__Outputs") or "").strip()
            mem_mb = parse_memory_mb(row)
            form = detect_form(row)
            tier = detect_tier(mem_mb, name, form)
            c_gl2 = is_consumer_webgl2(brand, name, year, gl_ver, vulkan, outputs)
            if c_gl2:
                consumer_count += 1
            vendor, renderer, limits = format_renderer_and_limits(brand, name, chip, arch, gl_ver)

            base_id = slugify(f"{brand}-{name}")
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pid = f"{base_id}-{year or seen_ids[base_id]}"
                if pid in seen_ids:
                    pid = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pid = base_id

            profiles.append({
                "id": pid,
                "brand": brand.lower(),
                "name": name,
                "chip": chip,
                "arch": arch.lower() if arch else "",
                "year": year,
                "form": form,
                "tier": tier,
                "consumer_webgl2": c_gl2,
                "memory_mb": mem_mb,
                "opengl": (row.get("Graphics Features__OpenGL") or "").strip(),
                "vulkan": vulkan,
                "vendor": vendor,
                "renderer": renderer,
                **limits,
            })

    OUT_PATH.write_text(json.dumps({
        "source": "TechPowerUp GPU Database (1986-2026)",
        "count": len(profiles),
        "consumer_webgl2_count": consumer_count,
        "profiles": profiles,
    }, indent=1))
    print(f"WROTE {len(profiles)} GPUs ({consumer_count} consumer_webgl2) to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
