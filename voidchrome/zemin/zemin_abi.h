#ifndef VOIDCHROME_ZEMIN_ABI_H_
#define VOIDCHROME_ZEMIN_ABI_H_

#include <stddef.h>
#include <stdint.h>

#ifdef ZEMIN_USE_RESOLVED_HEADER
#include "zemin_syms_resolved.h"
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* ============================================================================
 * Target Binary Invariants & Appended PT_LOAD Segment Layout
 * ============================================================================
 * Target: /opt/google/chrome/chrome (281,881,848 bytes = 0x10cd4238)
 * Version: 150.0.7871.114
 * BuildID[sha1]: c0ea12879fb1f526c1fc147464a2241290c89df0
 *
 * Existing Chrome PT_LOAD[0..3] span VA 0x00000000 .. 0x10feb72c (.bss end).
 * Appended Zemin segments (p_vaddr == p_offset, delta == 0):
 *   LOAD[4] (R-X, align 0x1000): VA 0x11000000, Off 0x11000000
 *     - 0x11000000 .. 0x110007ff: Relocated ELF64 Program Header Table
 *     - 0x11000800 .. 0x11000fff: ZeminBlobHeader metadata + restore descriptor
 *     - 0x11001000 .. rx_end    : .zemin.text, .zemin.rodata, .zemin.rela
 *   LOAD[5] (RW-, align 0x1000): VA rw_va (page-aligned >= rx_end), Off rw_va
 *     - .zemin.data (relocated vtables/slots) + .zemin.bss (small state ledger)
 *   Unmapped Tail File Region (Off payload_file_offset, page-aligned):
 *     - File-backed region in /proc/self/exe for on-demand ResourceScope mmap()
 *       + madvise(MADV_DONTNEED) + munmap() -> 0 VMA and 0 kB RSS at idle.
 * ========================================================================== */

#ifndef ZEMIN_SEG_RX_VA
#define ZEMIN_SEG_RX_VA              0x11000000ULL
#endif
#ifndef ZEMIN_BLOB_HDR_VA
#define ZEMIN_BLOB_HDR_VA            (ZEMIN_SEG_RX_VA + 0x800ULL)
#endif
#ifndef ZEMIN_CODE_START_VA
#define ZEMIN_CODE_START_VA          (ZEMIN_SEG_RX_VA + 0x1000ULL)
#endif

#define ZEMIN_BLOB_MAGIC             "ZEMINv01"
#define ZEMIN_ABI_VERSION            1U

typedef struct ZeminBlobHeader {
  uint8_t  magic[8];             /* "ZEMINv01" */
  uint32_t abi_version;          /* ZEMIN_ABI_VERSION */
  uint32_t flags;
  uint8_t  build_id[20];         /* Expected SHA-1 BuildID */
  char     chrome_version[28];   /* Expected NUL-terminated version */
  uint64_t orig_file_size;       /* Baseline VoidChrome ELF byte size */
  uint64_t orig_phoff;           /* Original Elf64_Ehdr.e_phoff (0x40) */
  uint16_t orig_phnum;           /* Original Elf64_Ehdr.e_phnum (12) */
  uint16_t stub_count;           /* Number of applied .text call/prologue sites */
  uint32_t stub_table_rva;       /* Offset from ZEMIN_SEG_RX_VA to restore records */
  uint64_t payload_file_offset;  /* Page-aligned offset in /proc/self/exe */
  uint64_t payload_byte_size;    /* Byte length of embedded on-demand payload */
  uint64_t rx_va;                /* 0x11000000 */
  uint64_t rx_size;
  uint64_t rw_va;
  uint64_t rw_filesz;
  uint64_t rw_memsz;
} ZeminBlobHeader;

/* ============================================================================
 * Measured Chrome 150.0.7871.114 Symbols & BIND_NOW GOT Slots (PIE-relative)
 * ========================================================================== */

#ifndef ZEMIN_GOT_STRLEN
#define ZEMIN_GOT_STRLEN             0x10b80e20ULL
#define ZEMIN_GOT_CLOCK_GETTIME      0x10b80e60ULL
#define ZEMIN_GOT_MEMCMP             0x10b80e80ULL
#define ZEMIN_GOT_GETENV             0x10b80ea8ULL
#define ZEMIN_GOT_ENVIRON            0x10b80ef8ULL
#define ZEMIN_GOT_MEMCPY             0x10b82b88ULL
#define ZEMIN_GOT_MEMSET             0x10b82c00ULL
#define ZEMIN_GOT_MEMMOVE            0x10b82c08ULL
#define ZEMIN_GOTPLT_SNPRINTF        0x10b82d10ULL
#define ZEMIN_GOTPLT_VSNPRINTF       0x10b836f8ULL

