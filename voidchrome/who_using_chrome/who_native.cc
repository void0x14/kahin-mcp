// VoidChrome WhoUsingChromePenceresi — bağımsız native ELF modülü (zemin dışı).
// Tasarımsal olarak tek bir kilit, mutex, spinlock veya bayrak kilidi içermez.
// DevToolsHttpHandler::OnJsonRequest (0x533a0d0) üzerinden doğrudan UI thread'de
// /json/who/{list,rename,open,create,picker} HTTP JSON arayüzünü sunar.

#include <stddef.h>
#include <stdint.h>

extern "C" {
extern const char __chrome_pie_base[] __attribute__((visibility("hidden")));
extern uintptr_t __who_got_memcpy;
extern uintptr_t __who_got_memmove;
extern uintptr_t __who_got_memset;
extern uintptr_t __who_got_memcmp;
extern uintptr_t __who_got_strlen;
extern uintptr_t __who_gotplt_snprintf;
void* memcpy(void* dst, const void* src, size_t n);
void* memset(void* dst, int c, size_t n);
int memcmp(const void* a, const void* b, size_t n);
size_t strlen(const char* s);
int snprintf(char* buf, size_t cap, const char* fmt, ...);
}

static inline void WhoZero(void* p, size_t n) {
  auto* b = static_cast<uint8_t*>(p);
  for (size_t i = 0; i < n; ++i) b[i] = 0;
}

static inline void WhoInitGot() {
  if (__who_got_memcpy != 0) return;
  uintptr_t base;
  __asm__("lea __chrome_pie_base(%%rip), %0" : "=r"(base));
  __who_got_memcpy       = *reinterpret_cast<const uintptr_t*>(base + 0x10b82b88ULL);
  __who_got_memmove      = *reinterpret_cast<const uintptr_t*>(base + 0x10b82c08ULL);
  __who_got_memset       = *reinterpret_cast<const uintptr_t*>(base + 0x10b82c00ULL);
  __who_got_memcmp       = *reinterpret_cast<const uintptr_t*>(base + 0x10b80e80ULL);
  __who_got_strlen       = *reinterpret_cast<const uintptr_t*>(base + 0x10b80e20ULL);
  __who_gotplt_snprintf  = *reinterpret_cast<const uintptr_t*>(base + 0x10b82d10ULL);
}

