---
name: kino-import
description: "管理 Kino 个人影视库的媒体入库、仅档案建档、历史观影迁移、馆藏诊断补全、海报字幕字体配置、洗版替换与合集影人整理。"
---

# Kino 影视入库与片库管理

面向部署在 `nas` 的个人影视库与跨端播放器 **Kino**（`127.0.0.1:18091`，前缀 `/kino/`）。服务端运行期完全离线自包含；元数据核实、海报/剧照挑选、字幕字体整理与导入编排均由当前 Agent 配合标准库脚本完成，服务端作为规范化资产与观影档案的存储和播放层。

## 核心原则与边界

1. **精品把关、一作一审**：单部电影与整季剧集/番剧入库时，通过多源交叉核实元数据（TMDB、豆瓣、IMDb、Bangumi），并对每一张拟上传的海报、背景图与剧照执行**目视核验**——海报首选原产国/原语种官方主海报，果断拒绝非华语片的港台/译制中文封面、饭制贴字图、水印、低清缩略图、错版、巨幅宣传文字条或比例裁切失真的候选图。详细标准见 [元数据与视觉素材规范](references/metadata-and-artwork.md)。
2. **先查重、后传输**：创建作品或上传大体积媒体前，必须先执行 `lookup`（按外部 ID、标题+年份或本地文件 SHA-256 查重），防止重复建档或浪费数 GB/数十 GB 传输流量。
3. **保护手改数据与高风险操作确认**：增量补全默认使用 `fillEmptyOnly` 模式（仅填空缺字段，不覆盖用户已手改的标题、短评、评分、状态、已有外部 ID 与演职员）。以下操作前必须向用户说明具体影响并获确认：
   - 覆盖已有非空字段（`--force`）；
   - 洗版替换已有视频原件（`--replace`，旧原件将移入回收站）；
   - 使用 `--transfer-mode move` 移动 `nas` 本机/外接盘源文件（默认始终为只读安全拷贝 `copy`）；
   - 执行重复影人合并（`merge-person`）。
4. **保护原件与清理残留**：严禁修改或损坏用户本地或外接移动硬盘上的源视频文件。任务中下载的候选海报/剧照、临时 JSON 清单与断点状态保存在仓库外的私有临时目录，确认回读核验通过后清理临时残留文件。
5. **遵守 Kino 架构红线**：不引入防剧透遮罩、不按观影进度截断字幕检索、不在 `nas` 上创建 `inbox/` 中转目录。
6. **跨 Skill 协作分工（不重复造轮子）**：
   - 搜索电影/剧集磁力种子或在 SubHD 检索/交接外挂字幕 → 调用 `the-pirate-bay`；
   - 搜索与下载 YouTube 视频、播放列表及字幕 → 调用 `yt-dlp-download`；
   - `nas` / `vps` / `ali` 服务端构建部署、网关与备份维护 → 调用 `server-operations`。

## 连接与传输策略

使用仅依赖 Python 标准库的 `scripts/kino_client.py` 与 Kino 通信（Windows 下通过 `uv run --no-project python` 运行，`nas` 本机直接使用 `/usr/bin/python3`）。全部子命令与 JSON 字段契约见 [客户端与 API 契约](references/client-and-api.md)。

- **默认 SSH 回环桥接（推荐，零本地凭据）**：默认 `--ssh nas` 通过单条持久 SSH stdio 桥接直连 `nas` 回环 `127.0.0.1:18091`（`/kino/api/*`），复用本机 SSH 密钥，无需明文令牌或 CA 证书，且兼容带 `no-port-forwarding` 的 Windows/macOS 主机。外出不在局域网时传 `--ssh vps`；直接在 `nas` 本机运行时传 `--direct-url http://127.0.0.1:18091/kino`。
- **公网 Bearer Token 通道（无 SSH 环境备选）**：传入 `--public-url https://<网关>/kino` 与 `--token`（或环境变量 `KINO_PUBLIC_URL`、`KINO_INGEST_TOKEN`），客户端自动切换至 `/kino/ingest/v1/*`，全部子命令行为一致。
- **连通性先检、失败即停**：每次任务先执行 `status` 验证服务健康与目标主机；连接失败立即报错停止，保留已有断点状态与临时材料，不要静默切换目标主机。
- **双媒体传输通道自动择优**：
  - 视频位于 `nas` 本机或已挂载移动硬盘（如 `/mnt/...`）→ 使用 `browse-local` / `scan-local` 核对路径，再调用 `import-local` 由服务端本机零分片直读并校验 SHA-256（跨挂载点默认只读 `copy`，保留外接盘原件安全）。
  - 视频位于当前本地电脑 → 使用 `upload-media` 先在本地计算 SHA-256 查重，再以 64 MiB 分片断点续传（记录 `--state-file` 便于中断续传）。

## 核心工作流

根据用户意图进入对应流程；可组合执行（例如先诊断、再补字幕与元数据）。

### 1. 电影 / 整季剧集・番剧完整入库

