# VPS Personal Proxy (`vps-proxy` and `nas-proxy`)

Personal VLESS + REALITY + Vision proxy hosted on `vps` (TCP 443) for personal devices (Hiddify) and for `nas` outbound package/GitHub traffic (`nas-proxy.service`).

> [!IMPORTANT]
> Canonical client node URI, UUID, keys, and Hiddify settings live in private Yuyan document **833** (`VPS配置`) and are never committed to Git. Confirm with the user before changing public exposure or proxy ports on `vps`.

## `vps` server runtime (`vps-proxy.service`)

- **Binary**: `/usr/local/bin/sing-box` (`1.14.4`), running under the existing `xray` system user/group (`User=xray`, `Group=xray`).
- **Config**: `/etc/vps-proxy/config.json` (mode `0640`, `root:xray`, inside `/etc/vps-proxy` mode `0750`), rendered from [sing-box-config.json.template](../assets/vps/sing-box-config.json.template).
  - Inbound: `vless` on `0.0.0.0:443` with `flow: xtls-rprx-vision`, REALITY TLS (`server_name` and `handshake.server` default to `www.nvidia.com:443`).
  - DNS & routing: local `system` resolver with `ipv4_only` strategy; rejects private/reserved IPv4 and IPv6 CIDRs (`0.0.0.0/8`, `10.0.0.0/8`, `100.64.0.0/10`, `127.0.0.0/8`, `169.254.0.0/16`, `172.16.0.0/12`, `192.168.0.0/16`, `224.0.0.0/4`, `240.0.0.0/4`, `::/128`, `::1/128`, `fc00::/7`, `fe80::/10`, `ff00::/8`), and sends remaining traffic `direct` (`internet`).
- **Systemd unit**: [vps-proxy.service](../assets/vps/vps-proxy.service) installed at `/etc/systemd/system/vps-proxy.service`.
  - Grants `CAP_NET_BIND_SERVICE` and applies `ProtectSystem=strict`, `ProtectHome=true`, `NoNewPrivileges=true`, `PrivateTmp=true`, `PrivateDevices=true`, `ProtectKernelTunables=true`, `ProtectKernelModules=true`, `ProtectControlGroups=true`, `RestrictSUIDSGID=true`, and `LimitNOFILE=65536`.
  - `RestrictAddressFamilies` includes `AF_INET AF_INET6 AF_UNIX AF_NETLINK` — keep `AF_NETLINK` allowed.
- **Firewall (`firewalld`)**: `vps` runs AlmaLinux 9.8 (`firewalld`, not UFW). The `public` zone ([public.xml](../assets/vps/public.xml)) allows `ssh`, `443/tcp` (REALITY proxy), `80/tcp` (ACME HTTP), and `8443/tcp` (NAS web gateway).

## Client compatibility & upgrade caution

- `vps-proxy.service` uses `sing-box` `1.14.4` because Hiddify `4.0.4+` removed `X25519MLKEM768` from its REALITY ClientHello, which broke Xray `26.10.21`.
- Always test with Hiddify before upgrading `sing-box` on `vps`.

## Rebuilding and credential generation

1. **Generate credentials and configs** with [render-vps-proxy.py](../scripts/render-vps-proxy.py):
   ```bash
   python3 scripts/render-vps-proxy.py --sing-box /path/to/sing-box --server <vps-public-ip-or-host> --output <staging-dir>
   ```
   - Runs `sing-box generate reality-keypair` and creates a UUID and 16-hex-char `short_id`.
   - Outputs `server.json`, `node.txt` (VLESS URI with `fp=chrome`, `spx=/`, `flow=xtls-rprx-vision`, `security=reality`), and `verify-client.json` (local SOCKS5 on `127.0.0.1:18081`).
   - Refuses to overwrite an existing `--output` directory to avoid accidentally rotating shared credentials.
2. **Install on a fresh `vps`** with [install-vps-proxy.sh](../scripts/install-vps-proxy.sh):
   ```bash
   bash scripts/install-vps-proxy.sh <staging-dir> <version> <archive-sha256>
   ```
   - Designed for first-time installation only (aborts if `/usr/local/bin/sing-box`, `/etc/vps-proxy`, or `vps-proxy.service` already exists, or if TCP `443` is occupied).
   - Verifies the tarball SHA-256, installs `sing-box`, creates the `xray` system user if missing, installs `config.json` and `vps-proxy.service`, runs `sing-box check` and `systemd-analyze verify`, enables the service, opens `443/tcp` in `firewalld`, and saves a recovery tarball under `/root/maintenance-backups/vps-proxy-<timestamp>/`.

## `nas` outbound proxy (`nas-proxy.service`)

- `nas` runs `/usr/local/bin/sing-box` (`1.14.4`) as `nas-proxy.service`, reading `/etc/nas-proxy/config.json` (mode `0600`).
- Listens as a mixed HTTP+SOCKS5 proxy on `127.0.0.1:7890`, routing private/LAN CIDRs direct and sending external traffic through `vps` VLESS+REALITY.
- `/root/.bashrc` exports `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` with `NO_PROXY` for loopback/RFC1918; `/root/.gitconfig` and `/root/.ssh/config` (`github.com`) and `scripts/deploy.sh` use `127.0.0.1:7890` automatically.
