# cpr 中文手册

> 单文件版，由 `build-single.sh` 从 `docs/zh/` 下的分章文件生成，请勿直接编辑。
> 配套本仓库发布的 cpr 静态包（cpr 1.14.2 / libcurl 8.23.0）。

## 目录

- 01 快速开始
- 02 常用 API
- 03 构建与包结构
- 04 已知限制与坑

---


<!-- ==================== 01-快速开始.md ==================== -->

## 01 快速开始

## 1. 包里有什么

```text
cpr-1.14.2-linux-x64-gcc-static/
├── include/
│   ├── cpr/*.h            cpr 的公开头
│   ├── curl/*.h           ← cpr 的头里 #include <curl/curl.h>，所以要一起发
│   └── ...                其它依赖的头
├── lib/
│   ├── libcpr.a / cpr.lib
│   ├── libcurl.a / libcurl.lib
│   ├── libz.a / zlib.lib
│   └── libssl.a, libcrypto.a      （仅 Linux）
├── lib/cmake/cpr/
│   ├── cprConfig.cmake
│   ├── cprConfigVersion.cmake
│   └── cprTargets.cmake           ← 定义 cpr::cpr
├── share/licenses/
└── METADATA.txt
```

## 2. CMake 引入

```cmake
cmake_minimum_required(VERSION 3.20)
project(app CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(POLICY CMP0091)
  cmake_policy(SET CMP0091 NEW)
endif()
## Windows 包是 /MT 编的，消费方必须一致，否则 LNK2038；Linux 上无副作用
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

list(APPEND CMAKE_PREFIX_PATH "path/to/cpr-1.14.2-windows-x64-msvc-static")
find_package(cpr CONFIG REQUIRED)

add_executable(app main.cpp)
target_link_libraries(app PRIVATE cpr::cpr)
```

版本语义是 **SameMajorVersion**：请求 `1.14` 或 `1.0` 能匹配 1.14.2；请求 `1.15` 或 `2.0` 会被拒绝。

## 3. 第一个请求

```cpp
#include <cpr/cpr.h>
#include <cstdio>

int main() {
    cpr::Response r = cpr::Get(cpr::Url{"https://example.com/"},
                               cpr::Timeout{5000});   // 毫秒

    if (r.error.code != cpr::ErrorCode::OK) {
        std::fprintf(stderr, "请求失败：%s\n", r.error.message.c_str());
        return 1;
    }
    std::printf("status=%ld bytes=%zu 耗时=%.2fs\n",
                r.status_code, r.text.size(), r.elapsed);
    std::puts(r.text.c_str());
    return 0;
}
```

几个要点：

- **不要把 `status_code` 当成功标志**：404、500 都是"请求成功但状态码不对"，真正的失败看 `r.error.code`；
- `cpr::Timeout{5000}` 是**毫秒**，也可以传 `std::chrono::seconds(5)`；
- `r.elapsed` 是**秒**（`double`），不是毫秒；
- `r.text` 是响应体字符串；二进制内容用 `r.text` 也能拿到（`std::string` 可以存任意字节）。

## 4. 编译运行

```sh
cmake -S . -B build -DCMAKE_PREFIX_PATH=/path/to/cpr-1.14.2-linux-x64-gcc-static
cmake --build build
./build/app
```

Windows 用 `cmake -A x64`，其余一样。

## 5. 这个包和"官方 cpr"的差别

| | 官方 / vcpkg 直接装 | 本仓库的包 |
| --- | --- | --- |
| 依赖 | 需要你自己 `find_package(CURL)` 等 | 一个 target 带全部静态闭包 |
| 形态 | 动态或静态库混装 | 只有静态库，无 DLL/.so |
| Windows CRT | 取决于你的 triplet | 固定 `/MT` |
| 头文件 | 分散在各依赖 | 合并成一棵 `include/` |

---



<!-- ==================== 02-常用API.md ==================== -->

