#!/bin/sh
# Builds the Kindle viewer (static ARMv7 binary) into kindle/bin/viewer. Needs curl, tar, xz, sha256sum; x86_64 Linux.
set -eu
cd "$(dirname "$0")"; mkdir -p ../build; B=$(cd ../build && pwd)
ZIG=zig-linux-x86_64-0.13.0; ZLIB=zlib-1.3.1
get() { # url sha256 file
  [ -f "$B/$3" ] || curl -fsSL --retry 3 "$1" -o "$B/$3"
  echo "$2  $B/$3" | sha256sum -c - >/dev/null; }
get https://ziglang.org/download/0.13.0/$ZIG.tar.xz d45312e61ebcc48032b77bc4cf7fd6915c11fa16e4aad116b66c9468211230ea $ZIG.tar.xz
get https://github.com/madler/zlib/releases/download/v1.3.1/$ZLIB.tar.gz 9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23 $ZLIB.tar.gz
[ -d "$B/$ZIG" ] || tar xf "$B/$ZIG.tar.xz" -C "$B"
[ -d "$B/$ZLIB" ] || tar xf "$B/$ZLIB.tar.gz" -C "$B"
Z=$B/$ZLIB
"$B/$ZIG/zig" cc -target arm-linux-musleabi -mcpu=cortex_a8 -Os -static -w -I"$Z" viewer.c \
  "$Z/adler32.c" "$Z/crc32.c" "$Z/inflate.c" "$Z/inffast.c" "$Z/inftrees.c" "$Z/zutil.c" "$Z/uncompr.c" -o ../kindle/bin/viewer
ls -l ../kindle/bin/viewer
