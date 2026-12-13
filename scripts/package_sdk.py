#!/usr/bin/env python3
"""把 vcpkg 的静态安装树组装成自包含的 CMake 包。

输入：vcpkg_installed/<triplet>/（头文件、静态库、许可证）
输出：<stage>/cpr-<版本>-<平台>-<架构>-<工具链>-static/
          include/...                    合并后的头文件树（cpr + curl + 依赖）
          lib/*.a | lib/*.lib            静态库
          lib/cmake/cpr/cprConfig.cmake  包配置 + imported target
          share/licenses/*.txt           各组件许可证
          METADATA.txt
      <out>/<name>.zip | .tar.gz + .sha256 + meta.json

为什么要自己写 CMake 配置：vcpkg 给 cpr 装的是 `lib/cmake/cpr/cprConfig.cmake`，
它内部 `find_dependency(CURL)`，需要把 curl/openssl/zlib 的 config 也一起迁移。
这里改成「一个 target + 完整静态链接闭包」，消费方只要 find_package(cpr) 即可，
不用再关心 curl 的 find_package 链路。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

# triplet -> (platform, arch, toolchain)
TRIPLETS = {
    "x64-windows-static": ("windows", "x64", "msvc"),
    "x64-linux": ("linux", "x64", "gcc"),
}

SYSTEM_LIBS_WINDOWS = [
    "advapi32",
    "bcrypt",
    "crypt32",
    "gdi32",
    "iphlpapi",
    "kernel32",
    "normaliz",
    "ole32",
    "secur32",
    "shell32",
    "shlwapi",
    "user32",
    "userenv",
    "version",
    "wldap32",
    "ws2_32",
]

SYSTEM_LIBS_LINUX = ["m", "pthread", "dl", "rt"]

PLATFORMS = {
    "windows": {
        "lib_suffix": ".lib",
        "system_libs": SYSTEM_LIBS_WINDOWS,
        "archive": "zip",
        "group_archives": False,
    },
    "linux": {
        "lib_suffix": ".a",
        "system_libs": SYSTEM_LIBS_LINUX,
        "archive": "tgz",
        "group_archives": True,
    },
}

REQUIRED_HEADERS = ["cpr/cpr.h", "curl/curl.h"]


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def library_key(path: Path) -> str:
    """libcpr.a -> cpr, cpr.lib -> cpr"""
    name = path.name
    for suffix in (".lib", ".a"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    if name.startswith("lib"):
        name = name[3:]
    return name.lower()


def collect_static_libs(installed: Path, suffix: str) -> list[Path]:
    libs: list[Path] = []
    for directory in (installed / "lib", installed / "lib" / "manual-link"):
        if directory.is_dir():
            libs.extend(sorted(p for p in directory.glob(f"*{suffix}") if p.is_file()))
    return libs


def collect_include_dirs(installed: Path) -> list[str]:
    candidates = ["include"]
    # 有些依赖把生成的头放在 lib/<pkg>/include 下（例如 glib 的 glibconfig.h）
    for generated in installed.rglob("curlver.h"):
        rel = generated.parent.relative_to(installed).as_posix()
        if rel not in candidates:
            candidates.append(rel)
    return [rel for rel in candidates if (installed / rel).is_dir()]


def indent(lines: list[str], prefix: str = "  ") -> str:
    return "\n".join(f"{prefix}{line}" for line in lines)


def main() -> int:
    # Windows 控制台默认不是 UTF-8（cp1252/gbk），直接 print 中文会抛 UnicodeEncodeError
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser()
    parser.add_argument("--installed", required=True, help="vcpkg_installed/<triplet>")
    parser.add_argument("--version", required=True, help="cpr 版本，例如 1.14.2")
    parser.add_argument("--triplet", default="x64-windows-static")
    parser.add_argument("--out", default="dist")
    parser.add_argument("--stage", default="stage")
    args = parser.parse_args()

    installed = Path(args.installed).resolve()
    if not installed.is_dir():
        raise SystemExit(f"找不到安装树: {installed}")

    platform, arch, toolchain = TRIPLETS.get(
        args.triplet, (args.triplet.split("-")[0], "x64", "unknown")
    )
    spec = PLATFORMS[platform]

    version = args.version.strip().lstrip("v")
    major = version.split(".")[0]
    name = f"cpr-{version}-{platform}-{arch}-{toolchain}-static"

    out_dir = Path(args.out).resolve()
    stage_dir = Path(args.stage).resolve()
    sdk = stage_dir / name

    if sdk.exists():
        shutil.rmtree(sdk)
    sdk.mkdir(parents=True)

    # --- 头文件 -----------------------------------------------------------
    headers_src = installed / "include"
    if not headers_src.is_dir():
        raise SystemExit(f"{installed} 下没有 include/")
    shutil.copytree(headers_src, sdk / "include")

    include_dirs = collect_include_dirs(installed)
    for rel in include_dirs:
        if rel == "include":
            continue
        shutil.copytree(installed / rel, sdk / rel, dirs_exist_ok=True)

    for header in REQUIRED_HEADERS:
        if not any((sdk / rel / header).is_file() for rel in include_dirs):
            raise SystemExit(
                f"缺少必需头文件 {header}（查找路径: {', '.join(include_dirs)}）"
            )

    # --- 静态库 -----------------------------------------------------------
    lib_dir = sdk / "lib"
    lib_dir.mkdir(exist_ok=True)

    shipped: list[Path] = []
    own = None
    for lib in collect_static_libs(installed, spec["lib_suffix"]):
        key = library_key(lib)
        shutil.copy2(lib, lib_dir / lib.name)
        if key == "cpr":
            own = lib.name
        else:
            shipped.append(lib)

    if own is None:
        raise SystemExit(f"{installed}/lib 下没找到 cpr 静态库")

    # --- 许可证 -----------------------------------------------------------
    licences_dir = sdk / "share" / "licenses"
    licences_dir.mkdir(parents=True)
    share = installed / "share"
    if share.is_dir():
        for copyright_file in sorted(share.glob("*/copyright")):
            shutil.copy2(copyright_file, licences_dir / f"{copyright_file.parent.name}.txt")

    # --- CMake 包 ---------------------------------------------------------
    archive_paths = [f'"${{_cpr_prefix}}/lib/{lib.name}"' for lib in shipped]
    system = [f'"{lib}"' for lib in spec["system_libs"]]
    if spec["group_archives"]:
        # GNU ld 按顺序解析归档，静态库互相依赖，让它在组内反复扫描
        link_items = ['"-Wl,--start-group"'] + archive_paths + ['"-Wl,--end-group"'] + system
    else:
        link_items = archive_paths + system

    # 必须放在 lib/cmake/<name>：这是 CMake 默认搜索的路径之一，
    # 否则用户只设 CMAKE_PREFIX_PATH 会找不到包。
    cmake_dir = sdk / "lib" / "cmake" / "cpr"
    cmake_dir.mkdir(parents=True)

    targets = "\n".join(
        [
            "# 由 cpr_build 生成，请勿手工编辑",
            "if(TARGET cpr::cpr)",
            "  return()",
            "endif()",
            "",
            'get_filename_component(_cpr_prefix "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)',
            "set(cpr_PREFIX \"${_cpr_prefix}\")",
            "",
            "set(_cpr_link_items",
            indent(link_items) if link_items else "",
            ")",
            "",
            "add_library(cpr::cpr STATIC IMPORTED)",
            "set_target_properties(cpr::cpr PROPERTIES",
            '  IMPORTED_CONFIGURATIONS "RELEASE"',
            f'  IMPORTED_LOCATION_RELEASE "${{_cpr_prefix}}/lib/{own}"',
            '  MAP_IMPORTED_CONFIG_DEBUG "RELEASE"',
            '  MAP_IMPORTED_CONFIG_RELWITHDEBINFO "RELEASE"',
            '  MAP_IMPORTED_CONFIG_MINSIZEREL "RELEASE"',
            '  IMPORTED_LINK_INTERFACE_LANGUAGES "CXX"',
            '  INTERFACE_INCLUDE_DIRECTORIES "${_cpr_prefix}/include"',
            '  INTERFACE_LINK_LIBRARIES "${_cpr_link_items}"',
            ")",
            "",
            "unset(_cpr_link_items)",
            "",
        ]
    )
    (cmake_dir / "cprTargets.cmake").write_text(targets, encoding="utf-8", newline="\n")

    config = f"""# cpr {version} -- 自包含静态包
