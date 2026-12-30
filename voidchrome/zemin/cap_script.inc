#include "syms_lifecycle.h"
#include "zemin_internal.h"

namespace zemin_cap_script_ns {

static constexpr uintptr_t kVaRfhiExecJsForTestsInternal = ZEMIN_VA_RFHI_EXEC_JS_INTERNAL;
static constexpr uintptr_t kVaOuterInvokeJt              = ZEMIN_VA_JS_OUTER_INVOKE_JT;
static constexpr uintptr_t kVaOuterDestroyJt             = ZEMIN_VA_JS_OUTER_DESTROY_JT;
static constexpr uintptr_t kVaInnerMethodInvokeJt        = ZEMIN_VA_JS_INNER_METHOD_JT;

using JsDoneCbFn = void (*)(void* ctx, int status, const char* out_utf8, size_t out_len);

struct JsCallbackSlot {
  uint64_t   token;
  JsDoneCbFn cb;
  void*      cb_ctx;
};

static JsCallbackSlot g_js_cb_slots[256];
static uint64_t       g_js_cb_seq = 1ULL;

struct alignas(8) JsInnerBindState0x38 {
  uint32_t  ref_count;
  uint32_t  pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t method_ptr;
  int64_t   this_adj;
  uintptr_t bound_receiver;
};
static_assert(sizeof(JsInnerBindState0x38) == 0x38, "JsInnerBindState0x38 size");

struct alignas(8) JsOuterBindState0x30 {
  uint32_t  ref_count;
  uint32_t  pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t functor_unused;
  void*     inner_bind_state;
};
static_assert(sizeof(JsOuterBindState0x30) == 0x30, "JsOuterBindState0x30 size");

struct alignas(8) ChromeU16Script {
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
static_assert(sizeof(ChromeU16Script) == 24, "ChromeU16Script size");

extern "C" int snprintf(char* str, size_t size, const char* format, ...);

template <typename T>
static inline T LoadValAt(const void* p, size_t off) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(p) + off);
}

static inline bool IsValidWc(const void* wc) {
  if (!wc) return false;
  if (LoadValAt<uintptr_t>(wc, 0) != (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL)) {
    return false;
  }
  return LoadValAt<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U;
}

static inline bool IsValidLiveRfh(void* rfh) {
  if (!rfh) return false;
  if (LoadValAt<uintptr_t>(rfh, 0) != (zemin_pie_base() + ZEMIN_VT_RENDER_FRAME_HOST_IMPL)) {
    return false;
  }
  if (LoadValAt<uint32_t>(rfh, ZEMIN_OFF_RFHI_LIFECYCLE_STATE) <= 1U) {
    return false;
  }
  using IsLiveFn = bool (*)(void*);
  return zemin_va_fn<IsLiveFn>(ZEMIN_VA_RFHI_IS_LIVE)(rfh);
}

static void ReadStdStringView(const void* std_str, const char** out_ptr, size_t* out_len) {
  const auto* bytes = static_cast<const uint8_t*>(std_str);
  uint8_t tag = bytes[23];
  if ((tag & 0x80U) != 0U) {
    *out_ptr = LoadValAt<const char*>(std_str, 0);
    *out_len = LoadValAt<size_t>(std_str, 8);
  } else {
    *out_ptr = reinterpret_cast<const char*>(bytes);
    *out_len = (tag <= 22U) ? static_cast<size_t>(tag) : 22U;
  }
}

__attribute__((aligned(2))) static void OnJsValueResult(void* raw_token, void* base_val) {
  uintptr_t tok = reinterpret_cast<uintptr_t>(raw_token);
  JsCallbackSlot& slot = g_js_cb_slots[tok & 255ULL];
  if (slot.token != static_cast<uint64_t>(tok)) return;
  JsDoneCbFn cb = slot.cb;
  void* cb_ctx  = slot.cb_ctx;
  slot.token    = 0ULL;
  slot.cb       = nullptr;
  slot.cb_ctx   = nullptr;
  if (!cb) return;

  if (!base_val) {
    cb(cb_ctx, -1, "", 0);
    return;
  }

  uint8_t vtype = LoadValAt<uint8_t>(base_val, 0x18);
  char num_buf[64];
  if (vtype == 4U) {  // Value::Type::STRING
    const char* s_ptr = "";
    size_t s_len = 0;
    ReadStdStringView(base_val, &s_ptr, &s_len);
    cb(cb_ctx, 0, s_ptr ? s_ptr : "", s_len);
  } else if (vtype == 1U) {  // BOOLEAN
    bool b = LoadValAt<uint8_t>(base_val, 0) != 0U;
    cb(cb_ctx, 0, b ? "true" : "false", b ? 4U : 5U);
  } else if (vtype == 2U) {  // INTEGER
    int v = LoadValAt<int32_t>(base_val, 0);
    int n = snprintf(num_buf, sizeof(num_buf), "%d", v);
    cb(cb_ctx, 0, num_buf, (n > 0) ? static_cast<size_t>(n) : 0U);
  } else if (vtype == 3U) {  // DOUBLE
    double d = LoadValAt<double>(base_val, 0);
    int n = snprintf(num_buf, sizeof(num_buf), "%.15g", d);
    cb(cb_ctx, 0, num_buf, (n > 0) ? static_cast<size_t>(n) : 0U);
  } else if (vtype == 0U) {  // NONE (null/undefined or JS exception)
    cb(cb_ctx, 0, "", 0);
  } else {
    cb(cb_ctx, 0, "[object]", 8U);
  }
}

