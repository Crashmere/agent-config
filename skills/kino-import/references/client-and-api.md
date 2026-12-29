# Kino 客户端与 API 契约

`scripts/kino_client.py` 仅依赖 Python 标准库，统一封装了 Kino 的 SSH 回环桥接、本机直连与公网 Bearer Token 三种访问方式，并保证所有子命令在两种服务端命名空间（`/kino/api/*` 与 `/kino/ingest/v1/*`）下行为完全一致。

> 服务端权威源码位于 `nas:/root/src/Kino/internal/server/api_import_ingest.go`、`api_catalog.go` 与 `internal/store/works.go`。

## 一、连接选项（须放在子命令之前）

| 选项 | 环境变量 | 默认值 | 适用场景 |
| --- | --- | --- | --- |
| `--ssh <host>` | `KINO_SSH_HOST` | `nas` | 默认模式：通过持久 SSH stdio 桥接直连远端回环 `127.0.0.1:18091`（`/kino/api/*`），零本地凭据、兼容 `no-port-forwarding`；外出用 `--ssh vps` |
| `--remote-port <port>` | `KINO_REMOTE_PORT` | `18091` | SSH 回环转发目标端口 |
| `--direct-url <url>` | `KINO_DIRECT_URL` | 未设置 | 直接在 `nas` 本机或本地开发环境执行，如 `http://127.0.0.1:18091/kino` |
| `--public-url <url>` | `KINO_PUBLIC_URL` | 未设置 | 无 SSH 环境走公网网关 `/kino/ingest/v1/*`，如 `https://<网关>/kino`（主机地址见 `server-operations`） |
| `--token <token>` | `KINO_INGEST_TOKEN` | 未设置 | 配合 `--public-url` 使用的导入专用 Bearer Token（不要写入脚本或 Git 仓库） |
| `--ca-cert <path>` | `KINO_CA_CERT` | 未设置 | 仅当访问自签证书的局域网 HTTPS 入口时按需指定 CA 证书路径 |

Windows 本地运行前缀使用 `uv run --no-project python scripts/kino_client.py ...`；`nas` 本机或 macOS/Linux 使用 `python3 scripts/kino_client.py ...`。

## 二、常用子命令速查

```sh
# 1. 连通性与系统概览（每次任务第一步）
python3 scripts/kino_client.py status
python3 scripts/kino_client.py --ssh vps status

# 2. 馆藏诊断与查重
python3 scripts/kino_client.py diagnostics --filter archive_want
python3 scripts/kino_client.py diagnostics --filter missing_zh_sub
python3 scripts/kino_client.py diagnostics --filter missing_meta
python3 scripts/kino_client.py lookup --tmdb 438631 --imdb tt1160419
python3 scripts/kino_client.py lookup --file "/path/to/Dune.2021.2160p.mkv"
python3 scripts/kino_client.py list-works
python3 scripts/kino_client.py get-work work_xxxxxxxxxxxx

# 3. 作品与剧集元数据（upsert-work 默认查重且增量补全不覆盖非空字段；加 --force 强制覆盖）
python3 scripts/kino_client.py upsert-work --file work.json
python3 scripts/kino_client.py upsert-work --work-id work_xxxx --file patch.json --force
python3 scripts/kino_client.py upsert-season work_xxxx 1 --file season1.json
python3 scripts/kino_client.py patch-season sea_xxxx --file season_patch.json
python3 scripts/kino_client.py patch-episode ep_xxxx --file ep_patch.json

# 4. nas 本机 / 外接移动硬盘路径浏览、扫描与零分片直导
python3 scripts/kino_client.py browse-local --path /mnt
python3 scripts/kino_client.py scan-local /mnt/usb/Movies
python3 scripts/kino_client.py import-local --path /mnt/usb/Dune.mkv --work-id work_xxxx --wait
python3 scripts/kino_client.py import-local --path /mnt/usb/Show_S01 --work-id work_xxxx --season 1 --wait

# 5. 本地大文件 64 MiB 分片断点续传（自动先算 SHA-256 查重，可带 --state-file 续传）
python3 scripts/kino_client.py upload-media "/local/Dune.2021.mkv" --work-id work_xxxx --state-file /tmp/dune.upload.json --wait
python3 scripts/kino_client.py upload-media "/local/S01E01.mkv" --work-id work_xxxx --episode-id ep_xxxx --wait
# 洗版替换（须先向用户确认）
python3 scripts/kino_client.py upload-media "/local/Dune.Remux.mkv" --work-id work_xxxx --replace --wait

# 6. 海报 / 背景图 / 单集剧照、字幕与字体
python3 scripts/kino_client.py upload-artwork work_xxxx poster poster.jpg
python3 scripts/kino_client.py upload-artwork work_xxxx backdrop backdrop.jpg
python3 scripts/kino_client.py upload-artwork ep_xxxx still ep01_still.jpg
python3 scripts/kino_client.py upload-subtitle work_xxxx sub.ass --lang zh --label "简英双语"
python3 scripts/kino_client.py upload-subtitle work_xxxx ep01.ass --episode-id ep_xxxx --lang zh --label "简体中文"
python3 scripts/kino_client.py batch-subtitles sea_xxxx /path/to/season1_subs/
python3 scripts/kino_client.py list-fonts --work-id work_xxxx
python3 scripts/kino_client.py upload-font /path/to/fonts/ --scope work --work-id work_xxxx
python3 scripts/kino_client.py upload-font FZYuan.ttf --scope global

# 7. 任务轮询、合集、影人与观影日志
python3 scripts/kino_client.py list-jobs
python3 scripts/kino_client.py wait-job job_xxxx
python3 scripts/kino_client.py list-collections
python3 scripts/kino_client.py create-collection --name "沙丘系列" --kind ordered --description "维伦纽瓦科幻史诗" --work-ids work_a,work_b
python3 scripts/kino_client.py update-collection col_xxxx --name "沙丘三部曲" --description "维伦纽瓦科幻史诗"
python3 scripts/kino_client.py add-collection-items col_xxxx --work-ids work_c
python3 scripts/kino_client.py remove-collection-item col_xxxx work_c
python3 scripts/kino_client.py reorder-collection col_xxxx --work-ids work_a,work_b
python3 scripts/kino_client.py list-persons
python3 scripts/kino_client.py merge-person per_target --source per_duplicate
python3 scripts/kino_client.py list-logs --work-id work_xxxx
python3 scripts/kino_client.py add-log --file watch_log.json
```