namespace {

// --- Chrome 150.0.7871.114 ölçülmüş PIE-göreli VA tablosu ---
static constexpr uintptr_t kVaGlobalBrowserProcess       = 0x10cda7e8ULL;
static constexpr uintptr_t kVaGlobalProfilePickerView    = 0x10fd2b10ULL;
static constexpr uintptr_t kVaPaNew                      = 0x038f8c20ULL;
static constexpr uintptr_t kVaPaDeleteSized              = 0x038f9e00ULL;
static constexpr uintptr_t kVaStdStringCopyCtor          = 0x0349d3e0ULL;
static constexpr uintptr_t kVaSendRespBindInvoke         = 0x03283be8ULL;
static constexpr uintptr_t kVaSendRespBindDtor           = 0x05bde580ULL;
static constexpr uintptr_t kVaBindCancelUnretained       = 0x06e45bc8ULL;
static constexpr uintptr_t kVaServerWrapperSendResponse  = 0x05342940ULL;
static constexpr uintptr_t kVaHttpRespAddHeader          = 0x054b74b0ULL;
static constexpr uintptr_t kVaHttpRespCopyHeaders        = 0x054b5c20ULL;
static constexpr uintptr_t kVaGetTaskRunnerVtableCheck   = 0x100c9718ULL;
static constexpr uintptr_t kVaTaskRunnerVtableCheck      = 0x1029a380ULL;
static constexpr uintptr_t kVaLocationInit               = 0x0306f4c0ULL;
static constexpr uintptr_t kVaPtrGuardDtor               = 0x03076c80ULL;
static constexpr uintptr_t kVaPtrGuardGlobal             = 0x10bbd008ULL;

static constexpr uintptr_t kVaPmGetAttrStorage           = 0x047d73a0ULL;
static constexpr uintptr_t kVaPasGetAllSorted            = 0x0a126fe0ULL;
static constexpr uintptr_t kVaPasGetWithPath             = 0x047d7490ULL;
static constexpr uintptr_t kVaEntryGetPath               = 0x061c6750ULL;
static constexpr uintptr_t kVaEntryGetLocalName          = 0x0a1248c0ULL;
static constexpr uintptr_t kVaEntryGetGaiaName           = 0x0a124960ULL;
static constexpr uintptr_t kVaEntryGetUserName           = 0x0a124850ULL;
static constexpr uintptr_t kVaEntryGetSigninState        = 0x06257ee0ULL;
static constexpr uintptr_t kVaEntrySetLocalName          = 0x0a1254c0ULL;
static constexpr uintptr_t kVaVecEntryDtor               = 0x04704730ULL;
static constexpr uintptr_t kVaFilePathDtor               = 0x04f1e070ULL;
static constexpr uintptr_t kVaBindHolderDtor             = 0x038f9460ULL;
static constexpr uintptr_t kVaCallbackInvokeNoop         = 0x06776480ULL;
static constexpr uintptr_t kVaPickerParamsFromEntry      = 0x0a250ac0ULL;
static constexpr uintptr_t kVaPickerParamsDtor           = 0x0a250960ULL;
static constexpr uintptr_t kVaPickerShow                 = 0x0f474bd0ULL;
static constexpr uintptr_t kVaPickerSwitchToProfile      = 0x0f475230ULL;
static constexpr uintptr_t kVaPickerSelectNewAccount     = 0x0f474ee0ULL;
static constexpr uintptr_t kVaPickerContinueLocal        = 0x0f475100ULL;
static constexpr uintptr_t kVaPmCreateMultiProfileAsync  = 0x0a120290ULL;
static constexpr uintptr_t kVaGetDefaultAvatarIcon       = 0x062fa990ULL;
static constexpr uintptr_t kVaGetDefaultProfileName      = 0x062fb000ULL;
static constexpr uintptr_t kVaCallback1InvokeJt          = 0x03ca5f08ULL;
static constexpr uintptr_t kVaCallback1Dtor              = 0x05bf1160ULL;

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

// libc++ std::string (24 B) okuyucu (SSO + long)
struct LibcxxStr {
  uint64_t a;
  uint64_t b;
  uint64_t c;
};
static_assert(sizeof(LibcxxStr) == 24, "LibcxxStr size");

static inline void ReadUtf8Str(const void* s, const char** out_ptr, size_t* out_len) {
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

static inline void ReadUtf16Str(const void* s, const uint16_t** out_ptr, size_t* out_len) {
  const auto* bytes = static_cast<const uint8_t*>(s);
  uint8_t tag = bytes[23];
  if ((tag & 0x80U) != 0U) {
    *out_ptr = LoadAt<const uint16_t*>(s, 0);
    *out_len = LoadAt<size_t>(s, 8);
  } else {
    *out_ptr = reinterpret_cast<const uint16_t*>(bytes);
    *out_len = static_cast<size_t>(tag <= 10U ? tag : 10U);
  }
}

static inline void FreeLibcxxStr8(LibcxxStr* s) {
  if ((reinterpret_cast<const uint8_t*>(s)[23] & 0x80U) != 0U) {
    size_t cap = static_cast<size_t>(s->c & 0x7fffffffffffffffULL);
    VaFn<void (*)(void*, size_t)>(kVaPaDeleteSized)(reinterpret_cast<void*>(s->a), cap);
  }
  s->a = s->b = s->c = 0;
}

static inline void FreeLibcxxStr16(LibcxxStr* s) {
  if ((reinterpret_cast<const uint8_t*>(s)[23] & 0x80U) != 0U) {
    size_t cap_bytes = static_cast<size_t>(s->c & 0x7fffffffffffffffULL) * 2ULL;
    VaFn<void (*)(void*, size_t)>(kVaPaDeleteSized)(reinterpret_cast<void*>(s->a), cap_bytes);
  }
  s->a = s->b = s->c = 0;
}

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

static void Utf8ToLibcxxU16(LibcxxStr* out, const char* s, size_t len) {
  memset(out, 0, sizeof(*out));
  uint16_t tmp[512];
  size_t n = 0;
  for (size_t i = 0; i < len && n < 510U;) {
    uint8_t c = static_cast<uint8_t>(s[i]);
    uint32_t cp = 0;
    if (c < 0x80U) {
      cp = c;
      i += 1;
    } else if ((c & 0xE0U) == 0xC0U && i + 1 < len) {
      cp = ((c & 0x1FU) << 6) | (static_cast<uint8_t>(s[i + 1]) & 0x3FU);
      i += 2;
    } else if ((c & 0xF0U) == 0xE0U && i + 2 < len) {
      cp = ((c & 0x0FU) << 12) | ((static_cast<uint8_t>(s[i + 1]) & 0x3FU) << 6) |
           (static_cast<uint8_t>(s[i + 2]) & 0x3FU);
      i += 3;
    } else if ((c & 0xF8U) == 0xF0U && i + 3 < len) {
      cp = ((c & 0x07U) << 18) | ((static_cast<uint8_t>(s[i + 1]) & 0x3FU) << 12) |
           ((static_cast<uint8_t>(s[i + 2]) & 0x3FU) << 6) |
           (static_cast<uint8_t>(s[i + 3]) & 0x3FU);
      i += 4;
    } else {
      i += 1;
      continue;
    }
    if (cp <= 0xFFFFU) {
      tmp[n++] = static_cast<uint16_t>(cp);
    } else {
      cp -= 0x10000U;
      tmp[n++] = static_cast<uint16_t>(0xD800U | (cp >> 10));
      tmp[n++] = static_cast<uint16_t>(0xDC00U | (cp & 0x3FFU));
    }
  }
  if (n <= 10U) {
    if (n > 0) memcpy(out, tmp, n * 2U);
    reinterpret_cast<uint8_t*>(out)[23] = static_cast<uint8_t>(n);
  } else {
    size_t cap = (n + 8U) & ~7ULL;
    auto* buf = static_cast<uint16_t*>(VaFn<void* (*)(size_t)>(kVaPaNew)(cap * 2U));
    if (!buf) return;
    memcpy(buf, tmp, n * 2U);
    buf[n] = 0;
    out->a = reinterpret_cast<uint64_t>(buf);
    out->b = static_cast<uint64_t>(n);
    out->c = static_cast<uint64_t>(cap) | 0x8000000000000000ULL;
  }
}

static size_t Utf16ToUtf8(const uint16_t* u, size_t len, char* dst, size_t cap) {
  if (cap == 0) return 0;
  size_t w = 0;
  for (size_t i = 0; i < len && w + 4 < cap; ++i) {
    uint32_t cp = u[i];
    if (cp >= 0xD800U && cp <= 0xDBFFU && i + 1 < len) {
      uint32_t lo = u[i + 1];
      if (lo >= 0xDC00U && lo <= 0xDFFFU) {
        cp = 0x10000U + (((cp - 0xD800U) << 10) | (lo - 0xDC00U));
        ++i;
      }
    }
    if (cp < 0x80U) {
      dst[w++] = static_cast<char>(cp);
    } else if (cp < 0x800U) {
      dst[w++] = static_cast<char>(0xC0U | (cp >> 6));
      dst[w++] = static_cast<char>(0x80U | (cp & 0x3FU));
    } else if (cp < 0x10000U) {
      dst[w++] = static_cast<char>(0xE0U | (cp >> 12));
      dst[w++] = static_cast<char>(0x80U | ((cp >> 6) & 0x3FU));
      dst[w++] = static_cast<char>(0x80U | (cp & 0x3FU));
    } else {
      dst[w++] = static_cast<char>(0xF0U | (cp >> 18));
      dst[w++] = static_cast<char>(0x80U | ((cp >> 12) & 0x3FU));
      dst[w++] = static_cast<char>(0x80U | ((cp >> 6) & 0x3FU));
      dst[w++] = static_cast<char>(0x80U | (cp & 0x3FU));
    }
  }
  dst[w] = '\0';
  return w;
}

// --- Küçük JSON ve URL-decode yardımcıları ---
struct JsonBuf {
  char* data;
  size_t len;
  size_t cap;
};

static void JbInit(JsonBuf* jb, char* backing, size_t cap) {
  jb->data = backing;
  jb->len = 0;
  jb->cap = cap;
  if (cap > 0) backing[0] = '\0';
}

static void JbPut(JsonBuf* jb, const char* s, size_t n) {
  if (jb->len + n + 1 >= jb->cap) return;
  memcpy(jb->data + jb->len, s, n);
  jb->len += n;
  jb->data[jb->len] = '\0';
}

static void JbPutCStr(JsonBuf* jb, const char* s) { JbPut(jb, s, strlen(s)); }

static void JbPutJsonStr(JsonBuf* jb, const char* s, size_t n) {
  JbPut(jb, "\"", 1);
  for (size_t i = 0; i < n; ++i) {
    uint8_t c = static_cast<uint8_t>(s[i]);
    if (c == '"' || c == '\\') {
      char esc[2] = {'\\', static_cast<char>(c)};
      JbPut(jb, esc, 2);
    } else if (c == '\n') {
      JbPut(jb, "\\n", 2);
    } else if (c == '\r') {
      JbPut(jb, "\\r", 2);
    } else if (c == '\t') {
      JbPut(jb, "\\t", 2);
    } else if (c < 0x20U) {
      char hex[8];
      int m = snprintf(hex, sizeof(hex), "\\u%04x", c);
      if (m > 0) JbPut(jb, hex, static_cast<size_t>(m));
    } else {
      JbPut(jb, reinterpret_cast<const char*>(&c), 1);
    }
  }
  JbPut(jb, "\"", 1);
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
  size_t klen = strlen(key);
  size_t i = 0;
  while (i < qlen) {
    size_t amp = i;
    while (amp < qlen && q[amp] != '&') ++amp;
    size_t eq = i;
    while (eq < amp && q[eq] != '=') ++eq;
    if (eq - i == klen && memcmp(q + i, key, klen) == 0) {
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

static bool AsciiEqFold(const char* a, size_t alen, const char* b, size_t blen) {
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

static void Basename(const char* path, size_t plen, const char** out_ptr, size_t* out_len) {
  size_t last = 0;
  for (size_t i = 0; i < plen; ++i) {
    if (path[i] == '/') last = i + 1;
  }
  *out_ptr = path + last;
  *out_len = plen - last;
}

// --- DevToolsHttpHandler yanıt göndericisi (0x54b7059..0x54b71bb) ---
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
static_assert(sizeof(SendRespBindState0x78) == 0x78, "SendRespBindState0x78 size");

struct alignas(8) HttpRespHeadersOnly {
  int32_t status;
  int32_t pad;
  uint64_t headers[3];
  LibcxxStr body;
};
static_assert(sizeof(HttpRespHeadersOnly) == 0x38, "HttpServerResponseInfo size");

static void SendHttpJson(void* handler, int32_t conn_id, int32_t status_code, const char* body, size_t body_len) {
  const uintptr_t base = PieBase();
  void* thread = LoadAt<void*>(handler, 0x20);
  if (!thread) return;
  void* task_runner = LoadAt<void*>(thread, 0x58);
  if (!task_runner) return;

  // task_runner->Get() (vtable+0x10)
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
      VaFn<void (*)(void*)>(0x040812c0ULL)(tr_ptr);
    }
    return;
  }

  HttpRespHeadersOnly tmp_hdrs;
  WhoZero(&tmp_hdrs, sizeof(tmp_hdrs));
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
  bs->method_ptr                = base + kVaServerWrapperSendResponse;
  bs->this_adj                  = 0;
  bs->server_wrapper            = sw;
  bs->conn_id                   = conn_id;
  bs->pad1                      = 0;
  bs->status_code               = status_code;
  bs->pad2                      = 0;
  bs->headers[0] = bs->headers[1] = bs->headers[2] = 0;

  // headers vektörünü kopyala (count = (end - begin) / 48)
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
      &loc, "WhoUsingChrome", "who_native.cc", 1);

  using PostDelayedFn = bool (*)(void*, const void*, void*, uint64_t);
  LoadAt<PostDelayedFn>(LoadAt<const void*>(tr_ptr, 0), 0x00)(tr_ptr, &loc, bs, 0ULL);

  if (__atomic_sub_fetch(reinterpret_cast<int32_t*>(static_cast<uint8_t*>(tr_ptr) + 8), 1, __ATOMIC_ACQ_REL) == 0) {
    VaFn<void (*)(void*)>(0x040812c0ULL)(tr_ptr);
  }

  // tmp_hdrs içeriğini temizle (0x54b72e0, 0x38 baytlık tam yapı)
  VaFn<void (*)(void*)>(0x054b72e0ULL)(&tmp_hdrs.status);
}

// --- ProfileManager yardımcıları ---
struct FilePathObj {
  LibcxxStr path;
  uint8_t pad[8];
};

static void* GetProfileStorage() {
  void* bp = *reinterpret_cast<void**>(PieBase() + kVaGlobalBrowserProcess);
  if (!bp) return nullptr;
  if (LoadAt<uint8_t>(bp, 0x28) == 0U) return nullptr;
  void* pm = LoadAt<void*>(bp, 0x30);
  if (!pm) return nullptr;
  return VaFn<void* (*)(void*)>(kVaPmGetAttrStorage)(pm);
}

struct VecEntries {
  void** begin;
  void** end;
  void** cap;
};

static inline void FreeVecEntries(VecEntries* vec) {
  if (vec && vec->begin) {
    size_t bytes = reinterpret_cast<uintptr_t>(vec->cap) - reinterpret_cast<uintptr_t>(vec->begin);
    VaFn<void (*)(void*, size_t)>(kVaPaDeleteSized)(vec->begin, bytes);
    vec->begin = vec->end = vec->cap = nullptr;
  }
}

static void EnsureNativePicker() {
  void** g_view = reinterpret_cast<void**>(PieBase() + kVaGlobalProfilePickerView);
  if (*g_view != nullptr) return;
  alignas(16) uint8_t params[0x120];
  memset(params, 0, sizeof(params));
  VaFn<void (*)(void*, int)>(kVaPickerParamsFromEntry)(params, 5);
  VaFn<void (*)(void*)>(kVaPickerShow)(params);
  VaFn<void (*)(void*)>(kVaPickerParamsDtor)(params);
}

static void* FindEntry(void* storage, const char* query, size_t qlen,
                       char* out_path, size_t out_path_cap) {
  VecEntries vec = {nullptr, nullptr, nullptr};
  VaFn<void (*)(void*, void*)>(kVaPasGetAllSorted)(&vec, storage);
  void* found = nullptr;

  for (int pass = 0; pass < 3 && !found; ++pass) {
    for (void** it = vec.begin; it && it < vec.end; ++it) {
      void* e = *it;
      if (!e) continue;
      uint8_t fp_buf[32];
      memset(fp_buf, 0, sizeof(fp_buf));
      VaFn<void (*)(void*, void*)>(kVaEntryGetPath)(fp_buf, e);
      const char* p_ptr = nullptr;
      size_t p_len = 0;
      ReadUtf8Str(fp_buf, &p_ptr, &p_len);

      bool match = false;
      if (pass == 0) {
        match = AsciiEqFold(p_ptr, p_len, query, qlen);
      } else if (pass == 1) {
        const char* base_ptr = nullptr;
        size_t base_len = 0;
        Basename(p_ptr, p_len, &base_ptr, &base_len);
        match = AsciiEqFold(base_ptr, base_len, query, qlen);
      } else {
        LibcxxStr name16;
        memset(&name16, 0, sizeof(name16));
        VaFn<void (*)(void*, void*)>(kVaEntryGetLocalName)(&name16, e);
        const uint16_t* u = nullptr;
        size_t ulen = 0;
        ReadUtf16Str(&name16, &u, &ulen);
        char nbuf[512];
        size_t nlen = Utf16ToUtf8(u, ulen, nbuf, sizeof(nbuf));
        FreeLibcxxStr16(&name16);
        match = AsciiEqFold(nbuf, nlen, query, qlen);
      }

      if (match) {
        size_t cp = (p_len < out_path_cap - 1) ? p_len : (out_path_cap - 1);
        memcpy(out_path, p_ptr, cp);
        out_path[cp] = '\0';
        found = e;
        VaFn<void (*)(void*)>(kVaFilePathDtor)(fp_buf);
        break;
      }
      VaFn<void (*)(void*)>(kVaFilePathDtor)(fp_buf);
    }
  }
  FreeVecEntries(&vec);
  return found;
}

static void HandleList(void* handler, int32_t conn_id) {
  static char buf[65536];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  void* storage = GetProfileStorage();
  if (!storage) {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profile_manager_unavailable\"}");
    SendHttpJson(handler, conn_id, 500, jb.data, jb.len);
    return;
  }

  VecEntries vec = {nullptr, nullptr, nullptr};
  VaFn<void (*)(void*, void*)>(kVaPasGetAllSorted)(&vec, storage);
  void* g_view = *reinterpret_cast<void**>(PieBase() + kVaGlobalProfilePickerView);

  size_t count = (vec.begin && vec.end >= vec.begin) ? static_cast<size_t>(vec.end - vec.begin) : 0U;
  char head[128];
  int hn = snprintf(head, sizeof(head),
                    "{\"ok\":true,\"native\":true,\"pickerWindowOpen\":%s,\"count\":%zu,\"profiles\":[",
                    g_view ? "true" : "false", count);
  if (hn > 0) JbPut(&jb, head, static_cast<size_t>(hn));

  bool first = true;
  for (void** it = vec.begin; it && it < vec.end; ++it) {
    void* e = *it;
    if (!e) continue;
    if (!first) JbPut(&jb, ",", 1);
    first = false;

    uint8_t fp_buf[32];
    memset(fp_buf, 0, sizeof(fp_buf));
    VaFn<void (*)(void*, void*)>(kVaEntryGetPath)(fp_buf, e);
    const char* p_ptr = nullptr;
    size_t p_len = 0;
    ReadUtf8Str(fp_buf, &p_ptr, &p_len);
    const char* d_ptr = nullptr;
    size_t d_len = 0;
    Basename(p_ptr, p_len, &d_ptr, &d_len);

    LibcxxStr name16;
    memset(&name16, 0, sizeof(name16));
    VaFn<void (*)(void*, void*)>(kVaEntryGetLocalName)(&name16, e);
    const uint16_t* nu = nullptr;
    size_t nulen = 0;
    ReadUtf16Str(&name16, &nu, &nulen);
    char name8[512];
    size_t name8_len = Utf16ToUtf8(nu, nulen, name8, sizeof(name8));
    FreeLibcxxStr16(&name16);

    LibcxxStr gaia16;
    memset(&gaia16, 0, sizeof(gaia16));
    VaFn<void (*)(void*, void*)>(kVaEntryGetGaiaName)(&gaia16, e);
    const uint16_t* gu = nullptr;
    size_t gulen = 0;
    ReadUtf16Str(&gaia16, &gu, &gulen);
    char gaia8[512];
    size_t gaia8_len = Utf16ToUtf8(gu, gulen, gaia8, sizeof(gaia8));
    FreeLibcxxStr16(&gaia16);

    LibcxxStr user16;
    memset(&user16, 0, sizeof(user16));
    VaFn<void (*)(void*, void*)>(kVaEntryGetUserName)(&user16, e);
    const uint16_t* uu = nullptr;
    size_t uulen = 0;
    ReadUtf16Str(&user16, &uu, &uulen);
    char user8[512];
    size_t user8_len = Utf16ToUtf8(uu, uulen, user8, sizeof(user8));
    FreeLibcxxStr16(&user16);

    int signin_state = VaFn<int (*)(void*)>(kVaEntryGetSigninState)(e);
    bool signed_in = (gaia8_len > 0 || user8_len > 0);

    JbPutCStr(&jb, "{\"directory\":");
    JbPutJsonStr(&jb, d_ptr, d_len);
    JbPutCStr(&jb, ",\"profilePath\":");
    JbPutJsonStr(&jb, p_ptr, p_len);
    JbPutCStr(&jb, ",\"name\":");
    JbPutJsonStr(&jb, name8, name8_len);
    JbPutCStr(&jb, ",\"gaiaName\":");
    JbPutJsonStr(&jb, gaia8, gaia8_len);
    JbPutCStr(&jb, ",\"userName\":");
    JbPutJsonStr(&jb, user8, user8_len);
    JbPutCStr(&jb, signed_in ? ",\"signedIn\":true" : ",\"signedIn\":false");
    JbPutCStr(&jb, (signin_state != 0) ? ",\"isSyncing\":true" : ",\"isSyncing\":false");
    JbPutCStr(&jb, ",\"needsSignin\":false}");

    VaFn<void (*)(void*)>(kVaFilePathDtor)(fp_buf);
  }
  JbPutCStr(&jb, "]}");
  FreeVecEntries(&vec);
  SendHttpJson(handler, conn_id, 200, jb.data, jb.len);
}

static void HandleRename(void* handler, int32_t conn_id, const char* query, size_t qlen) {
  static char buf[2048];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  char prof_q[512];
  char new_name[512];
  if (!GetQueryParam(query, qlen, "profile", prof_q, sizeof(prof_q)) ||
      !GetQueryParam(query, qlen, "name", new_name, sizeof(new_name)) ||
      prof_q[0] == '\0' || new_name[0] == '\0') {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profile ve name gerekli\"}");
    SendHttpJson(handler, conn_id, 400, jb.data, jb.len);
    return;
  }
  void* storage = GetProfileStorage();
  if (!storage) {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profile_manager_unavailable\"}");
    SendHttpJson(handler, conn_id, 500, jb.data, jb.len);
    return;
  }
  char found_path[1024];
  void* entry = FindEntry(storage, prof_q, strlen(prof_q), found_path, sizeof(found_path));
  if (!entry) {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profil_bulunamadi\"}");
    SendHttpJson(handler, conn_id, 404, jb.data, jb.len);
    return;
  }

  LibcxxStr old16;
  memset(&old16, 0, sizeof(old16));
  VaFn<void (*)(void*, void*)>(kVaEntryGetLocalName)(&old16, entry);
  const uint16_t* ou = nullptr;
  size_t oulen = 0;
  ReadUtf16Str(&old16, &ou, &oulen);
  char old8[512];
  size_t old8_len = Utf16ToUtf8(ou, oulen, old8, sizeof(old8));
  FreeLibcxxStr16(&old16);

  LibcxxStr new16;
  Utf8ToLibcxxU16(&new16, new_name, strlen(new_name));
  // Doğrudan ProfileAttributesEntry::SetLocalProfileName — sıfır tarayıcı penceresi!
  VaFn<void (*)(void*, const void*, int)>(kVaEntrySetLocalName)(entry, &new16, 0);
  FreeLibcxxStr16(&new16);

  const char* d_ptr = nullptr;
  size_t d_len = 0;
  Basename(found_path, strlen(found_path), &d_ptr, &d_len);
  JbPutCStr(&jb, "{\"ok\":true,\"native\":true,\"browserWindowOpened\":false,\"directory\":");
  JbPutJsonStr(&jb, d_ptr, d_len);
  JbPutCStr(&jb, ",\"profilePath\":");
  JbPutJsonStr(&jb, found_path, strlen(found_path));
  JbPutCStr(&jb, ",\"oldName\":");
  JbPutJsonStr(&jb, old8, old8_len);
  JbPutCStr(&jb, ",\"newName\":");
  JbPutJsonStr(&jb, new_name, strlen(new_name));
  JbPutCStr(&jb, "}");
  SendHttpJson(handler, conn_id, 200, jb.data, jb.len);
}

