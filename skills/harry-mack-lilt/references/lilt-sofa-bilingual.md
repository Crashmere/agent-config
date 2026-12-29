# Lilt 接口、双语 Enhanced LRC 与 SOFA 逐字对齐参考

当编写或排查 Lilt 入库、双语歌词格式或 `nas` 上 SOFA 英文对齐任务时，查阅本参考文档。

## 1. `nas` 本地回环访问契约

- Lilt 在 `nas` 上监听 `http://127.0.0.1:18089/lilt/api/`（Nginx 外部网关走设备 Cookie 鉴权，本地回环无需 Cookie）。
- 根据 `/root/src/Lilt/internal/music/http.go` 中的 `trustedWrite` 校验：直接请求未经过反代的 `127.0.0.1:18089` 时，**写接口（POST/PATCH/PUT/DELETE）必须发送与 `Host` 一致的 `Origin: http://127.0.0.1:18089`（或省略 `Origin`）**。若错误传入外网/局域网 HTTPS Origin（如 `https://192.168.1.9`），会被判定跨源返回 `403 {"error":"请求来源未授权"}`。
- 若宿主机 SSH 密钥限制了 `no-port-forwarding`，不要使用 `ssh -L` 隧道：先通过 `scp` 将待入库文件暂存至 `nas:/tmp/lilt-stage-<slug>/`，再直接通过 `ssh nas` 在本地运行 `scripts/ingest_lilt_sofa.py`，核验后删除临时目录。

## 2. Lilt 双语 Enhanced LRC 格式

Lilt 前端（`web/src/lyric-document.ts` 与 `web/src/lyric-text.tsx`）原生支持：
1. **逐字高亮（Enhanced LRC）**：`[mm:ss.mmm]<mm:ss.mmm>word1 <mm:ss.mmm>word2 ...`，所有词片拼接后须与原行文本逐字符一致。
2. **关联双语译文**：紧随原文行之后、**使用完全相同的行首时间戳 `[mm:ss.mmm]`** 的下一行，会被 Lilt 自动绑定为该行的关联翻译（渲染为 `lyric-secondary`，且在歌词工作台中跟随原行移动、不参与模型对齐）。

示例：
```lrc
[ti:Bike, Chicago, Bullet]
[ar:Harry Mack]
[al:Omegle Bars 83]
[by:Antigravity + Lilt SOFA]
[00:00.000]Beat: 'Thumper!' Prod. Fantom XXX | Words: Bike, Chicago, Bullet
[00:49.020]<00:49.020>Live <00:49.280>on <00:49.410>the <00:49.520>mic <00:49.810>and <00:50.020>I'm <00:50.180>ready <00:50.450>to <00:50.560>strike
[00:49.020]一拿上麦克风我就蓄势待发
```

## 3. SOFA CUDA 英文对齐约束与分段链式策略

Lilt 在 `nas` 上部署了 `tgm_en_v100` 英文歌声模型，词典位于 `/opt/lilt/bin/lyrics-model/model/english-dictionary.txt`，关键约束（见 `internal/music/lyrics_infer.py`）：

- **单元格预算上限**：单次未锁定搜索区间的 `帧数 × 音素数` 上限为 `60,000,000`。Harry Mack 语速极快（3 分钟约 800–1,000 词），整段一次提交会报错 `整段过长，请锁定几个已确认的歌词时间后重试`。
- **分段链式窗口解法**（已封装于 `scripts/ingest_lilt_sofa.py`）：
  1. 每次提交约 `14` 行正式说唱，额外附加 `3` 行前瞻缓冲（lookahead），仅保留前 `14` 行结果，规避窗口右边界截断；
  2. 下一窗起点取 `min(prev_last_word_end - 250ms, chunk_first_est - 1000ms)`，既承接上一窗毫秒级精准收尾，又防止偶发单句异常向后级联漂移；
  3. **必须排除前奏稀疏 ad-lib**：把正式第一句说唱之前的 `Yeah, uh, come on` 等前奏零散人声标为 `banter`，从第一句正式 Bar 前约 `1.2s` 开启首个 SOFA 窗口，避免模型把首段歌词向前吸进纯伴奏前奏中。
