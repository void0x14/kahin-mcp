#include "syms_lifecycle.h"
#include "zemin_internal.h"

namespace zemin_cap_loader_ns {

static constexpr uintptr_t kVaMaybeProxyRequest            = ZEMIN_VA_MAYBE_PROXY_REQUEST;
static constexpr uintptr_t kVaGaiaUrlsGetInstance          = ZEMIN_VA_GAIA_URLS_GET_INSTANCE;
static constexpr uintptr_t kVaWcFromRfh                    = ZEMIN_VA_WC_FROM_RFH;
static constexpr uintptr_t kVaWcFromFtnId                  = ZEMIN_VA_WC_FROM_FTN_ID;
static constexpr uintptr_t kVaRfhiUpdateSubresourceLoaders = ZEMIN_VA_RFHI_UPDATE_SUBRES_LOADERS;

static constexpr uintptr_t kVaIprCtor                      = ZEMIN_VA_IPR_CTOR;
static constexpr uintptr_t kVaIprCreateLoaderCallA         = ZEMIN_VA_IPR_CREATE_CALL_A;
static constexpr uintptr_t kVaIprCreateLoaderCallB         = ZEMIN_VA_IPR_CREATE_CALL_B;
static constexpr uintptr_t kVaIprOnReceiveResponse         = ZEMIN_VA_IPR_ON_RECV_RESP;
static constexpr uintptr_t kVaIprOnComplete                = ZEMIN_VA_IPR_ON_COMPLETE;
static constexpr uintptr_t kVaIprOnCompleteThunk           = ZEMIN_VA_IPR_ON_COMPLETE_THUNK;
static constexpr uintptr_t kVaIprDtor                      = ZEMIN_VA_IPR_DTOR;

static constexpr uintptr_t kVaUrlLoaderFactoryCreateStart  = ZEMIN_VA_URL_FAC_CREATE_START;
static constexpr uintptr_t kVaUrlLoaderClientOnRecvResp    = ZEMIN_VA_URL_CLI_ON_RECV_RESP;
static constexpr uintptr_t kVaUrlLoaderClientOnComplete    = ZEMIN_VA_URL_CLI_ON_COMPLETE;
static constexpr uintptr_t kVaUrlLoaderClientOnXferSize    = ZEMIN_VA_URL_CLI_ON_XFER_SIZE;
static constexpr uintptr_t kVaRemoteEnsureProxy            = ZEMIN_VA_REMOTE_ENSURE_PROXY;
static constexpr uintptr_t kVaAssocRemoteEnsureProxy       = ZEMIN_VA_ASSOC_REMOTE_ENSURE_PROXY;

static constexpr uintptr_t kVaResourceRequestCopyCtor      = ZEMIN_VA_RES_REQ_COPY_CTOR;
static constexpr uintptr_t kVaResourceRequestDtor          = ZEMIN_VA_RES_REQ_DTOR;
static constexpr uintptr_t kVaUrlResponseHeadCtor          = ZEMIN_VA_URL_RESP_HEAD_CTOR;
static constexpr uintptr_t kVaUrlResponseHeadDtor          = ZEMIN_VA_URL_RESP_HEAD_DTOR;
static constexpr uintptr_t kVaHttpRespHeadersCtor          = ZEMIN_VA_HTTP_RESP_HDRS_CTOR;
static constexpr uintptr_t kVaParseHeadersMimeCharset      = ZEMIN_VA_PARSE_HDRS_MIME;
static constexpr uintptr_t kVaCompletionStatusCtor         = ZEMIN_VA_COMPLETION_STATUS_CTOR;
static constexpr uintptr_t kVaCompletionStatusDtor         = ZEMIN_VA_COMPLETION_STATUS_DTOR;
static constexpr uintptr_t kVaTimeNow                      = ZEMIN_VA_TIME_NOW;
static constexpr uintptr_t kVaTimeTicksNow                 = ZEMIN_VA_TIME_TICKS_NOW;

static constexpr uintptr_t kVaMojoThunksBase               = ZEMIN_VA_MOJO_THUNKS_BASE;
static constexpr size_t    kOffThunkClose                  = ZEMIN_OFF_THUNK_CLOSE;
static constexpr size_t    kOffThunkCreateDataPipe         = ZEMIN_OFF_THUNK_CREATE_PIPE;
static constexpr size_t    kOffThunkWriteData              = ZEMIN_OFF_THUNK_WRITE_DATA;
static constexpr size_t    kOffThunkBeginReadData          = ZEMIN_OFF_THUNK_BEGIN_READ;
static constexpr size_t    kOffThunkEndReadData            = ZEMIN_OFF_THUNK_END_READ;

static constexpr size_t kResourceRequestBytes              = ZEMIN_OFF_RES_REQ_BYTES;
static constexpr size_t kUrlResponseHeadBytes              = ZEMIN_OFF_URL_RESP_HEAD_BYTES;
static constexpr size_t kHttpRespHeadersBytes              = ZEMIN_OFF_HTTP_RESP_HDRS_BYTES;
static constexpr size_t kCompletionStatusBytes             = ZEMIN_OFF_COMPLETION_STATUS_BYTES;

static constexpr size_t kMaxNetHooks                       = 16U;
static constexpr size_t kMaxNetReqs                        = 128U;
static constexpr size_t kRespMmapBytes                     = 0x14000ULL;
static constexpr size_t kRespHdrCap                        = 0x03800ULL;
static constexpr size_t kRespBodyCap                       = 0x10000ULL;

struct alignas(8) MojoCreateDataPipeOpts {
  uint32_t struct_size;
  uint32_t flags;
  uint32_t element_num_bytes;
  uint32_t capacity_num_bytes;
};

struct alignas(8) MojoDataRwOpts {
  uint32_t struct_size;
  uint32_t flags;
};

struct alignas(8) PendingRemoteRaw {
  uint64_t pipe;
  uint32_t version;
  uint32_t pad;
};

enum NetReqState : uint8_t {
  kReqEmpty     = 0,
  kReqPaused    = 1,
  kReqInFlight  = 2,
  kReqFulfilled = 3,
  kReqCallback  = 4
};

struct NetHookSlot {
  void*            wc;
  ZeminNetCallback cb;
  void*            user_ctx;
  uint8_t          active;
};

struct NetReqSlot {
  uint64_t token;
  uint64_t req_id;
  void*    wc;
  void*    rfh;
  void*    ipr;
  void*    saved_req_ptr;
  uint8_t* resp_mmap;
  size_t   resp_hdr_len;
  size_t   resp_body_len;
  uint64_t saved_loader_rx_pipe;
  uint64_t saved_client_pipe;
  uint32_t saved_client_ver;
  int32_t  saved_mojo_req_id;
  uint32_t saved_options;
  uint32_t saved_traffic_tag;
  int32_t  resp_status_code;
  uint64_t tee_src_cons;
  uint64_t tee_dst_prod;
  uint8_t  is_subframe;
  uint8_t  state;
  uint8_t  resp_fired;
  uint8_t  completed;
  char     method[16];
};

static NetHookSlot g_net_hooks[kMaxNetHooks];
static uint32_t    g_net_hook_count = 0U;
static NetReqSlot  g_net_reqs[kMaxNetReqs];
static uint64_t    g_net_req_gen    = 1ULL;
static uint64_t    g_net_req_seq    = 1ULL;
static void*       g_ipr_build_stk[8];
static uint32_t    g_ipr_build_top  = 0U;
static uint8_t     g_tee_pump_sched = 0U;

template <typename T>
static inline T LoadAt(const void* p, size_t off) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(p) + off);
}