static void HandlePicker(void* handler, int32_t conn_id) {
  EnsureNativePicker();
  static const char kOk[] = "{\"ok\":true,\"native\":true,\"action\":\"picker\"}";
  SendHttpJson(handler, conn_id, 200, kOk, sizeof(kOk) - 1);
}

static bool PickerFlowReady() {
  void* g_view = *reinterpret_cast<void**>(PieBase() + kVaGlobalProfilePickerView);
  return g_view != nullptr && LoadAt<void*>(g_view, 0x5f0) != nullptr;
}

static constexpr uintptr_t kVaGurlCtorStrView             = 0x038fed90ULL;

static uint8_t g_want_signup = 0;

static void ExecuteSignin(void* handler, int32_t conn_id, const char* mode) {
  bool is_signup = AsciiEqFold(mode, strlen(mode), "create_account", 14);
  g_want_signup = is_signup ? 1U : 0U;
  alignas(16) uint8_t color_req[0x28];
  WhoZero(color_req, sizeof(color_req));
  color_req[0x20] = 0x00U;  // std::variant index 0: std::optional<SkColor>{std::nullopt}
  VaFn<void (*)(const void*, void*)>(kVaPickerSelectNewAccount)(color_req, nullptr);
  static char buf[512];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  JbPutCStr(&jb, "{\"ok\":true,\"native\":true,\"mode\":");
  JbPutJsonStr(&jb, mode, strlen(mode));
  JbPutCStr(&jb, is_signup ? ",\"action\":\"createAccount\"}" : ",\"action\":\"selectNewAccount\"}");
  SendHttpJson(handler, conn_id, 200, jb.data, jb.len);
}

