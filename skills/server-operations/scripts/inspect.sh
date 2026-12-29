#!/usr/bin/env bash
# 只读主机巡检脚本；不读取业务数据、环境变量文件或 SSH 密钥，也不触发发布或备份。
set -uo pipefail
if [[ $(uname -s) != Linux ]]; then
  printf 'Run on the Linux server, not on the local workstation.\n' >&2
  exit 64
fi
inspect() {
  printf '\n[%s]\n' "$1"
  shift
  "$@" || printf '(unavailable or nonzero status: %s)\n' "$1"
}
inspect time date -Is
inspect os cat /etc/os-release
inspect architecture uname -m
inspect kernel uname -r
inspect load uptime
inspect timezone timedatectl
inspect memory free -h
inspect disk df -hT / /opt
inspect listeners ss -ltnp
inspect running-services systemctl list-units --type=service --state=running --no-pager
inspect failed-services systemctl --failed --no-pager
inspect timers systemctl list-timers --all --no-pager
if [[ -f /var/run/reboot-required ]]; then
  inspect reboot-required cat /var/run/reboot-required
  if [[ -f /var/run/reboot-required.pkgs ]]; then
    inspect reboot-packages cat /var/run/reboot-required.pkgs
  fi
fi
inspect applications ls -la /opt
if command -v firewall-cmd >/dev/null; then
  inspect firewall firewall-cmd --state
  inspect firewall-zones firewall-cmd --list-all-zones
elif command -v ufw >/dev/null; then
  inspect firewall ufw status verbose
elif command -v nft >/dev/null; then
  inspect firewall nft list ruleset
elif command -v iptables-save >/dev/null; then
  inspect firewall iptables-save
else
  printf '\n[firewall]\nNo supported firewall inspection tool is installed.\n'
fi
if command -v nginx >/dev/null; then
  inspect nginx-version nginx -v
  for dir in /etc/nginx/sites-enabled /etc/nginx/app-locations /etc/nginx/conf.d; do
    [[ ! -d $dir ]] || inspect nginx-config ls -l "$dir"
  done
else
  printf '\n[nginx]\nNot installed.\n'
fi
if [[ -f /etc/letsencrypt/live/apps-ip/cert.pem ]]; then
  inspect tls-certificate openssl x509 -in /etc/letsencrypt/live/apps-ip/cert.pem -noout -issuer -dates
  inspect tls-valid-for-48h openssl x509 -in /etc/letsencrypt/live/apps-ip/cert.pem -noout -checkend 172800
  inspect certbot-renewal systemctl list-timers snap.certbot.renew.timer certbot-renew.timer --all --no-pager
fi
if [[ -f /etc/nas-ca/server.crt ]]; then
  inspect nas-lan-tls-certificate openssl x509 -in /etc/nas-ca/server.crt -noout -issuer -dates
  inspect nas-lan-tls-valid-for-48h openssl x509 -in /etc/nas-ca/server.crt -noout -checkend 172800
  inspect nas-lan-tls-renewal systemctl list-timers nas-lan-tls.timer --all --no-pager
fi
printf '\n[available-tools]\n'
for tool in git node npm go docker sqlite3 uv; do
  command -v "$tool" || true
done
printf '\nCloud security groups, app health and documentation drift require separate verification.\n'
