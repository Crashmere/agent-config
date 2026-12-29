# 网易云音乐查询、规划与下载

快速导航：[准备任务目录](#1-准备任务目录) · [查询用户与曲目](#2-查找用户与完整曲目列表) · [重叠分析与差集规划](#3-分析重叠并构建差集计划) · [下载与受控替代](#4-下载与受控替代) · [续传输出与交付](#5-断点续传输出与交付)

## 1. 准备任务目录

直接使用已安装的 Node.js 20+、curl、ffmpeg 与 ffprobe。以下示例采用 POSIX shell，直接通过 `node` 调用脚本，无需安装上游仓库或启动 Web 服务。

```bash
mscd_skill="$HOME/agent-config/skills/music-download"
mscd_work="$(mktemp -d "${TMPDIR:-/tmp}/mscd-task.XXXXXX")"
command -v node curl ffmpeg ffprobe
node "$mscd_skill/scripts/netease/library.mjs" --help
node "$mscd_skill/scripts/netease/download.mjs" --help
```

为本次任务确定音乐输出目录，优先采用用户明确指定的路径。工作目录用于存放查询快照、下载计划与替代规则；最终输出目录内的 `.mscd` 保存断点续传所需状态。完成后保留用户所需的快照与报告，切勿将其提交到 skill 仓库。

## 2. 查找用户与完整曲目列表

将下列变量替换为本次任务核实后的实际值，不要把个人账号写入 skill：

```bash
node "$mscd_skill/scripts/netease/library.mjs" search-users "$mscd_nickname" --out "$mscd_work/users.json"
node "$mscd_skill/scripts/netease/library.mjs" user-playlists "$mscd_uid" --out "$mscd_work/playlists.json"
node "$mscd_skill/scripts/netease/library.mjs" playlist "$mscd_playlist_id" --out "$mscd_work/target.json"
node "$mscd_skill/scripts/netease/library.mjs" playlist "$mscd_liked_id" --out "$mscd_work/liked.json"
```

从 `users.json` 中选取匹配的数字 UID，切勿将昵称当作 UID。`createdByUser` 用于区分用户自建歌单与收藏歌单。“我喜欢的音乐”名称因用户而异，切勿按固定名称或历史曲目数猜测。若用户指定了仅有少数字符的歌单名，应逐一查实其 ID 并保存快照。

处理整张专辑请求时（`library.mjs` 当前无内置 `album` 子命令，需直接请求 `/album?id=...` 手工构造计划 JSON），组装下载计划前比对 `album.size` 与实际返回歌曲数。将该发行版本的专辑名、封面、发行日期与专辑级艺人署名应用到每首标准化曲目：根据 `album.artists`（若该列表缺失则取 `album.artist`）生成可选字段 `albumArtist`，多位署名艺人用 ` / ` 连接；`artists` 则保持为单曲本身的演唱艺人列表，切勿从单曲合作艺人反推专辑艺人。打标器会独立保留并校验 `albumArtist`；遗漏该字段会导致 `nas` 上的 Lilt 等播放器把同一张专辑拆分成多个专辑分组。对复用的集合容器标注 `sourceType: "album"` 并保留原始专辑曲序。汇报专辑交付前，同时核验远端专辑分组、曲目总数及歌单归属。

`playlist` 子命令会按 `trackIds` 顺序补全 `/song/detail`，并保留 `declaredCount`、`returnedIds`、`unresolvedIds` 与 `countGap`。脚本不会自动轮询所有交叉校验接口；若出现计数缺口，请查阅 [网易云 API 说明](netease-api.md) 并排查。所有查询命令的 `--out` 均拒绝覆盖已有文件；如需刷新请换用新文件名。

## 3. 分析重叠并构建差集计划

```bash
node "$mscd_skill/scripts/netease/library.mjs" overlap \
  --snapshot "$mscd_work/target-a.json" --snapshot "$mscd_work/target-b.json" \
  --snapshot "$mscd_work/liked.json" --out "$mscd_work/overlap.json"
node "$mscd_skill/scripts/netease/library.mjs" plan \
  --snapshot "$mscd_work/target-a.json" --snapshot "$mscd_work/target-b.json" \
  --exclude "$mscd_work/liked.json" --out "$mscd_work/plan.json"
```

- 多次传入 `--snapshot` 添加目标歌单，多次传入 `--exclude` 添加排除歌单。下载单个歌单只需一个 `--snapshot`；无需排除时省略 `--exclude`。
- `overlap.json` 中的 `matrix` 按 `playlists` 顺序排列，每个单元格为两个歌单共享的歌曲 ID 数组；`unique` 统计去重后的唯一 ID 总数，`records` 为各歌单记录总数之和。
- 计划中的 `items` 按 ID 合并目标歌单，`memberships` 保留每首歌在各歌单中的原始位置，`skipped` 记录排除原因。
- `versionCandidates` 仅对比目标歌单与排除歌单：曲名与艺人一致、时长差不超过 20 ms 但 ID 不同。默认仍会下载这些候选曲目；仅当用户明确接受基于该元数据匹配的去重时才启用 `--dedupe-versions`。该匹配不证明两版录音完全相同，也不会合并目标歌单内部不同 ID 的发行版本。
- `--exclude` 仅依据歌单成员关系排除，不扫描本地磁盘。若用户要求按本地已有文件排除，须先核验本地清单与实际音频文件，仅将确实有效的原 ID 或替代 ID 加入工作计划，并保留可追溯的排除记录。
- 不完整的快照默认会阻断计划生成。若排查后仍有无法解析的 ID，可显式传入 `--allow-partial` 下载已解析部分；该开关不会消除缺口，最终报告仍须如实列明。排除快照中已知的 ID 即使缺少详情也会被排除，但 API 本身遗漏的 ID 无法凭空推断。

## 4. 下载与受控替代

```bash
node "$mscd_skill/scripts/netease/download.mjs" \
  --plan "$mscd_work/plan.json" --out "$mscd_output" --jobs 3
```

仅在用户同意有损回退时才加 `--allow-mp3`。脚本依次尝试 Meting 无损、网易云兼容无损/传统接口与 Meting 320，首个有效 FLAC 优先胜出。无 FLAC 时比较实测 MP3 码率——实际可能只有 192 或 128 kbps，严禁一律报成 320。本流程不会全网搜索所有平台，也不保证在多个 FLAC 源中挑选最高采样率。

下载单曲时，先运行 `library.mjs plan-song "$SONG_ID" --out "$mscd_work/plan.json"`，再用相同的下载命令即可。它会生成不虚构歌单的单曲计划，并将成品发布到输出根目录。既有歌单计划 schema 与 `.mscd` 状态结构均保持兼容。遇到路由、计数或音源质量异常时阅读 [网易云 API 说明](netease-api.md)；将 ENA-QWQ/Mscd 视作上游配置参考，而非上游 CLI 工具。修改服务基地址前先核对当前 `config.js`。

配套封面与歌词规则见 [封面获取](covers.md)（默认 1600px，可用 `--cover-size` 覆盖）与 [歌词获取](lyrics.md)（除非传 `--no-lrclib`，缺词时自动尝试元数据匹配的 LRCLIB；歧义候选留待手工审阅）。记录中会保留 `lyricSource` 与实际 `coverSize`，不会静默改动此前已成功的旧文件。

若失败条目需要改用其他发行版本，先搜索候选再拉取标准化详情：

```bash
node "$mscd_skill/scripts/netease/library.mjs" search-songs "$mscd_search_text" --out "$mscd_work/candidates.json"
node "$mscd_skill/scripts/netease/library.mjs" song "$mscd_candidate_id" --out "$mscd_work/candidate.json"
```

在本任务的 `replacements.json` 中，以原始歌曲 ID 为键，将完整候选曲目对象放入 `song`，并在 `note` 中写明核对过的差异与替代原因：

```json
{
  "10001": {
    "song": {
      "id": "10002", "title": "示例歌曲",
      "artists": [{"id": "20001", "name": "示例歌手"}],
      "album": {"id": "30002", "name": "示例专辑", "cover": "https://example.com/cover.jpg"},
      "durationMs": 180000, "track": 1, "disc": "1", "publishTime": 0
    },
    "note": "原单曲不可用；已核对艺人、时长及版本信息，使用获准的专辑发行。"
  }
}
```

以上示例 ID 与 URL 仅作格式说明，不可直接下载。通过 `--replacements "$mscd_work/replacements.json"` 启用替代规则，并在后续续传和审计时继续传入。脚本强制要求艺人匹配、时长差不超过 2 秒且必须填写 `note`；若曲名有差异，还须显式设置 `acceptTitleDifference: true`（仅在实际核对并获得必要授权后设置）。脚本不能替代人工试听或版本甄别。若替代音源与本计划中的另一首曲目或排除 ID 冲突，会被提前拒绝；请先调整计划或排除策略，避免重复下载。

## 5. 断点续传、输出与交付

重复运行原下载命令即可续传。审计时使用相同的计划、音质与替代参数，额外加上 `--audit`；审计不发起任何音频、歌词或封面网络请求，仅复核本地文件并更新记录与报告。整体移动输出目录后，只需更新 `--out`，相对路径与 M3U 引用均可继续使用。

| 文件 | 用途 |
| --- | --- |
| `<歌单名> [ID]/<序号> - <歌曲> [原始ID].flac/mp3` | 经校验的音频文件；跨歌单共享曲目存放在首个目标歌单目录中 |
| 各歌单目录下的 `playlist.m3u8` | 本次补充下载结果，按原歌单顺序引用共享文件；已排除曲目不列入此 M3U |
| `manifest.json`、`results.csv` | 成功/失败状态、实际音质、歌词、封面、来源 ID、替代说明与相对路径 |
| `.mscd/plan.json` | 固化的原始下载计划；不同任务请使用新的输出目录 |
| `.mscd/records/<原始ID>.json` | 单曲下载进度、哈希与校验结果 |
| `.mscd/summary.json`、`running.lock` | 汇总统计与进程锁；正常结束时自动移除锁文件 |

退出码 `0` 表示整个计划全部成功，且无缺失歌词或快照缺口；`2` 表示存在歌曲失败、歌词不可用或快照缺口，需逐类阅读报告处理；`1` 表示参数、锁冲突或其他全局错误。纯音乐不计入歌词不可用。

对已成功文件执行续传时，会校验标签、歌词哈希、时长、文件大小及音频数据包哈希；`--audit` 还会执行完整解码。普通续传不会为音频已成功但歌词暂缺的文件重新拉取歌词（补词流程见 [素材补全](enrichment.md)）。损坏文件会被保留并标记失败，绝不静默覆盖。

最终交付时，给出输出目录与清单链接，明确区分“可解析计划完成度”与“相对原歌单总数的完整度”。如实汇报实际 MP3 码率分布、歌词/纯音乐/缺词统计、替代发行版本及未解决错误；切勿将个人账号、音乐文件或运行状态提交到仓库。
