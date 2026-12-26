// VoidChrome native --agent mode module (AGENTM01).
// Separates agent VoidChrome from human VoidChrome structurally inside the binary:
// - Own DIR_USER_DATA (<pw_dir>/.config/google-chrome-agent)
// - Own fixed CDP port (9333, overrides --remote-debugging-port)
// - Own process name (void-agent via PR_SET_NAME)
// - Single allowed profile: amelelerin-profili-agent (Profile 23)
// - Profile CRUD (create/delete/rename/avatar/picker) disabled natively
// - /json/who/* restricted to read-only list + open(Profile 23)

#include <stddef.h>
#include <stdint.h>

extern "C" {
extern const char __chrome_pie_base[] __attribute__((visibility("hidden")));
extern uintptr_t __agent_got_memcpy;
extern uintptr_t __agent_got_memmove;
extern uintptr_t __agent_got_memset;
extern uintptr_t __agent_got_memcmp;
extern uintptr_t __agent_got_strlen;
extern uintptr_t __agent_gotplt_snprintf;
void* memcpy(void* dst, const void* src, size_t n);
void* memset(void* dst, int c, size_t n);
int memcmp(const void* a, const void* b, size_t n);
size_t strlen(const char* s);
int snprintf(char* buf, size_t cap, const char* fmt, ...);
}

namespace {

static constexpr long kSysRead   = 0;
static constexpr long kSysClose  = 3;
static constexpr long kSysAccess = 21;
static constexpr long kSysPrctl  = 157;
static constexpr long kSysReadlinkAt = 267;
static constexpr long kSysOpenat     = 257;
static constexpr int kAtFdcwd        = -100;
static constexpr int kORdonly        = 0;
static constexpr int kOCloexec       = 0x80000;
static constexpr int kOPath          = 0x200000;
static constexpr int kPrSetName      = 15;

// Chrome 150.0.7871.114 measured PIE-relative addresses
static constexpr uintptr_t kVaPltGetPwUid              = 0x10071ed0ULL;
static constexpr uintptr_t kVaPltGetUid                = 0x10071ee0ULL;
static constexpr uintptr_t kVaStdStrFromCStr           = 0x046556a0ULL;
static constexpr uintptr_t kVaFilePathAssign           = 0x05270b60ULL;
static constexpr uintptr_t kVaPaNew                    = 0x038f8c20ULL;
static constexpr uintptr_t kVaBindHolderDtor           = 0x038f9460ULL;
static constexpr uintptr_t kVaSendRespBindInvoke       = 0x03283be8ULL;
static constexpr uintptr_t kVaSendRespBindDtor         = 0x05bde580ULL;
static constexpr uintptr_t kVaBindCancelUnretained     = 0x06e45bc8ULL;
static constexpr uintptr_t kVaServerWrapperSendResp    = 0x05342940ULL;
static constexpr uintptr_t kVaHttpRespAddHeader        = 0x054b74b0ULL;
static constexpr uintptr_t kVaHttpRespCopyHeaders      = 0x054b5c20ULL;
static constexpr uintptr_t kVaHttpRespDtor             = 0x054b72e0ULL;
static constexpr uintptr_t kVaLocationInit             = 0x0306f4c0ULL;
static constexpr uintptr_t kVaPtrGuardDtor             = 0x03076c80ULL;
static constexpr uintptr_t kVaPtrGuardGlobal           = 0x10bbd008ULL;
static constexpr uintptr_t kVaTaskRunnerRelease        = 0x040812c0ULL;
static constexpr uintptr_t kVaFileUrlToFilePath        = 0x0afdf9d0ULL;

static constexpr uint32_t kHumanDefaultPort = 9222U;
static constexpr uint32_t kAgentFixedPort   = 9333U;

static int g_agent_state = -1;
static int g_got_ready = 0;

static inline long Sys1(long nr, long a1) {
  long ret;
  __asm__ volatile("syscall" : "=a"(ret) : "a"(nr), "D"(a1) : "rcx", "r11", "memory");
  return ret;
}

static inline long Sys2(long nr, long a1, long a2) {
  long ret;
  __asm__ volatile("syscall" : "=a"(ret) : "a"(nr), "D"(a1), "S"(a2) : "rcx", "r11", "memory");
  return ret;
}

static inline long Sys3(long nr, long a1, long a2, long a3) {
  long ret;
  __asm__ volatile("syscall" : "=a"(ret) : "a"(nr), "D"(a1), "S"(a2), "d"(a3) : "rcx", "r11", "memory");
  return ret;
}

static inline long Sys4(long nr, long a1, long a2, long a3, long a4) {
  long ret;
  register long r10 __asm__("r10") = a4;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(nr), "D"(a1), "S"(a2), "d"(a3), "r"(r10)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline long Sys5(long nr, long a1, long a2, long a3, long a4, long a5) {
  long ret;
  register long r10 __asm__("r10") = a4;
  register long r8 __asm__("r8") = a5;
  __asm__ volatile("syscall"
                   : "=a"(ret)
                   : "a"(nr), "D"(a1), "S"(a2), "d"(a3), "r"(r10), "r"(r8)
                   : "rcx", "r11", "memory");
  return ret;
}

static inline uintptr_t PieBase() {
  uintptr_t b;
  __asm__("lea __chrome_pie_base(%%rip), %0" : "=r"(b));
  return b;
}

template <typename Fn>
static inline Fn VaFn(uintptr_t va) {
  return reinterpret_cast<Fn>(PieBase() + va);
}

template <typename T>
static inline T LoadAt(const void* p, size_t off) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(p) + off);
}

