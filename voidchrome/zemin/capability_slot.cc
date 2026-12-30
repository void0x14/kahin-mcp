#include "zemin_internal.h"

// ============================================================================
// Direct Internal Capability Slot (Default Production Build: Clean Empty Slot)
// Zero plugin/extension/vtable ABI. Compiled directly into the VoidChrome ELF.
// For live neutral verification (Scenarios 5a-5f), pass `--capability-src` to
// `ctl.py` to compile an isolated probe slot into `/tmp/zemin-work/chrome.probe`
// without placing any test harness into the repository.
// ============================================================================

extern "C" {

bool zemin_fast_prefilter(const ZeminDocView* doc) {
  (void)doc;
  return false;
}

void zemin_eval_condition(const ZeminDocView* doc, ZeminCondResultFn cb, void* cb_ctx) {
  (void)doc;
  if (cb) {
    cb(cb_ctx, false);
  }
}

ZeminCapResult zemin_run_capability(ZeminExecCtx* ctx) {
  (void)ctx;
  return ZEMIN_CAP_OK;
}

uint32_t zemin_capability_timeout_ms(void) {
  return ZEMIN_DEFAULT_TIMEOUT_MS;
}

uint32_t zemin_quiesce_settle_ms(void) {
  return ZEMIN_DEFAULT_QUIESCE_SETTLE_MS;
}

}  // extern "C"
