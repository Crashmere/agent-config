#!/usr/bin/env bash
# 在运维电脑上构建；切勿在 NAS/VPS 上额外安装 Go 工具链。
set -euo pipefail
[[ $# == 1 ]] || { echo "用法：$0 <绝对输出路径>" >&2; exit 64; }
[[ $1 == /* ]] || { echo "Output path must be absolute." >&2; exit 64; }
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/recovery-tool" && pwd)
cd "$source_dir"
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o "$1" .
