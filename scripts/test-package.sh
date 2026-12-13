#!/usr/bin/env bash
#
# 用生成的包编译消费者程序并跑测试：
#   1) 本地 HTTP：确定性断言（固定大小的 fixture）
#   2) 真实 HTTPS：验证 TLS/CA（Windows 走 Schannel，Linux 走 OpenSSL）
#
# 用法: test-package.sh <package-dir> <work-dir>
#   SKIP_NETWORK_TESTS=1  跳过第 2 步
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "用法: $0 <package-dir> <work-dir>" >&2
  exit 1
fi

package_dir="$(cd "$1" && pwd)"
work_dir="$2"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
consumer_src="${script_dir}/../tests/consumer"

build_dir="${work_dir}/consumer-build"
fixture_dir="${work_dir}/fixture"
port="${SMOKE_HTTP_PORT:-18865}"
fixture_size=200000

rm -rf "$build_dir" "$fixture_dir"
mkdir -p "$fixture_dir"

python3 - "$fixture_dir/blob.bin" "$fixture_size" <<'PY'
import sys
size = int(sys.argv[2])
data = bytes((i * 37 + 11) % 256 for i in range(size))
with open(sys.argv[1], "wb") as f:
    f.write(data)
PY

server_log="${work_dir}/http-server.log"
python3 -m http.server "$port" --bind 127.0.0.1 --directory "$fixture_dir" >"$server_log" 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT

ready=0
for _ in $(seq 1 50); do
  if curl -fsS -o /dev/null "http://127.0.0.1:${port}/blob.bin" 2>/dev/null; then
    ready=1
    break
  fi
  sleep 0.2
done
if [[ "$ready" -ne 1 ]]; then
  echo "本地 HTTP 服务没起来：" >&2
  cat "$server_log" >&2 || true
  exit 1
fi

echo "==> 编译消费者（CMAKE_PREFIX_PATH=${package_dir}）"
cmake -S "$consumer_src" -B "$build_dir" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="$package_dir" \
  -Dcpr_DIR="$package_dir/cmake/cpr" >/dev/null
cmake --build "$build_dir" --parallel

exe="${build_dir}/bin/cpr_smoke"
[[ -x "$exe" ]] || { echo "没有生成 $exe" >&2; exit 1; }

echo
echo "== [1/2] 本地 HTTP（断言 $fixture_size 字节）"
"$exe" "http://127.0.0.1:${port}/blob.bin" "$fixture_size"

if [[ "${SKIP_NETWORK_TESTS:-0}" == "1" ]]; then
  echo
  echo "== 已跳过公网测试"
  exit 0
fi

echo
echo "== [2/2] 真实 HTTPS（TLS/CA）"
"$exe" "https://www.baidu.com/"

echo
echo "== 静态性检查"
bash "${script_dir}/../tests/verify_static.sh" "$exe" "$package_dir" --expect system-only

echo
echo "全部测试通过 ✅"
