#include "syms_lifecycle.h"
#include "zemin_internal.h"

namespace {

struct ZeminChromeLocation {
  const char* function_name;
  const char* file_name;
  int32_t     line_number;
  uint32_t    pad;
  const void* program_counter;
};

struct ZeminBindState0x38 {
  uint32_t  ref_count;
  uint32_t  pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t method_ptr;
  int64_t   this_adj;
  uintptr_t bound_receiver;
};
static_assert(sizeof(ZeminBindState0x38) == 0x38, "BindState0x38 size mismatch");

static void* g_last_destroyed_wc = nullptr;

template <typename T>
static inline T LoadField(const void* obj, size_t byte_off) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(obj) + byte_off);
}

static inline bool IsWebContentsImpl(const void* wc) {
  if (!wc) return false;
  return LoadField<uintptr_t>(wc, 0) == (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL);
}

static inline bool IsRenderFrameHostImpl(const void* rfh) {
  if (!rfh) return false;
  return LoadField<uintptr_t>(rfh, 0) == (zemin_pie_base() + ZEMIN_VT_RENDER_FRAME_HOST_IMPL);
}

static void ExtractChromeStdString(const void* std_str, char* dst, size_t dst_cap) {
  if (!dst || dst_cap == 0) return;
  dst[0] = '\0';
  if (!std_str) return;

  const auto* bytes = static_cast<const uint8_t*>(std_str);
  uint8_t tag = bytes[23];
  const char* src_ptr = nullptr;
  size_t src_len = 0;

  if ((tag & 0x80U) != 0U) {
    src_ptr = LoadField<const char*>(std_str, 0);
    src_len = LoadField<size_t>(std_str, 8);
  } else {
    src_ptr = reinterpret_cast<const char*>(bytes);
    src_len = static_cast<size_t>(tag);
    if (src_len > 22U) src_len = 22U;
  }

  if (!src_ptr || src_len == 0) return;
  size_t n = (src_len < dst_cap - 1U) ? src_len : (dst_cap - 1U);
  memcpy(dst, src_ptr, n);
  dst[n] = '\0';
}

struct ZeminGfxRect {
  int32_t x;
  int32_t y;
  int32_t w;
  int32_t h;
};

static inline void* FrameViewBoundsHelper(void* rfh) {
  if (!rfh) return nullptr;
  using GetViewFn = void* (*)(void*);
  return zemin_va_fn<GetViewFn>(ZEMIN_VA_RFHI_GET_VIEW)(rfh);
}

static inline ZeminGfxRect FrameViewRect(void* rwhv) {
  ZeminGfxRect r = {0, 0, 0, 0};
  if (!rwhv) return r;
  uintptr_t vt = LoadField<uintptr_t>(rwhv, 0);
  if (!vt) return r;
  using BoundsFn = ZeminGfxRect (*)(void*);
  auto fn = *reinterpret_cast<BoundsFn const*>(vt + ZEMIN_VTOFF_RWHV_GET_BOUNDS);
  return fn ? fn(rwhv) : r;
}

static void* MakeTaskBindState(void (*fn)(void*), void* arg) {
  if (!fn || ((reinterpret_cast<uintptr_t>(fn) & 1ULL) != 0ULL)) return nullptr;

  const uintptr_t base = zemin_pie_base();
  using PaNewFn = void* (*)(size_t);
  auto pa_new = reinterpret_cast<PaNewFn>(base + ZEMIN_VA_PA_NEW);
  auto* bs = static_cast<ZeminBindState0x38*>(pa_new(sizeof(ZeminBindState0x38)));
  if (!bs) return nullptr;

  bs->ref_count                 = 1U;
  bs->pad0                      = 0U;
  bs->polymorphic_invoke        = base + ZEMIN_VA_BIND_INVOKE_METHOD_0;
  bs->destructor                = base + ZEMIN_VA_BIND_DTOR_0X38;
  bs->query_cancellation_traits = base + ZEMIN_VA_BIND_CANCEL_UNRETAINED;
  bs->method_ptr                = reinterpret_cast<uintptr_t>(fn);
  bs->this_adj                  = 0;
  bs->bound_receiver            = reinterpret_cast<uintptr_t>(arg);
  return bs;
}

static inline void FillLocation(ZeminChromeLocation* loc, const void* pc) {
  static const char kEmpty[] = "";
  loc->function_name   = kEmpty;
  loc->file_name       = kEmpty;
  loc->line_number     = 1;
  loc->pad             = 0U;
  loc->program_counter = pc;
}

