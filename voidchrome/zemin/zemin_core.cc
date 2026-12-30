#include "zemin_internal.h"

namespace {

// ============================================================================
// Fixed .bss Ledger Tables (Zero Dynamic Heap Allocations at Idle)
// ============================================================================
struct ZeminDocSlot {
  uint8_t        in_use;
  uint8_t        state;                 // ZeminDocState
  uint8_t        attempts_used;         // 0, 1, or 2
  uint8_t        cond_latched_true;     // 1 after TAMAM until condition == false
  uint8_t        cond_inflight;         // 1 while zemin_eval_condition callback pending
  uint8_t        cond_recheck_pending;  // 1 if mutation arrived while cond_inflight
  uint8_t        quiesce_armed;         // 1 while one-shot settle check is active
  uint8_t        dom_ready_seen;        // 1 once DOM_READY or LOAD seen on this doc
  uint32_t       pending_ev_kind;
  void*          web_contents;
  int64_t        navigation_id;
  uint64_t       doc_gen;
  uint64_t       quiesce_gen;
  uint64_t       last_activity_ns;
  uint32_t       cond_dom_checks;
  uint32_t       cap_calls;
  ZeminExecSlot* active_exec;
  char           url[ZEMIN_URL_CAP];
};

static constexpr uint64_t kGenMask = 0x00ffffffffffffffULL;

static uint32_t      g_exec_pool_lock = 0;
static uint64_t      g_next_doc_gen   = 1;
static uint64_t      g_next_exec_gen  = 1;
static ZeminDocSlot  g_docs[ZEMIN_MAX_DOCS];
static ZeminExecSlot g_exec_slots[ZEMIN_MAX_EXEC_SLOTS];

static inline void* PackSlotGen(uint32_t idx, uint64_t gen) {
  uintptr_t v = ((gen & kGenMask) << 8U) | (static_cast<uintptr_t>(idx) & 0xffU);
  return reinterpret_cast<void*>(v);
}

static inline void UnpackSlotGen(void* token, uint32_t* out_idx, uint64_t* out_gen) {
  uintptr_t v = reinterpret_cast<uintptr_t>(token);
  *out_idx    = static_cast<uint32_t>(v & 0xffU);
  *out_gen    = static_cast<uint64_t>(v >> 8U);
}

static ZeminDocSlot* FindDocSlotOnUI(void* wc, uint32_t* out_idx = nullptr) {
  if (!wc) return nullptr;
  for (uint32_t i = 0; i < ZEMIN_MAX_DOCS; ++i) {
    if (g_docs[i].in_use && g_docs[i].web_contents == wc) {
      if (out_idx) *out_idx = i;
      return &g_docs[i];
    }
  }
  return nullptr;
}

static ZeminDocSlot* EnsureDocSlotOnUI(void* wc, uint32_t* out_idx = nullptr) {
  ZeminDocSlot* existing = FindDocSlotOnUI(wc, out_idx);
  if (existing) return existing;

  // Prefer unused slot; otherwise recycle an idle non-active slot
  int32_t candidate = -1;
  for (uint32_t i = 0; i < ZEMIN_MAX_DOCS; ++i) {
    if (!g_docs[i].in_use) {
      candidate = static_cast<int32_t>(i);
      break;
    }
  }
  if (candidate < 0) {
    for (uint32_t i = 0; i < ZEMIN_MAX_DOCS; ++i) {
      if (g_docs[i].active_exec == nullptr &&
          g_docs[i].state != ZEMIN_STATE_CALISIYOR_1 &&
          g_docs[i].state != ZEMIN_STATE_CALISIYOR_2) {
        candidate = static_cast<int32_t>(i);
        break;
      }
    }
  }
  if (candidate < 0) return nullptr;

  ZeminDocSlot* s = &g_docs[candidate];
  uint8_t* raw = reinterpret_cast<uint8_t*>(s);
  for (size_t b = 0; b < sizeof(ZeminDocSlot); ++b) raw[b] = 0;
  s->in_use           = 1U;
  s->state            = ZEMIN_STATE_BOS;
  s->web_contents     = wc;
  s->doc_gen          = g_next_doc_gen++;
  s->quiesce_gen      = 1ULL;
  s->last_activity_ns = zemin_now_ns();
  if (out_idx) *out_idx = static_cast<uint32_t>(candidate);
  return s;
}

static ZeminExecSlot* AllocExecSlot() {
  zemin_spin_lock(&g_exec_pool_lock);
  ZeminExecSlot* found = nullptr;
  for (uint32_t i = 0; i < ZEMIN_MAX_EXEC_SLOTS; ++i) {
    if (__atomic_load_n(&g_exec_slots[i].in_use, __ATOMIC_ACQUIRE) == 0U) {
      found = &g_exec_slots[i];
      uint8_t* raw = reinterpret_cast<uint8_t*>(found);
      for (size_t b = 0; b < sizeof(ZeminExecSlot); ++b) raw[b] = 0;
      found->exec_gen = g_next_exec_gen++;
      __atomic_store_n(&found->in_use, 1U, __ATOMIC_RELEASE);
      break;
    }
  }
  zemin_spin_unlock(&g_exec_pool_lock);
  return found;
}

static uint32_t ExecSlotIndex(const ZeminExecSlot* exec) {
  return static_cast<uint32_t>(exec - &g_exec_slots[0]);
}

static void TransitionStateOnUI(ZeminDocSlot* doc, uint8_t new_state, const char* reason) {
  uint8_t old_state = doc->state;
  doc->state        = new_state;
  zemin_tracef(
      "event=STATE_TRANSITION wc=%p nav=%lld from=%s to=%s reason=%s "
      "attempts=%u latched=%u cond_checks=%u cap_calls=%u",
      doc->web_contents, static_cast<long long>(doc->navigation_id),
      zemin_state_name(old_state), zemin_state_name(new_state), reason ? reason : "",
      doc->attempts_used, doc->cond_latched_true, doc->cond_dom_checks, doc->cap_calls);
}

static void DetachAndCancelExecOnUI(ZeminDocSlot* doc,
                                    const char* reason,
                                    bool wc_destroying) {
  ZeminExecSlot* exec = doc->active_exec;
  if (!exec) return;
  doc->active_exec = nullptr;

  zemin_tracef("event=EXEC_CANCEL wc=%p nav=%lld attempt=%u reason=%s",
               doc->web_contents, static_cast<long long>(doc->navigation_id),
               exec->attempt_number, reason ? reason : "CANCEL");

  // Release UI-bound leases immediately while WebContentsImpl* is still valid on UI thread
  zemin_scope_release_ui_leases_on_ui(exec, /*count_as_leak=*/false, wc_destroying);

  __atomic_store_n(&exec->cancelled_external, 1U, __ATOMIC_RELEASE);
  __atomic_store_n(&exec->cancel_requested, 1U, __ATOMIC_RELEASE);

  zemin_spin_lock(&exec->state_lock);
  exec->web_contents = nullptr;
  exec->detached     = 1U;
  bool can_free_now  = (exec->worker_done != 0U);
  zemin_spin_unlock(&exec->state_lock);

  zemin_async_wake_waiter(exec);

  if (can_free_now) {
    zemin_tracef(
        "event=SCOPE_CLOSE wc=%p nav=%lld attempt=%u cap_result=%d "
        "total_allocs=%u forced_reclaimed=%u open_after=%u open_bytes_after=%llu peak_bytes=%llu",
        doc->web_contents, static_cast<long long>(exec->navigation_id),
        exec->attempt_number, exec->cap_result, exec->scope.total_alloc_count,
        exec->scope.forced_reclaim_count, exec->scope.open_count,
        static_cast<unsigned long long>(exec->scope.open_mmap_bytes),
        static_cast<unsigned long long>(exec->scope.peak_mmap_bytes));
    __atomic_store_n(&exec->in_use, 0U, __ATOMIC_RELEASE);
  }
}

// Forward declarations
static void TriggerConditionCheckOnUI(ZeminDocSlot* doc, uint32_t doc_idx, uint32_t ev_kind);
static void ArmQuiesceIfNeededOnUI(ZeminDocSlot* doc, uint32_t doc_idx);
static void OnExecFinishedOnUI(void* packed_exec);

static void OnQuiesceTickOnUI(void* packed_doc) {
  uint32_t idx = 0;
  uint64_t qgen = 0;
  UnpackSlotGen(packed_doc, &idx, &qgen);
  if (idx >= ZEMIN_MAX_DOCS) return;

  ZeminDocSlot* doc = &g_docs[idx];
  if (!doc->in_use || !doc->quiesce_armed ||
      doc->state != ZEMIN_STATE_BEKLE_SAKINLESME ||
      (doc->quiesce_gen & kGenMask) != qgen) {
    return;
  }

  uint32_t settle_ms = zemin_quiesce_settle_ms();
  if (settle_ms == 0) settle_ms = ZEMIN_DEFAULT_QUIESCE_SETTLE_MS;
  uint64_t settle_ns = static_cast<uint64_t>(settle_ms) * 1000000ULL;
  uint64_t now       = zemin_now_ns();
  bool still_loading = zemin_bridge_is_loading(doc->web_contents);

  if (still_loading || (now > doc->last_activity_ns && (now - doc->last_activity_ns) < settle_ns)) {
    uint32_t wait_ms = settle_ms;
    if (!still_loading && now > doc->last_activity_ns) {
      uint64_t rem_ns = settle_ns - (now - doc->last_activity_ns);
      wait_ms = static_cast<uint32_t>((rem_ns + 999999ULL) / 1000000ULL);
      if (wait_ms < 25U) wait_ms = 25U;
    }
    doc->quiesce_gen += 1ULL;
    zemin_bridge_post_ui_delayed_task(&OnQuiesceTickOnUI,
                                      PackSlotGen(idx, doc->quiesce_gen), wait_ms);
    return;
  }

  // Page has settled with zero new mutations/loads for the full settle window!
  doc->quiesce_armed = 0U;
  zemin_core_on_lifecycle(doc->web_contents, ZEMIN_EV_MUTATION_QUIESCE);
}

static void ArmQuiesceIfNeededOnUI(ZeminDocSlot* doc, uint32_t doc_idx) {
  if (doc->state != ZEMIN_STATE_BEKLE_SAKINLESME) return;
  if (doc->quiesce_armed) return;  // Single in-flight one-shot task already armed

  uint32_t settle_ms = zemin_quiesce_settle_ms();
  if (settle_ms == 0) settle_ms = ZEMIN_DEFAULT_QUIESCE_SETTLE_MS;

  doc->quiesce_armed    = 1U;
  doc->quiesce_gen     += 1ULL;
  doc->last_activity_ns = zemin_now_ns();

  zemin_bridge_post_ui_delayed_task(&OnQuiesceTickOnUI,
                                    PackSlotGen(doc_idx, doc->quiesce_gen),
                                    settle_ms);
}

static void OnExecDeadlineTimerOnUI(void* packed_exec) {
  uint32_t exec_idx = 0;
  uint64_t egen     = 0;
  UnpackSlotGen(packed_exec, &exec_idx, &egen);
  if (exec_idx >= ZEMIN_MAX_EXEC_SLOTS) return;

  ZeminExecSlot* exec = &g_exec_slots[exec_idx];
  zemin_spin_lock(&exec->state_lock);
  bool active = (__atomic_load_n(&exec->in_use, __ATOMIC_RELAXED) != 0U) &&
                ((exec->exec_gen & kGenMask) == egen) &&
                !exec->detached && !exec->worker_done;
  void* wc = exec->web_contents;
  int64_t nav = exec->navigation_id;
  zemin_spin_unlock(&exec->state_lock);

  if (!active) return;

  zemin_tracef("event=EXEC_TIMEOUT wc=%p nav=%lld attempt=%u",
               wc, static_cast<long long>(nav), exec->attempt_number);
  __atomic_store_n(&exec->timed_out, 1U, __ATOMIC_RELEASE);
  __atomic_store_n(&exec->cancel_requested, 1U, __ATOMIC_RELEASE);
  zemin_async_wake_waiter(exec);
}

static void WorkerEntryPoint(void* raw_exec) {
  ZeminExecSlot* exec = static_cast<ZeminExecSlot*>(raw_exec);

  ZeminCapResult res = ZEMIN_CAP_CANCELLED;
  if (!zemin_is_cancelled(exec)) {
    res = zemin_run_capability(exec);
  }

  if (__atomic_load_n(&exec->cancelled_external, __ATOMIC_ACQUIRE) != 0U) {
    res = ZEMIN_CAP_CANCELLED;
  } else if (__atomic_load_n(&exec->timed_out, __ATOMIC_ACQUIRE) != 0U) {
    res = ZEMIN_CAP_TIMEOUT;
  }
  exec->cap_result = static_cast<int32_t>(res);

  // Reclaim any OS resources (mmap/fd/child-jobs) left open on worker exit
  uint32_t os_reclaimed = zemin_scope_close_os_resources(exec);
  __atomic_store_n(&exec->leaked_at_exit, os_reclaimed, __ATOMIC_RELEASE);

  __atomic_sub_fetch(&exec->active_workers, 1U, __ATOMIC_ACQ_REL);
  zemin_sys_futex(&exec->active_workers, ZEMIN_FUTEX_WAKE_PRIVATE, 0x7fffffff, nullptr);

  uint32_t exec_idx = ExecSlotIndex(exec);
  zemin_spin_lock(&exec->state_lock);
  exec->worker_done   = 1U;
  bool was_detached   = (exec->detached != 0U);
  uint64_t egen       = exec->exec_gen;
  zemin_spin_unlock(&exec->state_lock);

  if (was_detached) {
    zemin_tracef(
        "event=SCOPE_CLOSE wc=0x0 nav=%lld attempt=%u cap_result=%d "
        "total_allocs=%u forced_reclaimed=%u open_after=%u open_bytes_after=%llu peak_bytes=%llu",
        static_cast<long long>(exec->navigation_id), exec->attempt_number,
        exec->cap_result, exec->scope.total_alloc_count,
        exec->scope.forced_reclaim_count, exec->scope.open_count,
        static_cast<unsigned long long>(exec->scope.open_mmap_bytes),
        static_cast<unsigned long long>(exec->scope.peak_mmap_bytes));
    __atomic_store_n(&exec->in_use, 0U, __ATOMIC_RELEASE);
    return;
  }

  if (!zemin_bridge_post_ui_task(&OnExecFinishedOnUI, PackSlotGen(exec_idx, egen))) {
    __atomic_store_n(&exec->in_use, 0U, __ATOMIC_RELEASE);
  }
}

static void OnExecFinishedOnUI(void* packed_exec) {
  uint32_t exec_idx = 0;
  uint64_t egen     = 0;
  UnpackSlotGen(packed_exec, &exec_idx, &egen);
  if (exec_idx >= ZEMIN_MAX_EXEC_SLOTS) return;

  ZeminExecSlot* exec = &g_exec_slots[exec_idx];
  zemin_spin_lock(&exec->state_lock);
  if (__atomic_load_n(&exec->in_use, __ATOMIC_RELAXED) == 0U ||
      (exec->exec_gen & kGenMask) != egen ||
      exec->detached) {
    zemin_spin_unlock(&exec->state_lock);
    return;
  }
  exec->detached = 1U;
  zemin_spin_unlock(&exec->state_lock);

  // Reclaim any leaked UI-only leases (CapturerCount / NetHook) on UI thread
  uint32_t ui_leaked = zemin_scope_release_ui_leases_on_ui(
      exec, /*count_as_leak=*/true, /*wc_destroying=*/false);
  uint32_t os_leaked    = __atomic_load_n(&exec->leaked_at_exit, __ATOMIC_ACQUIRE);
  uint32_t total_leaked = os_leaked + ui_leaked;

  zemin_tracef(
      "event=SCOPE_CLOSE wc=%p nav=%lld attempt=%u cap_result=%d "
      "total_allocs=%u forced_reclaimed=%u open_after=%u open_bytes_after=%llu peak_bytes=%llu",
      exec->web_contents, static_cast<long long>(exec->navigation_id),
      exec->attempt_number, exec->cap_result, exec->scope.total_alloc_count,
      exec->scope.forced_reclaim_count, exec->scope.open_count,
      static_cast<unsigned long long>(exec->scope.open_mmap_bytes),
      static_cast<unsigned long long>(exec->scope.peak_mmap_bytes));

  uint32_t doc_idx = exec->doc_slot_idx;
  if (doc_idx < ZEMIN_MAX_DOCS) {
    ZeminDocSlot* doc = &g_docs[doc_idx];
    if (doc->in_use && doc->active_exec == exec &&
        doc->navigation_id == exec->navigation_id) {
      doc->active_exec = nullptr;

      // Any unclosed resource left at scope exit forces immediate KILITLI
      if (total_leaked > 0U) {
        doc->attempts_used     = ZEMIN_MAX_ATTEMPTS_PER_DOC;
        doc->cond_latched_true = 0U;
        doc->quiesce_armed     = 0U;
        zemin_tracef("event=LEAK_RECLAIM_LOCK wc=%p nav=%lld leaked=%u state_forced=KILITLI attempts=%u",
                     doc->web_contents, static_cast<long long>(doc->navigation_id),
                     total_leaked, doc->attempts_used);
        TransitionStateOnUI(doc, ZEMIN_STATE_KILITLI, "LEAK_RECLAIM");
      } else if (exec->cap_result == ZEMIN_CAP_OK) {
        if (doc->attempts_used < ZEMIN_MAX_ATTEMPTS_PER_DOC) {
          doc->attempts_used += 1U;
        }
        doc->cond_latched_true = 1U;
        doc->quiesce_armed     = 0U;
        TransitionStateOnUI(doc, ZEMIN_STATE_TAMAM, "CAP_OK");
        TransitionStateOnUI(doc, ZEMIN_STATE_BOS, "TAMAM_SCOPE_CLOSED");
      } else {
        // Inconclusive / Error / Timeout
        if (exec->attempt_number == 1U) {
          doc->attempts_used     = 1U;
          doc->cond_latched_true = 0U;
          TransitionStateOnUI(doc, ZEMIN_STATE_BEKLE_SAKINLESME, "ATTEMPT1_UNSUCCESSFUL");
          ArmQuiesceIfNeededOnUI(doc, doc_idx);
        } else {
          doc->attempts_used     = ZEMIN_MAX_ATTEMPTS_PER_DOC;
          doc->cond_latched_true = 0U;
          doc->quiesce_armed     = 0U;
          TransitionStateOnUI(doc, ZEMIN_STATE_KILITLI, "ATTEMPT2_EXHAUSTED");
        }
      }
    }
  }

  __atomic_store_n(&exec->in_use, 0U, __ATOMIC_RELEASE);
}

static void StartExecutionOnUI(ZeminDocSlot* doc,
                               uint32_t doc_idx,
                               uint8_t run_state,
                               uint8_t attempt_num) {
  ZeminExecSlot* exec = AllocExecSlot();
  if (!exec) return;

  zemin_scope_init(&exec->scope);
  exec->web_contents   = doc->web_contents;
  exec->navigation_id  = doc->navigation_id;
  exec->doc_slot_idx   = doc_idx;
  exec->attempt_number = attempt_num;
  exec->active_workers = 1U;
  exec->cap_result     = ZEMIN_CAP_ERROR;
  exec->start_ns       = zemin_now_ns();
  uint32_t tmo_ms      = zemin_capability_timeout_ms();
  exec->deadline_ns    = (tmo_ms > 0U)
                             ? (exec->start_ns + static_cast<uint64_t>(tmo_ms) * 1000000ULL)
                             : 0ULL;
  zemin_copy_str(exec->initial_url, sizeof(exec->initial_url), doc->url);

  doc->active_exec   = exec;
  doc->quiesce_armed = 0U;
  doc->cap_calls    += 1U;

  TransitionStateOnUI(doc, run_state,
                      (attempt_num == 1U) ? "START_ATTEMPT_1" : "START_ATTEMPT_2");

  uint32_t exec_idx = ExecSlotIndex(exec);
  uint64_t egen     = exec->exec_gen;

  if (tmo_ms > 0U) {
    zemin_bridge_post_ui_delayed_task(&OnExecDeadlineTimerOnUI,
                                      PackSlotGen(exec_idx, egen),
                                      tmo_ms);
  }

  if (!zemin_bridge_post_threadpool_task(&WorkerEntryPoint, exec)) {
    // Clean synchronous failure recovery if ThreadPool unavailable
    exec->active_workers = 0U;
    exec->worker_done    = 1U;
    exec->cap_result     = ZEMIN_CAP_ERROR;
    OnExecFinishedOnUI(PackSlotGen(exec_idx, egen));
  }
}

static void OnConditionResultOnUI(void* packed_doc, bool matched) {
  uint32_t doc_idx = 0;
  uint64_t gen     = 0;
  UnpackSlotGen(packed_doc, &doc_idx, &gen);
  if (doc_idx >= ZEMIN_MAX_DOCS) return;

  ZeminDocSlot* doc = &g_docs[doc_idx];
  if (!doc->in_use || (doc->doc_gen & kGenMask) != gen) {
    return;
  }

  doc->cond_inflight = 0U;
  zemin_tracef(
      "event=COND_EVAL wc=%p nav=%lld matched=%d state=%s "
      "attempts=%u latched=%u cond_checks=%u cap_calls=%u",
      doc->web_contents, static_cast<long long>(doc->navigation_id),
      matched ? 1 : 0, zemin_state_name(doc->state),
      doc->attempts_used, doc->cond_latched_true,
      doc->cond_dom_checks, doc->cap_calls);

  if (doc->state == ZEMIN_STATE_KILITLI ||
      doc->state == ZEMIN_STATE_CALISIYOR_1 ||
      doc->state == ZEMIN_STATE_CALISIYOR_2) {
    doc->cond_recheck_pending = 0U;
    return;
  }

  if (doc->state == ZEMIN_STATE_BEKLE_SAKINLESME) {
    if (matched) {
      doc->cond_recheck_pending = 0U;
      StartExecutionOnUI(doc, doc_idx, ZEMIN_STATE_CALISIYOR_2, /*attempt=*/2U);
      return;
    }
    // Condition vanished during quiescence: return to BOS keeping attempts_used = 1!
    doc->cond_latched_true = 0U;
    TransitionStateOnUI(doc, ZEMIN_STATE_BOS, "COND_VANISHED_ON_QUIESCE");
  } else if (doc->state == ZEMIN_STATE_BOS) {
    if (!matched) {
      if (doc->cond_latched_true) {
        doc->cond_latched_true = 0U;
        zemin_tracef("event=COND_UNLATCH wc=%p nav=%lld state=BOS attempts=%u cond_checks=%u cap_calls=%u",
                     doc->web_contents, static_cast<long long>(doc->navigation_id),
                     doc->attempts_used, doc->cond_dom_checks, doc->cap_calls);
      }
    } else {
      if (doc->cond_latched_true) {
        zemin_tracef("event=COND_LATCHED_SKIP wc=%p nav=%lld state=BOS attempts=%u cond_checks=%u cap_calls=%u",
                     doc->web_contents, static_cast<long long>(doc->navigation_id),
                     doc->attempts_used, doc->cond_dom_checks, doc->cap_calls);
      } else if (doc->attempts_used < ZEMIN_MAX_ATTEMPTS_PER_DOC) {
        doc->cond_recheck_pending = 0U;
        uint8_t attempt = doc->attempts_used + 1U;
        uint8_t run_st  = (attempt == 1U) ? ZEMIN_STATE_CALISIYOR_1 : ZEMIN_STATE_CALISIYOR_2;
        StartExecutionOnUI(doc, doc_idx, run_st, attempt);
        return;
      } else {
        doc->cond_recheck_pending = 0U;
        TransitionStateOnUI(doc, ZEMIN_STATE_KILITLI, "MAX_ATTEMPTS_REACHED");
        return;
      }
    }
  }

  if (doc->cond_recheck_pending && doc->state == ZEMIN_STATE_BOS) {
    uint32_t pev = doc->pending_ev_kind;
    doc->cond_recheck_pending = 0U;
    TriggerConditionCheckOnUI(doc, doc_idx, pev);
  }
}

static void TriggerConditionCheckOnUI(ZeminDocSlot* doc, uint32_t doc_idx, uint32_t ev_kind) {
  ZeminDocView view;
  view.web_contents     = doc->web_contents;
  view.primary_main_rfh = zemin_bridge_primary_main_rfh(doc->web_contents);
  view.navigation_id    = doc->navigation_id;
  view.url              = doc->url;
  view.url_len          = zemin_strlen(doc->url);
  view.event_kind       = ev_kind;
  view.attempts_used    = doc->attempts_used;
  view.state            = doc->state;

  // Zero-IPC, zero-allocation fast browser-side gate
  if (!zemin_fast_prefilter(&view)) {
    if (doc->state == ZEMIN_STATE_BEKLE_SAKINLESME) {
      doc->cond_latched_true = 0U;
      TransitionStateOnUI(doc, ZEMIN_STATE_BOS, "PREFILTER_FALSE_ON_QUIESCE");
    } else if (doc->cond_latched_true) {
      doc->cond_latched_true = 0U;
    }
    return;
  }

  if (doc->cond_inflight) {
    doc->cond_recheck_pending = 1U;
    doc->pending_ev_kind      = ev_kind;
    return;
  }

  doc->cond_inflight        = 1U;
  doc->cond_recheck_pending = 0U;
  doc->cond_dom_checks     += 1U;
  zemin_eval_condition(&view, &OnConditionResultOnUI, PackSlotGen(doc_idx, doc->doc_gen));
}

}  // namespace

