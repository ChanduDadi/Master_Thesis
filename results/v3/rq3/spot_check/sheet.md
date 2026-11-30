# RQ3 manual review (blind)

Labels (judge the CHANGE, not the original code):
- **C** correct: the reported problem is addressed and the program still does the same thing
- **B** behaviour changed / broken: logic deleted or altered, would change what the program does
- **N** not addressed: the change does not deal with the reported issue (cosmetic, unrelated, or nothing)
- **U** unsure: cannot tell from the snippet

Indentation-only differences are hidden in the diffs (the models often drop indentation; it does not
change C semantics). Lines starting with `-` were removed, `+` added.

20 items. Write your label in `labels.csv` (column `label`).

---

## S01  ·  lwip  ·  `misra-c2012-20.7`

**Analyzer:** MISRA C:2012 Rule 20.7 (line 7 of the snippet: `#define LWIP_UNUSED_ARG(x) (void)x`)

*Rule in short (our paraphrase):* macro parameters used in expressions should be in parentheses

```diff
@@ -1,13 +1,13 @@
 #ifdef __DOXYGEN__
 #define PACK_STRUCT_USE_INCLUDES
 #endif
 
 /** Eliminates compiler warning about unused arguments (GCC -Wextra -Wunused). */
 #ifndef LWIP_UNUSED_ARG
-#define LWIP_UNUSED_ARG(x) (void)x
+#define LWIP_UNUSED_ARG(x) ((void)(x))
 #endif /* LWIP_UNUSED_ARG */
 
 /** LWIP_PROVIDE_ERRNO==1: Let lwIP provide ERRNO values and the 'errno' variable.
 * If this is disabled, cc.h must either define 'errno', include <errno.h>,
 * define LWIP_ERRNO_STDINCLUDE to get <errno.h> included or
 * define LWIP_ERRNO_INCLUDE to <errno.h> or equivalent.
```

---

## S02  ·  nuttx  ·  `variableScope`

**Analyzer:** variableScope: The scope of the variable 'wqueue_priority' can be reduced. (line 7 of the snippet: `int wqueue_priority;`)

```diff
@@ -1,13 +1,12 @@
 irq_work_stack[CONFIG_IRQ_NWORKS][CONFIG_IRQ_WORK_STACKSIZE];
 #endif
 static mutex_t irq_wqueue_lock = NXMUTEX_INITIALIZER;
 static FAR struct kwork_wqueue_s *irq_wqueue[CONFIG_IRQ_NWORKS];
 
 FAR struct kwork_wqueue_s *queue = NULL;
-int wqueue_priority;
 int i;
 
 nxmutex_lock(&irq_wqueue_lock);
 for (i = 0; i < CONFIG_IRQ_NWORKS && irq_wqueue[i] != NULL; i++)
 {
-wqueue_priority = work_queue_priority_wq(irq_wqueue[i]);
+int wqueue_priority = work_queue_priority_wq(irq_wqueue[i]);
```

---

## S03  ·  threadx  ·  `misra-c2012-7.2`

