#!/usr/bin/env bash
# 在本地运行：通过 SSH 隧道映射服务器仅监听回环地址的 HTTP 巡检端点，供代理查看真实生产页面。
# 用法：view-tunnel.sh [start | stop | status]。默认为 start；若已有健康隧道则直接复用。
#   打开 http://127.0.0.1:<port>/<application-name>/，例如 /ledger/。
# 环境变量：VIEW_HOST（默认：vps），VIEW_PORT（默认：18180）。
set -euo pipefail

host=${VIEW_HOST:-vps}
port=${VIEW_PORT:-18180}
forward="127.0.0.1:$port:127.0.0.1:80"

healthy() { curl -fs -o /dev/null --max-time 5 "http://127.0.0.1:$port/ledger/healthz"; }
tunnel_pids() { pgrep -f "ssh .*-L $forward $host\$" || true; }
stop() { pids=$(tunnel_pids); [ -z "$pids" ] || kill $pids; }

case ${1:-start} in
  start)
    if healthy; then echo "ready http://127.0.0.1:$port/"; exit 0; fi
    stop
    if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
      echo "port $port is in use by another process; retry with a different VIEW_PORT" >&2; exit 1
    fi
    ssh -fN -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
      -L "$forward" "$host"
    for _ in 1 2 3 4 5; do healthy && { echo "ready http://127.0.0.1:$port/"; exit 0; }; sleep 1; done
    echo "the tunnel was established, but the inspection endpoint did not respond" >&2; exit 1 ;;
  stop) stop; echo "stopped" ;;
  status) healthy && echo "available http://127.0.0.1:$port/" || { echo "unavailable"; exit 1; } ;;
  -h|--help) sed -n '2,5p' "$0" ;;
  *) echo "unknown argument: $1" >&2; exit 2 ;;
esac