## 02 常用 API

cpr 的设计是「**函数式 + 参数对象**」：请求 = 函数名 + 一堆 `cpr::Xxx{...}` 参数。

```cpp
auto r = cpr::Get(cpr::Url{"https://api.example.com/items"},
                  cpr::Parameters{{"page", "2"}},
                  cpr::Header{{"Accept", "application/json"}},
                  cpr::Timeout{3000});
```

参数顺序无所谓（内部按类型分发），但同一个类型只能给一次。

---

## 1. 顶层函数

| 函数 | 说明 |
| --- | --- |
| `Get(...)` / `Post(...)` | GET / POST |
| `Put(...)` / `Patch(...)` / `Delete(...)` | 对应 HTTP 方法 |
| `Head(...)` / `Options(...)` | HEAD / OPTIONS |
| `Download(std::ofstream&, ...)` | 下载到**已打开**的文件流 |
| `Download(const WriteCallback&, ...)` | 下载到回调（自己写文件/内存） |
| `GetAsync(...)` 等 | 同名 + `Async`，返回 `cpr::AsyncWrapper<Response>`（可 `.get()`） |
| `MultiGetAsync(req1, req2, ...)` | 一次发多个 GET，返回 vector |

```cpp
// 同步
cpr::Response r1 = cpr::Get(cpr::Url{"https://example.com/"});

// 异步：发起后立刻返回，需要结果时 .get()
auto future = cpr::GetAsync(cpr::Url{"https://example.com/"});
cpr::Response r2 = future.get();
```

## 2. `cpr::Response`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `status_code` | `long` | HTTP 状态码（0 表示连接都没建立） |
| `text` | `std::string` | 响应体（二进制也在这里） |
| `header` | `cpr::Header`（大小写不敏感的 map） | 响应头 |
| `url` | `cpr::Url` | 最终 URL（跟随重定向后） |
| `elapsed` | `double` | 耗时，**单位秒** |
| `cookies` | `cpr::Cookies` | 服务端下发的 cookie |
| `error` | `cpr::Error` | `{code, message}`，`code == ErrorCode::OK` 才是成功 |
| `raw_header` | `std::string` | 原始响应头文本 |
| `status_line` / `reason` | `std::string` | 状态行 / 原因短语 |
| `redirect_count` | `long` | 重定向次数 |
| `primary_ip` | `std::string` | 实际连接的 IP |

**判断成功的正确姿势**：

```cpp
if (r.error.code != cpr::ErrorCode::OK) {          // 传输层失败（DNS、连接、超时、TLS）
    std::fprintf(stderr, "%s\n", r.error.message.c_str());
} else if (r.status_code != 200) {                  // 服务端返回了非 200
    std::fprintf(stderr, "HTTP %ld\n", r.status_code);
} else {
    // 正常
}
```

## 3. 常用参数对象

