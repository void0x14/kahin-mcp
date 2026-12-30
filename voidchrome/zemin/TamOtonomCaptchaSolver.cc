// ============================================================================
// TamOtonomCaptchaSolver.cc
// VoidChrome zemin yerel yeteneği: TamOtonomCaptchaSolver
//
// Sayfaya HİÇ JS basmaz. Yalnız tarayıcı-taraflı çerçeve ağacı (geometri) ve
// gerçek fare olayı. Koşul kapısı tek satırlık sorgu; hiçbir global, listener,
// sentetik event, el.click() veya sağlayıcı API çağrısı yok.
// ============================================================================
#include "zemin_internal.h"
#include "syms_lifecycle.h"

namespace {

static const char kCapName[] = "TamOtonomCaptchaSolver";

static constexpr uint32_t kCondSlots = 64U;
static constexpr uint32_t kCondJsTimeoutMs = 5000U;
static constexpr uint32_t kCapabilityTimeoutMs = 20000U;
static constexpr uint32_t kQuiesceSettleMs = 400U;
static constexpr uint32_t kPollIntervalMs = 250U;
static constexpr uint32_t kClickDelayMs = 700U;   // kutu açılır açılmaz tıkla, kaçırırsan 0.7 sn sonra tekrar

// Belge koşulu: sayfada sağlayıcı göstergesi var mı? (tek sorgu, ağır tarama yok)
static const char kDetectJs[] = R"CAPJS((function(){try{
if(document.querySelector('.cf-turnstile,textarea[name="cf-turnstile-response"],input[name="cf-turnstile-response"],iframe[src*="challenges.cloudflare.com"],iframe[src*="hcaptcha.com"],iframe[src*="recaptcha"]'))return 'hit';
if(typeof window._cf_chl_opt==='object'&&window._cf_chl_opt)return 'turnstile';
return '';
}catch(e){return ''}})())CAPJS";

static void ZeroMem(void* p, size_t n) {
  uint8_t* b = static_cast<uint8_t*>(p);
  for (size_t i = 0; i < n; ++i) b[i] = 0U;
}

static char CharLower(char c) {
  return (c >= 'A' && c <= 'Z') ? static_cast<char>(c - 'A' + 'a') : c;
}

static bool StrContainsCi(const char* hay, const char* needle) {
  if (!hay || !needle) return false;
  if (needle[0] == 0) return true;
  for (size_t i = 0; hay[i] != 0; ++i) {
    size_t j = 0U;
    while (needle[j] != 0 && hay[i + j] != 0) {
      if (CharLower(hay[i + j]) != CharLower(needle[j])) break;
      ++j;
    }
    if (needle[j] == 0) return true;
  }
  return false;
}

static float JitterF(int32_t amp, uint32_t salt) {
  if (amp <= 0) return 0.0f;
  uint32_t h = salt * 2654435761U + 0x9e3779b9U;
  h ^= h >> 13;
  h *= 0x5bd1e995U;
  h ^= h >> 15;
  int32_t r = static_cast<int32_t>(h % static_cast<uint32_t>(2 * amp + 1)) - amp;
  return static_cast<float>(r);
}

// İnsan benzeri yaklaşma + bas/bırak (gerçek fare olayı).
static bool HumanClickAt(ZeminExecCtx* ctx, int32_t x, int32_t y, uint32_t salt) {
  const int steps = 7 + static_cast<int>(salt % 4U);
  const float sx = static_cast<float>(x) - 110.0f - static_cast<float>(salt % 45U);
  const float sy = static_cast<float>(y) - 60.0f - static_cast<float>((salt * 7U) % 35U);
  for (int i = 1; i <= steps; ++i) {
    float t = static_cast<float>(i) / static_cast<float>(steps);
    float e = t * t * (3.0f - 2.0f * t);
    float px = sx + (static_cast<float>(x) - sx) * e + JitterF(2, salt + static_cast<uint32_t>(i) * 17U);
    float py = sy + (static_cast<float>(y) - sy) * e + JitterF(2, salt + static_cast<uint32_t>(i) * 31U);
    if (zemin_exec_mouse_event(ctx, ZEMIN_MOUSE_MOVE, px, py, 0, 0.0f, 0.0f) != 0) return false;
    if (zemin_wait_cancel_or_timeout_ms(ctx, 12U + (salt + static_cast<uint32_t>(i) * 7U) % 13U)) return false;
  }
  float fx = static_cast<float>(x) + JitterF(1, salt + 91U);
  float fy = static_cast<float>(y) + JitterF(1, salt + 57U);
  if (zemin_exec_mouse_event(ctx, ZEMIN_MOUSE_MOVE, fx, fy, 0, 0.0f, 0.0f) != 0) return false;
  if (zemin_wait_cancel_or_timeout_ms(ctx, 6U + (salt * 13U) % 18U)) return false;
  if (zemin_exec_mouse_event(ctx, ZEMIN_MOUSE_DOWN, fx, fy, 1, 0.0f, 0.0f) != 0) return false;
  if (zemin_wait_cancel_or_timeout_ms(ctx, 55U + (salt * 5U) % 55U)) return false;
  if (zemin_exec_mouse_event(ctx, ZEMIN_MOUSE_UP, fx, fy, 1, 0.0f, 0.0f) != 0) return false;
  return true;
}

