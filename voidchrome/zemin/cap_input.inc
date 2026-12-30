#include "syms_lifecycle.h"
#include "zemin_internal.h"

namespace zemin_cap_input_ns {

static constexpr uintptr_t kVtWebMouseEvent            = ZEMIN_VT_WEB_MOUSE_EVENT;
static constexpr uintptr_t kVtWebMouseWheelEvent       = ZEMIN_VT_WEB_MOUSE_WHEEL_EVENT;
static constexpr uintptr_t kVtNativeWebKeyboardEvent   = ZEMIN_VT_NATIVE_WEB_KEY_EVENT;

static constexpr uintptr_t kVaRfhiGetView              = ZEMIN_VA_RFHI_GET_VIEW;
static constexpr uintptr_t kVaRfhiGetRenderWidgetHost  = ZEMIN_VA_RFHI_GET_RWH;
static constexpr uintptr_t kVaRwhiSetPageFocus         = ZEMIN_VA_RWHI_SET_PAGE_FOCUS;
static constexpr uintptr_t kVaRwhiSetActive            = ZEMIN_VA_RWHI_SET_ACTIVE;
static constexpr uintptr_t kVaRwhiForwardMouseEvent    = ZEMIN_VA_RWHI_FWD_MOUSE;
static constexpr uintptr_t kVaRwhiForwardWheelEvent    = ZEMIN_VA_RWHI_FWD_WHEEL;
static constexpr uintptr_t kVaRwhiForwardKeyboardEvent = ZEMIN_VA_RWHI_FWD_KEYBOARD;
static constexpr uintptr_t kVaRwhiImeCommitText        = ZEMIN_VA_RWHI_IME_COMMIT;
static constexpr uintptr_t kVaWciGetFocusedRwh         = ZEMIN_VA_WCI_GET_FOCUSED_RWH;

static constexpr size_t kVtOffRwhvGetBounds  = ZEMIN_VTOFF_RWHV_GET_BOUNDS;

struct GfxRect {
  int32_t x;
  int32_t y;
  int32_t w;
  int32_t h;
};

struct alignas(8) RawWebMouseEvent {
  uintptr_t vptr;
  float     frame_scale;
  float     frame_tx;
  float     frame_ty;
  uint32_t  pad0;
  int64_t   time_stamp_us;
  int64_t   queued_time_stamp_us;
  int32_t   type;
  int32_t   type_range_min;
  int32_t   type_range_max;
  int32_t   modifiers;
  int64_t   latency_meta[3];
  uint8_t   prevent_counting;
  uint8_t   pad1[7];
  int32_t   pointer_id;
  uint32_t  force_bits;
  double    tilt_x;
  double    tilt_y;
  float     tangential_pressure;
  int32_t   twist;
  int32_t   button;
  int32_t   pointer_type;
  int32_t   movement_x;
  int32_t   movement_y;
  uint8_t   is_raw_movement;
  uint8_t   pad2[3];
  int32_t   device_id;
  float     pos_widget_x;
  float     pos_widget_y;
  float     pos_screen_x;
  float     pos_screen_y;
  int32_t   click_count;
  int32_t   menu_source_type;
};
static_assert(sizeof(RawWebMouseEvent) == 0xA8, "WebMouseEvent ABI mismatch");

struct alignas(8) RawWebMouseWheelEvent {
  RawWebMouseEvent mouse;
  float            delta_x;
  float            delta_y;
  float            wheel_ticks_x;
  float            wheel_ticks_y;
  float            accel_ratio_x;
  float            accel_ratio_y;
  int32_t          phase;
  int32_t          momentum_phase;
  int32_t          rails_mode;
  int32_t          dispatch_type;
  int32_t          event_action;
  uint8_t          has_synthetic_phase;
  uint8_t          delta_units;
  uint8_t          pad_end[2];
};
static_assert(sizeof(RawWebMouseWheelEvent) == 0xD8, "WebMouseWheelEvent ABI mismatch");

struct alignas(8) RawNativeWebKeyboardEvent {
  uintptr_t vptr;
  float     frame_scale;
  float     frame_tx;
  float     frame_ty;
  uint32_t  pad0;
  int64_t   time_stamp_us;
  int64_t   queued_time_stamp_us;
  int32_t   type;
  int32_t   type_range_min;
  int32_t   type_range_max;
  int32_t   modifiers;
  int64_t   latency_meta[3];
  uint8_t   prevent_counting;
  uint8_t   pad_tail[3];
  int32_t   windows_key_code;   // +0x54
  int32_t   native_key_code;    // +0x58
  int32_t   dom_code;           // +0x5C
  uint32_t  dom_key;            // +0x60
  uint8_t   is_system_key;      // +0x64
  uint8_t   is_browser_shortcut;// +0x65
  uint16_t  text[4];            // +0x66
  uint16_t  unmodified_text[4]; // +0x6E
  uint8_t   pad_os[2];          // +0x76
  void*     os_event;           // +0x78
  uint8_t   skip_if_unhandled;  // +0x80
  uint8_t   pad_end[7];
};
static_assert(__builtin_offsetof(RawNativeWebKeyboardEvent, windows_key_code) == 0x54, "wkc off");
static_assert(__builtin_offsetof(RawNativeWebKeyboardEvent, text) == 0x66, "text off");
static_assert(__builtin_offsetof(RawNativeWebKeyboardEvent, os_event) == 0x78, "os_event off");
static_assert(sizeof(RawNativeWebKeyboardEvent) == 0x88, "NativeWebKeyboardEvent ABI mismatch");

struct alignas(8) ChromeU16View {
  union {
    struct {
      uint16_t chars[11];
      uint8_t  pad;
      uint8_t  tag;
    } sso;
    struct {
      const uint16_t* data;
      size_t          size;
      size_t          cap_flagged;
    } lng;
  };
};
static_assert(sizeof(ChromeU16View) == 24, "std::u16string ABI mismatch");

struct LastInputTarget {
  void* wc;
  void* rfh;
};
static LastInputTarget g_last_targets[16];
static uint32_t        g_last_target_cursor = 0;

template <typename T>
static inline T LoadAt(const void* p, size_t off) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(p) + off);
}