# 用法：
#   find_package(cpr CONFIG REQUIRED)
#   target_link_libraries(app PRIVATE cpr::cpr)
cmake_minimum_required(VERSION 3.15)

set(cpr_VERSION "{version}")
set(cpr_VERSION_MAJOR "{major}")
set(cpr_FOUND TRUE)

include("${{CMAKE_CURRENT_LIST_DIR}}/cprTargets.cmake")

if(MSVC AND NOT CPR_ALLOW_DYNAMIC_CRT)
  if(NOT CMAKE_MSVC_RUNTIME_LIBRARY MATCHES "^MultiThreaded")
    message(WARNING
      "[cpr] 本包使用静态 CRT（/MT）编译，请把 CMAKE_MSVC_RUNTIME_LIBRARY 设为\\n"
      "      \\"MultiThreaded$<$<CONFIG:Debug>:Debug>\\"（并确保 CMP0091 为 NEW），\\n"
      "      否则链接会报 LNK2038。设置 CPR_ALLOW_DYNAMIC_CRT=ON 可关闭此提示。")
  endif()
endif()

if(COMMAND check_required_components)
  check_required_components(cpr)
endif()
"""
    (cmake_dir / "cprConfig.cmake").write_text(config, encoding="utf-8", newline="\n")

    version_file = f"""set(PACKAGE_VERSION "{version}")