#define ZEMIN_VA_OP_NEW              0x02fa1690ULL  /* _Znwm */
#define ZEMIN_VA_OP_NEW_ARR          0x02fa16a0ULL  /* _Znam */
#define ZEMIN_VA_OP_DEL              0x03297b50ULL  /* _ZdlPv */
#define ZEMIN_VA_OP_DEL_SIZED        0x02fa1840ULL  /* _ZdlPvm */
#define ZEMIN_VA_MALLOC              0x02fa1698ULL  /* malloc */
#define ZEMIN_VA_FREE                0x03297700ULL  /* free */
#define ZEMIN_VA_REALLOC             0x03267ec0ULL  /* realloc */
#define ZEMIN_VA_CALLOC              0x03d94198ULL  /* calloc */
#endif

/* ============================================================================
 * PIE Slide & VA Resolution Helpers
 * ========================================================================== */

/* Defined at link-time VA 0x0 in zemin.lds -> 1-instruction RIP-relative LEA */
extern const char __chrome_pie_base[] __attribute__((visibility("hidden")));

static inline uintptr_t zemin_pie_base(void) {
  uintptr_t base;
  __asm__("lea __chrome_pie_base(%%rip), %0" : "=r"(base));
  return base;
}

static inline void* zemin_va_addr(uintptr_t chrome_va) {
  return (void*)(zemin_pie_base() + chrome_va);
}

static inline const ZeminBlobHeader* zemin_blob_header(void) {
  return (const ZeminBlobHeader*)(zemin_pie_base() + ZEMIN_BLOB_HDR_VA);
}

static inline uint64_t zemin_payload_file_offset(void) {
  return zemin_blob_header()->payload_file_offset;
}

static inline uint64_t zemin_payload_byte_size(void) {
  return zemin_blob_header()->payload_byte_size;
}

static inline const char* zemin_getenv(const char* name) {
  typedef char* (*GetenvFn)(const char*);
  GetenvFn fn = *(const GetenvFn*)(zemin_pie_base() + ZEMIN_GOT_GETENV);
  return fn ? fn(name) : (const char*)0;
}

/* PartitionAlloc helpers ONLY for small C++ bridge objects transferred to Chrome */
static inline void* zemin_chrome_new(size_t sz) {
  typedef void* (*NewFn)(size_t);
  return ((NewFn)(zemin_pie_base() + ZEMIN_VA_OP_NEW))(sz);
}

static inline void zemin_chrome_delete(void* p) {
  typedef void (*DelFn)(void*);
  if (p) ((DelFn)(zemin_pie_base() + ZEMIN_VA_OP_DEL))(p);
}

#ifdef __cplusplus
} /* extern "C" */

template <typename FnPtr>
static inline FnPtr zemin_va_fn(uintptr_t chrome_va) noexcept {
  return reinterpret_cast<FnPtr>(zemin_pie_base() + chrome_va);
}

template <typename Ptr>
static inline Ptr zemin_va_ptr(uintptr_t chrome_va) noexcept {
  return reinterpret_cast<Ptr>(zemin_pie_base() + chrome_va);
}

