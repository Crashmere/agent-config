# VPS 个人代理（`vps-proxy` 与 `nas-proxy`）

托管在 `vps`（TCP 443）上的个人 VLESS + REALITY + Vision 代理，供个人终端设备（Hiddify）以及 `nas` 的出站包下载/GitHub 流量（`nas-proxy.service`）使用。

> [!IMPORTANT]
> 权威客户端节点 URI、UUID、密钥与 Hiddify 设置保存在私密 Yuyan 文档 **833**（`VPS配置`）中，绝不提交到 Git。变更 `vps` 上的公网暴露方式或代理端口前，务必先向用户确认。

## `vps` 服务端运行时（`vps-proxy.service`）

- **二进制**：`/usr/local/bin/sing-box`（`1.14.4`），沿用现有的 `xray` 系统用户/组运行（`User=xray`、`Group=xray`）。
- **配置**：`/etc/vps-proxy/config.json`（权限 `0640`，属主 `root:xray`，位于权限 `0750` 的 `/etc/vps-proxy` 内），由 [sing-box-config.json.template](../assets/vps/sing-box-config.json.template) 渲染生成。
  - 入站：`vless` 监听 `0.0.0.0:443`，启用 `flow: xtls-rprx-vision` 与 REALITY TLS（`server_name` 与 `handshake.server` 默认指向 `www.nvidia.com:443`）。
  - DNS 与路由：使用本地 `system` 解析器及 `ipv4_only` 策略；拒绝私网/保留 IPv4 与 IPv6 CIDR（`0.0.0.0/8`、`10.0.0.0/8`、`100.64.0.0/10`、`127.0.0.0/8`、`169.254.0.0/16`、`172.16.0.0/12`、`192.168.0.0/16`、`224.0.0.0/4`、`240.0.0.0/4`、`::/128`、`::1/128`、`fc00::/7`、`fe80::/10`、`ff00::/8`），其余流量走 `direct`（`internet`）。
- **Systemd 单元**：[vps-proxy.service](../assets/vps/vps-proxy.service) 安装在 `/etc/systemd/system/vps-proxy.service`。
  - 仅授予 `CAP_NET_BIND_SERVICE`，并启用 `ProtectSystem=strict`、`ProtectHome=true`、`NoNewPrivileges=true`、`PrivateTmp=true`、`PrivateDevices=true`、`ProtectKernelTunables=true`、`ProtectKernelModules=true`、`ProtectControlGroups=true`、`RestrictSUIDSGID=true` 与 `LimitNOFILE=65536`。
  - `RestrictAddressFamilies` 包含 `AF_INET AF_INET6 AF_UNIX AF_NETLINK` —— 必须保持允许 `AF_NETLINK`。
- **防火墙（`firewalld`）**：`vps` 运行 AlmaLinux 9.8（使用 `firewalld`，非 UFW）。`public` 区域（[public.xml](../assets/vps/public.xml)）放行 `ssh`、`443/tcp`（REALITY 代理）、`80/tcp`（ACME HTTP）与 `8443/tcp`（NAS Web 网关）。

## 客户端兼容性与升级注意

- `vps-proxy.service` 使用 `sing-box` `1.14.4`，因为 Hiddify `4.0.4+` 从 REALITY ClientHello 中移除了 `X25519MLKEM768`，导致 Xray `26.10.21` 失效。
- 在 `vps` 上升级 `sing-box` 之前，务必先使用 Hiddify 实测兼容性。

## 重建与凭据生成

1. **使用 [render-vps-proxy.py](../scripts/render-vps-proxy.py) 生成凭据与配置**：
   ```bash
   python3 scripts/render-vps-proxy.py --sing-box /path/to/sing-box --server <vps-public-ip-or-host> --output <staging-dir>
   ```
   - 调用 `sing-box generate reality-keypair`，并生成 UUID 与 16 位十六进制 `short_id`。
   - 输出 `server.json`、`node.txt`（带 `fp=chrome`、`spx=/`、`flow=xtls-rprx-vision`、`security=reality` 的 VLESS URI）和 `verify-client.json`（本地 `127.0.0.1:18081` SOCKS5 客户端配置）。
   - 若 `--output` 目录已存在则拒绝覆盖，防止意外轮换共享凭据。
2. **准备暂存目录并使用 [install-vps-proxy.sh](../scripts/install-vps-proxy.sh) 在全新 `vps` 上安装**：
   - 先将已校验的 `sing-box` 压缩包重命名为 `sing-box-linux.tar.gz`，与 [vps-proxy.service](../assets/vps/vps-proxy.service) 一同复制到 `<staging-dir>` 中（与上一步生成的 `server.json` 同目录）。
   ```bash
   bash scripts/install-vps-proxy.sh <staging-dir> v<version> <archive-sha256>   # 例：v1.14.4
   ```
   - 仅用于首次安装（若 `/usr/local/bin/sing-box`、`/etc/vps-proxy` 或 `vps-proxy.service` 已存在，或 TCP `443` 已被占用，则会中止）；`<version>` 必须带 `v` 前缀。
   - 校验压缩包 SHA-256、安装 `sing-box`、按需创建 `xray` 系统用户、安装 `config.json` 与 `vps-proxy.service`、执行 `sing-box check` 和 `systemd-analyze verify`、启用服务、在 `firewalld` 中放行 `443/tcp`，并在 `/root/maintenance-backups/vps-proxy-<timestamp>/` 下保存恢复归档包。

## `nas` 出站代理（`nas-proxy.service`）

- `nas` 通过 `nas-proxy.service` 运行 `/usr/local/bin/sing-box`（`1.14.4`），读取 `/etc/nas-proxy/config.json`（权限 `0600`）。
- 在 `127.0.0.1:7890` 监听混合 HTTP+SOCKS5 代理，私网/局域网 CIDR 直连，外网流量经 `vps` 的 VLESS+REALITY 转发。
- `/root/.bashrc` 导出 `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` 并对回环/RFC1918 地址配置 `NO_PROXY`；`/root/.gitconfig`、`/root/.ssh/config`（`github.com`）与 `scripts/deploy.sh` 均自动使用 `127.0.0.1:7890`。
