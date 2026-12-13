# 02 常用 API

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

下一章：[03 构建与包结构](03-构建与包结构.md)