extern "C" {
#endif

/* ============================================================================
 * Direct x86-64 Linux Syscall Wrappers (Zero libc / errno TLS Dependency)
 * ========================================================================== */

#define ZEMIN_PROT_NONE              0x0
#define ZEMIN_PROT_READ              0x1
#define ZEMIN_PROT_WRITE             0x2
#define ZEMIN_PROT_EXEC              0x4

#define ZEMIN_MAP_SHARED             0x01
#define ZEMIN_MAP_PRIVATE            0x02
#define ZEMIN_MAP_ANONYMOUS          0x20
#define ZEMIN_MAP_FAILED             ((void*)-1)

#define ZEMIN_MADV_DONTNEED          4

#define ZEMIN_AT_FDCWD               (-100)
#define ZEMIN_O_RDONLY               00
#define ZEMIN_O_WRONLY               01
#define ZEMIN_O_RDWR                 02
#define ZEMIN_O_CREAT                0100
#define ZEMIN_O_APPEND               02000
#define ZEMIN_O_CLOEXEC              02000000

#define ZEMIN_CLOCK_MONOTONIC        1

struct zemin_timespec {
  int64_t tv_sec;
  int64_t tv_nsec;
};

static inline long zemin_syscall1(long n, long a1) {
  long ret;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(n), "D"(a1)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline long zemin_syscall2(long n, long a1, long a2) {
  long ret;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(n), "D"(a1), "S"(a2)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline long zemin_syscall3(long n, long a1, long a2, long a3) {
  long ret;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(n), "D"(a1), "S"(a2), "d"(a3)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline long zemin_syscall4(long n, long a1, long a2, long a3, long a4) {
  long ret;
  register long r10 __asm__("r10") = a4;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(n), "D"(a1), "S"(a2), "d"(a3), "r"(r10)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline long zemin_syscall6(long n, long a1, long a2, long a3,
                                  long a4, long a5, long a6) {
  long ret;
  register long r10 __asm__("r10") = a4;
  register long r8 __asm__("r8") = a5;
  register long r9 __asm__("r9") = a6;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(n), "D"(a1), "S"(a2), "d"(a3),
                     "r"(r10), "r"(r8), "r"(r9)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline void* zemin_sys_mmap(void* addr, size_t len, int prot, int flags,
                                   int fd, int64_t offset) {
  long r = zemin_syscall6(9 /* SYS_mmap */, (long)addr, (long)len, prot, flags,
                          fd, (long)offset);
  if ((unsigned long)r >= (unsigned long)-4095L) return ZEMIN_MAP_FAILED;
  return (void*)r;
}

static inline int zemin_sys_munmap(void* addr, size_t len) {
  return (int)zemin_syscall2(11 /* SYS_munmap */, (long)addr, (long)len);
}

static inline int zemin_sys_madvise(void* addr, size_t len, int advice) {
  return (int)zemin_syscall3(28 /* SYS_madvise */, (long)addr, (long)len, advice);
}

static inline int zemin_sys_openat(int dirfd, const char* path, int flags, int mode) {
  return (int)zemin_syscall4(257 /* SYS_openat */, dirfd, (long)path, flags, mode);
}

static inline long zemin_sys_read(int fd, void* buf, size_t count) {
  return zemin_syscall3(0 /* SYS_read */, fd, (long)buf, (long)count);
}

static inline long zemin_sys_write(int fd, const void* buf, size_t count) {
  return zemin_syscall3(1 /* SYS_write */, fd, (long)buf, (long)count);
}

static inline int zemin_sys_close(int fd) {
  return (int)zemin_syscall1(3 /* SYS_close */, fd);
}

static inline int zemin_sys_getpid(void) {
  return (int)zemin_syscall1(39 /* SYS_getpid */, 0);
}

static inline int zemin_sys_gettid(void) {
  return (int)zemin_syscall1(186 /* SYS_gettid */, 0);
}

static inline long zemin_sys_futex(uint32_t* uaddr, int op, uint32_t val,
                                   const struct zemin_timespec* timeout) {
  return zemin_syscall4(202 /* SYS_futex */, (long)uaddr, op, val, (long)timeout);
}

static inline uint64_t zemin_monotonic_ns(void) {
  struct zemin_timespec ts = {0, 0};
  zemin_syscall2(228 /* SYS_clock_gettime */, ZEMIN_CLOCK_MONOTONIC, (long)&ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

/* ============================================================================
 * Declarative Call-Site / Prologue Trampoline Registration (.zemin.stubs)
 * ============================================================================
 * elf_link.py scans section ".zemin.stubs" in linked object code and:
 *   1. Verifies target_va is in Chrome .text, instruction-aligned, and disjoint
 *      from all 118 existing VoidChrome patches.
 *   2. Emits an init-safe entry stub + relocated displaced prologue island in
 *      .zemin.text, populates *orig_fn_slot (relocated via .zemin.rela), and
 *      patches target_va with a 5-byte rel32 jump/call (+ NOP fill).
 * ========================================================================== */

enum ZeminStubKind {
  ZEMIN_STUB_PROLOGUE = 1, /* Replace >=5 prologue bytes at target_va with E9 rel32 */
  ZEMIN_STUB_CALLSITE = 2  /* Replace 5-byte E8/E9 rel32 at target_va */
};

typedef struct ZeminStubDesc {
  uint64_t    target_va;      /* Chrome PIE-relative VA in .text */
  void*       handler_fn;     /* Replacement C/C++ function in .zemin.text */
  void**      orig_fn_slot;   /* Receives callable original function/trampoline */
  const char* name;           /* Diagnostic label */
  uint32_t    kind;           /* ZeminStubKind */
  uint32_t    patch_len;      /* 0 = auto (>=5 insn boundary); or explicit >=5 */
  uint8_t     expected[16];   /* Optional expected original byte prefix */
  uint32_t    expected_len;   /* 0 = skip prefix check; else 1..16 */
  uint32_t    reserved;
} ZeminStubDesc;

#define ZEMIN_DEFINE_PROLOGUE_STUB(NAME, TARGET_VA, PATCH_LEN, RET, PARAMS)   \
  static RET (*zemin_orig_##NAME) PARAMS = 0;                                 \
  static RET zemin_handler_##NAME PARAMS;                                     \
  __attribute__((section(".zemin.stubs"), used, aligned(8)))                  \
  static const ZeminStubDesc zemin_stub_desc_##NAME = {                       \
      (uint64_t)(TARGET_VA),                                                  \
      (void*)&zemin_handler_##NAME,                                           \
      (void**)&zemin_orig_##NAME,                                             \
      #NAME,                                                                  \
      ZEMIN_STUB_PROLOGUE,                                                    \
      (uint32_t)(PATCH_LEN),                                                  \
      {0},                                                                    \
      0U,                                                                     \
      0U};                                                                    \
  static RET zemin_handler_##NAME PARAMS

#define ZEMIN_DEFINE_CALLSITE_STUB(NAME, CALLSITE_VA, RET, PARAMS)            \
  static RET (*zemin_orig_##NAME) PARAMS = 0;                                 \
  static RET zemin_handler_##NAME PARAMS;                                     \
  __attribute__((section(".zemin.stubs"), used, aligned(8)))                  \
  static const ZeminStubDesc zemin_stub_desc_##NAME = {                       \
      (uint64_t)(CALLSITE_VA),                                                \
      (void*)&zemin_handler_##NAME,                                           \
      (void**)&zemin_orig_##NAME,                                             \
      #NAME,                                                                  \
      ZEMIN_STUB_CALLSITE,                                                    \
      5U,                                                                     \
      {0},                                                                    \
      0U,                                                                     \
      0U};                                                                    \
  static RET zemin_handler_##NAME PARAMS

/* ============================================================================
 * Cross-Module ABI Contract (core-runtime <-> re-lifecycle <-> re-capabilities)
 * ========================================================================== */

enum ZeminDocState {
  ZEMIN_STATE_BOS              = 0,
  ZEMIN_STATE_CALISIYOR_1      = 1,
  ZEMIN_STATE_BEKLE_SAKINLESME = 2,
  ZEMIN_STATE_CALISIYOR_2      = 3,
  ZEMIN_STATE_KILITLI          = 4,
  ZEMIN_STATE_TAMAM            = 5
};

enum ZeminLifecycleEv {
  ZEMIN_EV_NEW_DOC           = 1,
  ZEMIN_EV_DOM_READY         = 2,
  ZEMIN_EV_LOAD              = 3,
  ZEMIN_EV_SUBFRAME_ATTACH   = 4,
  ZEMIN_EV_MUTATION_ACTIVITY = 5,
  ZEMIN_EV_MUTATION_QUIESCE  = 6
};

enum ZeminWcGoneReason {
  ZEMIN_GONE_DESTROYED = 1,
  ZEMIN_GONE_DISCARDED = 2,
  ZEMIN_GONE_CRASHED   = 3
};

typedef struct ZeminFrameDesc {
  void*    rfh;              /* content::RenderFrameHostImpl* */
  void*    parent_rfh;       /* nullptr for primary main frame */
  int64_t  frame_id;         /* Global/routing token */
  int32_t  process_host_id;  /* RenderProcessHost ID */
  uint32_t renderer_os_pid;  /* OS PID of renderer (proves cross-process OOPIF) */
  uint8_t  is_main_frame;
  uint8_t  is_oopif;
  uint8_t  is_live;
  uint8_t  reserved;
  int32_t  view_x;           /* ana çerçeve görünümüne göre CSS piksel */
  int32_t  view_y;
  int32_t  view_w;
  int32_t  view_h;
  char     url[512];
} ZeminFrameDesc;

enum ZeminNetPhase {
  ZEMIN_NET_PHASE_REQUEST  = 1,
  ZEMIN_NET_PHASE_RESPONSE = 2
};

enum ZeminNetAction {
  ZEMIN_NET_ACT_CONTINUE = 0,
  ZEMIN_NET_ACT_PAUSE    = 1  /* Defer until zemin_cap_net_resume_ui / fulfill_ui */
};

typedef struct ZeminNetEvent {
  uint32_t       phase;          /* ZeminNetPhase */
  uint32_t       is_subframe;    /* 1 if subframe / OOPIF request */
  uint64_t       request_id;
  void*          wc;             /* Owning WebContentsImpl* */
  void*          rfh;            /* Originating RenderFrameHostImpl* (if known) */
  void*          req_handle;     /* Handle for zemin_cap_net_resume_ui / fulfill_ui */
  const char*    method;
  const char*    url;
  const char*    req_headers;
  const uint8_t* req_body;
  size_t         req_body_len;
  int32_t        status_code;
  const char*    resp_headers;
  const uint8_t* resp_body;
  size_t         resp_body_len;
} ZeminNetEvent;

/* Returns ZeminNetAction (ZEMIN_NET_ACT_CONTINUE or ZEMIN_NET_ACT_PAUSE) */
typedef int (*ZeminNetCallback)(void* user_ctx, const ZeminNetEvent* ev);

/* --- zemin_core.cc exports (called on BrowserThread::UI by bridge_lifecycle) --- */
void zemin_core_on_nav_start(void* wc, int64_t nav_id, bool is_primary_main,
                             bool is_same_doc, const char* url);
void zemin_core_on_nav_commit(void* wc, int64_t nav_id, bool is_primary_main,
                              bool is_same_doc, const char* url);
void zemin_core_on_lifecycle(void* wc, uint32_t ev_kind);
void zemin_core_on_wc_gone(void* wc, uint32_t reason);
bool zemin_core_has_active_net_hook(void* wc);

/* --- bridge_lifecycle.cc exports (called by core / capabilities) --- */
bool   zemin_bridge_post_threadpool_task(void (*fn)(void*), void* arg);
bool   zemin_bridge_post_ui_task(void (*fn)(void*), void* arg);
bool   zemin_bridge_post_ui_delayed_task(void (*fn)(void*), void* arg, uint32_t delay_ms);
size_t zemin_bridge_collect_frames(void* wc, ZeminFrameDesc* out, size_t max_out);
void*  zemin_bridge_primary_main_rfh(void* wc);
bool   zemin_bridge_is_loading(void* wc);

/* --- bridge_capabilities.cc exports (called on BrowserThread::UI) --- */
enum ZeminMouseKind {
  ZEMIN_MOUSE_MOVE  = 1,
  ZEMIN_MOUSE_DOWN  = 2,
  ZEMIN_MOUSE_UP    = 3,
  ZEMIN_MOUSE_CLICK = 4,
  ZEMIN_MOUSE_WHEEL = 5
};

enum ZeminKeyKind {
  ZEMIN_KEY_DOWN        = 1,
  ZEMIN_KEY_CHAR        = 2,
  ZEMIN_KEY_UP          = 3,
  ZEMIN_KEY_PRESS       = 4,
  ZEMIN_KEY_COMMIT_TEXT = 5
};

bool zemin_cap_eval_js_ui(void* wc, void* rfh, const char* js_utf8, size_t js_len,
                          void (*cb)(void* ctx, int status, const char* out_utf8, size_t out_len),
                          void* cb_ctx);
bool zemin_cap_capturer_acquire_ui(void* wc);
void zemin_cap_capturer_release_ui(void* wc);
bool zemin_cap_capture_rgba_ui(void* wc, int css_x, int css_y, int css_w, int css_h,
                               void (*cb)(void* ctx, int status, const uint8_t* rgba,
                                          int w, int h, float dpr),
                               void* cb_ctx);
bool zemin_cap_mouse_event_ui(void* wc, int kind, float css_x, float css_y,
                              int button, float wheel_dx, float wheel_dy);
bool zemin_cap_key_event_ui(void* wc, int kind, int vk_code, const char* text_utf8);
bool zemin_cap_net_register_ui(void* wc, ZeminNetCallback fn, void* user_ctx);
void zemin_cap_net_unregister_ui(void* wc);
bool zemin_cap_net_resume_ui(void* req_handle);
bool zemin_cap_net_fulfill_ui(void* req_handle, int status_code,
                              const char* raw_headers,
                              const uint8_t* body, size_t body_len);
bool zemin_cap_cookies_get_ui(void* wc, const char* url,
                              void (*cb)(void* ctx, int status, const char* out, size_t len),
                              void* cb_ctx);
bool zemin_cap_cookie_set_ui(void* wc, const char* url, const char* cookie_line,
                             void (*cb)(void* ctx, int status), void* cb_ctx);

/* --- Standard freestanding C helpers bound via trampoline.S --- */
void*  memcpy(void* dst, const void* src, size_t n);
void*  memmove(void* dst, const void* src, size_t n);
void*  memset(void* s, int c, size_t n);
int    memcmp(const void* s1, const void* s2, size_t n);
size_t strlen(const char* s);
int    snprintf(char* str, size_t size, const char* format, ...);

#ifdef __cplusplus
} /* extern "C" */
#endif

#endif /* VOIDCHROME_ZEMIN_ABI_H_ */
