# 已知坑点与故障排查

汇总在 `nas`、`vps`、`ali` 以及 12 个托管应用中实际遇到过的高价值运维坑点。

## 主机、系统与 GPU（`nas` / `vps`）

- **NAS 笔记本死机**：历史上在 Windows 和 Linux 下均出现过原因不明的整机冻结。当前已部署的缓解措施包括：`processor.max_cstate=1`（`/etc/default/grub.d/95-nas-stability.cfg`）、关闭睿频 boost、固件设为 `balanced`、开启持久化 journal 以及每分钟采集 `sysstat` + `nas-health` 传感器日志。若发生意外重启，排查 `journalctl -k -b -1` 和 `journalctl -u sysstat-collect.service -g nas-health`。
- **`nas` 的 NVIDIA 内核升级**：启用 Secure Boot 时，重启前必须为每个已安装的内核安装对应版本的 Ubuntu 签名模块包 `linux-modules-nvidia-595-server-open-<kernel>`；仅安装用户态组件会导致 GPU 不可用。使用 `nvidia-smi` 和 `modinfo -F signer nvidia` 检查。
- **`nas` 未插网线导致开机卡顿**：`assets/nas/ethernet.yaml` 将 `enp2s0` 标记为 `optional: true`，避免仅使用 Wi-Fi 时 `systemd-networkd-wait-online.service` 阻塞等待。
- **发行版差异（`vps` 与 `nas`/`ali`）**：`vps` 为 AlmaLinux 9.8（`dnf`、`firewalld`、`/etc/nginx/conf.d/`、`selinux=0`）；`nas` 与 `ali` 为 Ubuntu 26.04（`apt`、`/etc/nginx/sites-enabled/`）。切勿混用两者的包管理或防火墙命令。
- **冷备单比特校验不匹配**：此前暂存回读曾在 `nas` 上检出过一次单比特差异（原因不明，设备无 ECC 内存）。务必始终保持外接 T7 复制后的完整 SHA-256 回读校验处于启用状态。

## Nginx、共享鉴权与上传

- **HTTP/2 流式上传瓶颈**：Nginx 默认的 64 KiB HTTP/2 接收窗口会拖慢大文件上传（Aura/Curio/Lilt/Folio/Yuyan/Kino）。在 `assets/nginx-nas.conf` 和 `assets/nginx-gateway.conf` 中保持 `http2_body_preread_size 4m;`，并在流式上传 location 上保持 `proxy_request_buffering off;`。
- **共享鉴权拒绝大请求**：`auth_request` 会继承外层的 `client_max_body_size`（`/portal/` 默认为 1 MiB）。务必在 `assets/nginx-portal-auth.conf` 的内部鉴权 location 中保留 `client_max_body_size 0;`。
- **Cookie 续期的 `add_header` 继承陷阱**：只要子 `location` 定义了自身的 `add_header`，Nginx 就会丢弃父级的所有 `add_header` 指令。任何使用了 `add_header` 的业务 `location` 都必须重新包含鉴权续期响应头转发，并使用 `scripts/test-cookie-renewal.py` 验证。
- **写操作返回 HTTPS 403**：ServerPortal 与各应用都会校验包含端口在内的精确 HTTPS `Origin`。Nginx 必须转发 `$http_host`（在 `vps` 上保留 `:8443`）以及 `X-Forwarded-Proto https`。
- **Nginx 正则量词与 gzip**：包含 `{m,n}` 正则量词的 location 必须加引号（`location ~ "^/..."`）；同时为 `application/javascript` 和 `text/javascript` 启用 gzip（Go 标准库 MIME 将 `.js` 识别为 `text/javascript`）。
- **iPhone 主屏幕图标**：提供不透明的 `180x180` PNG `apple-touch-icon`，显式对精确的图标与 `manifest.json`（`application/manifest+json`）路径豁免 `auth_request`，并用 `scripts/check-site-icons.py` 校验。

## 反向 SSH 隧道与代理

- **僵尸反向 SSH 会话阻塞重连**：若网关静默断连，旧 `sshd` 进程会继续占用远端回环端口。在 `vps`/`ali` 的 `/etc/ssh/sshd_config.d/30-nas-tunnel.conf` 中保持 `ClientAliveInterval 15` / `ClientAliveCountMax 3`，并在 `nas` 的 `/etc/nas-tunnels/*.conf` 中保持 `ExitOnForwardFailure yes`。
- **VPS 代理与 Hiddify 兼容性**：`vps-proxy.service` 使用 `sing-box` 1.14.4，原因是 Hiddify 4.0.4+ 从 REALITY ClientHello 中移除了 `X25519MLKEM768`（导致 Xray 26.10.21 不可用）。升级 `sing-box` 前务必先用 Hiddify 测试。在 `vps-proxy.service` 中保持允许 `AF_NETLINK`。

## 媒体处理与 SQLite

- **SQLite WAL 文件**：服务运行期间切勿只复制主 `.sqlite`/`.db` 文件。务必先停止服务，或使用 `sqlite3 ... ".backup '...'"`。
- **FFmpeg CUDA / HDR / MP4**：在 GPU 服务（`aura`、`curio`、`lilt-lyrics`、`kino`）上设置 `CUDA_CACHE_PATH` 和 `CUDA_CACHE_MAXSIZE`，避免 FFmpeg/CUDA 在每次短任务时重新编译内核。避免不必要的视频转码或损坏的 HDR 色调映射，并为不受支持的编解码器保留 CPU 回退路径。
- **部署后浏览器旧标签页报错**：跨部署保持打开的页面在加载 Vite 带哈希的动态导入模块时会失败；各应用会捕获 chunk 加载错误并自动刷新一次，同时避免丢失未保存的编辑。