static void* ResolveWebContentsFromRwhi(void* rwhi) {
  if (!rwhi) return nullptr;
  void* dlg = LoadField<void*>(rwhi, ZEMIN_OFF_RWHI_DELEGATE);
  if (!dlg) return nullptr;

  const uintptr_t base = zemin_pie_base();
  if (LoadField<uintptr_t>(dlg, 0) != (base + ZEMIN_VT_WC_RWH_DELEGATE)) {
    return nullptr;
  }

  void* wc = static_cast<uint8_t*>(dlg) - ZEMIN_OFF_WC_RWH_DELEGATE_SUBOBJ;
  if (!IsWebContentsImpl(wc)) return nullptr;

  // Walk up to outer WebContents if this is an inner guest/portal WebContents
  for (int depth = 0; depth < 4; ++depth) {
    void* outer = LoadField<void*>(wc, ZEMIN_OFF_WC_OUTER_WEB_CONTENTS);
    if (!outer || !IsWebContentsImpl(outer)) break;
    wc = outer;
  }
  return wc;
}

static void ReadNavHandleFields(void* nav_handle,
                                int64_t* out_nav_id,
                                bool* out_is_primary_main,
                                bool* out_is_same_doc,
                                bool* out_has_committed,
                                char* out_url,
                                size_t url_cap) {
  *out_nav_id          = 0;
  *out_is_primary_main = false;
  *out_is_same_doc     = false;
  *out_has_committed   = false;
  if (out_url && url_cap > 0) out_url[0] = '\0';
  if (!nav_handle) return;

  const uintptr_t vt = LoadField<uintptr_t>(nav_handle, 0);
  if (!vt) return;

  using GetIdFn   = int64_t (*)(const void*);
  using GetUrlFn  = const void* (*)(void*);
  using PredCstFn = bool (*)(const void*);

  auto get_id   = *reinterpret_cast<GetIdFn const*>(vt + ZEMIN_VTOFF_NAV_GET_ID);
  auto get_url  = *reinterpret_cast<GetUrlFn const*>(vt + ZEMIN_VTOFF_NAV_GET_URL);
  auto is_pmf   = *reinterpret_cast<PredCstFn const*>(vt + ZEMIN_VTOFF_NAV_IS_PRIMARY_MAIN);
  auto is_same  = *reinterpret_cast<PredCstFn const*>(vt + ZEMIN_VTOFF_NAV_IS_SAME_DOCUMENT);
  auto has_comm = *reinterpret_cast<PredCstFn const*>(vt + ZEMIN_VTOFF_NAV_HAS_COMMITTED);

  *out_nav_id          = get_id(nav_handle);
  *out_is_primary_main = is_pmf(nav_handle);
  *out_is_same_doc     = is_same(nav_handle);
  *out_has_committed   = has_comm(nav_handle);

  const void* gurl = get_url(nav_handle);
  if (gurl && out_url && url_cap > 0) {
    ExtractChromeStdString(gurl, out_url, url_cap);
  }
}

static void* GetRfhProcessHost(void* rfh) {
  if (!IsRenderFrameHostImpl(rfh)) return nullptr;
  using GetProcFn = void* (*)(const void*);
  auto fn = zemin_va_fn<GetProcFn>(ZEMIN_VA_RFHI_GET_PROCESS);
  return fn(rfh);
}

static uint32_t GetProcessHostOsPid(void* rph) {
  if (!rph) return 0U;
  const uintptr_t vt = LoadField<uintptr_t>(rph, 0);
  if (!vt) return 0U;

  using GetBaseProcFn = const void* (*)(void*);
  auto fn = *reinterpret_cast<GetBaseProcFn const*>(vt + ZEMIN_VTOFF_RPHI_GET_PROCESS);
  const void* base_proc = fn ? fn(rph) : nullptr;
  if (!base_proc) return 0U;

  int32_t pid = * static_cast<const int32_t*>(base_proc);
  return (pid > 0) ? static_cast<uint32_t>(pid) : 0U;
}

// ============================================================================
// Declarative Prologue Stubs on BrowserThread::UI
// ============================================================================