static inline void ZeroBytes(void* p, size_t n) {
  auto* b = static_cast<uint8_t*>(p);
  for (size_t i = 0; i < n; ++i) b[i] = 0;
}

static inline bool CheckValidWc(const void* wc) {
  if (!wc) return false;
  if (LoadAt<uintptr_t>(wc, 0) != (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL)) return false;
  return LoadAt<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U;
}

static inline void* GetRfhRwhi(void* rfh) {
  if (!rfh) return nullptr;
  using Fn = void* (*)(void*);
  return zemin_va_fn<Fn>(kVaRfhiGetRenderWidgetHost)(rfh);
}

static inline void* GetRfhView(void* rfh) {
  if (!rfh) return nullptr;
  using Fn = void* (*)(void*);
  return zemin_va_fn<Fn>(kVaRfhiGetView)(rfh);
}

static inline GfxRect GetViewBoundsSafe(void* rwhv) {
  GfxRect r = {0, 0, 0, 0};
  if (!rwhv) return r;
  uintptr_t vt = LoadAt<uintptr_t>(rwhv, 0);
  if (!vt) return r;
  using Fn = GfxRect (*)(void*);
  auto fn = *reinterpret_cast<Fn const*>(vt + kVtOffRwhvGetBounds);
  return fn ? fn(rwhv) : r;
}

static void RecordClickedFrame(void* wc, void* rfh) {
  for (size_t i = 0; i < 16; ++i) {
    if (g_last_targets[i].wc == wc) {
      g_last_targets[i].rfh = rfh;
      return;
    }
  }
  uint32_t idx = (g_last_target_cursor++) & 15U;
  g_last_targets[idx].wc  = wc;
  g_last_targets[idx].rfh = rfh;
}

static void EnsureWidgetPageFocused(void* main_rwhi, void* target_rwhi) {
  using SetActiveFn    = void (*)(void*, bool);
  using SetPageFocusFn = void (*)(void*, bool);
  auto set_active = zemin_va_fn<SetActiveFn>(kVaRwhiSetActive);
  auto set_focus  = zemin_va_fn<SetPageFocusFn>(kVaRwhiSetPageFocus);
  if (main_rwhi) {
    set_active(main_rwhi, true);
    set_focus(main_rwhi, true);
  }
  if (target_rwhi && target_rwhi != main_rwhi) {
    set_active(target_rwhi, true);
    set_focus(target_rwhi, true);
  }
}

