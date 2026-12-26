# 应用清单与共享规范

全部 12 个服务均在 `nas` 上以 `root` 身份运行，监听回环地址 `127.0.0.1:<port>`，并通过 `nas` 局域网 HTTPS 443、`vps` HTTPS 8443（主公网入口）和 `ali` HTTPS 443（兼容公网入口）暴露在 `/<app>/` 路径下。

## `nas` 上运行中的应用

| 服务 | 仓库（`/root/src/<Name>`） | 前缀 / 端口 | 运行根目录 / 单元 | 依赖与上传限制 |
| --- | --- | --- | --- | --- |
| Ledger | `Crashmere/Ledger` | `/ledger/` · `18080` | `/opt/ledger` · `ledger.service` | SQLite；调用本地 Fabric（`18082`）；2 MiB JSON |
| FeeTable | `Crashmere/FeeTable` | `/feetable/` · `18081` | `/opt/feetable` · `feetable.service` | SQLite；2 MiB JSON |
| Fabric | `Crashmere/Fabric` | `/fabric/` · `18082` | `/opt/fabric` · `fabric.service`、`fabric-cleanup.timer` | SQLite、`libvips`；`pre_start` 执行 `migrate`；26 MiB 图片上传 |
| RecipeBox | `Crashmere/RecipeBox` | `/recipebox/` · `18083` | `/opt/recipebox` · `recipebox.service`、`recipebox-cleanup.timer` | SQLite、`libvips`；26 MiB 图片上传 |
| Yuyan | `Crashmere/Yuyan` | `/yuyan/` · `18084` | `/opt/yuyan` · `yuyan.service` | SQLite；26 MiB 图片，不限大小流式附件 |
| ServerPortal | `Crashmere/ServerPortal` | `/portal/` · `18085` | `/opt/serverportal` · `serverportal.service` | 单一 `root` 进程（Web + 鉴权 + 进程内采集器）；1 MiB JSON |
| AICalendar | `Crashmere/AICalendar` | `/aicalendar/` · `18086` | `/opt/aicalendar` · `aicalendar.service` | SQLite；独立 Bearer `/ingest/v1/`；1 MiB JSON |
| Aura | `Crashmere/Aura` | `/aura/` · `18087` | `/opt/aura` · `aura.service` | SQLite、`libvips`、`exiftool`、`ffmpeg`、RTX 3070 `/opt/aura/bin/image-gpu/bin/python`；129 MiB 分片（禁用请求缓冲）；Apple DMG/IPA 通过 GitHub Actions macOS 工作流构建 |
| Curio | `Crashmere/Curio` | `/curio/` · `18088` | `/opt/curio` · `curio.service` | SQLite、`libvips`、`exiftool`、`ffmpeg`，共用 `/opt/aura/bin/image-gpu/bin/python`；129 MiB 分片 |
| Lilt | `Crashmere/Lilt` | `/lilt/` · `18089` | `/opt/lilt` · `lilt.service`、`lilt-lyrics.service` | SQLite、`libvips`、`ffmpeg`（CUDA/NVENC MV）、离线 SOFA/CUDA 工作进程位于 `/opt/lilt/bin/lyrics-model`；33 MiB 分片，封面大小不限 |
| Folio | `Crashmere/Folio` | `/folio/` · `18090` | `/opt/folio` · `folio.service` | SQLite WAL + FTS5 trigram、`poppler-utils`/`poppler-data`（`pdftoppm`、`pdftotext`、`pdfinfo`）；33 MiB 分片，20 MiB 封面 |
| Kino | `Crashmere/Kino` | `/kino/` · `18091` | `/opt/kino` · `kino.service` | SQLite WAL + FTS5 trigram、`ffmpeg`（NVDEC/NVENC + libass + libplacebo）；独立 Bearer `/ingest/v1/` 与 12h 签名直链 `/ext/v1/`；129 MiB 分片（禁用请求缓冲），100 MiB 字体/字幕/海报 |

在品牌标识、页面标题、元数据、声明文件与文档中统一使用英文服务名；中文界面文案和用户内容保持中文。

## 目录结构与部署（`scripts/deploy.sh`）

```text
/root/agent-config/    共享全局 AGENTS.md 与技能
/root/src/<App>/       nas 上的 Git 源码检出目录
/opt/<app>/
  bin/<app>            当前运行的静态 Go 二进制（内嵌前端资源）及 <app>.prev
  config/              systemd 单元、env、nginx-location.conf、portal.json
  data/                SQLite 数据库、原文件、衍生缓存、上传文件
  current-commit       上次部署的 Git 提交哈希
```

