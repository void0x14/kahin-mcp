#ifndef VOIDCHROME_ZEMIN_INTERNAL_H_
#define VOIDCHROME_ZEMIN_INTERNAL_H_

#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

#include "zemin_abi.h"

// ============================================================================
// VoidChrome In-ELF Execution Substrate — Core Runtime & ResourceScope API
// Builds directly on top of zemin_abi.h with zero duplicate definitions.
// ============================================================================

#define ZEMIN_MAX_DOCS                   64U
#define ZEMIN_MAX_EXEC_SLOTS             16U
#define ZEMIN_MAX_SCOPE_ENTRIES          64U
#define ZEMIN_MAX_ASYNC_SLOTS            64U
#define ZEMIN_URL_CAP                    512U

#define ZEMIN_DEFAULT_TIMEOUT_MS         15000U
#define ZEMIN_DEFAULT_QUIESCE_SETTLE_MS  250U
#define ZEMIN_MAX_ATTEMPTS_PER_DOC       2U

#define ZEMIN_FUTEX_WAIT_PRIVATE         128
#define ZEMIN_FUTEX_WAKE_PRIVATE         129

#ifdef __cplusplus
extern "C" {
#endif

typedef enum ZeminCapResult : int32_t {
  ZEMIN_CAP_OK           = 0,  // Satisfied -> TAMAM -> ResourceScope closes -> BOS (latched)
  ZEMIN_CAP_INCONCLUSIVE = 1,  // Unsuccessful -> BEKLE_SAKINLESME (1) or KILITLI (2)
  ZEMIN_CAP_ERROR        = 2,  // Faulted -> BEKLE_SAKINLESME (1) or KILITLI (2)
  ZEMIN_CAP_TIMEOUT      = 3,  // Timed out -> BEKLE_SAKINLESME (1) or KILITLI (2)
  ZEMIN_CAP_CANCELLED    = 4,  // Cancelled by cross-doc navigation or tab close/crash
} ZeminCapResult;

typedef enum ZeminResKind : uint8_t {
  ZEMIN_RES_NONE           = 0,
  ZEMIN_RES_ANON_MMAP      = 1,
  ZEMIN_RES_FILE_MMAP      = 2,
  ZEMIN_RES_PAYLOAD_MMAP   = 3,
  ZEMIN_RES_FD             = 4,
  ZEMIN_RES_THREAD_JOB     = 5,
  ZEMIN_RES_CAPTURER_LEASE = 6,
  ZEMIN_RES_NET_INTERCEPT  = 7,
} ZeminResKind;

typedef struct ZeminRgbaCapture {
  uint8_t* rgba_mmap;    // Owned by ResourceScope; release via zemin_scope_free_mmap()
  size_t   mmap_bytes;   // Page-aligned byte size in ResourceScope
  int32_t  width;
  int32_t  height;
  float    dpr;
} ZeminRgbaCapture;

typedef struct ZeminDocView {
  void*       web_contents;
  void*       primary_main_rfh;
  int64_t     navigation_id;
  const char* url;
  size_t      url_len;
  uint32_t    event_kind;     // ZeminLifecycleEv
  uint8_t     attempts_used;  // 0 or 1
  uint8_t     state;          // ZeminDocState
} ZeminDocView;

typedef struct ZeminResEntry {
  uint8_t  kind;         // ZeminResKind
  uint8_t  active;       // 1 = currently open
  uint16_t flags;
  int32_t  fd_or_id;
  void*    ptr;          // mmap page base, WebContents*, or job slot pointer
  size_t   mapped_len;   // page-aligned byte length for madvise/munmap
  size_t   user_offset;  // sub-page offset into ptr
} ZeminResEntry;

typedef struct ZeminResourceScope {
  uint32_t      spinlock;
  uint32_t      is_open;
  uint32_t      open_count;
  uint32_t      peak_open_count;
  uint32_t      total_alloc_count;
  uint32_t      forced_reclaim_count;
  uint64_t      open_mmap_bytes;
  uint64_t      peak_mmap_bytes;
  ZeminResEntry entries[ZEMIN_MAX_SCOPE_ENTRIES];
} ZeminResourceScope;

typedef struct ZeminExecSlot ZeminExecCtx;

struct ZeminExecSlot {
  uint32_t           in_use;
  uint32_t           state_lock;
  uint64_t           exec_gen;
  void*              web_contents;          // Accessed on UI thread; zeroed on gone/nav
  int64_t            navigation_id;
  uint32_t           doc_slot_idx;
  uint8_t            attempt_number;        // 1 or 2
  uint8_t            detached;              // 1 = detached from DocumentSlot
  uint8_t            worker_done;           // 1 = all workers exited
  uint8_t            cancelled_external;    // 1 = cancelled by nav/tab-close/crash
  uint32_t           cancel_requested;      // Atomic cancellation token
  uint32_t           timed_out;             // Atomic timeout flag
  uint32_t           futex_word;            // Signaled on cancel/timeout
  uint32_t*          active_wait_futex;     // Current ZeminAsyncWaitSlot futex if waiting
  uint32_t           active_workers;        // Main worker + spawned ThreadPool jobs
  int32_t            cap_result;            // ZeminCapResult returned by capability
  uint32_t           leaked_at_exit;        // Open resources left unclosed on return
  uint64_t           start_ns;
  uint64_t           deadline_ns;
  char               initial_url[ZEMIN_URL_CAP];
  ZeminResourceScope scope;
};

// ----------------------------------------------------------------------------
// Cancellation & ResourceScope API (zemin_scope.cc)
// ----------------------------------------------------------------------------
bool     zemin_is_cancelled(const ZeminExecCtx* ctx);
// Returns true if cancelled or execution deadline timed out; false if wait_ms elapsed normally.
bool     zemin_wait_cancel_or_timeout_ms(ZeminExecCtx* ctx, uint32_t wait_ms);
uint64_t zemin_now_ns(void);
uint32_t zemin_scope_open_count(ZeminExecCtx* ctx);
uint64_t zemin_scope_open_bytes(ZeminExecCtx* ctx);

void*       zemin_scope_alloc_mmap(ZeminExecCtx* ctx, size_t size_bytes);
bool        zemin_scope_free_mmap(ZeminExecCtx* ctx, const void* ptr);
int         zemin_scope_open_fd(ZeminExecCtx* ctx, const char* path, int flags, int mode);
bool        zemin_scope_close_fd(ZeminExecCtx* ctx, int fd);
const void* zemin_scope_map_file_ro(ZeminExecCtx* ctx,
                                    const char* path,
                                    size_t file_offset,
                                    size_t length,
                                    size_t* out_mapped_len);
const void* zemin_scope_map_embedded_payload(ZeminExecCtx* ctx,
                                             size_t elf_file_offset,
                                             size_t length,
                                             size_t* out_mapped_len);
void        zemin_scope_advise_dontneed(void* addr, size_t len);

bool zemin_scope_acquire_capturer(ZeminExecCtx* ctx);
bool zemin_scope_release_capturer(ZeminExecCtx* ctx);
bool zemin_scope_register_net_hook(ZeminExecCtx* ctx, ZeminNetCallback cb, void* user_ctx);
bool zemin_scope_unregister_net_hook(ZeminExecCtx* ctx);

typedef void (*ZeminJobFn)(ZeminExecCtx* ctx, void* user_arg);
bool zemin_scope_spawn_job(ZeminExecCtx* ctx, ZeminJobFn fn, void* user_arg, int32_t* out_job_id);
bool zemin_scope_wait_job(ZeminExecCtx* ctx, int32_t job_id);

// Cancellation-aware ThreadPool -> UI capability wrappers
int zemin_exec_collect_frames(ZeminExecCtx* ctx, ZeminFrameDesc* out_frames, size_t max_frames);
int zemin_exec_eval_js(ZeminExecCtx* ctx,
                       void* rfh_ptr,
                       const char* js_utf8,
                       size_t js_len,
                       char* out_buf,
                       size_t out_cap,
                       size_t* out_len);
int zemin_exec_eval_js_mmap(ZeminExecCtx* ctx,
                            void* rfh_ptr,
                            const char* js_utf8,
                            size_t js_len,
                            char** out_mmap_ptr,
                            size_t* out_str_len);
int zemin_exec_capture_rgba(ZeminExecCtx* ctx,
                            int css_x,
                            int css_y,
                            int css_w,
                            int css_h,
                            ZeminRgbaCapture* out_cap);
int zemin_exec_mouse_event(ZeminExecCtx* ctx,
                           int kind,
                           float css_x,
                           float css_y,
                           int button,
                           float wheel_dx,
                           float wheel_dy);
int zemin_exec_key_event(ZeminExecCtx* ctx, int kind, int vk_code, const char* text_utf8);
int zemin_exec_net_resume(ZeminExecCtx* ctx, void* req_handle);
int zemin_exec_net_fulfill(ZeminExecCtx* ctx,
                           void* req_handle,
                           int status_code,
                           const char* raw_headers,
                           const uint8_t* body,
                           size_t body_len);
int zemin_exec_cookies_get(ZeminExecCtx* ctx,
                           const char* url,
                           char* out_buf,
                           size_t out_cap,
                           size_t* out_len);
int zemin_exec_cookie_set(ZeminExecCtx* ctx, const char* url, const char* cookie_line);

// Internal scope lifecycle (called only by zemin_core)
void     zemin_scope_init(ZeminResourceScope* scope);
uint32_t zemin_scope_release_ui_leases_on_ui(ZeminExecCtx* ctx,
                                             bool count_as_leak,
                                             bool wc_destroying);
uint32_t zemin_scope_close_os_resources(ZeminExecCtx* ctx);
void     zemin_async_wake_waiter(ZeminExecCtx* ctx);
bool     zemin_scope_has_net_hook_locked_check(ZeminExecCtx* ctx);

// Read-only state inspection (diagnostics)
int zemin_core_query_doc_state(void* web_contents,
                               uint8_t* out_state,
                               uint8_t* out_attempts_used,
                               uint8_t* out_latched,
                               uint32_t* out_cond_checks,
                               uint32_t* out_cap_calls);

// ----------------------------------------------------------------------------
// Direct Internal Capability Slot (capability_slot.cc — NO plugin/vtable ABI)
// ----------------------------------------------------------------------------
typedef void (*ZeminCondResultFn)(void* cb_ctx, bool matched);

bool           zemin_fast_prefilter(const ZeminDocView* doc);
void           zemin_eval_condition(const ZeminDocView* doc, ZeminCondResultFn cb, void* cb_ctx);
ZeminCapResult zemin_run_capability(ZeminExecCtx* ctx);
uint32_t       zemin_capability_timeout_ms(void);
uint32_t       zemin_quiesce_settle_ms(void);

// ----------------------------------------------------------------------------
// Env-Only Diagnostic Trace Logger (VOID_ZEMIN_LOG; unset = 0 syscalls, 0 allocs)
// ----------------------------------------------------------------------------
bool        zemin_trace_enabled(void);
void        zemin_tracef(const char* fmt, ...);
const char* zemin_state_name(uint8_t st);
const char* zemin_res_kind_name(uint8_t kind);

// Freestanding spinlock & string helpers
static inline void zemin_spin_lock(uint32_t* lock) {
  while (__atomic_exchange_n(lock, 1U, __ATOMIC_ACQUIRE) != 0U) {
    while (__atomic_load_n(lock, __ATOMIC_RELAXED) != 0U) {
      __builtin_ia32_pause();
    }
  }
}

static inline void zemin_spin_unlock(uint32_t* lock) {
  __atomic_store_n(lock, 0U, __ATOMIC_RELEASE);
}

static inline size_t zemin_strlen(const char* s) {
  if (!s) return 0;
  size_t n = 0;
  while (s[n] != '\0') ++n;
  return n;
}

static inline void zemin_copy_str(char* dst, size_t cap, const char* src) {
  if (!dst || cap == 0) return;
  size_t i = 0;
  if (src) {
    while (i + 1 < cap && src[i] != '\0') {
      dst[i] = src[i];
      ++i;
    }
  }
  dst[i] = '\0';
}

static inline bool zemin_str_contains(const char* hay, const char* needle) {
  if (!hay || !needle) return false;
  if (needle[0] == '\0') return true;
  for (size_t i = 0; hay[i] != '\0'; ++i) {
    size_t j = 0;
    while (needle[j] != '\0' && hay[i + j] == needle[j]) {
      ++j;
    }
    if (needle[j] == '\0') return true;
  }
  return false;
}

static inline bool zemin_str_starts_with(const char* s, const char* prefix) {
  if (!s || !prefix) return false;
  for (size_t i = 0; prefix[i] != '\0'; ++i) {
    if (s[i] != prefix[i]) return false;
  }
  return true;
}

#ifdef __cplusplus
}  // extern "C"
#endif

#endif  // VOIDCHROME_ZEMIN_INTERNAL_H_