template <typename T>
static inline void StoreAt(void* p, size_t off, T v) {
  *reinterpret_cast<T*>(static_cast<uint8_t*>(p) + off) = v;
}

static inline bool IsWcImpl(const void* wc) {
  if (!wc) return false;
  return LoadAt<uintptr_t>(wc, 0) == (zemin_pie_base() + ZEMIN_VT_WEB_CONTENTS_IMPL);
}

static inline bool CheckValidWc(const void* wc) {
  return IsWcImpl(wc) && LoadAt<uint8_t>(wc, ZEMIN_OFF_WC_IS_BEING_DESTROYED) == 0U;
}

static void* NormalizeOuterWc(void* wc) {
  if (!IsWcImpl(wc)) return nullptr;
  for (int depth = 0; depth < 4; ++depth) {
    void* outer = LoadAt<void*>(wc, ZEMIN_OFF_WC_OUTER_WEB_CONTENTS);
    if (!outer || !IsWcImpl(outer)) break;
    wc = outer;
  }
  return wc;
}

static NetHookSlot* FindHookSlot(void* wc) {
  if (!wc) return nullptr;
  for (size_t i = 0; i < kMaxNetHooks; ++i) {
    if (g_net_hooks[i].active && g_net_hooks[i].wc == wc) {
      return &g_net_hooks[i];
    }
  }
  return nullptr;
}

static void RefreshWcSubresourceLoaders(void* wc) {
  if (!CheckValidWc(wc)) return;
  ZeminFrameDesc frames[64];
  size_t n = zemin_bridge_collect_frames(wc, frames, 64U);
  using UpdateFn = void (*)(void*);
  auto update_fn = zemin_va_fn<UpdateFn>(kVaRfhiUpdateSubresourceLoaders);
  for (size_t i = 0; i < n; ++i) {
    if (frames[i].rfh && frames[i].is_live) {
      update_fn(frames[i].rfh);
    }
  }
}

static inline void MojoCloseHandle(uint64_t h) {
  if (h == 0ULL) return;
  using Fn = uint32_t (*)(uint64_t);
  auto fn = *reinterpret_cast<Fn const*>(zemin_pie_base() + kVaMojoThunksBase + kOffThunkClose);
  if (fn) fn(h);
}

static inline uint32_t MojoCreatePipe(uint32_t cap_bytes, uint64_t* out_prod, uint64_t* out_cons) {
  *out_prod = 0ULL;
  *out_cons = 0ULL;
  MojoCreateDataPipeOpts opts{16U, 0U, 1U, cap_bytes < 64U ? 64U : cap_bytes};
  using Fn = uint32_t (*)(const MojoCreateDataPipeOpts*, uint64_t*, uint64_t*);
  auto fn = *reinterpret_cast<Fn const*>(
      zemin_pie_base() + kVaMojoThunksBase + kOffThunkCreateDataPipe);
  return fn ? fn(&opts, out_prod, out_cons) : 3U;
}

static inline uint32_t MojoWritePipe(uint64_t prod, const void* buf, uint32_t* io_len, uint32_t flags) {
  MojoDataRwOpts opts{8U, flags};
  using Fn = uint32_t (*)(uint64_t, const void*, uint32_t*, const MojoDataRwOpts*);
  auto fn = *reinterpret_cast<Fn const*>(
      zemin_pie_base() + kVaMojoThunksBase + kOffThunkWriteData);
  return fn ? fn(prod, buf, io_len, &opts) : 3U;
}

static inline uint32_t MojoBeginReadPipe(uint64_t cons, const void** out_buf, uint32_t* out_len) {
  *out_buf = nullptr;
  *out_len = 0U;
  MojoDataRwOpts opts{8U, 0U};
  using Fn = uint32_t (*)(uint64_t, const MojoDataRwOpts*, const void**, uint32_t*);
  auto fn = *reinterpret_cast<Fn const*>(
      zemin_pie_base() + kVaMojoThunksBase + kOffThunkBeginReadData);
  return fn ? fn(cons, &opts, out_buf, out_len) : 3U;
}

static inline uint32_t MojoEndReadPipe(uint64_t cons, uint32_t read_len) {
  using Fn = uint32_t (*)(uint64_t, uint32_t, const void*);
  auto fn = *reinterpret_cast<Fn const*>(
      zemin_pie_base() + kVaMojoThunksBase + kOffThunkEndReadData);
  return fn ? fn(cons, read_len, nullptr) : 3U;
}

static void ReadStdStr(const void* str_obj, const char** out_ptr, size_t* out_len) {
  const auto* b = static_cast<const uint8_t*>(str_obj);
  uint8_t tag = b[23];
  if ((tag & 0x80U) != 0U) {
    *out_ptr = LoadAt<const char*>(b, 0);
    *out_len = LoadAt<size_t>(b, 8);
  } else {
    *out_ptr = reinterpret_cast<const char*>(b);
    *out_len = (tag <= 22U) ? static_cast<size_t>(tag) : 22U;
  }
}

static NetHookSlot* ResolveHookForIpr(void* ipr,
                                      void** out_wc,
                                      void** out_rfh,
                                      uint32_t* out_is_subframe) {
  *out_wc          = nullptr;
  *out_rfh         = nullptr;
  *out_is_subframe = 0U;
  if (!ipr || __atomic_load_n(&g_net_hook_count, __ATOMIC_ACQUIRE) == 0U) return nullptr;

  void* factory = LoadAt<void*>(ipr, 0x28ULL);
  void* bs      = factory ? LoadAt<void*>(factory, 0x10ULL) : nullptr;
  if (!bs) return nullptr;
  int32_t ftn_id = LoadAt<int32_t>(bs, 0x28ULL);

  using WcFromFtnFn = void* (*)(int32_t);
  void* wc = NormalizeOuterWc(zemin_va_fn<WcFromFtnFn>(kVaWcFromFtnId)(ftn_id));
  NetHookSlot* hook = FindHookSlot(wc);
  if (!hook) return nullptr;

  *out_wc          = wc;
  *out_is_subframe = (LoadAt<uint8_t>(ipr, 0x3ecULL) == 0U) ? 1U : 0U;
  ZeminFrameDesc frames[64];
  size_t n = zemin_bridge_collect_frames(wc, frames, 64U);
  for (size_t i = 0; i < n; ++i) {
    void* ftn = frames[i].rfh ? LoadAt<void*>(frames[i].rfh, 0x130ULL) : nullptr;
    if (ftn && LoadAt<int32_t>(ftn, 0x10ULL) == ftn_id) {
      *out_rfh         = frames[i].rfh;
      *out_is_subframe = frames[i].is_main_frame ? 0U : 1U;
      break;
    }
  }
  return hook;
}

