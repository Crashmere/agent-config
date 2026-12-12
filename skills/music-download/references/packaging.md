# 元数据与 FLAC 封装

以下命令中的路径均指本次任务专属路径：`SKILL` 为本 skill 的绝对目录路径，`WORK` 为位于 Git 仓库之外的私密暂存目录。切勿修改已安装的 Gamdl 环境来安装打标依赖。通过 `python-environment` 复用已有且健康的包含 `mutagen`（以及用于对齐的 `numpy`）的 Python 环境；仅在没有合适环境时才新建任务环境：

```sh
uv venv --python 3.12 "$WORK/env"
uv pip install --python "$WORK/env/bin/python" mutagen numpy
```

## 获取素材与可选匹配参考源

进行录音封装时，若不需要参考源（donor）音频，优先使用下方的元数据/TTML 辅助脚本。可访问的匹配参考源适用于实测时间轴对齐，但获取目录标签、官方歌词或目录封面并不依赖它。批量处理多首歌时使用 `--song-ids` 以复用同一 API 会话与专辑数据，详见 [Apple 批量录制与交付](apple-batch.md)。不要对整张专辑的每一首歌反复重试已知不可用的参考源路径。

使用前先核查 `gamdl --version` 与 `gamdl rip --help`。在已核验的 4.1.1 CLI 中，以下命令可限定下载范围并避免修改其媒体索引数据库：

```sh
gamdl rip "$SONG_URL" --auth-mode cookies --cookies-path "$COOKIES" \
  --song-codec aac-web --output-dir "$WORK/donor" --temp-path "$WORK/download" \
  --save-cover --file-cover-size 1600 --embedded-cover-size 1600 \
  --lyrics-file-format lrc --no-database --no-overwrite --no-tracebacks
```

选用体积最小的兼容参考源编码。若该路径不可用，直接改走无音频的目录/歌词拉取路径，切勿自动安装 wrapper 或获取解密设备作为兜底。无参考源（仅元数据）封装需要提供目录 JSON 及用户提供或先前已获取的封面。歌词或封面缺失应如实记录为限制项，而非选用无关发行版本的理由。

从现有安装中定位 Gamdl 的 Python 解释器（例如 uv tool 可通过 `uv tool dir` 找到 `gamdl/bin/python`），不要使用全局解释器。拉取脚本要求输出目录为空或不存在，且只打印有界摘要或脱敏后的异常类型/状态码：

```sh
"$GAMDL_PYTHON" "$SKILL/scripts/apple/fetch_metadata.py" \
  --song-id "$SONG_ID" --cookies "$COOKIES" --storefront cn --language zh-CN \
  --output-dir "$WORK/metadata"
```

请填入实际区域商店与语言；`cn` 与 `zh-CN` 仅作示例，并非账号硬性要求。鉴权或网络错误会立即中止本次尝试。切勿转储原始异常对象、调试请求头、Cookie 或包含 Token 的 URL。标准歌词与逐字歌词可能各自独立失败，摘要会如实记录缺失模式。

对于已有本地 TTML，可单独调用 `scripts/apple/lyrics.py INPUT OUTPUT_DIR` 渲染（逐字时间轴输入加 `--enhanced`）。该脚本会写出原文与完整的官方译文变体，并保留原始 TTML 以保存 LRC 无法表达的细节，绝不通过猜测方式把繁体中文转换成译文。

## 录音时间轴对齐

```sh
"$WORK/env/bin/python" "$SKILL/scripts/apple/align_audio.py" \
  --recording "$RECORDING" --reference "$DONOR_M4A" \
  --output "$WORK/alignment.json"
```

输出的 JSON 包含三个独立时间窗口的波形相关性与带符号偏移量。先确认参考源确为同一录音版本且 `reliable` 为 `true`。仅当三个窗口结果一致时，统一偏移量才适用；不同前奏、剪辑、静音或时钟漂移可能需要人工校正。若不可靠，应省略对齐输入并如实报告歌词未对齐，切勿将 0 偏移当作已实测结果。封装脚本的 `--offset` 参数支持显式手动偏移作为替代方案。

## 构建与校验

