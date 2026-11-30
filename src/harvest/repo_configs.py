"""Per-repo configuration for Phase 2 static-analysis harvesting.

Each entry describes how to clone a repo and which subdirectories to scan, plus the
`-I` include paths / `-D` defines needed to get cppcheck/clang-tidy past the repo's
own header sanity checks (see notebooks/colab_phase0_setup.ipynb Section 6 for why
this was necessary for FreeRTOS). `scan_paths` are relative to the repo root and are
deliberately narrow (core RTOS/crypto logic, not board-specific drivers or vendor
HALs) to keep first-pass runtime and irrelevant-noise findings manageable -- widen
these once a first real run confirms the paths/defines actually work.
"""
from __future__ import annotations

REPO_CONFIGS: dict[str, dict] = {
    "freertos": {
        "clone_url": "https://github.com/FreeRTOS/FreeRTOS-Kernel.git",
        "scan_paths": ["."],
        "include_dirs": ["include", "portable/GCC/ARM_CM3"],
        "defines": ["__GNUC__"],
        # Needs the official demo FreeRTOSConfig.h downloaded separately (see notebook
        # Section 6) and added to include_dirs at harvest time -- not a repo-relative
        # path, so it's appended by the harvest script, not listed here.
        "extra_config_url": (
            "https://raw.githubusercontent.com/FreeRTOS/FreeRTOS/main/FreeRTOS/Demo/"
            "CORTEX_LM3S811_GCC/FreeRTOSConfig.h"
        ),
    },
    "zephyr": {
        "clone_url": "https://github.com/zephyrproject-rtos/zephyr.git",
        "scan_paths": ["kernel", "lib/os"],
        "include_dirs": ["include", "kernel/include"],
        "defines": [],
        "extra_config_url": None,
    },
    "mbedtls": {
        "clone_url": "https://github.com/Mbed-TLS/mbedtls.git",
        "scan_paths": ["library"],
        "include_dirs": ["include", "library"],
        "defines": [],
        "extra_config_url": None,
    },
    "stm32_hal": {
        "clone_url": "https://github.com/STMicroelectronics/STM32CubeF4.git",
        "scan_paths": ["Drivers/STM32F4xx_HAL_Driver/Src"],
        "include_dirs": [
            "Drivers/STM32F4xx_HAL_Driver/Inc",
            "Drivers/CMSIS/Device/ST/STM32F4xx/Include",
            "Drivers/CMSIS/Include",
        ],
        "defines": ["STM32F407xx", "USE_HAL_DRIVER"],
        "extra_config_url": None,
        # Much larger repo than the others (full STM32Cube tree) -- expect a slower clone.
    },
    "contiki_ng": {
        "clone_url": "https://github.com/contiki-ng/contiki-ng.git",
        "scan_paths": ["os/sys"],
        "include_dirs": ["os", "os/sys", "os/net", "os/lib"],
        "defines": [],
        "extra_config_url": None,
    },
    "riot": {
        "clone_url": "https://github.com/RIOT-OS/RIOT.git",
        "scan_paths": ["core"],
        "include_dirs": ["core/include", "sys/include"],
        "defines": [],
        "extra_config_url": None,
    },
    "lwip": {
        "clone_url": "https://github.com/lwip-tcpip/lwip.git",
        "scan_paths": ["src/core"],
        "include_dirs": ["src/include"],
        "defines": [],
        "extra_config_url": None,
    },
    "tinyusb": {
        "clone_url": "https://github.com/hathach/tinyusb.git",
        "scan_paths": ["src"],
        "include_dirs": ["src"],
        "defines": [],
        "extra_config_url": None,
    },
}

# Second harvest wave (permissive licenses only: MIT / Apache-2.0 / BSD-3; GPL repos such as
# wolfSSL, libopencm3 and u-boot are skipped because the extracted windows would be
# redistributed as part of the dataset). Scan paths were checked against the GitHub trees
# on 2026-11-02. Include dirs are repo-relative only, so repos that need another repo's
# headers (freertos_plus_tcp needs the FreeRTOS kernel; nuttx needs generated config.h)
# will report missingInclude -- those findings are dropped as non-defects.
NEW_REPO_NAMES = ["threadx", "mcuboot", "freertos_plus_tcp", "mqtt_c", "nuttx", "rt_thread", "cmsis_rtx"]

REPO_CONFIGS.update({
    "threadx": {  # MIT
        "clone_url": "https://github.com/eclipse-threadx/threadx.git",
        "scan_paths": ["common/src"],
        "include_dirs": ["common/inc", "ports/cortex_m4/gnu/inc"],
        "defines": [],
        "extra_config_url": None,
    },
    "mcuboot": {  # Apache-2.0
        "clone_url": "https://github.com/mcu-tools/mcuboot.git",
        "scan_paths": ["boot/bootutil/src"],
        "include_dirs": ["boot/bootutil/include", "boot/bootutil/src"],
        "defines": [],
        "extra_config_url": None,
    },
    "freertos_plus_tcp": {  # MIT
        "clone_url": "https://github.com/FreeRTOS/FreeRTOS-Plus-TCP.git",
        "scan_paths": ["source"],
        "include_dirs": ["source/include", "source/portable/Compiler/GCC"],
        "defines": [],
        "extra_config_url": None,
    },
    "mqtt_c": {  # MIT
        "clone_url": "https://github.com/LiamBindle/MQTT-C.git",
        "scan_paths": ["src"],
        "include_dirs": ["include"],
        "defines": [],
        "extra_config_url": None,
    },
    "nuttx": {  # Apache-2.0
        "clone_url": "https://github.com/apache/nuttx.git",
        "scan_paths": ["sched", "mm"],
        "include_dirs": ["include"],
        "defines": [],
        "extra_config_url": None,
    },
    "rt_thread": {  # Apache-2.0
        "clone_url": "https://github.com/RT-Thread/rt-thread.git",
        "scan_paths": ["src"],
        "include_dirs": ["include"],
        "defines": [],
        "extra_config_url": None,
    },
    "cmsis_rtx": {  # Apache-2.0 (CMSIS 5, RTX5 kernel)
        "clone_url": "https://github.com/ARM-software/CMSIS_5.git",
        "scan_paths": ["CMSIS/RTOS2/RTX/Source"],
        "include_dirs": ["CMSIS/RTOS2/RTX/Include", "CMSIS/RTOS2/Include", "CMSIS/Core/Include"],
        "defines": [],
        "extra_config_url": None,
    },
})