static void ReleaseReqSlot(NetReqSlot* s) {
  if (!s || s->state == kReqEmpty) return;
  if (s->saved_req_ptr) {
    using DtorFn  = void (*)(void*);
    using PaDelFn = void (*)(void*, size_t);
    zemin_va_fn<DtorFn>(kVaResourceRequestDtor)(s->saved_req_ptr);
    zemin_va_fn<PaDelFn>(ZEMIN_VA_PA_DELETE_SIZED)(s->saved_req_ptr, kResourceRequestBytes);
    s->saved_req_ptr = nullptr;
  }
  if (s->saved_loader_rx_pipe != 0ULL) {
    MojoCloseHandle(s->saved_loader_rx_pipe);
    s->saved_loader_rx_pipe = 0ULL;
  }
  if (s->saved_client_pipe != 0ULL) {
    MojoCloseHandle(s->saved_client_pipe);
    s->saved_client_pipe = 0ULL;
  }
  if (s->tee_src_cons != 0ULL) {
    MojoCloseHandle(s->tee_src_cons);
    s->tee_src_cons = 0ULL;
  }
  if (s->tee_dst_prod != 0ULL) {
    MojoCloseHandle(s->tee_dst_prod);
    s->tee_dst_prod = 0ULL;
  }
  if (s->resp_mmap) {
    zemin_sys_madvise(s->resp_mmap, kRespMmapBytes, ZEMIN_MADV_DONTNEED);
    zemin_sys_munmap(s->resp_mmap, kRespMmapBytes);
    s->resp_mmap = nullptr;
  }
  memset(s, 0, sizeof(*s));
}

static NetReqSlot* AllocReqSlot() {
  size_t chosen = static_cast<size_t>(g_net_req_gen) & (kMaxNetReqs - 1U);
  for (size_t off = 0; off < kMaxNetReqs; ++off) {
    size_t idx = (static_cast<size_t>(g_net_req_gen) + off) & (kMaxNetReqs - 1U);
    if (g_net_reqs[idx].state == kReqEmpty) {
      chosen = idx;
      break;
    }
  }
  if (g_net_reqs[chosen].state != kReqEmpty) {
    ReleaseReqSlot(&g_net_reqs[chosen]);
  }
  uint64_t gen = g_net_req_gen++;
  if (gen == 0ULL) gen = g_net_req_gen++;
  NetReqSlot* s = &g_net_reqs[chosen];
  memset(s, 0, sizeof(*s));
  s->token  = (gen << 8) | static_cast<uint64_t>(chosen);
  s->req_id = g_net_req_seq++;
  return s;
}

static NetReqSlot* LookupReqByHandle(void* req_handle) {
  uintptr_t tok = reinterpret_cast<uintptr_t>(req_handle);
  if (tok == 0ULL) return nullptr;
  NetReqSlot* s = &g_net_reqs[tok & (kMaxNetReqs - 1U)];
  if (s->state == kReqEmpty || s->token != static_cast<uint64_t>(tok)) return nullptr;
  return s;
}

static NetReqSlot* LookupReqByIpr(void* ipr) {
  if (!ipr) return nullptr;
  for (size_t i = 0; i < kMaxNetReqs; ++i) {
    if (g_net_reqs[i].state != kReqEmpty && g_net_reqs[i].ipr == ipr) {
      return &g_net_reqs[i];
    }
  }
  return nullptr;
}

static void FormatReqHeaders(const void* req, char* out, size_t cap) {
  if (!out || cap == 0U) return;
  out[0] = '\0';
  if (!req) return;
  const auto* cur = LoadAt<const uint8_t*>(req, 0x238ULL);
  const auto* end = LoadAt<const uint8_t*>(req, 0x240ULL);
  size_t pos = 0U;
  while (cur && end && cur < end && pos + 4U < cap) {
    const char* kp = nullptr;
    size_t kl      = 0U;
    const char* vp = nullptr;
    size_t vl      = 0U;
    ReadStdStr(cur, &kp, &kl);
    ReadStdStr(cur + 0x18ULL, &vp, &vl);
    if (kp && kl > 0U && pos + kl + vl + 4U < cap) {
      memcpy(out + pos, kp, kl);
      pos += kl;
      out[pos++] = ':';
      out[pos++] = ' ';
      if (vp && vl > 0U) {
        memcpy(out + pos, vp, vl);
        pos += vl;
      }
      out[pos++] = '\r';
      out[pos++] = '\n';
    }
    cur += 0x30ULL;
  }
  out[pos] = '\0';
}

static size_t ExtractReqBody(const void* req, uint8_t* out, size_t cap) {
  if (!req || !out || cap == 0U) return 0U;
  void* rb = LoadAt<void*>(req, 0x2c8ULL);
  if (!rb) return 0U;
  const auto* cur = LoadAt<const uint8_t*>(rb, 0x08ULL);
  const auto* end = LoadAt<const uint8_t*>(rb, 0x10ULL);
  size_t pos = 0U;
  while (cur && end && cur < end && pos < cap) {
    if (cur[0x30ULL] == 1U) {
      const auto* b0 = LoadAt<const uint8_t*>(cur, 0x00ULL);
      const auto* b1 = LoadAt<const uint8_t*>(cur, 0x08ULL);
      if (b0 && b1 && b1 > b0) {
        size_t n = static_cast<size_t>(b1 - b0);
        if (n > cap - pos) n = cap - pos;
        memcpy(out + pos, b0, n);
        pos += n;
      }
    }
    cur += 0x38ULL;
  }
  return pos;
}

