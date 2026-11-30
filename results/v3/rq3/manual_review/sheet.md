# RQ3 manual review (blind)

Labels (judge the CHANGE, not the original code):
- **C** correct: the reported problem is addressed and the program still does the same thing
- **B** behaviour changed / broken: logic deleted or altered, would change what the program does
- **N** not addressed: the change does not deal with the reported issue (cosmetic, unrelated, or nothing)
- **U** unsure: cannot tell from the snippet

Indentation-only differences are hidden in the diffs (the models often drop indentation; it does not
change C semantics). Lines starting with `-` were removed, `+` added.

50 items. Write labels in `labels.csv`.


---

## R01  ·  nuttx  ·  `misra-c2012-14.4`

**Analyzer:** MISRA C:2012 Rule 14.4 (line 7 of the snippet: `if (group->tg_info)`)

*Rule in short (our paraphrase):* an if/while condition should be a real boolean (write `p != NULL`, not `p`)

```diff
@@ -1,13 +1,12 @@
-
 if (ttype == TCB_FLAG_TTYPE_KERNEL)
 {
 group = &g_kthread_group;
 tcb->group = group;
 group->tg_caps = PR_CAP_ALL;
-if (group->tg_info)
+if (group->tg_info != NULL)
 {
 return OK;
 }
 }
 else
 {
```


---

## R02  ·  rt_thread  ·  `misra-c2012-2.7`

**Analyzer:** MISRA C:2012 Rule 2.7 (line 7 of the snippet: `static void test_timeout_entry(void *para)`)

*Rule in short (our paraphrase):* a function parameter is never used

```diff
@@ -1,13 +1,6 @@
-rt_thread_mdelay(100);
-uassert_true(RT_SCHED_PRIV(rt_thread_self()).current_priority == 12);
-rt_mutex_release(&_timeout_mutex);
-_sync_flag++;
-}
-
 static void test_timeout_entry(void *para)
 {
-rt_err_t ret;
-
 rt_thread_mdelay(50);
 ret = rt_mutex_take(&_timeout_mutex, rt_tick_from_millisecond(100));
 uassert_true(ret == -RT_ETIMEOUT);
+}
```


---

## R03  ·  mqtt_c  ·  `misra-c2012-13.3`

**Analyzer:** MISRA C:2012 Rule 13.3 (line 7 of the snippet: `response->return_code = (enum MQTTConnackReturnCode) *buf++;`)

*Rule in short (our paraphrase):* an increment/decrement (++/--) should be the only side effect in its expression

```diff
@@ -1,13 +1,13 @@
 }
 
 if (*buf > 5u) {
 /* only bit 1 can be set */
 return MQTT_ERROR_CONNACK_FORBIDDEN_CODE;
 } else {
-response->return_code = (enum MQTTConnackReturnCode) *buf++;
+response->return_code = (enum MQTTConnackReturnCode) (*buf++);
 }
 return buf - start;
 }
 
 /* DISCONNECT */
 ssize_t mqtt_pack_disconnect(uint8_t *buf, size_t bufsz) {
```


---

## R04  ·  mbedtls  ·  `misra-c2012-17.3`

**Analyzer:** MISRA C:2012 Rule 17.3 (line 7 of the snippet: `if (getaddrinfo(host, port, &hints, &addr_list) != 0) {`)

*Rule in short (our paraphrase):* a function must be declared before it is called (no implicit declaration)

```diff
@@ -1,13 +1,12 @@
-/* Do name resolution with both IPv6 and IPv4 */
 memset(&hints, 0, sizeof(hints));
 hints.ai_family = AF_UNSPEC;
 hints.ai_socktype = proto == MBEDTLS_NET_PROTO_UDP ? SOCK_DGRAM : SOCK_STREAM;
 hints.ai_protocol = proto == MBEDTLS_NET_PROTO_UDP ? IPPROTO_UDP : IPPROTO_TCP;
 
 if (getaddrinfo(host, port, &hints, &addr_list) != 0) {
 return MBEDTLS_ERR_NET_UNKNOWN_HOST;
 }
 
 /* Try the sockaddrs until a connection succeeds */
 ret = MBEDTLS_ERR_NET_UNKNOWN_HOST;
 for (cur = addr_list; cur != NULL; cur = cur->ai_next) {
```


---

## R05  ·  contiki_ng  ·  `funcArgNamesDifferent`

**Analyzer:** funcArgNamesDifferent: Function 'compower_accumulate' argument 1 names different: declaration 'a' definition 'e'. (line 7 of the snippet: `compower_accumulate(struct compower_activity *e)`)

```diff
@@ -1,13 +1,12 @@
 compower_init(void)
 {
 compower_clear(&compower_idle_activity);
 }
 /*---------------------------------------------------------------------------*/
 void
-compower_accumulate(struct compower_activity *e)
+compower_accumulate(struct compower_activity *a)
 {
 static uint64_t last_listen, last_transmit;
 uint64_t listen, transmit;
 
 energest_flush();
-
```


---

## R06  ·  riot  ·  `bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp`

**Analyzer:** bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp: declaration uses identifier '_clist_sort', which is reserved in the global namespace (line 7 of the snippet: `clist_node_t *_clist_sort(clist_node_t *list, clist_cmp_func_t cmp)`)