// Sağlayıcı widget çerçevesi: kapalı shadow root içinde durur, sayfa DOM'u
// görmez; çerçeve ağacı görür. Nokta pencere dikdörtgeninden türetilir.
static bool FindWidgetPoint(ZeminExecCtx* ctx, int32_t* out_x, int32_t* out_y, const char** out_url) {
  ZeminFrameDesc frames[16];
  int n = zemin_exec_collect_frames(ctx, frames, 16);
  for (int i = 0; i < n; ++i) {
    const ZeminFrameDesc& f = frames[i];
    if (f.is_main_frame || !f.rfh) continue;
    if (f.view_w < 40 || f.view_h < 20) continue;
    bool cf = StrContainsCi(f.url, "challenges.cloudflare.com") || StrContainsCi(f.url, "turnstile");
    bool hc = StrContainsCi(f.url, "hcaptcha.com");
    bool rc = StrContainsCi(f.url, "recaptcha");
    if (!cf && !hc && !rc) continue;
    if (StrContainsCi(f.url, "frame=challenge") || StrContainsCi(f.url, "bframe")) continue;
    int32_t rx = (f.view_w >= 120) ? (cf ? 20 : 26) : f.view_w / 2;
    *out_x = f.view_x + rx;
    *out_y = f.view_y + f.view_h / 2;
    if (out_url) *out_url = f.url;
    return true;
  }
  return false;
}

// ----------------------------------------------------------------------------
// Koşul JS'i geri dönüş yuvaları
// ----------------------------------------------------------------------------
struct CondSlot {
  uint32_t in_use;
  uint32_t done;
  uint32_t gen;
  ZeminCondResultFn cb;
  void* cb_ctx;
};

static uint32_t g_cond_lock = 0U;
static uint32_t g_cond_gen = 1U;
static CondSlot g_cond_slots[kCondSlots];

static int CondSlotAlloc(ZeminCondResultFn cb, void* cb_ctx, uint32_t* out_gen) {
  int found = -1;
  zemin_spin_lock(&g_cond_lock);
  for (uint32_t i = 0U; i < kCondSlots; ++i) {
    if (g_cond_slots[i].in_use == 0U) {
      g_cond_slots[i].in_use = 1U;
      g_cond_slots[i].done = 0U;
      g_cond_slots[i].gen = g_cond_gen++;
      if (g_cond_gen == 0U) g_cond_gen = 1U;
      g_cond_slots[i].cb = cb;
      g_cond_slots[i].cb_ctx = cb_ctx;
      *out_gen = g_cond_slots[i].gen;
      found = static_cast<int>(i);
      break;
    }
  }
  zemin_spin_unlock(&g_cond_lock);
  return found;
}

static bool CondSlotTake(uint32_t idx, uint32_t gen, ZeminCondResultFn* out_cb, void** out_ctx) {
  if (idx >= kCondSlots) return false;
  bool ok = false;
  zemin_spin_lock(&g_cond_lock);
  CondSlot& s = g_cond_slots[idx];
  if (s.in_use != 0U && s.done == 0U && s.gen == gen) {
    s.done = 1U;
    s.in_use = 0U;
    *out_cb = s.cb;
    *out_ctx = s.cb_ctx;
    s.cb = nullptr;
    s.cb_ctx = nullptr;
    ok = true;
  }
  zemin_spin_unlock(&g_cond_lock);
  return ok;
}

static void* PackCondToken(uint32_t idx, uint32_t gen) {
  uintptr_t v = (static_cast<uintptr_t>(gen) << 8) | static_cast<uintptr_t>(idx & 0xffU);
  return reinterpret_cast<void*>(v);
}

static void UnpackCondToken(void* raw, uint32_t* idx, uint32_t* gen) {
  uintptr_t v = reinterpret_cast<uintptr_t>(raw);
  *idx = static_cast<uint32_t>(v & 0xffU);
  *gen = static_cast<uint32_t>(v >> 8);
}

