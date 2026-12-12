# 独立封面与内嵌专辑封面

默认以 **长边** 1600 像素为目标（方形封面通常为 1600 x 1600）。非方形图片必须保持原始宽高比。严禁裁剪、拉伸或放大尺寸更小的原图；源图小于目标尺寸时，按实际分辨率输出并在报告中标记 `belowTarget`。同一策略同时适用于下载配套封面、素材补全及 Apple 封装流程。

## 确定发行版本

优先从用户指定的曲目/专辑 URL 或经核验的目录 ID 入手。尽可能核对专辑名、专辑艺人、发行日期及版本说明；同一首歌曲的单曲版与专辑版可能使用不同封面。按名称搜索仅用于发现候选列表，不构成直接选用首条结果的授权。初始来源为网易云专辑/曲目详情与 Apple 目录/iTunes 接口；LRCLIB 不是封面来源。

```sh
node "$SKILL/scripts/covers.mjs" --netease-album-id "$ALBUM_ID" --out "$WORK/cover"
node "$SKILL/scripts/covers.mjs" --apple-id "$APPLE_ALBUM_ID" \
  --storefront "$STOREFRONT" --out "$WORK/cover"
```

`--netease-song-id` 会采用所选歌曲所属专辑的封面。`--apple-id` 同时接受单曲或专辑 ID，并通过免 Cookie 的公开 iTunes lookup 接口查询。其返回的封面 URL 仅为目录候选；必须核验实际下载后的像素尺寸，不要盲信 URL 中的尺寸标识。元数据查询不发起歌词、音频或参考源请求。

若需获取 Apple 目录模板及已知原始最大尺寸：

```sh
"$GAMDL_PYTHON" "$SKILL/scripts/apple/fetch_metadata.py" \
  --album-id "$APPLE_ALBUM_ID" --metadata-only --storefront "$STOREFRONT" \
  --output-dir "$WORK/catalog"
node "$SKILL/scripts/covers.mjs" --catalog "$WORK/catalog/catalog.json" \
  --out "$WORK/cover" --size max
```

`--metadata-only` 会跳过歌词请求，并允许免 Cookie 访问公开目录，同时支持 `--song-id`。若公开 Token 发现或目录访问失败，应直接汇报问题，不要为此安装 wrapper 或发起登录。

## 尺寸、格式与输出

通过 `--size 1600`、其他正整数像素值或 `max` 指定目标尺寸。优先请求服务方对应尺寸；若不可用，则尝试获取原始公开图片，仅在其长边超过目标值时才按比例缩小。网易云通过 `param=1600y1600` 指定尺寸；Apple 支持尺寸模板。指定 `max` 时，Apple 模板必须依据目录返回的实际原始尺寸填充，不得臆造超大数值。服务端即便响应了请求尺寸，返回低清放大图也不能证明原图具备该细节解析度。

`--url` 接受用户提供的公开 HTTPS 图片链接；`--file` 用于处理本地图片。走这两条路径时，agent 必须结合上下文明确其发行版本归属。无需转换时保留 JPEG/PNG 原格式；WebP 会转为 PNG 以便原生音频内嵌。不支持的图片格式或错误页响应会被直接拒绝。

该辅助脚本会创建全新的输出目录，写入 `cover.jpg` 或 `cover.png` 以及 `cover.json`，记录发行/来源 ID、实际尺寸、格式、是否缩放以及是否低于目标尺寸。脚本不修改音频标签，且对本地输入始终保留原图。需要内嵌封面时，将校验通过的封面文件传入对应封装或素材补全路径；两者默认均不会放大原图。