ZEMIN_DEFINE_PROLOGUE_STUB(WcDidStartNavigation,
                           ZEMIN_VA_WC_DID_START_NAVIGATION,
                           0U,
                           void,
                           (void* wc, void* nav_handle)) {
  if (wc && nav_handle && LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U) {
    int64_t nav_id = 0;
    bool is_pmf = false;
    bool is_same = false;
    bool has_comm = false;
    char url_buf[ZEMIN_URL_CAP];
    ReadNavHandleFields(nav_handle, &nav_id, &is_pmf, &is_same, &has_comm,
                        url_buf, sizeof(url_buf));
    if (is_pmf && !is_same) {
      zemin_core_on_nav_start(wc, nav_id, is_pmf, is_same, url_buf);
    }
  }
  zemin_orig_WcDidStartNavigation(wc, nav_handle);
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcDidFinishNavigation,
                           ZEMIN_VA_WC_DID_FINISH_NAVIGATION,
                           0U,
                           void,
                           (void* wc, void* nav_handle)) {
  int64_t nav_id = 0;
  bool is_pmf = false;
  bool is_same = false;
  bool has_comm = false;
  char url_buf[ZEMIN_URL_CAP];
  bool valid_before = (wc != nullptr && nav_handle != nullptr &&
                       LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U);
  if (valid_before) {
    ReadNavHandleFields(nav_handle, &nav_id, &is_pmf, &is_same, &has_comm,
                        url_buf, sizeof(url_buf));
  }

  g_last_destroyed_wc = nullptr;
  zemin_orig_WcDidFinishNavigation(wc, nav_handle);

  if (valid_before && has_comm && g_last_destroyed_wc != wc &&
      IsWebContentsImpl(wc) &&
      LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U) {
    zemin_core_on_nav_commit(wc, nav_id, is_pmf, is_same, url_buf);
  }
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcDomContentLoaded,
                           ZEMIN_VA_WC_DOM_CONTENT_LOADED,
                           0U,
                           void,
                           (void* wc, void* rfh)) {
  zemin_orig_WcDomContentLoaded(wc, rfh);
  if (!IsWebContentsImpl(wc) ||
      LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) != 0U) {
    return;
  }
  void* pmf = zemin_bridge_primary_main_rfh(wc);
  if (rfh && rfh == pmf) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_DOM_READY);
  } else if (rfh) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_SUBFRAME_ATTACH);
  }
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcDocOnLoadCompleted,
                           ZEMIN_VA_WC_DOC_ONLOAD_COMPLETED,
                           0U,
                           void,
                           (void* wc, void* rfh)) {
  zemin_orig_WcDocOnLoadCompleted(wc, rfh);
  if (!IsWebContentsImpl(wc) ||
      LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) != 0U) {
    return;
  }
  void* pmf = zemin_bridge_primary_main_rfh(wc);
  if (rfh && rfh == pmf) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_LOAD);
  } else if (rfh) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_MUTATION_ACTIVITY);
  }
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcRenderFrameCreated,
                           ZEMIN_VA_WC_RENDER_FRAME_CREATED,
                           0U,
                           void,
                           (void* wc, void* rfh)) {
  zemin_orig_WcRenderFrameCreated(wc, rfh);
  if (!IsWebContentsImpl(wc) || !IsRenderFrameHostImpl(rfh) ||
      LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) != 0U) {
    return;
  }
  if (LoadField<void*>(rfh, ZEMIN_OFF_RFHI_PARENT_RFH) != nullptr) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_SUBFRAME_ATTACH);
  }
}

ZEMIN_DEFINE_PROLOGUE_STUB(RwhiOnRenderFrameMetadataAfterActivation,
                           ZEMIN_VA_RWHI_ON_RFM_AFTER_ACT,
                           0U,
                           void,
                           (void* rwhi, int64_t activation_time_ticks)) {
  zemin_orig_RwhiOnRenderFrameMetadataAfterActivation(rwhi, activation_time_ticks);
  void* wc = ResolveWebContentsFromRwhi(rwhi);
  if (wc && LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_MUTATION_ACTIVITY);
  }
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcRenderViewTerminated,
                           ZEMIN_VA_WC_RENDER_VIEW_TERMINATED,
                           0U,
                           void,
                           (void* wc, void* rvh, int status, int error_code)) {
  if (wc && rvh && IsWebContentsImpl(wc) &&
      LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U) {
    void* pmf = LoadField<void*>(wc, ZEMIN_OFF_WC_PRIMARY_MAIN_RFH);
    void* active_rvh = pmf ? LoadField<void*>(pmf, ZEMIN_OFF_RFHI_RENDER_VIEW_HOST) : nullptr;
    if (active_rvh && active_rvh == rvh) {
      zemin_core_on_wc_gone(wc, ZEMIN_GONE_CRASHED);
    }
  }
  zemin_orig_WcRenderViewTerminated(wc, rvh, status, error_code);
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcAboutToBeDiscarded,
                           ZEMIN_VA_WC_ABOUT_TO_BE_DISCARDED,
                           0U,
                           void,
                           (void* wc, void* new_contents)) {
  if (wc) {
    zemin_core_on_wc_gone(wc, ZEMIN_GONE_DISCARDED);
  }
  zemin_orig_WcAboutToBeDiscarded(wc, new_contents);
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcDiscard,
                           ZEMIN_VA_WC_DISCARD,
                           0U,
                           void,
                           (void* wc, void* on_discarded_cb)) {
  if (wc) {
    zemin_core_on_wc_gone(wc, ZEMIN_GONE_DISCARDED);
  }
  zemin_orig_WcDiscard(wc, on_discarded_cb);
}

