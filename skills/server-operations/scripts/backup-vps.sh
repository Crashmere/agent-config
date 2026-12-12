#!/usr/bin/env bash
# 兼容入口：当前备份总是将 NAS 与 VPS 合并打包为单个在 NAS 上构建的归档包。
set -euo pipefail
exec bash "$(dirname "$0")/backup-system.sh" "${1:-vps}"