static void OnCondJsDone(void* raw, int status, const char* out, size_t len) {
  uint32_t idx = 0U;
  uint32_t gen = 0U;
  UnpackCondToken(raw, &idx, &gen);
  ZeminCondResultFn cb = nullptr;
  void* ctx = nullptr;
  if (!CondSlotTake(idx, gen, &cb, &ctx)) return;
  bool matched = (status == 0 && out != nullptr && len > 0U && out[0] != 0);
  if (cb) cb(ctx, matched);
}

static void OnCondTimeout(void* raw) {
  uint32_t idx = 0U;
  uint32_t gen = 0U;
  UnpackCondToken(raw, &idx, &gen);
  ZeminCondResultFn cb = nullptr;
  void* ctx = nullptr;
  if (!CondSlotTake(idx, gen, &cb, &ctx)) return;
  zemin_tracef("component=%s event=COND_JS_TIMEOUT", kCapName);
  if (cb) cb(ctx, false);
}

}  // namespace

extern "C" {

const char* zemin_capability_name(void) {
  return kCapName;
}

bool zemin_fast_prefilter(const ZeminDocView* doc) {
  if (!doc || !doc->web_contents || !doc->url) return false;
  return zemin_str_starts_with(doc->url, "http://") || zemin_str_starts_with(doc->url, "https://");
}

void zemin_eval_condition(const ZeminDocView* doc, ZeminCondResultFn cb, void* cb_ctx) {
  if (!cb) return;
  if (!doc || !doc->web_contents || !doc->primary_main_rfh) {
    cb(cb_ctx, false);
    return;
  }
  uint32_t gen = 0U;
  int idx = CondSlotAlloc(cb, cb_ctx, &gen);
  if (idx < 0) {
    cb(cb_ctx, false);
    return;
  }
  void* tok = PackCondToken(static_cast<uint32_t>(idx), gen);
  if (!zemin_cap_eval_js_ui(doc->web_contents, doc->primary_main_rfh, kDetectJs,
                             sizeof(kDetectJs) - 1U, &OnCondJsDone, tok)) {
    ZeminCondResultFn c2 = nullptr;
    void* x2 = nullptr;
    if (CondSlotTake(static_cast<uint32_t>(idx), gen, &c2, &x2) && c2) c2(x2, false);
    return;
  }
  zemin_bridge_post_ui_delayed_task(&OnCondTimeout, tok, kCondJsTimeoutMs);
}

// Zemin iş havuzu: yalnız çerçeve geometrisi + gerçek fare olayı.
ZeminCapResult zemin_run_capability(ZeminExecCtx* ctx) {
  if (!ctx || !ctx->web_contents) return ZEMIN_CAP_ERROR;
  const uint32_t attempt = ctx->attempt_number ? static_cast<uint32_t>(ctx->attempt_number) : 1U;
  zemin_tracef("component=%s event=ACTIVATE attempt=%u url=%s", kCapName, attempt, ctx->initial_url);

  uint32_t clicks = 0U;
  uint64_t last_click_ns = 0ULL;
  (void)0;

  for (;;) {
    if (zemin_is_cancelled(ctx)) {
      zemin_tracef("component=%s event=RESULT attempt=%u code=CANCELLED", kCapName, attempt);
      return ZEMIN_CAP_CANCELLED;
    }
    const uint64_t now = zemin_now_ns();
    const bool retry_ready = (clicks == 0U) ||
        ((now - last_click_ns) > static_cast<uint64_t>(kClickDelayMs) * 1000000ULL);
    if (retry_ready) {
      int32_t px = 0;
      int32_t py = 0;
      const char* wurl = nullptr;
      if (FindWidgetPoint(ctx, &px, &py, &wurl)) {
        const uint32_t salt = static_cast<uint32_t>(clicks) * 977U + static_cast<uint32_t>(now & 0xffffU);
        zemin_tracef("component=%s event=%s attempt=%u x=%d y=%d",
                      kCapName, (clicks == 0U) ? "CLICK" : "CLICK_RETRY", attempt, px, py);
        if (HumanClickAt(ctx, px, py, salt)) {
          clicks += 1U;
          last_click_ns = now;
        }
      }
    }
    if (zemin_wait_cancel_or_timeout_ms(ctx, kPollIntervalMs)) {
      zemin_tracef("component=%s event=RESULT attempt=%u code=%s clicks=%u", kCapName, attempt,
                    zemin_is_cancelled(ctx) ? "CANCELLED_OR_TIMEOUT" : "INCONCLUSIVE", clicks);
      return zemin_is_cancelled(ctx) ? ZEMIN_CAP_CANCELLED : ZEMIN_CAP_INCONCLUSIVE;
    }
  }
}

uint32_t zemin_capability_timeout_ms(void) {
  return kCapabilityTimeoutMs;
}

uint32_t zemin_quiesce_settle_ms(void) {
  return kQuiesceSettleMs;
}

}  // extern "C"
