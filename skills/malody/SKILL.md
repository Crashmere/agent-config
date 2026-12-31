---
name: malody
description: "维护 Malody / Malody V 曲库与自制谱创作，涵盖音频分离定轴、4K 等级与 Dan 难度标定、谱面编排校验、曲包打包及 iOS SMB 局域网快传。"
---

# Malody 维护与自制谱创作

面向 Malody / Malody V（以 4K 下落式为核心，兼顾曲库与主题曲包维护）的端到端工作流，覆盖从音源获取、四轨分离定轴、对标实谱的难度标定、人体工学与多变编排、视听双核验，到 `.mcz` 打包与 iOS 局域网快传同步。

## 跨 Skill 协作边界

- 从 `nas` 上的 Lilt 曲库取歌或调用 `nas` 的 RTX 3070 GPU 环境时，遵循 `server-operations` 约定并在回复中明确标明目标主机为 `nas`。
- 本地或远程 Python 环境涉及第三方包安装、解释器选择或导入排障时，遵循 `python-environment`；本 Skill 附带的校验/打包/同步脚本仅依赖 Python 标准库（Windows 使用 `uv run --no-project python`）。
- 若 Lilt 曲库缺少目标歌曲而需下载无损音源、封面或歌词，先使用 `music-download` 或 `yt-dlp-download` 获取素材。

## 核心工作流：自制谱创作（6 步闭环）

### 1. 准备音源、封面与歌词素材
1. **获取音源**：优先从 `nas` 上 Lilt 数据库 `/opt/lilt/data/lilt.sqlite`（`tracks` 表的 `original_path`、`document` 中的 `lyricsText` 与 `/opt/lilt/data/covers/<track_id>/cover.jpg`）获取无损原曲与同步歌词，或使用用户指定的本地音频。
2. **音频转码**：统一用 `ffmpeg` 转为 **Ogg Vorbis（`.ogg`，44.1 kHz 立体声，`-q:a 6`，核验 `start_time=0.000000`）**。避免使用 `.mp3` 作为底音，以免编码器头部填充（约 26 ms）在不同设备上引发偏移漂移。
3. **背景图处理**：正方形专辑封面直接放入 Malody 会在 16:9 屏上裁切主体；用 `ffmpeg` 合成 `1280x720` 的 `bg.jpg`（高斯模糊压暗背景翼 + 居中完整清晰封面，约 80–150 KB）。
4. **纯 ASCII 内部命名**：曲包目录与 `.mc` / `.ogg` / `.jpg` 文件名**一律纯 ASCII**（防 iOS SMB 与 ZIP 编码乱码），曲名、曲师与难度名通过 UTF-8 JSON 写在 `meta` 中正常显示中文。

### 2. 分轨分离与亚毫秒定轴
详细 DSP 做法与避坑规则见 [references/charting-and-dan-calibration.md](references/charting-and-dan-calibration.md)。
1. **四轨分离**：优先使用 `nas` 上的 `/opt/lilt/bin/lyrics-model/venv/bin/python`（RTX 3070 CUDA + `torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS`）将歌曲分离为 `drums / bass / other / vocals`（在 `/tmp/` 缓存以便多轮调优复用）。
2. **测速与波形起点定轴**：在纯 `drums` 轨上带通分离底鼓/军鼓，用**样本精确时间戳**（`starts / sr * 1000` + `np.searchsorted`，严禁用整数毫秒步长近似索引）测量鼓点**波形上升沿**（而非滞后 6–12 ms 的 STFT 谱通量质心），按每 10 小节分块核查全曲漂移。
3. **段落与特殊拍号核查**：打印逐小节 16 分起音带，结合 LRC 歌词与直接听歌（`read_file` 音频窗口），确认前奏弱起、桥段停顿或 **2/4 半小节扩展**（导致后段小节相位偏移半小节）以及尾声纯人声/音效收尾点。

