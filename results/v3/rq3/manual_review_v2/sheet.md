# RQ3 manual review (blind)

Labels (judge the CHANGE, not the original code):
- **C** correct: the reported problem is addressed and the program still does the same thing
- **B** behaviour changed / broken: logic deleted or altered, would change what the program does
- **N** not addressed: the change does not deal with the reported issue (cosmetic, unrelated, or nothing)
- **U** unsure: cannot tell from the snippet

Indentation-only differences are hidden in the diffs (the models often drop indentation; it does not
change C semantics). Lines starting with `-` were removed, `+` added.

46 items. Write labels in `labels.csv`.


---

## R01  ·  mcuboot  ·  `misra-c2012-10.3`

**Analyzer:** MISRA C:2012 Rule 10.3 (line 7 of the snippet: `off += csize;`)

*Rule in short (our paraphrase):* value assigned to a narrower or different essential type (e.g. int to unsigned char)

```diff
@@ -1,13 +1,10 @@
-/* Move down to previous sector, the flash_area_get_sector will
-* correct the value to real page offset
-*/
 off -= 1;
 } else {
 /* Move up to next sector */
 off += csize;
 
 if (off > end_offset) {
 /* Reached the end offset in range and already erased it */
 break;
 }
-
+}
```


---

## R02  ·  zephyr  ·  `misra-c2012-19.2`