static bool HitTestTargetWidget(void* wc,
                                float css_x,
                                float css_y,
                                void** out_main_rwhi,
                                void** out_target_rfh,
                                void** out_target_rwhi,
                                float* out_local_x,
                                float* out_local_y,
                                float* out_screen_x,
                                float* out_screen_y) {
  void* main_rfh = zemin_bridge_primary_main_rfh(wc);
  if (!main_rfh) return false;
  void* main_rwhi = GetRfhRwhi(main_rfh);
  void* main_view = GetRfhView(main_rfh);
  if (!main_rwhi || !main_view) return false;

  GfxRect root_b = GetViewBoundsSafe(main_view);
  void* chosen_rfh  = main_rfh;
  void* chosen_rwhi = main_rwhi;
  float local_x     = css_x;
  float local_y     = css_y;

  ZeminFrameDesc frames[32];
  size_t n = zemin_bridge_collect_frames(wc, frames, 32);
  for (size_t idx = n; idx > 0; --idx) {
    const ZeminFrameDesc& fd = frames[idx - 1];
    if (fd.is_main_frame || !fd.rfh) continue;
    void* sub_rwhi = GetRfhRwhi(fd.rfh);
    void* sub_view = GetRfhView(fd.rfh);
    if (!sub_rwhi || !sub_view || sub_rwhi == main_rwhi) continue;

    GfxRect sb = GetViewBoundsSafe(sub_view);
    if (sb.w <= 0 || sb.h <= 0) continue;
    float rel_x = static_cast<float>(sb.x - root_b.x);
    float rel_y = static_cast<float>(sb.y - root_b.y);
    if (css_x >= rel_x && css_x < rel_x + static_cast<float>(sb.w) &&
        css_y >= rel_y && css_y < rel_y + static_cast<float>(sb.h)) {
      chosen_rfh  = fd.rfh;
      chosen_rwhi = sub_rwhi;
      local_x     = css_x - rel_x;
      local_y     = css_y - rel_y;
      break;
    }
  }

  *out_main_rwhi   = main_rwhi;
  *out_target_rfh  = chosen_rfh;
  *out_target_rwhi = chosen_rwhi;
  *out_local_x     = local_x;
  *out_local_y     = local_y;
  *out_screen_x    = static_cast<float>(root_b.x) + css_x;
  *out_screen_y    = static_cast<float>(root_b.y) + css_y;
  return true;
}

static size_t DecodeUtf8ToU16(const char* utf8, uint16_t* dst, size_t max_u16) {
  if (!utf8 || max_u16 == 0) return 0;
  size_t out = 0;
  for (size_t i = 0; utf8[i] != '\0' && out < max_u16;) {
    uint8_t c0 = static_cast<uint8_t>(utf8[i]);
    uint32_t cp = 0;
    if (c0 < 0x80U) {
      cp = c0;
      i += 1;
    } else if ((c0 & 0xE0U) == 0xC0U && (static_cast<uint8_t>(utf8[i + 1]) & 0xC0U) == 0x80U) {
      cp = ((c0 & 0x1FU) << 6) | (static_cast<uint8_t>(utf8[i + 1]) & 0x3FU);
      i += 2;
    } else if ((c0 & 0xF0U) == 0xE0U &&
               (static_cast<uint8_t>(utf8[i + 1]) & 0xC0U) == 0x80U &&
               (static_cast<uint8_t>(utf8[i + 2]) & 0xC0U) == 0x80U) {
      cp = ((c0 & 0x0FU) << 12) |
           ((static_cast<uint8_t>(utf8[i + 1]) & 0x3FU) << 6) |
           (static_cast<uint8_t>(utf8[i + 2]) & 0x3FU);
      i += 3;
    } else if ((c0 & 0xF8U) == 0xF0U &&
               (static_cast<uint8_t>(utf8[i + 1]) & 0xC0U) == 0x80U &&
               (static_cast<uint8_t>(utf8[i + 2]) & 0xC0U) == 0x80U &&
               (static_cast<uint8_t>(utf8[i + 3]) & 0xC0U) == 0x80U) {
      cp = ((c0 & 0x07U) << 18) |
           ((static_cast<uint8_t>(utf8[i + 1]) & 0x3FU) << 12) |
           ((static_cast<uint8_t>(utf8[i + 2]) & 0x3FU) << 6) |
           (static_cast<uint8_t>(utf8[i + 3]) & 0x3FU);
      i += 4;
    } else {
      cp = 0xFFFDU;
      i += 1;
    }
    if (cp <= 0xFFFFU) {
      dst[out++] = static_cast<uint16_t>(cp);
    } else if (out + 1 < max_u16) {
      cp -= 0x10000U;
      dst[out++] = static_cast<uint16_t>(0xD800U | (cp >> 10));
      dst[out++] = static_cast<uint16_t>(0xDC00U | (cp & 0x3FFU));
    } else {
      break;
    }
  }
  return out;
}