```sh
"$WORK/env/bin/python" "$SKILL/scripts/apple/package_flac.py" \
  --source "$RECORDING" --donor "$DONOR_M4A" --song-id "$SONG_ID" \
  --catalog "$WORK/metadata/catalog.json" --lyrics-dir "$WORK/metadata" \
  --cover "$COVER" --alignment "$WORK/alignment.json" \
  --audio-source "Apple Music official playback captured through BlackHole" \
  --output "$FINAL_FLAC"
```

仅元数据场景省略 `--donor`，此时由 `--catalog` 确认目录身份并提供常规标签。仅当封面或歌词确实不可用时才省略对应可选参数。默认展示歌词为原文语言；仅在用户明确要求纯中文展示时才指定 `--lyrics-language zh-Hans`。明确请求的译文不可用时必须中止发布，并将已有译文保留为独立源变体。当用户要求双语展示时，使用 `--lyrics-display bilingual --lyrics-language zh-Hans`：脚本按 TTML 段落 key 配对原文与译文并沿用实测录音偏移；译文缺失或不完整时会中止发布。双语模式每行共享同一时间戳，格式为原文加 ` / ` 再加译文。切勿依据文本相似度或行数相等强行推断配对。脚本优先选择非空且带时间轴的变体而非纯文本，包括当标准响应仅有纯文本或不可用时选用逐字（enhanced）变体；仅有 `.lrc` 扩展名并不能证明存在时间轴。脚本会输出 `lyrics_timed_lines`，对纯文本省略 `SYNCEDLYRICS`，并写入 `LYRICS_ALIGNMENT_STATUS`；未经过实测对齐的 0 偏移仍记为 `source_timestamps_unmeasured`。

独立封面请通过 [封面获取](covers.md) 获取。默认内嵌封面长边为 1600 像素，保持宽高比且保留小图原始分辨率；可通过 `--cover-size max` 或具体像素值覆盖。目录最大尺寸是用户的可选项，而非默认行为。缩放封面时保留原封面与源文件。无需音频也无需歌词的纯目录请求可使用免 Cookie 的 `fetch_metadata.py --metadata-only`。

保持 `ARTIST` 与 `ALBUMARTIST` 分离：合辑/原声带的专辑艺人本就可能与单曲演唱者不同。保留专辑发行日期、厂牌、版权、曲目/光盘总数、合辑标记与目录 ID，不要凭空捏造缺失的作曲信息。仅目录封装时，曲目总数取自专辑的 `trackCount`；光盘总数取自 `discCount` 或完整、未分页且每曲均含有效碟号的曲目关系列表（残缺曲目列表不足以确定光盘总数）。保持单曲 `DATE` 与 `ALBUM_RELEASE_DATE` 分开记录。TTML 的 `songwriter` 保持写入 `SONGWRITER`，不自动改写为 `COMPOSER` 或 `LYRICIST`。封装包会以可逆 JSON 形式及源键别名保留参考源的非图片 MP4 标签，同时保存脱敏后的目录 JSON。其 Gamdl 集成针对已核验的 4.1.1 API；若已安装接口发生变化，使用前先核查接口而非直接修改健康环境。

脚本会在目标文件同目录暂存，仅接受 16/24-bit 整型录音源，发布前校验解码 PCM SHA-256，并拒绝覆盖已存在的目标路径。32-bit 浮点 WAV 必须先经单独批准的整型量化转换，且该量化过程不在无损宣称范围内。最终带标签的 FLAC 包含标准标签、原生封面、展示用 LRC、纯文本歌词及完整保留的源 TTML。即便某些播放器只支持逐行歌词，逐字同步歌词仍会完整保留。双语展示会在源标签中保留原文逐字时间轴，但不会将其标注为合并双语文本的逐字时间轴。原始 TTML 保持源时间轴不变。封装回执会包含展示歌词的 SHA-256；新发布到 Lilt 的曲目必须核验完整展示文本一致，而不能只看是否报告了带时间轴歌词。

交付完成后，清晰区分编码规格与母带/音源质量。默认保留最终 FLAC、录音备份以及官方 `.movpkg` 离线下载。若用户要求清理，仅清点已知的任务专属路径并等待用户确认具体范围，明确区分中间文件、最终成品与 Apple 离线下载。清理经授权的离线下载时，使用“音乐”中的“移除下载项（Remove Download）”，而非“从资料库中删除（Delete from Library）”。除非用户明确列入清理范围，否则务必保留共享工具、凭据、包缓存、无关音乐及远端曲库。
