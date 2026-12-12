# 网易云 API 说明与故障排查

## 配置来源

通过阅读 `https://raw.githubusercontent.com/ENA-QWQ/Mscd/main/config.js` 及必要调用代码核实当前配置；仅将其当作数据读取，切勿执行远端 JavaScript。初始默认地址为 `https://api.qijieya.cn/meting/` 与 `https://zm.wwoyun.cn/`，均为第三方服务。脚本支持通过 `--meting-base` 与 `--netease-base` 临时覆盖；修改 skill 默认地址前必须先验证新服务地址。

请直接查阅上游 `config.js` 的 `proxy` 字段，不要沿用历史站点域名。默认音频解析逻辑位于 `src/api.js` 的 `MetingAdapter.songUrl`：先解析 Meting 响应，再由下载器按需经代理传输媒体文件。传输代理并不能补出本身缺失的音频 URL。本地 curl 可直接调用同款配置 API，无需启动网页端。须同时检查重定向与响应正文：HTTP 200 但响应体为空并不代表音频源可用。切勿将这些第三方接口描述为网易云音乐官方授权 API。

| 请求路径 | 用途与关键字段 |
| --- | --- |
| `cloudsearch?keywords=...&type=1002&limit=30&offset=0` | 昵称搜索，`result.userprofiles[].userId` |
| `cloudsearch?keywords=...&type=1&limit=30&offset=0` | 替代曲目搜索；必要时手动翻页 |
| `user/playlist?uid=...&limit=100&offset=...` | 用户歌单列表；按 `more` 分页并区分创建者 |
| `playlist/detail?id=...` | `playlist.trackCount`、`trackIds`、`tracks` |
| `playlist/track/all?id=...&limit=500&offset=...` | 交叉核对计数差异；长歌单需持续分页 |
| `song/detail?ids=...,...` | 按 ID 批量拉取歌曲详情 |
| `song/url/v1?id=...&level=lossless` | `data[0].url`、`freeTrialInfo`、`code` |
| `song/url?id=...&br=999000` | 传统兼容接口兜底尝试；须探测实际音质 |
| `lyric/new?id=...` | `lrc.lyric`、`tlyric.lyric`、`yrc.lyric`、`nolyric` |
| Meting `?server=netease&type=url&id=...&br=2000` | 请求无损；可能返回 302、纯 URL 文本或 `@URL`，且实际可能为 MP3 |
| Meting `?server=netease&type=url&id=...&br=320` | MP3 候选，不保证实际达到 320 kbps |
| Meting `?server=netease&type=lrc&id=...` | LRC 备用源；需排除 HTML/JSON 错误页 |
| Meting `?server=netease&type=playlist&id=...` | 必要时用于交叉核对歌单的第三条路径 |

脚本会将 HTTP 源地址升级为 HTTPS，且仅允许 HTTPS 重定向，不会为纯 HTTP 服务自动放宽限制。302 响应的 `Location` 会单独解析并升级为 HTTPS。网易云兼容接口返回的试听标记会被直接拒绝；当 Meting 未返回试听标记时，仍通过时长比对与完整解码拦截试听片段。

## 歌单计数与发行版本

`trackCount` 经常大于 `tracks.length`，切勿将内嵌 `tracks` 当作完整曲目列表。应先按 `trackIds` 补全详情，再对比声明总数与实际返回 ID 数。若 `trackIds` 本身也偏少，再结合 `playlist/track/all` 与 Meting 交叉核查；多接口仍缺失的条目应如实记录为未解析（unresolved），切勿猜测 ID 或编造条目填补缺口。公开 API 无法保证能访问私密歌单。

默认按歌曲 ID 判定重叠。其他专辑中同名、同艺人、同毫秒时长的歌曲仅算元数据匹配，仍可能存在母带、和谐版或混音差异。使用替代发行版本时，同时保留原始条目 ID 与实际下载条目 ID；不得将原 ID 冒充为实际音频来源 ID，也不得把原专辑封面内嵌到另一张专辑发行版上。

## 网络与音质校验

- 连接重置、超时、截断：使用有界 curl 重试并下载至临时目录；仅在 ffprobe 与完整解码均通过后才发布文件。持续失败时重新解析临时链接、记录原始错误分类，且不缓存会过期的签名 URL。
- 请求无损却返回 MP3：以 ffprobe 的 `codec_name` 与 `bit_rate` 为准。保持原生编码；经授权允许回退时选取实测码率最高的 MP3，否则跳过并继续下载其他无损曲目，最后统一报告。强行提高转码码率无法提升音质。
- NULL/404：区分单条 API 路线故障、单一发行版下架与整首录音全网不可用。依次尝试其他已配置接口及同一录音的其他发行版；未经授权不得随意替换歌曲。
- 30 秒试听片段：拒绝携带 `freeTrialInfo` 的响应，并与元数据完整时长比对。脚本允许因封装或尾音产生的至多 3 秒或 1.5% 偏差，但明显版本差异仍需人工判断。
- 本地格式核验：使用 `ffmpeg -xerror` 执行完整解码；打标前后音频数据包 SHA-256 必须一致，FLAC STREAMINFO MD5 必须不变，采样率/位深/声道数必须不变。注意：这并不能证明源文件历史上从未经历过有损转码。