static size_t FormatRespHeaders(const void* head, char* out, size_t cap, int32_t* out_status) {
  *out_status = 200;
  if (!out || cap == 0U) return 0U;
  out[0] = '\0';
  void* hdrs = head ? LoadAt<void*>(head, 0x18ULL) : nullptr;
  if (!hdrs) return 0U;
  *out_status = LoadAt<int32_t>(hdrs, 0x38ULL);
  const char* raw_p = nullptr;
  size_t raw_n      = 0U;
  ReadStdStr(static_cast<const uint8_t*>(hdrs) + 0x20ULL, &raw_p, &raw_n);
  size_t pos = 0U;
  for (size_t i = 0U; raw_p && i < raw_n && pos + 3U < cap; ++i) {
    if (raw_p[i] == '\0') {
      if (pos > 0U && out[pos - 1U] != '\n') {
        out[pos++] = '\r';
        out[pos++] = '\n';
      }
    } else {
      out[pos++] = raw_p[i];
    }
  }
  out[pos] = '\0';
  return pos;
}

static void FireResponseEvent(NetReqSlot* s) {
  if (!s || s->resp_fired) return;
  s->resp_fired = 1U;
  NetHookSlot* hook = FindHookSlot(s->wc);
  if (hook && hook->cb && s->resp_mmap) {
    const char* url_str  = reinterpret_cast<const char*>(s->resp_mmap + 0x0020ULL);
    const char* hdr_str  = reinterpret_cast<const char*>(s->resp_mmap + 0x0800ULL);
    const uint8_t* b_ptr = s->resp_mmap + 0x4000ULL;

    ZeminNetEvent ev;
    memset(&ev, 0, sizeof(ev));
    ev.phase         = ZEMIN_NET_PHASE_RESPONSE;
    ev.is_subframe   = s->is_subframe;
    ev.request_id    = s->req_id;
    ev.wc            = s->wc;
    ev.rfh           = s->rfh;
    ev.req_handle    = reinterpret_cast<void*>(static_cast<uintptr_t>(s->token));
    ev.method        = s->method;
    ev.url           = url_str;
    ev.status_code   = s->resp_status_code;
    ev.resp_headers  = hdr_str;
    ev.resp_body     = (s->resp_body_len > 0U) ? b_ptr : nullptr;
    ev.resp_body_len = s->resp_body_len;
    hook->cb(hook->user_ctx, &ev);
  }
  if (s->resp_mmap) {
    zemin_sys_madvise(s->resp_mmap, kRespMmapBytes, ZEMIN_MADV_DONTNEED);
    zemin_sys_munmap(s->resp_mmap, kRespMmapBytes);
    s->resp_mmap = nullptr;
  }
}

__attribute__((aligned(2))) static void PumpActiveTeesOnUI(void* /*arg*/);

static bool PumpTeeSlot(NetReqSlot* s) {
  if (!s || s->tee_src_cons == 0ULL) return true;
  for (int iter = 0; iter < 64; ++iter) {
    const void* chunk = nullptr;
    uint32_t avail    = 0U;
    uint32_t rc       = MojoBeginReadPipe(s->tee_src_cons, &chunk, &avail);
    if (rc == 0U && chunk && avail > 0U) {
      uint32_t to_write = avail;
      if (s->tee_dst_prod != 0ULL) {
        uint32_t wr = MojoWritePipe(s->tee_dst_prod, chunk, &to_write, 0U);
        if (wr == 9U) {
          MojoCloseHandle(s->tee_dst_prod);
          s->tee_dst_prod = 0ULL;
          to_write        = avail;
        } else if (wr != 0U) {
          MojoEndReadPipe(s->tee_src_cons, 0U);
          return false;
        }
      }
      if (s->resp_mmap && s->resp_body_len < kRespBodyCap && to_write > 0U) {
        size_t copy_n = to_write;
        if (copy_n > kRespBodyCap - s->resp_body_len) {
          copy_n = kRespBodyCap - s->resp_body_len;
        }
        memcpy(s->resp_mmap + 0x4000ULL + s->resp_body_len, chunk, copy_n);
        s->resp_body_len += copy_n;
      }
      MojoEndReadPipe(s->tee_src_cons, to_write);
      if (to_write < avail || iter == 63) return false;
      continue;
    }
    if (rc == 17U) return false;
    break;
  }
  MojoCloseHandle(s->tee_src_cons);
  s->tee_src_cons = 0ULL;
  MojoCloseHandle(s->tee_dst_prod);
  s->tee_dst_prod = 0ULL;
  FireResponseEvent(s);
  return true;
}

static void ScheduleTeePump() {
  if (g_tee_pump_sched != 0U) return;
  g_tee_pump_sched = 1U;
  if (!zemin_bridge_post_ui_delayed_task(&PumpActiveTeesOnUI, nullptr, 2U)) {
    g_tee_pump_sched = 0U;
  }
}

__attribute__((aligned(2))) static void PumpActiveTeesOnUI(void* /*arg*/) {
  g_tee_pump_sched = 0U;
  bool any_pending = false;
  for (size_t i = 0; i < kMaxNetReqs; ++i) {
    NetReqSlot& s = g_net_reqs[i];
    if (s.state != kReqEmpty && s.tee_src_cons != 0ULL) {
      if (!PumpTeeSlot(&s)) {
        any_pending = true;
      } else if (s.completed || s.ipr == nullptr) {
        ReleaseReqSlot(&s);
      }
    }
  }
  if (any_pending) {
    ScheduleTeePump();
  }
}

using CreateLoaderFn = void (*)(void*, void*, int32_t, uint32_t, const void*, void*, const void*);