### 3. 以歌曲个性为核心的创意构思、扎实难度与控双押编排
详细实谱标尺与多流派技法见 [references/charting-and-dan-calibration.md](references/charting-and-dan-calibration.md)。
1. **打破单一模板，拒绝千篇一律**：**不要固守同一套谱型配方**（切忌把每首歌都做成一样的 Jumpstream / Handstream 套路，也不要用 `bar % 2` 机械复制同一套固定拍位骨架）。先完整听歌并分析每首歌独有的编曲灵魂——例如古风轮指、哥特说唱重拍、摇摆/三拍律动、钢琴分解织体、吉他切分、合唱爆发、留白戏剧感——为当前曲目设计**专属的记忆点与多段落变化**。
2. **歌曲风格至上，用户等级仅作参考**：大胆尝试有新意的写法——包括但不限于通谱 Technical 单键流、灵动流动长条（瀑布滑长条、错位放手、四指逐叠齐放）、非对称双手分工、单键纵连与特色锚点、摇摆三连（`1/12`、`1/24`）与 `1/32` 碎切、视觉对称几何构图，乃至适度克制的 `effect[]` 变速演出（SV）。**即使特色谱型会让难度偏离用户最初提出的参考等级，也大胆采用**，成谱后再如实定级，绝不为凑数字而阉割创意。
3. **难度硬底线与扎实平均密度（严禁 < Lv.20，绝不发水）**：绝不可做得过于简单或发水——**20 级以下的难度不可接受**。严格对照 [references/charting-and-dan-calibration.md](references/charting-and-dan-calibration.md) 的实谱平均 NPS / P80 / P95 / Peak 标尺（如 Lv.27–28 保持 Avg `10.0–11.8`、P80 `13.5–15.0`、P95 `14.5–16.0`），保证全曲稳稳站上高玩水准；**切忌为了追求“动态落差”或“低填满率”而把前奏/主歌/柔段写空导致手闲**，柔段同样通过细腻采音、灵动长条织体、1–2 小节微尺度快小段或巧妙切分维持趣味与操作感，绝不靠大片空白或单调 1/8 敷衍。
4. **严控双押依赖，回归流畅单键主导**：**严禁靠狂堆双押（尤其是频繁同手双押 `OO..`/`..OO`）硬凑平均 NPS 或拉难度**——双押泛滥会让打感发闷僵硬、体验极差。常规编排应保持 **单键（`1K`）主导（60%–78%）**，将 **双押（`2K`）控制在 18%–30%**（仅在真正需要强调的强重拍、副歌落点或短暂特色小节使用，绝不全曲铺满双押）。中低 BPM 下优先通过 **高速单键流（`1/16`、`1/24` 三连、`1/32` 碎切）、单键折返楼梯/交互、单键小纵连与灵动短中长条** 稳步拉高平均难度与流畅度。
5. **定级标签规范**：Malody 无自动定级，游戏内等级依赖 `meta.version` 字段；**按成谱真实体感把 `Lv.XX` 放在 `meta.version` 末尾**（如 `4K Dan3 Lv.27`、`4K Tech Lv.26`），确保客户端数值分级与排序正确解析。

### 4. 精确拍制编排与合理性复核
1. **统一有理拍制**：常规使用 **`24 ticks/beat`** 整数网格（含 `1/48` 扫弦或 `1/64` 倚音时使用 `48` / `192 ticks/beat`），导出最简分数 `[beat, num, denom]`；严格遵守 Malody `.mc` 规范（详见 [references/mc-format-and-mcz.md](references/mc-format-and-mcz.md)），特别注意 **`beat[0]` 是四分音符拍号而非 4 拍小节号**，且 **`audio_ms = beat * (60000 / bpm) - offset`**。
2. **区分“硬错误”与“手感/结构参考”**：生成 `.mc` 后运行：
   ```powershell
   uv run --no-project python scripts/validate_mcz.py <chart.mc|chart.mcz>
   ```
   - **必须清零的硬错误**：格式非法、负拍、同轨长条物理重叠（`ln_overlap == 0`）、同轨同时刻重复音符（`dup == 0`）、资源缺失。
   - **双押过载与手感参考指标**：重点核查 **`1K / 2K` 占比（警惕 `2K > 34%` 过度依赖双押）**、平均 NPS / P80 / P95 是否达到扎实标尺、以及轨道占比、纵连次数、尾判间距等用于排查无意算法失误的指标；若是为音乐表现刻意设计的特色配置（如刻意单手锚点、特色纵连、紧凑长条反手互动），保留创意即可，不必为了追求机械对称而磨平个性。

