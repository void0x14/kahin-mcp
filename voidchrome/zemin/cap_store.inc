#include "syms_lifecycle.h"
#include "zemin_internal.h"

namespace zemin_cap_store_ns {

static constexpr uintptr_t kVaGurlCtorSv                   = ZEMIN_VA_GURL_CTOR_SV;
static constexpr uintptr_t kVaGurlDtor                     = ZEMIN_VA_GURL_DTOR;
static constexpr uintptr_t kVaTimeNow                      = ZEMIN_VA_TIME_NOW;
static constexpr uintptr_t kVaCookiePartKeysDtor           = ZEMIN_VA_COOKIE_PART_KEYS_DTOR;
static constexpr uintptr_t kVaCookieOptionsMakeAllIncl     = ZEMIN_VA_COOKIE_OPTS_MAKE_ALL;
static constexpr uintptr_t kVaCanonicalCookieCreate        = ZEMIN_VA_CANONICAL_COOKIE_CREATE;
static constexpr uintptr_t kVaCanonicalCookieDelete        = ZEMIN_VA_CANONICAL_COOKIE_DELETE;
static constexpr uintptr_t kVaBuildCookieLine              = ZEMIN_VA_BUILD_COOKIE_LINE;
static constexpr uintptr_t kVaRphiGetStoragePartition      = ZEMIN_VA_RPHI_GET_STORAGE_PART;
static constexpr uintptr_t kVaSpGetCookieManager           = ZEMIN_VA_SP_GET_COOKIE_MGR;

static constexpr uintptr_t kVaGetCookieListInvokeJt        = ZEMIN_VA_GET_COOKIE_LIST_JT;
static constexpr uintptr_t kVaSetCookieOuterInvokeJt       = ZEMIN_VA_SET_COOKIE_OUTER_JT;
static constexpr uintptr_t kVaSetCookieOuterDestroyJt      = ZEMIN_VA_SET_COOKIE_DESTROY_JT;

static constexpr size_t kVtOffCmGetCookieList              = ZEMIN_VTOFF_CM_GET_COOKIE_LIST;
static constexpr size_t kVtOffCmSetCanonicalCookie         = ZEMIN_VTOFF_CM_SET_COOKIE;
static constexpr size_t kOffGurlIsValid                    = ZEMIN_OFF_GURL_IS_VALID;

using CookiesGetCbFn = void (*)(void* ctx, int status, const char* out, size_t len);
using CookieSetCbFn  = void (*)(void* ctx, int status);

struct CookiesGetSlot {
  uint64_t       token;
  CookiesGetCbFn cb;
  void*          cb_ctx;
};

struct CookieSetSlot {
  uint64_t      token;
  CookieSetCbFn cb;
  void*         cb_ctx;
};

static CookiesGetSlot g_cookies_get_slots[256];
static uint64_t       g_cookies_get_seq = 1ULL;
static CookieSetSlot  g_cookie_set_slots[256];
static uint64_t       g_cookie_set_seq  = 1ULL;

struct alignas(8) StoreBindState0x38 {
  uint32_t  ref_count;
  uint32_t  pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t method_ptr;
  int64_t   this_adj;
  uintptr_t bound_receiver;
};
static_assert(sizeof(StoreBindState0x38) == 0x38, "StoreBindState0x38 size");

struct alignas(8) StoreOuterBindState0x30 {
  uint32_t  ref_count;
  uint32_t  pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t functor_unused;
  void*     inner_bind_state;
};
static_assert(sizeof(StoreOuterBindState0x30) == 0x30, "StoreOuterBindState0x30 size");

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
  if (LoadAt<uintptr_t>(wc, 0) != (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL)) {
    return false;
  }
  return LoadAt<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U;
}

static void* ResolveCookieManager(void* wc) {
  void* rfh = zemin_bridge_primary_main_rfh(wc);
  if (!rfh) return nullptr;

  using GetProcFn = void* (*)(void*);
  void* rph = zemin_va_fn<GetProcFn>(ZEMIN_VA_RFHI_GET_PROCESS)(rfh);
  if (!rph) return nullptr;

  using RphGetSpFn = void* (*)(void*);
  void* sp = zemin_va_fn<RphGetSpFn>(kVaRphiGetStoragePartition)(rph);
  if (!sp) return nullptr;

  using SpGetCmFn = void* (*)(void*);
  return zemin_va_fn<SpGetCmFn>(kVaSpGetCookieManager)(sp);
}