static inline void ZeroBuf(void* p, size_t n) {
  auto* b = static_cast<uint8_t*>(p);
  for (size_t i = 0; i < n; ++i) b[i] = 0;
}

static inline void InitGot() {
  if (__atomic_load_n(&g_got_ready, __ATOMIC_ACQUIRE) != 0) return;
  const uintptr_t base = PieBase();
  __agent_got_memcpy      = *reinterpret_cast<const uintptr_t*>(base + 0x10b82b88ULL);
  __agent_got_memmove     = *reinterpret_cast<const uintptr_t*>(base + 0x10b82c08ULL);
  __agent_got_memset      = *reinterpret_cast<const uintptr_t*>(base + 0x10b82c00ULL);
  __agent_got_memcmp      = *reinterpret_cast<const uintptr_t*>(base + 0x10b80e80ULL);
  __agent_got_strlen      = *reinterpret_cast<const uintptr_t*>(base + 0x10b80e20ULL);
  __agent_gotplt_snprintf = *reinterpret_cast<const uintptr_t*>(base + 0x10b82d10ULL);
  __atomic_store_n(&g_got_ready, 1, __ATOMIC_RELEASE);
}

static inline bool StrEq(const char* a, size_t alen, const char* b, size_t blen) {
  if (alen != blen) return false;
  for (size_t i = 0; i < alen; ++i) {
    if (a[i] != b[i]) return false;
  }
  return true;
}

static inline bool StrEqFold(const char* a, size_t alen, const char* b, size_t blen) {
  if (alen != blen) return false;
  for (size_t i = 0; i < alen; ++i) {
    uint8_t x = static_cast<uint8_t>(a[i]);
    uint8_t y = static_cast<uint8_t>(b[i]);
    if (x >= 'A' && x <= 'Z') x += 32;
    if (y >= 'A' && y <= 'Z') y += 32;
    if (x != y) return false;
  }
  return true;
}

static size_t RawStrLen(const char* s) {
  size_t n = 0;
  while (s && s[n] != '\0') ++n;
  return n;
}

static bool AppendCStr(char* dst, size_t cap, size_t* pos, const char* src) {
  size_t p = *pos;
  for (size_t i = 0; src[i] != '\0'; ++i) {
    if (p + 1 >= cap) return false;
    dst[p++] = src[i];
  }
  dst[p] = '\0';
  *pos = p;
  return true;
}

static bool AppendBytes(char* dst, size_t cap, size_t* pos, const char* src, size_t n) {
  size_t p = *pos;
  if (p + n + 1 > cap) return false;
  for (size_t i = 0; i < n; ++i) dst[p + i] = src[i];
  p += n;
  dst[p] = '\0';
  *pos = p;
  return true;
}