### 5. 视觉与打击音听测双验收
交付前在 `nas`（或具备 `numpy / soundfile / matplotlib` 与 `ffmpeg` 的环境）运行：
```bash
/opt/lilt/bin/lyrics-model/venv/bin/python scripts/render_preview.py \
  --mc <chart.mc> --audio <mix.wav|song.ogg> --out-dir <out_dir>
```
1. 用 `read_file` **目视检查** `chart_preview.png`（全曲 2 秒滚动 NPS 曲线 + 6 段 4K 落键谱面图），确认键型清晰、单键流与长条/重音层次分明、无大片双押堆砌或莫名断层。
2. 用 `read_file` **亲耳听测**合成的带打击音（Hitsound）对比音频，核验偏移是否精准贴合底鼓/军鼓/人声字头，以及高潮停顿与收尾是否干净利落。

### 6. 打包 `.mcz`、同步至设备与清理残留
- **本地打包**：使用 `scripts/pack_mcz.py` 将 `.mc` + `.ogg` + `bg.jpg` 平铺压入根目录生成 `.mcz`（不套外层文件夹，媒体项 `ZIP_STORED`），并自动运行校验。
- **iOS 局域网快传与曲库维护**：Malody V iOS 局域网快传走 **SMB**（`\\<IP>\Malody`，用户名 `Malody`，密码留空），**不是 HTTP**。完整连接、扫描 `chart.bin / collection.bin`、主题曲包（如周杰伦曲包）目录命名规范与覆盖更新步骤见 [references/ipad-lan-share-and-library.md](references/ipad-lan-share-and-library.md)，操作脚本见 `scripts/sync_ipad.py`。
- **推送后清理残留**：确认谱面成功推送到平板且目标目录文件完整后，默认**彻底删除本次创作的本地临时工作目录**（含 `.mcz`、平铺副本、`.mc`、`.ogg`、`bg.jpg`、生成脚本与预览听测文件），不留本地残留；仅在尚未推送设备或用户明确要求本地留档/分发时保留 `.mcz`。确认无需继续试打微调后，一并清理 `nas` 上 `/tmp/` 中对应的分轨与预览缓存。

## 资源导航

| 资源 | 用途与读取/调用时机 |
| --- | --- |
| [references/mc-format-and-mcz.md](references/mc-format-and-mcz.md) | 编写或排错 `.mc` JSON、核对 `offset` 正负号与 `.mcz` ZIP 结构时阅读 |
| [references/charting-and-dan-calibration.md](references/charting-and-dan-calibration.md) | 标定 4K 等级 / Dan 难度、控制双押占比、构思单键流/长条/纵连编排或音频分轨定轴时阅读 |
| [references/ipad-lan-share-and-library.md](references/ipad-lan-share-and-library.md) | 连接 iPad SMB 快传、扫描平板已有谱库、组织主题曲包或排错连接失败时阅读 |
| `scripts/validate_mcz.py` | 校验任意 `.mc` / `.mcz` 格式合法性，输出 4K 难度标尺、双押占比与人体工学报告 |
| `scripts/pack_mcz.py` | 一键转码 `.ogg` / 生成 16:9 `bg.jpg`、平铺打包 `.mcz` 并自动校验 |
| `scripts/render_preview.py` | 生成全曲 NPS 曲线 + 6 段 4K 谱面图，并合成带打击音的对音听测片段 |
| `scripts/sync_ipad.py` | 探测并挂载 iPad SMB 快传、解析 `chart.bin` 扫描实谱、安全推送/覆盖曲包 |

## 安全边界

- **保护平板现有数据**：切勿删除或覆盖用户平板上与当前任务无关的谱面、`chart.bin`、`score.bin`、`collection.bin` 或 `config.json`；同一曲目修改难度名/文件名时，先确认旧 `.mc` 是否需清理，避免同目录残留重复谱面（多曲合集目录如 `Jay_Chou_Pack/` 严禁使用 `--clean-old-mc`）。
- **不盲猜协议与端口**：遇到局域网快传不可达先以 1.5–2 秒超时探测 TCP 445，确认平板是否熄屏或切出「工作中」状态，不要用 `curl` 或浏览器瞎扫未知 HTTP 端口。
- **诚实标定与底线守恒**：以歌曲自身特点优先并大胆尝试新颖谱型，但**绝不产出 Lv.20 以下的偏水谱面，也不靠堆双押发水拉难度**；成谱后按实测平均 NPS 与 P95 标尺诚实标注等级，不虚标也不强行套模板。若为真鼓飘速或变速曲，明确告知需试打后微调偏移或局部 BPM；创作与迭代期间保留可回溯的脚本与校验结果，待确认推送至设备后再按步骤 6 清理本地临时目录。