static void ReadStdString(const uint8_t* str_bytes, const char** out_ptr, size_t* out_len) {
  uint8_t tag = str_bytes[23];
  if ((tag & 0x80U) != 0U) {
    *out_ptr = LoadAt<const char*>(str_bytes, 0);
    *out_len = LoadAt<size_t>(str_bytes, 8);
  } else {
    *out_ptr = reinterpret_cast<const char*>(str_bytes);
    *out_len = (tag <= 22U) ? static_cast<size_t>(tag) : 22U;
  }
}

__attribute__((aligned(2))) static void OnGetCookieListResult(
    void* raw_token, const void* cookies_vec, const void* excluded_vec) {
  (void)excluded_vec;
  uintptr_t tok = reinterpret_cast<uintptr_t>(raw_token);
  CookiesGetSlot& slot = g_cookies_get_slots[tok & 255ULL];
  if (slot.token != static_cast<uint64_t>(tok)) return;
  CookiesGetCbFn cb = slot.cb;
  void* cb_ctx      = slot.cb_ctx;
  slot.token        = 0ULL;
  slot.cb           = nullptr;
  slot.cb_ctx       = nullptr;
  if (!cb) return;

  if (!cookies_vec ||
      LoadAt<uintptr_t>(cookies_vec, 0) == LoadAt<uintptr_t>(cookies_vec, 8)) {
    cb(cb_ctx, 0, "", 0);
    return;
  }

  alignas(8) uint8_t line_str[24];
  ZeroBytes(line_str, sizeof(line_str));
  using BuildLineFn = void (*)(void*, const void*);
  zemin_va_fn<BuildLineFn>(kVaBuildCookieLine)(line_str, cookies_vec);

  const char* s_ptr = "";
  size_t s_len      = 0;
  ReadStdString(line_str, &s_ptr, &s_len);
  cb(cb_ctx, 0, s_ptr ? s_ptr : "", s_len);

  if ((line_str[23] & 0x80U) != 0U) {
    void* heap_p    = LoadAt<void*>(line_str, 0);
    size_t heap_cap = LoadAt<size_t>(line_str, 16) & 0x7fffffffffffffffULL;
    using PaDelFn   = void (*)(void*, size_t);
    zemin_va_fn<PaDelFn>(ZEMIN_VA_PA_DELETE_SIZED)(heap_p, heap_cap);
  }
}

__attribute__((aligned(2))) static void OnCookieSetResult(void* raw_token) {
  uintptr_t tok = reinterpret_cast<uintptr_t>(raw_token);
  CookieSetSlot& slot = g_cookie_set_slots[tok & 255ULL];
  if (slot.token != static_cast<uint64_t>(tok)) return;
  CookieSetCbFn cb = slot.cb;
  void* cb_ctx     = slot.cb_ctx;
  slot.token       = 0ULL;
  slot.cb          = nullptr;
  slot.cb_ctx      = nullptr;
  if (cb) cb(cb_ctx, 0);
}

static uint64_t AllocGetSlot(CookiesGetCbFn cb, void* cb_ctx) {
  if (!cb) return 0ULL;
  size_t chosen = static_cast<size_t>(g_cookies_get_seq) & 255U;
  for (size_t off = 0; off < 256U; ++off) {
    size_t cand = (static_cast<size_t>(g_cookies_get_seq) + off) & 255U;
    if (g_cookies_get_slots[cand].token == 0ULL) {
      chosen = cand;
      break;
    }
  }
  uint64_t gen = g_cookies_get_seq++;
  if (gen == 0ULL) gen = g_cookies_get_seq++;
  uint64_t tok = (gen << 8) | static_cast<uint64_t>(chosen);
  g_cookies_get_slots[chosen].token  = tok;
  g_cookies_get_slots[chosen].cb     = cb;
  g_cookies_get_slots[chosen].cb_ctx = cb_ctx;
  return tok;
}