static void FillMouseEv(RawWebMouseEvent* ev,
                        int32_t blink_type,
                        int32_t modifiers,
                        int32_t blink_btn,
                        int32_t click_cnt,
                        float wx,
                        float wy,
                        float sx,
                        float sy) {
  ZeroBytes(ev, sizeof(*ev));
  ev->vptr            = zemin_pie_base() + kVtWebMouseEvent;
  ev->frame_scale     = 1.0f;
  ev->time_stamp_us   = static_cast<int64_t>(zemin_monotonic_ns() / 1000ULL);
  ev->type            = blink_type;
  ev->type_range_min  = 0;  // kMouseTypeFirst
  ev->type_range_max  = 5;  // kMouseTypeLast
  ev->modifiers       = modifiers;
  ev->pointer_id      = 0x7fffffff;
  ev->force_bits      = (blink_type == 0) ? 0x3f000000U : 0x7fc00000U;
  ev->button          = blink_btn;
  ev->pointer_type    = 1;  // PointerType::kMouse
  ev->device_id       = -1;
  ev->pos_widget_x    = wx;
  ev->pos_widget_y    = wy;
  ev->pos_screen_x    = sx;
  ev->pos_screen_y    = sy;
  ev->click_count     = click_cnt;
}

static void MapMouseButton(int button_in, bool is_press_or_release,
                           int32_t* out_btn, int32_t* out_down_mod) {
  if (!is_press_or_release && button_in <= 0) {
    *out_btn      = -1;  // kNoButton
    *out_down_mod = 0;
    return;
  }
  if (button_in <= 1) {
    *out_btn      = 0;        // kLeft
    *out_down_mod = (1 << 6); // kLeftButtonDown
  } else if (button_in == 2) {
    *out_btn      = 1;        // kMiddle
    *out_down_mod = (1 << 7); // kMiddleButtonDown
  } else {
    *out_btn      = 2;        // kRight
    *out_down_mod = (1 << 8); // kRightButtonDown
  }
}

static void* ResolveKeyTargetRwhi(void* wc, void** out_main_rwhi) {
  void* main_rfh = zemin_bridge_primary_main_rfh(wc);
  if (!main_rfh) return nullptr;
  void* main_rwhi = GetRfhRwhi(main_rfh);
  if (out_main_rwhi) *out_main_rwhi = main_rwhi;
  if (!main_rwhi) return nullptr;

  using GetFocusedFn = void* (*)(void*, void*);
  void* focused = zemin_va_fn<GetFocusedFn>(kVaWciGetFocusedRwh)(wc, main_rwhi);
  if (focused && focused != main_rwhi) {
    return focused;
  }

  void* clicked_rfh = nullptr;
  for (size_t i = 0; i < 16; ++i) {
    if (g_last_targets[i].wc == wc) {
      clicked_rfh = g_last_targets[i].rfh;
      break;
    }
  }
  if (clicked_rfh && clicked_rfh != main_rfh) {
    ZeminFrameDesc frames[32];
    size_t n = zemin_bridge_collect_frames(wc, frames, 32);
    for (size_t i = 0; i < n; ++i) {
      if (frames[i].rfh == clicked_rfh) {
        void* rwhi = GetRfhRwhi(clicked_rfh);
        if (rwhi) return rwhi;
      }
    }
  }
  return focused ? focused : main_rwhi;
}

