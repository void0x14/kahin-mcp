#!/usr/bin/env python3
"""Build complete VoidChrome GPU profile database from TechPowerUp GPU dataset (1986-2026)."""
import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

DATASET_URL = "https://raw.githubusercontent.com/RonnyMuthomi/GPUs-Specs/main/gpu_1986-2026.csv"
OUT_PATH = Path(__file__).resolve().parent / "profiles.json"


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "gpu"


def parse_year(row: dict) -> int:
    for col in ("Graphics Card__Release Date", "Mobile Graphics__Release Date", "Integrated Graphics__Release Date",
                "Graphics Card__Announced", "Mobile Graphics__Announced", "Integrated Graphics__Announced"):
        val = (row.get(col) or "").strip()
        m = re.search(r"\b(19\d{2}|20\d{2})\b", val)
        if m:
            return int(m.group(1))
    return 0


def parse_memory_mb(row: dict) -> int:
    val = (row.get("Top__MEMORY SIZE") or row.get("Memory__Memory Size") or "").strip()
    m = re.search(r"([\d.]+)\s*(GB|MB|KB)", val, re.I)
    if not m:
        return 0
    num = float(m.group(1))
    unit = m.group(2).upper()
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
    if any(k in name for k in ("laptop", "mobile", "max-q", " m ", "go ")):
        return "laptop"
    if any(k in name for k in ("uhd ", "hd graphics", "iris", "igp", "integrated")):
        return "igpu"
    return "desktop"


def detect_tier(mem_mb: int, name: str, form: str) -> str:
    low = name.lower()
    if form == "igpu":
        return "entry"
    if mem_mb >= 12288 or any(k in low for k in ("4090", "4080", "5090", "5080", "3090", "3080", "7900", "7800", "6950", "6900", "6800", "titan", "h100", "a100", "b200")):
        return "high"
    if mem_mb >= 6144 or any(k in low for k in ("4070", "4060", "3070", "3060", "2080", "2070", "2060", "7700", "7600", "6700", "6600", "5700", "a770", "a750", "a580")):
        return "mid"
    return "entry"


def format_renderer_and_limits(brand: str, name: str, chip: str, arch: str) -> tuple[str, str, dict]:
    b = brand.strip()
    bl = b.lower()
    clean_name = name.strip()
    chip_clean = re.sub(r"[^a-zA-Z0-9 _-]", "", chip or "").strip()

    if bl == "nvidia":
        full = clean_name if clean_name.lower().startswith("nvidia") else f"NVIDIA {clean_name}"
        renderer = f"{full}/PCIe/SSE2"
        limits = {
            "max_texture_size": 32768,
            "max_viewport_dim": 32768,
            "max_renderbuffer_size": 32768,
            "max_cube_map_texture_size": 32768,
            "max_vertex_attribs": 16,
            "max_texture_image_units": 32,
            "max_vertex_texture_image_units": 32,
            "max_combined_texture_image_units": 192,
            "max_vertex_uniform_vectors": 4096,
            "max_fragment_uniform_vectors": 4096,
            "max_varying_vectors": 31,
            "max_point_size": 2047,
        }
        return "NVIDIA", renderer, limits

    if bl in ("amd", "ati"):
        full = clean_name if clean_name.lower().startswith(("amd", "ati")) else f"{b} {clean_name}"
        chip_tag = slugify(chip_clean).replace("-", "") if chip_clean else "radeonsi"
        renderer = f"{full} (radeonsi {chip_tag} ACO)"
        limits = {
            "max_texture_size": 16384,
            "max_viewport_dim": 16384,
            "max_renderbuffer_size": 16384,
            "max_cube_map_texture_size": 16384,
            "max_vertex_attribs": 16,
            "max_texture_image_units": 32,
            "max_vertex_texture_image_units": 32,
            "max_combined_texture_image_units": 192,
            "max_vertex_uniform_vectors": 4096,
            "max_fragment_uniform_vectors": 4096,
            "max_varying_vectors": 32,
            "max_point_size": 2048,
        }
        return "AMD" if bl == "amd" else "ATI", renderer, limits

    if bl == "intel":
        full = clean_name if "intel" in clean_name.lower() else f"Intel(R) {clean_name}"
        suffix = f" ({chip_clean})" if chip_clean else ""
        renderer = f"Mesa {full}{suffix}"
        limits = {
            "max_texture_size": 16384,
            "max_viewport_dim": 16384,
            "max_renderbuffer_size": 16384,
            "max_cube_map_texture_size": 16384,
            "max_vertex_attribs": 16,
            "max_texture_image_units": 32,
            "max_vertex_texture_image_units": 32,
            "max_combined_texture_image_units": 192,
            "max_vertex_uniform_vectors": 4096,
            "max_fragment_uniform_vectors": 4096,
            "max_varying_vectors": 32,
            "max_point_size": 255,
        }
        return "Intel", renderer, limits

    renderer = f"{b} {clean_name}" if not clean_name.lower().startswith(bl) else clean_name
    limits = {
        "max_texture_size": 16384,
        "max_viewport_dim": 16384,
        "max_renderbuffer_size": 16384,
        "max_cube_map_texture_size": 16384,
        "max_vertex_attribs": 16,
        "max_texture_image_units": 16,
        "max_vertex_texture_image_units": 16,
        "max_combined_texture_image_units": 80,
        "max_vertex_uniform_vectors": 1024,
        "max_fragment_uniform_vectors": 1024,
        "max_varying_vectors": 16,
        "max_point_size": 255,
    }
    return b, renderer, limits


def main() -> int:
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/tpu_gpus.csv")
    if not csv_path.exists():
        urllib.request.urlretrieve(DATASET_URL, csv_path)

    profiles = []
    seen_ids: dict[str, int] = {}
    with csv_path.open(newline="", encoding="utf-8", errors="ignore") as f:
        for row in csv.DictReader(f):
            brand = (row.get("Brand") or "").strip()
            name = (row.get("Name") or "").strip()
            if not brand or not name:
                continue
            chip = (row.get("Graphics Processor__GPU Name") or row.get("Top__GRAPHICS PROCESSOR") or "").strip()
            arch = (row.get("Graphics Processor__Architecture") or "").strip()
            year = parse_year(row)
            mem_mb = parse_memory_mb(row)
            form = detect_form(row)
            tier = detect_tier(mem_mb, name, form)
            vendor, renderer, limits = format_renderer_and_limits(brand, name, chip, arch)

            base_id = slugify(f"{brand}-{name}")
            if base_id in seen_ids:
                seen_ids[base_id] += 1
                pid = f"{base_id}-{year or seen_ids[base_id]}"
                if pid in seen_ids:
                    pid = f"{base_id}-{seen_ids[base_id]}"
            else:
                seen_ids[base_id] = 1
                pid = base_id

            entry = {
                "id": pid,
                "brand": brand.lower(),
                "name": name,
                "chip": chip,
                "arch": arch.lower() if arch else "",
                "year": year,
                "form": form,
                "tier": tier,
                "memory_mb": mem_mb,
                "opengl": (row.get("Graphics Features__OpenGL") or "").strip(),
                "vulkan": (row.get("Graphics Features__Vulkan") or "").strip(),
                "vendor": vendor,
                "renderer": renderer,
                **limits,
            }
            profiles.append(entry)

    OUT_PATH.write_text(json.dumps({"source": "TechPowerUp GPU Database (1986-2026)", "count": len(profiles), "profiles": profiles}, indent=1))
    print(f"WROTE {len(profiles)} GPUs to {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