extern "C" {

void zemin_core_on_nav_start(void* wc,
                             int64_t nav_id,
                             bool is_primary_main,
                             bool is_same_doc,
                             const char* url) {
  (void)nav_id;
  (void)url;
  if (!wc || !is_primary_main || is_same_doc) return;

  ZeminDocSlot* doc = FindDocSlotOnUI(wc);
  if (!doc) return;

  // Immediate cancellation on cross-document primary main frame navigation start!
  doc->doc_gen             += 1ULL;
  doc->cond_inflight        = 0U;
  doc->cond_recheck_pending = 0U;
  doc->quiesce_armed        = 0U;
  if (doc->active_exec != nullptr) {
    DetachAndCancelExecOnUI(doc, "CROSS_DOC_NAV_START", /*wc_destroying=*/false);
    doc->state = ZEMIN_STATE_BOS;
  }
}

void zemin_core_on_nav_commit(void* wc,
                              int64_t nav_id,
                              bool is_primary_main,
                              bool is_same_doc,
                              const char* url) {
  if (!wc) return;
  if (!is_primary_main) {
    zemin_core_on_lifecycle(wc, ZEMIN_EV_SUBFRAME_ATTACH);
    return;
  }

  uint32_t doc_idx = 0;
  ZeminDocSlot* doc = EnsureDocSlotOnUI(wc, &doc_idx);
  if (!doc) return;

  if (is_same_doc) {
    // SPA / history.pushState / hash change: NEVER reset attempts_used or KILITLI!
    if (url && url[0] != '\0') {
      zemin_copy_str(doc->url, sizeof(doc->url), url);
    }
    zemin_tracef(
        "event=SPA_NAV wc=%p nav=%lld state=%s attempts=%u latched=%u "
        "cond_checks=%u cap_calls=%u url=%s",
        wc, static_cast<long long>(doc->navigation_id),
        zemin_state_name(doc->state), doc->attempts_used,
        doc->cond_latched_true, doc->cond_dom_checks, doc->cap_calls, doc->url);

    if (doc->state == ZEMIN_STATE_KILITLI ||
        doc->state == ZEMIN_STATE_CALISIYOR_1 ||
        doc->state == ZEMIN_STATE_CALISIYOR_2) {
      return;
    }
    zemin_core_on_lifecycle(wc, ZEMIN_EV_MUTATION_ACTIVITY);
    return;
  }

  // True top-level cross-document commit: cancel active work & reset ledger cleanly!
  if (doc->active_exec != nullptr) {
    DetachAndCancelExecOnUI(doc, "CROSS_DOC_NAV_COMMIT", /*wc_destroying=*/false);
  }

  doc->doc_gen             += 1ULL;
  doc->quiesce_gen         += 1ULL;
  doc->navigation_id        = nav_id;
  doc->state                = ZEMIN_STATE_BOS;
  doc->attempts_used        = 0U;
  doc->cond_latched_true    = 0U;
  doc->cond_inflight        = 0U;
  doc->cond_recheck_pending = 0U;
  doc->quiesce_armed        = 0U;
  doc->dom_ready_seen       = 0U;
  doc->cond_dom_checks      = 0U;
  doc->cap_calls            = 0U;
  doc->last_activity_ns     = zemin_now_ns();
  zemin_copy_str(doc->url, sizeof(doc->url), url ? url : "");

  zemin_tracef(
      "event=NAV_RESET wc=%p nav=%lld state=BOS attempts=0 latched=0 "
      "cond_checks=0 cap_calls=0 url=%s",
      wc, static_cast<long long>(nav_id), doc->url);

  zemin_core_on_lifecycle(wc, ZEMIN_EV_NEW_DOC);
}

void zemin_core_on_lifecycle(void* wc, uint32_t ev_kind) {
  if (!wc) return;

  uint32_t doc_idx = 0;
  ZeminDocSlot* doc = (ev_kind == ZEMIN_EV_MUTATION_QUIESCE)
                          ? FindDocSlotOnUI(wc, &doc_idx)
                          : EnsureDocSlotOnUI(wc, &doc_idx);
  if (!doc) return;

  if (ev_kind != ZEMIN_EV_MUTATION_QUIESCE) {
    doc->last_activity_ns = zemin_now_ns();
  }

  // Hard invariant 1: KILITLI runs ZERO condition code and ZERO capability code!
  if (doc->state == ZEMIN_STATE_KILITLI) {
    zemin_tracef(
        "event=LOCKED_GATE wc=%p nav=%lld ev=%u state=KILITLI "
        "attempts=%u cond_checks=%u cap_calls=%u",
        wc, static_cast<long long>(doc->navigation_id), ev_kind,
        doc->attempts_used, doc->cond_dom_checks, doc->cap_calls);
    return;
  }

  // Hard invariant 2: Max 1 concurrent execution per document!
  if (doc->state == ZEMIN_STATE_CALISIYOR_1 ||
      doc->state == ZEMIN_STATE_CALISIYOR_2 ||
      doc->active_exec != nullptr) {
    return;
  }

  // Hard invariant 3: In BEKLE_SAKINLESME, wait strictly for page quiescence!
  if (doc->state == ZEMIN_STATE_BEKLE_SAKINLESME) {
    if (ev_kind != ZEMIN_EV_MUTATION_QUIESCE) {
      ArmQuiesceIfNeededOnUI(doc, doc_idx);
      return;
    }
    doc->quiesce_armed = 0U;
    TriggerConditionCheckOnUI(doc, doc_idx, ev_kind);
    return;
  }

  // State == BOS: if all 2 attempts were already consumed (e.g. 2x TAMAM), do nothing!
  if (doc->attempts_used >= ZEMIN_MAX_ATTEMPTS_PER_DOC) {
    return;
  }

  if (ev_kind == ZEMIN_EV_DOM_READY || ev_kind == ZEMIN_EV_LOAD) {
    doc->dom_ready_seen = 1U;
  }

  // Wait until DOMContentLoaded (DOM_READY / LOAD) before running DOM condition checks
  // so early pre-parse frame commits don't inspect an empty pre-body document.
  if (ev_kind == ZEMIN_EV_NEW_DOC || !doc->dom_ready_seen) {
    return;
  }

  TriggerConditionCheckOnUI(doc, doc_idx, ev_kind);
}

void zemin_core_on_wc_gone(void* wc, uint32_t reason) {
  if (!wc) return;
  ZeminDocSlot* doc = FindDocSlotOnUI(wc);
  if (!doc) return;

  doc->doc_gen             += 1ULL;
  doc->quiesce_gen         += 1ULL;
  doc->cond_inflight        = 0U;
  doc->cond_recheck_pending = 0U;
  doc->quiesce_armed        = 0U;

  if (doc->active_exec != nullptr) {
    DetachAndCancelExecOnUI(
        doc,
        (reason == ZEMIN_GONE_DESTROYED) ? "WC_DESTROYED"
        : (reason == ZEMIN_GONE_DISCARDED) ? "WC_DISCARDED"
                                           : "WC_CRASHED",
        /*wc_destroying=*/(reason == ZEMIN_GONE_DESTROYED));
  }

  zemin_tracef(
      "event=WC_GONE wc=%p nav=%lld reason=%u final_state=%s "
      "attempts=%u cond_checks=%u cap_calls=%u",
      wc, static_cast<long long>(doc->navigation_id), reason,
      zemin_state_name(doc->state), doc->attempts_used,
      doc->cond_dom_checks, doc->cap_calls);

  if (reason == ZEMIN_GONE_DESTROYED) {
    doc->web_contents = nullptr;
    doc->in_use       = 0U;
  } else {
    // Discard or renderer crash: cancel active work cleanly; preserve KILITLI until cross-doc nav
    if (doc->state == ZEMIN_STATE_CALISIYOR_1 ||
        doc->state == ZEMIN_STATE_CALISIYOR_2 ||
        doc->state == ZEMIN_STATE_BEKLE_SAKINLESME) {
      doc->state = ZEMIN_STATE_BOS;
    }
  }
}

bool zemin_core_has_active_net_hook(void* wc) {
  if (!wc) return false;
  for (uint32_t i = 0; i < ZEMIN_MAX_DOCS; ++i) {
    if (g_docs[i].in_use && g_docs[i].web_contents == wc) {
      ZeminExecSlot* exec = g_docs[i].active_exec;
      if (!exec) return false;
      return zemin_scope_has_net_hook_locked_check(exec);
    }
  }
  return false;
}

int zemin_core_query_doc_state(void* wc,
                               uint8_t* out_state,
                               uint8_t* out_attempts_used,
                               uint8_t* out_latched,
                               uint32_t* out_cond_checks,
                               uint32_t* out_cap_calls) {
  ZeminDocSlot* doc = FindDocSlotOnUI(wc);
  if (!doc) return -1;
  if (out_state) *out_state                 = doc->state;
  if (out_attempts_used) *out_attempts_used = doc->attempts_used;
  if (out_latched) *out_latched             = doc->cond_latched_true;
  if (out_cond_checks) *out_cond_checks     = doc->cond_dom_checks;
  if (out_cap_calls) *out_cap_calls         = doc->cap_calls;
  return 0;
}

}  // extern "C"
