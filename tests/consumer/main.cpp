// cpr 静态包冒烟测试：真发一个 GET，断言状态码、内容与大小。
//
//   cpr_smoke <url> [expected-bytes]
//
// 失败时打印 cpr 自己的 error code/message，便于定位。
#include <cpr/cpr.h>

#include <cstdio>
#include <cstdlib>
#include <string>

int main(int argc, char **argv) {
    if (argc < 2) {
        std::fprintf(stderr, "usage: %s <url> [expected-bytes]\n", argv[0]);
        return 2;
    }

    const std::string url = argv[1];
    const long expected = (argc > 2) ? std::atol(argv[2]) : -1;

    cpr::Response r = cpr::Get(cpr::Url{url},
                               cpr::Timeout{20000},
                               cpr::Header{{"User-Agent", "cpr_build-smoke"}});

    std::printf("%s -> status=%lld bytes=%zu\n", url.c_str(),
                static_cast<long long>(r.status_code), r.text.size());

    if (r.error.code != cpr::ErrorCode::OK) {
        std::fprintf(stderr, "FAIL: 请求出错（%d）：%s\n",
                     static_cast<int>(r.error.code), r.error.message.c_str());
        return 1;
    }
    if (r.status_code != 200) {
        std::fprintf(stderr, "FAIL: 状态码 %lld\n", static_cast<long long>(r.status_code));
        return 1;
    }
    if (r.text.empty()) {
        std::fprintf(stderr, "FAIL: 响应体为空\n");
        return 1;
    }
    if (expected >= 0 && static_cast<long>(r.text.size()) != expected) {
        std::fprintf(stderr, "FAIL: 期望 %ld 字节，实际 %zu\n", expected, r.text.size());
        return 1;
    }
    return 0;
}