ZEMIN_DEFINE_PROLOGUE_STUB(WcDtorComplete,
                           ZEMIN_VA_WC_DTOR_COMPLETE,
                           0U,
                           void,
                           (void* wc)) {
  if (wc) {
    g_last_destroyed_wc = wc;
    zemin_core_on_wc_gone(wc, ZEMIN_GONE_DESTROYED);
  }
  zemin_orig_WcDtorComplete(wc);
}

}  // namespace

// ============================================================================
// Exported C Bridge API (Consumed by zemin_core.cc, zemin_scope.cc, cap bridge)
// ============================================================================

extern "C" {

bool zemin_bridge_post_threadpool_task(void (*fn)(void*), void* arg) {
  if (!fn) return false;
  const uintptr_t base = zemin_pie_base();
  void* tp = *reinterpret_cast<void* const*>(base + ZEMIN_VA_GLOBAL_THREAD_POOL);
  if (!tp) return false;

  void* bs = MakeTaskBindState(fn, arg);
  if (!bs) return false;

  ZeminChromeLocation loc;
  FillLocation(&loc, reinterpret_cast<const void*>(&zemin_bridge_post_threadpool_task));

  const void* traits = reinterpret_cast<const void*>(base + ZEMIN_VA_RODATA_THREADPOOL_TRAITS);
  using PostTpDelayedFn = bool (*)(void*, const ZeminChromeLocation*, const void*, void*, int64_t);
  auto post_fn = reinterpret_cast<PostTpDelayedFn>(base + ZEMIN_VA_THREAD_POOL_POST_DELAYED);
  return post_fn(tp, &loc, traits, bs, 0);
}

bool zemin_bridge_post_ui_delayed_task(void (*fn)(void*), void* arg, uint32_t delay_ms) {
  if (!fn) return false;
  const uintptr_t base = zemin_pie_base();
  void* bte = *reinterpret_cast<void* const*>(base + ZEMIN_VA_GLOBAL_BROWSER_TASK_EXEC);
  if (!bte) return false;

  void* ui_handle = LoadField<void*>(bte, ZEMIN_OFF_BTE_UI_HANDLE);
  if (!ui_handle) return false;

  void* runner = LoadField<void*>(ui_handle, ZEMIN_OFF_UI_HANDLE_USER_BLOCKING);
  if (!runner) return false;

  const uintptr_t runner_vt = LoadField<uintptr_t>(runner, 0);
  if (!runner_vt) return false;

  void* bs = MakeTaskBindState(fn, arg);
  if (!bs) return false;

  ZeminChromeLocation loc;
  FillLocation(&loc, reinterpret_cast<const void*>(&zemin_bridge_post_ui_delayed_task));

  int64_t delay_us = static_cast<int64_t>(delay_ms) * 1000LL;
  using PostDelayedFn = bool (*)(void*, const ZeminChromeLocation*, void*, int64_t);
  auto post_fn = *reinterpret_cast<PostDelayedFn const*>(runner_vt + 0x00ULL);
  return post_fn(runner, &loc, bs, delay_us);
}

bool zemin_bridge_post_ui_task(void (*fn)(void*), void* arg) {
  return zemin_bridge_post_ui_delayed_task(fn, arg, 0U);
}

void* zemin_bridge_primary_main_rfh(void* wc) {
  if (!IsWebContentsImpl(wc)) return nullptr;
  if (LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) != 0U) return nullptr;
  void* rfh = LoadField<void*>(wc, ZEMIN_OFF_WC_PRIMARY_MAIN_RFH);
  return IsRenderFrameHostImpl(rfh) ? rfh : nullptr;
}

