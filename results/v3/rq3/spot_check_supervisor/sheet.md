# RQ3 manual review (blind)

Labels (judge the CHANGE, not the original code):
- **C** correct: the reported problem is addressed and the program still does the same thing
- **B** behaviour changed / broken: logic deleted or altered, would change what the program does
- **N** not addressed: the change does not deal with the reported issue (cosmetic, unrelated, or nothing)
- **U** unsure: cannot tell from the snippet

Indentation-only differences are hidden in the diffs (the models often drop indentation; it does not
change C semantics). Lines starting with `-` were removed, `+` added.

40 items. Write your label in `labels.csv` (column `label`).

---

## S01  ·  freertos  ·  `misra-c2012-8.9`

**Analyzer:** MISRA C:2012 Rule 8.9 (line 7 of the snippet: `STATIC const volatile UBaseType_t uxTopUsedPriority = configMAX_PRIORITIES - 1U;`)

*Rule in short (our paraphrase):* an object used in only one function should be defined inside that function

```diff
@@ -1,13 +1,13 @@
 PRIVILEGED_DATA STATIC volatile TickType_t xNextTaskUnblockTime = ( TickType_t ) 0U; /* Initialised to portMAX_DELAY before the scheduler starts. */
 PRIVILEGED_DATA STATIC TaskHandle_t xIdleTaskHandles[ configNUMBER_OF_CORES ];       /**< Holds the handles of the idle tasks.  The idle tasks are created automatically when the scheduler is started. */
 
 /* Improve support for OpenOCD. The kernel tracks Ready tasks via priority lists.
 * For tracking the state of remote threads, OpenOCD uses uxTopUsedPriority
 * to determine the number of priority lists to read back from the remote target. */
-STATIC const volatile UBaseType_t uxTopUsedPriority = configMAX_PRIORITIES - 1U;
+const volatile UBaseType_t uxTopUsedPriority = configMAX_PRIORITIES - 1U;
 
 /* Context switches are held pending while the scheduler is suspended.  Also,
 * interrupts must not manipulate the xStateListItem of a TCB, or any of the
 * lists the xStateListItem can be referenced from, if the scheduler is suspended.
 * If an interrupt needs to unblock a task while the scheduler is suspended then it
 * moves the task's event list item into the xPendingReadyList, ready for the
```

---

## S02  ·  freertos  ·  `arrayIndexOutOfBounds`

**Analyzer:** arrayIndexOutOfBounds: Array '"IDLE"[5]' accessed at index 8, which is out of bounds. (line 7 of the snippet: `cIdleName[ xIdleTaskNameIndex ] = configIDLE_TASK_NAME[ xIdleTaskNameIndex ];`)

```diff
@@ -1,13 +1,17 @@
 /* coverity[misra_c_2012_rule_14_3_violation] */
 for( xIdleTaskNameIndex = 0U; xIdleTaskNameIndex < ( configMAX_TASK_NAME_LEN - taskRESERVED_TASK_NAME_LENGTH ); xIdleTaskNameIndex++ )
 {
 /* MISRA Ref 18.1.1 [Configuration dependent bounds checking] */
 /* More details at: https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/main/MISRA.md#rule-181. */
 /* coverity[misra_c_2012_rule_18_1_violation] */
+if(xIdleTaskNameIndex < sizeof(configIDLE_TASK_NAME)) {
 cIdleName[ xIdleTaskNameIndex ] = configIDLE_TASK_NAME[ xIdleTaskNameIndex ];
+} else {
+break;
+}
 
 if( cIdleName[ xIdleTaskNameIndex ] == ( char ) 0x00 )
 {
 break;
 }
 else
```

---

## S03  ·  mbedtls  ·  `bugprone-assignment-in-if-condition`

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

## S04  ·  freertos_plus_tcp  ·  `uninitvar`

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

## S05  ·  nuttx  ·  `misra-c2012-14.4`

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

## S06  ·  mbedtls  ·  `cert-err33-c`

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

## S07  ·  lwip  ·  `cert-err33-c`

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

---

## S08  ·  tinyusb  ·  `bugprone-easily-swappable-parameters`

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

## S09  ·  contiki_ng  ·  `constParameterPointer`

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

## S10  ·  mbedtls  ·  `misra-c2012-17.3`