**Analyzer:** MISRA C:2012 Rule 19.2 (line 7 of the snippet: `typedef union {`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,13 @@
-
 /*
 * A type with strong alignment requirements, similar to C11 max_align_t. It can
 * be used to force alignment of data structures allocated on the stack or as
 * return * type for heap allocators.
 */
 typedef union {
 long long       thelonglong;
 long double     thelongdouble;
 uintmax_t       theuintmax_t;
 size_t          thesize_t;
 uintptr_t       theuintptr_t;
 void            *thepvoid;
+} alignas(max_align_t) aligned_union;
```


---

## R03  ·  mcuboot  ·  `misra-c2012-17.7`

**Analyzer:** MISRA C:2012 Rule 17.7 (line 7 of the snippet: `memset(state, 0, sizeof(*state));`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,16 @@
 {
 #if defined(MCUBOOT_ENC_IMAGES)
 int image;
 int slot;
 #endif
 
 memset(state, 0, sizeof(*state));
 
 #if defined(MCUBOOT_ENC_IMAGES)
 for (image = 0; image < BOOT_IMAGE_NUMBER; ++image) {
 for (slot = 0; slot < BOOT_NUM_SLOTS; ++slot) {
 boot_enc_init(&state->enc[image][slot]);
 }
+}
+#endif
+}
```


---

## R04  ·  cmsis_rtx  ·  `bugprone-casting-through-void`

**Analyzer:** bugprone-casting-through-void: do not cast 'osRtxMessage_t *' (aka 'struct osRtxMessage_s *') to 'osRtxMessageQueue_t **' (aka 'struct (unnamed at /home/vault/b195ab/b195ab22/repos/cmsis_rtx/CMSIS/RTOS2/RTX/Include/rtx_os.h:258:9) **') through 'void *'; use reinterpret_cast instead (line 7 of the snippet: `mq = *((os_message_queue_t **)(void *)&msg[1]);`)

```diff
@@ -1,13 +1,13 @@
 const void         *ptr_src;
 void         *ptr_dst;
 
 if (msg->flags != 0U) {
 // Remove Message
 //lint -e{9079} -e{9087} "cast between pointers to different object types"
-mq = *((os_message_queue_t **)(void *)&msg[1]);
+mq = reinterpret_cast<os_message_queue_t **>(void *)&msg[1];
 MessageQueueRemove(mq, msg);
 // Free memory
 msg->id = osRtxIdInvalid;
 (void)osRtxMemoryPoolFree(&mq->mp_info, msg);
 // Check if Thread is waiting to send a Message
 if (mq->thread_list != NULL) {
```


---

## R05  ·  contiki_ng  ·  `constParameterPointer`

**Analyzer:** constParameterPointer: Parameter 'et' can be declared as pointer to const (line 7 of the snippet: `etimer_expired(struct etimer *et)`)

```diff
@@ -1,13 +1,13 @@
 * \return     True if the timer has expired.
 *
 *             This function tests if an event timer has expired and
 *             returns true or false depending on its status.
 */
 static inline bool
-etimer_expired(struct etimer *et)
+etimer_expired(const struct etimer *et)
 {
 return et->p == PROCESS_NONE;
 }
 
 /**
 * \brief      Stop a pending event timer.
```


---

## R06  ·  nuttx  ·  `misra-c2012-20.9`

**Analyzer:** MISRA C:2012 Rule 20.9 (line 7 of the snippet: `#if CONFIG_TASK_NAME_SIZE > 0`)

*Rule in short (our paraphrase):* identifiers in #if must be #defined before (undefined macro evaluates to 0)

```diff
@@ -1,13 +1,14 @@
 /* State save areas *******************************************************/
 
 /* The form and content of these fields are platform-specific.            */
 
 struct xcptcontext xcp;                /* Interrupt register save area    */
 
 #if CONFIG_TASK_NAME_SIZE > 0
 char name[CONFIG_TASK_NAME_SIZE + 1];  /* Task name (with NUL terminator) */
 #endif
 
 #if CONFIG_SCHED_STACK_RECORD > 0
 FAR void *stackrecord_pc[CONFIG_SCHED_STACK_RECORD];
 FAR void *stackrecord_sp[CONFIG_SCHED_STACK_RECORD];
+#endif
```


---

## R07  ·  zephyr  ·  `bugprone-easily-swappable-parameters`

**Analyzer:** bugprone-easily-swappable-parameters: 2 adjacent parameters of 'z_thread_stack_alloc_pool' of convertible types are easily swapped by mistake (line 7 of the snippet: `static k_thread_stack_t *z_thread_stack_alloc_pool(size_t size, int flags)`)

```diff
@@ -1,13 +1,15 @@
-};
-
 static K_THREAD_STACK_ARRAY_DEFINE(dynamic_stack, CONFIG_DYNAMIC_THREAD_POOL_SIZE,
 K_THREAD_STACK_LEN(CONFIG_DYNAMIC_THREAD_STACK_SIZE));
 SYS_BITARRAY_DEFINE_STATIC(dynamic_ba, BA_SIZE);
 
 static k_thread_stack_t *z_thread_stack_alloc_pool(size_t size, int flags)
 {
 int rv;
 size_t offset;
 k_thread_stack_t *stack;
 
 if (size > CONFIG_DYNAMIC_THREAD_STACK_SIZE) {
+// Your existing logic here
+}
+return stack;
+}
```


---

## R08  ·  zephyr  ·  `bugprone-narrowing-conversions`

**Analyzer:** bugprone-narrowing-conversions: narrowing conversion from 'size_t' (aka 'unsigned long') to signed type 'int' is implementation-defined (line 7 of the snippet: `return len;`)

```diff
@@ -1,13 +1,8 @@
 return -ENOSPC;
 }
 
 memcpy(&((uint8_t *)desc->buf)[desc->off], buf, len);
 desc->off += len;
 
-return len;
+return (int)len;
 }
-
-/** @brief Copy package with optional appending of strings.
-*
-* @ref cbprintf_package_convert is used to convert and store converted package
-* in the new location.
```


---

## R09  ·  contiki_ng  ·  `bugprone-easily-swappable-parameters`

**Analyzer:** bugprone-easily-swappable-parameters: 2 adjacent parameters of 'energest_type_set' of convertible types are easily swapped by mistake (line 7 of the snippet: `static inline void energest_type_set(energest_type_t type, uint64_t time) { }`)

```diff
@@ -1,13 +1,13 @@
 static inline void energest_init(void) { }
 
 static inline void energest_flush(void) { }
 
 static inline uint64_t energest_type_time(energest_type_t type) { return 0; }
 
 static inline void energest_type_set(energest_type_t type, uint64_t time) { }
 
 static inline void energest_on(energest_type_t type) { }
 
 static inline void energest_off(energest_type_t type) { }
 
-static inline void energest_switch(energest_type_t type_off,
+static inline void energest_switch(energest_type_t type_off, energest_type_t type_on) { }
```


---

## R10  ·  freertos  ·  `misra-c2012-11.5`

**Analyzer:** MISRA C:2012 Rule 11.5 (line 7 of the snippet: `pxStack = ( StackType_t * ) pvPortMallocStack( ( ( ( size_t ) uxStackDepth ) * sizeof( StackType_t ) ) );`)

*Rule in short (our paraphrase):* conversion from void * to a pointer to an object type

```diff
@@ -1,13 +1,12 @@
 StackType_t * pxStack;
 
 /* Allocate space for the stack used by the task being created. */
 /* MISRA Ref 11.5.1 [Malloc memory assignment] */
 /* More details at: https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/main/MISRA.md#rule-115 */
-/* coverity[misra_c_2012_rule_11_5_violation] */
 pxStack = ( StackType_t * ) pvPortMallocStack( ( ( ( size_t ) uxStackDepth ) * sizeof( StackType_t ) ) );
 
 if( pxStack != NULL )
 {
 /* Allocate space for the TCB. */
 /* MISRA Ref 11.5.1 [Malloc memory assignment] */
 /* More details at: https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/main/MISRA.md#rule-115 */
```


---

## R11  ·  nuttx  ·  `shadowFunction`

**Analyzer:** shadowFunction: Local variable 'index' shadows outer function (line 7 of the snippet: `size_t index;`)

```diff
@@ -1,13 +1,13 @@
 * Name: deadlock_contains
 ****************************************************************************/
 
 static bool deadlock_contains(FAR const struct deadlock_info_s *info,
 pid_t pid)
 {
-size_t index;
+size_t local_index;
 
-for (index = 0; index < info->holdercnt; index++)
+for (local_index = 0; local_index < info->holdercnt; local_index++)
 {
-if (info->holders[index] == pid)
+if (info->holders[local_index] == pid)
 {
 return true;
```


---

## R12  ·  cmsis_rtx  ·  `misra-c2012-11.5`

**Analyzer:** MISRA C:2012 Rule 11.5 (line 7 of the snippet: `mp = osRtxMemoryPoolAlloc(osRtxInfo.mpi.memory_pool);`)

*Rule in short (our paraphrase):* conversion from void * to a pointer to an object type

```diff
@@ -1,13 +1,10 @@
-}
-
 // Allocate object memory if not provided
 if (mp == NULL) {
 if (osRtxInfo.mpi.memory_pool != NULL) {
-//lint -e{9079} "conversion from pointer to void to pointer to other type" [MISRA Note 5]
 mp = osRtxMemoryPoolAlloc(osRtxInfo.mpi.memory_pool);
 #ifndef RTX_OBJ_PTR_CHECK
 } else {
-//lint -e{9079} "conversion from pointer to void to pointer to other type" [MISRA Note 5]
 mp = osRtxMemoryAlloc(osRtxInfo.mem.common, sizeof(os_memory_pool_t), 1U);
 #endif
 }
+}
```


---

## R13  ·  nuttx  ·  `cert-int09-c`

**Analyzer:** cert-int09-c: initial values in enum 'tstate_e' are not consistent, consider explicit initialization of all, none or only the first enumerator (line 7 of the snippet: `enum tstate_e`)

```diff
@@ -1,13 +1,15 @@
-/* This is the type of the task_state field of the TCB. NOTE: the order and
-* content of this enumeration is critical since there are some OS tables
-* indexed by these values.
-* The range of values is assumed to fit into a uint8_t in struct tcb_s.
-*/
-
 enum tstate_e
 {
 TSTATE_TASK_INVALID    = 0, /* INVALID      - The TCB is uninitialized */
 TSTATE_TASK_PENDING,        /* READY_TO_RUN - Pending preemption unlock */
 TSTATE_TASK_READYTORUN,     /* READY-TO-RUN - But not running */
 #ifdef CONFIG_SMP
 TSTATE_TASK_ASSIGNED,       /* READY-TO-RUN - Not running, but assigned to a CPU */
+TSTATE_TASK_RUNNING,         /* RUNNING - The TCB is running */
+TSTATE_TASK_SUSPENDED,      /* SUSPENDED - The TCB is suspended */
+TSTATE_TASK_DEADLINE_EXCEEDED, /* DEADLINE_EXCEEDED - The TCB missed its deadline */
+TSTATE_TASK_DEAD,           /* DEAD - The TCB is dead */
+TSTATE_TASK_DEADLOCK,       /* DEADLOCK - The TCB is deadlocked */
+TSTATE_TASK_DELETED,        /* DELETED - The TCB is deleted */
+TSTATE_TASK_UNINITIALIZED, /* UNINITIALIZED - The TCB is uninitialized */
+};
```


---

## R14  ·  nuttx  ·  `misra-c2012-14.4`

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

## R15  ·  freertos_plus_tcp  ·  `misra-c2012-2.7`

**Analyzer:** MISRA C:2012 Rule 2.7 (line 7 of the snippet: `ETH_TimeStampTypeDef * timestamp )`)

*Rule in short (our paraphrase):* a function parameter is never used

```diff
@@ -1,13 +1,14 @@
 /**
 * @brief  Tx Ptp callback.
 * @param  buff: pointer to application buffer
+* @param  timestamp: pointer to timestamp structure
 * @retval None
 */
-__weak void HAL_ETH_TxPtpCallback( uint32_t * buff,
-ETH_TimeStampTypeDef * timestamp )
+__weak void HAL_ETH_TxPtpCallback(uint32_t *buff, ETH_TimeStampTypeDef *timestamp)
 {
 /* Prevent unused argument(s) compilation warning */
-UNUSED( buff );
+UNUSED(buff);
+UNUSED(timestamp);
 
 /* NOTE : This function Should not be modified, when the callback is needed,
 * the HAL_ETH_TxPtpCallback could be implemented in the user file
```


---

## R16  ·  rt_thread  ·  `unreachableCode`

**Analyzer:** unreachableCode: Statements following 'return' will never be executed. (line 7 of the snippet: `UTEST_UNIT_RUN(test_object_name_handling);`)

```diff
@@ -1,13 +1,15 @@
 static void test_object_suite(void)
 {
 #if RT_NAME_MAX < 8
 rt_kprintf("Error: RT_NAME_MAX=%d is too small, please increase to at least 8.\n", RT_NAME_MAX);
 return;
 #endif
 UTEST_UNIT_RUN(test_object_name_handling);
 UTEST_UNIT_RUN(test_object_find_operations);
 UTEST_UNIT_RUN(test_object_info_enumeration);
 UTEST_UNIT_RUN(test_object_type_handling);
 UTEST_UNIT_RUN(test_object_error_paths);
 #ifdef RT_USING_HEAP
 UTEST_UNIT_RUN(test_custom_object_lifecycle);
+#endif
+}
```


---

## R17  ·  rt_thread  ·  `constParameterCallback`

**Analyzer:** constParameterCallback: Parameter 'tid' can be declared as pointer to const. However it seems that 'thr_tobe_inited_cleanup' is a callback function, if 'tid' is declared with const you might also need to cast function pointer(s). (line 7 of the snippet: `static void thr_tobe_inited_cleanup(struct rt_thread *tid)`)

```diff
@@ -1,13 +1,12 @@
-static char _thr_stack[UTEST_THR_STACK_SIZE];
 static void thr_tobe_inited_entry(void *param)
 {
 rt_kprintf("Hello!\n");
 }
 
 static void thr_tobe_inited_cleanup(struct rt_thread *tid)
 {
 if (tid == &thr_tobe_inited)
 {
 thr_tobe_inited_cleaned = RT_TRUE;
 }
 }
```


---

## R18  ·  stm32_hal  ·  `misra-c2012-15.5`

**Analyzer:** MISRA C:2012 Rule 15.5 (line 7 of the snippet: `return HAL_ERROR;`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,10 @@
-*/
-__weak HAL_StatusTypeDef HAL_InitTick(uint32_t TickPriority)
-{
-/* Configure the SysTick to have interrupt in 1ms time basis*/
 if (HAL_SYSTICK_Config(SystemCoreClock / (1000U / uwTickFreq)) > 0U)
 {
 return HAL_ERROR;
 }
 
 /* Configure the SysTick IRQ priority */
 if (TickPriority < (1UL << __NVIC_PRIO_BITS))
 {
 HAL_NVIC_SetPriority(SysTick_IRQn, TickPriority, 0U);
+}
```


---

## R19  ·  freertos  ·  `misra-c2012-20.9`

**Analyzer:** MISRA C:2012 Rule 20.9 (line 7 of the snippet: `#if ( configTICK_TYPE_WIDTH_IN_BITS == TICK_TYPE_WIDTH_16_BITS )`)

*Rule in short (our paraphrase):* identifiers in #if must be #defined before (undefined macro evaluates to 0)

```diff
@@ -1,13 +1,13 @@
 #define portBASE_TYPE     long
 
 typedef portSTACK_TYPE   StackType_t;
 typedef long             BaseType_t;
 typedef unsigned long    UBaseType_t;
 
 #if ( configTICK_TYPE_WIDTH_IN_BITS == TICK_TYPE_WIDTH_16_BITS )
 typedef uint16_t     TickType_t;
-#define portMAX_DELAY              ( TickType_t ) 0xffff
+#define portMAX_DELAY              ( TickType_t ) 0xffffU
 #elif ( configTICK_TYPE_WIDTH_IN_BITS == TICK_TYPE_WIDTH_32_BITS )
 typedef uint32_t     TickType_t;
 #define portMAX_DELAY              ( TickType_t ) 0xffffffffUL
-
+#endif
```


---

## R20  ·  zephyr  ·  `bugprone-macro-parentheses`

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

## R21  ·  cmsis_rtx  ·  `bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp`

**Analyzer:** bugprone-reserved-identifier,cert-dcl37-c,cert-dcl51-cpp: declaration uses identifier '__os_mutex_cb_start__', which is a reserved identifier (line 7 of the snippet: `extern const uint32_t __os_mutex_cb_start__      __attribute__((weak));`)

```diff
@@ -1,13 +1,15 @@
+extern const uint32_t os_mutex_cb_start__      __attribute__((weak));
+extern const uint32_t os_mutex_cb_length__     __attribute__((weak));
 extern const uint32_t __os_thread_cb_start__     __attribute__((weak));
 extern const uint32_t __os_thread_cb_length__    __attribute__((weak));
 extern const uint32_t __os_timer_cb_start__      __attribute__((weak));
 extern const uint32_t __os_timer_cb_length__     __attribute__((weak));
 extern const uint32_t __os_evflags_cb_start__    __attribute__((weak));
 extern const uint32_t __os_evflags_cb_length__   __attribute__((weak));
 extern const uint32_t __os_mutex_cb_start__      __attribute__((weak));
 extern const uint32_t __os_mutex_cb_length__     __attribute__((weak));
 extern const uint32_t __os_semaphore_cb_start__  __attribute__((weak));
 extern const uint32_t __os_semaphore_cb_length__ __attribute__((weak));
 extern const uint32_t __os_mempool_cb_start__    __attribute__((weak));
 extern const uint32_t __os_mempool_cb_length__   __attribute__((weak));
 extern const uint32_t __os_msgqueue_cb_start__   __attribute__((weak));
```


---

## R22  ·  lwip  ·  `misra-c2012-15.1`

**Analyzer:** MISRA C:2012 Rule 15.1 (line 7 of the snippet: `goto memerr;`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,14 @@
 queuelen, (int)TCP_SND_QUEUELEN));
 pbuf_free(p);
 goto memerr;
 }
 
 if ((seg = tcp_create_segment(pcb, p, 0, pcb->snd_lbb + pos, optflags)) == NULL) {
 goto memerr;
 }
 #if TCP_OVERSIZE_DBGCHECK
 seg->oversize_left = oversize;
 #endif /* TCP_OVERSIZE_DBGCHECK */
 #if TCP_CHECKSUM_ON_COPY
 seg->chksum = chksum;
+#endif /* TCP_CHECKSUM_ON_COPY */
```


---

## R23  ·  mcuboot  ·  `misra-c2012-17.7`

**Analyzer:** MISRA C:2012 Rule 17.7 (line 7 of the snippet: `memset(state, 0, sizeof(*state));`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,16 @@
 {
 #if defined(MCUBOOT_ENC_IMAGES)
 int image;
 int slot;
 #endif
 
+#if defined(MCUBOOT_ENC_IMAGES)
 memset(state, 0, sizeof(*state));
+#endif
 
 #if defined(MCUBOOT_ENC_IMAGES)
 for (image = 0; image < BOOT_IMAGE_NUMBER; ++image) {
 for (slot = 0; slot < BOOT_NUM_SLOTS; ++slot) {
 boot_enc_init(&state->enc[image][slot]);
 }
+#endif
```


---

## R24  ·  cmsis_rtx  ·  `misra-c2012-17.8`

**Analyzer:** MISRA C:2012 Rule 17.8 (line 7 of the snippet: `for (value >>= 1U; value != 0U; value >>= 1U)`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,14 @@
 (defined (__ARM_ARCH_8M_MAIN__ ) && (__ARM_ARCH_8M_MAIN__ == 1))    )
 __ASM ("rbit %0, %1" : "=r" (result) : "r" (value) );
 #else
 uint32_t s = (4U /*sizeof(v)*/ * 8U) - 1U; /* extra shift needed at end */
 
 result = value;                      /* r will be reversed bits of v; first get LSB of v */
 for (value >>= 1U; value != 0U; value >>= 1U)
 {
 result <<= 1U;
 result |= value & 1U;
 s--;
 }
 result <<= s;                        /* shift when v's highest bits are zero */
+#endif
```


---

## R25  ·  threadx  ·  `misra-c2012-13.3`

**Analyzer:** MISRA C:2012 Rule 13.3 (line 7 of the snippet: `TX_QUEUE_MESSAGE_COPY(source, destination, size)`)

*Rule in short (our paraphrase):* an increment/decrement (++/--) should be the only side effect in its expression

```diff
@@ -1,13 +1,13 @@
-source =       TX_VOID_TO_ULONG_POINTER_CONVERT(source_ptr);
-destination =  queue_ptr -> tx_queue_read;
-size =         queue_ptr -> tx_queue_message_size;
+source = TX_VOID_TO_ULONG_POINTER_CONVERT(source_ptr);
+destination = queue_ptr->tx_queue_read;
+size = queue_ptr->tx_queue_message_size;
 
 /* Copy message. Note that the source and destination pointers are
 incremented by the macro.  */
-TX_QUEUE_MESSAGE_COPY(source, destination, size)
+TX_QUEUE_MESSAGE_COPY(source, destination, size);
 
 #ifndef TX_DISABLE_NOTIFY_CALLBACKS
 
 /* Pickup the notify callback routine for this queue.  */
-queue_send_notify =  queue_ptr -> tx_queue_send_notify;
+queue_send_notify = queue_ptr->tx_queue_send_notify;
 #endif
```


---

## R26  ·  riot  ·  `misra-c2012-10.1`

**Analyzer:** MISRA C:2012 Rule 10.1 (line 7 of the snippet: `shift = (v > 0xFF  ) << 3; v >>= shift; r |= shift;`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,18 @@
 {
 register unsigned r; /* result of log2(v) will go here */
 register unsigned shift;
 
 /* begin{code-style-ignore} */
 r =     (v > 0xFFFF) << 4; v >>= r;
 shift = (v > 0xFF  ) << 3; v >>= shift; r |= shift;
 shift = (v > 0xF   ) << 2; v >>= shift; r |= shift;
 shift = (v > 0x3   ) << 1; v >>= shift; r |= shift;
-r |= (v >> 1);
+if (v > 0x1) {
+shift = 1;
+v >>= shift;
+r |= shift;
+}
 /* end{code-style-ignore} */
 
 return r;
+}
```


---

## R27  ·  cmsis_rtx  ·  `constVariablePointer`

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

## R28  ·  tinyusb  ·  `misra-c2012-15.5`

**Analyzer:** MISRA C:2012 Rule 15.5 (line 7 of the snippet: `return xSemaphoreGive(sem_hdl) != 0;`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,14 @@
 vSemaphoreDelete((SemaphoreHandle_t) semd_hdl);
 return true;
 }
 
 TU_ATTR_ALWAYS_INLINE static inline bool osal_semaphore_post(osal_semaphore_t sem_hdl, bool in_isr) {
 if (!in_isr) {
 return xSemaphoreGive(sem_hdl) != 0;
 } else {
 BaseType_t xHigherPriorityTaskWoken = pdFALSE;
 BaseType_t res = xSemaphoreGiveFromISR(sem_hdl, &xHigherPriorityTaskWoken);
 portYIELD_FROM_ISR(xHigherPriorityTaskWoken);
-return res != 0;
+return res == pdTRUE;
 }
+}
```


---

## R29  ·  rt_thread  ·  `bugprone-easily-swappable-parameters`

**Analyzer:** bugprone-easily-swappable-parameters: 2 adjacent parameters of 'rt_slist_remove' of similar type ('rt_slist_t *') are easily swapped by mistake (line 7 of the snippet: `rt_inline rt_slist_t *rt_slist_remove(rt_slist_t *l, rt_slist_t *n)`)

```diff
@@ -1,13 +1,13 @@
 node->next = RT_NULL;
 }
 
 return node;
 }
 
 rt_inline rt_slist_t *rt_slist_remove(rt_slist_t *l, rt_slist_t *n)
 {
 /* remove slist head */
-struct rt_slist_node *node = l;
-while (node->next && node->next != n) node = node->next;
+struct rt_slist_node *prev = l;
+while (prev->next && prev->next != n) prev = prev->next;
 
 /* remove node */
```


---

## R30  ·  lwip  ·  `bugprone-casting-through-void`

**Analyzer:** bugprone-casting-through-void: do not cast 'const u8_t *' (aka 'const unsigned char *') to 'const u16_t *' (aka 'const unsigned short *') through 'const void *'; use reinterpret_cast instead (line 7 of the snippet: `ps = (const u16_t *)(const void *)pb;`)

```diff
@@ -1,13 +1,13 @@
 if (odd && len > 0) {
 ((u8_t *)&t)[1] = *pb++;
 len--;
 }
 
 /* Add the bulk of the data */
-ps = (const u16_t *)(const void *)pb;
+ps = reinterpret_cast<const u16_t *>(const void *)pb;
 while (len > 1) {
 sum += *ps++;
 len -= 2;
 }
 
 /* Consume left-over byte, if any */
```


---

## R31  ·  mbedtls  ·  `constVariablePointer`

**Analyzer:** constVariablePointer: Variable 'frag' can be declared as pointer to const (line 7 of the snippet: `unsigned char *frag, *acc;`)

```diff
@@ -1,13 +1,13 @@
 MBEDTLS_MPS_TRACE_RETURN(0);
 }
 
 int mbedtls_mps_reader_reclaim(mbedtls_mps_reader *rd,
 int *paused)
 {
-unsigned char *frag, *acc;
+const unsigned char *frag, *acc;
 mbedtls_mps_size_t pending, commit;
 mbedtls_mps_size_t acc_len, frag_offset, frag_len;
 MBEDTLS_MPS_TRACE_INIT("mbedtls_mps_reader_reclaim");
 
 if (paused != NULL) {
 *paused = 0;
```


---

## R32  ·  mbedtls  ·  `misra-c2012-8.7`

**Analyzer:** MISRA C:2012 Rule 8.7 (line 7 of the snippet: `uint16_t mbedtls_ssl_read_version(const unsigned char version[2],`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,17 @@
 {
 tls_version_formatted = (uint16_t) tls_version;
 }
 MBEDTLS_PUT_UINT16_BE(tls_version_formatted, version, 0);
 }
 
 uint16_t mbedtls_ssl_read_version(const unsigned char version[2],
 int transport)
 {
 uint16_t tls_version = MBEDTLS_GET_UINT16_BE(version, 0);
 #if defined(MBEDTLS_SSL_PROTO_DTLS)
 if (transport == MBEDTLS_SSL_TRANSPORT_DATAGRAM) {
-tls_version =
+tls_version = MBEDTLS_GET_UINT16_BE(version, 1);
+}
+#endif
+return tls_version;
+}
```


---

## R33  ·  rt_thread  ·  `funcArgNamesDifferent`

**Analyzer:** funcArgNamesDifferent: Function 'rt_set_errno' argument 1 names different: declaration 'no' definition 'error'. (line 7 of the snippet: `void rt_set_errno(rt_err_t error)`)

```diff
@@ -1,13 +1,12 @@
-
 /**
 * @brief This function sets the global errno for the current thread.
 *
-* @param error is the errno shall be set.
+* @param no is the errno shall be set.
 */
-void rt_set_errno(rt_err_t error)
+void rt_set_errno(rt_err_t no)
 {
 rt_thread_t tid = RT_NULL;
 
 if (rt_interrupt_get_nest() != 0)
 {
 /* it's in interrupt context */
```


---

## R34  ·  mbedtls  ·  `bugprone-assignment-in-if-condition`

**Analyzer:** bugprone-assignment-in-if-condition: an assignment within an 'if' condition is bug-prone (line 7 of the snippet: `if ((ret = mbedtls_ssl_flush_output(ssl)) != 0) {`)

```diff
@@ -1,13 +1,13 @@
-}
 max_frag_len = (size_t) ret;
 
 /* CCS is copied as is, while HS messages may need fragmentation */
 if (cur->type == MBEDTLS_SSL_MSG_CHANGE_CIPHER_SPEC) {
 if (max_frag_len == 0) {
-if ((ret = mbedtls_ssl_flush_output(ssl)) != 0) {
+ret = mbedtls_ssl_flush_output(ssl);
+if (ret != 0) {
 return ret;
 }
 
 continue;
 }
-
+}
```


---

## R35  ·  contiki_ng  ·  `misra-c2012-11.5`

**Analyzer:** MISRA C:2012 Rule 11.5 (line 7 of the snippet: `while(p < (uint8_t *)stack_top) {`)

*Rule in short (our paraphrase):* conversion from void * to a pointer to an object type

```diff
@@ -1,13 +1,13 @@
 #if defined __GNUC__ && __GNUC__ >= 13
 #pragma GCC diagnostic pop
 #endif
 
 /* Note: this is expected to be called before the WDT is started! */
-p = &_stack;
+uint8_t* p = &_stack;
 while(p < (uint8_t *)stack_top) {
 *p++ = STACK_FILL;
 }
 
 #if STACK_CHECK_PERIODIC_CHECKS
 /* Start the periodic checker process */
 process_start(&stack_check_process, NULL);
```


---

## R36  ·  nuttx  ·  `variableScope`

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

## R37  ·  rt_thread  ·  `constParameterCallback`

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

## R38  ·  cmsis_rtx  ·  `misra-c2012-12.3`

**Analyzer:** MISRA C:2012 Rule 12.3 (line 7 of the snippet: `register uint32_t val, res;`)

*Rule in short (our paraphrase):* the comma operator should not be used (incl. several declarators in one declaration)

```diff
@@ -1,13 +1,14 @@
 }
 #else
 __STATIC_INLINE uint32_t atomic_inc32 (uint32_t *mem) {
 #ifdef  __ICCARM__
 #pragma diag_suppress=Pe550
 #endif
-register uint32_t val, res;
+register uint32_t val;
+register uint32_t res;
 #ifdef  __ICCARM__
 #pragma diag_default=Pe550
 #endif
 register uint32_t ret;
 
 __ASM volatile (
```


---

## R39  ·  cmsis_rtx  ·  `misra-c2012-17.8`

**Analyzer:** MISRA C:2012 Rule 17.8 (line 7 of the snippet: `for (value >>= 1U; value != 0U; value >>= 1U)`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,13 @@
 (defined (__ARM_ARCH_8M_MAIN__ ) && (__ARM_ARCH_8M_MAIN__ == 1))    )
 __ASM ("rbit %0, %1" : "=r" (result) : "r" (value) );
 #else
 uint32_t s = (4U /*sizeof(v)*/ * 8U) - 1U; /* extra shift needed at end */
 
 result = value;                      /* r will be reversed bits of v; first get LSB of v */
-for (value >>= 1U; value != 0U; value >>= 1U)
+for (uint32_t temp = value >> 1U; temp != 0U; temp >>= 1U)
 {
 result <<= 1U;
-result |= value & 1U;
+result |= temp & 1U;
 s--;
 }
 result <<= s;                        /* shift when v's highest bits are zero */
```


---

## R40  ·  mcuboot  ·  `bugprone-macro-parentheses`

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

## R41  ·  mbedtls  ·  `constVariablePointer`

**Analyzer:** constVariablePointer: Variable 'frag' can be declared as pointer to const (line 7 of the snippet: `unsigned char *frag, *acc;`)

```diff
@@ -1,13 +1,13 @@
 MBEDTLS_MPS_TRACE_RETURN(0);
 }
 
 int mbedtls_mps_reader_reclaim(mbedtls_mps_reader *rd,
 int *paused)
 {
-unsigned char *frag, *acc;
+const unsigned char *frag, *acc;
 mbedtls_mps_size_t pending, commit;
 mbedtls_mps_size_t acc_len, frag_offset, frag_len;
 MBEDTLS_MPS_TRACE_INIT("mbedtls_mps_reader_reclaim");
 
 if (paused != NULL) {
 *paused = 0;
```


---

## R42  ·  mbedtls  ·  `misra-c2012-16.6`

**Analyzer:** MISRA C:2012 Rule 16.6 (line 7 of the snippet: `switch (sig_alg) {`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,10 @@
-
-}
-
-static inline int mbedtls_ssl_tls13_sig_alg_is_supported(
-const uint16_t sig_alg)
-{
 switch (sig_alg) {
 #if defined(PSA_WANT_ALG_RSA_PKCS1V15_SIGN)
 #if defined(PSA_WANT_ALG_SHA_256)
 case MBEDTLS_TLS1_3_SIG_RSA_PKCS1_SHA256:
 break;
 #endif /* PSA_WANT_ALG_SHA_256 */
 #if defined(PSA_WANT_ALG_SHA_384)
+case MBEDTLS_TLS1_3_SIG_RSA_PKCS1_SHA384:
+break;
+#endif /* PSA_WANT_ALG_SHA_384 */
```


---

## R43  ·  freertos  ·  `clang-analyzer-core.FixedAddressDereference`

**Analyzer:** clang-analyzer-core.FixedAddressDereference: Dereference of a fixed address (line 7 of the snippet: `taskYIELD_WITHIN_API();`)

```diff
@@ -1,13 +1,10 @@
-}
-
 /* Force a reschedule if xTaskResumeAll has not already done so, we may
 * have put ourselves to sleep. */
 if( xTaskResumeAll() == pdFALSE )
 {
 taskYIELD_WITHIN_API();
 }
 else
 {
 mtCOVERAGE_TEST_MARKER();
 }
-
```


---

## R44  ·  nuttx  ·  `misra-c2012-20.5`

**Analyzer:** MISRA C:2012 Rule 20.5 (line 7 of the snippet: `#undef HAVE_GROUP_MEMBERS`)

*Rule in short (our paraphrase):* #undef should not be used

```diff
@@ -1,13 +1,12 @@
 /* We need to track group members at least for:
 *
 * - To signal all tasks in a group. (eg. SIGCHLD)
 * - _exit() to collect siblings threads.
 */
 
-#undef HAVE_GROUP_MEMBERS
-#if !defined(CONFIG_DISABLE_PTHREAD)
-#  define HAVE_GROUP_MEMBERS  1
+#define HAVE_GROUP_MEMBERS
+#if defined(CONFIG_DISABLE_PTHREAD)
+#  undef HAVE_GROUP_MEMBERS
 #endif
 
 /* Sporadic scheduling */
-
```


---

## R45  ·  zephyr  ·  `misra-c2012-2.7`

**Analyzer:** MISRA C:2012 Rule 2.7 (line 7 of the snippet: `static inline bool z_is_idle_thread_object(const struct k_thread *thread)`)

*Rule in short (our paraphrase):* a function parameter is never used

```diff
@@ -1,13 +1,14 @@
-
 static inline bool z_is_idle_thread_entry(k_thread_entry_t entry_point)
 {
 return entry_point == idle;
 }
 
 static inline bool z_is_idle_thread_object(const struct k_thread *thread)
 {
 #ifdef CONFIG_MULTITHREADING
 #ifdef CONFIG_SMP
 return thread->base.is_idle;
 #else
 return thread == &z_idle_threads[0];
+#endif
+}
```


---

## R46  ·  nuttx  ·  `bugprone-multi-level-implicit-pointer-conversion`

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

