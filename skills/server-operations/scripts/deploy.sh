#!/usr/bin/env bash
# Unified native deploy script for personal services on nas (run as root).
# Usage: deploy.sh [deploy|rollback|portal|nginx] [project-dir]
set -euo pipefail

action=${1:-deploy}
project=${2:-$PWD}
project=$(cd -- "$project" && pwd)
cfg="$project/deploy/release.json"

[[ -f "$cfg" ]] || { echo "Missing $cfg" >&2; exit 1; }

# Parse release.json using stdlib python3 (no jq dependency).
eval "$(python3 - "$cfg" <<'PY'
import json, shlex, sys
c = json.load(open(sys.argv[1]))
app = c["app"]
port = c.get("port", "")
binary = c["binary"]
target_bin = c.get("target_binary", "portal" if app == "serverportal" else app)
build_cmd = c.get("build", ["make", "linux"])
pre_start = c.get("pre_start", [])
print(f"app={shlex.quote(app)}")
print(f"port={shlex.quote(str(port))}")
print(f"binary={shlex.quote(binary)}")
print(f"target_bin={shlex.quote(target_bin)}")
print("build_cmd=(" + " ".join(shlex.quote(x) for x in build_cmd) + ")")
print("pre_start=(" + " ".join(shlex.quote(x) for x in pre_start) + ")")
PY
)"

if [[ -z "$port" && -f "$project/deploy/portal.json" ]]; then
  port=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["port"])' "$project/deploy/portal.json")
fi
if [[ -z "$port" && "$app" == "serverportal" ]]; then
  port=18085
fi

app_root="/opt/$app"
installed_bin="$app_root/bin/$target_bin"
prev_bin="${installed_bin}.prev"

if [[ ! -d "$app_root" ]]; then
  echo "Target directory $app_root does not exist on this host." >&2
  echo "Run on nas: ssh nas 'make -C /root/src/$(basename "$project") $action'" >&2
  exit 1
fi

# Auto-enable local nas-proxy for package downloads when listening on 127.0.0.1:7890.
if [[ -z "${HTTP_PROXY:-}" ]] && (exec 3<>/dev/tcp/127.0.0.1/7890) 2>/dev/null; then
  exec 3>&-
  export http_proxy="http://127.0.0.1:7890"
  export https_proxy="http://127.0.0.1:7890"
  export HTTP_PROXY="$http_proxy"
  export HTTPS_PROXY="$https_proxy"
  export no_proxy="127.0.0.1,localhost,192.168.0.0/16,10.0.0.0/8,172.16.0.0/12,::1"
  export NO_PROXY="$no_proxy"
fi

wait_healthy() {
  local i
  for ((i = 0; i < 20; i++)); do
    if systemctl is-active --quiet "$app.service" && \
       curl --fail --silent --max-time 3 "http://127.0.0.1:${port}/healthz" >/dev/null; then
      return 0
    fi
    sleep 1
  done
  return 1
}

sync_portal() {
  if [[ -f "$project/deploy/portal.json" ]]; then
    install -m 0644 "$project/deploy/portal.json" "$app_root/config/portal.json"
    mkdir -p /opt/serverportal/registry.d
    ln -sf "$app_root/config/portal.json" "/opt/serverportal/registry.d/$app.json"
    echo "Synced portal declaration for $app."
  fi
}

sync_nginx() {
  if [[ -f "$project/deploy/nginx-location.conf" ]]; then
    install -m 0644 "$project/deploy/nginx-location.conf" "$app_root/config/nginx-location.conf"
    install -m 0644 "$project/deploy/nginx-location.conf" "/etc/nginx/app-locations/$app.conf"
    nginx -t
    systemctl reload nginx
    echo "Synced Nginx location for $app on nas (re-sync vps/ali gateways separately if routes changed)."
  fi
}

case "$action" in
  portal)
    sync_portal
    ;;

  nginx)
    sync_nginx
    ;;

  rollback)
    [[ -x "$prev_bin" ]] || { echo "No previous binary found at $prev_bin" >&2; exit 1; }
    systemctl stop "$app.service" || true
    install -m 0755 "$prev_bin" "$installed_bin.next"
    mv -f "$installed_bin.next" "$installed_bin"
    systemctl start "$app.service"
    if ! wait_healthy; then
      echo "Rollback failed health check; inspect: journalctl -u $app.service -n 50" >&2
      exit 1
    fi
    echo "Rolled back $app and verified http://127.0.0.1:${port}/healthz"
    ;;

  deploy)
    cd "$project"
    if [[ -f web/package.json ]]; then
      if [[ ! -d web/node_modules ]] || \
         ([[ -f web/package-lock.json && -f web/node_modules/.package-lock.json && web/package-lock.json -nt web/node_modules/.package-lock.json ]]); then
        echo "Installing frontend dependencies..."
        npm --prefix web ci --no-audit --no-fund
      fi
    fi

    echo "Building $app..."
    "${build_cmd[@]}"
    built="$project/$binary"
    [[ -x "$built" ]] || { echo "Expected built binary at $built" >&2; exit 1; }

    if [[ -x "$installed_bin" ]]; then
      cp -f "$installed_bin" "$prev_bin"
    fi

    echo "Deploying $app..."
    systemctl stop "$app.service" || true
    if ((${#pre_start[@]} > 0)); then
      "$built" "${pre_start[@]}"
    fi
    install -m 0755 "$built" "$installed_bin.next"
    mv -f "$installed_bin.next" "$installed_bin"

    # Sync simplified systemd unit(s) if changed
    units_changed=0
    for unit in "$project"/deploy/*.service "$project"/deploy/*.timer; do
      [[ -f "$unit" ]] || continue
      base=$(basename "$unit")
      [[ "$base" == *-backup.* ]] && continue
      if ! cmp -s "$unit" "$app_root/config/$base" 2>/dev/null; then
        install -m 0644 "$unit" "$app_root/config/$base"
        ln -sf "$app_root/config/$base" "/etc/systemd/system/$base"
        units_changed=1
      fi
    done
    if ((units_changed == 1)); then
      systemctl daemon-reload
    fi

    sync_portal

    commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)
    if [[ -n "$(git status --porcelain --untracked-files=no 2>/dev/null || true)" ]]; then
      commit="${commit}-dirty"
    fi
    printf '%s\n' "$commit" > "$app_root/current-commit"

    systemctl start "$app.service"
    if ! wait_healthy; then
      echo "Health check failed for $app; rolling back to previous binary..." >&2
      systemctl stop "$app.service" || true
      if [[ -x "$prev_bin" ]]; then
        install -m 0755 "$prev_bin" "$installed_bin.next"
        mv -f "$installed_bin.next" "$installed_bin"
        systemctl start "$app.service" || true
      fi
      echo "Inspect logs: journalctl -u $app.service -n 50" >&2
      exit 1
    fi
    echo "Deployed $app ($commit) -> http://127.0.0.1:${port}/healthz OK"
    ;;

  *)
    echo "Usage: deploy.sh [deploy|rollback|portal|nginx] [project-dir]" >&2
    exit 64
    ;;
esac