static size_t Utf8ToU16Len(const char* src, size_t len) {
  size_t out = 0;
  for (size_t i = 0; i < len;) {
    uint8_t c0 = static_cast<uint8_t>(src[i]);
    if (c0 < 0x80U) {
      i += 1;
      out += 1;
    } else if ((c0 & 0xE0U) == 0xC0U && i + 1 < len) {
      i += 2;
      out += 1;
    } else if ((c0 & 0xF0U) == 0xE0U && i + 2 < len) {
      i += 3;
      out += 1;
    } else if ((c0 & 0xF8U) == 0xF0U && i + 3 < len) {
      i += 4;
      out += 2;
    } else {
      i += 1;
      out += 1;
    }
  }
  return out;
}

static size_t EncodeUtf8ToU16(const char* src, size_t len, uint16_t* dst) {
  size_t out = 0;
  for (size_t i = 0; i < len;) {
    uint8_t c0 = static_cast<uint8_t>(src[i]);
    uint32_t cp = 0;
    if (c0 < 0x80U) {
      cp = c0;
      i += 1;
    } else if ((c0 & 0xE0U) == 0xC0U && i + 1 < len) {
      cp = ((c0 & 0x1FU) << 6) | (static_cast<uint8_t>(src[i + 1]) & 0x3FU);
      i += 2;
    } else if ((c0 & 0xF0U) == 0xE0U && i + 2 < len) {
      cp = ((c0 & 0x0FU) << 12) |
           ((static_cast<uint8_t>(src[i + 1]) & 0x3FU) << 6) |
           (static_cast<uint8_t>(src[i + 2]) & 0x3FU);
      i += 3;
    } else if ((c0 & 0xF8U) == 0xF0U && i + 3 < len) {
      cp = ((c0 & 0x07U) << 18) |
           ((static_cast<uint8_t>(src[i + 1]) & 0x3FU) << 12) |
           ((static_cast<uint8_t>(src[i + 2]) & 0x3FU) << 6) |
           (static_cast<uint8_t>(src[i + 3]) & 0x3FU);
      i += 4;
    } else {
      cp = 0xFFFDU;
      i += 1;
    }
    if (cp <= 0xFFFFU) {
      dst[out++] = static_cast<uint16_t>(cp);
    } else {
      cp -= 0x10000U;
      dst[out++] = static_cast<uint16_t>(0xD800U | (cp >> 10));
      dst[out++] = static_cast<uint16_t>(0xDC00U | (cp & 0x3FFU));
    }
  }
  dst[out] = 0;
  return out;
}

}  // namespace zemin_cap_script_ns