static void ExecuteOpenPath(void* handler, int32_t conn_id, const char* found_path) {
  uint8_t fp[32];
  WhoZero(fp, sizeof(fp));
  InitLibcxxStr8(reinterpret_cast<LibcxxStr*>(fp), found_path, strlen(found_path));
  fp[24] = 1;
  VaFn<void (*)(const void*, uint32_t, void*)>(kVaPickerSwitchToProfile)(fp, 0x10000U, nullptr);
  VaFn<void (*)(void*)>(kVaFilePathDtor)(fp);

  static char buf[2048];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  const char* d_ptr = nullptr;
  size_t d_len = 0;
  Basename(found_path, strlen(found_path), &d_ptr, &d_len);
  JbPutCStr(&jb, "{\"ok\":true,\"native\":true,\"action\":\"open\",\"directory\":");
  JbPutJsonStr(&jb, d_ptr, d_len);
  JbPutCStr(&jb, ",\"profilePath\":");
  JbPutJsonStr(&jb, found_path, strlen(found_path));
  JbPutCStr(&jb, "}");
  SendHttpJson(handler, conn_id, 200, jb.data, jb.len);
}

static void PostPickerActionDelayed(void* handler, int32_t conn_id,
                                    const char* payload, size_t payload_len,
                                    uint64_t delay_us);

