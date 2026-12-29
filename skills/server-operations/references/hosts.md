# 主机、网关、HTTPS、隧道与代理

讨论服务器运维工作时，务必明确指明目标主机是 `nas`、`vps` 还是 `ali`。

## 主机总览

| 主机 | 角色 | 操作系统 / 硬件 | 核心服务 |
| --- | --- | --- | --- |
| `nas` | 唯一应用宿主机、权威数据存储、原生开发/构建主机、局域网 HTTPS 443 | Ubuntu 26.04.1 LTS amd64 · ASUS G733 · Ryzen 9 5900HX · 64 GB 内存 · 2×1 TB NVMe 线性 LVM（1.86 TiB `/`，无冗余） · RTX 3070 Laptop GPU | 12 个应用（18080–18091）、`lilt-lyrics`、`nginx`、`nas-lan-tls.timer`、`nas-power`、`nas-proxy`、10 个 `reverse-tunnel@*` 单元 |
| `vps` | 主公网 HTTPS 8443 网关 + TCP 443 个人 VLESS/REALITY 代理 | AlmaLinux 9.8 x86_64 · 2 vCPU · ~1 GiB 内存 · 20 GiB 磁盘 | `nginx`（HTTP 80 ACME + HTTPS 8443）、`certbot-renew.timer`、`vps-proxy.service`（运行在 TCP 443 的 `sing-box` 1.14.4） |
| `ali` | 兼容公网 HTTPS 443 网关，转发至 `nas` | Ubuntu 26.04.1 LTS amd64 · 2 vCPU · 1.7 GiB 内存 · 40 GiB 磁盘 | `nginx`（HTTP 80 ACME + HTTPS 443）、Certbot snap；保留切换前已冻结的旧 `/opt` 应用文件且处于停用状态；存在阿里云 HBR 客户端 |

## `nas` 平台详情

- **原生开发工具链**：Go 1.26（`golang-go`）、Node.js v26.10.0 / npm（`/usr/local/node`）、`make`、`gh`（已登录为 `Crashmere`）、`git`、`sqlite3`、`python3`、`libvips`、`ffmpeg`、`exiftool`、`poppler-utils`/`poppler-data`、`smartmontools`、`nvme-cli`。
- **出站代理（`nas-proxy.service`）**：监听 `127.0.0.1:7890` 将外网包/GitHub 流量经 `vps` 转发，配置与环境变量详情见 [VPS 个人代理](vps-proxy.md)。
- **网络**：Wi-Fi `wlp3s0`（DHCP，凭据位于 `/etc/netplan/00-installer-config.yaml`）和可选有线网卡 `enp2s0`（`/etc/netplan/80-nas-ethernet.yaml`）。若局域网 DHCP IPv4 发生变化，需同步更新 SSH 配置与 `known_hosts_nas`、`/etc/nas-ca/lan-ip` 并触发 `nas-lan-tls.service` 重签叶子证书、`/etc/nginx/sites-available/apps` 的 `server_name`、ServerPortal `/opt/serverportal/config/portal.json` 的 `origins`/`onboarding.lanOrigin`/`entrances[].origin`、`/opt/{aicalendar,folio,lilt,kino}/config/*.env` 中的允许 Origin 以及局域网快捷方式。
- **电源与死机缓解措施**：
  - `assets/nas/logind.conf` → `/etc/systemd/logind.conf.d/80-nas-server.conf`（合盖保持唤醒）。
  - `assets/nas/apply-power.sh` + `nas-power.service`（80% 充电上限、固件 `balanced` 模式、关闭睿频 boost、禁用 C2/C3 休眠态、关闭键盘背光、关闭 `wlp3s0` Wi-Fi 省电）。
  - `assets/nas/grub-stability.cfg` → `/etc/default/grub.d/95-nas-stability.cfg`（`processor.max_cstate=1`）。
  - 持久化 journal 日志 + 每分钟 `sysstat` 采集 + `assets/nas/record-health.sh`（在 journal 中记录 `nas-health` 行）。