| 参数 | 写法 | 说明 |
| --- | --- | --- |
| URL | `cpr::Url{"https://..."}` | |
| 查询串 | `cpr::Parameters{{"k", "v"}, {"k2", "v2"}}` | 自动 URL 编码 |
| 请求头 | `cpr::Header{{"Authorization", "Bearer xxx"}}` | 可多值 |
| UA | `cpr::UserAgent{"myapp/1.0"}` | |
| 超时 | `cpr::Timeout{3000}` / `cpr::ConnectTimeout{1000}` | 毫秒 |
| 表单 | `cpr::Payload{{"user", "a"}, {"pass", "b"}}` | `application/x-www-form-urlencoded` |
| 原始体 | `cpr::Body{"{\"a\":1}"}` | 配合 `cpr::Header{{"Content-Type","application/json"}}` |
| 上传文件 | `cpr::Multipart{{"file", cpr::File{"a.png"}}, {"name", "x"}}` | multipart/form-data |
| Basic 认证 | `cpr::Authentication{"user", "pass", cpr::AuthMode::BASIC}` | 也支持 DIGEST/NTLM/NEGOTIATE |
| Bearer | `cpr::Bearer{"token"}` | |
| 代理 | `cpr::Proxies{{"http", "http://127.0.0.1:7890"}, {"https", "http://127.0.0.1:7890"}}` | 按协议 |
| 代理认证 | `cpr::ProxyAuthentication{{"http", ...}, cpr::AuthMode::BASIC}` | |
| 校验证书 | `cpr::VerifySsl{false}` | 关掉证书校验（仅调试） |
| CA 文件 | `cpr::CaInfo{fs::path{"/etc/ssl/certs/ca.pem"}}` | **仅 OpenSSL 后端有效** |
| 重定向 | `cpr::Redirect{true}` 或带次数/标志位 | 默认跟随 |
| Cookie | `cpr::Cookies{{"k", "v"}}` | 也可从 `Response::cookies` 传回 |
| 压缩 | `cpr::AcceptEncoding{{"gzip"}}` | 需要 curl 编了对应解压 |
| 断点范围 | `cpr::Range{0, 1023}` / `cpr::MultiRange{...}` | |
| 限速 | `cpr::LimitRate{...}` / `cpr::LowSpeed{...}` | |
| 绑定网卡 | `cpr::Interface{"eth0"}` | |
| 解析覆盖 | `cpr::Resolve{{"example.com:443:93.184.216.34"}}` | 绕过 DNS 直接指定 IP |
| HTTP 版本 | `cpr::HttpVersion{VERSION::V2}` | 需要 curl 支持 HTTP/2（**本包没有**） |

## 4. 回调

```cpp
// 收到数据时调用；返回 false 会中断下载
cpr::WriteCallback write_cb{[](std::string_view data, intptr_t) {
    std::fwrite(data.data(), 1, data.size(), stdout);
    return true;
}};

// 进度：downloadTotal, downloadNow, uploadTotal, uploadNow
cpr::ProgressCallback progress_cb{[](cpr_pf_arg_t dt, cpr_pf_arg_t dn,
                                     cpr_pf_arg_t ut, cpr_pf_arg_t un, intptr_t) {
    if (dt > 0) std::fprintf(stderr, "\r%lld/%lld", (long long) dn, (long long) dt);
    return true;
}};

cpr::Response r = cpr::Get(cpr::Url{url}, write_cb, progress_cb);
```

回调在**请求线程**里同步执行，别在里面做耗时操作。

## 5. Session：复用连接与配置

反复请求同一站点时，用 `Session` 复用配置和连接池：

```cpp
cpr::Session session;
session.SetOption(cpr::Url{"https://api.example.com/"});
session.SetOption(cpr::Header{{"Authorization", "Bearer xxx"}});
session.SetOption(cpr::Timeout{3000});

cpr::Response r1 = session.Get();                       // URL 固定
session.SetOption(cpr::Url{"https://api.example.com/2"});
cpr::Response r2 = session.Get();

session.SetOption(cpr::Body{"{\"a\":1}"});
session.SetOption(cpr::Header{{"Content-Type", "application/json"}});
cpr::Response r3 = session.Post();
```

也可以链式：

```cpp
cpr::Session session;
session.SetUrl(cpr::Url{url}).SetTimeout(cpr::Timeout{2000});
auto r = session.Get();
```

> **Session 不是线程安全的**：一个线程一个 Session，别共享。

## 6. 下载到文件

```cpp
// 方式一：自己打开流
std::ofstream ofs("out.bin", std::ios::binary);
cpr::Response r = cpr::Download(ofs, cpr::Url{url});

// 方式二：给路径（1.14 有 DownloadAsync(fs::path, ...) 的重载）
cpr::Response r2 = cpr::DownloadAsync(fs::path{"out2.bin"}, cpr::Url{url}).get();
```

断点续传要自己配合 `cpr::Range` 和服务端 `Accept-Ranges`。