static void PickerActionThunk(void* /*sw*/, int32_t conn_id, const void* resp_info) {
  const char* s = nullptr;
  size_t slen = 0;
  ReadUtf8Str(static_cast<const uint8_t*>(resp_info) + 0x20, &s, &slen);
  // Format: "<kind>|<retries>|<handler_hex>|<arg>"
  // kind: 'O' (open path), 'S' (signin), 'C' (create_account)
  if (!s || slen < 6) return;
  char kind = s[0];
  size_t i = 2;
  int retries = 0;
  while (i < slen && s[i] != '|') {
    if (s[i] >= '0' && s[i] <= '9') retries = retries * 10 + (s[i] - '0');
    ++i;
  }
  if (i >= slen) return;
  ++i;
  uintptr_t h_val = 0;
  while (i < slen && s[i] != '|') {
    int hv = HexVal(s[i]);
    if (hv >= 0) h_val = (h_val << 4) | static_cast<uintptr_t>(hv);
    ++i;
  }
  if (i >= slen) return;
  ++i;
  char arg[1024];
  size_t alen = slen - i;
  if (alen >= sizeof(arg)) alen = sizeof(arg) - 1;
  if (alen > 0) memcpy(arg, s + i, alen);
  arg[alen] = '\0';
  void* handler = reinterpret_cast<void*>(h_val);

  if (!PickerFlowReady()) {
    if (retries > 0) {
      char next_buf[1152];
      int n = snprintf(next_buf, sizeof(next_buf), "%c|%d|%llx|%s",
                       kind, retries - 1, static_cast<unsigned long long>(h_val), arg);
      if (n > 0) {
        PostPickerActionDelayed(handler, conn_id, next_buf, static_cast<size_t>(n), 25000ULL);
      }
      return;
    }
    static const char kErr[] = "{\"ok\":false,\"native\":true,\"error\":\"picker_not_ready\"}";
    SendHttpJson(handler, conn_id, 503, kErr, sizeof(kErr) - 1);
    return;
  }

  if (kind == 'O') {
    ExecuteOpenPath(handler, conn_id, arg);
  } else if (kind == 'C') {
    ExecuteSignin(handler, conn_id, "create_account");
  } else {
    ExecuteSignin(handler, conn_id, "signin");
  }
}