每个项目的 `Makefile` 都会调用 `bash ~/agent-config/skills/server-operations/scripts/deploy.sh`：
- `make deploy`：按需安装前端依赖（`npm ci`），运行 `deploy/release.json` 中的构建命令，将现有 `<bin>` 备份为 `<bin>.prev`，停止服务，执行可选的 `pre_start`（如 Fabric 的 `migrate`），原子替换二进制文件，同步 systemd 单元与 `deploy/portal.json`，启动服务并校验 `http://127.0.0.1:<port>/healthz`（失败时自动回滚至 `<bin>.prev`）。
- `make rollback`：恢复 `<bin>.prev`，重启服务并校验 `/healthz`。
- `make portal`：将 `deploy/portal.json` 复制到 `/opt/<app>/config/portal.json` 并确保 `/opt/serverportal/registry.d/<app>.json` 符号链接存在（ServerPortal 在 2 秒内热重载）。
- `make nginx`：将 `deploy/nginx-location.conf` 安装至 `/etc/nginx/app-locations/<app>.conf`，检查语法并在 `nas` 上重载 Nginx。路由发生变更时，需将同一文件同步复制到 `vps` 和 `ali` 的 `/etc/nginx/app-locations/` 并同样重载 Nginx。

执行破坏性 SQLite 表结构迁移或批量改写前，务必先做一次快速一致备份：
```sh
sqlite3 /opt/<app>/data/<db>.sqlite ".backup '/opt/<app>/data/<db>.sqlite.bak'"
```

## ServerPortal 与共享鉴权

- 单一 `root` 进程（`serverportal.service`）提供 `/portal/`、共享设备 Cookie 鉴权（`__Host-portal_device`，400 天滚动续期，服务端永久授权）、公开的 `/portal/connect` NAS 本地 CA 引导页，以及进程内每 10 分钟一次的可用性与存储/资源巡检。
- 配置文件位于 `/opt/serverportal/config/portal.json`（私有，绝不提交至 Git）。允许的 HTTPS Origin 覆盖 `nas` 局域网 HTTPS 443、`vps` HTTPS 8443 和 `ali` HTTPS 443。
- 各应用通过 `/opt/serverportal/registry.d/<app>.json` 符号链接指向 `/opt/<app>/config/portal.json` 实现动态注册（由 Go 进程内校验，无需外部 Python 校验器）。
- 若需在不登录 Portal 的情况下从远程机器查看线上业务页面，使用 `scripts/view-tunnel.sh`（将网关回环 HTTP 80 映射至本机 `127.0.0.1:18180`）。直接在 `nas` 上时，可直接请求 `http://127.0.0.1:<port>/...` 或 `http://127.0.0.1/<app>/`。

## `nas` 上的媒体处理与 GPU 策略

在 `nas` 上处理受支持的图像与视频解码、编码、缩放、旋转、滤镜及预览生成时，优先使用 RTX 3070 Laptop GPU，同时为不受支持的格式/编码及色彩敏感环节保留 CPU 回退路径。
- `Aura` 与 `Curio` 共用 `/opt/aura/bin/image-gpu/bin/python`（由 `uv` 管理的固定版本 CPython 3.14 + nvImageCodec/nvJPEG/CV-CUDA）。
- `Lilt` 使用 FFmpeg CUDA/NVENC 生成 MV 衍生文件，并使用位于 `/opt/lilt/bin/lyrics-model` 的离线 Python/SOFA CUDA 环境进行歌声对齐。
- `Kino` 使用 FFmpeg NVDEC/NVENC 进行 L3 实时 fMP4 转码（上限 2 路实时）与离线轻量 MP4 导出（上限 1 路后台且遇实时播放自动让渡），并在 `/opt/kino/data/cache/cuda` 配置 `CUDA_CACHE_PATH`；HDR 抽帧与不兼容源保留 CPU 色调映射与软编回退。

## Web UI 规范（所有托管服务）

- **键盘与焦点**：在页面、表单、菜单和对话框中屏蔽默认的 `Tab` / `Shift+Tab` 焦点切换，并移除浏览器默认的焦点轮廓线、阴影与边框高亮。保留文本输入光标、文本选区、Ctrl/Cmd/Alt 快捷键、输入法（IME）组合输入以及用户明确要求的例外场景（Ledger 工作台的 `Tab` 切换与三字段循环；Yuyan 文档/代码缩进与表格导航）。
- **页面连续性**：避免因操作触发整页重载和刷新闪烁。就地更新状态，刷新时保持当前已渲染内容可见，保留滚动位置、草稿和选区，并取消已过时的异步响应。
- **服务导航**：除非用户明确要求，不要在业务服务中添加返回 ServerPortal 的链接或按钮。
- **网站图标与 iPhone 主屏幕图标**：在 HTML `<head>` 中声明 favicon 和不透明的 `180x180` PNG `apple-touch-icon`，在 Nginx 中对精确的图标/manifest 路径豁免 `auth_request`，并使用 `scripts/check-site-icons.py` 校验。
- **聚焦验证**：部署前在本地验证受影响的行为；避免编写推测性的回归测试套件或不必要的测试样板代码。
