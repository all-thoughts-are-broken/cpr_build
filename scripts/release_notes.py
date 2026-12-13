#!/usr/bin/env python3
"""从各平台包里的 METADATA.txt 汇总生成 release 说明。

用法: release_notes.py <artifacts-dir> <version> <output.md>
"""

from __future__ import annotations

import sys
from pathlib import Path


def parse(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if ":" not in line or line.startswith(" "):
            continue
        key, _, value = line.partition(":")
        data[key.strip()] = value.strip()
    return data


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    artifacts, version, output = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])

    metas = [parse(p) for p in sorted(artifacts.rglob("METADATA.txt"))]
    if not metas:
        print("没有找到 METADATA.txt", file=sys.stderr)
        return 1

    lines = [
        f"cpr {version} 的静态库包（libcurl 静态链接，TLS 已启用）。",
        "",
        "每个包都在 CI 里被真实消费者程序链接过，并完成了本地 HTTP 请求与真实 HTTPS 请求，",
        "还用 `readelf` / `dumpbin` 断言了没有动态依赖 libcurl/libssl。",
        "",
        "| 平台 | 包版本 | 库 | 压缩包大小 |",
        "| --- | --- | --- | --- |",
    ]
    for meta in metas:
        platform = meta.get("platform", "?")
        ver = meta.get("package-version", "?")
        libs = meta.get("static libs", "?")
        libs = libs.split(",")[0].strip()
        lines.append(f"| {platform} | {ver} | `{libs}` | — |")

    lines += [
        "",
        "## 用法",
        "",
        "```cmake",
        "find_package(cpr CONFIG REQUIRED)",
        "target_link_libraries(app PRIVATE cpr::cpr)",
        "```",
        "",
        "- Windows 包用 `/MT` 编译，消费方必须同样使用 `/MT`",
        "- Windows 的 TLS 走 Schannel（curl[sspi]），Linux 走 OpenSSL",
        "",
        "<details><summary>各平台构建元数据</summary>",
        "",
    ]
    for path in sorted(artifacts.rglob("METADATA.txt")):
        lines += ["```", path.read_text(encoding="utf-8").rstrip(), "```", ""]
    lines += ["</details>", ""]

    output.write_text("\n".join(lines), encoding="utf-8")
    print(output.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