static void InterceptCreateLoader(CreateLoaderFn orig_fn,
                                  void* target_factory,
                                  void* loader_rx,
                                  int32_t request_id,
                                  uint32_t options,
                                  const void* request,
                                  void* proxy_client,
                                  const void* traffic_annotation) {
  void* ipr = (g_ipr_build_top > 0U) ? g_ipr_build_stk[g_ipr_build_top - 1U] : nullptr;
  void* wc = nullptr;
  void* rfh = nullptr;
  uint32_t is_subframe = 0U;
  NetHookSlot* hook = ResolveHookForIpr(ipr, &wc, &rfh, &is_subframe);
  if (!hook || !hook->cb || !request) {
    orig_fn(target_factory, loader_rx, request_id, options, request, proxy_client,
            traffic_annotation);
    return;
  }

  NetReqSlot* s = AllocReqSlot();
  uint64_t tok  = s->token;
  s->wc          = wc;
  s->rfh         = rfh;
  s->ipr         = ipr;
  s->is_subframe = static_cast<uint8_t>(is_subframe);
  s->state       = kReqCallback;

  const char* m_ptr = nullptr;
  size_t m_len      = 0U;
  ReadStdStr(request, &m_ptr, &m_len);
  size_t mc = (m_len < sizeof(s->method) - 1U) ? m_len : (sizeof(s->method) - 1U);
  if (m_ptr && mc > 0U) memcpy(s->method, m_ptr, mc);
  s->method[mc] = '\0';

  void* scratch_raw = zemin_sys_mmap(nullptr, kRespMmapBytes,
                                     ZEMIN_PROT_READ | ZEMIN_PROT_WRITE,
                                     ZEMIN_MAP_PRIVATE | ZEMIN_MAP_ANONYMOUS, -1, 0);
  auto* scratch = (scratch_raw != ZEMIN_MAP_FAILED) ? static_cast<uint8_t*>(scratch_raw) : nullptr;

  const char* url_p = nullptr;
  size_t url_n      = 0U;
  ReadStdStr(static_cast<const uint8_t*>(request) + 0x18ULL, &url_p, &url_n);

  char url_fallback[512];
  char* url_buf = url_fallback;
  size_t url_cap = sizeof(url_fallback);
  char* hdr_buf = nullptr;
  uint8_t* body_buf = nullptr;
  size_t body_len = 0U;

  if (scratch) {
    url_buf  = reinterpret_cast<char*>(scratch + 0x0020ULL);
    url_cap  = 0x07e0ULL;
    hdr_buf  = reinterpret_cast<char*>(scratch + 0x0800ULL);
    body_buf = scratch + 0x4000ULL;
    FormatReqHeaders(request, hdr_buf, kRespHdrCap);
    body_len = ExtractReqBody(request, body_buf, kRespBodyCap);
  }
  size_t uc = (url_p && url_n < url_cap - 1U) ? url_n : (url_p ? url_cap - 1U : 0U);
  if (url_p && uc > 0U) memcpy(url_buf, url_p, uc);
  url_buf[uc] = '\0';

  void* handle = reinterpret_cast<void*>(static_cast<uintptr_t>(tok));
  ZeminNetEvent ev;
  memset(&ev, 0, sizeof(ev));
  ev.phase        = ZEMIN_NET_PHASE_REQUEST;
  ev.is_subframe  = is_subframe;
  ev.request_id   = s->req_id;
  ev.wc           = wc;
  ev.rfh          = rfh;
  ev.req_handle   = handle;
  ev.method       = s->method;
  ev.url          = url_buf;
  ev.req_headers  = hdr_buf ? hdr_buf : "";
  ev.req_body     = (body_buf && body_len > 0U) ? body_buf : nullptr;
  ev.req_body_len = body_len;

  int act = hook->cb(hook->user_ctx, &ev);
  if (scratch) {
    zemin_sys_madvise(scratch, kRespMmapBytes, ZEMIN_MADV_DONTNEED);
    zemin_sys_munmap(scratch, kRespMmapBytes);
  }

  NetReqSlot* cur = LookupReqByHandle(handle);
  if (!cur || cur->state == kReqFulfilled) {
    if (cur) ReleaseReqSlot(cur);
    auto* rx_p = static_cast<uint64_t*>(loader_rx);
    auto* pc_p = static_cast<PendingRemoteRaw*>(proxy_client);
    if (rx_p && *rx_p) { MojoCloseHandle(*rx_p); *rx_p = 0ULL; }
    if (pc_p && pc_p->pipe) { MojoCloseHandle(pc_p->pipe); pc_p->pipe = 0ULL; }
    return;
  }

  if (act == ZEMIN_NET_ACT_PAUSE && cur->state == kReqCallback &&
      loader_rx && proxy_client && traffic_annotation) {
    using PaNewFn = void* (*)(size_t);
    using CopyFn  = void (*)(void*, const void*);
    void* req_copy = zemin_va_fn<PaNewFn>(ZEMIN_VA_PA_NEW)(kResourceRequestBytes);
    if (req_copy) {
      memset(req_copy, 0, kResourceRequestBytes);
      zemin_va_fn<CopyFn>(kVaResourceRequestCopyCtor)(req_copy, request);
      auto* rx_p = static_cast<uint64_t*>(loader_rx);
      auto* pc_p = static_cast<PendingRemoteRaw*>(proxy_client);
      cur->saved_req_ptr        = req_copy;
      cur->saved_loader_rx_pipe = *rx_p;
      cur->saved_client_pipe    = pc_p->pipe;
      cur->saved_client_ver     = pc_p->version;
      cur->saved_mojo_req_id    = request_id;
      cur->saved_options        = options;
      cur->saved_traffic_tag    = *static_cast<const uint32_t*>(traffic_annotation);
      cur->state                = kReqPaused;
      *rx_p                     = 0ULL;
      pc_p->pipe                = 0ULL;
      return;
    }
  }

  cur->state = kReqInFlight;
  orig_fn(target_factory, loader_rx, request_id, options, request, proxy_client,
          traffic_annotation);
}

static void HandleIprOnComplete(void* ipr) {
  NetReqSlot* s = LookupReqByIpr(ipr);
  if (!s) return;
  s->completed = 1U;
  if (s->tee_src_cons != 0ULL) {
    if (!PumpTeeSlot(s)) {
      ScheduleTeePump();
      return;
    }
  } else if (!s->resp_fired && s->resp_mmap) {
    FireResponseEvent(s);
  }
  ReleaseReqSlot(s);
}

ZEMIN_DEFINE_PROLOGUE_STUB(SigninMaybeProxyRequest,
                           kVaMaybeProxyRequest,
                           0U,
                           void,
                           (void* rfh,
                            bool is_navigation,
                            const void* request_initiator,
                            const void* isolation_info,
                            void* factory_builder)) {
  if (!is_navigation && rfh && __atomic_load_n(&g_net_hook_count, __ATOMIC_ACQUIRE) > 0U) {
    using WcFromRfhFn = void* (*)(void*);
    void* wc = NormalizeOuterWc(zemin_va_fn<WcFromRfhFn>(kVaWcFromRfh)(rfh));
    if (FindHookSlot(wc) != nullptr) {
      using GaiaInstFn = const uint8_t* (*)(void);
      const uint8_t* gaia = zemin_va_fn<GaiaInstFn>(kVaGaiaUrlsGetInstance)();
      if (gaia) {
        zemin_orig_SigninMaybeProxyRequest(rfh, is_navigation, gaia + 0xf0ULL,
                                           isolation_info, factory_builder);
        return;
      }
    }
  }
  zemin_orig_SigninMaybeProxyRequest(rfh, is_navigation, request_initiator,
                                     isolation_info, factory_builder);
}

ZEMIN_DEFINE_PROLOGUE_STUB(SigninIprCtor,
                           kVaIprCtor,
                           0U,
                           void,
                           (void* self,
                            void* factory,
                            void* loader_rx,
                            int32_t request_id,
                            uint32_t options,
                            const void* request,
                            void* client,
                            const void* traffic_annotation)) {
  bool pushed = false;
  if (g_ipr_build_top < 8U) {
    g_ipr_build_stk[g_ipr_build_top++] = self;
    pushed = true;
  }
  zemin_orig_SigninIprCtor(self, factory, loader_rx, request_id, options,
                           request, client, traffic_annotation);
  if (pushed && g_ipr_build_top > 0U) {
    --g_ipr_build_top;
  }
}