bool zemin_bridge_is_loading(void* wc) {
  if (!IsWebContentsImpl(wc)) return false;
  if (LoadField<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) != 0U) return false;
  using IsLoadingFn = bool (*)(void*);
  auto fn = zemin_va_fn<IsLoadingFn>(ZEMIN_VA_WC_IS_LOADING);
  return fn(wc);
}

size_t zemin_bridge_collect_frames(void* wc, ZeminFrameDesc* out, size_t max_out) {
  if (!out || max_out == 0) return 0;
  void* main_rfh = zemin_bridge_primary_main_rfh(wc);
  if (!main_rfh) return 0;

  void* main_rph = GetRfhProcessHost(main_rfh);

  void* queue[64];
  size_t q_head = 0;
  size_t q_tail = 0;
  queue[q_tail++] = main_rfh;

  using IsLiveFn = bool (*)(void*);
  auto is_live_fn = zemin_va_fn<IsLiveFn>(ZEMIN_VA_RFHI_IS_LIVE);

  size_t written = 0;
  ZeminGfxRect main_view_rect = {0, 0, 0, 0};
  while (q_head < q_tail && written < max_out) {
    void* rfh = queue[q_head++];
    if (!IsRenderFrameHostImpl(rfh)) continue;

    uint32_t lc_state = LoadField<uint32_t>(rfh, ZEMIN_OFF_RFHI_LIFECYCLE_STATE);
    if (lc_state != ZEMIN_RFHI_LIFECYCLE_ACTIVE) continue;

    bool live = is_live_fn(rfh);
    if (!live) continue;

    void* parent_rfh = LoadField<void*>(rfh, ZEMIN_OFF_RFHI_PARENT_RFH);
    void* rph = GetRfhProcessHost(rfh);
    int32_t proc_id = rph ? LoadField<int32_t>(rph, ZEMIN_OFF_RPHI_CHILD_PROCESS_ID) : -1;
    int32_t routing_id = LoadField<int32_t>(rfh, ZEMIN_OFF_RFHI_ROUTING_ID);
    uint32_t os_pid = GetProcessHostOsPid(rph);
    bool is_main = (rfh == main_rfh && parent_rfh == nullptr);

    ZeminFrameDesc* d = &out[written++];
    memset(d, 0, sizeof(*d));
    d->rfh             = rfh;
    d->parent_rfh      = is_main ? nullptr : parent_rfh;
    d->frame_id        = (static_cast<int64_t>(proc_id) << 32) |
                         static_cast<int64_t>(static_cast<uint32_t>(routing_id));
    d->process_host_id = proc_id;
    d->renderer_os_pid = os_pid;
    d->is_main_frame   = is_main ? 1U : 0U;
    d->is_oopif        = (!is_main && main_rph && rph && rph != main_rph) ? 1U : 0U;
    d->is_live         = 1U;

    const void* gurl = static_cast<const uint8_t*>(rfh) + ZEMIN_OFF_RFHI_LAST_COMMITTED_URL;
    ExtractChromeStdString(gurl, d->url, sizeof(d->url));

    if (is_main) {
      main_view_rect = FrameViewRect(FrameViewBoundsHelper(rfh));
    }
    ZeminGfxRect vr = FrameViewRect(FrameViewBoundsHelper(rfh));
    if (vr.w > 0 && vr.h > 0) {
      d->view_x = static_cast<int32_t>(vr.x - main_view_rect.x);
      d->view_y = static_cast<int32_t>(vr.y - main_view_rect.y);
      d->view_w = static_cast<int32_t>(vr.w);
      d->view_h = static_cast<int32_t>(vr.h);
    }

    // Enqueue active child FrameTreeNodes in DOM/tree order
    void* const* child_begin = LoadField<void* const*>(rfh, ZEMIN_OFF_RFHI_CHILDREN_BEGIN);
    void* const* child_end   = LoadField<void* const*>(rfh, ZEMIN_OFF_RFHI_CHILDREN_END);
    if (child_begin && child_end && child_end > child_begin) {
      size_t count = static_cast<size_t>(child_end - child_begin);
      if (count > 64U) count = 64U;
      for (size_t i = 0; i < count && q_tail < 64U; ++i) {
        void* ftn = child_begin[i];
        if (!ftn) continue;
        void* child_rfh = LoadField<void*>(ftn, ZEMIN_OFF_FTN_CURRENT_RFH);
        if (child_rfh) {
          queue[q_tail++] = child_rfh;
        }
      }
    }
  }

  return written;
}

}  // extern "C"