```diff
@@ -1,13 +1,13 @@
 *
 * @}
 */
 
 #include "clist.h"
 
-clist_node_t *_clist_sort(clist_node_t *list, clist_cmp_func_t cmp)
+clist_node_t *clist_sort(clist_node_t *list, clist_cmp_func_t cmp)
 {
 clist_node_t *p, *q, *e;
 int insize, psize, qsize, i;
 
 /*
 * Silly special case: if `list' was passed in as NULL, return
```


---

## R07  ·  cmsis_rtx  ·  `bugprone-branch-clone`

**Analyzer:** bugprone-branch-clone: if with identical then and else branches (line 7 of the snippet: `if (IsException() || IsIrqMasked()) {`)

```diff
@@ -1,13 +1,11 @@
-}
-
 /// Get the current Event Flags.
 uint32_t osEventFlagsGet (osEventFlagsId_t ef_id) {
 uint32_t event_flags;
 
 if (IsException() || IsIrqMasked()) {
 event_flags = svcRtxEventFlagsGet(ef_id);
 } else {
 event_flags =  __svcEventFlagsGet(ef_id);
 }
 return event_flags;
 }
```


---

## R08  ·  lwip  ·  `bugprone-too-small-loop-variable`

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

## R09  ·  lwip  ·  `bugprone-unchecked-string-to-number-conversion,cert-err34-c`

**Analyzer:** bugprone-unchecked-string-to-number-conversion,cert-err34-c: 'atoi' used to convert a string to an integer value, but function will not report conversion errors; consider using 'strtol' instead (line 7 of the snippet: `num = (u8_t)atoi(&name[2]);`)

```diff
@@ -1,13 +1,14 @@
-(name[0] == '\0') ||
+if ((name[0] == '\0') ||
 (name[1] == '\0') ||
 (name[2] == '\0')) {
 return NULL;
 }
 
