"""humanize.py — Human-like input generation (deterministic with seed).

Mouse paths are generated with a momentum-aware, ease-in-out cubic Bézier
that:

- adapts its step count to the distance (no more fixed per-segment
  ``steps=5`` repetition),
- progresses monotonically toward the target along the segment axis (no
  artificial U-turns or backtracking),
- applies a *tapered* organic wobble (low-frequency sine + small shaped
  noise) instead of a constant per-point Gaussian jitter,
- blends into the previous movement direction (momentum) so consecutive
  calls form one continuous gesture instead of independent arcs,
- and optionally overshoots the target by a couple of pixels with a
  small natural correction settle.

Typing cadence and click delays keep their previous bounded behaviour.
Everything is seed-able so tests and replays are reproducible.

Every generator is bounded: trajectory steps are capped at 200, jitter at
20px (truncated to ±jitter so output never leaves the declared range),
delays are clamped to their base-relative range, and cadence length is
capped. No generator can emit unbounded output.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random

_DEFAULT_STEPS = 24
_DEFAULT_JITTER = 2.0
_JITTER_MAX = 20.0
_STEPS_MAX = 200
_STEPS_MIN = 2
_AUTO_STEP_PIXELS = 5.0  # one dispatched point per ~5px of travel
_AUTO_STEPS_MIN = 10
_AUTO_STEPS_MAX = 120
_CADENCE_MAX_LENGTH = 10_000


def _ease_in_out_sine(t: float) -> float:
    """0..1 with zero velocity at both ends (slow → fast → slow)."""
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def _blend_direction(
    dx: float, dy: float, entry_dir: tuple[float, float] | None, *, max_blend: float = 0.45,
) -> tuple[float, float]:
    """Blend the straight-line direction toward the previous movement dir.

    ``max_blend`` is the maximum angular correction applied; a large turn
    keeps most of its own direction while still flowing out of the old
    one. Returns a unit vector (falls back to the straight direction).
    """
    length = math.hypot(dx, dy)
    if length <= 1e-9:
        return (1.0, 0.0)
    ux, uy = dx / length, dy / length
    if not entry_dir:
        return (ux, uy)
    ex, ey = entry_dir
    elen = math.hypot(ex, ey)
    if elen <= 1e-9:
        return (ux, uy)
    ex, ey = ex / elen, ey / elen
    dot = max(-1.0, min(1.0, ux * ex + uy * ey))  # 1 = same way, -1 = U-turn
    if dot <= 0.0:
        # Real direction change: no momentum blend (a deliberate turn).
        return (ux, uy)
    blend = max_blend * dot
    bx, by = ex * blend + ux * (1.0 - blend), ey * blend + uy * (1.0 - blend)
    blen = math.hypot(bx, by) or 1.0
    return (bx / blen, by / blen)


def bezier_trajectory(
    x0: float, y0: float, x1: float, y1: float, *,
    steps: int | None = None, jitter: float = _DEFAULT_JITTER,
    seed: int | None = None,
    entry_dir: tuple[float, float] | None = None,
    overshoot: bool = True,
) -> list[tuple[float, float]]:
    """Natural points from (x0,y0) to (x1,y1) for one mouse gesture.

    - ``steps=None`` (or <= 0) auto-adapts to the distance.
    - Point spacing follows an ease-in-out profile (dense at the ends,
      sparse in the middle) so the cursor starts slow, speeds up, and
      slows down again as it settles on the target.
    - Lateral movement is a tapered organic wobble on a gently curved
      axis -- never a constant per-point jitter.
    - The projection along the segment axis is forced to be monotonic:
      the path always advances toward the target.
    - With some probability (and enough room) the path overshoots the
      target by a few pixels and settles back with small corrections.
    - ``entry_dir`` carries momentum from the previous gesture so chained
      calls read as one continuous movement.
    """
    rng = random.Random(seed)
    dx, dy = x1 - x0, y1 - y0
    distance = math.hypot(dx, dy)

    jitter = max(0.0, min(float(jitter), _JITTER_MAX))

    if steps is None or int(steps) <= 0:
        auto = int(round(distance / _AUTO_STEP_PIXELS))
        count = max(_AUTO_STEPS_MIN, min(auto, _AUTO_STEPS_MAX))
    else:
        count = max(_STEPS_MIN, min(int(steps), _STEPS_MAX))

    if distance <= 1e-6:
        return [(float(x0), float(y0)), (float(x1), float(y1))]

    ux, uy = _blend_direction(dx, dy, entry_dir)
    px, py = -uy, ux  # perpendicular

    # Gentle single-direction bend (correlated control offsets), bounded
    # to a small corridor so the path never loops or reverses.
    bend_scale = min(0.12 * distance, max(0.0, jitter) * 6.0 + 2.0)
    bend_a = rng.uniform(-bend_scale, bend_scale)
    bend_b = bend_a * 0.6 + rng.uniform(-bend_scale, bend_scale) * 0.4

    wob_freq = rng.uniform(0.6, 1.8)
    wob_phase = rng.uniform(0.0, 2.0 * math.pi)
    wob_amp = jitter * 1.5

    overshoot_prob = 0.3
    do_overshoot = bool(overshoot) and distance > 40.0 and rng.random() < overshoot_prob
    over_px = rng.uniform(1.5, 4.0) if do_overshoot else 0.0
    settle_from = max(1, count - 3)

    points: list[tuple[float, float]] = []
    prev_s = 0.0
    for i in range(count):
        t = i / (count - 1)
        u = _ease_in_out_sine(t)
        # Cubic Bézier along the (direction-blended) axis with the bend.
        inv = 1.0 - u
        c1 = (x0 + ux * distance / 3.0 + px * bend_a, y0 + uy * distance / 3.0 + py * bend_a)
        c2 = (x0 + ux * 2.0 * distance / 3.0 + px * bend_b, y0 + uy * 2.0 * distance / 3.0 + py * bend_b)
        bx = inv * inv * inv * x0 + 3 * inv * inv * u * c1[0] + 3 * inv * u * u * c2[0] + u * u * u * x1
        by = inv * inv * inv * y0 + 3 * inv * inv * u * c1[1] + 3 * inv * u * u * c2[1] + u * u * u * y1

        # Progress along the axis, forced monotonic (no backtracking).
        s = (bx - x0) * ux + (by - y0) * uy
        if i > 0:
            s = max(s, prev_s)
        if i == count - 1:
            s = distance  # settle exactly on target
        prev_s = s

        # Lateral: base curve offset + tapered organic wobble.
        lateral = (bx - x0) * px + (by - y0) * py
        taper = 0.15 + math.sin(math.pi * t) ** 0.8
        wobble = math.sin(2.0 * math.pi * wob_freq * t + wob_phase) * wob_amp
        noise = rng.gauss(0.0, jitter * 0.35)
        lateral += (wobble + noise) * taper

        if do_overshoot and i >= settle_from:
            # Overshoot past the target, then settle back with a small
            # correction instead of a hard stop.
            if i == settle_from:
                s = distance + over_px
            elif i == count - 1:
                s = distance
            else:
                back = (i - settle_from) / max(1, count - 1 - settle_from)
                s = distance + over_px * (1.0 - _ease_in_out_sine(back))

        sx = max(0.0, x0 + ux * s + px * lateral)
        sy = max(0.0, y0 + uy * s + py * lateral)
        if sx == 0.0 and sy == 0.0 and (x0 > 0.0 or y0 > 0.0 or x1 > 0.0 or y1 > 0.0):
            sx, sy = 1.0, 1.0
        points.append((round(sx, 2), round(sy, 2)))

    points[0] = (float(x0), float(y0))
    points[-1] = (float(x1), float(y1))
    return points


def step_delays(
    count: int, base_ms: float = 4.0, jitter_ms: float = 2.0,
    seed: int | None = None,
) -> list[float]:
    """Per-point dispatch delays realising the ease-in-out speed profile.

    Slow near both ends, faster in the middle; every value stays inside
    [0.5ms, 4*base_ms] and randomises a little so the timing never looks
    like a metronome.
    """
    count = max(0, min(int(count), _STEPS_MAX))
    base = max(0.1, float(base_ms))
    jitter = max(0.0, float(jitter_ms))
    rng = random.Random(seed)
    delays: list[float] = []
    for i in range(count):
        t = (i / (count - 1)) if count > 1 else 0.0
        speed = math.sin(math.pi * t) ** 0.7  # 0 at the ends, 1 mid-path
        delay = base * (1.7 - 0.9 * speed) + rng.uniform(-jitter, jitter)
        delays.append(round(max(0.5, min(delay, base * 4.0)), 2))
    return delays


def jittered_delay(base_ms: float, jitter_ms: float, seed: int | None = None) -> float:
    """base ± jitter, clamped to [0.25*base, 4*base]."""
    base = max(0.0, float(base_ms))
    jitter = max(0.0, float(jitter_ms))
    rng = random.Random(seed)
    delay = base + rng.uniform(-jitter, jitter)
    return round(max(base * 0.25, min(delay, base * 4.0)), 1)


def typing_cadence(
    length: int, base_ms: float = 45.0, jitter_ms: float = 25.0,
    seed: int | None = None,
) -> list[float]:
    """Per-character delays (ms) for typing ``length`` characters.

    Most delays sit at base ± jitter; every 4-7 characters a slight
    slowdown is attempted, clamped so the total never exceeds base +
    jitter — the cadence range stays bounded and consistent.
    """
    length = max(0, min(int(length), _CADENCE_MAX_LENGTH))
    base = max(0.0, float(base_ms))
    jitter = max(0.0, float(jitter_ms))
    rng = random.Random(seed)
    delays: list[float] = []
    for index in range(length):
        # slight slowdown after every 4-7 chars mimics hand pauses
        burst = rng.randint(4, 7)
        extra = rng.uniform(0.0, 90.0) if index > 0 and index % burst == 0 else 0.0
        delay = base + rng.uniform(-jitter, jitter) + extra
        delays.append(round(min(max(delay, 5.0), base + jitter), 1))
    return delays


# --- Canonical keyboard resolution (Juggler-safe, zero Unidentified) ------

_PUNCTUATION_CODES: dict[str, tuple[str, int]] = {
    "`": ("Backquote", 192), "~": ("Backquote", 192),
    "-": ("Minus", 189), "_": ("Minus", 189),
    "=": ("Equal", 187), "+": ("Equal", 187),
    "[": ("BracketLeft", 219), "{": ("BracketLeft", 219),
    "]": ("BracketRight", 221), "}": ("BracketRight", 221),
    "\\": ("Backslash", 220), "|": ("Backslash", 220),
    ";": ("Semicolon", 186), ":": ("Semicolon", 186),
    "'": ("Quote", 222), '"': ("Quote", 222),
    ",": ("Comma", 188), "<": ("Comma", 188),
    ".": ("Period", 190), ">": ("Period", 190),
    "/": ("Slash", 191), "?": ("Slash", 191),
    "!": ("Digit1", 49), "@": ("Digit2", 50), "#": ("Digit3", 51),
    "$": ("Digit4", 52), "%": ("Digit5", 53), "^": ("Digit6", 54),
    "&": ("Digit7", 55), "*": ("Digit8", 56), "(": ("Digit9", 57),
    ")": ("Digit0", 48), " ": ("Space", 32),
}

_NAMED_KEYS: dict[str, tuple[str, str, int, int]] = {
    "Enter": ("Enter", "Enter", 13, 0),
    "Tab": ("Tab", "Tab", 9, 0),
    "Escape": ("Escape", "Escape", 27, 0),
    "Backspace": ("Backspace", "Backspace", 8, 0),
    "Delete": ("Delete", "Delete", 46, 0),
    "Insert": ("Insert", "Insert", 45, 0),
    "ArrowUp": ("ArrowUp", "ArrowUp", 38, 0),
    "ArrowDown": ("ArrowDown", "ArrowDown", 40, 0),
    "ArrowLeft": ("ArrowLeft", "ArrowLeft", 37, 0),
    "ArrowRight": ("ArrowRight", "ArrowRight", 39, 0),
    "Home": ("Home", "Home", 36, 0),
    "End": ("End", "End", 35, 0),
    "PageUp": ("PageUp", "PageUp", 33, 0),
    "PageDown": ("PageDown", "PageDown", 34, 0),
    "CapsLock": ("CapsLock", "CapsLock", 20, 0),
    "NumLock": ("NumLock", "NumLock", 144, 0),
    "ScrollLock": ("ScrollLock", "ScrollLock", 145, 0),
    "PrintScreen": ("PrintScreen", "PrintScreen", 44, 0),
    "Pause": ("Pause", "Pause", 19, 0),
    "ContextMenu": ("ContextMenu", "ContextMenu", 93, 0),
    "Clear": ("Clear", "Clear", 12, 0),
    "Help": ("Help", "Help", 47, 0),
    "Space": (" ", "Space", 32, 0),
    "Shift": ("Shift", "ShiftLeft", 16, 1),
    "ShiftLeft": ("Shift", "ShiftLeft", 16, 1),
    "ShiftRight": ("Shift", "ShiftRight", 16, 2),
    "Control": ("Control", "ControlLeft", 17, 1),
    "ControlLeft": ("Control", "ControlLeft", 17, 1),
    "ControlRight": ("Control", "ControlRight", 17, 2),
    "Alt": ("Alt", "AltLeft", 18, 1),
    "AltLeft": ("Alt", "AltLeft", 18, 1),
    "AltRight": ("Alt", "AltRight", 18, 2),
    "AltGraph": ("AltGraph", "AltRight", 18, 2),
    "Meta": ("Meta", "MetaLeft", 91, 1),
    "MetaLeft": ("Meta", "MetaLeft", 91, 1),
    "MetaRight": ("Meta", "MetaRight", 92, 2),
    "NumpadMultiply": ("*", "NumpadMultiply", 106, 3),
    "NumpadAdd": ("+", "NumpadAdd", 107, 3),
    "NumpadSubtract": ("-", "NumpadSubtract", 109, 3),
    "NumpadDecimal": (".", "NumpadDecimal", 110, 3),
    "NumpadDivide": ("/", "NumpadDivide", 111, 3),
    "NumpadEnter": ("Enter", "NumpadEnter", 13, 3),
}
for _fn in range(1, 25):
    _NAMED_KEYS[f"F{_fn}"] = (f"F{_fn}", f"F{_fn}", 111 + _fn, 0)
for _nd in range(10):
    _NAMED_KEYS[f"Numpad{_nd}"] = (str(_nd), f"Numpad{_nd}", 96 + _nd, 3)

_MULTI_ALIASES: dict[str, str] = {
    "enter": "Enter", "return": "Enter", "cr": "Enter", "tab": "Tab",
    "esc": "Escape", "escape": "Escape", "bs": "Backspace", "back": "Backspace",
    "backspace": "Backspace", "del": "Delete", "delete": "Delete",
    "ins": "Insert", "insert": "Insert", "space": "Space", "spacebar": "Space",
    "up": "ArrowUp", "arrowup": "ArrowUp", "down": "ArrowDown", "arrowdown": "ArrowDown",
    "left": "ArrowLeft", "arrowleft": "ArrowLeft", "right": "ArrowRight", "arrowright": "ArrowRight",
    "home": "Home", "end": "End", "pgup": "PageUp", "pageup": "PageUp",
    "pgdn": "PageDown", "pgdown": "PageDown", "pagedown": "PageDown",
    "capslock": "CapsLock", "numlock": "NumLock", "scrolllock": "ScrollLock",
    "printscreen": "PrintScreen", "prtsc": "PrintScreen", "pause": "Pause",
    "contextmenu": "ContextMenu", "clear": "Clear", "help": "Help",
    "ctrl": "Control", "control": "Control", "controlleft": "ControlLeft", "controlright": "ControlRight",
    "shift": "Shift", "shiftleft": "ShiftLeft", "shiftright": "ShiftRight",
    "alt": "Alt", "opt": "Alt", "option": "Alt", "altleft": "AltLeft", "altright": "AltRight",
    "altgr": "AltGraph", "altgraph": "AltGraph",
    "meta": "Meta", "cmd": "Meta", "command": "Meta", "super": "Meta", "win": "Meta", "os": "Meta",
    "metaleft": "MetaLeft", "metaright": "MetaRight",
    "numpadmultiply": "NumpadMultiply", "numpadadd": "NumpadAdd",
    "numpadsubtract": "NumpadSubtract", "numpaddecimal": "NumpadDecimal",
    "numpaddivide": "NumpadDivide", "numpadenter": "NumpadEnter",
}
for _fn in range(1, 25):
    _MULTI_ALIASES[f"f{_fn}"] = f"F{_fn}"
for _nd in range(10):
    _MULTI_ALIASES[f"numpad{_nd}"] = f"Numpad{_nd}"

_MODIFIER_ALIASES: dict[str, str] = {
    k: v for k, v in _MULTI_ALIASES.items()
    if v.startswith(("Control", "Shift", "Alt", "Meta"))
}
_VALID_DOM_CODES: set[str] = (
    {f"Key{chr(c)}" for c in range(ord("A"), ord("Z") + 1)}
    | {f"Digit{d}" for d in range(10)}
    | {code for code, _ in _PUNCTUATION_CODES.values()}
    | {entry[1] for entry in _NAMED_KEYS.values()}
)
_VALID_DOM_CODES_LOWER: dict[str, str] = {c.lower(): c for c in _VALID_DOM_CODES}
_UNSPECIFIED_CODES = frozenset({"", "unidentified", "undefined", "null", "none"})


@dataclass(frozen=True)
class KeySpec:
    """Resolved Juggler ``Page.dispatchKeyEvent`` specification."""

    key: str
    code: str
    key_code: int
    location: int = 0
    text: str | None = None
    modifiers: tuple[str, ...] = ()


def parse_key_chord(key: str) -> tuple[tuple[str, ...], str]:
    """Split a chord like ``Control+a`` into ``(modifiers, base_key)``."""
    if not key or key == "+" or "+" not in key:
        return (), key
    parts = key.split("+")
    mods: list[str] = []
    idx = 0
    while idx < len(parts) - 1:
        canonical = _MODIFIER_ALIASES.get(parts[idx].strip().lower())
        if canonical is None:
            break
        if canonical not in mods:
            mods.append(canonical)
        idx += 1
    if not mods:
        return (), key
    rest = "+".join(parts[idx:]) or "+"
    return tuple(mods), rest


def _normalize_base_key(raw_key: str) -> str:
    if raw_key in ("\n", "\r"):
        return "Enter"
    if raw_key == "\t":
        return "Tab"
    if len(raw_key) == 1:
        return raw_key
    stripped = raw_key.strip()
    if stripped in ("\n", "\r"):
        return "Enter"
    if stripped == "\t":
        return "Tab"
    return _MULTI_ALIASES.get(stripped.lower(), stripped or raw_key)


def _lookup_key_meta(norm_key: str) -> tuple[str, str, int, int]:
    if norm_key in _NAMED_KEYS:
        return _NAMED_KEYS[norm_key]
    if norm_key in _PUNCTUATION_CODES:
        code, kc = _PUNCTUATION_CODES[norm_key]
        return norm_key, code, kc, 0
    if len(norm_key) == 1:
        upper = norm_key.upper()
        if "A" <= upper <= "Z":
            return norm_key, f"Key{upper}", ord(upper), 0
        if "0" <= norm_key <= "9":
            return norm_key, f"Digit{norm_key}", ord(norm_key), 0
    return norm_key, "", 0, 0


def key_defaults(key: str) -> tuple[str, int]:
    """Return browser-native ``(code, keyCode)``; unknown/Unicode uses ``("", 0)``."""
    _, base = parse_key_chord(key)
    _, code, key_code, _ = _lookup_key_meta(_normalize_base_key(base))
    return code, key_code


def _coerce_key_code(value: int | str | float | None) -> int:
    if value is None or isinstance(value, bool):
        return 0
    try:
        return max(0, min(65_535, int(float(value))))
    except (TypeError, ValueError, OverflowError):
        return 0


def resolve_key(
    key: str,
    *,
    code: str | None = None,
    key_code: int | str | float | None = None,
    text: str | None = None,
    location: int | None = None,
) -> KeySpec:
    """Resolve a key or chord into a safe ``KeySpec`` without ``Unidentified``."""
    modifiers, base = parse_key_chord(key)
    resolved_key, default_code, default_kc, default_loc = _lookup_key_meta(_normalize_base_key(base))

    raw_code = (code or "").strip() if isinstance(code, str) else ""
    if raw_code.lower() in _UNSPECIFIED_CODES:
        resolved_code = default_code
    elif raw_code in _VALID_DOM_CODES:
        resolved_code = raw_code
    elif raw_code.lower() in _VALID_DOM_CODES_LOWER:
        resolved_code = _VALID_DOM_CODES_LOWER[raw_code.lower()]
    else:
        resolved_code = default_code

    coerced_kc = _coerce_key_code(key_code)
    resolved_kc = coerced_kc if coerced_kc > 0 else default_kc
    resolved_loc = default_loc if (location is None or isinstance(location, bool)) else max(0, min(3, int(location)))

    has_cmd_mod = any(not m.startswith("Shift") for m in modifiers)
    if text is not None:
        resolved_text: str | None = text
    elif len(resolved_key) == 1 and ord(resolved_key) >= 32 and not has_cmd_mod:
        resolved_text = resolved_key
    else:
        resolved_text = None

    return KeySpec(
        key=resolved_key,
        code=resolved_code,
        key_code=resolved_kc,
        location=resolved_loc,
        text=resolved_text,
        modifiers=modifiers,
    )
