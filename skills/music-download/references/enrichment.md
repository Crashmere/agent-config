# 无需重下音频的素材补全

发起查询前，先读取本地音频的实际元数据。依据实际曲目与版本去匹配目标歌词和专辑封面；仅凭文件名或历史清单无法确认当前文件内容。只通过 [歌词获取](lyrics.md) 与 [封面获取](covers.md) 补齐缺失或新请求的素材，不要重新录制或重新下载本身完好的音频。

## FLAC / MP3

```sh
node "$SKILL/scripts/retag.mjs" --source "$ORIGINAL_AUDIO" --out "$NEW_AUDIO" \
  --lyrics "$WORK/lyrics/lyrics.json" --cover "$WORK/cover/cover.jpg"
```

仅请求其中一项素材时可省略另一项；未提供新封面时会保留原有内嵌图片。`--lyrics` 也接受原始 TXT/LRC 文件。使用结果前先核查来源身份与 `timingCheck` 中的任何异常。该脚本不发起网络请求，也不做自动匹配；它会保留可读的输入元数据，写入 FLAC `LYRICS` 或 MP3 `USLT`，并在发布新文件前依次验证完整解码、音频数据包未改动、音频属性一致、歌词回读匹配与封面存在。脚本绝不覆盖原文件，也不改变原生 FLAC/MP3 编码。FFmpeg 的元数据往返复制并不保证保留所有非标准 ID3 帧，因此务必保留原文件以便恢复。仅在用户明确要求时才传入 `--cover-size max`。

对于保留了目录与 TTML 素材包的 Apple FLAC，优先使用原生 Python 辅助脚本：

```sh
"$PACKAGING_PYTHON" "$SKILL/scripts/apple/enrich_flac.py" \
  --source "$ORIGINAL_FLAC" --output "$NEW_FLAC" --song-id "$APPLE_SONG_ID" \
  --lyrics-dir "$APPLE_MATERIALS" --lyrics-display bilingual --lyrics-language zh-Hans
```

该脚本会核验带命名空间的目录身份、复用原文件已有的歌词对齐信息、保留其余元数据与封面，并在无覆盖发布前同时核验原生音频帧哈希与完整解码 PCM 哈希。默认展示模式为 `original`（即使 `--lyrics-language` 默认为 `zh-Hans`，也不会自动切为译文）；需显式传入 `--lyrics-display bilingual` 或 `--lyrics-display translation`。TTML 配对与缺失中止规则见 [歌词获取](lyrics.md)。切勿复用其他歌曲的录音对齐偏移量。

Apple 生成的 `lyrics.json` 也可用于嵌入其选定的原文变体。处理原始 TXT/LRC 输入时，`retag.mjs` 会同步更新主展示/同步/纯文本展示字段，并清除过时的逐字展示字段。需要保留完整来源信息、语言标记、逐字时间轴与独立变体时，请使用上述原生 Apple 辅助脚本。由于各播放器支持情况不一，原始 TTML/YRC 保持独立存储。

确认替换完成后，仍应保留编辑前的原文件，并更新本地任务回执指向新文件。对于 Lilt 中已存在的曲目，必须使用带版本保护的歌词 PATCH 接口（校验预期音频/歌词版本），而不要依赖重复上传识别；完成后同时核验目录歌词文本、音频标签、未改动的声音内容以及保留不变的曲目 ID。

## 存量网易云 `.mscd` 日志

普通的断点续传会核验已成功音频，但不会重新补全缺失歌词。对于由 `.mscd` 管理的文件，先重新获取可靠配套素材，再使用 `scripts/netease/audio.mjs` 中的 `tagAudio`，配合经核验的歌曲对象与原歌单曲目 ID，将原音频无损流复制到新的临时输出文件中。校验通过后，更新对应记录的歌词/来源状态、文件大小、歌词哈希以及保持不变的数据包哈希。在任何请求的文件替换完成前保留原文件，最后按原计划重新执行审计与汇总。切勿只修改报告就宣称已内嵌新歌词，也不要把独立 `retag.mjs` 的输出文件当作旧日志已自动关联的结果。同一状态目录只能由单个写入方操作。

对于已有的 WAV/ALAC 录音文件，请改用 [元数据与 FLAC 封装](packaging.md)，该流程会校验解码 PCM 一致性，并保留 Apple 目录元数据与原始 TTML。