extern "C" bool zemin_cap_eval_js_ui(
    void* wc, void* rfh, const char* js_utf8, size_t js_len,
    void (*cb)(void* ctx, int status, const char* out_utf8, size_t out_len),
    void* cb_ctx) {
  using namespace zemin_cap_script_ns;

  if (!js_utf8) return false;

  void* target_rfh = rfh;
  if (!target_rfh) {
    if (!IsValidWc(wc)) return false;
    target_rfh = LoadValAt<void*>(wc, ZEMIN_OFF_WC_PRIMARY_MAIN_RFH);
  } else if (wc && !IsValidWc(wc)) {
    return false;
  }

  if (!IsValidLiveRfh(target_rfh)) return false;

  size_t u16_reserve = Utf8ToU16Len(js_utf8, js_len);
  ChromeU16Script script;
  memset(&script, 0, sizeof(script));

  uint16_t stack_u16[512];
  void* mmap_buf = nullptr;
  size_t mmap_bytes = 0;

  if (u16_reserve <= 10U) {
    size_t actual_len = EncodeUtf8ToU16(js_utf8, js_len, script.sso.chars);
    script.sso.tag = static_cast<uint8_t>(actual_len);
  } else if (u16_reserve < 512U) {
    size_t actual_len = EncodeUtf8ToU16(js_utf8, js_len, stack_u16);
    script.lng.data = stack_u16;
    script.lng.size = actual_len;
    script.lng.cap_flagged = (actual_len + 1ULL) | (1ULL << 63);
  } else {
    size_t needed_bytes = (u16_reserve + 1ULL) * sizeof(uint16_t);
    mmap_bytes = (needed_bytes + 4095ULL) & ~4095ULL;
    mmap_buf = zemin_sys_mmap(nullptr, mmap_bytes, 0x3 /* PROT_READ|PROT_WRITE */,
                              0x22 /* MAP_PRIVATE|MAP_ANONYMOUS */, -1, 0);
    if (mmap_buf == ZEMIN_MAP_FAILED || !mmap_buf) return false;
    auto* heap_u16 = static_cast<uint16_t*>(mmap_buf);
    size_t actual_len = EncodeUtf8ToU16(js_utf8, js_len, heap_u16);
    script.lng.data = heap_u16;
    script.lng.size = actual_len;
    script.lng.cap_flagged = (actual_len + 1ULL) | (1ULL << 63);
  }

  using PaNewFn = void* (*)(size_t);
  using PaDeleteSizedFn = void (*)(void*, size_t);
  auto pa_new = zemin_va_fn<PaNewFn>(ZEMIN_VA_PA_NEW);
  auto pa_del = zemin_va_fn<PaDeleteSizedFn>(ZEMIN_VA_PA_DELETE_SIZED);

  auto* inner = static_cast<JsInnerBindState0x38*>(pa_new(sizeof(JsInnerBindState0x38)));
  if (!inner) {
    if (mmap_buf) zemin_sys_munmap(mmap_buf, mmap_bytes);
    return false;
  }

  auto* outer = static_cast<JsOuterBindState0x30*>(pa_new(sizeof(JsOuterBindState0x30)));
  if (!outer) {
    pa_del(inner, sizeof(JsInnerBindState0x38));
    if (mmap_buf) zemin_sys_munmap(mmap_buf, mmap_bytes);
    return false;
  }

  uint64_t tok = 0ULL;
  if (cb) {
    size_t chosen_idx = static_cast<size_t>(g_js_cb_seq) & 255U;
    for (size_t off = 0; off < 256U; ++off) {
      size_t cand = (static_cast<size_t>(g_js_cb_seq) + off) & 255U;
      if (g_js_cb_slots[cand].token == 0ULL) {
        chosen_idx = cand;
        break;
      }
    }
    uint64_t gen = g_js_cb_seq++;
    if (gen == 0ULL) gen = g_js_cb_seq++;
    tok = (gen << 8) | static_cast<uint64_t>(chosen_idx);
    g_js_cb_slots[chosen_idx].token = tok;
    g_js_cb_slots[chosen_idx].cb = cb;
    g_js_cb_slots[chosen_idx].cb_ctx = cb_ctx;
  }

  uintptr_t pie = zemin_pie_base();

  inner->ref_count = 1U;
  inner->pad0 = 0U;
  inner->polymorphic_invoke = pie + kVaInnerMethodInvokeJt;
  inner->destructor = pie + ZEMIN_VA_BIND_DTOR_0X38;
  inner->query_cancellation_traits = pie + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  inner->method_ptr = reinterpret_cast<uintptr_t>(&OnJsValueResult);
  inner->this_adj = 0;
  inner->bound_receiver = static_cast<uintptr_t>(tok);

  outer->ref_count = 1U;
  outer->pad0 = 0U;
  outer->polymorphic_invoke = pie + kVaOuterInvokeJt;
  outer->destructor = pie + kVaOuterDestroyJt;
  outer->query_cancellation_traits = pie + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  outer->functor_unused = 0ULL;
  outer->inner_bind_state = inner;

  using ExecJsInternalFn = void (*)(void*, const ChromeU16Script*, bool, int32_t, void*);
  zemin_va_fn<ExecJsInternalFn>(kVaRfhiExecJsForTestsInternal)(
      target_rfh, &script, false, 0, outer);

  if (mmap_buf) {
    zemin_sys_munmap(mmap_buf, mmap_bytes);
  }
  return true;
}
