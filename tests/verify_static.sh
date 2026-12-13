#!/usr/bin/env bash
# 断言消费者二进制没有动态依赖第三方库（libcurl / libssl / libcpr ...）。
# 用法: verify_static.sh <executable> <sdk-dir> [--expect fully-static|system-only]
set -euo pipefail

exe=${1:?usage: verify_static.sh <exe> <sdk> [--expect ...]}
sdk=${2:?}
expect="system-only"
[[ "${3:-}" == "--expect" ]] && expect="${4:-system-only}"

echo "=== file ==="; file "$exe"
echo "=== ldd ==="; ldd "$exe" 2>&1 || true

needed=$(readelf -dW "$exe" 2>/dev/null | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' || true)
[[ -n "$needed" ]] && { echo "=== NEEDED ==="; echo "$needed"; }

case "$expect" in
  fully-static)
    if readelf -lW "$exe" | grep -q 'INTERP'; then
      echo "NOT STATIC: 有 PT_INTERP" >&2; exit 1
    fi
    [[ -n "$needed" ]] && { echo "NOT STATIC: 有 NEEDED" >&2; exit 1; }
    echo "OK: 完全静态"
    ;;
  system-only)
    allowed='^(libc\.so\.6|libm\.so\.6|libpthread\.so\.0|libdl\.so\.2|librt\.so\.1|libstdc\+\+\.so\.6|libgcc_s\.so\.1|ld-linux[-a-z0-9]*\.so\.[0-9]+)$'
    bad=$(echo "$needed" | grep -Ev "$allowed" || true)
    if [[ -n "$bad" ]]; then
      echo "NOT SELF-CONTAINED: 依赖了 C/C++ 运行时之外的库：" >&2
      echo "$bad" >&2
      exit 1
    fi
    echo "OK: 只动态链接 C/C++ 运行时"
    ;;
  *) echo "未知 --expect: $expect" >&2; exit 2 ;;
esac

if find "$sdk" \( -name '*.so' -o -name '*.so.*' -o -name '*.dll' \) | grep -q .; then
  echo "SDK 里带了共享库，不符合静态包约定" >&2
  find "$sdk" \( -name '*.so*' -o -name '*.dll' \) >&2
  exit 1
fi
echo "OK: SDK 内没有共享库"