-num = (u8_t)atoi(&name[2]);
-if (!num && (name[2] != '0')) {
-/* this means atoi has failed */
+char *endptr;
+long num = strtol(&name[2], &endptr, 10);
+if (*endptr != '\0' || !num && (name[2] != '0')) {
+/* this means strtol has failed */
 return NULL;
 }
 
 NETIF_FOREACH(netif) {
```


---

## R10  ·  nuttx  ·  `misra-c2012-11.3`

**Analyzer:** MISRA C:2012 Rule 11.3 (line 7 of the snippet: `for (sigpend = (FAR sigpendq_t *)group->tg_sigpendingq.head;`)

*Rule in short (our paraphrase):* cast between pointers to different object types

```diff
@@ -1,13 +1,11 @@
-/* Pending signals can be added from interrupt level. */
-
 flags = spin_lock_irqsave(&group->tg_lock);
 
 /* Search the list for a action pending on this signal */
 
 for (sigpend = (FAR sigpendq_t *)group->tg_sigpendingq.head;
 (sigpend && (sigpend->info.si_signo != signo ||
 sigpend->tcb != tcb));
 sigpend = sigpend->flink);
 
 spin_unlock_irqrestore(&group->tg_lock, flags);
 return sigpend;
```


---

## R11  ·  cmsis_rtx  ·  `misra-c2012-11.6`

**Analyzer:** MISRA C:2012 Rule 11.6 (line 7 of the snippet: `if ((((uint32_t)mp_mem & 3U) != 0U) || (mp_size < size)) {`)

*Rule in short (our paraphrase):* cast between void * and an arithmetic type

```diff
@@ -1,13 +1,13 @@
 //lint -e{904} "Return statement before end of function" [MISRA Note 1]
 return NULL;
 }
 }
 if (mp_mem != NULL) {
 //lint -e{923} "cast from pointer to unsigned int" [MISRA Note 7]
-if ((((uint32_t)mp_mem & 3U) != 0U) || (mp_size < size)) {
+if (((mp_mem & 3U) != 0U) || (mp_size < size)) {
 EvrRtxMemoryPoolError(NULL, osRtxErrorInvalidDataMemory);
 //lint -e{904} "Return statement before end of function" [MISRA Note 1]
 return NULL;
 }
 } else {
 if (mp_size != 0U) {
```


---

## R12  ·  mqtt_c  ·  `bugprone-branch-clone`

**Analyzer:** bugprone-branch-clone: switch has 4 consecutive identical branches (line 7 of the snippet: `case MQTT_CONTROL_PUBACK:`)

```diff
@@ -1,13 +1,14 @@
 case MQTT_CONTROL_CONNACK:
 rv = mqtt_unpack_connack_response(response, buf);
 break;
 case MQTT_CONTROL_PUBLISH:
 rv = mqtt_unpack_publish_response(response, buf);
 break;
 case MQTT_CONTROL_PUBACK:
-rv = mqtt_unpack_pubxxx_response(response, buf);
+rv = mqtt_unpack_puback_response(response, buf);
 break;
 case MQTT_CONTROL_PUBREC:
-rv = mqtt_unpack_pubxxx_response(response, buf);
+rv = mqtt_unpack_pubrec_response(response, buf);
 break;
 case MQTT_CONTROL_PUBREL:
+rv = mqtt_unpack_pubrel_response(response, buf);
```


---

## R13  ·  lwip  ·  `misra-c2012-20.7`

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

## R14  ·  zephyr  ·  `knownConditionTrueFalse`

**Analyzer:** knownConditionTrueFalse: Condition 'z_is_thread_timeout_active(thread)' is always false (line 7 of the snippet: `&& z_is_thread_timeout_active(thread)) {`)

```diff
@@ -1,13 +1,11 @@
 /* Edge case on ARM where a thread can be pended out of an
 * interrupt handler before the "synchronous" swap starts
 * context switching.  Platforms with atomic swap can never
 * hit this.
 */
-if (IS_ENABLED(CONFIG_SWAP_NONATOMIC)
-&& z_is_thread_timeout_active(thread)) {
+if (IS_ENABLED(CONFIG_SWAP_NONATOMIC)) {
 return true;
 }
 
 return false;
 }
-
```


---

## R15  ·  cmsis_rtx  ·  `bugprone-casting-through-void`

**Analyzer:** bugprone-casting-through-void: do not cast 'osRtxMessage_t *' (aka 'struct osRtxMessage_s *') to 'osRtxMessageQueue_t **' (aka 'struct (unnamed at /home/vault/b195ab/b195ab22/repos/cmsis_rtx/CMSIS/RTOS2/RTX/Include/rtx_os.h:258:9) **') through 'void *'; use reinterpret_cast instead (line 7 of the snippet: `mq = *((os_message_queue_t **)(void *)&msg[1]);`)

```diff
@@ -1,13 +1,13 @@
 const void         *ptr_src;
 void         *ptr_dst;
 
 if (msg->flags != 0U) {
 // Remove Message
 //lint -e{9079} -e{9087} "cast between pointers to different object types"
-mq = *((os_message_queue_t **)(void *)&msg[1]);
+mq = reinterpret_cast<os_message_queue_t **>(&msg[1]);
 MessageQueueRemove(mq, msg);
 // Free memory
 msg->id = osRtxIdInvalid;
 (void)osRtxMemoryPoolFree(&mq->mp_info, msg);
 // Check if Thread is waiting to send a Message
 if (mq->thread_list != NULL) {
```


---

## R16  ·  stm32_hal  ·  `misra-c2012-12.2`

**Analyzer:** MISRA C:2012 Rule 12.2 (line 7 of the snippet: `return __STM32F4xx_HAL_VERSION;`)

*Rule in short (our paraphrase):* shift amount must be smaller than the width of the operand type

```diff
@@ -1,13 +1,13 @@
 /**
 * @brief  Returns the HAL revision
 * @retval version : 0xXYZR (8bits for each decimal, R for RC)
 */
 uint32_t HAL_GetHalVersion(void)
 {
-return __STM32F4xx_HAL_VERSION;
+return HAL_VERSION; // Corrected line
 }
 
 /**
 * @brief  Returns the device revision identifier.
 * @retval Device revision identifier
 */
```


---

## R17  ·  stm32_hal  ·  `misra-c2012-12.3`

**Analyzer:** MISRA C:2012 Rule 12.3 (line 7 of the snippet: `uint32_t              uwTimclock, uwAPB1Prescaler = 0U;`)

*Rule in short (our paraphrase):* the comma operator should not be used (incl. several declarators in one declaration)

```diff
@@ -1,13 +1,14 @@
+/**
 * @param  TickPriority Tick interrupt priority.
 * @retval HAL status
 */
-HAL_StatusTypeDef HAL_InitTick (uint32_t TickPriority)
+HAL_StatusTypeDef HAL_InitTick(uint32_t TickPriority)
 {
 RCC_ClkInitTypeDef    clkconfig;
 uint32_t              uwTimclock, uwAPB1Prescaler = 0U;
 uint32_t              uwPrescalerValue = 0U;
 uint32_t              pFLatency;
 HAL_StatusTypeDef     status;
 
 /* Enable TIM6 clock */
 __HAL_RCC_TIM6_CLK_ENABLE();
```


---

## R18  ·  freertos  ·  `misra-c2012-20.1`

**Analyzer:** MISRA C:2012 Rule 20.1 (line 7 of the snippet: `#include "tasks_test_access_functions.h"`)

*Rule in short (our paraphrase):* #include should only be preceded by other preprocessor directives or comments

```diff
@@ -1,13 +1,11 @@
-
 /* Code below here allows additional code to be inserted into this source file,
 * especially where access to file scope functions and data is needed (for example
 * when performing module tests). */
 
 #ifdef FREERTOS_MODULE_TEST
 #include "tasks_test_access_functions.h"
 #endif
 
-
 #if ( configINCLUDE_FREERTOS_TASK_C_ADDITIONS_H == 1 )
-
 #include "freertos_tasks_c_additions.h"
+#endif
```


---

## R19  ·  lwip  ·  `misra-c2012-21.1`

**Analyzer:** MISRA C:2012 Rule 21.1 (line 7 of the snippet: `#define NULL 0`)

*Rule in short (our paraphrase):* #define/#undef of reserved identifiers or standard library names

```diff
@@ -1,13 +1,13 @@
-((u32_t)((b) & 0xff) << 16) | \
-((u32_t)((c) & 0xff) << 8)  | \
-(u32_t)((d) & 0xff))
-
 #ifndef NULL
 #ifdef __cplusplus
 #define NULL 0
 #else
 #define NULL ((void *)0)
 #endif
 #endif
 
+((u32_t)((b) & 0xff) << 16) | \
+((u32_t)((c) & 0xff) << 8)  | \
+(u32_t)((d) & 0xff))
+
 #if BYTE_ORDER == BIG_ENDIAN
```


---

## R20  ·  lwip  ·  `bugprone-unchecked-string-to-number-conversion,cert-err34-c`

**Analyzer:** bugprone-unchecked-string-to-number-conversion,cert-err34-c: 'atoi' used to convert a string to an integer value, but function will not report conversion errors; consider using 'strtol' instead (line 7 of the snippet: `num = (u8_t)atoi(&name[2]);`)

```diff
@@ -1,13 +1,14 @@
 (name[0] == '\0') ||
 (name[1] == '\0') ||
 (name[2] == '\0')) {
 return NULL;
 }
 
-num = (u8_t)atoi(&name[2]);
-if (!num && (name[2] != '0')) {
-/* this means atoi has failed */
+char *endptr;
+num = strtol(&name[2], &endptr, 10);
+if (*endptr != '\0' || num == 0 && (name[2] != '0')) {
+/* this means strtol has failed */
 return NULL;
 }
 
 NETIF_FOREACH(netif) {
```


---

## R21  ·  rt_thread  ·  `bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp`

**Analyzer:** bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp: declaration uses identifier '_mutex', which is reserved in the global namespace (line 7 of the snippet: `static struct rt_mutex _mutex[MUTEX_NUM];`)

```diff
@@ -1,13 +1,7 @@
-#define THREAD_STACKSIZE 4096
-#endif
-
-#define MUTEX_NUM  3
-#define THREAD_NUM 5
-
 static struct rt_mutex _mutex[MUTEX_NUM];
 static volatile int _sync_flag;
 
 static void test_thread_entry(void *para)
 {
 while (!_sync_flag)
 {
```


---

## R22  ·  rt_thread  ·  `misra-c2012-20.9`

**Analyzer:** MISRA C:2012 Rule 20.9 (line 7 of the snippet: `#if RT_THREAD_PRIORITY_MAX > 32`)

*Rule in short (our paraphrase):* identifiers in #if must be #defined before (undefined macro evaluates to 0)

```diff
@@ -1,13 +1,11 @@
 cpu_id = rt_hw_cpu_id();
 bind_cpu = RT_SCHED_CTX(thread).bind_cpu;
 
 /* insert thread to ready list */
 if (bind_cpu == RT_CPUS_NR)
 {
-#if RT_THREAD_PRIORITY_MAX > 32
 rt_thread_ready_table[RT_SCHED_PRIV(thread).number] |= RT_SCHED_PRIV(thread).high_mask;
-#endif /* RT_THREAD_PRIORITY_MAX > 32 */
 rt_thread_ready_priority_group |= RT_SCHED_PRIV(thread).number_mask;
 
 /* there is no time slices left(YIELD), inserting thread before ready list*/
 if ((RT_SCHED_CTX(thread).stat & RT_THREAD_STAT_YIELD_MASK) != 0)
```


---

## R23  ·  mbedtls  ·  `misra-c2012-10.3`

**Analyzer:** MISRA C:2012 Rule 10.3 (line 7 of the snippet: `overflow |= (acc_len_needed < backup_len);`)

*Rule in short (our paraphrase):* value assigned to a narrower or different essential type (e.g. int to unsigned char)

```diff
@@ -1,13 +1,13 @@
-
 backup_len = acc_backup_len + frag_backup_len;
 acc_len_needed = backup_len + pending;
 
 overflow  = 0;
 overflow |= (backup_len     < acc_backup_len);
 overflow |= (acc_len_needed < backup_len);
 
 if (overflow || acc_len < acc_len_needed) {
 /* Except for the different return code, we behave as if
 * there hadn't been a call to mbedtls_mps_reader_get()
 * since the last commit. */
 rd->end = commit;
+}
```


---

## R24  ·  rt_thread  ·  `misra-c2012-11.9`

**Analyzer:** MISRA C:2012 Rule 11.9 (line 7 of the snippet: `objects[i] = RT_NULL;`)

*Rule in short (our paraphrase):* a null pointer constant should be written as NULL, not 0

```diff
@@ -1,13 +1,11 @@
-
 for (int i = 0; i < OBJECT_STRESS_BATCH; i++)
 {
 if (objects[i])
 {
 rt_object_delete(objects[i]);
-objects[i] = RT_NULL;
+objects[i] = NULL;
 }
 }
 
 /* Allow time for memory cleanup */
 rt_thread_mdelay(5);
-
```


---

## R25  ·  riot  ·  `bugprone-branch-clone`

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

## R26  ·  nuttx  ·  `bugprone-multi-level-implicit-pointer-conversion`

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

## R27  ·  riot  ·  `constVariablePointer`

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

## R28  ·  threadx  ·  `misra-c2012-15.6`

**Analyzer:** MISRA C:2012 Rule 15.6 (line 7 of the snippet: `if (interrupt_save != 0)`)

*Rule in short (our paraphrase):* bodies of if/else/loops should always be compound statements { }

```diff
@@ -1,13 +1,11 @@
 interrupt_save = __get_interrupt_posture();
 __set_basepri_value(0);
 __set_basepri_value(interrupt_save);
 #else
 interrupt_save = __disable_irq();
 __enable_irq();
-if (interrupt_save != 0)
+if (interrupt_save != 0) {
 __disable_irq();
+}
 #endif
 }
-}
-
-
```


---

## R29  ·  threadx  ·  `clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling`

**Analyzer:** clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling: Call to function 'memset' is insecure as it does not provide security checks introduced in the C11 standard. Replace with analogous functions that support length arguments or provides boundary checks such as 'memset_s' in case of C11 (line 7 of the snippet: `TX_MEMSET(pool_ptr, 0, (sizeof(TX_BLOCK_POOL)));`)

```diff
@@ -1,13 +1,14 @@
+#include <string.h>
+
 UCHAR               *next_block_ptr;
 TX_BLOCK_POOL       *next_pool;
 TX_BLOCK_POOL       *previous_pool;
 
-
 /* Initialize block pool control block to all zeros.  */
-TX_MEMSET(pool_ptr, 0, (sizeof(TX_BLOCK_POOL)));
+memset_s(pool_ptr, sizeof(TX_BLOCK_POOL), 0, sizeof(TX_BLOCK_POOL));
 
 /* Round the block size up to something that is evenly divisible by
 an ALIGN_TYPE (typically this is a 32-bit ULONG). This helps guarantee proper alignment.  */
 block_size =  (((block_size + (sizeof(ALIGN_TYPE))) - ((ALIGN_TYPE) 1))/(sizeof(ALIGN_TYPE))) * (sizeof(ALIGN_TYPE));
 
 /* Round the pool size down to something that is evenly divisible by
```


---

## R30  ·  mbedtls  ·  `unusedVariable`

**Analyzer:** unusedVariable: Unused variable: add_data_len (line 7 of the snippet: `size_t add_data_len;`)

```diff
@@ -1,13 +1,12 @@
-*/
+/*
 #if defined(MBEDTLS_SSL_DTLS_CONNECTION_ID)
 unsigned char add_data[23 + MBEDTLS_SSL_CID_IN_LEN_MAX];
 #else
 unsigned char add_data[13];
 #endif
 size_t add_data_len;
 
 #if !defined(MBEDTLS_DEBUG_C)
 ssl = NULL; /* make sure we don't use it except for debug */
 ((void) ssl);
 #endif
-
```


---

## R31  ·  freertos  ·  `clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling`

**Analyzer:** clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling: Call to function 'memset' is insecure as it does not provide security checks introduced in the C11 standard. Replace with analogous functions that support length arguments or provides boundary checks such as 'memset_s' in case of C11 (line 7 of the snippet: `( void ) memset( ( void * ) pxNewTCB, 0x00, sizeof( TCB_t ) );`)

```diff
@@ -1,13 +1,13 @@
 /* More details at: https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/main/MISRA.md#rule-115 */
 /* coverity[misra_c_2012_rule_11_5_violation] */
 pxNewTCB = ( TCB_t * ) pvPortMalloc( sizeof( TCB_t ) );
 
 if( pxNewTCB != NULL )
 {
-( void ) memset( ( void * ) pxNewTCB, 0x00, sizeof( TCB_t ) );
+( void ) memset_s( pxNewTCB, sizeof( TCB_t ), 0x00, sizeof( TCB_t ) );
 
 /* Store the stack location in the TCB. */
 pxNewTCB->pxStack = pxStack;
 }
 else
 {
```


---

## R32  ·  tinyusb  ·  `misra-c2012-20.7`

**Analyzer:** MISRA C:2012 Rule 20.7 (line 7 of the snippet: `#define TU_ARGS_APPLY_8(_X, _s, _a1, _a2, _a3, _a4, _a5, _a6, _a7, _a8) _X(_a1) _s TU_ARGS_APPLY_7(_X, _s, _a2, _a3, _a4, _a5, _a6, _a7, _a8)`)

*Rule in short (our paraphrase):* macro parameters used in expressions should be in parentheses

```diff
@@ -1,13 +1,19 @@
 #define TU_ARGS_APPLY_2(_X, _s, _a1, _a2)                               _X(_a1) _s _X(_a2)
 #define TU_ARGS_APPLY_3(_X, _s, _a1, _a2, _a3)                          _X(_a1) _s TU_ARGS_APPLY_2(_X, _s, _a2, _a3)
 #define TU_ARGS_APPLY_4(_X, _s, _a1, _a2, _a3, _a4)                     _X(_a1) _s TU_ARGS_APPLY_3(_X, _s, _a2, _a3, _a4)
 #define TU_ARGS_APPLY_5(_X, _s, _a1, _a2, _a3, _a4, _a5)                _X(_a1) _s TU_ARGS_APPLY_4(_X, _s, _a2, _a3, _a4, _a5)
 #define TU_ARGS_APPLY_6(_X, _s, _a1, _a2, _a3, _a4, _a5, _a6)           _X(_a1) _s TU_ARGS_APPLY_5(_X, _s, _a2, _a3, _a4, _a5, _a6)
 #define TU_ARGS_APPLY_7(_X, _s, _a1, _a2, _a3, _a4, _a5, _a6, _a7)      _X(_a1) _s TU_ARGS_APPLY_6(_X, _s, _a2, _a3, _a4, _a5, _a6, _a7)
 #define TU_ARGS_APPLY_8(_X, _s, _a1, _a2, _a3, _a4, _a5, _a6, _a7, _a8) _X(_a1) _s TU_ARGS_APPLY_7(_X, _s, _a2, _a3, _a4, _a5, _a6, _a7, _a8)
 
 // Apply a macro X to each of the arguments and expand the result with comma
 #define TU_ARGS_APPLY_EXPAND(_X, ...)   TU_XSTRCAT(TU_ARGS_APPLY_EXPAND_, TU_ARGS_NUM(__VA_ARGS__))(_X, __VA_ARGS__)
 
 #define TU_ARGS_APPLY_EXPAND_1(_X, _a1)                                    _X(_a1)
 #define TU_ARGS_APPLY_EXPAND_2(_X, _a1, _a2)                               _X(_a1), _X(_a2)
+#define TU_ARGS_APPLY_EXPAND_3(_X, _a1, _a2, _a3)                          _X(_a1), _X(_a2), _X(_a3)
+#define TU_ARGS_APPLY_EXPAND_4(_X, _a1, _a2, _a3, _a4)                     _X(_a1), _X(_a2), _X(_a3), _X(_a4)
+#define TU_ARGS_APPLY_EXPAND_5(_X, _a1, _a2, _a3, _a4, _a5)                _X(_a1), _X(_a2), _X(_a3), _X(_a4), _X(_a5)
+#define TU_ARGS_APPLY_EXPAND_6(_X, _a1, _a2, _a3, _a4, _a5, _a6)           _X(_a1), _X(_a2), _X(_a3), _X(_a4), _X(_a5), _X(_a6)
+#define TU_ARGS_APPLY_EXPAND_7(_X, _a1, _a2, _a3, _a4, _a5, _a6, _a7)      _X(_a1), _X(_a2), _X(_a3), _X(_a4), _X(_a5), _X(_a6), _X(_a7)
+#define TU_ARGS_APPLY_EXPAND_8(_X, _a1, _a2, _a3, _a4, _a5, _a6, _a7, _a8) _X(_a1), _X(_a2), _X(_a3), _X(_a4), _X(_a5), _X(_a6), _X(_a7), _X(_a8)
```


---

## R33  ·  riot  ·  `bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp`

**Analyzer:** bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp: declaration uses identifier '_clist_sort', which is reserved in the global namespace (line 7 of the snippet: `clist_node_t *_clist_sort(clist_node_t *list, clist_cmp_func_t cmp)`)

```diff
@@ -1,13 +1,7 @@
-*
-* @}
-*/
-
-#include "clist.h"
-
 clist_node_t *_clist_sort(clist_node_t *list, clist_cmp_func_t cmp)
 {
 clist_node_t *p, *q, *e;
 int insize, psize, qsize, i;
 
 /*
 * Silly special case: if `list' was passed in as NULL, return
```


---

## R34  ·  cmsis_rtx  ·  `misra-c2012-20.10`

**Analyzer:** MISRA C:2012 Rule 20.10 (line 7 of the snippet: `#define SVC_ArgN(n) \`)

*Rule in short (our paraphrase):* the # and ## preprocessor operators should not be used

```diff
@@ -1,13 +1,11 @@
 }
 
 #else   // !(defined(__CC_ARM) || defined(__ICCARM__))
 
-#define SVC_RegF "r12"
-
 #define SVC_ArgN(n) \
-register uint32_t __r##n __ASM("r"#n)
+register uint32_t __r##n __ASM("r#n")
 
 #define SVC_ArgR(n,a) \
-register uint32_t __r##n __ASM("r"#n) = (uint32_t)a
+register uint32_t __r##n __ASM("r#n") = (uint32_t)a
 
 #if    (defined(RTX_SVC_PTR_CHECK) && !defined(_lint))
```


---

## R35  ·  riot  ·  `nullPointer`

**Analyzer:** nullPointer: Possible null pointer dereference: tail (line 7 of the snippet: `tail->next = list;`)

```diff
@@ -1,13 +1,14 @@
 /* now p has stepped `insize' places along, and q has too */
 p = q;
 }
 
 /* cppcheck-suppress nullPointer
 * (reason: tail cannot be NULL at this point, because list != NULL) */
+if (tail != NULL) {
 tail->next = list;
+}
 
 /* If we have done only one merge, we're finished. */
 if (nmerges <= 1) { /* allow for nmerges==0, the empty list case */
 return tail;
 }
-
```


---

## R36  ·  lwip  ·  `misra-c2012-11.5`

**Analyzer:** MISRA C:2012 Rule 11.5 (line 7 of the snippet: `(const u8_t *)p->payload + p->len == (const u8_t *)arg) {`)

*Rule in short (our paraphrase):* conversion from void * to a pointer to an object type

```diff
@@ -1,13 +1,13 @@
 } else {
 /* Data is not copied */
 /* If the last unsent pbuf is of type PBUF_ROM, try to extend it. */
 struct pbuf *p;
 for (p = last_unsent->p; p->next != NULL; p = p->next);
 if (((p->type_internal & (PBUF_TYPE_FLAG_STRUCT_DATA_CONTIGUOUS | PBUF_TYPE_FLAG_DATA_VOLATILE)) == 0) &&
-(const u8_t *)p->payload + p->len == (const u8_t *)arg) {
+(p->payload + p->len) == (const u8_t *)arg) {
 LWIP_ASSERT("tcp_write: ROM pbufs cannot be oversized", pos == 0);
 extendlen = seglen;
 } else {
 if ((concat_p = pbuf_alloc(PBUF_RAW, seglen, PBUF_ROM)) == NULL) {
 LWIP_DEBUGF(TCP_OUTPUT_DEBUG | LWIP_DBG_LEVEL_SERIOUS,
 ("tcp_write: could not allocate memory for zero-copy pbuf\n"));
```


---

## R37  ·  contiki_ng  ·  `funcArgNamesDifferent`

**Analyzer:** funcArgNamesDifferent: Function 'compower_accumulate' argument 1 names different: declaration 'a' definition 'e'. (line 7 of the snippet: `compower_accumulate(struct compower_activity *e)`)

```diff
@@ -1,13 +1,13 @@
 compower_init(void)
 {
 compower_clear(&compower_idle_activity);
 }
 /*---------------------------------------------------------------------------*/
 void
 compower_accumulate(struct compower_activity *e)
 {
 static uint64_t last_listen, last_transmit;
 uint64_t listen, transmit;
 
 energest_flush();
-
+}
```


---

## R38  ·  mqtt_c  ·  `constVariablePointer`

**Analyzer:** constVariablePointer: Variable 'buffer' can be declared as pointer to const (line 7 of the snippet: `uint8_t *buffer;`)

```diff
@@ -1,13 +1,7 @@
-
-return len;
-}
-
-ssize_t mqtt_pal_recvall(mqtt_pal_socket_handle fd, void* buf, size_t bufsz, int flags) {
-int rc = MQTT_OK;
-uint8_t *buffer;
+const uint8_t *buffer;
 size_t length;
 size_t remaining_bytes = bufsz;
-uint8_t *walker = buf;
+const uint8_t *walker = buf;
 unsigned int status;
 
 if (rc == MQTT_ERROR_SOCKET_ERROR) {
```


---

## R39  ·  freertos_plus_tcp  ·  `misra-c2012-8.9`

**Analyzer:** MISRA C:2012 Rule 8.9 (line 7 of the snippet: `static const ARM_ETH_MAC_CAPABILITIES MAC_DriverCapabilities = {`)

*Rule in short (our paraphrase):* an object used in only one function should be defined inside that function

```diff
@@ -1,13 +1,13 @@
 static const ARM_DRIVER_VERSION MAC_DriverVersion = {
 ARM_ETH_MAC_API_VERSION,
 ARM_ETH_MAC_DRV_VERSION
 };
 
 /* Driver Capabilities */
 static const ARM_ETH_MAC_CAPABILITIES MAC_DriverCapabilities = {
-0,                                /* checksum_offload_rx_ip4  */
-0,                                /* checksum_offload_rx_ip6  */
-0,                                /* checksum_offload_rx_udp  */
-0,                                /* checksum_offload_rx_tcp  */
-0,                                /* checksum_offload_rx_icmp */
-0,                                /* checksum_offload_tx_ip4  */
+0U,                               /* checksum_offload_rx_ip4  */
+0U,                               /* checksum_offload_rx_ip6  */
+0U,                               /* checksum_offload_rx_udp  */
+0U,                               /* checksum_offload_rx_tcp  */
+0U,                               /* checksum_offload_rx_icmp */
+0U,                               /* checksum_offload_tx_ip4  */
```


---

## R40  ·  lwip  ·  `misra-c2012-21.6`

**Analyzer:** MISRA C:2012 Rule 21.6 (line 7 of the snippet: `#include <stdio.h>  /* snprintf */`)

*Rule in short (our paraphrase):* the standard library input/output functions (<stdio.h>) should not be used

```diff
@@ -1,13 +1,11 @@
 #include "lwip/mem.h"
 #include "lwip/def.h"
 #include "lwip/sys.h"
 #include "lwip/stats.h"
 #include "lwip/err.h"
 
-#include <stdio.h>  /* snprintf */
 #include <string.h>
 
 #if MEM_LIBC_MALLOC
 #include <stdlib.h> /* for malloc()/free() */
 #endif
-
```


---

## R41  ·  freertos_plus_tcp  ·  `bugprone-switch-missing-default-case`

**Analyzer:** bugprone-switch-missing-default-case: switching on non-enum value without default case may not cover all cases (line 7 of the snippet: `switch (mode & ARM_ETH_PHY_DUPLEX_Msk) {`)

```diff
@@ -1,13 +1,15 @@
 val |= PHY_CR_SPEED;
 break;
 default:
 return ARM_DRIVER_ERROR_UNSUPPORTED;
 }
 
 switch (mode & ARM_ETH_PHY_DUPLEX_Msk) {
 case ARM_ETH_PHY_DUPLEX_HALF:
 break;
 case ARM_ETH_PHY_DUPLEX_FULL:
 val |= PHY_CR_DPLX;
 break;
+default:
+return ARM_DRIVER_ERROR_UNSUPPORTED;
 }
```


---

## R42  ·  mbedtls  ·  `misra-c2012-20.5`

**Analyzer:** MISRA C:2012 Rule 20.5 (line 7 of the snippet: `#undef PSA_CHK`)

*Rule in short (our paraphrase):* #undef should not be used

```diff
@@ -1,13 +1,10 @@
 /* Now compute HASH(okey + inner_hash) */
-PSA_CHK(psa_hash_setup(&operation, hash_alg));
-PSA_CHK(psa_hash_update(&operation, key_buf, block_size));
-PSA_CHK(psa_hash_update(&operation, output, hash_size));
-PSA_CHK(psa_hash_finish(&operation, output, hash_size, &hash_length));
+psa_hash_setup(&operation, hash_alg);
+psa_hash_update(&operation, key_buf, block_size);
+psa_hash_update(&operation, output, hash_size);
+psa_hash_finish(&operation, output, hash_size, &hash_length);
 
-#undef PSA_CHK
-
-cleanup:
 mbedtls_platform_zeroize(key_buf, MAX_HASH_BLOCK_LENGTH);
 mbedtls_platform_zeroize(aux_out, PSA_HASH_MAX_SIZE);
 
 psa_hash_abort(&operation);
```


---

## R43  ·  lwip  ·  `misra-c2012-20.7`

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
+#define LWIP_UNUSED_ARG(x) (void)(x)
 #endif /* LWIP_UNUSED_ARG */
 
 /** LWIP_PROVIDE_ERRNO==1: Let lwIP provide ERRNO values and the 'errno' variable.
 * If this is disabled, cc.h must either define 'errno', include <errno.h>,
 * define LWIP_ERRNO_STDINCLUDE to get <errno.h> included or
 * define LWIP_ERRNO_INCLUDE to <errno.h> or equivalent.
```


---

## R44  ·  mcuboot  ·  `misra-c2012-20.5`

**Analyzer:** MISRA C:2012 Rule 20.5 (line 7 of the snippet: `#undef STRUCT_PACKED`)

*Rule in short (our paraphrase):* #undef should not be used

```diff
@@ -1,13 +1,13 @@
-
 #ifdef __cplusplus
 extern "C" {
 #endif
 
 #if defined(STRUCT_PACKED)
 #undef STRUCT_PACKED
 #endif
 
 #if defined(__IAR_SYSTEMS_ICC__)
 #define STRUCT_PACKED __packed struct
 #else
-#define STRUCT_PACKED struct __attribute__((__packed__))
+#define STRUCT_PACKED struct __attribute__((packed))
+#endif
```


---

## R45  ·  tinyusb  ·  `bugprone-easily-swappable-parameters`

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

## R46  ·  mbedtls  ·  `cert-err33-c`

**Analyzer:** cert-err33-c: the value returned by this function should not be disregarded; neglecting it may lead to errors (line 7 of the snippet: `signal(SIGPIPE, SIG_IGN);`)

```diff
@@ -1,13 +1,15 @@
 }
 
 wsa_init_done = 1;
 }
 #else
 #if !defined(EFIX64) && !defined(EFI32)
-signal(SIGPIPE, SIG_IGN);
+if (signal(SIGPIPE, SIG_IGN) == SIG_ERR) {
+// Handle error
+}
 #endif
 #endif
 return 0;
 }
 
 /*
```


---

## R47  ·  threadx  ·  `misra-c2012-20.5`

**Analyzer:** MISRA C:2012 Rule 20.5 (line 7 of the snippet: `#undef TX_DISABLE_STACK_FILLING`)

*Rule in short (our paraphrase):* #undef should not be used

```diff
@@ -1,13 +1,5 @@
-checking is enabled (TX_ENABLE_STACK_CHECKING is defined), the TX_DISABLE_STACK_FILLING
-define is negated, thereby forcing the stack fill which is necessary for the stack checking
-logic.  */
-
 #ifndef TX_MISRA_ENABLE
 #ifdef TX_ENABLE_STACK_CHECKING
-#undef TX_DISABLE_STACK_FILLING
+#define TX_DISABLE_STACK_FILLING
 #endif
 #endif
-
-
-/* Define the TX_THREAD control block extensions for this port. The main reason
-for the multiple macros is so that backward compatibility can be maintained with
```


---

## R48  ·  threadx  ·  `bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp`

**Analyzer:** bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp: declaration uses identifier '__disable_interrupts', which is a reserved identifier (line 7 of the snippet: `__attribute__( ( always_inline ) ) static inline unsigned int __disable_interrupts(void)`)

```diff
@@ -1,13 +1,13 @@
 __asm__ volatile ("" : : : "memory");
 #else
 __asm__ volatile ("MSR  PRIMASK,%0": : "r" (int_posture): "memory");
 #endif
 }
 
-__attribute__( ( always_inline ) ) static inline unsigned int __disable_interrupts(void)
+__attribute__((always_inline)) static inline unsigned int custom_disable_interrupts(void)
 {
 unsigned int int_posture;
 
 int_posture = __get_interrupt_posture();
 
 #ifdef TX_PORT_USE_BASEPRI
```


---

## R49  ·  tinyusb  ·  `misra-c2012-20.10`

**Analyzer:** MISRA C:2012 Rule 20.10 (line 7 of the snippet: `#define TU_STRCAT(a, b)       a##b                ///< concat without expand`)

*Rule in short (our paraphrase):* the # and ## preprocessor operators should not be used

```diff
@@ -1,13 +1,11 @@
-
 #pragma once
 
 #define TU_TOKEN(x)           x
 #define TU_STRING(x)          #x                  ///< stringify without expand
 #define TU_XSTRING(x)         TU_STRING(x)        ///< expand then stringify
 #define TU_STRCAT(a, b)       a##b                ///< concat without expand
 #define TU_STRCAT3(a, b, c)   a##b##c             ///< concat without expand
 #define TU_XSTRCAT(a, b)      TU_STRCAT(a, b)     ///< expand then concat
 #define TU_XSTRCAT3(a, b, c)  TU_STRCAT3(a, b, c) ///< expand then concat 3 tokens
 
-#define TU_INCLUDE_PATH(_dir,_file) TU_XSTRING( TU_TOKEN(_dir)TU_TOKEN(_file) )
-
+#define TU_INCLUDE_PATH(_dir,_file) TU_XSTRING(TU_TOKEN(_dir)TU_TOKEN(_file))
```


---

## R50  ·  threadx  ·  `misra-c2012-15.6`

**Analyzer:** MISRA C:2012 Rule 15.6 (line 7 of the snippet: `if (interrupt_save != 0)`)

*Rule in short (our paraphrase):* bodies of if/else/loops should always be compound statements { }

```diff
@@ -1,13 +1,9 @@
 interrupt_save = __get_interrupt_posture();
 __set_basepri_value(0);
 __set_basepri_value(interrupt_save);
 #else
 interrupt_save = __disable_irq();
 __enable_irq();
 if (interrupt_save != 0)
 __disable_irq();
 #endif
-}
-}
-
-
```

