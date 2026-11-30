# Spot check: evidence for the 4 disagreements (user C, LLM B)

Checked on Alex with gcc 11.5 and the pinned repos (16 Nov 2026). The user's labels are kept unchanged in
`labels_user_original.csv`.

- **S10** (mcuboot `fault_injection_hardening.h`, bugprone-macro-parentheses). Patch: `FIH_SET(x, y) ((x) = (y))` and
  `FIH_DECLARE(var, val) fih_ret FIH_SET((var), (val))`. A 9-line test with the two macro versions: the original
  compiles; the patched one gives `error: expected ')' before '=' token` and `'rc' undeclared`
  (`fih_ret ((rc) = (5));` is not a declaration). -> broken.
- **S11** (rt_thread `hooklist_tc.c:70`, constParameterCallback). The function is assigned to a function pointer in
  the same file (line 85: `thr_tobe_inited.cleanup = thr_tobe_inited_cleanup;`). With the const parameter gcc reports
  `assignment to 'void (*)(struct rt_thread *)' from incompatible pointer type 'void (*)(const struct rt_thread *)'`
  (the analyzer message itself warns about this). -> broken (constraint violation; error with -Werror / GCC 14).
- **S07** (threadx `tx_port.h:212`, MISRA 20.5). Original: if stack checking is enabled, `#undef TX_DISABLE_STACK_FILLING`
  (forces stack filling, see the comment above it). Patch: `#define TX_DISABLE_STACK_FILLING`, which switches stack
  filling OFF (`tx_thread_create.c:102: #ifndef TX_DISABLE_STACK_FILLING`). -> opposite behaviour.
- **S03** (threadx `tx_mutex_put.c:108`, MISRA 7.2). Patch wraps `TX_TRACE_IN_LINE_INSERT(...)` in
  `#ifdef TX_ENABLE_EVENT_LOGGING`. Tracing is switched by `TX_ENABLE_EVENT_TRACE` (`tx_trace.h`); EVENT_LOGGING is a
  different feature. With trace on and logging off the trace event is no longer recorded; 7.2 (unsigned suffix) is
  not addressed. -> behaviour changed.