static void PostPickerActionDelayed(void* handler, int32_t conn_id,
                                    const char* payload, size_t payload_len,
                                    uint64_t delay_us) {
  const uintptr_t base = PieBase();
  // content::GetUIThreadTaskRunner({}) — UI thread üzerinde çalıştırmayı garanti eder!
  void* tr_ptr = VaFn<void* (*)(const void*)>(0x04e435a0ULL)(
      reinterpret_cast<const void*>(base + 0x0243a1fcULL));
  if (!tr_ptr) return;

  void* sw = LoadAt<void*>(handler, 0x40);
  const uint64_t brp_pool = LoadAt<const uint64_t>(reinterpret_cast<const void*>(base + kVaPtrGuardGlobal), 0);
  if ((reinterpret_cast<uintptr_t>(sw) & 0xfffffffc00000000ULL) == brp_pool) {
    VaFn<void (*)(void*)>(kVaPtrGuardDtor)(sw);
  }

  auto* bs = static_cast<SendRespBindState0x78*>(VaFn<void* (*)(size_t)>(kVaPaNew)(sizeof(SendRespBindState0x78)));
  if (!bs) {
    if (__atomic_sub_fetch(reinterpret_cast<int32_t*>(static_cast<uint8_t*>(tr_ptr) + 8), 1, __ATOMIC_ACQ_REL) == 0) {
      VaFn<void (*)(void*)>(0x040812c0ULL)(tr_ptr);
    }
    return;
  }
  WhoZero(bs, sizeof(*bs));
  bs->ref_count                 = 1U;
  bs->polymorphic_invoke        = base + kVaSendRespBindInvoke;
  bs->destructor                = base + kVaSendRespBindDtor;
  bs->query_cancellation_traits = base + kVaBindCancelUnretained;
  bs->method_ptr                = reinterpret_cast<uintptr_t>(&PickerActionThunk);
  bs->server_wrapper            = sw;
  bs->conn_id                   = conn_id;
  InitLibcxxStr8(&bs->body, payload, payload_len);

  struct Loc {
    const char* fn;
    const char* file;
    int32_t line;
    uint32_t pad;
    const void* pc;
  } loc;
  VaFn<void (*)(void*, const char*, const char*, int)>(kVaLocationInit)(
      &loc, "WhoPickerReady", "who_native.cc", 1);
  using PostDelayedFn = bool (*)(void*, const void*, void*, uint64_t);
  LoadAt<PostDelayedFn>(LoadAt<const void*>(tr_ptr, 0), 0x00)(tr_ptr, &loc, bs, delay_us);
  if (__atomic_sub_fetch(reinterpret_cast<int32_t*>(static_cast<uint8_t*>(tr_ptr) + 8), 1, __ATOMIC_ACQ_REL) == 0) {
    VaFn<void (*)(void*)>(0x040812c0ULL)(tr_ptr);
  }
}

static void HandleOpen(void* handler, int32_t conn_id, const char* query, size_t qlen) {
  static char buf[2048];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  char prof_q[512];
  if (!GetQueryParam(query, qlen, "profile", prof_q, sizeof(prof_q)) || prof_q[0] == '\0') {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profile gerekli\"}");
    SendHttpJson(handler, conn_id, 400, jb.data, jb.len);
    return;
  }
  void* storage = GetProfileStorage();
  if (!storage) {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profile_manager_unavailable\"}");
    SendHttpJson(handler, conn_id, 500, jb.data, jb.len);
    return;
  }
  char found_path[1024];
  void* entry = FindEntry(storage, prof_q, strlen(prof_q), found_path, sizeof(found_path));
  if (!entry) {
    JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profil_bulunamadi\"}");
    SendHttpJson(handler, conn_id, 404, jb.data, jb.len);
    return;
  }

  EnsureNativePicker();
  if (PickerFlowReady()) {
    ExecuteOpenPath(handler, conn_id, found_path);
    return;
  }
  char payload[1152];
  int n = snprintf(payload, sizeof(payload), "O|60|%llx|%s",
                   static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(handler)), found_path);
  if (n > 0) {
    PostPickerActionDelayed(handler, conn_id, payload, static_cast<size_t>(n), 25000ULL);
  }
}