// Reads /proc/self/cmdline once and checks for exact "--agent" token before "--".
static int DetectAgentFlag() {
  static const char kCmdline[] = "/proc/self/cmdline";
  long fd = Sys4(kSysOpenat, kAtFdcwd, reinterpret_cast<long>(kCmdline), kORdonly | kOCloexec, 0);
  if (fd < 0) return 0;

  char tok[32];
  size_t tlen = 0;
  bool overflow = false;
  bool is_argv0 = true;
  int found = 0;

  char chunk[512];
  for (;;) {
    long r = Sys3(kSysRead, fd, reinterpret_cast<long>(chunk), sizeof(chunk));
    if (r <= 0) break;
    for (long i = 0; i < r; ++i) {
      char c = chunk[i];
      if (c == '\0' || c == ' ' || c == '\t') {
        if (!is_argv0 && !overflow) {
          if (tlen == 2 && tok[0] == '-' && tok[1] == '-') {
            Sys1(kSysClose, fd);
            return 0;
          }
          if (tlen == 7 && StrEq(tok, 7, "--agent", 7)) {
            found = 1;
            Sys1(kSysClose, fd);
            return found;
          }
        }
        is_argv0 = false;
        tlen = 0;
        overflow = false;
      } else if (!overflow) {
        if (tlen < sizeof(tok)) {
          tok[tlen++] = c;
        } else {
          overflow = true;
        }
      }
    }
  }
  Sys1(kSysClose, fd);
  return found;
}

static bool BuildAgentUserDataDir(char* out, size_t cap) {
  uint32_t uid = VaFn<uint32_t (*)()>(kVaPltGetUid)();
  void* pw = VaFn<void* (*)(uint32_t)>(kVaPltGetPwUid)(uid);
  if (!pw) return false;
  const char* pw_dir = LoadAt<const char*>(pw, 0x20);
  if (!pw_dir || pw_dir[0] == '\0') return false;
  size_t pos = 0;
  if (!AppendCStr(out, cap, &pos, pw_dir)) return false;
  return AppendCStr(out, cap, &pos, "/.config/google-chrome-agent");
}

static bool BuildHumanUserDataDir(char* out, size_t cap) {
  uint32_t uid = VaFn<uint32_t (*)()>(kVaPltGetUid)();
  void* pw = VaFn<void* (*)(uint32_t)>(kVaPltGetPwUid)(uid);
  if (!pw) return false;
  const char* pw_dir = LoadAt<const char*>(pw, 0x20);
  if (!pw_dir || pw_dir[0] == '\0') return false;
  size_t pos = 0;
  if (!AppendCStr(out, cap, &pos, pw_dir)) return false;
  return AppendCStr(out, cap, &pos, "/.config/google-chrome");
}

static bool BuildAllowedAgentProfilePath(char* out, size_t cap) {
  if (!BuildAgentUserDataDir(out, cap)) return false;
  size_t pos = RawStrLen(out);
  return AppendCStr(out, cap, &pos, "/Profile 23");
}

static void ReadUtf8Str(const void* s, const char** out_ptr, size_t* out_len) {
  const auto* bytes = static_cast<const uint8_t*>(s);
  uint8_t tag = bytes[23];
  if ((tag & 0x80U) != 0U) {
    *out_ptr = LoadAt<const char*>(s, 0);
    *out_len = LoadAt<size_t>(s, 8);
  } else {
    *out_ptr = reinterpret_cast<const char*>(bytes);
    *out_len = static_cast<size_t>(tag <= 22U ? tag : 22U);
  }
}

static bool IsAllowedAgentProfilePath(const void* fp) {
  if (!fp) return false;
  const char* p = nullptr;
  size_t plen = 0;
  ReadUtf8Str(fp, &p, &plen);
  if (!p || plen == 0) return false;
  char allowed[512];
  if (!BuildAllowedAgentProfilePath(allowed, sizeof(allowed))) return false;
  return StrEq(p, plen, allowed, RawStrLen(allowed));
}

struct LibcxxStr {
  uint64_t a;
  uint64_t b;
  uint64_t c;
};

