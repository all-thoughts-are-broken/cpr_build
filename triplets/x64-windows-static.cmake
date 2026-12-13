# 与 vcpkg 内置 triplet 相同，外加 release-only：
# 我们只发 Release 库，构建 debug 产物只会让 CI 时间翻倍。
set(VCPKG_TARGET_ARCHITECTURE x64)
set(VCPKG_CRT_LINKAGE static)
set(VCPKG_LIBRARY_LINKAGE static)
set(VCPKG_BUILD_TYPE release)