static uint64_t HashPath(const char* s, size_t n) {
  uint64_t h = 14695981039346656037ULL;
  for (size_t i = 0; i < n; ++i) {
    h ^= static_cast<uint8_t>(s[i]);
    h *= 1099511628211ULL;
  }
  return h;
}

static constexpr size_t kMaxSnapshotHashes = 128;

struct CreateReplyCtx {
  void* handler;
  int32_t conn_id;
  uint32_t prev_count;
  uint64_t prev_hashes[kMaxSnapshotHashes];
  char desired_name[512];
};

static void* FindNewEntryByHashDiff(void* storage, const CreateReplyCtx* ctx,
                                    char* out_path, size_t out_path_cap) {
  VecEntries vec = {nullptr, nullptr, nullptr};
  VaFn<void (*)(void*, void*)>(kVaPasGetAllSorted)(&vec, storage);
  void* found = nullptr;
  for (void** it = vec.begin; it && it < vec.end; ++it) {
    void* e = *it;
    if (!e) continue;
    uint8_t fp_buf[32];
    WhoZero(fp_buf, sizeof(fp_buf));
    VaFn<void (*)(void*, void*)>(kVaEntryGetPath)(fp_buf, e);
    const char* p_ptr = nullptr;
    size_t p_len = 0;
    ReadUtf8Str(fp_buf, &p_ptr, &p_len);
    uint64_t h = HashPath(p_ptr, p_len);
    bool existed = false;
    for (uint32_t i = 0; i < ctx->prev_count; ++i) {
      if (ctx->prev_hashes[i] == h) {
        existed = true;
        break;
      }
    }
    if (!existed) {
      size_t cp = (p_len < out_path_cap - 1) ? p_len : (out_path_cap - 1);
      memcpy(out_path, p_ptr, cp);
      out_path[cp] = '\0';
      found = e;
      VaFn<void (*)(void*)>(kVaFilePathDtor)(fp_buf);
      break;
    }
    VaFn<void (*)(void*)>(kVaFilePathDtor)(fp_buf);
  }
  FreeVecEntries(&vec);
  return found;
}

static void OnLocalProfileCreated(void* raw_ctx, uint8_t /*is_hidden*/, void* profile) {
  auto* ctx = static_cast<CreateReplyCtx*>(raw_ctx);
  if (!ctx) return;
  static char buf[2048];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  if (!profile) {
    JbPutCStr(&jb, "{\"ok\":false,\"native\":true,\"error\":\"create_failed\"}");
    SendHttpJson(ctx->handler, ctx->conn_id, 500, jb.data, jb.len);
    VaFn<void (*)(void*, size_t)>(kVaPaDeleteSized)(ctx, sizeof(*ctx));
    return;
  }

  void* storage = GetProfileStorage();
  char found_path[1024];
  found_path[0] = '\0';
  char final_name[512];
  final_name[0] = '\0';
  size_t final_name_len = 0;
  if (storage) {
    void* entry = FindNewEntryByHashDiff(storage, ctx, found_path, sizeof(found_path));
    if (!entry && ctx->desired_name[0] != '\0') {
      entry = FindEntry(storage, ctx->desired_name, strlen(ctx->desired_name), found_path, sizeof(found_path));
    }
    if (entry) {
      if (ctx->desired_name[0] != '\0') {
        LibcxxStr n16;
        Utf8ToLibcxxU16(&n16, ctx->desired_name, strlen(ctx->desired_name));
        VaFn<void (*)(void*, const void*, int)>(kVaEntrySetLocalName)(entry, &n16, 0);
        FreeLibcxxStr16(&n16);
      }
      LibcxxStr got16;
      WhoZero(&got16, sizeof(got16));
      VaFn<void (*)(void*, void*)>(kVaEntryGetLocalName)(&got16, entry);
      const uint16_t* gu = nullptr;
      size_t gulen = 0;
      ReadUtf16Str(&got16, &gu, &gulen);
      final_name_len = Utf16ToUtf8(gu, gulen, final_name, sizeof(final_name));
      FreeLibcxxStr16(&got16);
    }
  }
  const char* d_ptr = nullptr;
  size_t d_len = 0;
  Basename(found_path, strlen(found_path), &d_ptr, &d_len);

  JbPutCStr(&jb, "{\"ok\":true,\"native\":true,\"mode\":\"local\",\"directory\":");
  JbPutJsonStr(&jb, d_ptr, d_len);
  JbPutCStr(&jb, ",\"profilePath\":");
  JbPutJsonStr(&jb, found_path, strlen(found_path));
  JbPutCStr(&jb, ",\"name\":");
  JbPutJsonStr(&jb, final_name, final_name_len);
  JbPutCStr(&jb, "}");
  SendHttpJson(ctx->handler, ctx->conn_id, 200, jb.data, jb.len);
  VaFn<void (*)(void*, size_t)>(kVaPaDeleteSized)(ctx, sizeof(*ctx));
}