static uint64_t AllocSetSlot(CookieSetCbFn cb, void* cb_ctx) {
  if (!cb) return 0ULL;
  size_t chosen = static_cast<size_t>(g_cookie_set_seq) & 255U;
  for (size_t off = 0; off < 256U; ++off) {
    size_t cand = (static_cast<size_t>(g_cookie_set_seq) + off) & 255U;
    if (g_cookie_set_slots[cand].token == 0ULL) {
      chosen = cand;
      break;
    }
  }
  uint64_t gen = g_cookie_set_seq++;
  if (gen == 0ULL) gen = g_cookie_set_seq++;
  uint64_t tok = (gen << 8) | static_cast<uint64_t>(chosen);
  g_cookie_set_slots[chosen].token  = tok;
  g_cookie_set_slots[chosen].cb     = cb;
  g_cookie_set_slots[chosen].cb_ctx = cb_ctx;
  return tok;
}

}  // namespace zemin_cap_store_ns

extern "C" {

bool zemin_cap_cookies_get_ui(
    void* wc, const char* url,
    void (*cb)(void* ctx, int status, const char* out, size_t len),
    void* cb_ctx) {
  using namespace zemin_cap_store_ns;
  if (!url || !CheckValidWc(wc)) return false;

  void* cm = ResolveCookieManager(wc);
  if (!cm) return false;
  uintptr_t cm_vt = LoadAt<uintptr_t>(cm, 0);
  if (!cm_vt) return false;
  using GetCookieListFn = void (*)(void*, const void*, const void*, const void*, void*);
  auto get_fn = *reinterpret_cast<GetCookieListFn const*>(cm_vt + kVtOffCmGetCookieList);
  if (!get_fn) return false;

  alignas(8) uint8_t gurl[0x80];
  ZeroBytes(gurl, sizeof(gurl));
  using GurlCtorFn = void (*)(void*, const char*, size_t);
  using GurlDtorFn = void (*)(void*);
  zemin_va_fn<GurlCtorFn>(kVaGurlCtorSv)(gurl, url, zemin_strlen(url));
  if (gurl[kOffGurlIsValid] == 0U) {
    zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
    return false;
  }

  using PaNewFn = void* (*)(size_t);
  auto* bs = static_cast<StoreBindState0x38*>(
      zemin_va_fn<PaNewFn>(ZEMIN_VA_PA_NEW)(sizeof(StoreBindState0x38)));
  if (!bs) {
    zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
    return false;
  }

  uint64_t tok                  = AllocGetSlot(cb, cb_ctx);
  uintptr_t pie                 = zemin_pie_base();
  bs->ref_count                 = 1U;
  bs->pad0                      = 0U;
  bs->polymorphic_invoke        = pie + kVaGetCookieListInvokeJt;
  bs->destructor                = pie + ZEMIN_VA_BIND_DTOR_0X38;
  bs->query_cancellation_traits = pie + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  bs->method_ptr                = reinterpret_cast<uintptr_t>(&OnGetCookieListResult);
  bs->this_adj                  = 0;
  bs->bound_receiver            = static_cast<uintptr_t>(tok);

  alignas(8) uint8_t opts[0x28];
  ZeroBytes(opts, sizeof(opts));
  using MakeAllInclFn = void* (*)(void*);
  zemin_va_fn<MakeAllInclFn>(kVaCookieOptionsMakeAllIncl)(opts);

  alignas(8) uint8_t part_keys[0x28];
  ZeroBytes(part_keys, sizeof(part_keys));
  part_keys[0x18] = 1U;

  get_fn(cm, gurl, opts, part_keys, bs);

  using PartKeysDtorFn = void (*)(void*);
  zemin_va_fn<PartKeysDtorFn>(kVaCookiePartKeysDtor)(part_keys);
  zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
  return true;
}

bool zemin_cap_cookie_set_ui(
    void* wc, const char* url, const char* cookie_line,
    void (*cb)(void* ctx, int status),
    void* cb_ctx) {
  using namespace zemin_cap_store_ns;
  if (!url || !cookie_line || !CheckValidWc(wc)) return false;

  void* cm = ResolveCookieManager(wc);
  if (!cm) return false;
  uintptr_t cm_vt = LoadAt<uintptr_t>(cm, 0);
  if (!cm_vt) return false;
  using SetCookieFn = void (*)(void*, const void*, const void*, const void*, void*);
  auto set_fn = *reinterpret_cast<SetCookieFn const*>(cm_vt + kVtOffCmSetCanonicalCookie);
  if (!set_fn) return false;

  alignas(8) uint8_t gurl[0x80];
  ZeroBytes(gurl, sizeof(gurl));
  using GurlCtorFn = void (*)(void*, const char*, size_t);
  using GurlDtorFn = void (*)(void*);
  zemin_va_fn<GurlCtorFn>(kVaGurlCtorSv)(gurl, url, zemin_strlen(url));
  if (gurl[kOffGurlIsValid] == 0U) {
    zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
    return false;
  }

  using TimeNowFn = int64_t (*)(void);
  int64_t now_us = zemin_va_fn<TimeNowFn>(kVaTimeNow)();

  alignas(8) uint8_t nullopt_pk[0x80];
  ZeroBytes(nullopt_pk, sizeof(nullopt_pk));

  using CreateCookieFn = void* (*)(
      const void*, const char*, size_t, int64_t, int64_t, bool,
      const void*, int32_t, void*);
  void* cookie = zemin_va_fn<CreateCookieFn>(kVaCanonicalCookieCreate)(
      gurl, cookie_line, zemin_strlen(cookie_line),
      now_us, 0LL, false, nullopt_pk, 3 /* kOther */, nullptr);
  if (!cookie) {
    zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
    return false;
  }

  using PaNewFn       = void* (*)(size_t);
  using PaDelFn       = void (*)(void*, size_t);
  using DelCookieFn   = void (*)(void*);
  auto pa_new         = zemin_va_fn<PaNewFn>(ZEMIN_VA_PA_NEW);
  auto pa_del         = zemin_va_fn<PaDelFn>(ZEMIN_VA_PA_DELETE_SIZED);
  auto del_cookie     = zemin_va_fn<DelCookieFn>(kVaCanonicalCookieDelete);

  auto* inner = static_cast<StoreBindState0x38*>(pa_new(sizeof(StoreBindState0x38)));
  if (!inner) {
    del_cookie(cookie);
    zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
    return false;
  }

  auto* outer = static_cast<StoreOuterBindState0x30*>(pa_new(sizeof(StoreOuterBindState0x30)));
  if (!outer) {
    pa_del(inner, sizeof(StoreBindState0x38));
    del_cookie(cookie);
    zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
    return false;
  }

  uint64_t tok                   = AllocSetSlot(cb, cb_ctx);
  uintptr_t pie                  = zemin_pie_base();
  inner->ref_count               = 1U;
  inner->pad0                    = 0U;
  inner->polymorphic_invoke      = pie + ZEMIN_VA_BIND_INVOKE_METHOD_0;
  inner->destructor              = pie + ZEMIN_VA_BIND_DTOR_0X38;
  inner->query_cancellation_traits = pie + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  inner->method_ptr              = reinterpret_cast<uintptr_t>(&OnCookieSetResult);
  inner->this_adj                = 0;
  inner->bound_receiver          = static_cast<uintptr_t>(tok);

  outer->ref_count               = 1U;
  outer->pad0                    = 0U;
  outer->polymorphic_invoke      = pie + kVaSetCookieOuterInvokeJt;
  outer->destructor              = pie + kVaSetCookieOuterDestroyJt;
  outer->query_cancellation_traits = pie + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  outer->functor_unused          = 0ULL;
  outer->inner_bind_state        = inner;

  alignas(8) uint8_t opts[0x28];
  ZeroBytes(opts, sizeof(opts));
  using MakeAllInclFn = void* (*)(void*);
  zemin_va_fn<MakeAllInclFn>(kVaCookieOptionsMakeAllIncl)(opts);

  set_fn(cm, cookie, gurl, opts, outer);

  del_cookie(cookie);
  zemin_va_fn<GurlDtorFn>(kVaGurlDtor)(gurl);
  return true;
}

}  // extern "C"
