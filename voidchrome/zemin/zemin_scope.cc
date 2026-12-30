#include "zemin_internal.h"

#ifdef ZEMIN_STANDALONE_TEST
extern "C" char** environ;
#endif

namespace {

// ============================================================================
// 1. Env-Only Diagnostic Trace Logger (VOID_ZEMIN_LOG)
//    Unset = 0 syscalls, 0 heap allocations, 1 atomic load fast-path.
// ============================================================================
static int32_t g_log_state = 0;  // 0=uninit, 1=initing, -1=disabled, 2=enabled
static char    g_log_path[512];

static const char* LookupLogEnvZeroSyscall() {
  uintptr_t base = zemin_pie_base();
  if (base != 0) {
    const char* direct = zemin_getenv("VOID_ZEMIN_LOG");
    if (direct && direct[0] != '\0') {
      return direct;
    }
  }
  char** envp = nullptr;
  if (base != 0) {
    char**** got_env = reinterpret_cast<char****>(base + ZEMIN_GOT_ENVIRON);
    if (got_env && *got_env && **got_env) {
      envp = **got_env;
    }
  }
#ifdef ZEMIN_STANDALONE_TEST
  if (!envp) {
    envp = environ;
  }
#endif
  if (!envp) return nullptr;

  static constexpr char kPrefix[] = "VOID_ZEMIN_LOG=";
  static constexpr size_t kPrefixLen = sizeof(kPrefix) - 1;
  for (size_t i = 0; envp[i] != nullptr; ++i) {
    const char* entry = envp[i];
    bool match = true;
    for (size_t j = 0; j < kPrefixLen; ++j) {
      if (entry[j] != kPrefix[j]) {
        match = false;
        break;
      }
    }
    if (match) {
      return (entry[kPrefixLen] != '\0') ? (entry + kPrefixLen) : nullptr;
    }
  }
  return nullptr;
}

static void EnsureLogInitialized() {
  int32_t st = __atomic_load_n(&g_log_state, __ATOMIC_ACQUIRE);
  if (st != 0) return;
  int32_t expected = 0;
  if (__atomic_compare_exchange_n(&g_log_state, &expected, 1, false,
                                  __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
    const char* path = LookupLogEnvZeroSyscall();
    if (path && path[0] != '\0') {
      zemin_copy_str(g_log_path, sizeof(g_log_path), path);
      __atomic_store_n(&g_log_state, 2, __ATOMIC_RELEASE);
    } else {
      __atomic_store_n(&g_log_state, -1, __ATOMIC_RELEASE);
    }
  } else {
    while (__atomic_load_n(&g_log_state, __ATOMIC_ACQUIRE) == 1) {
      __builtin_ia32_pause();
    }
  }
}

struct BufWriter {
  char*  buf;
  size_t cap;
  size_t len;

  void PutChar(char c) {
    if (len + 1 < cap) buf[len++] = c;
  }

  void PutStr(const char* s) {
    if (!s) s = "(null)";
    while (*s && len + 1 < cap) {
      buf[len++] = *s++;
    }
  }

  void PutUint(uint64_t val, unsigned base) {
    char tmp[24];
    size_t n = 0;
    static constexpr char kHex[] = "0123456789abcdef";
    if (val == 0) {
      PutChar('0');
      return;
    }
    while (val > 0 && n < sizeof(tmp)) {
      tmp[n++] = kHex[val % base];
      val /= base;
    }
    while (n > 0) {
      PutChar(tmp[--n]);
    }
  }

  void PutInt(int64_t val) {
    if (val < 0) {
      PutChar('-');
      uint64_t u = static_cast<uint64_t>(-(val + 1)) + 1ULL;
      PutUint(u, 10);
    } else {
      PutUint(static_cast<uint64_t>(val), 10);
    }
  }

  void FormatVa(const char* fmt, va_list ap) {
    if (!fmt) return;
    for (size_t i = 0; fmt[i] != '\0'; ++i) {
      if (fmt[i] != '%') {
        PutChar(fmt[i]);
        continue;
      }
      ++i;
      if (fmt[i] == '\0') break;
      if (fmt[i] == '%') {
        PutChar('%');
        continue;
      }
      int lcount = 0;
      bool is_size = false;
      while (fmt[i] == 'l' || fmt[i] == 'z') {
        if (fmt[i] == 'l') ++lcount;
        if (fmt[i] == 'z') is_size = true;
        ++i;
      }
      char spec = fmt[i];
      if (spec == '\0') break;
      switch (spec) {
        case 's':
          PutStr(va_arg(ap, const char*));
          break;
        case 'c':
          PutChar(static_cast<char>(va_arg(ap, int)));
          break;
        case 'p': {
          void* p = va_arg(ap, void*);
          PutStr("0x");
          PutUint(reinterpret_cast<uintptr_t>(p), 16);
          break;
        }
        case 'd':
        case 'i': {
          int64_t v = (lcount >= 2) ? va_arg(ap, long long)
                      : (lcount == 1 || is_size) ? va_arg(ap, long)
                                                 : va_arg(ap, int);
          PutInt(v);
          break;
        }
        case 'u': {
          uint64_t v = (lcount >= 2) ? va_arg(ap, unsigned long long)
                       : (lcount == 1 || is_size) ? va_arg(ap, unsigned long)
                                                  : va_arg(ap, unsigned int);
          PutUint(v, 10);
          break;
        }
        case 'x': {
          uint64_t v = (lcount >= 2) ? va_arg(ap, unsigned long long)
                       : (lcount == 1 || is_size) ? va_arg(ap, unsigned long)
                                                  : va_arg(ap, unsigned int);
          PutUint(v, 16);
          break;
        }
        default:
          PutChar('%');
          PutChar(spec);
          break;
      }
    }
  }
};

// ============================================================================
// 2. Static .bss Pools for ThreadPool Child Jobs & Async UI/Mojo Waiters
//    Zero dynamic malloc, zero stack-use-after-return on mid-flight cancel.
// ============================================================================
struct ZeminJobSlot {
  uint32_t     in_use;
  int32_t      job_id;
  ZeminExecCtx* ctx;
  ZeminJobFn   fn;
  void*        user_arg;
  uint32_t     done;
  uint32_t     futex_seq;
};

static uint32_t     g_job_pool_lock = 0;
static int32_t      g_next_job_id   = 1;
static ZeminJobSlot g_job_slots[32];

enum AsyncOpKind : uint8_t {
  ASYNC_OP_COLLECT_FRAMES    = 1,
  ASYNC_OP_EVAL_JS           = 2,
  ASYNC_OP_CAPTURE_RGBA      = 3,
  ASYNC_OP_MOUSE_EVENT       = 4,
  ASYNC_OP_KEY_EVENT         = 5,
  ASYNC_OP_CAPTURER_ACQUIRE  = 6,
  ASYNC_OP_CAPTURER_RELEASE  = 7,
  ASYNC_OP_NET_REGISTER      = 8,
  ASYNC_OP_NET_UNREGISTER    = 9,
  ASYNC_OP_NET_RESUME        = 10,
  ASYNC_OP_NET_FULFILL       = 11,
  ASYNC_OP_COOKIES_GET       = 12,
  ASYNC_OP_COOKIE_SET        = 13,
};

struct ZeminAsyncWaitSlot {
  uint32_t         in_use;
  uint32_t         lock;
  uint32_t         ref_count;   // 2 while in-flight (caller + UI/Mojo callback)
  uint32_t         abandoned;   // 1 if caller exited early on cancel/timeout
  uint32_t         done;
  uint32_t         futex_seq;
  int32_t          status;
  AsyncOpKind      op;

  ZeminExecCtx*    ctx;
  void*            rfh_or_handle;
  const char*      str_arg1;
  size_t           len_arg1;
  const char*      str_arg2;
  const uint8_t*   bytes_arg;
  size_t           bytes_len;
  int32_t          iarg1;
  int32_t          iarg2;
  int32_t          iarg3;
  int32_t          iarg4;
  float            farg1;
  float            farg2;
  float            farg3;
  float            farg4;
  ZeminNetCallback net_cb;
  void*            net_user_ctx;

  // Caller-provided destination pointers (ONLY touched under `lock` while `!abandoned`)
  void*            caller_out_ptr;
  size_t           caller_out_cap;
  size_t*          caller_out_len;
  ZeminRgbaCapture* caller_rgba_out;
};

static uint32_t           g_async_pool_lock = 0;
static ZeminAsyncWaitSlot g_async_slots[ZEMIN_MAX_ASYNC_SLOTS];

static ZeminAsyncWaitSlot* AllocAsyncSlot(ZeminExecCtx* ctx, AsyncOpKind op) {
  zemin_spin_lock(&g_async_pool_lock);
  ZeminAsyncWaitSlot* found = nullptr;
  for (size_t i = 0; i < ZEMIN_MAX_ASYNC_SLOTS; ++i) {
    if (__atomic_load_n(&g_async_slots[i].in_use, __ATOMIC_RELAXED) == 0) {
      found = &g_async_slots[i];
      uint8_t* raw = reinterpret_cast<uint8_t*>(found);
      for (size_t b = 0; b < sizeof(ZeminAsyncWaitSlot); ++b) raw[b] = 0;
      found->in_use    = 1;
      found->ref_count = 2;
      found->status    = -1;
      found->op        = op;
      found->ctx       = ctx;
      break;
    }
  }
  zemin_spin_unlock(&g_async_pool_lock);
  return found;
}

static void ReleaseAsyncSlotRef(ZeminAsyncWaitSlot* s) {
  if (__atomic_sub_fetch(&s->ref_count, 1U, __ATOMIC_ACQ_REL) == 0U) {
    __atomic_store_n(&s->in_use, 0U, __ATOMIC_RELEASE);
  }
}

static void CompleteAsyncSlotFromUI(ZeminAsyncWaitSlot* s, int32_t status) {
  zemin_spin_lock(&s->lock);
  s->status = status;
  __atomic_store_n(&s->done, 1U, __ATOMIC_RELEASE);
  uint32_t seq = __atomic_add_fetch(&s->futex_seq, 1U, __ATOMIC_ACQ_REL);
  (void)seq;
  zemin_spin_unlock(&s->lock);
  zemin_sys_futex(&s->futex_seq, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
  ReleaseAsyncSlotRef(s);
}

static void JsDoneOnUI(void* raw_ctx, int status, const char* out_utf8, size_t out_len) {
  ZeminAsyncWaitSlot* s = static_cast<ZeminAsyncWaitSlot*>(raw_ctx);
  zemin_spin_lock(&s->lock);
  if (!s->abandoned) {
    if (status == 0 && out_utf8) {
      if (s->caller_out_cap == 0 && s->caller_out_ptr != nullptr) {
        // Dynamic mmap output requested via zemin_exec_eval_js_mmap
        void* mem = zemin_scope_alloc_mmap(s->ctx, out_len + 1);
        if (mem) {
          char* dst = static_cast<char*>(mem);
          for (size_t i = 0; i < out_len; ++i) dst[i] = out_utf8[i];
          dst[out_len] = '\0';
          *static_cast<char**>(s->caller_out_ptr) = dst;
          if (s->caller_out_len) *s->caller_out_len = out_len;
        } else {
          status = -2;
        }
      } else if (s->caller_out_ptr && s->caller_out_cap > 0) {
        char* dst = static_cast<char*>(s->caller_out_ptr);
        size_t n = (out_len + 1 < s->caller_out_cap) ? out_len : (s->caller_out_cap - 1);
        for (size_t i = 0; i < n; ++i) dst[i] = out_utf8[i];
        dst[n] = '\0';
        if (s->caller_out_len) *s->caller_out_len = n;
      } else if (s->caller_out_len) {
        *s->caller_out_len = out_len;
      }
    }
    s->status = status;
  }
  __atomic_store_n(&s->done, 1U, __ATOMIC_RELEASE);
  __atomic_add_fetch(&s->futex_seq, 1U, __ATOMIC_ACQ_REL);
  zemin_spin_unlock(&s->lock);
  zemin_sys_futex(&s->futex_seq, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
  ReleaseAsyncSlotRef(s);
}

static void CaptureRgbaDoneOnUI(void* raw_ctx,
                                int status,
                                const uint8_t* rgba,
                                int w,
                                int h,
                                float dpr) {
  ZeminAsyncWaitSlot* s = static_cast<ZeminAsyncWaitSlot*>(raw_ctx);
  zemin_spin_lock(&s->lock);
  if (!s->abandoned && s->caller_rgba_out) {
    if (status == 0 && rgba && w > 0 && h > 0) {
      size_t byte_len = static_cast<size_t>(w) * static_cast<size_t>(h) * 4ULL;
      size_t aligned  = (byte_len + 4095ULL) & ~4095ULL;
      void* mem = zemin_scope_alloc_mmap(s->ctx, aligned);
      if (mem) {
        uint8_t* dst = static_cast<uint8_t*>(mem);
        for (size_t i = 0; i < byte_len; ++i) dst[i] = rgba[i];
        s->caller_rgba_out->rgba_mmap  = dst;
        s->caller_rgba_out->mmap_bytes = aligned;
        s->caller_rgba_out->width      = w;
        s->caller_rgba_out->height     = h;
        s->caller_rgba_out->dpr        = dpr;
      } else {
        status = -2;
      }
    }
    s->status = status;
  }
  __atomic_store_n(&s->done, 1U, __ATOMIC_RELEASE);
  __atomic_add_fetch(&s->futex_seq, 1U, __ATOMIC_ACQ_REL);
  zemin_spin_unlock(&s->lock);
  zemin_sys_futex(&s->futex_seq, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
  ReleaseAsyncSlotRef(s);
}

static void CookiesGetDoneOnUI(void* raw_ctx, int status, const char* out, size_t len) {
  JsDoneOnUI(raw_ctx, status, out, len);
}

static void CookieSetDoneOnUI(void* raw_ctx, int status) {
  CompleteAsyncSlotFromUI(static_cast<ZeminAsyncWaitSlot*>(raw_ctx), status);
}

static void DispatchAsyncSlotOnUI(void* raw_arg) {
  ZeminAsyncWaitSlot* s = static_cast<ZeminAsyncWaitSlot*>(raw_arg);
  ZeminExecCtx* ctx = s->ctx;

  // Verify execution is still live and attached to a valid WebContents on UI thread
  zemin_spin_lock(&ctx->state_lock);
  void* wc = (!ctx->detached && !zemin_is_cancelled(ctx)) ? ctx->web_contents : nullptr;
  zemin_spin_unlock(&ctx->state_lock);

  if (!wc) {
    CompleteAsyncSlotFromUI(s, -4 /* cancelled/detached */);
    return;
  }

  switch (s->op) {
    case ASYNC_OP_COLLECT_FRAMES: {
      int32_t rc = -1;
      zemin_spin_lock(&s->lock);
      if (!s->abandoned && s->caller_out_ptr) {
        size_t n = zemin_bridge_collect_frames(
            wc, static_cast<ZeminFrameDesc*>(s->caller_out_ptr), s->caller_out_cap);
        rc = static_cast<int32_t>(n);
      }
      zemin_spin_unlock(&s->lock);
      CompleteAsyncSlotFromUI(s, rc);
      return;
    }
    case ASYNC_OP_EVAL_JS: {
      void* rfh = s->rfh_or_handle;
      if (!rfh) {
        rfh = zemin_bridge_primary_main_rfh(wc);
      }
      if (!rfh || !zemin_cap_eval_js_ui(wc, rfh, s->str_arg1, s->len_arg1, &JsDoneOnUI, s)) {
        CompleteAsyncSlotFromUI(s, -1);
      }
      return;
    }
    case ASYNC_OP_CAPTURE_RGBA: {
      if (!zemin_cap_capture_rgba_ui(wc, s->iarg1, s->iarg2, s->iarg3, s->iarg4,
                                     &CaptureRgbaDoneOnUI, s)) {
        CompleteAsyncSlotFromUI(s, -1);
      }
      return;
    }
    case ASYNC_OP_MOUSE_EVENT: {
      bool ok = zemin_cap_mouse_event_ui(wc, s->iarg1, s->farg1, s->farg2,
                                         s->iarg2, s->farg3, s->farg4);
      CompleteAsyncSlotFromUI(s, ok ? 0 : -1);
      return;
    }
    case ASYNC_OP_KEY_EVENT: {
      bool ok = zemin_cap_key_event_ui(wc, s->iarg1, s->iarg2, s->str_arg1);
      CompleteAsyncSlotFromUI(s, ok ? 0 : -1);
      return;
    }
    case ASYNC_OP_CAPTURER_ACQUIRE: {
      bool ok = zemin_cap_capturer_acquire_ui(wc);
      CompleteAsyncSlotFromUI(s, ok ? 0 : -1);
      return;
    }
    case ASYNC_OP_CAPTURER_RELEASE: {
      zemin_cap_capturer_release_ui(wc);
      CompleteAsyncSlotFromUI(s, 0);
      return;
    }
    case ASYNC_OP_NET_REGISTER: {
      bool ok = zemin_cap_net_register_ui(wc, s->net_cb, s->net_user_ctx);
      CompleteAsyncSlotFromUI(s, ok ? 0 : -1);
      return;
    }
    case ASYNC_OP_NET_UNREGISTER: {
      zemin_cap_net_unregister_ui(wc);
      CompleteAsyncSlotFromUI(s, 0);
      return;
    }
    case ASYNC_OP_NET_RESUME: {
      bool ok = zemin_cap_net_resume_ui(s->rfh_or_handle);
      CompleteAsyncSlotFromUI(s, ok ? 0 : -1);
      return;
    }
    case ASYNC_OP_NET_FULFILL: {
      bool ok = zemin_cap_net_fulfill_ui(s->rfh_or_handle, s->iarg1, s->str_arg1,
                                         s->bytes_arg, s->bytes_len);
      CompleteAsyncSlotFromUI(s, ok ? 0 : -1);
      return;
    }
    case ASYNC_OP_COOKIES_GET: {
      if (!zemin_cap_cookies_get_ui(wc, s->str_arg1, &CookiesGetDoneOnUI, s)) {
        CompleteAsyncSlotFromUI(s, -1);
      }
      return;
    }
    case ASYNC_OP_COOKIE_SET: {
      if (!zemin_cap_cookie_set_ui(wc, s->str_arg1, s->str_arg2, &CookieSetDoneOnUI, s)) {
        CompleteAsyncSlotFromUI(s, -1);
      }
      return;
    }
  }
  CompleteAsyncSlotFromUI(s, -1);
}

static int SubmitAndWaitAsyncSlot(ZeminExecCtx* ctx, ZeminAsyncWaitSlot* s) {
  if (zemin_is_cancelled(ctx)) {
    // Drop both caller and callback refs since callback was never posted
    s->in_use = 0;
    return -4;
  }

  __atomic_store_n(&ctx->active_wait_futex, &s->futex_seq, __ATOMIC_RELEASE);
  if (!zemin_bridge_post_ui_task(&DispatchAsyncSlotOnUI, s)) {
    __atomic_store_n(&ctx->active_wait_futex, nullptr, __ATOMIC_RELEASE);
    s->in_use = 0;
    return -1;
  }

  while (__atomic_load_n(&s->done, __ATOMIC_ACQUIRE) == 0U) {
    if (zemin_is_cancelled(ctx)) {
      break;
    }
    uint32_t cur = __atomic_load_n(&s->futex_seq, __ATOMIC_ACQUIRE);
    if (__atomic_load_n(&s->done, __ATOMIC_ACQUIRE) != 0U) break;

    struct zemin_timespec rel = {0, 25000000L};  // 25ms max slice, woken in <10us by futex
    if (ctx->deadline_ns != 0) {
      uint64_t now = zemin_now_ns();
      if (now >= ctx->deadline_ns) {
        __atomic_store_n(&ctx->timed_out, 1U, __ATOMIC_RELEASE);
        __atomic_store_n(&ctx->cancel_requested, 1U, __ATOMIC_RELEASE);
        break;
      }
      uint64_t rem = ctx->deadline_ns - now;
      if (rem < 25000000ULL) {
        rel.tv_sec  = 0;
        rel.tv_nsec = static_cast<int64_t>(rem);
      }
    }
    zemin_sys_futex(&s->futex_seq, ZEMIN_FUTEX_WAIT_PRIVATE, cur, &rel);
  }

  __atomic_store_n(&ctx->active_wait_futex, nullptr, __ATOMIC_RELEASE);

  int32_t rc = -4;
  zemin_spin_lock(&s->lock);
  if (__atomic_load_n(&s->done, __ATOMIC_RELAXED) != 0U) {
    rc = s->status;
  } else {
    // Cancelled before UI/Mojo callback finished: sever all stack pointers safely!
    s->abandoned       = 1U;
    s->caller_out_ptr  = nullptr;
    s->caller_out_cap  = 0;
    s->caller_out_len  = nullptr;
    s->caller_rgba_out = nullptr;
    rc                 = -4;
  }
  zemin_spin_unlock(&s->lock);

  ReleaseAsyncSlotRef(s);
  return rc;
}

static bool TrackScopeEntryLocked(ZeminResourceScope* sc,
                                  ZeminResKind kind,
                                  void* ptr,
                                  size_t mapped_len,
                                  size_t user_offset,
                                  int32_t fd_or_id) {
  if (!sc->is_open) return false;
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    if (!sc->entries[i].active) {
      sc->entries[i].kind        = static_cast<uint8_t>(kind);
      sc->entries[i].active      = 1U;
      sc->entries[i].flags       = 0U;
      sc->entries[i].fd_or_id    = fd_or_id;
      sc->entries[i].ptr         = ptr;
      sc->entries[i].mapped_len  = mapped_len;
      sc->entries[i].user_offset = user_offset;

      sc->open_count += 1U;
      sc->total_alloc_count += 1U;
      if (sc->open_count > sc->peak_open_count) {
        sc->peak_open_count = sc->open_count;
      }
      if (mapped_len > 0) {
        sc->open_mmap_bytes += mapped_len;
        if (sc->open_mmap_bytes > sc->peak_mmap_bytes) {
          sc->peak_mmap_bytes = sc->open_mmap_bytes;
        }
      }
      return true;
    }
  }
  return false;
}

static void JobRunnerThunk(void* raw_arg) {
  ZeminJobSlot* js = static_cast<ZeminJobSlot*>(raw_arg);
  ZeminExecCtx* ctx = js->ctx;
  if (!zemin_is_cancelled(ctx) && js->fn) {
    js->fn(ctx, js->user_arg);
  }
  __atomic_store_n(&js->done, 1U, __ATOMIC_RELEASE);
  __atomic_add_fetch(&js->futex_seq, 1U, __ATOMIC_ACQ_REL);
  zemin_sys_futex(&js->futex_seq, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
  __atomic_sub_fetch(&ctx->active_workers, 1U, __ATOMIC_ACQ_REL);
  zemin_sys_futex(&ctx->active_workers, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
}

}  // namespace

extern "C" {

// ============================================================================
// Diagnostic Trace Implementation
// ============================================================================
bool zemin_trace_enabled(void) {
  int32_t st = __atomic_load_n(&g_log_state, __ATOMIC_ACQUIRE);
  if (__builtin_expect(st < 0, 1)) return false;
  if (st == 2) return true;
  EnsureLogInitialized();
  return __atomic_load_n(&g_log_state, __ATOMIC_ACQUIRE) == 2;
}

const char* zemin_state_name(uint8_t st) {
  switch (st) {
    case ZEMIN_STATE_BOS:              return "BOS";
    case ZEMIN_STATE_CALISIYOR_1:      return "CALISIYOR_1";
    case ZEMIN_STATE_BEKLE_SAKINLESME: return "BEKLE_SAKINLESME";
    case ZEMIN_STATE_CALISIYOR_2:      return "CALISIYOR_2";
    case ZEMIN_STATE_KILITLI:          return "KILITLI";
    case ZEMIN_STATE_TAMAM:            return "TAMAM";
    default:                           return "UNKNOWN";
  }
}

const char* zemin_res_kind_name(uint8_t kind) {
  switch (kind) {
    case ZEMIN_RES_ANON_MMAP:      return "ANON_MMAP";
    case ZEMIN_RES_FILE_MMAP:      return "FILE_MMAP";
    case ZEMIN_RES_PAYLOAD_MMAP:   return "PAYLOAD_MMAP";
    case ZEMIN_RES_FD:             return "FD";
    case ZEMIN_RES_THREAD_JOB:     return "THREAD_JOB";
    case ZEMIN_RES_CAPTURER_LEASE: return "CAPTURER_LEASE";
    case ZEMIN_RES_NET_INTERCEPT:  return "NET_INTERCEPT";
    default:                       return "NONE";
  }
}

void zemin_tracef(const char* fmt, ...) {
  if (__builtin_expect(!zemin_trace_enabled(), 1)) return;

  char line[1536];
  BufWriter w{line, sizeof(line), 0};
  uint64_t ms = zemin_monotonic_ns() / 1000000ULL;
  w.PutStr("[zemin] ts_ms=");
  w.PutUint(ms, 10);
  w.PutStr(" pid=");
  w.PutInt(zemin_sys_getpid());
  w.PutStr(" tid=");
  w.PutInt(zemin_sys_gettid());
  w.PutChar(' ');

  va_list ap;
  va_start(ap, fmt);
  w.FormatVa(fmt, ap);
  va_end(ap);

  if (w.len == 0 || line[w.len - 1] != '\n') {
    w.PutChar('\n');
  }

  int fd = zemin_sys_openat(ZEMIN_AT_FDCWD, g_log_path,
                            ZEMIN_O_WRONLY | ZEMIN_O_CREAT | ZEMIN_O_APPEND | ZEMIN_O_CLOEXEC,
                            0600);
  if (fd >= 0) {
    zemin_sys_write(fd, line, w.len);
    zemin_sys_close(fd);
  }
}

// ============================================================================
// Cancellation & Time Queries
// ============================================================================
uint64_t zemin_now_ns(void) {
  return zemin_monotonic_ns();
}

bool zemin_is_cancelled(const ZeminExecCtx* ctx) {
  if (!ctx) return true;
  if (__atomic_load_n(&ctx->cancel_requested, __ATOMIC_ACQUIRE) != 0U) {
    return true;
  }
  if (ctx->deadline_ns != 0 && zemin_now_ns() >= ctx->deadline_ns) {
    ZeminExecCtx* mctx = const_cast<ZeminExecCtx*>(ctx);
    __atomic_store_n(&mctx->timed_out, 1U, __ATOMIC_RELEASE);
    __atomic_store_n(&mctx->cancel_requested, 1U, __ATOMIC_RELEASE);
    zemin_async_wake_waiter(mctx);
    return true;
  }
  return false;
}

void zemin_async_wake_waiter(ZeminExecCtx* ctx) {
  if (!ctx) return;
  __atomic_add_fetch(&ctx->futex_word, 1U, __ATOMIC_ACQ_REL);
  zemin_sys_futex(&ctx->futex_word, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
  uint32_t* wf = __atomic_load_n(&ctx->active_wait_futex, __ATOMIC_ACQUIRE);
  if (wf) {
    __atomic_add_fetch(wf, 1U, __ATOMIC_ACQ_REL);
    zemin_sys_futex(wf, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);
  }
}

bool zemin_wait_cancel_or_timeout_ms(ZeminExecCtx* ctx, uint32_t wait_ms) {
  if (zemin_is_cancelled(ctx)) return true;
  uint64_t target_ns = zemin_now_ns() + static_cast<uint64_t>(wait_ms) * 1000000ULL;
  if (ctx->deadline_ns != 0 && ctx->deadline_ns < target_ns) {
    target_ns = ctx->deadline_ns;
  }
  while (!zemin_is_cancelled(ctx)) {
    uint64_t now = zemin_now_ns();
    if (now >= target_ns) {
      return zemin_is_cancelled(ctx);
    }
    uint64_t rem = target_ns - now;
    struct zemin_timespec ts;
    ts.tv_sec  = static_cast<int64_t>(rem / 1000000000ULL);
    ts.tv_nsec = static_cast<int64_t>(rem % 1000000000ULL);
    uint32_t observed = __atomic_load_n(&ctx->futex_word, __ATOMIC_ACQUIRE);
    if (zemin_is_cancelled(ctx)) return true;
    zemin_sys_futex(&ctx->futex_word, ZEMIN_FUTEX_WAIT_PRIVATE, observed, &ts);
  }
  return true;
}

// ============================================================================
// ResourceScope Implementation
// ============================================================================
void zemin_scope_init(ZeminResourceScope* scope) {
  uint8_t* raw = reinterpret_cast<uint8_t*>(scope);
  for (size_t i = 0; i < sizeof(ZeminResourceScope); ++i) raw[i] = 0;
  scope->is_open = 1U;
}

uint32_t zemin_scope_open_count(ZeminExecCtx* ctx) {
  if (!ctx) return 0;
  zemin_spin_lock(&ctx->scope.spinlock);
  uint32_t n = ctx->scope.open_count;
  zemin_spin_unlock(&ctx->scope.spinlock);
  return n;
}

uint64_t zemin_scope_open_bytes(ZeminExecCtx* ctx) {
  if (!ctx) return 0;
  zemin_spin_lock(&ctx->scope.spinlock);
  uint64_t b = ctx->scope.open_mmap_bytes;
  zemin_spin_unlock(&ctx->scope.spinlock);
  return b;
}

bool zemin_scope_has_net_hook_locked_check(ZeminExecCtx* ctx) {
  if (!ctx) return false;
  zemin_spin_lock(&ctx->scope.spinlock);
  bool found = false;
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    if (ctx->scope.entries[i].active &&
        ctx->scope.entries[i].kind == ZEMIN_RES_NET_INTERCEPT) {
      found = true;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);
  return found;
}

void zemin_scope_advise_dontneed(void* addr, size_t len) {
  if (!addr || len == 0) return;
  uintptr_t start = reinterpret_cast<uintptr_t>(addr) & ~4095ULL;
  uintptr_t end   = (reinterpret_cast<uintptr_t>(addr) + len + 4095ULL) & ~4095ULL;
  if (end > start) {
    zemin_sys_madvise(reinterpret_cast<void*>(start), end - start, ZEMIN_MADV_DONTNEED);
  }
}

void* zemin_scope_alloc_mmap(ZeminExecCtx* ctx, size_t size_bytes) {
  if (!ctx || zemin_is_cancelled(ctx)) return nullptr;
  size_t aligned = (size_bytes == 0) ? 4096ULL : ((size_bytes + 4095ULL) & ~4095ULL);

  void* mem = zemin_sys_mmap(nullptr, aligned,
                             ZEMIN_PROT_READ | ZEMIN_PROT_WRITE,
                             ZEMIN_MAP_PRIVATE | ZEMIN_MAP_ANONYMOUS, -1, 0);
  if (mem == ZEMIN_MAP_FAILED || !mem) return nullptr;

  zemin_spin_lock(&ctx->scope.spinlock);
  bool tracked = TrackScopeEntryLocked(&ctx->scope, ZEMIN_RES_ANON_MMAP, mem, aligned, 0, -1);
  uint32_t open_c = ctx->scope.open_count;
  uint64_t open_b = ctx->scope.open_mmap_bytes;
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!tracked) {
    zemin_sys_munmap(mem, aligned);
    return nullptr;
  }

  zemin_tracef("event=SCOPE_ALLOC wc=%p nav=%lld kind=ANON_MMAP addr=%p bytes=%zu open_count=%u open_bytes=%llu",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id),
               mem, aligned, open_c, static_cast<unsigned long long>(open_b));
  return mem;
}

bool zemin_scope_free_mmap(ZeminExecCtx* ctx, const void* ptr) {
  if (!ctx || !ptr) return false;
  void*  base = nullptr;
  size_t len  = 0;
  uint8_t kind = ZEMIN_RES_NONE;
  uint32_t open_c = 0;
  uint64_t open_b = 0;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (!e.active) continue;
    if (e.kind != ZEMIN_RES_ANON_MMAP &&
        e.kind != ZEMIN_RES_FILE_MMAP &&
        e.kind != ZEMIN_RES_PAYLOAD_MMAP) {
      continue;
    }
    const uint8_t* user_ptr = static_cast<const uint8_t*>(e.ptr) + e.user_offset;
    if (e.ptr == ptr || user_ptr == ptr) {
      base     = e.ptr;
      len      = e.mapped_len;
      kind     = e.kind;
      e.active = 0U;
      e.ptr    = nullptr;
      ctx->scope.open_count -= 1U;
      if (ctx->scope.open_mmap_bytes >= len) ctx->scope.open_mmap_bytes -= len;
      open_c = ctx->scope.open_count;
      open_b = ctx->scope.open_mmap_bytes;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!base) return false;

  zemin_sys_madvise(base, len, ZEMIN_MADV_DONTNEED);
  zemin_sys_munmap(base, len);
  zemin_tracef("event=SCOPE_FREE wc=%p nav=%lld kind=%s addr=%p bytes=%zu open_count=%u open_bytes=%llu",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id),
               zemin_res_kind_name(kind), base, len, open_c,
               static_cast<unsigned long long>(open_b));
  return true;
}

int zemin_scope_open_fd(ZeminExecCtx* ctx, const char* path, int flags, int mode) {
  if (!ctx || !path || zemin_is_cancelled(ctx)) return -1;
  int fd = zemin_sys_openat(ZEMIN_AT_FDCWD, path, flags | ZEMIN_O_CLOEXEC, mode);
  if (fd < 0) return -1;

  zemin_spin_lock(&ctx->scope.spinlock);
  bool tracked = TrackScopeEntryLocked(&ctx->scope, ZEMIN_RES_FD, nullptr, 0, 0, fd);
  uint32_t open_c = ctx->scope.open_count;
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!tracked) {
    zemin_sys_close(fd);
    return -1;
  }
  zemin_tracef("event=SCOPE_ALLOC wc=%p nav=%lld kind=FD fd=%d open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), fd, open_c);
  return fd;
}

bool zemin_scope_close_fd(ZeminExecCtx* ctx, int fd) {
  if (!ctx || fd < 0) return false;
  bool found = false;
  uint32_t open_c = 0;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (e.active && e.kind == ZEMIN_RES_FD && e.fd_or_id == fd) {
      e.active   = 0U;
      e.fd_or_id = -1;
      ctx->scope.open_count -= 1U;
      open_c = ctx->scope.open_count;
      found  = true;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!found) return false;
  zemin_sys_close(fd);
  zemin_tracef("event=SCOPE_FREE wc=%p nav=%lld kind=FD fd=%d open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), fd, open_c);
  return true;
}

static const void* MapFileInternal(ZeminExecCtx* ctx,
                                   const char* path,
                                   size_t file_offset,
                                   size_t length,
                                   ZeminResKind kind,
                                   size_t* out_mapped_len) {
  if (!ctx || !path || zemin_is_cancelled(ctx)) return nullptr;
  int fd = zemin_sys_openat(ZEMIN_AT_FDCWD, path, ZEMIN_O_RDONLY | ZEMIN_O_CLOEXEC, 0);
  if (fd < 0) return nullptr;

  if (length == 0) {
    // x86-64 Linux struct stat: sizeof=144, offsetof(st_size)=48
    alignas(8) uint8_t st_buf[144];
    for (size_t i = 0; i < sizeof(st_buf); ++i) st_buf[i] = 0;
    long sr = zemin_syscall2(5 /* SYS_fstat */, fd, reinterpret_cast<long>(st_buf));
    if (sr < 0) {
      zemin_sys_close(fd);
      return nullptr;
    }
    int64_t fsz = *reinterpret_cast<const int64_t*>(st_buf + 48);
    if (fsz <= static_cast<int64_t>(file_offset)) {
      zemin_sys_close(fd);
      return nullptr;
    }
    length = static_cast<size_t>(fsz) - file_offset;
  }

  size_t page_off = file_offset & ~4095ULL;
  size_t delta    = file_offset - page_off;
  size_t map_len  = (length + delta + 4095ULL) & ~4095ULL;

  void* base = zemin_sys_mmap(nullptr, map_len, ZEMIN_PROT_READ, ZEMIN_MAP_PRIVATE,
                              fd, static_cast<int64_t>(page_off));
  zemin_sys_close(fd);
  if (base == ZEMIN_MAP_FAILED || !base) return nullptr;

  zemin_spin_lock(&ctx->scope.spinlock);
  bool tracked = TrackScopeEntryLocked(&ctx->scope, kind, base, map_len, delta, -1);
  uint32_t open_c = ctx->scope.open_count;
  uint64_t open_b = ctx->scope.open_mmap_bytes;
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!tracked) {
    zemin_sys_munmap(base, map_len);
    return nullptr;
  }

  if (out_mapped_len) *out_mapped_len = length;
  zemin_tracef("event=SCOPE_ALLOC wc=%p nav=%lld kind=%s addr=%p bytes=%zu open_count=%u open_bytes=%llu",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id),
               zemin_res_kind_name(kind), base, map_len, open_c,
               static_cast<unsigned long long>(open_b));
  return static_cast<const uint8_t*>(base) + delta;
}

const void* zemin_scope_map_file_ro(ZeminExecCtx* ctx,
                                    const char* path,
                                    size_t file_offset,
                                    size_t length,
                                    size_t* out_mapped_len) {
  return MapFileInternal(ctx, path, file_offset, length, ZEMIN_RES_FILE_MMAP, out_mapped_len);
}

const void* zemin_scope_map_embedded_payload(ZeminExecCtx* ctx,
                                             size_t elf_file_offset,
                                             size_t length,
                                             size_t* out_mapped_len) {
  if (elf_file_offset == 0 && length == 0 && zemin_pie_base() != 0) {
    elf_file_offset = static_cast<size_t>(zemin_payload_file_offset());
    length          = static_cast<size_t>(zemin_payload_byte_size());
  }
  if (length == 0) return nullptr;
  const void* p = MapFileInternal(ctx, "/proc/self/exe", elf_file_offset, length,
                                  ZEMIN_RES_PAYLOAD_MMAP, out_mapped_len);
  if (!p) {
    p = MapFileInternal(ctx, "/opt/google/chrome/chrome", elf_file_offset, length,
                        ZEMIN_RES_PAYLOAD_MMAP, out_mapped_len);
  }
  return p;
}

bool zemin_scope_acquire_capturer(ZeminExecCtx* ctx) {
  if (!ctx || zemin_is_cancelled(ctx)) return false;

  // Check if already acquired in this scope
  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    if (ctx->scope.entries[i].active &&
        ctx->scope.entries[i].kind == ZEMIN_RES_CAPTURER_LEASE) {
      zemin_spin_unlock(&ctx->scope.spinlock);
      return true;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_CAPTURER_ACQUIRE);
  if (!s) return false;
  if (SubmitAndWaitAsyncSlot(ctx, s) != 0) return false;

  zemin_spin_lock(&ctx->scope.spinlock);
  bool tracked = TrackScopeEntryLocked(&ctx->scope, ZEMIN_RES_CAPTURER_LEASE,
                                       ctx->web_contents, 0, 0, 0);
  uint32_t open_c = ctx->scope.open_count;
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!tracked) {
    ZeminAsyncWaitSlot* rel = AllocAsyncSlot(ctx, ASYNC_OP_CAPTURER_RELEASE);
    if (rel) SubmitAndWaitAsyncSlot(ctx, rel);
    return false;
  }
  zemin_tracef("event=SCOPE_ALLOC wc=%p nav=%lld kind=CAPTURER_LEASE open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), open_c);
  return true;
}

bool zemin_scope_release_capturer(ZeminExecCtx* ctx) {
  if (!ctx) return false;
  bool found = false;
  uint32_t open_c = 0;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (e.active && e.kind == ZEMIN_RES_CAPTURER_LEASE) {
      e.active = 0U;
      e.ptr    = nullptr;
      ctx->scope.open_count -= 1U;
      open_c = ctx->scope.open_count;
      found  = true;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!found) return false;

  ZeminAsyncWaitSlot* rel = AllocAsyncSlot(ctx, ASYNC_OP_CAPTURER_RELEASE);
  if (rel) SubmitAndWaitAsyncSlot(ctx, rel);
  zemin_tracef("event=SCOPE_FREE wc=%p nav=%lld kind=CAPTURER_LEASE open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), open_c);
  return true;
}

bool zemin_scope_register_net_hook(ZeminExecCtx* ctx, ZeminNetCallback cb, void* user_ctx) {
  if (!ctx || !cb || zemin_is_cancelled(ctx)) return false;

  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_NET_REGISTER);
  if (!s) return false;
  s->net_cb       = cb;
  s->net_user_ctx = user_ctx;
  if (SubmitAndWaitAsyncSlot(ctx, s) != 0) return false;

  zemin_spin_lock(&ctx->scope.spinlock);
  bool tracked = TrackScopeEntryLocked(&ctx->scope, ZEMIN_RES_NET_INTERCEPT,
                                       ctx->web_contents, 0, 0, 0);
  uint32_t open_c = ctx->scope.open_count;
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!tracked) {
    ZeminAsyncWaitSlot* unreg = AllocAsyncSlot(ctx, ASYNC_OP_NET_UNREGISTER);
    if (unreg) SubmitAndWaitAsyncSlot(ctx, unreg);
    return false;
  }
  zemin_tracef("event=SCOPE_ALLOC wc=%p nav=%lld kind=NET_INTERCEPT open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), open_c);
  return true;
}

bool zemin_scope_unregister_net_hook(ZeminExecCtx* ctx) {
  if (!ctx) return false;
  bool found = false;
  uint32_t open_c = 0;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (e.active && e.kind == ZEMIN_RES_NET_INTERCEPT) {
      e.active = 0U;
      e.ptr    = nullptr;
      ctx->scope.open_count -= 1U;
      open_c = ctx->scope.open_count;
      found  = true;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!found) return false;

  ZeminAsyncWaitSlot* unreg = AllocAsyncSlot(ctx, ASYNC_OP_NET_UNREGISTER);
  if (unreg) SubmitAndWaitAsyncSlot(ctx, unreg);
  zemin_tracef("event=SCOPE_FREE wc=%p nav=%lld kind=NET_INTERCEPT open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), open_c);
  return true;
}

bool zemin_scope_spawn_job(ZeminExecCtx* ctx,
                           ZeminJobFn fn,
                           void* user_arg,
                           int32_t* out_job_id) {
  if (!ctx || !fn || zemin_is_cancelled(ctx)) {
    return false;
  }

  ZeminJobSlot* js = nullptr;
  int32_t jid = 0;
  zemin_spin_lock(&g_job_pool_lock);
  for (size_t i = 0; i < 32; ++i) {
    if (!g_job_slots[i].in_use) {
      js           = &g_job_slots[i];
      jid          = g_next_job_id++;
      js->in_use   = 1U;
      js->job_id   = jid;
      js->ctx      = ctx;
      js->fn       = fn;
      js->user_arg = user_arg;
      js->done     = 0U;
      js->futex_seq = 0U;
      break;
    }
  }
  zemin_spin_unlock(&g_job_pool_lock);
  if (!js) return false;

  zemin_spin_lock(&ctx->scope.spinlock);
  bool tracked = TrackScopeEntryLocked(&ctx->scope, ZEMIN_RES_THREAD_JOB, js, 0, 0, jid);
  uint32_t open_c = ctx->scope.open_count;
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (!tracked) {
    zemin_spin_lock(&g_job_pool_lock);
    js->in_use = 0U;
    zemin_spin_unlock(&g_job_pool_lock);
    return false;
  }

  __atomic_add_fetch(&ctx->active_workers, 1U, __ATOMIC_ACQ_REL);
  if (!zemin_bridge_post_threadpool_task(&JobRunnerThunk, js)) {
    __atomic_sub_fetch(&ctx->active_workers, 1U, __ATOMIC_ACQ_REL);
    zemin_spin_lock(&ctx->scope.spinlock);
    for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
      if (ctx->scope.entries[i].active &&
          ctx->scope.entries[i].kind == ZEMIN_RES_THREAD_JOB &&
          ctx->scope.entries[i].fd_or_id == jid) {
        ctx->scope.entries[i].active = 0U;
        ctx->scope.open_count -= 1U;
        break;
      }
    }
    zemin_spin_unlock(&ctx->scope.spinlock);
    zemin_spin_lock(&g_job_pool_lock);
    js->in_use = 0U;
    zemin_spin_unlock(&g_job_pool_lock);
    return false;
  }

  if (out_job_id) *out_job_id = jid;
  zemin_tracef("event=SCOPE_ALLOC wc=%p nav=%lld kind=THREAD_JOB job_id=%d open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), jid, open_c);
  return true;
}

bool zemin_scope_wait_job(ZeminExecCtx* ctx, int32_t job_id) {
  if (!ctx || job_id <= 0) return false;
  ZeminJobSlot* js = nullptr;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (e.active && e.kind == ZEMIN_RES_THREAD_JOB && e.fd_or_id == job_id) {
      js = static_cast<ZeminJobSlot*>(e.ptr);
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);
  if (!js) return false;

  while (__atomic_load_n(&js->done, __ATOMIC_ACQUIRE) == 0U) {
    if (zemin_is_cancelled(ctx)) {
      // Wait briefly for cancelled worker to exit, bounded by 5ms slices
    }
    uint32_t seq = __atomic_load_n(&js->futex_seq, __ATOMIC_ACQUIRE);
    if (__atomic_load_n(&js->done, __ATOMIC_ACQUIRE) != 0U) break;
    struct zemin_timespec ts = {0, 10000000L};  // 10ms
    zemin_sys_futex(&js->futex_seq, ZEMIN_FUTEX_WAIT_PRIVATE, seq, &ts);
  }

  uint32_t open_c = 0;
  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (e.active && e.kind == ZEMIN_RES_THREAD_JOB && e.fd_or_id == job_id) {
      e.active = 0U;
      e.ptr    = nullptr;
      ctx->scope.open_count -= 1U;
      open_c = ctx->scope.open_count;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  zemin_spin_lock(&g_job_pool_lock);
  js->in_use = 0U;
  zemin_spin_unlock(&g_job_pool_lock);

  zemin_tracef("event=SCOPE_FREE wc=%p nav=%lld kind=THREAD_JOB job_id=%d open_count=%u",
               ctx->web_contents, static_cast<long long>(ctx->navigation_id), job_id, open_c);
  return !zemin_is_cancelled(ctx);
}

// ============================================================================
// Forced Teardown & Leak Reclaim Accounting (Called by zemin_core)
// ============================================================================
uint32_t zemin_scope_release_ui_leases_on_ui(ZeminExecCtx* ctx,
                                             bool count_as_leak,
                                             bool wc_destroying) {
  if (!ctx) return 0;
  bool had_capturer = false;
  bool had_net      = false;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (!e.active) continue;
    if (e.kind == ZEMIN_RES_CAPTURER_LEASE) {
      e.active     = 0U;
      e.ptr        = nullptr;
      had_capturer = true;
      ctx->scope.open_count -= 1U;
      if (count_as_leak) ctx->scope.forced_reclaim_count += 1U;
    } else if (e.kind == ZEMIN_RES_NET_INTERCEPT) {
      e.active = 0U;
      e.ptr    = nullptr;
      had_net  = true;
      ctx->scope.open_count -= 1U;
      if (count_as_leak) ctx->scope.forced_reclaim_count += 1U;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  void* wc = ctx->web_contents;
  if (wc) {
    if (had_capturer && !wc_destroying) {
      zemin_cap_capturer_release_ui(wc);
    }
    if (had_net) {
      zemin_cap_net_unregister_ui(wc);
    }
  }
  return (had_capturer ? 1U : 0U) + (had_net ? 1U : 0U);
}

uint32_t zemin_scope_close_os_resources(ZeminExecCtx* ctx) {
  if (!ctx) return 0;

  // Ensure any leaked spawned ThreadPool child jobs exit BEFORE unmapping memory!
  bool has_unjoined_jobs = false;
  zemin_spin_lock(&ctx->scope.spinlock);
  ctx->scope.is_open = 0U;
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    if (ctx->scope.entries[i].active &&
        ctx->scope.entries[i].kind == ZEMIN_RES_THREAD_JOB) {
      has_unjoined_jobs = true;
      break;
    }
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  if (has_unjoined_jobs) {
    __atomic_store_n(&ctx->cancel_requested, 1U, __ATOMIC_RELEASE);
    zemin_async_wake_waiter(ctx);
  }
  // Wait for any spawned child workers (active_workers > 1 while main worker is on stack)
  while (__atomic_load_n(&ctx->active_workers, __ATOMIC_ACQUIRE) > 1U) {
    uint32_t cur = __atomic_load_n(&ctx->active_workers, __ATOMIC_ACQUIRE);
    if (cur <= 1U) break;
    struct zemin_timespec ts = {0, 5000000L};
    zemin_sys_futex(&ctx->active_workers, ZEMIN_FUTEX_WAIT_PRIVATE, cur, &ts);
  }

  ZeminResEntry to_reclaim[ZEMIN_MAX_SCOPE_ENTRIES];
  uint32_t reclaim_n = 0;

  zemin_spin_lock(&ctx->scope.spinlock);
  for (size_t i = 0; i < ZEMIN_MAX_SCOPE_ENTRIES; ++i) {
    ZeminResEntry& e = ctx->scope.entries[i];
    if (!e.active) continue;
    if (e.kind == ZEMIN_RES_CAPTURER_LEASE || e.kind == ZEMIN_RES_NET_INTERCEPT) {
      // UI leases are reclaimed on BrowserThread::UI
      continue;
    }
    to_reclaim[reclaim_n++] = e;
    e.active = 0U;
    e.ptr    = nullptr;
    if (ctx->scope.open_count > 0) ctx->scope.open_count -= 1U;
    if (ctx->scope.open_mmap_bytes >= to_reclaim[reclaim_n - 1].mapped_len) {
      ctx->scope.open_mmap_bytes -= to_reclaim[reclaim_n - 1].mapped_len;
    } else {
      ctx->scope.open_mmap_bytes = 0;
    }
    ctx->scope.forced_reclaim_count += 1U;
  }
  zemin_spin_unlock(&ctx->scope.spinlock);

  for (uint32_t i = 0; i < reclaim_n; ++i) {
    const ZeminResEntry& e = to_reclaim[i];
    if (e.kind == ZEMIN_RES_ANON_MMAP ||
        e.kind == ZEMIN_RES_FILE_MMAP ||
        e.kind == ZEMIN_RES_PAYLOAD_MMAP) {
      if (e.ptr && e.mapped_len > 0) {
        zemin_sys_madvise(e.ptr, e.mapped_len, ZEMIN_MADV_DONTNEED);
        zemin_sys_munmap(e.ptr, e.mapped_len);
      }
    } else if (e.kind == ZEMIN_RES_FD) {
      if (e.fd_or_id >= 0) {
        zemin_sys_close(e.fd_or_id);
      }
    } else if (e.kind == ZEMIN_RES_THREAD_JOB) {
      ZeminJobSlot* js = static_cast<ZeminJobSlot*>(e.ptr);
      if (js) {
        zemin_spin_lock(&g_job_pool_lock);
        js->in_use = 0U;
        zemin_spin_unlock(&g_job_pool_lock);
      }
    }
  }
  return reclaim_n;
}

// ============================================================================
// Cancellation-Aware ThreadPool -> UI Capability Wrappers
// ============================================================================
int zemin_exec_collect_frames(ZeminExecCtx* ctx, ZeminFrameDesc* out_frames, size_t max_frames) {
  if (!ctx || !out_frames || max_frames == 0) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_COLLECT_FRAMES);
  if (!s) return -1;
  s->caller_out_ptr = out_frames;
  s->caller_out_cap = max_frames;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_eval_js(ZeminExecCtx* ctx,
                       void* rfh_ptr,
                       const char* js_utf8,
                       size_t js_len,
                       char* out_buf,
                       size_t out_cap,
                       size_t* out_len) {
  if (!ctx || !js_utf8) return -1;
  if (js_len == 0) js_len = zemin_strlen(js_utf8);
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_EVAL_JS);
  if (!s) return -1;
  s->rfh_or_handle  = rfh_ptr;
  s->str_arg1       = js_utf8;
  s->len_arg1       = js_len;
  s->caller_out_ptr = out_buf;
  s->caller_out_cap = (out_buf && out_cap > 0) ? out_cap : 0;
  s->caller_out_len = out_len;
  if (!out_buf) s->caller_out_ptr = nullptr;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_eval_js_mmap(ZeminExecCtx* ctx,
                            void* rfh_ptr,
                            const char* js_utf8,
                            size_t js_len,
                            char** out_mmap_ptr,
                            size_t* out_str_len) {
  if (!ctx || !js_utf8 || !out_mmap_ptr) return -1;
  *out_mmap_ptr = nullptr;
  if (out_str_len) *out_str_len = 0;
  if (js_len == 0) js_len = zemin_strlen(js_utf8);
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_EVAL_JS);
  if (!s) return -1;
  s->rfh_or_handle  = rfh_ptr;
  s->str_arg1       = js_utf8;
  s->len_arg1       = js_len;
  s->caller_out_ptr = out_mmap_ptr;
  s->caller_out_cap = 0;  // Signals JsDoneOnUI to allocate via zemin_scope_alloc_mmap
  s->caller_out_len = out_str_len;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_capture_rgba(ZeminExecCtx* ctx,
                            int css_x,
                            int css_y,
                            int css_w,
                            int css_h,
                            ZeminRgbaCapture* out_cap) {
  if (!ctx || !out_cap || css_w <= 0 || css_h <= 0) return -1;
  out_cap->rgba_mmap  = nullptr;
  out_cap->mmap_bytes = 0;
  out_cap->width      = 0;
  out_cap->height     = 0;
  out_cap->dpr        = 1.0f;

  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_CAPTURE_RGBA);
  if (!s) return -1;
  s->iarg1           = css_x;
  s->iarg2           = css_y;
  s->iarg3           = css_w;
  s->iarg4           = css_h;
  s->caller_rgba_out = out_cap;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_mouse_event(ZeminExecCtx* ctx,
                           int kind,
                           float css_x,
                           float css_y,
                           int button,
                           float wheel_dx,
                           float wheel_dy) {
  if (!ctx) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_MOUSE_EVENT);
  if (!s) return -1;
  s->iarg1 = kind;
  s->iarg2 = button;
  s->farg1 = css_x;
  s->farg2 = css_y;
  s->farg3 = wheel_dx;
  s->farg4 = wheel_dy;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_key_event(ZeminExecCtx* ctx, int kind, int vk_code, const char* text_utf8) {
  if (!ctx) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_KEY_EVENT);
  if (!s) return -1;
  s->iarg1    = kind;
  s->iarg2    = vk_code;
  s->str_arg1 = text_utf8;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_net_resume(ZeminExecCtx* ctx, void* req_handle) {
  if (!ctx || !req_handle) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_NET_RESUME);
  if (!s) return -1;
  s->rfh_or_handle = req_handle;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_net_fulfill(ZeminExecCtx* ctx,
                           void* req_handle,
                           int status_code,
                           const char* raw_headers,
                           const uint8_t* body,
                           size_t body_len) {
  if (!ctx || !req_handle) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_NET_FULFILL);
  if (!s) return -1;
  s->rfh_or_handle = req_handle;
  s->iarg1         = status_code;
  s->str_arg1      = raw_headers;
  s->bytes_arg     = body;
  s->bytes_len     = body_len;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_cookies_get(ZeminExecCtx* ctx,
                           const char* url,
                           char* out_buf,
                           size_t out_cap,
                           size_t* out_len) {
  if (!ctx || !url) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_COOKIES_GET);
  if (!s) return -1;
  s->str_arg1       = url;
  s->caller_out_ptr = out_buf;
  s->caller_out_cap = (out_buf && out_cap > 0) ? out_cap : 0;
  s->caller_out_len = out_len;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

int zemin_exec_cookie_set(ZeminExecCtx* ctx, const char* url, const char* cookie_line) {
  if (!ctx || !url || !cookie_line) return -1;
  ZeminAsyncWaitSlot* s = AllocAsyncSlot(ctx, ASYNC_OP_COOKIE_SET);
  if (!s) return -1;
  s->str_arg1 = url;
  s->str_arg2 = cookie_line;
  return SubmitAndWaitAsyncSlot(ctx, s);
}

}  // extern "C"