## 7. 错误码

`r.error.code` 是 `cpr::ErrorCode` 枚举，常见值：

| 值 | 含义 |
| --- | --- |
| `OK` | 成功 |
| `COULDNT_RESOLVE_HOST` | DNS 解析失败（走系统解析器，见 [04 章](04-已知限制.md)） |
| `COULDNT_CONNECT` | 连不上（端口不通/被拦） |
| `OPERATION_TIMEDOUT` | 超时 |
| `SSL_CONNECT_ERROR` / `PEER_FAILED_VERIFICATION` | TLS 握手/证书问题 |
| `TOO_MANY_REDIRECTS` | 重定向过多 |
| `RECV_ERROR` | 收数据中断 |

`r.error.message` 是 curl 的原始错误串，排查时优先看它。

---



<!-- ==================== 03-构建与包结构.md ==================== -->

## 03 构建与包结构

## 1. 依赖链

```text
cpr 1.14.2
└── curl 8.23.0   (vcpkg 端口，default-features=false)
    ├── zlib
    └── ssl feature
        ├── Windows : sspi   → Schannel（系统 TLS，不引入 OpenSSL）
        └── Linux   : openssl → 静态 libssl.a / libcrypto.a
```

所以两个平台的**静态闭包完全不同**：

| 平台 | 包里的静态库 |
| --- | --- |
| Windows | `cpr.lib`、`libcurl.lib`、`zlib.lib` |
| Linux | `libcpr.a`、`libcurl.a`、`libssl.a`、`libcrypto.a`、`libz.a` |

## 2. 构建方式

用 vcpkg manifest + overlay triplet：

```
vcpkg.json                 # 声明依赖 cpr[ssl]
triplets/x64-windows-static.cmake   # 静态 CRT + release-only
triplets/x64-linux.cmake            # 静态库 + release-only
scripts/package_sdk.py              # 把安装树组装成自包含 CMake 包
```

`VCPKG_BUILD_TYPE` 环境变量在 vcpkg 里不生效（实测），所以 release-only 是写在 triplet 里的：

```cmake
set(VCPKG_BUILD_TYPE release)
```

依赖版本由 `vcpkg.json` 的 `builtin-baseline`（vcpkg 提交 `5d4a3dc9`，标签 `2026.10.16`）锁定。

## 3. Linux 为什么在 Debian 12 容器里编

静态库的符号引用会钉在构建时的 glibc 上。在 `ubuntu-24.04`（glibc 2.39）上构建，
归档里会出现 `__isoc23_strtol` 这类新符号，Debian 12 / Ubuntu 22.04 的用户链接时直接失败。

所以 CI 用 `container: debian:bookworm`（glibc 2.36），覆盖 Debian 12+ / Ubuntu 22.04+ / Deepin 23。

## 4. 为什么自己写 CMake 配置

vcpkg 给 cpr 装的是 `lib/cmake/cpr/cprConfig.cmake`，它内部 `find_dependency(CURL)`，
需要把 curl / openssl / zlib 的 config 也一起迁移过去，链路上任何一环缺失都会报
"Could not find a configuration file for package CURL"。

本仓库改成「**一个 imported target + 完整静态链接闭包**」：

```cmake
add_library(cpr::cpr STATIC IMPORTED)
set_target_properties(cpr::cpr PROPERTIES
  IMPORTED_LOCATION_RELEASE ".../lib/libcpr.a"
  IMPORTED_LINK_INTERFACE_LANGUAGES "CXX"
  INTERFACE_INCLUDE_DIRECTORIES ".../include"
  INTERFACE_LINK_LIBRARIES ".../lib/libcurl.a;.../lib/libssl.a;...;pthread;dl;m")
```

Linux 上还加了 `-Wl,--start-group ... -Wl,--end-group`：GNU ld 按顺序解析归档，
静态库之间互相依赖时需要在组内反复扫描。

