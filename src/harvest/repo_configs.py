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
}