static void SendSingleKeyEvent(void* target_rwhi, int32_t blink_type,
                               int vk_code, const uint16_t* u16, size_t u16_len) {
  RawNativeWebKeyboardEvent ev;
  ZeroBytes(&ev, sizeof(ev));
  ev.vptr               = zemin_pie_base() + kVtNativeWebKeyboardEvent;
  ev.frame_scale        = 1.0f;
  ev.time_stamp_us      = static_cast<int64_t>(zemin_monotonic_ns() / 1000ULL);
  ev.type               = blink_type;
  ev.type_range_min     = 7;   // kRawKeyDown
  ev.type_range_max     = 10;  // kChar
  ev.windows_key_code   = vk_code;
  ev.native_key_code    = vk_code;
  ev.skip_if_unhandled  = 1U;
  if (u16 && u16_len > 0) {
    size_t copy_n = (u16_len < 3U) ? u16_len : 3U;
    for (size_t i = 0; i < copy_n; ++i) {
      ev.text[i]            = u16[i];
      ev.unmodified_text[i] = u16[i];
    }
    ev.dom_key = (1U << 21) | static_cast<uint32_t>(u16[0]);
  }
  using FwdKeyFn = void (*)(void*, const void*);
  zemin_va_fn<FwdKeyFn>(kVaRwhiForwardKeyboardEvent)(target_rwhi, &ev);
}

static bool CommitTextOnWidget(void* target_rwhi, const char* text_utf8) {
  if (!text_utf8) return false;
  uint16_t u16_buf[512];
  ZeroBytes(u16_buf, sizeof(u16_buf));
  size_t u16_len = DecodeUtf8ToU16(text_utf8, u16_buf, 511);

  ChromeU16View u16_str;
  ZeroBytes(&u16_str, sizeof(u16_str));
  if (u16_len <= 10U) {
    for (size_t i = 0; i < u16_len; ++i) u16_str.sso.chars[i] = u16_buf[i];
    u16_str.sso.tag = static_cast<uint8_t>(u16_len);
  } else {
    u16_str.lng.data        = u16_buf;
    u16_str.lng.size        = u16_len;
    u16_str.lng.cap_flagged = (u16_len + 1ULL) | (1ULL << 63);
  }

  uintptr_t empty_vec[3] = {0, 0, 0};
  uint64_t  invalid_range = ~0ULL;
  using ImeCommitFn = void (*)(void*, const void*, const void*, const void*, int32_t);
  zemin_va_fn<ImeCommitFn>(kVaRwhiImeCommitText)(
      target_rwhi, &u16_str, empty_vec, &invalid_range, 1);
  return true;
}

}  // namespace zemin_cap_input_ns

