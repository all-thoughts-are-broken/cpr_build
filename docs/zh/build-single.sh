#!/usr/bin/env bash
# 把分章文档拼成单文件，便于离线阅读/全文搜索。
set -euo pipefail
cd "$(dirname "$0")"

out="cpr-中文手册.md"
files=(01-快速开始.md 02-常用API.md 03-构建与包结构.md 04-已知限制.md)

for f in "${files[@]}"; do
  [ -f "$f" ] || { echo "缺少 $f" >&2; exit 1; }
done

{
  printf '%s\n\n' '# cpr 中文手册'
  printf '%s\n' '> 单文件版，由 `build-single.sh` 从 `docs/zh/` 下的分章文件生成，请勿直接编辑。'
  printf '%s\n' '> 配套本仓库发布的 cpr 静态包（cpr 1.14.2 / libcurl 8.23.0）。'
  printf '\n%s\n\n' '## 目录'
  for f in "${files[@]}"; do
    printf '%s\n' "- $(grep -m1 '^# ' "$f" | sed 's/^# //')"
  done
  printf '\n%s\n' '---'
  for f in "${files[@]}"; do
    printf '\n\n<!-- ==================== %s ==================== -->\n\n' "$f"
    sed -E 's/^# (.*)$/## \1/' "$f" | grep -vE '^(下一章|上一章)：'
  done
} > "$out"

echo "已生成 $out（$(wc -l < "$out") 行，$(du -h "$out" | cut -f1)）"
