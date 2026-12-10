# Known Pitfalls and Troubleshooting

High-signal operational pitfalls observed across `nas`, `vps`, `ali`, and the 11 hosted applications.

## Host, OS, and GPU (`nas` / `vps`)

- **NAS laptop freezes**: historical unexplained freezes occurred under both Windows and Linux. Mitigation in place: `processor.max_cstate=1` (`/etc/default/grub.d/95-nas-stability.cfg`), boost off, firmware `balanced`, persistent journal, and 1-minute `sysstat` + `nas-health` sensor logs. Inspect `journalctl -k -b -1` and `journalctl -u sysstat-collect.service -g nas-health` after any unexpected reboot.
- **NVIDIA kernel upgrades on `nas`**: Secure Boot requires Ubuntu's signed module package `linux-modules-nvidia-595-server-open-<kernel>` matching every installed kernel before rebooting; userspace packages alone leave the GPU unavailable. Check `nvidia-smi` and `modinfo -F signer nvidia`.
- **Unplugged Ethernet boot delay on `nas`**: `assets/nas/ethernet.yaml` marks `enp2s0` as `optional: true` so `systemd-networkd-wait-online.service` does not hang when on Wi-Fi only.
- **Distribution differences (`vps` vs `nas`/`ali`)**: `vps` is AlmaLinux 9.8 (`dnf`, `firewalld`, `/etc/nginx/conf.d/`, `selinux=0`); `nas` and `ali` are Ubuntu 26.04 (`apt`, `/etc/nginx/sites-enabled/`). Do not mix package or firewall commands between them.
- **Cold backup single-bit mismatch**: an earlier staging read-back caught a single-bit difference on `nas` (unexplained, no ECC RAM). Always keep full SHA-256 read-back verification enabled on external T7 copies.

## Nginx, Shared Auth, and Uploads

- **HTTP/2 streaming upload bottleneck**: Nginx's default 64 KiB HTTP/2 receive window throttles large uploads (Aura/Curio/Lilt/Folio/Yuyan). Keep `http2_body_preread_size 4m;` in both `assets/nginx-nas.conf` and `assets/nginx-gateway.conf` and `proxy_request_buffering off;` on streaming upload locations.
- **Shared auth rejecting large requests**: `auth_request` inherits the outer `client_max_body_size` (1 MiB default on `/portal/`). Keep `client_max_body_size 0;` inside `assets/nginx-portal-auth.conf`'s internal auth location.
- **Cookie renewal `add_header` inheritance**: Nginx drops parent `add_header` directives whenever a child `location` defines its own `add_header`. Any business `location` using `add_header` must re-include the auth renewal header forwarding; verify with `scripts/test-cookie-renewal.py`.
- **HTTPS 403 on writes**: ServerPortal and apps validate exact HTTPS `Origin` including port. Nginx must forward `$http_host` (preserving `:8443` on `vps`) and `X-Forwarded-Proto https`.
- **Nginx regex quantifiers & gzip**: quote locations containing `{m,n}` regex quantifiers (`location ~ "^/..."`), and enable gzip for both `application/javascript` and `text/javascript` (Go's stdlib MIME serves `.js` as `text/javascript`).
- **iPhone home-screen icons**: serve an opaque `180x180` PNG `apple-touch-icon`, explicitly exempt exact icon and `manifest.json` (`application/manifest+json`) paths from `auth_request`, and verify with `scripts/check-site-icons.py`.

## Reverse SSH Tunnels & Proxy

- **Stale reverse-SSH sessions blocking reconnect**: if a gateway drops silently, an old `sshd` keeps the remote loopback port bound. Keep `ClientAliveInterval 15` / `ClientAliveCountMax 3` in `/etc/ssh/sshd_config.d/30-nas-tunnel.conf` on `vps`/`ali` and `ExitOnForwardFailure yes` in `/etc/nas-tunnels/*.conf` on `nas`.
- **VPS proxy & Hiddify compatibility**: `vps-proxy.service` uses `sing-box` 1.14.4 because Hiddify 4.0.4+ removed `X25519MLKEM768` from its REALITY ClientHello (breaking Xray 26.10.21). Test with Hiddify before upgrading `sing-box`. Keep `AF_NETLINK` allowed in `vps-proxy.service`.

## Media Processing & SQLite

- **SQLite WAL files**: never copy only the main `.sqlite`/`.db` file while a service is running. Stop the service or use `sqlite3 ... ".backup '...'"`.
- **FFmpeg CUDA / HDR / MP4**: set `CUDA_CACHE_PATH` and `CUDA_CACHE_MAXSIZE` on GPU services (`aura`, `curio`, `lilt-lyrics`) so FFmpeg/CUDA does not recompile kernels on every short job. Avoid unnecessary video transcoding or broken HDR tone-mapping; keep CPU fallbacks for unsupported codecs.
- **Stale browser tab after deploy**: Vite hashed dynamic imports fail in tabs left open across a deploy until the tab reloads; apps handle chunk-load errors by reloading once without losing unsaved edits.
