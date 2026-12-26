#!/bin/bash
export CHROME_WRAPPER="$(readlink -f "$0")"
HERE="$(dirname "$CHROME_WRAPPER")"

xdg_app_dir="${XDG_DATA_HOME:-$HOME/.local/share/applications}"
mkdir -p "$xdg_app_dir"
[ -f "$xdg_app_dir/mimeapps.list" ] || touch "$xdg_app_dir/mimeapps.list"

export CHROME_VERSION_EXTRA="stable"
export GNOME_DISABLE_CRASH_DIALOG=SET_BY_GOOGLE_CHROME

# Parse VoidChrome wrapper-level arguments; keep --agent in argv so the binary activates native agent mode
# Keep argv[0] as "$0": the binary itself sets comm="void-agent" via PR_SET_NAME.
_vc_after_dd=0
export VOIDCHROME_AGENT="${VOIDCHROME_AGENT:-0}"
for _a in "$@"; do
    if [ "$_vc_after_dd" = "0" ] && [ "$_a" = "--" ]; then
        _vc_after_dd=1
    elif [ "$_vc_after_dd" = "0" ] && [ "$_a" = "--agent" ]; then
        export VOIDCHROME_AGENT=1
    fi
done

# VoidChrome Auto-GPU: zero-friction hardware/virtual-display GPU allocation & per-display profile
VOIDGPU_EXTRA_ARGS=()
_vg_disp="${WAYLAND_DISPLAY:-${DISPLAY:-}}"
_vg_safe="$(printf '%s' "$_vg_disp" | tr -cd 'a-zA-Z0-9_-')"
[ -z "$_vg_safe" ] && _vg_safe="default"
_vg_cfg="${VOIDGPU_CONFIG:-/run/user/$(id -u)/voidchrome-gpu/${_vg_safe}.env}"
_vg_is_virtual=0
if [ -n "$WAYLAND_DISPLAY" ] && [[ "$WAYLAND_DISPLAY" == vc-* || "$WAYLAND_DISPLAY" == voidchrome-* ]]; then
    _vg_is_virtual=1
elif [ -n "$DISPLAY" ] && [ "$DISPLAY" != ":0" ] && [ "$DISPLAY" != ":0.0" ]; then
    _vg_is_virtual=1
fi

if [ -f "$HERE/libvoidgpu.so" ] && { [ "$_vg_is_virtual" = "1" ] || [ -f "$_vg_cfg" ] || [ -n "${VOIDGPU_PROFILE:-}" ] || [ -n "${VOIDGPU_BRAND:-}" ] || [ -n "${VOIDGPU_CUSTOM_VENDOR:-}" ]; }; then
    if [ ! -f "$_vg_cfg" ] && command -v voidgpu >/dev/null 2>&1; then
        _vg_args=("assign" "$_vg_disp")
        [ -n "${VOIDGPU_PROFILE:-}" ] && _vg_args+=("--profile" "$VOIDGPU_PROFILE")
        [ -n "${VOIDGPU_BRAND:-}" ] && _vg_args+=("--brand" "$VOIDGPU_BRAND")
        [ -n "${VOIDGPU_TIER:-}" ] && _vg_args+=("--tier" "$VOIDGPU_TIER")
        [ -n "${VOIDGPU_SEED:-}" ] && _vg_args+=("--seed" "$VOIDGPU_SEED")
        if [ -n "${VOIDGPU_CUSTOM_VENDOR:-}" ] && [ -n "${VOIDGPU_CUSTOM_RENDERER:-}" ]; then
            _vg_args+=("--custom" "$VOIDGPU_CUSTOM_VENDOR" "$VOIDGPU_CUSTOM_RENDERER")
        else
            _vg_args+=("--random")
        fi
        voidgpu "${_vg_args[@]}" >/dev/null 2>&1 || true
    fi
    export VOIDGPU_CONFIG="$_vg_cfg"
    case ":${LD_PRELOAD:-}:" in
        *":$HERE/libvoidgpu.so:"*) ;;
        *) export LD_PRELOAD="${HERE}/libvoidgpu.so${LD_PRELOAD:+:$LD_PRELOAD}" ;;
    esac
    # Auto-select ANGLE backend & avoid D-Bus keyring deadlock on virtual displays
    _has_angle=0
    _has_pw=0
    for _a in "$@"; do
        case "$_a" in
            --use-angle=*|--use-gl=*) _has_angle=1 ;;
            --password-store=*) _has_pw=1 ;;
        esac
    done
    if [ "$_has_pw" = "0" ] && [ "$_vg_is_virtual" = "1" ]; then
        VOIDGPU_EXTRA_ARGS+=(--password-store=basic)
    fi
    if [ "$_has_angle" = "0" ] && [ "$_vg_is_virtual" = "1" ]; then
        if [ -n "$DISPLAY" ] && command -v xdpyinfo >/dev/null 2>&1 && ! xdpyinfo -display "$DISPLAY" 2>/dev/null | grep -q "DRI3"; then
            VOIDGPU_EXTRA_ARGS+=(--use-gl=angle --use-angle=gl --ignore-gpu-blocklist --disable-gpu-process-crash-limit)
        else
            VOIDGPU_EXTRA_ARGS+=(--use-gl=angle --use-angle=gl-egl --ignore-gpu-blocklist --disable-gpu-process-crash-limit)
        fi
    fi
fi

exec < /dev/null
exec > >(exec cat)
exec 2> >(exec cat >&2)

exec -a "$0" "$HERE/chrome" "${VOIDGPU_EXTRA_ARGS[@]}" "$@"