ZEMIN_DEFINE_CALLSITE_STUB(SigninCreateLoaderA,
                           kVaIprCreateLoaderCallA,
                           void,
                           (void* tf, void* rx, int32_t id, uint32_t opt,
                            const void* req, void* cli, const void* tag)) {
  InterceptCreateLoader(zemin_orig_SigninCreateLoaderA, tf, rx, id, opt, req, cli, tag);
}

ZEMIN_DEFINE_CALLSITE_STUB(SigninCreateLoaderB,
                           kVaIprCreateLoaderCallB,
                           void,
                           (void* tf, void* rx, int32_t id, uint32_t opt,
                            const void* req, void* cli, const void* tag)) {
  InterceptCreateLoader(zemin_orig_SigninCreateLoaderB, tf, rx, id, opt, req, cli, tag);
}

ZEMIN_DEFINE_PROLOGUE_STUB(SigninIprOnReceiveResponse,
                           kVaIprOnReceiveResponse,
                           0U,
                           void,
                           (void* self,
                            void** head_ptr,
                            uint64_t* body_pipe,
                            void* cached_meta)) {
  NetReqSlot* s = LookupReqByIpr(self);
  if (!s || !head_ptr || !*head_ptr || !FindHookSlot(s->wc)) {
    zemin_orig_SigninIprOnReceiveResponse(self, head_ptr, body_pipe, cached_meta);
    return;
  }

  if (!s->resp_mmap) {
    void* m = zemin_sys_mmap(nullptr, kRespMmapBytes,
                             ZEMIN_PROT_READ | ZEMIN_PROT_WRITE,
                             ZEMIN_MAP_PRIVATE | ZEMIN_MAP_ANONYMOUS, -1, 0);
    if (m != ZEMIN_MAP_FAILED) {
      s->resp_mmap = static_cast<uint8_t*>(m);
    }
  }

  if (s->resp_mmap) {
    const char* url_p = nullptr;
    size_t url_n      = 0U;
    ReadStdStr(static_cast<const uint8_t*>(self) + 0x00a8ULL, &url_p, &url_n);
    if (!url_p || url_n == 0U) {
      ReadStdStr(static_cast<const uint8_t*>(self) + 0x0030ULL, &url_p, &url_n);
    }
    char* url_dst = reinterpret_cast<char*>(s->resp_mmap + 0x0020ULL);
    size_t uc     = (url_p && url_n < 0x07dfULL) ? url_n : (url_p ? 0x07dfULL : 0U);
    if (url_p && uc > 0U) memcpy(url_dst, url_p, uc);
    url_dst[uc] = '\0';

    s->resp_hdr_len = FormatRespHeaders(
        *head_ptr, reinterpret_cast<char*>(s->resp_mmap + 0x0800ULL),
        kRespHdrCap, &s->resp_status_code);
    s->resp_body_len = 0U;

    if (body_pipe && *body_pipe != 0ULL) {
      uint64_t new_prod = 0ULL;
      uint64_t new_cons = 0ULL;
      if (MojoCreatePipe(65536U, &new_prod, &new_cons) == 0U) {
        s->tee_src_cons = *body_pipe;
        s->tee_dst_prod = new_prod;
        *body_pipe      = new_cons;
      }
    }
  }

  zemin_orig_SigninIprOnReceiveResponse(self, head_ptr, body_pipe, cached_meta);

  NetReqSlot* post_s = LookupReqByIpr(self);
  if (post_s && post_s->tee_src_cons != 0ULL) {
    if (!PumpTeeSlot(post_s)) {
      ScheduleTeePump();
    }
  }
}

ZEMIN_DEFINE_PROLOGUE_STUB(SigninIprOnComplete,
                           kVaIprOnComplete,
                           0U,
                           void,
                           (void* self, const void* status)) {
  HandleIprOnComplete(self);
  zemin_orig_SigninIprOnComplete(self, status);
}

ZEMIN_DEFINE_PROLOGUE_STUB(SigninIprOnCompleteThunk,
                           kVaIprOnCompleteThunk,
                           0U,
                           void,
                           (void* self_client, const void* status)) {
  void* ipr = self_client ? (static_cast<uint8_t*>(self_client) - 0x08ULL) : nullptr;
  HandleIprOnComplete(ipr);
  zemin_orig_SigninIprOnCompleteThunk(self_client, status);
}

ZEMIN_DEFINE_PROLOGUE_STUB(SigninIprDtor,
                           kVaIprDtor,
                           0U,
                           void,
                           (void* self)) {
  NetReqSlot* s = LookupReqByIpr(self);
  if (s) {
    s->ipr = nullptr;
    if (s->tee_src_cons != 0ULL) {
      PumpTeeSlot(s);
    } else if (s->completed && !s->resp_fired && s->resp_mmap) {
      FireResponseEvent(s);
    }
    ReleaseReqSlot(s);
  }
  zemin_orig_SigninIprDtor(self);
}

static bool ResumePausedSlot(NetReqSlot* s) {
  if (!s) return false;
  if (s->state == kReqCallback) {
    s->state = kReqInFlight;
    return true;
  }
  if (s->state != kReqPaused || !s->ipr || !s->saved_req_ptr ||
      s->saved_loader_rx_pipe == 0ULL || s->saved_client_pipe == 0ULL) {
    return false;
  }
  void* factory = LoadAt<void*>(s->ipr, 0x0028ULL);
  if (!factory) return false;
  using EnsureFn = void (*)(void*);
  zemin_va_fn<EnsureFn>(kVaAssocRemoteEnsureProxy)(
      static_cast<uint8_t*>(factory) + 0x00e0ULL);
  void* tf_proxy = LoadAt<void*>(factory, 0x0108ULL);
  if (!tf_proxy) return false;
  uint64_t rx_pipe         = s->saved_loader_rx_pipe;
  PendingRemoteRaw cli_rem = {s->saved_client_pipe, s->saved_client_ver, 0U};
  int32_t mojo_req_id      = s->saved_mojo_req_id;
  uint32_t opts            = s->saved_options;
  uint32_t traffic_tag     = s->saved_traffic_tag;
  void* req_ptr            = s->saved_req_ptr;

  s->saved_loader_rx_pipe = 0ULL;
  s->saved_client_pipe    = 0ULL;
  s->saved_req_ptr        = nullptr;
  s->state                = kReqInFlight;

  zemin_va_fn<CreateLoaderFn>(kVaUrlLoaderFactoryCreateStart)(
      tf_proxy, &rx_pipe, mojo_req_id, opts, req_ptr, &cli_rem, &traffic_tag);

  if (rx_pipe != 0ULL) MojoCloseHandle(rx_pipe);
  if (cli_rem.pipe != 0ULL) MojoCloseHandle(cli_rem.pipe);

  using DtorFn  = void (*)(void*);
  using PaDelFn = void (*)(void*, size_t);
  zemin_va_fn<DtorFn>(kVaResourceRequestDtor)(req_ptr);
  zemin_va_fn<PaDelFn>(ZEMIN_VA_PA_DELETE_SIZED)(req_ptr, kResourceRequestBytes);
  return true;
}