**Analyzer:** MISRA C:2012 Rule 17.3 (line 7 of the snippet: `if (getaddrinfo(host, port, &hints, &addr_list) != 0) {`)

*Rule in short (our paraphrase):* a function must be declared before it is called (no implicit declaration)

```diff
@@ -1,13 +1,14 @@
 /* Do name resolution with both IPv6 and IPv4 */
 memset(&hints, 0, sizeof(hints));
 hints.ai_family = AF_UNSPEC;
 hints.ai_socktype = proto == MBEDTLS_NET_PROTO_UDP ? SOCK_DGRAM : SOCK_STREAM;
 hints.ai_protocol = proto == MBEDTLS_NET_PROTO_UDP ? IPPROTO_UDP : IPPROTO_TCP;
 
-if (getaddrinfo(host, port, &hints, &addr_list) != 0) {
+int result = getaddrinfo(host, port, &hints, &addr_list);
+if (result != 0) {
 return MBEDTLS_ERR_NET_UNKNOWN_HOST;
 }
 
 /* Try the sockaddrs until a connection succeeds */
 ret = MBEDTLS_ERR_NET_UNKNOWN_HOST;
 for (cur = addr_list; cur != NULL; cur = cur->ai_next) {
```

---

## S11  ·  freertos  ·  `clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling`

**Analyzer:** clang-analyzer-security.insecureAPI.DeprecatedOrUnsafeBufferHandling: Call to function 'memset' is insecure as it does not provide security checks introduced in the C11 standard. Replace with analogous functions that support length arguments or provides boundary checks such as 'memset_s' in case of C11 (line 7 of the snippet: `( void ) memset( ( void * ) pxNewTCB, 0x00, sizeof( TCB_t ) );`)

```diff
@@ -1,13 +1,17 @@
 /* More details at: https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/main/MISRA.md#rule-115 */
 /* coverity[misra_c_2012_rule_11_5_violation] */
 pxNewTCB = ( TCB_t * ) pvPortMalloc( sizeof( TCB_t ) );
 
 if( pxNewTCB != NULL )
 {
+#if __STDC_VERSION__ >= 201112L
+( void ) memset_s( ( void * ) pxNewTCB, sizeof( TCB_t ), 0x00, sizeof( TCB_t ) );
+#else
 ( void ) memset( ( void * ) pxNewTCB, 0x00, sizeof( TCB_t ) );
+#endif
 
 /* Store the stack location in the TCB. */
 pxNewTCB->pxStack = pxStack;
 }
 else
 {
```

---

## S12  ·  freertos_plus_tcp  ·  `misra-c2012-8.2`

