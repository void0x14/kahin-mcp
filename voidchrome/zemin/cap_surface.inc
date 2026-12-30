#include "syms_lifecycle.h"
#include "zemin_internal.h"

namespace zemin_cap_surface_ns {

static constexpr uintptr_t kVaRfhiGetView               = ZEMIN_VA_RFHI_GET_VIEW;
static constexpr uintptr_t kVaWcIncrementCapturerCount  = ZEMIN_VA_WC_INC_CAPTURER;
static constexpr uintptr_t kVaWcDecrementCapturerCount  = ZEMIN_VA_WC_DEC_CAPTURER;
static constexpr uintptr_t kVaBindStateHolderDtor       = ZEMIN_VA_BIND_HOLDER_DTOR;
static constexpr uintptr_t kVaSurfCopyInvokeMethodJt    = ZEMIN_VA_SURF_COPY_INVOKE_JT;

static constexpr size_t kOffWcHiddenCapturerCount       = ZEMIN_OFF_WC_HIDDEN_CAPTURER;
static constexpr size_t kVtOffRwhvIsSurfaceAvailable    = ZEMIN_VTOFF_RWHV_IS_SURF_AVAIL;
static constexpr size_t kVtOffRwhvCopyFromSurface       = ZEMIN_VTOFF_RWHV_COPY_FROM_SURF;
static constexpr size_t kVtOffRwhvGetDeviceScaleFactor  = ZEMIN_VTOFF_RWHV_GET_DSF;

static constexpr int32_t kSkColorTypeRgba8888           = 4;
static constexpr int32_t kSkColorTypeRgb888x            = 5;
static constexpr int32_t kSkColorTypeBgra8888           = 6;

using RgbaDoneCbFn = void (*)(void* ctx, int status, const uint8_t* rgba,
                              int w, int h, float dpr);

struct GfxSize {
  int32_t w;
  int32_t h;
};

struct GfxRect {
  int32_t x;
  int32_t y;
  int32_t w;
  int32_t h;
};

struct alignas(8) SurfBindState0x38 {
  uint32_t  ref_count;
  uint32_t  pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t method_ptr;
  int64_t   this_adj;
  uintptr_t bound_receiver;
};
static_assert(sizeof(SurfBindState0x38) == 0x38, "SurfBindState0x38 size");

struct SurfCaptureSlot {
  uint64_t     token;
  RgbaDoneCbFn cb;
  void*        cb_ctx;
  float        dpr;
};

static SurfCaptureSlot g_surf_slots[256];
static uint64_t        g_surf_seq = 1ULL;

template <typename T>
static inline T LoadSurfAt(const void* p, size_t off) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(p) + off);
}

static inline bool CheckLiveWc(const void* wc) {
  if (!wc) return false;
  if (LoadSurfAt<uintptr_t>(wc, 0) != (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL)) {
    return false;
  }
  return LoadSurfAt<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U;
}

static inline bool CheckWcVptr(const void* wc) {
  if (!wc) return false;
  return LoadSurfAt<uintptr_t>(wc, 0) == (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL);
}

static inline void* GetPrimaryMainView(void* wc) {
  void* rfh = zemin_bridge_primary_main_rfh(wc);
  if (!rfh) return nullptr;
  using GetViewFn = void* (*)(void*);
  return zemin_va_fn<GetViewFn>(kVaRfhiGetView)(rfh);
}