1. **连通与查重预检**：运行 `status`；若媒体在本地，先 `lookup --file <视频路径>` 算 SHA-256 查重；同时按片名/年份/外部 ID 运行 `lookup` 确认是新建、为「仅档案」条目补绑原件，还是洗版替换。
2. **多源核实元数据**：参照 [元数据与视觉素材规范](references/metadata-and-artwork.md) 搜集并交叉核对权威元数据：中文常用译名、原名、别名、年份、地区、类型、片长、无剧透中文简介、外部 ID（`tmdb`/`imdb`/`douban`/`bangumi`）、结构化演职员（导演/编剧/主演 + `originalName` + `tmdbPersonId` + 角色名）。剧集/番剧须同时整理各季标题/年份、分集标题/首播日期/片长/简介，以及 `Season 0`（OVA/SP/剧场番外）的 `insertAfter` 穿插位置。
3. **获取并目视核验图片**：下载高分辨率原产国/原语种官方竖版海报（`poster`）与无文字横版背景图（`backdrop`），剧集按需补齐单集剧照（`still`）。**上传前必须逐张读取并目视核验图片质量**，不达标则换源重挑。
4. **提交前简要确认**：向用户呈现本次入库的关键摘要（作品名/年份/外部 ID、目标动作：新建/补绑/替换、来源路径与通道、预计关联的季集数量、外挂字幕与字体清单），确认无歧义后执行写入。
5. **幂等建档与媒体导入**：
   - 调用 `upsert-work` 写入作品主档案；剧集调用 `upsert-season` 批量写入各季与分集元数据（保留好返回的 `season.id` 与 `episodeMap`）。
   - 上传经核验的 `poster`、`backdrop` 与单集 `still`（`upload-artwork`）。
   - 导入视频：`nas`/外接盘走 `import-local --wait`（自动拷入并校验 SHA-256，同时挂载同目录字幕与字体）；本机大文件走 `upload-media --wait`（分片续传并校验 SHA-256）。
6. **补挂外挂字幕与 ASS 字体**：若同目录未覆盖或需补充外挂字幕，单集用 `upload-subtitle`、整季用 `batch-subtitles`（服务端自动转无 BOM UTF-8 并按集号配对）；若使用 ASS/SSA 特效字幕，先 `list-fonts` 核对已有字体库，再把缺失字体通过 `upload-font` 存入作品级或全局字体库。
7. **等待预处理并回读核验**：确认 `local_import` 与 `preprocess` 后台任务全部 `succeeded`，运行 `get-work <work_id>` 回读核验媒体规格、音轨、内封/外挂字幕（含中文覆盖）、封面 URL 与季集完整度；清理本地临时目录并向用户汇报结果与 Kino 访问路径。

### 2. 仅档案建档与历史观影迁移

- **单部建档（想看愿望单 / 影院已看补录）**：查重 → 核实完整元数据与海报/背景图 → `upsert-work`（`status=want` 或 `watched`，含评分与短评）→ 若有观影日期/场次记录，调用 `add-log` 写入 `WatchLog`（`sourceType=cinema` 或 `manual`）。
- **外部记录批量迁移（豆瓣 / Letterboxd / IMDb / 表格导出）**：先阅读 [迁移与片库维护指南](references/migration-and-maintenance.md)。先解析原始导出文件并与现有片库全量查重，向用户展示将新建、补全、跳过与存在歧义的统计摘要；经确认后分批幂等写入作品档案与 `WatchLog`，最后回读抽检并输出完整迁移报告。

### 3. 馆藏诊断与增量补全

1. 运行 `diagnostics --filter <archive_want|missing_zh_sub|missing_meta|all>`，或直接读取用户从 Kino 详情页复制的 `work_xxx` / `ep_xxx`。
2. 逐项补全：
   - **缺元数据/封面**（`missing_meta`）：核实缺失项后用默认安全模式的 `upsert-work`（仅补空缺）与 `upload-artwork` 补齐；
   - **缺中文字幕**（`missing_zh_sub`）：联动 `the-pirate-bay` 的 SubHD 字幕流程寻找匹配片源版本（分辨率/压制组/帧率一致）的外挂字幕，核验编码与集号后调用 `upload-subtitle` / `batch-subtitles` 挂载，并按需补齐 ASS 字体；
   - **想看仅档案**（`archive_want`）：整理待找片清单，按需衔接 `the-pirate-bay` / `yt-dlp-download` 或引导用户确认片源后再执行流程 1 补绑原件。

### 4. 洗版替换原件（Upgrade / Replace）

1. 运行 `get-work <work_id>` 核对现有片源规格（分辨率、编码、HDR、大小）与拟替换新原件的差异，并先算新文件 SHA-256 确认不与库内其他条目冲突。
2. 向用户说明替换行为（旧原件将安全移入 Kino 回收站，评分、多刷日志、原画高光与外挂字幕全部保留），获确认后携带 `--replace` 执行 `import-local` 或 `upload-media`。
3. 预处理完成后回读核验新媒体规格、内封音轨/字幕及旧外挂字幕是否仍与新片源时间轴匹配（不同片源版本如 WEB-DL → REMUX 往往需重新核对或替换字幕）。

### 5. 合集编排与重复影人整理

详细规则见 [迁移与片库维护指南](references/migration-and-maintenance.md)。
- **合集管理**：先 `list-collections` 检查已有合集，区分有序系列（`ordered`，如三部曲/宇宙时间线）与主题片单（`curated`），通过 `create-collection`、`update-collection`、`add-collection-items`、`remove-collection-item`、`reorder-collection` 维护。
- **影人去重合并**：运行 `list-persons` 识别同人异名或重复记录，向用户列出主影人（保留中文规范名 + 英文原名 + `tmdbPersonId`）与待合并源影人，经确认后执行 `merge-person`。

## 参考文档

- [元数据与视觉素材规范](references/metadata-and-artwork.md)：多源影视元数据采集与冲突裁决、演职员规范、`Season 0` 穿插位置规则、海报/背景图/剧照目视核验清单、外挂字幕与 ASS 字体检查要点。
- [客户端与 API 契约](references/client-and-api.md)：`scripts/kino_client.py` 全部子命令、连接选项、标准 JSON 输入结构示例与常见错误排查。
- [迁移与片库维护指南](references/migration-and-maintenance.md)：豆瓣/Letterboxd/IMDb/表格批量导入映射、诊断巡检、洗版替换核查与合集/影人治理流程。