static const char* StatusReason(int code) {
  switch (code) {
    case 200: return "OK";
    case 201: return "Created";
    case 204: return "No Content";
    case 301: return "Moved Permanently";
    case 302: return "Found";
    case 304: return "Not Modified";
    case 307: return "Temporary Redirect";
    case 400: return "Bad Request";
    case 401: return "Unauthorized";
    case 403: return "Forbidden";
    case 404: return "Not Found";
    case 429: return "Too Many Requests";
    case 500: return "Internal Server Error";
    case 502: return "Bad Gateway";
    case 503: return "Service Unavailable";
    default:  return "OK";
  }
}

static bool HasCiPrefix(const char* s, size_t n, const char* low_pfx, size_t pfx_len) {
  if (n < pfx_len) return false;
  for (size_t i = 0U; i < pfx_len; ++i) {
    char c = s[i];
    if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
    if (c != low_pfx[i]) return false;
  }
  return true;
}

static size_t BuildNulHeaders(int status_code, const char* raw_headers, char* out, size_t cap) {
  if (!out || cap < 64U) return 0U;
  int code   = (status_code >= 100 && status_code <= 999) ? status_code : 200;
  size_t pos = 0U;

  const char* p = raw_headers;
  while (p && (*p == '\r' || *p == '\n')) ++p;

  if (!p || !HasCiPrefix(p, zemin_strlen(p), "http/", 5U)) {
    const char* ver = "HTTP/1.1 ";
    memcpy(out + pos, ver, 9U);
    pos += 9U;
    out[pos++] = static_cast<char>('0' + ((code / 100) % 10));
    out[pos++] = static_cast<char>('0' + ((code / 10) % 10));
    out[pos++] = static_cast<char>('0' + (code % 10));
    out[pos++] = ' ';
    const char* rsn = StatusReason(code);
    size_t rlen     = zemin_strlen(rsn);
    memcpy(out + pos, rsn, rlen);
    pos += rlen;
    out[pos++] = '\0';
  }

  bool has_ct = false;
  while (p && *p != '\0') {
    const char* ls = p;
    while (*p != '\0' && *p != '\r' && *p != '\n') ++p;
    size_t llen = static_cast<size_t>(p - ls);
    if (llen > 0U) {
      if (HasCiPrefix(ls, llen, "content-type:", 13U)) has_ct = true;
      if (pos + llen + 2U < cap) {
        memcpy(out + pos, ls, llen);
        pos += llen;
        out[pos++] = '\0';
      }
    }
    while (*p == '\r' || *p == '\n') ++p;
  }

  if (!has_ct && code != 204 && code != 304) {
    static constexpr char kDefCt[] = "Content-Type: text/plain; charset=utf-8";
    if (pos + sizeof(kDefCt) + 1U < cap) {
      memcpy(out + pos, kDefCt, sizeof(kDefCt));
      pos += sizeof(kDefCt);
    }
  }
  out[pos++] = '\0';
  return pos;
}

static bool FulfillSlot(NetReqSlot* s,
                        int status_code,
                        const char* raw_headers,
                        const uint8_t* body,
                        size_t body_len) {
  if (!s || (s->state != kReqPaused && s->state != kReqCallback) ||
      !s->ipr || s->resp_fired != 0U) {
    return false;
  }

  using EnsureCliFn = void (*)(void*);
  zemin_va_fn<EnsureCliFn>(kVaRemoteEnsureProxy)(
      static_cast<uint8_t*>(s->ipr) + 0x0428ULL);
  void* cli_proxy = LoadAt<void*>(s->ipr, 0x0450ULL);
  if (!cli_proxy) return false;

  char hdr_raw[4096];
  size_t hdr_raw_len = BuildNulHeaders(status_code, raw_headers, hdr_raw, sizeof(hdr_raw));
  if (hdr_raw_len == 0U) return false;

  uint32_t want_cap = 64U;
  if (body && body_len > 64U) {
    want_cap = (body_len > 0x04000000ULL) ? 0x04000000U : static_cast<uint32_t>(body_len);
  }
  uint64_t prod_h = 0ULL;
  uint64_t cons_h = 0ULL;
  if (MojoCreatePipe(want_cap, &prod_h, &cons_h) != 0U) {
    if (MojoCreatePipe(65536U, &prod_h, &cons_h) != 0U) return false;
  }

  uint32_t wr_total = 0U;
  if (body && body_len > 0U) {
    uint32_t chunk = (body_len > 0xffffffffULL) ? 0xffffffffU : static_cast<uint32_t>(body_len);
    if (MojoWritePipe(prod_h, body, &chunk, 0U) == 0U) {
      wr_total = chunk;
    }
  }

  using PaNewFn   = void* (*)(size_t);
  using PaDelFn   = void (*)(void*, size_t);
  using HdrCtorFn = void (*)(void*, const char*, size_t);
  using HeadCtor  = void (*)(void*);
  using HeadDtor  = void (*)(void*);
  using MimeFn    = void (*)(void*, void*, void*);
  using NowFn     = int64_t (*)(void);

  void* hdrs = zemin_va_fn<PaNewFn>(ZEMIN_VA_PA_NEW)(kHttpRespHeadersBytes);
  zemin_va_fn<HdrCtorFn>(kVaHttpRespHeadersCtor)(hdrs, hdr_raw, hdr_raw_len);
  __atomic_fetch_add(static_cast<int32_t*>(hdrs), 1, __ATOMIC_RELAXED);

  void* head = zemin_va_fn<PaNewFn>(ZEMIN_VA_PA_NEW)(kUrlResponseHeadBytes);
  zemin_va_fn<HeadCtor>(kVaUrlResponseHeadCtor)(head);
  int64_t now_time  = zemin_va_fn<NowFn>(kVaTimeNow)();
  int64_t now_ticks = zemin_va_fn<NowFn>(kVaTimeTicksNow)();
  StoreAt<int64_t>(head, 0x000ULL, now_time);
  StoreAt<int64_t>(head, 0x008ULL, now_time);
  StoreAt<int64_t>(head, 0x080ULL, now_time);
  StoreAt<int64_t>(head, 0x088ULL, now_ticks);
  StoreAt<int64_t>(head, 0x118ULL, now_ticks);
  StoreAt<int64_t>(head, 0x3f8ULL, now_ticks);
  StoreAt<int64_t>(head, 0x400ULL, now_ticks);

  StoreAt<void*>(head, 0x018ULL, hdrs);
  zemin_va_fn<MimeFn>(kVaParseHeadersMimeCharset)(
      hdrs,
      static_cast<uint8_t*>(head) + 0x020ULL,
      static_cast<uint8_t*>(head) + 0x038ULL);
  StoreAt<int64_t>(head, 0x050ULL, static_cast<int64_t>(wr_total));
  StoreAt<int64_t>(head, 0x058ULL, static_cast<int64_t>(hdr_raw_len + wr_total));

  alignas(8) uint8_t opt_meta[0x40];
  memset(opt_meta, 0, sizeof(opt_meta));
  void* head_arg = head;

  using OnRecvRespFn = void (*)(void*, void**, uint64_t*, void*);
  zemin_va_fn<OnRecvRespFn>(kVaUrlLoaderClientOnRecvResp)(
      cli_proxy, &head_arg, &cons_h, opt_meta);

  if (cons_h != 0ULL) MojoCloseHandle(cons_h);
  if (head_arg) {
    zemin_va_fn<HeadDtor>(kVaUrlResponseHeadDtor)(head_arg);
    zemin_va_fn<PaDelFn>(ZEMIN_VA_PA_DELETE_SIZED)(head_arg, kUrlResponseHeadBytes);
  }

  if (wr_total > 0U) {
    using OnXferFn = void (*)(void*, int32_t);
    zemin_va_fn<OnXferFn>(kVaUrlLoaderClientOnXferSize)(
        cli_proxy, static_cast<int32_t>(wr_total));
  }

  MojoCloseHandle(prod_h);

  alignas(8) uint8_t status_buf[kCompletionStatusBytes];
  memset(status_buf, 0, sizeof(status_buf));
  using StatusCtorFn = void (*)(void*, int32_t);
  using StatusDtorFn = void (*)(void*);
  using OnCompFn     = void (*)(void*, const void*);
  zemin_va_fn<StatusCtorFn>(kVaCompletionStatusCtor)(status_buf, 0);
  StoreAt<int64_t>(status_buf, 0x018ULL, static_cast<int64_t>(hdr_raw_len + wr_total));
  StoreAt<int64_t>(status_buf, 0x020ULL, static_cast<int64_t>(wr_total));
  StoreAt<int64_t>(status_buf, 0x028ULL, static_cast<int64_t>(wr_total));
  zemin_va_fn<OnCompFn>(kVaUrlLoaderClientOnComplete)(cli_proxy, status_buf);
  zemin_va_fn<StatusDtorFn>(kVaCompletionStatusDtor)(status_buf);

  if (s->state == kReqCallback) {
    s->state = kReqFulfilled;
  } else {
    ReleaseReqSlot(s);
  }
  return true;
}

}  // namespace zemin_cap_loader_ns