static void InitLibcxxStr8(LibcxxStr* out, const char* ptr, size_t len) {
  memset(out, 0, sizeof(*out));
  if (len <= 22U) {
    if (len > 0) memcpy(out, ptr, len);
    reinterpret_cast<uint8_t*>(out)[23] = static_cast<uint8_t>(len);
  } else {
    size_t cap = (len + 16U) & ~15ULL;
    char* buf = static_cast<char*>(VaFn<void* (*)(size_t)>(kVaPaNew)(cap));
    if (!buf) return;
    memcpy(buf, ptr, len);
    buf[len] = '\0';
    out->a = reinterpret_cast<uint64_t>(buf);
    out->b = static_cast<uint64_t>(len);
    out->c = static_cast<uint64_t>(cap) | 0x8000000000000000ULL;
  }
}

struct alignas(8) SendRespBindState0x78 {
  uint32_t ref_count;
  uint32_t pad0;
  uintptr_t polymorphic_invoke;
  uintptr_t destructor;
  uintptr_t query_cancellation_traits;
  uintptr_t method_ptr;
  int64_t this_adj;
  void* server_wrapper;
  int32_t conn_id;
  int32_t pad1;
  int32_t status_code;
  int32_t pad2;
  uint64_t headers[3];
  LibcxxStr body;
};

struct alignas(8) HttpRespHeadersOnly {
  int32_t status;
  int32_t pad;
  uint64_t headers[3];
  LibcxxStr body;
};

static void SendHttpJson(void* handler, int32_t conn_id, int32_t status_code,
                         const char* body, size_t body_len) {
  InitGot();
  const uintptr_t base = PieBase();
  void* thread = LoadAt<void*>(handler, 0x20);
  if (!thread) return;
  void* task_runner = LoadAt<void*>(thread, 0x58);
  if (!task_runner) return;

  using GetTrFn = void* (*)(void*);
  void* tr_ptr = LoadAt<GetTrFn>(LoadAt<const void*>(task_runner, 0), 0x10)(task_runner);
  if (!tr_ptr) return;

  void* sw = LoadAt<void*>(handler, 0x40);
  const uint64_t brp_pool = LoadAt<const uint64_t>(reinterpret_cast<const void*>(base + kVaPtrGuardGlobal), 0);
  if ((reinterpret_cast<uintptr_t>(sw) & 0xfffffffc00000000ULL) == brp_pool) {
    VaFn<void (*)(void*)>(kVaPtrGuardDtor)(sw);
  }

  auto* bs = static_cast<SendRespBindState0x78*>(VaFn<void* (*)(size_t)>(kVaPaNew)(sizeof(SendRespBindState0x78)));
  if (!bs) {
    if (__atomic_sub_fetch(reinterpret_cast<int32_t*>(static_cast<uint8_t*>(tr_ptr) + 8), 1, __ATOMIC_ACQ_REL) == 0) {
      VaFn<void (*)(void*)>(kVaTaskRunnerRelease)(tr_ptr);
    }
    return;
  }

  HttpRespHeadersOnly tmp_hdrs;
  ZeroBuf(&tmp_hdrs, sizeof(tmp_hdrs));
  tmp_hdrs.status = status_code;
  char cl_buf[32];
  int cl_len = snprintf(cl_buf, sizeof(cl_buf), "%zu", body_len);
  static const char kClKey[] = "Content-Length";
  static const char kCtKey[] = "Content-Type";
  static const char kCtVal[] = "application/json; charset=UTF-8";
  static const char kCspKey[] = "Content-Security-Policy";
  static const char kCspVal[] = "frame-ancestors 'none'";
  if (cl_len > 0) {
    VaFn<void (*)(void*, const char*, size_t, const char*, size_t)>(kVaHttpRespAddHeader)(
        &tmp_hdrs, kClKey, sizeof(kClKey) - 1, cl_buf, static_cast<size_t>(cl_len));
  }
  VaFn<void (*)(void*, const char*, size_t, const char*, size_t)>(kVaHttpRespAddHeader)(
      &tmp_hdrs, kCtKey, sizeof(kCtKey) - 1, kCtVal, sizeof(kCtVal) - 1);
  VaFn<void (*)(void*, const char*, size_t, const char*, size_t)>(kVaHttpRespAddHeader)(
      &tmp_hdrs, kCspKey, sizeof(kCspKey) - 1, kCspVal, sizeof(kCspVal) - 1);

  bs->ref_count                 = 1U;
  bs->pad0                      = 0U;
  bs->polymorphic_invoke        = base + kVaSendRespBindInvoke;
  bs->destructor                = base + kVaSendRespBindDtor;
  bs->query_cancellation_traits = base + kVaBindCancelUnretained;
  bs->method_ptr                = base + kVaServerWrapperSendResp;
  bs->this_adj                  = 0;
  bs->server_wrapper            = sw;
  bs->conn_id                   = conn_id;
  bs->pad1                      = 0;
  bs->status_code               = status_code;
  bs->pad2                      = 0;
  bs->headers[0] = bs->headers[1] = bs->headers[2] = 0;

  uint8_t* h_begin = reinterpret_cast<uint8_t*>(tmp_hdrs.headers[0]);
  uint8_t* h_end   = reinterpret_cast<uint8_t*>(tmp_hdrs.headers[1]);
  size_t count = (h_begin && h_end >= h_begin) ? (static_cast<size_t>(h_end - h_begin) / 48ULL) : 0ULL;
  VaFn<void (*)(void*, void*, void*, size_t)>(kVaHttpRespCopyHeaders)(
      bs->headers, h_begin, h_end, count);

  InitLibcxxStr8(&bs->body, body, body_len);

  struct Loc {
    const char* fn;
    const char* file;
    int32_t line;
    uint32_t pad;
    const void* pc;
  } loc;
  VaFn<void (*)(void*, const char*, const char*, int)>(kVaLocationInit)(
      &loc, "VoidAgentMode", "agent_native.cc", 1);

  using PostDelayedFn = bool (*)(void*, const void*, void*, uint64_t);
  LoadAt<PostDelayedFn>(LoadAt<const void*>(tr_ptr, 0), 0x00)(tr_ptr, &loc, bs, 0ULL);

  if (__atomic_sub_fetch(reinterpret_cast<int32_t*>(static_cast<uint8_t*>(tr_ptr) + 8), 1, __ATOMIC_ACQ_REL) == 0) {
    VaFn<void (*)(void*)>(kVaTaskRunnerRelease)(tr_ptr);
  }
  VaFn<void (*)(void*)>(kVaHttpRespDtor)(&tmp_hdrs.status);
}

