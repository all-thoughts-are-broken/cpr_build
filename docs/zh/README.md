# cpr 中文手册

[cpr](https://github.com/libcpr/cpr)（C++ Requests）的中文文档，配套本仓库发布的**静态包**。

- **版本**：cpr 1.14.2（由 vcpkg 端口提供），libcurl 8.23.0
- **平台**：Windows x64（MSVC `/MT`）、Linux x64（GCC，纯 `.a`）
- **示例验证**：`tests/consumer/main.cpp` 就是手册里的示例，CI 每次构建都会真发 HTTP/HTTPS 请求

> 官方英文文档：<https://docs.libcpr.org/>。本手册只补中文侧：怎么用这个包、常用 API 怎么拼、有哪些坑。

---

## 目录

| 章节 | 内容 |
| --- | --- |
| [01 快速开始](01-快速开始.md) | 包结构、CMake 引入、第一个请求 |
| [02 常用 API](02-常用API.md) | 顶层函数、Response、参数对象、Session 复用、异步、回调 |
| [03 构建与包结构](03-构建与包结构.md) | vcpkg 怎么编的、TLS 后端差异、静态链接闭包 |
| [04 已知限制与坑](04-已知限制.md) | 没有 HTTP/2、DNS 走系统解析器、证书、`/MT`、线程安全 |

## 三条阅读路线

**我只要发个 GET/POST**：01 → 02 的「顶层函数」和「常用参数对象」。

**我要做客户端 SDK**（会话复用、超时、代理、上传）：02 全章 → 04。

**我在排查"链接不上 / 请求失败"**：04 → 03。

## 一句话上手

```cmake
find_package(cpr CONFIG REQUIRED)
target_link_libraries(app PRIVATE cpr::cpr)
```

```cpp
#include <cpr/cpr.h>
cpr::Response r = cpr::Get(cpr::Url{"https://example.com/"});
```
