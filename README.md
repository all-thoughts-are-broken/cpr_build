# cpr static packages

[cpr](https://github.com/libcpr/cpr)（C++ Requests）的**静态库**分发包，用 vcpkg 构建，
产出标准 CMake 包：`find_package(cpr)` + `target_link_libraries(app PRIVATE cpr::cpr)`。

- Windows：`x64-windows-static`（MSVC，`/MT` 静态 CRT）
- Linux：`x64-linux`（GCC，纯 `.a`），在 `debian:bookworm` 容器里构建（glibc 2.36 基线）
- 每次 CI 都会拿产物**真编一个消费者程序**，跑本地 HTTP + 真实 HTTPS 请求，
  并用 `readelf` / `dumpbin` 断言没有动态依赖 libcurl / libssl

## 包里有什么

```text
cpr-<版本>-<平台>-<架构>-<工具链>-static/
├── include/                     cpr 与 curl 的公开头（cpr 的头里 #include <curl/curl.h>）
├── lib/
│   ├── cpr.lib / libcpr.a
│   └── curl、zlib（Linux 还有 libssl.a / libcrypto.a）
├── lib/cmake/cpr/
│   ├── cprConfig.cmake
│   ├── cprConfigVersion.cmake
│   └── cprTargets.cmake        ← cpr::cpr
├── share/licenses/
└── METADATA.txt
```

## 用法

```cmake
cmake_minimum_required(VERSION 3.20)
project(app CXX)
set(CMAKE_CXX_STANDARD 17)

if(POLICY CMP0091)
  cmake_policy(SET CMP0091 NEW)
endif()
# Windows 包是 /MT 编的，消费方必须一致，否则 LNK2038
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

list(APPEND CMAKE_PREFIX_PATH "path/to/cpr-1.14.2-windows-x64-msvc-static")
find_package(cpr CONFIG REQUIRED)

add_executable(app main.cpp)
target_link_libraries(app PRIVATE cpr::cpr)
```

```cpp
#include <cpr/cpr.h>

cpr::Response r = cpr::Get(cpr::Url{"https://example.com/"});   // 或 cpr::Post(...)
if (r.status_code == 200) std::puts(r.text.c_str());
```

## TLS 后端（两个平台不一样）

| 平台 | 后端 | 说明 |
| --- | --- | --- |
| Windows | **Schannel**（curl 的 `sspi` feature） | 走 Windows 证书存储，不需要 OpenSSL |
| Linux | **OpenSSL 3.x**（静态链接进包） | 证书用系统 CA；不随包附带 CA 文件 |

这是 vcpkg `curl` 端口的默认策略：`ssl` feature 在 Windows 上映射为 `sspi`，其他平台映射为 `openssl`。

## 能力范围

| 项 | 状态 |
| --- | --- |
| HTTP / HTTPS | ✅ |
| gzip/deflate 解压 | ✅（curl 的 zlib 依赖） |
| 重定向 / cookie / 代理 / 认证 | ✅（cpr 的封装） |
| HTTP/2 | ❌ 未启用 nghttp2 |
| brotli / zstd 压缩 | ❌ |
| IDN（国际化域名） | ❌ |
| `curl` 命令行工具 | ❌ 只发库 |

## 测试跑了什么

1. **本地 HTTP**：起 `python -m http.server`，请求一个固定 200000 字节的 fixture，断言字节数
2. **真实 HTTPS**：`https://www.baidu.com/`，验证 TLS 与证书（Windows 走 Schannel，Linux 走 OpenSSL）
3. **静态性**：`readelf -d`（Linux）/ `dumpbin /dependents`（Windows）断言没有 libcurl / libssl / zlib / VC 运行库

## 本地复现

```bash
git clone --depth 1 --branch 2026.10.16 https://github.com/microsoft/vcpkg.git vcpkg
./vcpkg/bootstrap-vcpkg.sh -disableMetrics

VCPKG_BINARY_SOURCES="clear;files,$PWD/vcpkg-cache,readwrite" \
  ./vcpkg/vcpkg install --triplet x64-linux --overlay-triplets=triplets

python3 scripts/package_sdk.py --installed vcpkg_installed/x64-linux \
  --version 1.14.2 --triplet x64-linux --out dist --stage stage

bash scripts/test-package.sh "$PWD/stage/cpr-1.14.2-linux-x64-gcc-static" "$PWD/.verify"
```

## 触发构建

- `build.yml`：手动触发（可指定 release tag / 是否发布）、推 `v*` tag、PR
- 发布流程：构建 → 打包 → 测试 → 上传 artifact → 发布 release → **把产物拉回来校验 sha256**

中文文档：

- 分章：[docs/zh/README.md](docs/zh/README.md)
- 单文件：[docs/zh/cpr-中文手册.md](docs/zh/cpr-中文手册.md)
- 重新生成：`docs/zh/build-single.sh`
