#!/bin/sh
# Build libtime_anchor.so + anchor_probe cho arm64 (Android).
#
# Co the build bang 1 trong 2 cach:
#   1) zig cc  (khong can NDK, khong can root)
#        pip install ziglang && sh build.sh
#   2) Android NDK
#        NDK=/duong/dan/ndk sh build.sh
#
# Khong dung libc: file chi goi syscall truc tiep -> .so khong co symbol ngoai,
# nap vao tien trinh nao cung duoc, khong so loi BIND_NOW.

set -e
cd "$(dirname "$0")"

CFLAGS="-O2 -fno-stack-protector -fPIC -ffreestanding -fno-builtin"
if [ -n "$NDK" ]; then
    CC="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android29-clang"
    echo "dung NDK: $CC"
    $CC $CFLAGS -nostdlib -shared -o libtime_anchor.so anchor.c
    $CC $CFLAGS -nostdlib -static -Wl,-e,_start -o anchor_probe anchor.c probe.c
else
    if ! command -v zig >/dev/null 2>&1; then
        ZIG=$(python3 -c "import ziglang,os;print(os.path.join(os.path.dirname(ziglang.__file__),'zig'))" 2>/dev/null || true)
        [ -n "$ZIG" ] || { echo "chua co zig. Cai: pip install ziglang  (hoac dat bien NDK)"; exit 1; }
    else
        ZIG=zig
    fi
    echo "dung: $ZIG"
    $ZIG cc -target aarch64-linux-android -nostdlib -shared $CFLAGS -fno-stack-protector -o libtime_anchor.so anchor.c
    $ZIG cc -target aarch64-linux-android -nostdlib -static $CFLAGS -Wl,-e,_start -o anchor_probe anchor.c probe.c
fi

echo "--- ket qua ---"
file libtime_anchor.so anchor_probe 2>/dev/null || true
echo "--- symbol ngoai (phai trong) ---"
readelf -sW libtime_anchor.so | awk '$7=="UND" && $8!=""' || true
echo "OK"