## 三、标准 JSON 输入结构

### 1. `upsert-work` 输入示例（电影 / 剧集通用）

```json
{
  "kind": "movie",
  "title": "沙丘",
  "originalTitle": "Dune",
  "aliases": ["沙丘1", "Dune: Part One"],
  "year": 2021,
  "region": "美国 / 加拿大",
  "genres": ["科幻", "冒险", "剧情"],
  "runtimeMin": 155,
  "synopsis": "天赋异禀的少年保罗·厄崔迪随家族奔赴宇宙中最危险的沙漠星球厄拉科斯，在权谋与命运的漩涡中寻找家族与人民的未来。",
  "status": "want",
  "rating": 4.5,
  "shortReview": "",
  "tags": ["IMAX", "科幻史诗"],
  "externalIds": {
    "tmdb": "438631",
    "imdb": "tt1160419",
    "douban": "3001114",
    "bangumi": ""
  },
  "credits": [
    {
      "name": "丹尼斯·维伦纽瓦",
      "originalName": "Denis Villeneuve",
      "tmdbPersonId": "137427",
      "role": "导演"
    },
    {
      "name": "提莫西·查拉梅",
      "originalName": "Timothée Chalamet",
      "tmdbPersonId": "1190668",
      "role": "主演",
      "character": "Paul Atreides"
    }
  ],
  "defaultAudioPref": "en",
  "defaultSubPref": "zh"
}
```

> 说明：`status` 允许值：`want` / `watching` / `watched` / `dropped`；`rating` 为 `0.5` 到 `5.0` 的半星步进浮点（可省略或 `null` 表示未评）；`kind` 为 `movie` 或 `series`。

### 2. `upsert-season` 输入示例（含 `Season 0` 穿插字段）

```json
{
  "title": "第一季",
  "synopsis": "简洁季简介。",
  "year": 2024,
  "status": "watched",
  "rating": 4.5,
  "episodes": [
    {
      "episodeNumber": 1,
      "title": "第一集正式标题",
      "synopsis": "单集无剧透简介。",
      "airDate": "2024-04-01",
      "runtimeMin": 24
    }
  ]
}
```

> 默认保护已有非空字段（自动跳过 `"第 N 季"`/`"第 N 集"` 占位标题）；如需覆盖已有手改内容请附加 `--force`。

当 `season_num` 为 `0` 时，单集可附带 `"insertAfter": {"season": 1, "episode": 12, "label": "建议在第 1 季第 12 集后观看"}`。

### 3. `add-log` 输入示例（多刷记录 / 影院补录 / 历史迁移）

```json
{
  "workId": "work_xxxxxxxxxxxx",
  "scope": "work",
  "date": "2024-03-08",
  "roundLabel": "首刷",
  "sourceType": "cinema",
  "sourceLabel": "IMAX 激光厅",
  "rating": 4.5,
  "note": "影院观感极佳。",
  "durationMin": 155
}
```

> 说明：`scope` 可选 `work` / `season` / `episode`（补录季/集时相应提供 `seasonId` / `episodeId`）；`sourceType` 常用 `cinema` / `manual` / `online` / `external`。

## 四、常见错误与排查

| 错误码 / 状态 | 含义与处理方式 |
| --- | --- |
| `SSH bridge ... failed` | 检查 `~/.ssh/config` 与 `nas`/`vps` 连通性；停止任务待可达后续传，不要静默切主机 |
| `401 UNAUTHORIZED` | 公网模式下缺少或错误的 `KINO_INGEST_TOKEN`；核对环境变量或切换回 SSH 回环模式 |
| `409 DUPLICATE_SHA256` | 库内已存在完全相同 SHA-256 的活跃视频原件（回收站中已释出的不阻塞重导）；用 `lookup --sha256` 查出对应条目，不要重复上传 |
| `409 MEDIA_EXISTS` | 目标作品/单集已有绑定原件；仅当用户确认洗版替换后才加 `--replace` |
| `409 OFFSET_MISMATCH` | 分片断点偏移与服务端不一致；`upload-media` 会自动通过 `HEAD` 对齐服务端权威偏移并继续 |
| `local_import` 失败 `路径不存在或不可读` | 用 `browse-local` 核实移动硬盘在 `nas` 上的实际挂载路径与文件名 |
| `preprocess` 部分失败 | 原片仍可正常入库与播放，但探测/雪碧图/内封抽离未完成；查看任务 `errorMsg` 检查文件损坏或封装异常，修复后可从 Kino 后台重试 |
