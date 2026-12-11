# Hosts, Gateways, HTTPS, Tunnels, and Proxy

Always identify the target explicitly as `nas`, `vps`, or `ali` when discussing server work.

## Host summary

| Host | Role | OS / Hardware | Key Services |
| --- | --- | --- | --- |
| `nas` | Sole application host, authoritative data, native dev/build host, LAN HTTPS 443 | Ubuntu 26.04.1 LTS amd64 · ASUS G733 · Ryzen 9 5900HX · 64 GB RAM · 2×1 TB NVMe linear LVM (1.86 TiB `/`, no redundancy) · RTX 3070 Laptop GPU | 11 apps (18080–18090), `lilt-lyrics`, `nginx`, `nas-lan-tls.timer`, `nas-power`, `nas-proxy`, 8 `reverse-tunnel@*` units |
| `vps` | Primary public HTTPS 8443 gateway + personal VLESS/REALITY proxy on TCP 443 | AlmaLinux 9.8 x86_64 · 2 vCPU · ~1 GiB RAM · 20 GiB disk | `nginx` (HTTP 80 ACME + HTTPS 8443), `certbot-renew.timer`, `vps-proxy.service` (`sing-box` 1.14.4 on TCP 443) |
| `ali` | Compatibility public HTTPS 443 gateway forwarding to `nas` | Ubuntu 26.04.1 LTS amd64 · 2 vCPU · 1.7 GiB RAM · 40 GiB disk | `nginx` (HTTP 80 ACME + HTTPS 443), Certbot snap; legacy frozen pre-cutover `/opt` app files kept inactive; Aliyun HBR clients present |

## `nas` platform details

- **Native dev toolchain**: Go 1.26 (`golang-go`), Node.js v26.10.0 / npm (`/usr/local/node`), `make`, `gh` (authenticated as `Crashmere`), `git`, `sqlite3`, `python3`, `libvips`, `ffmpeg`, `exiftool`, `poppler-utils`/`poppler-data`, `smartmontools`, `nvme-cli`.
- **Outbound proxy (`nas-proxy.service`)**: `/usr/local/bin/sing-box` (v1.14.4) reads `/etc/nas-proxy/config.json` (mode `0600`), listens as a mixed HTTP+SOCKS5 proxy on `127.0.0.1:7890`, routes private/LAN CIDRs direct, and sends external traffic through `vps` VLESS+REALITY. `/root/.bashrc` exports `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` with `NO_PROXY` for loopback/RFC1918; `/root/.gitconfig` and `/root/.ssh/config` route `github.com` through `127.0.0.1:7890`.
- **Network**: Wi-Fi `wlp3s0` (DHCP, credentials in `/etc/netplan/00-installer-config.yaml`) and optional Ethernet `enp2s0` (`/etc/netplan/80-nas-ethernet.yaml`). If the LAN DHCP IPv4 changes, update SSH configs, `/etc/nas-ca` leaf SAN, ServerPortal `origins`/`onboarding.lanOrigin`, and LAN shortcuts together.
- **Power & freeze mitigation**:
  - `assets/nas/logind.conf` → `/etc/systemd/logind.conf.d/80-nas-server.conf` (lid closure stays awake).
  - `assets/nas/apply-power.sh` + `nas-power.service` (80% charge cap, firmware `balanced`, boost off, C2/C3 disabled, keyboard backlight off).
  - `assets/nas/grub-stability.cfg` → `/etc/default/grub.d/95-nas-stability.cfg` (`processor.max_cstate=1`).
  - Persistent journal + 1-minute `sysstat` + `assets/nas/record-health.sh` (`nas-health` lines in journal).
- **NVIDIA GPU**: signed Ubuntu `linux-modules-nvidia-595-server-open-<kernel>` + 595 headless userspace (Secure Boot enabled; internal display stays on `amdgpu`). When upgrading kernels, install the matching signed NVIDIA module package before rebooting.
- **Local CA HTTPS**: private CA and leaf live under `/etc/nas-ca/`. `nas-lan-tls.timer` runs `assets/nas/renew-lan-tls.sh` to auto-renew the LAN IPv4 leaf certificate. Devices install the public CA root via `/portal/connect`.

## Reverse SSH tunnels (`nas` → `vps` and `ali`)

`nas` runs 8 supervised `reverse-tunnel@<name>.service` units as `root` using `/etc/nas-tunnels/<name>.conf` and `/etc/nas-tunnels/{vps,ali}.key`:
- `reverse-tunnel@vps` / `reverse-tunnel@ali`: ports `18080–18087` + management `22022 → nas:22` (`nas-via-vps` SSH alias).
- Separate per-app tunnels for `curio-{ali,vps}` (`18088`), `lilt-{ali,vps}` (`18089`), and `folio-{ali,vps}` (`18090`).
- All VPS tunnel instances apply `assets/nas/vps-tunnel-resilience.conf` (fixed 30-second retry).
- Both gateways run `assets/gateway/30-nas-tunnel.conf` (`ClientAliveInterval 15`, `ClientAliveCountMax 3`) and bind forwarded ports to `127.0.0.1` only.
- When adding a new app on `nas`, add `reverse-tunnel@<app>-{ali,vps}` from `assets/nas/application-tunnel.conf.template`, extend `PermitListen` and key `permitlisten` on each gateway, reload `sshd`, and install the app's `nginx-location.conf` on `nas`, `vps`, and `ali`.

## Shared Nginx & HTTPS templates

- Role templates: `assets/nginx-nas.conf` (`nas` LAN HTTPS 443 + loopback HTTP 80) and `assets/nginx-gateway.conf` (`vps` HTTPS 8443 / `ali` HTTPS 443 + HTTP 80 ACME/redirects + loopback HTTP 80 inspection).
- Shared auth include: `assets/nginx-portal-auth.conf` (`auth_request` to `portal_auth_upstream`, `client_max_body_size 0` on the subrequest, cookie renewal header forwarding).
- All HTTPS servers set `http2_body_preread_size 4m` and preserve full `$http_host` (so `:8443` survives upstream) and `X-Forwarded-Proto`.
- Application routes live in `/etc/nginx/app-locations/<app>.conf`, sourced from each project's `deploy/nginx-location.conf`.

## `vps` proxy (`vps-proxy.service`)

- `/usr/local/bin/sing-box` (1.14.4), config at `/etc/vps-proxy/config.json`, running under the existing `xray` system user on TCP 443 (VLESS + REALITY + Vision, SNI `www.nvidia.com`, firewalld allows SSH, 80, 443, 8443).
- Canonical client node URI and Hiddify settings live in private Yuyan document **833** (`VPS配置`, never in Git). See [VPS personal proxy](vps-proxy.md) for full configuration, systemd hardening, and rebuild scripts (`assets/vps/sing-box-config.json.template`, `scripts/render-vps-proxy.py`, `scripts/install-vps-proxy.sh`).
- Never copy Ubuntu APT/snap/UFW assumptions onto AlmaLinux `vps`.