static inline int HexVal(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static size_t UrlDecode(const char* src, size_t n, char* dst, size_t cap) {
  size_t w = 0;
  for (size_t i = 0; i < n && w + 1 < cap; ++i) {
    if (src[i] == '+') {
      dst[w++] = ' ';
    } else if (src[i] == '%' && i + 2 < n) {
      int hi = HexVal(src[i + 1]);
      int lo = HexVal(src[i + 2]);
      if (hi >= 0 && lo >= 0) {
        dst[w++] = static_cast<char>((hi << 4) | lo);
        i += 2;
      } else {
        dst[w++] = src[i];
      }
    } else {
      dst[w++] = src[i];
    }
  }
  dst[w] = '\0';
  return w;
}

static bool GetQueryParam(const char* q, size_t qlen, const char* key, char* dst, size_t cap) {
  size_t klen = RawStrLen(key);
  size_t i = 0;
  while (i < qlen) {
    size_t amp = i;
    while (amp < qlen && q[amp] != '&') ++amp;
    size_t eq = i;
    while (eq < amp && q[eq] != '=') ++eq;
    if (eq - i == klen && StrEq(q + i, klen, key, klen)) {
      const char* val = (eq < amp) ? (q + eq + 1) : "";
      size_t vlen = (eq < amp) ? (amp - eq - 1) : 0;
      UrlDecode(val, vlen, dst, cap);
      return true;
    }
    i = amp + 1;
  }
  if (cap > 0) dst[0] = '\0';
  return false;
}

}  // namespace

extern "C" int agent_is_active() {
  int s = __atomic_load_n(&g_agent_state, __ATOMIC_ACQUIRE);
  if (s >= 0) return s;
  s = DetectAgentFlag();
  if (s == 1) {
    static const char kProcName[] = "void-agent";
    Sys5(kSysPrctl, kPrSetName, reinterpret_cast<long>(kProcName), 0, 0, 0);
  }
  __atomic_store_n(&g_agent_state, s, __ATOMIC_RELEASE);
  return s;
}