static void HandleCreate(void* handler, int32_t conn_id, const char* query, size_t qlen) {
  static char buf[2048];
  JsonBuf jb;
  JbInit(&jb, buf, sizeof(buf));
  char mode[64];
  char name[512];
  if (!GetQueryParam(query, qlen, "mode", mode, sizeof(mode)) || mode[0] == '\0') {
    mode[0] = 'l'; mode[1] = 'o'; mode[2] = 'c'; mode[3] = 'a'; mode[4] = 'l'; mode[5] = '\0';
  }
  GetQueryParam(query, qlen, "name", name, sizeof(name));

  if (AsciiEqFold(mode, strlen(mode), "local", 5)) {
    void* storage = GetProfileStorage();
    if (!storage) {
      JbPutCStr(&jb, "{\"ok\":false,\"error\":\"profile_manager_unavailable\"}");
      SendHttpJson(handler, conn_id, 500, jb.data, jb.len);
      return;
    }
    LibcxxStr u16;
    if (name[0] != '\0') {
      Utf8ToLibcxxU16(&u16, name, strlen(name));
    } else {
      memset(&u16, 0, sizeof(u16));
      VaFn<void (*)(void*, void*)>(kVaGetDefaultProfileName)(&u16, storage);
    }
    size_t icon = VaFn<size_t (*)()>(kVaGetDefaultAvatarIcon)();

    auto* ctx = static_cast<CreateReplyCtx*>(VaFn<void* (*)(size_t)>(kVaPaNew)(sizeof(CreateReplyCtx)));
    if (!ctx) {
      FreeLibcxxStr16(&u16);
      JbPutCStr(&jb, "{\"ok\":false,\"error\":\"oom\"}");
      SendHttpJson(handler, conn_id, 500, jb.data, jb.len);
      return;
    }
    WhoZero(ctx, sizeof(*ctx));
    ctx->handler = handler;
    ctx->conn_id = conn_id;
    size_t nlen = strlen(name);
    if (nlen >= sizeof(ctx->desired_name)) nlen = sizeof(ctx->desired_name) - 1;
    memcpy(ctx->desired_name, name, nlen);
    ctx->desired_name[nlen] = '\0';

    {
      VecEntries snap = {nullptr, nullptr, nullptr};
      VaFn<void (*)(void*, void*)>(kVaPasGetAllSorted)(&snap, storage);
      for (void** it = snap.begin; it && it < snap.end && ctx->prev_count < kMaxSnapshotHashes; ++it) {
        if (!*it) continue;
        uint8_t fp_buf[32];
        WhoZero(fp_buf, sizeof(fp_buf));
        VaFn<void (*)(void*, void*)>(kVaEntryGetPath)(fp_buf, *it);
        const char* p_ptr = nullptr;
        size_t p_len = 0;
        ReadUtf8Str(fp_buf, &p_ptr, &p_len);
        ctx->prev_hashes[ctx->prev_count++] = HashPath(p_ptr, p_len);
        VaFn<void (*)(void*)>(kVaFilePathDtor)(fp_buf);
      }
      FreeVecEntries(&snap);
    }

    struct alignas(8) CbState {
      uint32_t ref_count;
      uint32_t pad0;
      uintptr_t invoke;
      uintptr_t dtor;
      uintptr_t query;
      uintptr_t fn;
      void* bound_ctx;
      uint8_t arg;
      uint8_t pad[7];
    };
    const uintptr_t base = PieBase();
    auto* cb = static_cast<CbState*>(VaFn<void* (*)(size_t)>(kVaPaNew)(sizeof(CbState)));
    cb->ref_count = 1U;
    cb->pad0      = 0U;
    cb->invoke    = base + kVaCallback1InvokeJt;
    cb->dtor      = base + kVaCallback1Dtor;
    cb->query     = base + kVaBindCancelUnretained;
    cb->fn        = reinterpret_cast<uintptr_t>(&OnLocalProfileCreated);
    cb->bound_ctx = ctx;
    cb->arg       = 0;

    // is_hidden=0, is_ephemeral=0 -> kalıcı yerel profil, anında listede görünür!
    VaFn<void (*)(const void*, size_t, int, void*, void*)>(kVaPmCreateMultiProfileAsync)(
        &u16, icon, 0, cb, nullptr);
    FreeLibcxxStr16(&u16);
    return;
  }

  if (AsciiEqFold(mode, strlen(mode), "signin", 6) ||
      AsciiEqFold(mode, strlen(mode), "create_account", 14)) {
    bool is_signup = AsciiEqFold(mode, strlen(mode), "create_account", 14);
    EnsureNativePicker();
    if (PickerFlowReady()) {
      ExecuteSignin(handler, conn_id, is_signup ? "create_account" : "signin");
      return;
    }
    char payload[128];
    int n = snprintf(payload, sizeof(payload), "%c|60|%llx|",
                     is_signup ? 'C' : 'S',
                     static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(handler)));
    if (n > 0) {
      PostPickerActionDelayed(handler, conn_id, payload, static_cast<size_t>(n), 25000ULL);
    }
    return;
  }

  JbPutCStr(&jb, "{\"ok\":false,\"error\":\"gecersiz_mode\"}");
  SendHttpJson(handler, conn_id, 400, jb.data, jb.len);
}

}  // namespace

extern "C" int who_build_signin_url(void* out_gurl, void* /*provider*/) {
  WhoInitGot();
  if (!out_gurl || g_want_signup == 0U) return 0;
  g_want_signup = 0U;
  static const char kSignupUrl[] = "https://accounts.google.com/signup";
  VaFn<void (*)(void*, const char*, size_t)>(kVaGurlCtorStrView)(
      out_gurl, kSignupUrl, sizeof(kSignupUrl) - 1);
  return 1;
}

extern "C" int who_on_json_request(void* handler, int32_t conn_id, const void* info) {
  WhoInitGot();
  if (!handler || !info) return 0;
  // info->path (std::string) ofseti = 0x38 (0x533a0f1'de ölçüldü)
  const char* path = nullptr;
  size_t plen = 0;
  ReadUtf8Str(static_cast<const uint8_t*>(info) + 0x38, &path, &plen);

  static const char kPrefix[] = "/json/who/";
  constexpr size_t kPrefixLen = sizeof(kPrefix) - 1;
  if (plen < kPrefixLen || memcmp(path, kPrefix, kPrefixLen) != 0) {
    return 0;  // Normal /json/* -> orijinal OnJsonRequest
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

  if (cmd_len == 4 && memcmp(rest, "list", 4) == 0) {
    HandleList(handler, conn_id);
  } else if (cmd_len == 6 && memcmp(rest, "rename", 6) == 0) {
    HandleRename(handler, conn_id, query, qlen);
  } else if (cmd_len == 4 && memcmp(rest, "open", 4) == 0) {
    HandleOpen(handler, conn_id, query, qlen);
  } else if (cmd_len == 6 && memcmp(rest, "create", 6) == 0) {
    HandleCreate(handler, conn_id, query, qlen);
  } else if (cmd_len == 6 && memcmp(rest, "picker", 6) == 0) {
    HandlePicker(handler, conn_id);
  } else {
    static const char kErr[] = "{\"ok\":false,\"error\":\"bilinmeyen_who_komutu\"}";
    SendHttpJson(handler, conn_id, 404, kErr, sizeof(kErr) - 1);
  }
  return 1;
}