extern "C" {

bool zemin_cap_net_register_ui(void* wc, ZeminNetCallback fn, void* user_ctx) {
  using namespace zemin_cap_loader_ns;
  if (!fn) return false;
  void* target_wc = NormalizeOuterWc(wc);
  if (!CheckValidWc(target_wc)) return false;

  NetHookSlot* existing = FindHookSlot(target_wc);
  if (existing) {
    existing->cb       = fn;
    existing->user_ctx = user_ctx;
    RefreshWcSubresourceLoaders(target_wc);
    return true;
  }

  for (size_t i = 0U; i < kMaxNetHooks; ++i) {
    if (!g_net_hooks[i].active) {
      g_net_hooks[i].wc       = target_wc;
      g_net_hooks[i].cb       = fn;
      g_net_hooks[i].user_ctx = user_ctx;
      g_net_hooks[i].active   = 1U;
      __atomic_add_fetch(&g_net_hook_count, 1U, __ATOMIC_RELEASE);
      RefreshWcSubresourceLoaders(target_wc);
      return true;
    }
  }
  return false;
}

void zemin_cap_net_unregister_ui(void* wc) {
  using namespace zemin_cap_loader_ns;
  if (!wc) return;
  void* norm_wc = NormalizeOuterWc(wc);
  void* key_wc  = norm_wc ? norm_wc : wc;
  bool valid_wc = CheckValidWc(key_wc);
  bool removed  = false;
  for (size_t i = 0U; i < kMaxNetHooks; ++i) {
    if (g_net_hooks[i].active &&
        (g_net_hooks[i].wc == key_wc || g_net_hooks[i].wc == wc)) {
      g_net_hooks[i].active   = 0U;
      g_net_hooks[i].wc       = nullptr;
      g_net_hooks[i].cb       = nullptr;
      g_net_hooks[i].user_ctx = nullptr;
      if (__atomic_load_n(&g_net_hook_count, __ATOMIC_RELAXED) > 0U) {
        __atomic_sub_fetch(&g_net_hook_count, 1U, __ATOMIC_RELEASE);
      }
      removed = true;
    }
  }

  for (size_t i = 0U; i < kMaxNetReqs; ++i) {
    NetReqSlot& s = g_net_reqs[i];
    if (s.state == kReqEmpty || (s.wc != key_wc && s.wc != wc)) continue;
    if (s.state == kReqPaused) {
      if (valid_wc) {
        ResumePausedSlot(&s);
      }
      ReleaseReqSlot(&s);
    } else if (s.state == kReqInFlight && valid_wc && s.tee_src_cons != 0ULL) {
      if (s.resp_mmap) {
        zemin_sys_madvise(s.resp_mmap, kRespMmapBytes, ZEMIN_MADV_DONTNEED);
        zemin_sys_munmap(s.resp_mmap, kRespMmapBytes);
        s.resp_mmap = nullptr;
      }
      s.resp_fired = 1U;
      s.wc         = nullptr;
    } else if (s.state == kReqCallback || s.state == kReqFulfilled) {
      s.wc = nullptr;
    } else {
      ReleaseReqSlot(&s);
    }
  }

  if (removed && valid_wc) {
    RefreshWcSubresourceLoaders(key_wc);
  }
}

bool zemin_cap_net_resume_ui(void* req_handle) {
  using namespace zemin_cap_loader_ns;
  return ResumePausedSlot(LookupReqByHandle(req_handle));
}

bool zemin_cap_net_fulfill_ui(void* req_handle, int status_code,
                              const char* raw_headers,
                              const uint8_t* body, size_t body_len) {
  using namespace zemin_cap_loader_ns;
  return FulfillSlot(LookupReqByHandle(req_handle), status_code, raw_headers, body, body_len);
}

}  // extern "C"