消费方因此只需要 `find_package(cpr)`，不用再关心 curl 的查找链路。

## 5. `CURL_STATICLIB` 不用你定义

链接静态 libcurl 时，MSVC 上通常要定义 `CURL_STATICLIB`，否则 `curl.h` 会把函数声明成
`__declspec(dllimport)`。

vcpkg 的 curl 端口在 static 模式下已经把装出来的 `curl.h` 打了补丁：

```cmake
vcpkg_replace_string("${CURRENT_PACKAGES_DIR}/include/curl/curl.h"
    "#ifdef CURL_STATICLIB" "#if 1")
```

我们原样发这份头文件，所以消费者**不需要**额外定义。

## 6. 测试做了什么

| # | 测试 | 断言 |
| --- | --- | --- |
| 1 | 本地 HTTP（`python -m http.server`） | 固定 200000 字节的 fixture，断言响应体大小 |
| 2 | 真实 HTTPS（`https://www.baidu.com/`） | 状态码 200 且非空（Windows 走 Schannel，Linux 走 OpenSSL） |
| 3 | 静态性 | `readelf -d` / `dumpbin /dependents`：只允许 C/C++ 运行时和系统 DLL |

第 3 条很关键：静态库"编出来了"和"真静态"是两件事，必须看最终二进制的导入表。

## 7. 包内元数据

```
package          : cpr-1.14.2-linux-x64-gcc-static
package-version  : 1.14.2
platform         : linux-x64-gcc
upstream         : cpr 1.14.2 (via vcpkg port)
static libs      : libcurl.a, libssl.a, libcrypto.a, libz.a
features         : ssl enabled ( Windows: Schannel via curl[sspi] / Linux: OpenSSL )
```

## 8. 自己复现

```bash
git clone --depth 1 --branch 2026.10.16 https://github.com/microsoft/vcpkg.git vcpkg
./vcpkg/bootstrap-vcpkg.sh -disableMetrics
./vcpkg/vcpkg install --triplet x64-linux --overlay-triplets=triplets
python3 scripts/package_sdk.py --installed vcpkg_installed/x64-linux \
  --version 1.14.2 --triplet x64-linux --out dist --stage stage
bash scripts/test-package.sh "$PWD/stage/cpr-1.14.2-linux-x64-gcc-static" "$PWD/.verify"
```

---



<!-- ==================== 04-已知限制.md ==================== -->

## 04 已知限制与坑

## 1. 没有 HTTP/2、brotli、zstd、IDN

vcpkg 的 `curl` 端口在我们这里只开了 `ssl`（Windows 是 `sspi`），其余 feature 都没开：

| 能力 | 状态 | 影响 |
| --- | --- | --- |
| HTTP/2 | ❌ | `cpr::HttpVersion{VERSION::V2}` 会退回 HTTP/1.1；服务端可能仍然工作，但没有多路复用 |
| brotli / zstd 解压 | ❌ | 服务器若只给 `br`/`zstd` 且不认 `gzip`，响应体可能是压缩后的原始字节 |
| IDN（国际化域名） | ❌ | `中文域名.com` 这类不能直接请求，需要先转 punycode |
| `curl` 命令行 | ❌ | 只发库，不带 `curl.exe` |

想要这些，在 `vcpkg.json` 里给 `cpr` 加对应 feature（需要 `curl[http2,brotli,zstd,idn]`）后重建。

## 2. DNS 走系统解析器（和 aria2 那个仓库的结论一致）

curl 没有编 c-ares（`curl[c-ares]` 未启用），所以域名解析走 `getaddrinfo`：

- 能吃到 `/etc/hosts`、`nsswitch`、systemd-resolved、VPN 分流、Windows NRPT、系统级 DoH；
- 代价是解析是**同步**的，在请求线程里阻塞（curl 有自己的 DNS 缓存，同一进程内重复请求不会重复解析）。