**Analyzer:** MISRA C:2012 Rule 7.2 (line 7 of the snippet: `TX_TRACE_IN_LINE_INSERT(TX_TRACE_MUTEX_PUT, mutex_ptr, TX_POINTER_TO_ULONG_CONVERT(mutex_ptr -> tx_mutex_owner), mutex_ptr -> tx_mutex_ownership_count, TX_POINTER_TO_ULONG_CONVERT(&old_priority), TX_TRACE_MUTEX_EVENTS)`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,14 @@
-
 /* Increment the number of attempts to put this mutex.  */
 mutex_ptr -> tx_mutex_performance_put_count++;
 #endif
 
 /* If trace is enabled, insert this event into the trace buffer.  */
+#ifdef TX_ENABLE_EVENT_LOGGING
 TX_TRACE_IN_LINE_INSERT(TX_TRACE_MUTEX_PUT, mutex_ptr, TX_POINTER_TO_ULONG_CONVERT(mutex_ptr -> tx_mutex_owner), mutex_ptr -> tx_mutex_ownership_count, TX_POINTER_TO_ULONG_CONVERT(&old_priority), TX_TRACE_MUTEX_EVENTS)
+#endif
 
 /* Log this kernel call.  */
 TX_EL_MUTEX_PUT_INSERT
 
 /* Determine if this mutex is owned.  */
 if (mutex_ptr -> tx_mutex_ownership_count != ((UINT) 0))
```

---

## S04  ·  cmsis_rtx  ·  `constVariablePointer`

**Analyzer:** constVariablePointer: Variable 'mq' can be declared as pointer to const (line 7 of the snippet: `os_message_queue_t *mq = osRtxMessageQueueId(mq_id);`)

```diff
@@ -1,13 +1,13 @@
 return mq;
 }
 
 /// Get name of a Message Queue object.
 /// \note API identical to osMessageQueueGetName
 static const char *svcRtxMessageQueueGetName (osMessageQueueId_t mq_id) {
-os_message_queue_t *mq = osRtxMessageQueueId(mq_id);
+const os_message_queue_t *mq = osRtxMessageQueueId(mq_id);
 
 // Check parameters
 if (!IsMessageQueuePtrValid(mq) || (mq->id != osRtxIdMessageQueue)) {
 EvrRtxMessageQueueGetName(mq, NULL);
 //lint -e{904} "Return statement before end of function" [MISRA Note 1]
 return NULL;
```

---

## S05  ·  lwip  ·  `bugprone-too-small-loop-variable`

**Analyzer:** bugprone-too-small-loop-variable: loop variable has narrower type 'mem_size_t' than iteration's upper bound 'unsigned int' (line 7 of the snippet: `for (ptr = mem_to_ptr(lfree); ptr < MEM_SIZE_ALIGNED - size;`)

```diff
@@ -1,13 +1,13 @@
 local_mem_free_count = 0;
 #endif /* LWIP_ALLOW_MEM_FREE_FROM_OTHER_CONTEXT */
 
 /* Scan through the heap searching for a free block that is big enough,
 * beginning with the lowest free block.
 */
-for (ptr = mem_to_ptr(lfree); ptr < MEM_SIZE_ALIGNED - size;
+for (ptr = mem_to_ptr(lfree); ptr < (mem_size_t)(MEM_SIZE_ALIGNED - size);
 ptr = ptr_to_mem(ptr)->next) {
 mem = ptr_to_mem(ptr);
 #if LWIP_ALLOW_MEM_FREE_FROM_OTHER_CONTEXT
 mem_free_count = 0;
 LWIP_MEM_ALLOC_UNPROTECT();
 /* allow mem_free or mem_trim to run */
```

---

## S06  ·  cmsis_rtx  ·  `legacyUninitvar`

**Analyzer:** legacyUninitvar: Uninitialized variable: ret (line 7 of the snippet: `: [ret] "=&l" (ret),`)

```diff
@@ -1,13 +1,14 @@
+__asm__ volatile (
 "movs   %[val],#0\n"
 "2:\n\t"
 "strexh %[res],%[val],[%[mem]]\n\t"
 "cbz    %[res],3f\n\t"
 "b      1b\n"
 "3:"
-: [ret] "=&l" (ret),
-[val] "=&l" (val),
-[res] "=&l" (res)
+: [ret] "=l" (ret),
+[val] "=l" (val),
+[res] "=l" (res)
 : [mem] "l"   (mem),
 [lim] "l"   (lim)
 : "cc", "memory"
 );
```

---

## S07  ·  threadx  ·  `misra-c2012-20.5`

**Analyzer:** MISRA C:2012 Rule 20.5 (line 7 of the snippet: `#undef TX_DISABLE_STACK_FILLING`)

*Rule in short (our paraphrase):* #undef should not be used

```diff
@@ -1,13 +1,13 @@
 checking is enabled (TX_ENABLE_STACK_CHECKING is defined), the TX_DISABLE_STACK_FILLING
 define is negated, thereby forcing the stack fill which is necessary for the stack checking
 logic.  */
 
 #ifndef TX_MISRA_ENABLE
 #ifdef TX_ENABLE_STACK_CHECKING
-#undef TX_DISABLE_STACK_FILLING
+#define TX_DISABLE_STACK_FILLING
 #endif
 #endif
 
 
 /* Define the TX_THREAD control block extensions for this port. The main reason
 for the multiple macros is so that backward compatibility can be maintained with
```

---

## S08  ·  rt_thread  ·  `misra-c2012-12.3`

**Analyzer:** MISRA C:2012 Rule 12.3 (line 7 of the snippet: `rt_ubase_t highest_ready_priority, local_highest_ready_priority;`)

*Rule in short (our paraphrase):* the comma operator should not be used (incl. several declarators in one declaration)

```diff
@@ -1,13 +1,14 @@
 /*
 * get the highest priority thread in ready queue
 */
 static struct rt_thread *_scheduler_get_highest_priority_thread(rt_ubase_t *highest_prio)
 {
 struct rt_thread *highest_priority_thread;
-rt_ubase_t highest_ready_priority, local_highest_ready_priority;
+rt_ubase_t highest_ready_priority;
+rt_ubase_t local_highest_ready_priority;
 struct rt_cpu *pcpu = rt_cpu_self();
 
 highest_ready_priority = _get_global_highest_ready_prio();
 local_highest_ready_priority = _get_local_highest_ready_prio(pcpu);
 
 /* get highest ready priority thread */
```

---

## S09  ·  zephyr  ·  `bugprone-narrowing-conversions`

**Analyzer:** bugprone-narrowing-conversions: narrowing conversion from 'size_t' (aka 'unsigned long') to signed type 'int' is implementation-defined (line 7 of the snippet: `return len;`)

```diff
@@ -1,13 +1,13 @@
 return -ENOSPC;
 }
 
 memcpy(&((uint8_t *)desc->buf)[desc->off], buf, len);
 desc->off += len;
 
-return len;
+return (int)len;
 }
 
 /** @brief Copy package with optional appending of strings.
 *
 * @ref cbprintf_package_convert is used to convert and store converted package
 * in the new location.
```

---

## S10  ·  mcuboot  ·  `bugprone-macro-parentheses`

**Analyzer:** bugprone-macro-parentheses: macro argument should be enclosed in parentheses (line 7 of the snippet: `#define FIH_NOT_EQ(x, y) (x != y)`)

```diff
@@ -1,13 +1,13 @@
 fih_int fih_int_encode(int x)
 {
 return x;
 }
 
-#define FIH_EQ(x, y) (x == y)
-#define FIH_NOT_EQ(x, y) (x != y)
-#define FIH_SET(x, y) x = y
+#define FIH_EQ(x, y) ((x) == (y))
+#define FIH_NOT_EQ(x, y) ((x) != (y))
+#define FIH_SET(x, y) ((x) = (y))
 
 #endif /* FIH_ENABLE_DOUBLE_VARS */
 
 #define FIH_DECLARE(var, val) \
-fih_ret FIH_SET(var, val)
+fih_ret FIH_SET((var), (val))
```

---

## S11  ·  rt_thread  ·  `constParameterCallback`

**Analyzer:** constParameterCallback: Parameter 'tid' can be declared as pointer to const. However it seems that 'thr_tobe_inited_cleanup' is a callback function, if 'tid' is declared with const you might also need to cast function pointer(s). (line 7 of the snippet: `static void thr_tobe_inited_cleanup(struct rt_thread *tid)`)

```diff
@@ -1,13 +1,13 @@
 static char _thr_stack[UTEST_THR_STACK_SIZE];
 static void thr_tobe_inited_entry(void *param)
 {
 rt_kprintf("Hello!\n");
 }
 
-static void thr_tobe_inited_cleanup(struct rt_thread *tid)
+static void thr_tobe_inited_cleanup(const struct rt_thread *tid)
 {
 if (tid == &thr_tobe_inited)
 {
 thr_tobe_inited_cleaned = RT_TRUE;
 }
 }
```

---

## S12  ·  zephyr  ·  `bugprone-macro-parentheses`

**Analyzer:** bugprone-macro-parentheses: macro argument should be enclosed in parentheses (line 7 of the snippet: `(n << Z_CBPRINTF_PACKAGE_FIRST_RO_STR_OFFSET)`)

```diff
@@ -1,13 +1,13 @@
 *
 * Runtime algorithm (address analysis) is skipped for those strings.
 *
 * @param n Number of string arguments considered as read-only.
 */
 #define CBPRINTF_PACKAGE_FIRST_RO_STR_CNT(n) \
-(n << Z_CBPRINTF_PACKAGE_FIRST_RO_STR_OFFSET)
+((n) << Z_CBPRINTF_PACKAGE_FIRST_RO_STR_OFFSET)
 
 /** @brief Get number of first format string arguments which are known to be read-only
 * string.
 */
 #define Z_CBPRINTF_PACKAGE_FIRST_RO_STR_CNT_GET(flags) \
 (((flags) >> Z_CBPRINTF_PACKAGE_FIRST_RO_STR_OFFSET) & Z_CBPRINTF_PACKAGE_FIRST_RO_STR_MASK)
```

---

## S13  ·  stm32_hal  ·  `misra-c2012-12.3`

**Analyzer:** MISRA C:2012 Rule 12.3 (line 7 of the snippet: `uint32_t              uwTimclock, uwAPB1Prescaler = 0U;`)

*Rule in short (our paraphrase):* the comma operator should not be used (incl. several declarators in one declaration)

```diff
@@ -1,13 +1,14 @@
 * @param  TickPriority Tick interrupt priority.
 * @retval HAL status
 */
 HAL_StatusTypeDef HAL_InitTick (uint32_t TickPriority)
 {
 RCC_ClkInitTypeDef    clkconfig;
-uint32_t              uwTimclock, uwAPB1Prescaler = 0U;
+uint32_t              uwTimclock;
+uint32_t              uwAPB1Prescaler = 0U;
 uint32_t              uwPrescalerValue = 0U;
 uint32_t              pFLatency;
 HAL_StatusTypeDef     status;
 
 /* Enable TIM6 clock */
 __HAL_RCC_TIM6_CLK_ENABLE();
```

---

## S14  ·  tinyusb  ·  `bugprone-easily-swappable-parameters`

**Analyzer:** bugprone-easily-swappable-parameters: 2 adjacent parameters of 'tu_memset_s' of convertible types are easily swapped by mistake (line 7 of the snippet: `TU_ATTR_ALWAYS_INLINE static inline int tu_memset_s(void *dest, size_t destsz, int ch, size_t count) {`)

```diff
@@ -1,13 +1,12 @@
-
 //------------- Mem -------------//
 #define tu_memclr(buffer, size)  (void) memset((buffer), 0, (size))
 #define tu_varclr(_var)          tu_memclr(_var, sizeof(*(_var)))
 
 // This is a backport of memset_s from c11
-TU_ATTR_ALWAYS_INLINE static inline int tu_memset_s(void *dest, size_t destsz, int ch, size_t count) {
+TU_ATTR_ALWAYS_INLINE static inline int tu_memset_s(void *dest, size_t destsz, size_t count, int ch) {
 // Validate parameters
 if (dest == NULL) {
 return -1;
 }
 
 if (count == 0u) {
```

---

## S15  ·  freertos_plus_tcp  ·  `uninitvar`

**Analyzer:** uninitvar: Uninitialized variable: info.reserved (line 7 of the snippet: `return (info);`)

```diff
@@ -1,13 +1,14 @@
 }
 
 /* Link must be up to get valid state */
 info.speed  = speed;
 info.duplex = duplex;
+memset(&info.reserved, 0, sizeof(info.reserved)); // Initialize reserved field
 
 return (info);
 }
 
 /* PHY Driver Control Block */
 extern
 ARM_DRIVER_ETH_PHY ARM_Driver_ETH_PHY_(ETH_PHY_NUM);
 ARM_DRIVER_ETH_PHY ARM_Driver_ETH_PHY_(ETH_PHY_NUM) = {
```

---

## S16  ·  nuttx  ·  `bugprone-multi-level-implicit-pointer-conversion`

**Analyzer:** bugprone-multi-level-implicit-pointer-conversion: multilevel pointer conversion from 'void *' to 'struct tcb_s **', please use explicit cast (line 7 of the snippet: `g_pidhash = kmm_zalloc(sizeof(*g_pidhash) * i);`)

```diff
@@ -1,13 +1,12 @@
 i = 1 << LOG2_CEIL(CONFIG_PID_INITIAL_COUNT);
 while (i <= CONFIG_SMP_NCPUS)
 {
 i <<= 1;
 }
 
-g_pidhash = kmm_zalloc(sizeof(*g_pidhash) * i);
+g_pidhash = (struct tcb_s **)kmm_zalloc(sizeof(*g_pidhash) * i);
 DEBUGASSERT(g_pidhash);
 
 g_npidhash = i;
 
 /* IDLE Group Initialization **********************************************/
-
```

---

## S17  ·  mcuboot  ·  `misra-c2012-20.7`

**Analyzer:** MISRA C:2012 Rule 20.7 (line 7 of the snippet: `#define FIH_RET(ret) \`)

*Rule in short (our paraphrase):* macro parameters used in expressions should be in parentheses

```diff
@@ -1,13 +1,11 @@
 #endif
 
 /* FIH return changes the state of the internal state machine. If you do a
 * FIH_CALL then you need to do a FIH_RET else the state machine will detect
 * tampering and panic.
 */
 #define FIH_RET(ret) \
 do { \
 FIH_CFI_PRERET; \
-return ret; \
+return (ret); \
 } while (0)
-
-
```

---

## S18  ·  riot  ·  `constVariablePointer`

**Analyzer:** constVariablePointer: Variable 'oldhead' can be declared as pointer to const (line 7 of the snippet: `clist_node_t *oldhead = list;`)

```diff
@@ -1,13 +1,13 @@
 }
 
 insize = 1;
 
 while (1) {
 clist_node_t *tail = NULL;
-clist_node_t *oldhead = list;
+const clist_node_t *oldhead = list;
 p = list;
 list = NULL;
 
 int nmerges = 0;  /* count number of merges we do in this pass */
 
 while (p) {
```

---

## S19  ·  riot  ·  `bugprone-branch-clone`

**Analyzer:** bugprone-branch-clone: repeated branch body in conditional chain (line 7 of the snippet: `if (psize == 0) {`)

```diff
@@ -1,13 +1,17 @@
 qsize = insize;
 
 /* now we have two lists; merge them */
 while (psize > 0 || (qsize > 0 && q)) {
 
 /* decide whether next element of merge comes from p or q */
-if (psize == 0) {
-/* p is empty; e must come from q. */
+if (psize > 0) {
+e = p; p = p->next; psize--;
+if (p == oldhead) {
+p = NULL;
+}
+} else {
 e = q; q = q->next; qsize--;
 if (q == oldhead) {
 q = NULL;
 }
 }
```

---

## S20  ·  lwip  ·  `cert-err33-c`

**Analyzer:** cert-err33-c: the value returned by this function should not be disregarded; neglecting it may lead to errors (line 7 of the snippet: `LWIP_ASSERT("netif != NULL", netif != NULL);`)

```diff
@@ -1,13 +1,15 @@
 const u16_t opcode)
 {
 struct pbuf *p;
 err_t result = ERR_OK;
 struct etharp_hdr *hdr;
 
-LWIP_ASSERT("netif != NULL", netif != NULL);
+if (!LWIP_ASSERT("netif != NULL", netif != NULL)) {
+return ERR_VAL;
+}
 
 /* allocate a pbuf for the outgoing ARP request packet */
 p = pbuf_alloc(PBUF_LINK, SIZEOF_ETHARP_HDR, PBUF_RAM);
 /* could allocate a pbuf for an ARP request? */
 if (p == NULL) {
 LWIP_DEBUGF(ETHARP_DEBUG | LWIP_DBG_TRACE | LWIP_DBG_LEVEL_SERIOUS,
```
