#!/bin/bash
# Build cppcheck 2.13.0 (same version as the Colab harvest, Ubuntu 24.04 apt) into $HPCVAULT/tools.
# Run on the Alex login node: bash -l scripts/rq3/build_cppcheck.sh
set -euo pipefail
VER=2.13.0
PREFIX=$HPCVAULT/tools/cppcheck-2.13
SRC=$HPCVAULT/tools/src
mkdir -p "$SRC"
module load cmake/3.31.9
cd "$SRC"
[ -f cppcheck-$VER.tar.gz ] || wget -q https://github.com/danmar/cppcheck/archive/refs/tags/$VER.tar.gz -O cppcheck-$VER.tar.gz
rm -rf cppcheck-$VER && tar xzf cppcheck-$VER.tar.gz
cd cppcheck-$VER && mkdir -p build && cd build
# FILESDIR: where cppcheck looks for addons (misra.py) and cfg files at run time.
cmake .. -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" -DFILESDIR="$PREFIX/share/cppcheck" \
         -DUSE_MATCHCOMPILER=ON -DBUILD_GUI=OFF -DHAVE_RULES=OFF -DBUILD_TESTS=OFF
nice make -j8
make install
"$PREFIX/bin/cppcheck" --version