如果你的场景必须指定 DNS 服务器，两个办法：编 `curl[c-ares]`，或者用 `cpr::Resolve` 直接给 IP：

```cpp
cpr::Response r = cpr::Get(cpr::Url{"https://example.com/"},
                           cpr::Resolve{{"example.com:443:93.184.216.34"}});
```

## 3. Windows 的证书走系统存储，`CaInfo` 无效

| 平台 | TLS 后端 | `cpr::CaInfo{...}` / `CaPath{...}` |
| --- | --- | --- |
| Windows | Schannel | ❌ 被忽略（curl 的 `CURLOPT_CAINFO` 在 Schannel 下无效） |
| Linux | OpenSSL | ✅ 生效 |

Windows 上要让某个自签 CA 生效，得把它装进「受信任的根证书颁发机构」。
`cpr::VerifySsl{false}` 两个平台都能关校验，但**只建议调试时用**。

## 4. `/MT` 必须一致

包里的 `.lib` 都是 `/MT`（静态 CRT）编的。消费方用 `/MD` 会：

```
LNK2038: mismatch detected for 'RuntimeLibrary'
```

```cmake
if(POLICY CMP0091)
  cmake_policy(SET CMP0091 NEW)
endif()
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
```

`cprConfig.cmake` 会在配置阶段检查并告警（`CPR_ALLOW_DYNAMIC_CRT=ON` 可关掉）。

## 5. 别和系统 libcurl 混链

包里自带 `libcurl.a` / `libcurl.lib` 和 `curl/*.h`。如果你的工程同时 `find_package(CURL)`
又链 `cpr::cpr`，会出现**两套 curl 符号**（重复定义或版本冲突）。

要么只用 `cpr::cpr`，要么别用这个包。

## 6. 头文件要统一

`cpr/cprtypes.h` 里 `#include <curl/curl.h>`，所以我们把 curl 的头一起发了。
如果你的工程 include 路径里**先**命中了系统 curl 的头（版本不一致），可能出现宏/ABI 不匹配。
排查方法：编译时加 `-H`（gcc）/ `/showIncludes`（MSVC）看实际用了哪份 `curl.h`。

## 7. `Session` 不是线程安全的

- 一个 `Session` 只能在一个线程里用；
- 多线程就用多个 `Session`（每个线程一个），或者用顶层 `cpr::Get()`（每次内部建一个 session）；
- 回调（`WriteCallback` / `ProgressCallback`）在请求线程里同步执行，别在里面阻塞。

## 8. 一些语义上的坑

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `status_code == 0` | 连接都没建立（DNS/连接/超时/TLS 失败） | 看 `r.error` |
| `elapsed` 看起来很小 | 单位是**秒**，不是毫秒 | 乘 1000 |
| `r.text` 是乱码 | 服务端返回了 br/zstd 压缩体（本包不支持解压） | 显式发 `Accept-Encoding: gzip` |
| POST 表单服务端收不到 | 用了 `cpr::Body` 而不是 `cpr::Payload` | 表单用 `Payload`，JSON 用 `Body`+`Content-Type` |
| 中文 URL 失败 | 未做 percent-encoding | 用 `cpr::Url` 前自己编码，或改用 punycode |
| 重定向后 `status_code` 是 200 但 `url` 变了 | 默认跟随重定向 | 看 `r.url` / `r.redirect_count` |
| 大文件内存爆 | 用了 `Get`（整个响应进内存） | 用 `Download(ofstream)` 或 `WriteCallback` |

## 9. 排查顺序

1. `r.error.code` / `r.error.message`（curl 原始错误）
2. `r.status_code`（HTTP 层）
3. `r.primary_ip`（连的是哪个 IP，能区分 DNS 问题还是网络问题）
4. `ldd` / `dumpbin /dependents`（是不是意外动态链接了系统 curl）
5. `METADATA.txt`（这个包到底是用什么编的）

---