extern "C" {

bool zemin_cap_mouse_event_ui(void* wc, int kind, float css_x, float css_y,
                              int button, float wheel_dx, float wheel_dy) {
  using namespace zemin_cap_input_ns;
  if (!CheckValidWc(wc)) return false;

  void* main_rwhi   = nullptr;
  void* target_rfh  = nullptr;
  void* target_rwhi = nullptr;
  float wx = 0.0f, wy = 0.0f, sx = 0.0f, sy = 0.0f;
  if (!HitTestTargetWidget(wc, css_x, css_y, &main_rwhi, &target_rfh,
                           &target_rwhi, &wx, &wy, &sx, &sy)) {
    return false;
  }

  using FwdMouseFn = void (*)(void*, const void*);
  using FwdWheelFn = void (*)(void*, const void*);
  auto fwd_mouse = zemin_va_fn<FwdMouseFn>(kVaRwhiForwardMouseEvent);
  auto fwd_wheel = zemin_va_fn<FwdWheelFn>(kVaRwhiForwardWheelEvent);

  if (kind == ZEMIN_MOUSE_WHEEL) {
    RawWebMouseWheelEvent wev;
    ZeroBytes(&wev, sizeof(wev));
    FillMouseEv(&wev.mouse, 6 /* kMouseWheel */, 0, -1, 0, wx, wy, sx, sy);
    wev.mouse.vptr        = zemin_pie_base() + kVtWebMouseWheelEvent;
    wev.mouse.type_range_min = 6;
    wev.mouse.type_range_max = 6;
    wev.delta_x           = -wheel_dx;
    wev.delta_y           = -wheel_dy;
    wev.wheel_ticks_x     = (wheel_dx != 0.0f) ? (-wheel_dx / 120.0f) : 0.0f;
    wev.wheel_ticks_y     = (wheel_dy != 0.0f) ? (-wheel_dy / 120.0f) : 0.0f;
    wev.accel_ratio_x     = 1.0f;
    wev.accel_ratio_y     = 1.0f;
    wev.phase             = 1;  // kPhaseBegan
    wev.event_action      = 1;  // kScroll
    wev.delta_units       = 1;  // kScrollByPixel
    fwd_wheel(target_rwhi, &wev);
    return true;
  }

  bool is_press_rel = (kind == ZEMIN_MOUSE_DOWN || kind == ZEMIN_MOUSE_UP || kind == ZEMIN_MOUSE_CLICK);
  int32_t blink_btn = -1;
  int32_t down_mod  = 0;
  MapMouseButton(button, is_press_rel, &blink_btn, &down_mod);

  if (kind == ZEMIN_MOUSE_MOVE) {
    RawWebMouseEvent ev;
    FillMouseEv(&ev, 2 /* kMouseMove */, down_mod, blink_btn, 0, wx, wy, sx, sy);
    fwd_mouse(target_rwhi, &ev);
    return true;
  }
  if (kind == ZEMIN_MOUSE_DOWN || kind == ZEMIN_MOUSE_CLICK) {
    RecordClickedFrame(wc, target_rfh);
    EnsureWidgetPageFocused(main_rwhi, target_rwhi);
    RawWebMouseEvent down_ev;
    FillMouseEv(&down_ev, 0 /* kMouseDown */, down_mod, blink_btn, 1, wx, wy, sx, sy);
    fwd_mouse(target_rwhi, &down_ev);
    if (kind == ZEMIN_MOUSE_DOWN) return true;
  }
  if (kind == ZEMIN_MOUSE_UP || kind == ZEMIN_MOUSE_CLICK) {
    RawWebMouseEvent up_ev;
    FillMouseEv(&up_ev, 1 /* kMouseUp */, 0, blink_btn, 1, wx, wy, sx, sy);
    fwd_mouse(target_rwhi, &up_ev);
    return true;
  }
  return false;
}

bool zemin_cap_key_event_ui(void* wc, int kind, int vk_code, const char* text_utf8) {
  using namespace zemin_cap_input_ns;
  if (!CheckValidWc(wc)) return false;

  void* main_rwhi   = nullptr;
  void* target_rwhi = ResolveKeyTargetRwhi(wc, &main_rwhi);
  if (!target_rwhi) return false;
  EnsureWidgetPageFocused(main_rwhi, target_rwhi);

  if (kind == ZEMIN_KEY_COMMIT_TEXT) {
    return CommitTextOnWidget(target_rwhi, text_utf8);
  }

  uint16_t u16[4] = {0, 0, 0, 0};
  size_t u16_len = DecodeUtf8ToU16(text_utf8, u16, 3);

  if (kind == ZEMIN_KEY_DOWN) {
    SendSingleKeyEvent(target_rwhi, 7 /* kRawKeyDown */, vk_code, u16, u16_len);
    return true;
  }
  if (kind == ZEMIN_KEY_CHAR) {
    SendSingleKeyEvent(target_rwhi, 10 /* kChar */, vk_code, u16, u16_len);
    return true;
  }
  if (kind == ZEMIN_KEY_UP) {
    SendSingleKeyEvent(target_rwhi, 9 /* kKeyUp */, vk_code, nullptr, 0);
    return true;
  }
  if (kind == ZEMIN_KEY_PRESS) {
    SendSingleKeyEvent(target_rwhi, 7 /* kRawKeyDown */, vk_code, u16, u16_len);
    if (u16_len > 0) SendSingleKeyEvent(target_rwhi, 10 /* kChar */, vk_code, u16, u16_len);
    SendSingleKeyEvent(target_rwhi, 9 /* kKeyUp */, vk_code, nullptr, 0);
    return true;
  }
  return false;
}

}  // extern "C"