extern "C" int agent_get_default_user_data_dir(void* out_fp) {
  if (!out_fp) return 0;
  char path[512];
  bool ok = agent_is_active() ? BuildAgentUserDataDir(path, sizeof(path))
                              : BuildHumanUserDataDir(path, sizeof(path));
  if (!ok) return 0;
  LibcxxStr s;
  ZeroBuf(&s, sizeof(s));
  VaFn<void (*)(void*, const char*)>(kVaStdStrFromCStr)(&s, path);
  VaFn<void (*)(void*, const void*)>(kVaFilePathAssign)(out_fp, &s);
  return 1;
}

extern "C" int agent_check_real_profile(const void* fp) {
  if (!fp) return 0;
  const char* p = nullptr;
  size_t plen = 0;
  ReadUtf8Str(fp, &p, &plen);
  if (!p || plen == 0 || plen > 490) return 0;

  if (agent_is_active()) {
    if (!IsAllowedAgentProfilePath(fp)) return 0;
  }

  char full[512];
  size_t pos = 0;
  if (!AppendBytes(full, sizeof(full), &pos, p, plen)) return 0;
  if (!AppendCStr(full, sizeof(full), &pos, "/Preferences")) return 0;
  return Sys2(kSysAccess, reinterpret_cast<long>(full), 0) == 0 ? 1 : 0;
}

extern "C" uint32_t agent_select_port(int has_explicit, uint32_t explicit_port) {
  if (agent_is_active()) return kAgentFixedPort;
  if (has_explicit) return explicit_port & 0xffffU;
  return kHumanDefaultPort;
}

extern "C" int agent_on_json_request(void* handler, int32_t conn_id, const void* info) {
  if (!agent_is_active() || !handler || !info) return 0;
  const char* path = nullptr;
  size_t plen = 0;
  ReadUtf8Str(static_cast<const uint8_t*>(info) + 0x38, &path, &plen);

  static const char kPrefix[] = "/json/who/";
  constexpr size_t kPrefixLen = sizeof(kPrefix) - 1;
  if (plen < kPrefixLen || !StrEq(path, kPrefixLen, kPrefix, kPrefixLen)) {
    return 0;
  }

  const char* rest = path + kPrefixLen;
  size_t rlen = plen - kPrefixLen;
  const char* query = "";
  size_t qlen = 0;
  size_t cmd_len = rlen;
  for (size_t i = 0; i < rlen; ++i) {
    if (rest[i] == '?') {
      cmd_len = i;
      query = rest + i + 1;
      qlen = rlen - i - 1;
      break;
    }
  }

  if (cmd_len == 4 && StrEq(rest, 4, "list", 4)) {
    return 0;
  }

  if (cmd_len == 4 && StrEq(rest, 4, "open", 4)) {
    char prof[512];
    if (GetQueryParam(query, qlen, "profile", prof, sizeof(prof))) {
      size_t proflen = RawStrLen(prof);
      if (StrEqFold(prof, proflen, "Profile 23", 10) ||
          StrEqFold(prof, proflen, "amelelerin-profili-agent", 24)) {
        return 0;
      }
      char allowed[512];
      if (BuildAllowedAgentProfilePath(allowed, sizeof(allowed)) &&
          StrEq(prof, proflen, allowed, RawStrLen(allowed))) {
        return 0;
      }
    }
  }

  static const char kLocked[] =
      "{\"ok\":false,\"native\":true,\"error\":\"agent_mode_locked\"}";
  SendHttpJson(handler, conn_id, 403, kLocked, sizeof(kLocked) - 1);
  return 1;
}

extern "C" int agent_block_create_profile(void* cb1, void* cb2) {
  if (!agent_is_active()) return 0;
  if (cb1) {
    void* slot = cb1;
    VaFn<void (*)(void*)>(kVaBindHolderDtor)(&slot);
  }
  if (cb2) {
    void* slot = cb2;
    VaFn<void (*)(void*)>(kVaBindHolderDtor)(&slot);
  }
  return 1;
}

static bool PathMatchesHumanRoot(const char* p, size_t plen, const char* human, size_t hlen) {
  if (plen < hlen) return false;
  if (!StrEq(p, hlen, human, hlen)) return false;
  return plen == hlen || p[hlen] == '/';
}