- **NVIDIA GPU**：Ubuntu 官方签名的 `linux-modules-nvidia-595-server-open-<kernel>` + 595 无头用户态组件（启用 Secure Boot；内置屏幕维持由 `amdgpu` 驱动）。升级内核时，重启前必须先安装对应版本的已签名 NVIDIA 模块包。
- **本地 CA HTTPS**：私有 CA 与叶子证书存放在 `/etc/nas-ca/`。`nas-lan-tls.timer` 运行 `assets/nas/renew-lan-tls.sh` 自动续期局域网 IPv4 叶子证书。终端设备通过 `/portal/connect` 安装公共 CA 根证书。

## 反向 SSH 隧道（`nas` → `vps` 与 `ali`）

`nas` 以 `root` 身份运行 10 个受 systemd 托管的 `reverse-tunnel@<name>.service` 单元，使用 `/etc/nas-tunnels/<name>.conf` 和 `/etc/nas-tunnels/{vps,ali}.key`：
- `reverse-tunnel@vps` / `reverse-tunnel@ali`：端口 `18080–18087` + 管理通道 `22022 → nas:22`（`nas-via-vps` SSH 别名）。
- 按应用独立的隧道：`curio-{ali,vps}`（`18088`）、`lilt-{ali,vps}`（`18089`）、`folio-{ali,vps}`（`18090`）以及 `kino-{ali,vps}`（`18091`）。
- 所有 VPS 隧道实例均应用 `assets/nas/vps-tunnel-resilience.conf`（固定 30 秒重试）。
- 两台网关均部署 `assets/gateway/30-nas-tunnel.conf`（`ClientAliveInterval 15`、`ClientAliveCountMax 3`），且仅将转发端口绑定到 `127.0.0.1`。
- 在 `nas` 上新增应用时，基于 `assets/nas/application-tunnel.conf.template` 添加 `reverse-tunnel@<app>-{ali,vps}`，在各网关扩展 `PermitListen` 及密钥中的 `permitlisten`、重载 `sshd`，并在 `nas`、`vps`、`ali` 上安装该应用的 `nginx-location.conf`。

## 共享 Nginx 与 HTTPS 模板

- 角色模板：`assets/nginx-nas.conf`（`nas` 局域网 HTTPS 443 + 回环 HTTP 80）和 `assets/nginx-gateway.conf`（`vps` HTTPS 8443 / `ali` HTTPS 443 + HTTP 80 ACME/重定向 + 回环 HTTP 80 巡检端点）。
- 共享鉴权片段：`assets/nginx-portal-auth.conf`（通过 `auth_request` 请求 `portal_auth_upstream`，子请求设置 `client_max_body_size 0`，并透传 Cookie 续期响应头）。
- 所有 HTTPS server 块均配置 `http2_body_preread_size 4m`，并保留完整的 `$http_host`（确保 `:8443` 透传到上游）及 `X-Forwarded-Proto`。
- 应用路由位于 `/etc/nginx/app-locations/<app>.conf`，来源于各项目的 `deploy/nginx-location.conf`。

## `vps` 代理（`vps-proxy.service`）

- 权威客户端节点 URI 与 Hiddify 配置存放在私密 Yuyan 文档 **833**（`VPS配置`，绝不进入 Git）。完整服务端配置、systemd 加固与重建脚本见 [VPS 个人代理](vps-proxy.md)。
- 切勿将 Ubuntu 的 APT/snap/UFW 假设套用到 AlmaLinux `vps` 上。

## `assets/` 托管配置模板索引

- **共享网关/Nginx**：`assets/nginx-nas.conf`、`assets/nginx-gateway.conf`、`assets/nginx-portal-auth.conf`、`assets/certbot-reload-nginx`、`assets/gateway/{30-nas-tunnel.conf,certbot-renew.service,certbot-renew.timer,nginx-bootstrap.conf,nginx-main.conf}`。
- **`nas` 系统与隧道**：`assets/nas/{apply-power.sh,ethernet.yaml,grub-stability.cfg,grub-storage.cfg,journald.conf,logind.conf,nas-lan-tls.service,nas-lan-tls.timer,power.service,record-health.sh,renew-lan-tls.sh,reverse-tunnel@.service,root.fstab,server-recovery.json,sysstat-collect-service.conf,sysstat-collect-timer.conf,tunnel.conf.template,application-tunnel.conf.template,vps-tunnel-resilience.conf}`。
- **`vps` 代理与维护**：`assets/vps/{00-maintenance.conf,automatic.conf,public.xml,sing-box-config.json.template,vps-proxy.service}`。