- **文本与词典规则**：
  - 分词正则：`['\u2019]?[A-Za-z]+(?:['\u2019][A-Za-z]+)*`；文本中严禁保留阿拉伯数字（需写为英文读法，如 `360` -> `three sixty`、`2023` -> `twenty twenty three`）；
  - OOV 词通过行级 `pronunciation` 字段逐词提供近音词典词或 `/` 连接的小写无重音 ARPAbet 音素；
  - **单音素词坑点**：`lyrics_infer.py` 通过 `"/" in pronunciation` 判断是否为音素序列，因此单个音素（如 `ayy` 对应的 `ey`）**必须写作 `"/ey"`**，否则会被当作英文单词查词典报错。

## 4. 常用说唱 OOV 音素参考表

`scripts/ingest_lilt_sofa.py` 内置以下高频词映射，并支持通过 `--oov-json` 传入本期补充词表（完整合法音素集：`aa ae ah ao aw ay b ch d dh dr dx eh er ey f g hh ih iy jh k l m n ng ow oy p r s sh t th tr uh uw v w y z zh`）：

| 词形 | 音素覆盖 | 词形 | 音素覆盖 |
| --- | --- | --- | --- |
| `ayy` | `/ey` | `omegle` | `ow/m/iy/g/ah/l` |
| `i'ma` | `ay/m/ah` | `freestyles` / `freestyle's` | `f/r/iy/s/t/ay/l/z` |
| `gon` (`gon'`) | `g/ao/n` | `homie` | `hh/ow/m/iy` |
| `hella` | `hh/eh/l/ah` | `hoodie` | `hh/uh/d/iy` |
| `dawg` | `d/ao/g` | `bruh` | `b/r/ah` |
| `dap` | `d/ae/p` | `swag` | `s/w/ae/g` |
| `steez` | `s/t/iy/z` | `repping` | `r/eh/p/ih/ng` |
| `illest` | `ih/l/ih/s/t` | `realest` | `r/iy/l/ih/s/t` |
| `'less` | `l/eh/s` | `vamanos` | `v/aa/m/ah/n/ow/s` |

## 5. 输入 JSON 最小完整 Schema

### `episode_spec.json`（供 `scripts/render_episode.py` 读取）

```json
{
  "source_video": "C:\\Users\\...\\episode.webm",
  "cover_source": "C:\\Users\\...\\episode.webp",
  "source_url": "https://www.youtube.com/watch?v=...",
  "artist": "Harry Mack",
  "episode": "Omegle Bars 83",
  "year": "2023",
  "segments": [
    {
      "track": 1,
      "slug": "01-bike-chicago-bullet",
      "title": "Bike, Chicago, Bullet",
      "mv_title": "Omegle Bars 83 #1 - Bike, Chicago, Bullet",
      "words": "Bike, Chicago, Bullet",
      "start": 45.10,
      "end": 238.40,
      "composer": "Fantom XXX",
      "beat_title": "Thumper!",
      "beat_url": "https://..."
    }
  ]
}
```

### `lyrics_draft.json`（供 `scripts/ingest_lilt_sofa.py` 读取）

顶层为轨道对象数组；每条轨道的 `start` 为原视频中的剪切起点秒数（与 `episode_spec.json` 一致），脚本会自动用 `orig_sec - start` 换算相对单曲时间：

```json
[
  {
    "track": 1,
    "slug": "01-bike-chicago-bullet",
    "title": "Bike, Chicago, Bullet",
    "artist": "Harry Mack",
    "album": "Omegle Bars 83",
    "start": 45.10,
    "header_note": "Beat: 'Thumper!' Prod. Fantom XXX | Words: Bike, Chicago, Bullet",
    "lines": [
      [49.00, "banter", "Give me three words!", "给我三个词！"],
      [94.12, "rap", "Live on the mic and I'm ready to strike", "一拿上麦克风我就蓄势待发"]
    ]
  }
]
```

## 6. 对齐与入库验收基线

- **音频**：`GET /api/tracks/{id}/stream?quality=original` 带 `Range: bytes=0-3` 返回 `206` 且内容为 `fLaC`；`HEAD /api/tracks/{id}/cover` 返回 `200 image/*`；`lyricsType == "lrc"`。
- **对齐偏差**：与精听秒级估算相比，平均偏差 `avg_drift < 0.8s`、最大偏差 `max_drift < 2.5s` 为良好；若某段偏差异常，优先核查漏行/多行、前奏 ad-lib 或长间奏。
- **MV**：`GET /api/mvs/{id}/stream?quality=original` Range `206` 正常，`HEAD /api/mvs/{id}/cover` 返回 `200 image/*`；首尾抽帧无转场绿幕与广告贴片。
