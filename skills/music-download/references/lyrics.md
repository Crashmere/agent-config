# 独立歌词获取与来源选择

仅获取请求的歌词格式。不要仅仅为了拿歌词去下载音频、封面或 AAC 参考源（donor）。若用户提供了明确平台链接，优先采用对应平台来源；未指定平台时，LRCLIB 是便捷的公开 TXT/LRC 来源。需要可用的逐字时间轴或官方译文时，经授权的 Apple TTML 是官方首选方案。

## LRCLIB

[LRCLIB](https://lrclib.net) 是提供公开机器可读查询接口的社区歌词库。接口如有变动请查阅 [当前 API 文档](https://lrclib.net/docs)。`GET /api/search` 按 `track_name`、`artist_name` 及可选的 `album_name` 检索候选；`GET /api/get/<id>` 读取指定记录。`plainLyrics`、`syncedLyrics`、`instrumental`、时长与发行元数据均为独立字段。若实际返回了 `lyricsfile` 应予以保留；但有该字段并不代表每首歌都具备逐字时间轴或译文。

```sh
node "$SKILL/scripts/lyrics.mjs" --title "$TITLE" --artist "$ARTIST" \
  --album "$ALBUM" --duration "$SECONDS" --formats txt,lrc --out "$WORK/lyrics"
```

已知专辑名与时长时应如实提供，不要猜测。若仅有歌名和艺人，必须审阅候选列表与发行佐证。辅助脚本会排除存在差异的版本限定词，合并比较艺人（含标题中的 feat. 艺人），要求传入的专辑名匹配，并在提供时长时采用 2 秒容差。脚本无法辨别母带差异、音频剪辑或本身标错的社区记录。

`--formats` 可从 `txt,lrc,translation,yrc,source` 中任选；省略时保留全部可用源变体。若服务方未提供语言字段，保持为 `null`。用户指定语言时，应实际检查返回文本和真实语言变体，切勿仅凭查询条件就把社区歌词标记为英文或中文。

当多条记录均符合条件时，脚本会输出 `status: ambiguous` 及候选列表，并以退出码 2 退出，不写出歌词文件。人工审阅后，使用新的输出目录，并附加 `--id "$LRCLIB_ID"` 以及预期曲名/艺人/专辑/时长以复核所选记录。若仅指定 `--id` 而不提供预期元数据，则视为直接拉取单条记录，不构成跨平台验证匹配。切勿盲选第一条结果，也不要静默删去专辑约束来强行匹配。

## 网易云音乐 / Meting

```sh
node "$SKILL/scripts/lyrics.mjs" --provider netease --id "$NETEASE_SONG_ID" \
  --lrclib-fallback --out "$WORK/lyrics"
```

辅助脚本先获取歌曲身份信息，再请求 `lyric/new`，必要时回退至 Meting LRC。当前服务地址与覆盖参数详见 [网易云 API 说明](netease-api.md)。该路径无需账号凭据。`--lrclib-fallback` 启用基于元数据匹配的公开社区回退，但不会改变音频发行版本归属。若用户要求仅限官方歌词，切勿启用社区回退。

网易云有时会在 LRC 开头附带带时间戳的 JSON 制作人员信息记录。辅助脚本会按原始毫秒时间戳将其渲染为普通 LRC 行，同时在 `lyrics.json` 的 `sourceLrc` 字段中保留原文，并在选中 `source` 输出时写出 `lyrics.raw.lrc`。下载日志同样保留原始制作人员来源。这些标注仅为服务方上报信息，不等同于独立核验的词曲署名。

`nolyric` 与已知纯音乐标记应与正文歌词明确区分。Meting 返回的“这似乎是一首纯音乐呢，请尽情欣赏它吧！”即使在有人声的歌曲上也可能出现，仅表示缺少歌词；绝不可将其内嵌或据此判定为纯音乐。

## Apple Music

请使用已安装的 Gamdl Python 解释器，而非全局 Python。Cookie 必须已提前获得授权。选择实际区域商店（storefront）与经核验的目录歌曲 ID：

```sh
"$GAMDL_PYTHON" "$SKILL/scripts/apple/fetch_metadata.py" \
  --song-id "$APPLE_SONG_ID" --cookies "$COOKIES" \
  --storefront "$STOREFRONT" --language "$LANGUAGE" --output-dir "$WORK/apple-lyrics"
```

该命令仅拉取目录元数据与标准/逐字 TTML，不下载音频或封面。`--language` 指定请求地区语言；主报告 `lyrics.json` 始终选用原文语言文本，完整译文作为独立变体保存。如需纯译文或双语展示，须在封装或素材补全阶段显式指定。标准与逐字两种模式可能各自独立不可用。目录请求成功或 `hasLyrics: true` 都不保证能拿到 TTML。若该数据源鉴权失败，立即停止请求并报告脱敏后的错误，再视情况改用符合要求的公开来源。切勿索要用户密码。

针对已获取的本地 TTML，可运行 `scripts/apple/lyrics.py INPUT NEW_DIR [--enhanced]`。脚本会保留原文文本、逐字 span 与原始 TTML。Apple 官方译文通过内部段落 `key`（不一定等于 `xml:id`）关联原文；仅当官方译文覆盖全部段落时才生成替换变体。残缺译文一律标记为不可用，绝不拼凑原文与译文的混合体。

## 输出文件与状态

独立歌词任务都会输出 `lyrics.json`，包含状态、provider、origin、带命名空间的来源 ID、匹配/请求曲目信息、可用格式、原始时间轴状态及 `issues`。状态值包括 `available`、`instrumental`、`unavailable`、`request_failed` 或 `ambiguous`。Apple 路径还会保留各模式摘要与原始 TTML。

请求 TXT/LRC 时会写出 `lyrics.txt`，且仅在实际存在时间轴时才写出 LRC。译文/YRC/Lyricsfile 均为附加源文件，而非凭空生成的“升级版”。公开歌词脚本会在报告中检查时间戳单调递增与时长范围；嵌入 LRC 前先排查未通过项，或改用纯文本并保留原始时间轴文件。格式与元数据校验通过并不保证每个字词完全准确。未对照真实录音实测对齐前，一律将时间轴标注为未实测。

始终使用新的输出目录：文件绝不会被静默覆盖。公开歌词脚本退出码 `0` 表示可用或纯音乐；`2` 表示不可用、歧义或请求失败，需查阅报告；`1` 表示调用参数或文件发布错误。Apple 脚本退出码 `0` 仅确认目录元数据拉取成功，仍须阅读其 `lyrics.json` 与各模式 `issues`。