# SameMajorVersion：同一大版本内兼容，跨大版本不兼容
if(PACKAGE_VERSION VERSION_LESS PACKAGE_FIND_VERSION)
  set(PACKAGE_VERSION_COMPATIBLE FALSE)
elseif(PACKAGE_FIND_VERSION_MAJOR STREQUAL "{major}")
  set(PACKAGE_VERSION_COMPATIBLE TRUE)
  if(PACKAGE_FIND_VERSION VERSION_EQUAL PACKAGE_VERSION)
    set(PACKAGE_VERSION_EXACT TRUE)
  endif()
else()
  set(PACKAGE_VERSION_COMPATIBLE FALSE)
endif()
"""
    (cmake_dir / "cprConfigVersion.cmake").write_text(
        version_file, encoding="utf-8", newline="\n"
    )

    # --- METADATA ---------------------------------------------------------
    lib_sha = sha256_of(lib_dir / own)
    metadata = "\n".join(
        [
            f"package          : {name}",
            f"package-version  : {version}",
            f"platform         : {platform}-{arch}-{toolchain}",
            f"built-at         : {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "",
            "upstream         : cpr 1.14.2 (via vcpkg port)",
            "upstream-url     : https://github.com/libcpr/cpr",
            "",
            f"static libs      : {own}" + "".join(f", {lib.name}" for lib in shipped),
            f"{own} sha256 : {lib_sha}",
            "",
            "features         : ssl enabled ( Windows: Schannel via curl[sspi] / Linux: OpenSSL )",
            f"system libs      : {', '.join(spec['system_libs'])}",
        ]
    ) + "\n"
    (sdk / "METADATA.txt").write_text(metadata, encoding="utf-8", newline="\n")

    # --- 归档 -------------------------------------------------------------
    out_dir.mkdir(parents=True, exist_ok=True)
    if spec["archive"] == "zip":
        archive = out_dir / f"{name}.zip"
        if archive.exists():
            archive.unlink()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
            for path in sorted(sdk.rglob("*")):
                if path.is_file():
                    bundle.write(path, arcname=f"{name}/{path.relative_to(sdk).as_posix()}")
    else:
        archive = out_dir / f"{name}.tar.gz"
        if archive.exists():
            archive.unlink()
        with tarfile.open(archive, "w:gz") as bundle:
            for path in sorted(sdk.rglob("*")):
                if path.is_file():
                    bundle.add(path, arcname=f"{name}/{path.relative_to(sdk).as_posix()}")

    digest = sha256_of(archive)
    (out_dir / f"{archive.name}.sha256").write_text(
        f"{digest}  {archive.name}\n", encoding="utf-8"
    )

    meta = {
        "version": version,
        "platform": platform,
        "arch": arch,
        "toolchain": toolchain,
        "triplet": args.triplet,
        "sdk_dir": str(sdk),
        "archive": str(archive),
        "sha256": digest,
        "size_bytes": archive.stat().st_size,
        "libs": [lib.name for lib in shipped],
        "system_libs": spec["system_libs"],
        "include_dirs": include_dirs,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    print(f"SDK    : {sdk}")
    print(f"archive: {archive} ({archive.stat().st_size / 1e6:.1f} MB)")
    print(f"sha256 : {digest}")
    print(f"libs   : {own} + {len(shipped)} 个依赖静态库")
    return 0


if __name__ == "__main__":
    sys.exit(main())