__attribute__((aligned(2))) static void OnCopyFromSurfaceResult(void* raw_token,
                                                                const void* expected_res) {
  uintptr_t tok = reinterpret_cast<uintptr_t>(raw_token);
  SurfCaptureSlot& slot = g_surf_slots[tok & 255ULL];
  if (slot.token != static_cast<uint64_t>(tok)) return;
  RgbaDoneCbFn cb = slot.cb;
  void* cb_ctx    = slot.cb_ctx;
  float dpr       = slot.dpr;
  slot.token      = 0ULL;
  slot.cb         = nullptr;
  slot.cb_ctx     = nullptr;
  if (!cb) return;

  if (!expected_res || LoadSurfAt<uint8_t>(expected_res, 0x00) != 0U) {
    cb(cb_ctx, -1, nullptr, 0, 0, dpr);
    return;
  }

  const uint8_t* sk_bmp = static_cast<const uint8_t*>(expected_res) + 0x08;
  const uint8_t* pixels = LoadSurfAt<const uint8_t*>(sk_bmp, 0x08);
  size_t row_bytes      = LoadSurfAt<size_t>(sk_bmp, 0x10);
  int32_t color_type    = LoadSurfAt<int32_t>(sk_bmp, 0x20);
  int32_t w             = LoadSurfAt<int32_t>(sk_bmp, 0x28);
  int32_t h             = LoadSurfAt<int32_t>(sk_bmp, 0x2C);
  if (!pixels || w <= 0 || h <= 0 || row_bytes < static_cast<size_t>(w) * 4ULL) {
    cb(cb_ctx, -1, nullptr, 0, 0, dpr);
    return;
  }

  size_t tight_row = static_cast<size_t>(w) * 4ULL;
  if (color_type == kSkColorTypeRgba8888 && row_bytes == tight_row) {
    cb(cb_ctx, 0, pixels, w, h, dpr);
    return;
  }
  if (color_type != kSkColorTypeRgba8888 &&
      color_type != kSkColorTypeRgb888x &&
      color_type != kSkColorTypeBgra8888) {
    cb(cb_ctx, -1, nullptr, 0, 0, dpr);
    return;
  }

  size_t total_bytes = tight_row * static_cast<size_t>(h);
  const uintptr_t base = zemin_pie_base();
  using PaNewFn = void* (*)(size_t);
  using PaDelSizedFn = void (*)(void*, size_t);
  auto pa_new = reinterpret_cast<PaNewFn>(base + ZEMIN_VA_PA_NEW);
  auto pa_del = reinterpret_cast<PaDelSizedFn>(base + ZEMIN_VA_PA_DELETE_SIZED);

  auto* rgba_buf = static_cast<uint8_t*>(pa_new(total_bytes));
  if (!rgba_buf) {
    cb(cb_ctx, -2, nullptr, 0, 0, dpr);
    return;
  }

  bool swap_rb = (color_type == kSkColorTypeBgra8888);
  bool force_opaque = (color_type == kSkColorTypeRgb888x);
  for (int32_t y = 0; y < h; ++y) {
    const uint8_t* src_row = pixels + static_cast<size_t>(y) * row_bytes;
    uint8_t* dst_row       = rgba_buf + static_cast<size_t>(y) * tight_row;
    if (swap_rb) {
      for (int32_t x = 0; x < w; ++x) {
        dst_row[x * 4 + 0] = src_row[x * 4 + 2];
        dst_row[x * 4 + 1] = src_row[x * 4 + 1];
        dst_row[x * 4 + 2] = src_row[x * 4 + 0];
        dst_row[x * 4 + 3] = src_row[x * 4 + 3];
      }
    } else {
      for (int32_t x = 0; x < w; ++x) {
        dst_row[x * 4 + 0] = src_row[x * 4 + 0];
        dst_row[x * 4 + 1] = src_row[x * 4 + 1];
        dst_row[x * 4 + 2] = src_row[x * 4 + 2];
        dst_row[x * 4 + 3] = force_opaque ? 255U : src_row[x * 4 + 3];
      }
    }
  }

  cb(cb_ctx, 0, rgba_buf, w, h, dpr);
  pa_del(rgba_buf, total_bytes);
}

static void* MakeSurfCopyBindState(uintptr_t token) {
  uintptr_t fn_addr = reinterpret_cast<uintptr_t>(&OnCopyFromSurfaceResult);
  if ((fn_addr & 1ULL) != 0ULL) return nullptr;

  const uintptr_t base = zemin_pie_base();
  using PaNewFn = void* (*)(size_t);
  auto pa_new = reinterpret_cast<PaNewFn>(base + ZEMIN_VA_PA_NEW);
  auto* bs = static_cast<SurfBindState0x38*>(pa_new(sizeof(SurfBindState0x38)));
  if (!bs) return nullptr;

  bs->ref_count                 = 1U;
  bs->pad0                      = 0U;
  bs->polymorphic_invoke        = base + kVaSurfCopyInvokeMethodJt;
  bs->destructor                = base + ZEMIN_VA_BIND_DTOR_0X38;
  bs->query_cancellation_traits = base + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  bs->method_ptr                = fn_addr;
  bs->this_adj                  = 0;
  bs->bound_receiver            = token;
  return bs;
}

}  // namespace zemin_cap_surface_ns

