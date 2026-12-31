# Malody `.mc` 与 `.mcz` 格式规范

本规范已对照 Malody V iOS 实机可游玩谱面，以及开源转换器 `Jakads/malody2osu`、`ScarletSnow123/Malody_osu_con` 交叉验证。

## `.mc` 标准 JSON 结构（Dialect A，推荐唯一输出）

顶层字段严格按顺序保留：`meta`、`time`、`effect`、`note`、`extra`。

```json
{
  "meta": {
    "$ver": 0,
    "creator": "Antigravity",
    "background": "bg.jpg",
    "version": "4K Dan3 Lv.27",
    "preview": 80926,
    "id": 0,
    "mode": 0,
    "time": 1798698000,
    "song": {
      "title": "乔克叔叔",
      "artist": "周杰伦",
      "titleorg": "乔克叔叔",
      "artistorg": "周杰伦",
      "id": 0
    },
    "mode_ext": {
      "column": 4,
      "bar_begin": 0
    }
  },
  "time": [
    { "beat": [0, 0, 1], "bpm": 119.0 }
  ],
  "effect": [],
  "note": [
    { "beat": [4, 0, 1], "column": 0 },
    { "beat": [4, 1, 4], "endbeat": [5, 0, 1], "column": 3 },
    { "beat": [0, 0, 1], "sound": "uncle_joker.ogg", "vol": 100, "offset": 755, "type": 1 }
  ],
  "extra": {
    "test": { "divide": 4, "speed": 100, "save": 0, "lock": 0, "edit_mode": 0 }
  }
}
```

## 易错核心规则（高危避坑）

### 1. `beat` 三元组单位是「拍（四分音符）」，不是 4 拍小节
- `beat: [a, b, c]` 表示实数拍值 `a + b / c`（其中 `a >= 0`，`c > 0`，`0 <= b < c`，推荐约分为最简分数）。
- 第 1 小节第 1 拍若前留 1 小节缓冲，则对应 `[4, 0, 1]`（即第 4 拍），而非 `[1, 0, 1]`。
- **严禁出现负拍**（`[-1, 0, 0]` 在 Malody 内部是 `EmptyBeat` 哨兵）。若歌曲开头存在弱起音符（如 0.25 s 吉他扫弦），把时间轴第 0 拍前移整小节（4 拍）即可保持小节线对齐且所有拍号为正。

### 2. BGM 事件与 `offset` 正负号语义
- BGM 音频**不写在 `meta` 中**，而是放在 `note[]` 末尾的一条特殊记录，必须带 `"type": 1`、`"sound"`、`"vol"`、`"offset"`，且**不能带 `column`**。
- 普通单键与长条（Key 模式 `mode: 0`）**不要写 `type` 字段**，只需 `beat` + `column`（`0` 到 `keys-1`）；长条额外增加 `endbeat`（且严格 `endbeat > beat`）。
- **`offset` 精确换算公式（毫秒）**：
  $$\text{audio\_ms} = \text{chart\_ms} - \text{offset} = \text{beat} \times \frac{60000}{\text{bpm}} - \text{offset}$$
  - 若第 0 拍（`beat=0`）位于音频开始前 `755 ms`（例如第 4 拍对应音频 `1262 ms`，而 `4 * 504.20 = 2016.8 ms`），则 `offset = +755`（音频延后 755 ms 开播）。
  - 若第 0 拍位于音频开始后 `312 ms`（常见于 osu! 红线直转），则 `offset = -312`（从音频 312 ms 处对齐第 0 拍）。
  - 变速谱（多条 `time[]`）按拍段分段积分 `chart_ms`，再统一减去 `offset`。

### 3. `meta` 元数据细节
- `mode`: `0` = Key（下落式），`mode_ext.column`: `4` 表示 4K，`bar_begin`: `0`。
- `version`: Malody 无自动定级，但会解析 `version` 末尾的 `Lv.XX` 作为列表分级数字（如 `"4K Dan3 Lv.27"`、`"4K Hard Lv.25"`）。
- `preview`: 选歌试听起始时间，单位为**毫秒整数**（对应音频位置，如副歌前弱起 `80926`）。
- `song.title` / `song.artist`: 直接写 UTF-8 中文（同时填 `titleorg` / `artistorg`），客户端无论是否开启原名显示都能正常呈现中文曲名。

## `.mcz` 打包与媒体资产规范

1. **平铺根目录**：`.mcz` 本质为 `.zip`，所有资产（`.mc`、`.ogg`、`bg.jpg`）必须直接放在压缩包根目录，**严禁外层再套文件夹**。
2. **纯 ASCII 内部文件名**：`.mc`、`.ogg`、`bg.jpg` 文件名保持纯 ASCII（外部 `.mcz` 文件名可用中文），彻底规避跨系统解压与 iOS SMB 乱码。
3. **压缩策略**：`.mc` JSON 用 `ZIP_DEFLATED`；已压缩媒体 `.ogg` / `.jpg` 用 `ZIP_STORED`（不二次压缩，加快移动设备导入解压速度）。
4. **音频优先 `.ogg`**：
   ```powershell
   ffmpeg -y -i input.flac -vn -c:a libvorbis -q:a 6 -ar 44100 song.ogg
   ```
   转码后用 `ffprobe` 核验 `start_time=0.000000`；不要使用 `.mp3`（不同解码器对 576/1152 样本 encoder delay 处理不一，会导致 ±26 ms 漂移）。
5. **16:9 背景图制作**（适配平板与 PC 宽屏，不裁切方形封面人物/标题）：
   ```powershell
   ffmpeg -y -v error -i cover.jpg -filter_complex "[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,gblur=sigma=28,eq=brightness=-0.15:saturation=0.9[bg];[0:v]scale=-1:720[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2" -q:v 3 bg.jpg
   ```