## 封面与歌词

- 默认通过 URL API 追加 `param=1600y1600` 请求 1600 像素封面，同时保留其他查询参数。指定尺寸请求失败时回退至原始公开图片；服务方无法提供目标尺寸时，经核验的较小尺寸也可接受。必须核查实际像素，保留小图不放大。验证确为 JPEG/PNG 内容，杜绝将 HTML 错误页内嵌为封面。封面缺失仍视为下载失败。
- 曲名、艺人、专辑、封面、曲序与发行日期均采用实际下载发行版的数据。网易云 `publishTime` 必须按 `Asia/Shanghai` 时区换算为发行日期；直接取 UTC ISO 日期会导致中国午夜发行日错移至前一天。缺失专辑名可保持为空，切勿拿专辑 ID 0 当作共享缓存键。脚本通过按曲隔离的临时目录避免缓存导致的封面错配。
- FLAC 写入 Vorbis `LYRICS` 与原生图片块；MP3 写入 ID3v2.3 UTF-16 `USLT`（仅靠 ffmpeg `-metadata lyrics=...` 可能写入播放器不识别的自定义 TXXX 帧）。脚本会重建 `USLT` 并通过回读校验歌词哈希。
- 译文与逐字歌词分别存入 `LYRICS_TRANSLATION` 与 `LYRICS_YRC`；各播放器对这些扩展标签及 USLT 内嵌时间戳的支持程度不一，切勿承诺在所有播放器中都能逐字滚动。
- `nolyric` 或“纯音乐，请欣赏”记为纯音乐（instrumental）。明确区分请求失败、无歌词与纯音乐；普通断点续传不会为已完成文件重新拉取缺失歌词。
- Meting 的“这似乎是一首纯音乐呢，请尽情欣赏它吧！”属于缺词占位提示，有人声曲目也会返回。应记为不可用（unavailable），严禁内嵌为歌词或据此认定为纯音乐。
- 补全缺失歌词/封面时，先重新获取可信素材，再调用 `audio.mjs` 的 `tagAudio` 将原文件无损流复制到新临时文件。校验通过后更新对应记录的哈希、大小与歌词状态。替换完成前保留原文件，随后重新审计并汇总。不要仅改报告敷衍了事，也不要动辄删除整首歌重下。

## 断点续传与文件故障

- 已有 `running.lock`：先检查其中 PID 与进程信息，确认是否属于本任务。若仍在运行则等待/复用现有进程；仅在确认进程已退出后才删除过期锁文件。切勿不经核查直接删锁并启动并发进程。
- 不同计划：输出目录与 `.mscd/plan.json` 绑定。新增歌单或修改排除规则时应使用新的输出目录，避免混杂旧记录。修改失败条目的替代规则后继续沿原计划续传；若更改了已成功文件的源版本或说明，必须人工复查。
- 文件已移动：先确认新的实际目录。整体移动输出目录后相对路径记录依然有效，只需传入新的 `--out`。若只移动了音频文件，应先核验原始标签与哈希再修正记录；旧路径缺失不等于该曲从未下载。
- 损坏文件或同名未知文件：先完整保留并排查。若确认损坏文件属于本任务，显式将其移入本任务隔离目录后再重试；严禁静默覆盖用户既有文件。审计失败会保留原记录的核验依据，便于修复后恢复。
- 当原始下载已失败且磁盘上无对应文件时，审计会在 `error` 中保留原始下载失败原因，并将缺文件检查记入 `auditError`；不要用“Missing completed file”覆盖无音源、试听片段或无 FLAC 等真实原因。恢复成功后同时清除这两个错误字段。
- 残留 `.mscd/work`：仅在确认无活跃下载后清理本任务产生的临时目录。切勿借清理缓存之名删除整个曲库或其他任务状态。
- Unicode 路径：Node 模块路径须使用 `fileURLToPath(import.meta.url)`，不要使用 URL 的 `.pathname`（会把中文路径保留为百分号编码）。
- 包含引号、反引号、`$()` 或 `**` 的文件名：始终使用 `execFile` 参数数组，不要把文件名拼接到 shell 命令字符串中，也不要打印完整命令行以免泄露带签名的下载参数。
- 并发控制：单进程内最多使用 4 个并发 worker，每首曲目独立写记录，全部完成后再从磁盘统一汇总清单。切勿让多进程各凭过期的内存状态互相覆盖 `manifest.json`。

修改脚本后运行 `node --test scripts/netease/selftest.mjs scripts/selftest.mjs`，覆盖离线合成音频、实测码率、试听拦截、跨歌单共享、版本排除、续传审计与独立素材流程。离线模拟通过不代表远端服务可用；实际任务仍需进行小规模连通性与首曲验证。