**Analyzer:** MISRA C:2012 Rule 8.2 (line 7 of the snippet: `enum phy_reg_offsets_t,`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,13 @@
 * \param[in] regoffset Register offset
 * \param[out] data Register value is read
 *
 * \return error code /ref smsc9220_error_t
 */
 enum smsc9220_error_t smsc9220_phy_regread( const struct smsc9220_eth_dev_t * dev,
-enum phy_reg_offsets_t,
+enum phy_reg_offsets_t regoffset,
 uint32_t * data );
 
 /**
 * \brief Writes the PHY register.
 *
 * \param[in] dev Ethernet device structure \ref smsc9220_eth_dev_t
```

---

## S13  ·  mqtt_c  ·  `misra-c2012-12.1`

**Analyzer:** MISRA C:2012 Rule 12.1 (line 7 of the snippet: `if (reconnecting && client->reconnect_callback != NULL) {`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,13 @@
 if (err != MQTT_OK) return err;
 
 /* Call send */
 err = (enum MQTTErrors)__mqtt_send(client);
 
 /* mqtt_reconnect will essentially be a disconnect if there is no callback */
-if (reconnecting && client->reconnect_callback != NULL) {
+if ((reconnecting != 0) && (client->reconnect_callback != NULL)) {
 MQTT_PAL_MUTEX_LOCK(&client->mutex);
 client->reconnect_callback(client, &client->reconnect_state);
 }
 
 return err;
 }
```

---

## S14  ·  lwip  ·  `misra-c2012-21.1`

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

## S15  ·  riot  ·  `misra-c2012-12.1`

**Analyzer:** MISRA C:2012 Rule 12.1 (line 7 of the snippet: `while (psize > 0 || (qsize > 0 && q)) {`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,13 @@
 }
 
 /* if q hasn't fallen off end, we have two lists to merge */
 qsize = insize;
 
 /* now we have two lists; merge them */
-while (psize > 0 || (qsize > 0 && q)) {
+while ((psize > 0) || ((qsize > 0) && (q != NULL))) {
 
 /* decide whether next element of merge comes from p or q */
 if (psize == 0) {
 /* p is empty; e must come from q. */
 e = q; q = q->next; qsize--;
 if (q == oldhead) {
```

---

## S16  ·  cmsis_rtx  ·  `misra-c2012-11.5`

**Analyzer:** MISRA C:2012 Rule 11.5 (line 7 of the snippet: `mp = osRtxMemoryPoolAlloc(osRtxInfo.mpi.memory_pool);`)

*Rule in short (our paraphrase):* conversion from void * to a pointer to an object type

```diff
@@ -1,13 +1,13 @@
 }
 
 // Allocate object memory if not provided
 if (mp == NULL) {
 if (osRtxInfo.mpi.memory_pool != NULL) {
 //lint -e{9079} "conversion from pointer to void to pointer to other type" [MISRA Note 5]
-mp = osRtxMemoryPoolAlloc(osRtxInfo.mpi.memory_pool);
+mp = (void *)osRtxMemoryPoolAlloc(osRtxInfo.mpi.memory_pool);
 #ifndef RTX_OBJ_PTR_CHECK
 } else {
 //lint -e{9079} "conversion from pointer to void to pointer to other type" [MISRA Note 5]
-mp = osRtxMemoryAlloc(osRtxInfo.mem.common, sizeof(os_memory_pool_t), 1U);
+mp = (void *)osRtxMemoryAlloc(osRtxInfo.mem.common, sizeof(os_memory_pool_t), 1U);
 #endif
 }
```

---

## S17  ·  nuttx  ·  `misra-c2012-13.3`

**Analyzer:** MISRA C:2012 Rule 13.3 (line 7 of the snippet: `info->holders[info->holdercnt++] = current->pid;`)

*Rule in short (our paraphrase):* an increment/decrement (++/--) should be the only side effect in its expression

```diff
@@ -1,13 +1,15 @@
 {
 if (info->holdercnt >= info->arraylen)
 {
 return;
 }
 
-info->holders[info->holdercnt++] = current->pid;
+info->holders[info->holdercnt] = current->pid;
+info->holdercnt++;
 current = deadlock_next(current);
 }
 while (current != entry);
+
 }
 
 /****************************************************************************
```

---

## S18  ·  threadx  ·  `misra-c2012-7.2`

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

## S19  ·  contiki_ng  ·  `misra-c2012-20.9`

**Analyzer:** MISRA C:2012 Rule 20.9 (line 7 of the snippet: `#if UIP_CONF_ICMP6`)

*Rule in short (our paraphrase):* identifiers in #if must be #defined before (undefined macro evaluates to 0)

```diff
@@ -1,13 +1,12 @@
-
 /**
 * \name ICMPv6 functions
 * @{
 */
 
-#if UIP_CONF_ICMP6
+#ifdef UIP_CONF_ICMP6
 
 /**
 * The ICMP6 event.
 *
 * This event is posted to a process whenever a uIP ICMP event has occurred.
 */
```

---

## S20  ·  freertos_plus_tcp  ·  `bugprone-switch-missing-default-case`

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

## S21  ·  riot  ·  `constVariablePointer`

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

## S22  ·  rt_thread  ·  `misra-c2012-12.3`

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

## S23  ·  riot  ·  `nullPointer`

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

## S24  ·  cmsis_rtx  ·  `legacyUninitvar`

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

## S25  ·  mcuboot  ·  `misra-c2012-12.1`

**Analyzer:** MISRA C:2012 Rule 12.1 (line 7 of the snippet: `if (i > 0 && !require_all) {`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,13 @@
 /* If `require_all` is set, fail on any single fail, otherwise
 * if at least the first slot's header was read successfully,
 * then the boot loader can attempt a boot.
 *
 * Failure to read any headers is a fatal error.
 */
-if (i > 0 && !require_all) {
+if ((i > 0) && (!require_all)) {
 return 0;
 } else {
 return rc;
 }
 }
 }
```

---

## S26  ·  zephyr  ·  `bugprone-narrowing-conversions`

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

## S27  ·  zephyr  ·  `misra-c2012-8.2`

**Analyzer:** MISRA C:2012 Rule 8.2 (line 7 of the snippet: `static K_KERNEL_STACK_DEFINE(sys_work_q_stack,`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,17 @@
 * System workqueue.
 */
 
 #include <zephyr/kernel.h>
 #include <kernel_internal.h>
 
+#ifdef CONFIG_MISRA_2012
 static K_KERNEL_STACK_DEFINE(sys_work_q_stack,
+#else
+K_KERNEL_STACK_DEFINE(sys_work_q_stack,
+#endif
 CONFIG_SYSTEM_WORKQUEUE_STACK_SIZE);
 
 struct k_work_q k_sys_work_q;
 
 static void sys_work_q_init(void)
 {
```

---

## S28  ·  lwip  ·  `misra-c2012-20.7`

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

## S29  ·  mcuboot  ·  `misra-c2012-20.7`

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

## S30  ·  stm32_hal  ·  `misra-c2012-12.3`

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

## S31  ·  zephyr  ·  `bugprone-macro-parentheses`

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

## S32  ·  mbedtls  ·  `misra-c2012-20.5`

**Analyzer:** MISRA C:2012 Rule 20.5 (line 7 of the snippet: `#undef PSA_CHK`)

*Rule in short (our paraphrase):* #undef should not be used

```diff
@@ -1,13 +1,13 @@
 /* Now compute HASH(okey + inner_hash) */
 PSA_CHK(psa_hash_setup(&operation, hash_alg));
 PSA_CHK(psa_hash_update(&operation, key_buf, block_size));
 PSA_CHK(psa_hash_update(&operation, output, hash_size));
 PSA_CHK(psa_hash_finish(&operation, output, hash_size, &hash_length));
 
-#undef PSA_CHK
+#define PSA_CHK(expr) ((expr) == PSA_SUCCESS ? (void)0 : (fprintf(stderr, "Error at %s:%d\n", __FILE__, __LINE__), abort()))
 
 cleanup:
 mbedtls_platform_zeroize(key_buf, MAX_HASH_BLOCK_LENGTH);
 mbedtls_platform_zeroize(aux_out, PSA_HASH_MAX_SIZE);
 
 psa_hash_abort(&operation);
```

---

## S33  ·  tinyusb  ·  `misra-c2012-12.3`

**Analyzer:** MISRA C:2012 Rule 12.3 (line 7 of the snippet: `} linear, wrapped;`)

*Rule in short (our paraphrase):* the comma operator should not be used (incl. several declarators in one declaration)

```diff
@@ -1,13 +1,17 @@
 } tu_fifo_t;
 
 typedef struct {
 struct {
 uint16_t len; // length
 uint8_t *ptr; // buffer pointer
-} linear, wrapped;
+} linear;
+struct {
+uint16_t len; // length
+uint8_t *ptr; // buffer pointer
+} wrapped;
 } tu_fifo_buffer_info_t;
 
 // Access mode for hardware fifo read/write
 typedef struct {
 uint8_t   data_stride;
 uintptr_t param;
```

---

## S34  ·  cmsis_rtx  ·  `misra-c2012-17.8`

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

## S35  ·  riot  ·  `bugprone-branch-clone`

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

## S36  ·  lwip  ·  `bugprone-too-small-loop-variable`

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

## S37  ·  nuttx  ·  `bugprone-multi-level-implicit-pointer-conversion`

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

## S38  ·  mbedtls  ·  `constVariablePointer`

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

## S39  ·  contiki_ng  ·  `misra-c2012-8.2`

**Analyzer:** MISRA C:2012 Rule 8.2 (line 7 of the snippet: `uint8_t tcpip_output(const uip_lladdr_t *);`)

*Rule in short (our paraphrase):* 

```diff
@@ -1,13 +1,12 @@
 void tcpip_input(void);
 
 /**
 * \brief Output packet to layer 2
 * The eventual parameter is the MAC address of the destination.
 */
-uint8_t tcpip_output(const uip_lladdr_t *);
+uint8_t tcpip_output(const uip_lladdr_t *lladdr);
 
 /**
 * \brief This function does address resolution and then calls tcpip_output
 */
 void tcpip_ipv6_output(void);
-
```

---

## S40  ·  mcuboot  ·  `bugprone-macro-parentheses`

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