// Collapses '.', '..', and duplicate '/' into out (absolute POSIX path).
static size_t NormalizePosixPath(const char* src, size_t slen, char* out, size_t cap) {
  if (cap < 2 || slen == 0 || src[0] != '/') return 0;
  size_t seg_starts[64];
  size_t depth = 0;
  size_t w = 0;
  size_t i = 0;
  while (i < slen) {
    while (i < slen && src[i] == '/') ++i;
    if (i >= slen) break;
    size_t start = i;
    while (i < slen && src[i] != '/') ++i;
    size_t len = i - start;
    if (len == 1 && src[start] == '.') continue;
    if (len == 2 && src[start] == '.' && src[start + 1] == '.') {
      if (depth > 0) w = seg_starts[--depth];
      continue;
    }
    if (depth >= 64 || w + 1 + len + 1 > cap) return 0;
    seg_starts[depth++] = w;
    out[w++] = '/';
    for (size_t k = 0; k < len; ++k) out[w++] = src[start + k];
  }
  if (w == 0) out[w++] = '/';
  out[w] = '\0';
  return w;
}

static size_t FormatProcSelfFd(long fd, char* dst, size_t cap) {
  size_t pos = 0;
  if (!AppendCStr(dst, cap, &pos, "/proc/self/fd/")) return 0;
  char rev[24];
  size_t r = 0;
  unsigned long v = static_cast<unsigned long>(fd);
  if (v == 0) {
    rev[r++] = '0';
  } else {
    while (v > 0 && r < sizeof(rev)) {
      rev[r++] = static_cast<char>('0' + (v % 10));
      v /= 10;
    }
  }
  while (r > 0) {
    if (pos + 1 >= cap) return 0;
    dst[pos++] = rev[--r];
  }
  dst[pos] = '\0';
  return pos;
}

static bool IsBlockedHumanProfilePath(const char* raw, size_t raw_len) {
  if (!raw || raw_len == 0 || raw_len >= 1024) return false;
  char human[512];
  if (!BuildHumanUserDataDir(human, sizeof(human))) return false;
  size_t hlen = RawStrLen(human);

  char norm[1024];
  size_t nlen = NormalizePosixPath(raw, raw_len, norm, sizeof(norm));
  if (nlen > 0 && PathMatchesHumanRoot(norm, nlen, human, hlen)) return true;

  // Also resolve symlinks via O_PATH + /proc/self/fd/<fd>
  char zraw[1024];
  size_t zpos = 0;
  if (!AppendBytes(zraw, sizeof(zraw), &zpos, raw, raw_len)) return false;
  long fd = Sys4(kSysOpenat, kAtFdcwd, reinterpret_cast<long>(zraw), kOPath | kOCloexec, 0);
  if (fd >= 0) {
    char proc_fd[64];
    char real[1024];
    bool blocked = false;
    if (FormatProcSelfFd(fd, proc_fd, sizeof(proc_fd)) > 0) {
      long r = Sys4(kSysReadlinkAt, kAtFdcwd, reinterpret_cast<long>(proc_fd),
                    reinterpret_cast<long>(real), sizeof(real) - 1);
      if (r > 0) {
        real[r] = '\0';
        blocked = PathMatchesHumanRoot(real, static_cast<size_t>(r), human, hlen);
      }
    }
    Sys1(kSysClose, fd);
    if (blocked) return true;
  }
  return false;
}

extern "C" int agent_file_url_to_path(const void* url, void* out_fp) {
  int ok = VaFn<int (*)(const void*, void*)>(kVaFileUrlToFilePath)(url, out_fp);
  if (!ok || !agent_is_active()) return ok;
  const char* p = nullptr;
  size_t plen = 0;
  ReadUtf8Str(out_fp, &p, &plen);
  if (IsBlockedHumanProfilePath(p, plen)) return 0;
  return ok;
}

extern "C" int agent_filter_switch_profile(const void* fp, void* cb) {
  if (!agent_is_active()) return 0;
  if (IsAllowedAgentProfilePath(fp)) return 0;
  if (cb) {
    void* slot = cb;
    VaFn<void (*)(void*)>(kVaBindHolderDtor)(&slot);
  }
  return 1;
}