extern "C" {

bool zemin_cap_capturer_acquire_ui(void* wc) {
  using namespace zemin_cap_surface_ns;
  if (!CheckLiveWc(wc)) return false;

  GfxSize empty_sz = {0, 0};
  void* sret_runner = nullptr;
  using IncCapFn = void* (*)(void**, void*, const GfxSize*, bool, bool, bool);
  zemin_va_fn<IncCapFn>(kVaWcIncrementCapturerCount)(
      &sret_runner, wc, &empty_sz, true, true, false);
  if (sret_runner) {
    using HolderDtorFn = void (*)(void**);
    zemin_va_fn<HolderDtorFn>(kVaBindStateHolderDtor)(&sret_runner);
  }
  return true;
}

void zemin_cap_capturer_release_ui(void* wc) {
  using namespace zemin_cap_surface_ns;
  if (!CheckWcVptr(wc)) return;
  if (LoadSurfAt<int32_t>(wc, kOffWcHiddenCapturerCount) <= 0) return;

  using DecCapFn = void (*)(void*, bool, bool, bool);
  zemin_va_fn<DecCapFn>(kVaWcDecrementCapturerCount)(wc, true, true, false);
}

bool zemin_cap_capture_rgba_ui(void* wc,
                               int css_x,
                               int css_y,
                               int css_w,
                               int css_h,
                               void (*cb)(void* ctx, int status, const uint8_t* rgba,
                                          int w, int h, float dpr),
                               void* cb_ctx) {
  using namespace zemin_cap_surface_ns;
  if (!cb || !CheckLiveWc(wc)) return false;

  void* rwhv = GetPrimaryMainView(wc);
  if (!rwhv) return false;
  uintptr_t vt = LoadSurfAt<uintptr_t>(rwhv, 0);
  if (!vt) return false;

  using IsAvailFn = bool (*)(void*);
  using GetDsfFn  = float (*)(const void*);
  using CopyFn    = void (*)(void*, const GfxRect*, const GfxSize*, int64_t, void*);

  auto is_avail_fn = *reinterpret_cast<IsAvailFn const*>(vt + kVtOffRwhvIsSurfaceAvailable);
  auto get_dsf_fn  = *reinterpret_cast<GetDsfFn const*>(vt + kVtOffRwhvGetDeviceScaleFactor);
  auto copy_fn     = *reinterpret_cast<CopyFn const*>(vt + kVtOffRwhvCopyFromSurface);
  if (!is_avail_fn || !copy_fn || !is_avail_fn(rwhv)) return false;

  float dpr = get_dsf_fn ? get_dsf_fn(rwhv) : 1.0f;
  if (!(dpr > 0.0f)) dpr = 1.0f;

  uint64_t tok = 0ULL;
  size_t chosen = 256U;
  for (size_t probe = 0; probe < 256U; ++probe) {
    uint64_t cand = (g_surf_seq++);
    if (cand == 0ULL) cand = (g_surf_seq++);
    size_t idx = static_cast<size_t>(cand & 255ULL);
    if (g_surf_slots[idx].token == 0ULL) {
      tok    = cand;
      chosen = idx;
      break;
    }
  }
  if (chosen >= 256U) return false;

  void* bs = MakeSurfCopyBindState(static_cast<uintptr_t>(tok));
  if (!bs) return false;

  g_surf_slots[chosen].token  = tok;
  g_surf_slots[chosen].cb     = cb;
  g_surf_slots[chosen].cb_ctx = cb_ctx;
  g_surf_slots[chosen].dpr    = dpr;

  GfxRect src_rect = (css_w > 0 && css_h > 0) ? GfxRect{css_x, css_y, css_w, css_h}
                                              : GfxRect{0, 0, 0, 0};
  GfxSize dst_size = {0, 0};
  copy_fn(rwhv, &src_rect, &dst_size, 3000000LL, bs);
  return true;
}

}  // extern "C"
