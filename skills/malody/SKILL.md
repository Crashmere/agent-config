---
name: malody
description: "维护 Malody / Malody V 曲库与自制谱创作，涵盖音频分离定轴、4K 等级与 Dan 难度标定、谱面编排校验、曲包打包及 iOS SMB 局域网快传。"
---

# Malody 维护与自制谱创作

面向 Malody / Malody V（以 4K 下落式为核心，兼顾曲库与主题曲包维护）的端到端工作流，覆盖从音源获取、四轨分离定轴、对标商店精品实谱的宏观剧本与防单调编排、视听双核验，到 `.mcz` 打包与 iOS 局域网快传同步。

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

### 3. 宏观段落剧本与商店级创意构思（防单调核心）
详细实谱标尺、商店精品谱技法拆解与防单调阈值见 [references/charting-and-dan-calibration.md](references/charting-and-dan-calibration.md)。
1. **对标商店非段位精品谱，摒弃“低 BPM 硬凑平均 NPS”陷阱**：不要拿 Dan 段位平均 NPS 去框定 90–135 BPM 的流行/古风/R&B 曲目；**严禁为凑平均 NPS 而把全曲 1/16 拍位填满（`slot_fill > 0.88`）**。商店高难谱（如 120 BPM 5.8 NPS 的 Lv.27、158 BPM 9.9 NPS 的 Lv.28）靠的是 **峰值爆发 + 复调长条 + 局部细分换挡 + 动态落差**，而非全程匀速铺键。
2. **落键前必写「宏观段落剧本（Section Storyboard）」**：先完整听歌，把整首歌划分为 6–10 个结构段，**强制相邻段落切换核心质感**（如：稀疏留白/复调长条接力 → 附点切分短盾长条 → 骤停呼吸/4K 砸拍 → 同手双押镜像重拍 → 纯单点 0% LN 爆发流/局部 1/24–1/48 滚键），且同一首歌的副歌 1 / 副歌 2 / 终副歌必须有清晰的编排递进。
3. **以 2–4 拍“手型动机”而非逐行随机游走作曲**：
   - **敢于留白与呼吸**：允许柔段/桥段降至 `3–6 NPS` 并保留真实停顿（`≥ 0.6s`），把动态落差（`P95 - P10`）与 `NPS CV` 真正拉开。
   - **解放同手双押与非对称分工**：商店精品谱的同手双押（`OO..`/`..OO`）占比普遍在 **35%–50%**；主动设计左右手重拍对撞、镜像呼应（Call & Response）、单手低音锚/双长条持押 + 另手旋律交互，**停止追求机械 `25/25/25/25` 四轨均分**。
   - **段落化复调长条 + 句内细分换挡**：长条应成段集中（25%–50% 复调交错/接力长条）并与 0% LN 纯单点爆发段形成反差；中低 BPM 下大胆运用 **1/24 三连、1/32 滚键、1/48 扫弦与 1/64 倚音（Flam）** 制造记忆点；若歌曲确有戏剧停顿或渐慢，也可克制加入 `effect[]` SV，但纯靠音符编排与段落对比本身就能做到极佳变化度。
4. **难度硬底线（严禁 < Lv.20）与诚实定级**：全曲综合体感**不可低于 Lv.20**（用户最初等级仅作参考，优先保歌曲个性与创意，成谱后按实测多维体感如实标注 `Lv.XX` 于 `meta.version` 末尾，如 `4K Tech Lv.26`、`4K Tranquility Lv.27`）。

### 4. 精确拍制编排与防单调体检
1. **统一有理拍制**：常规使用 **`24 ticks/beat`** 整数网格（含 `1/48` 扫弦或 `1/64` 倚音时使用 `48` / `192 ticks/beat`），导出最简分数 `[beat, num, denom]`；严格遵守 Malody `.mc` 规范（详见 [references/mc-format-and-mcz.md](references/mc-format-and-mcz.md)），特别注意 **`beat[0]` 是四分音符拍号而非 4 拍小节号**，且 **`audio_ms = beat * (60000 / bpm) - offset`**。
2. **三层体检（硬错误 / 手感提示 / 防单调变化度）**：生成 `.mc` 后运行：
   ```powershell
   uv run --no-project python scripts/validate_mcz.py <chart.mc|chart.mcz>
   ```
   - **必须清零的硬错误（`errors`）**：格式非法、负拍、同轨长条物理重叠（`ln_overlap == 0`）、同轨同时刻重复音符（`dup == 0`）、资源缺失。
   - **手感参考提示（`warnings`）**：用于排查无意造成的算法误叠；若属刻意设计的紧凑 LN 接力或重音纵连，确认可执行后可保留。
   - **防单调变化度体检（`monotony_notes`）**：自动核查 `slot_fill`（1/16 填满率）、`nps_cv`（动态起伏）、`sec_shift`（相邻段落切换度）、`ioi_ent / ioi_chg`（节奏步长多样性）与 `same_hand_2k_pct`（同手双押比例）；若触发多项单调警告，**在渲染听测前先返工重构段落反差与乐句动机**。

### 5. 视觉与打击音听测双验收
交付前在 `nas`（或具备 `numpy / soundfile / matplotlib` 与 `ffmpeg` 的环境）运行：
```bash
/opt/lilt/bin/lyrics-model/venv/bin/python scripts/render_preview.py \
  --mc <chart.mc> --audio <mix.wav|song.ogg> --out-dir <out_dir>
```
1. 用 `read_file` **目视检查** `chart_preview.png`（全曲 2 秒滚动 NPS 曲线 + 6 段 4K 落键谱面图），确认动态曲线有真实波峰波谷、段落间视觉纹理明显不同，且无莫名堆键或断层。
2. 用 `read_file` **亲耳听测**合成的带打击音（Hitsound）对比音频，核验偏移是否精准贴合底鼓/军鼓/人声字头，以及停顿、倚音爆发与收尾是否干净利落。

### 6. 打包 `.mcz`、同步至设备与清理残留
- **本地打包**：使用 `scripts/pack_mcz.py` 将 `.mc` + `.ogg` + `bg.jpg` 平铺压入根目录生成 `.mcz`（不套外层文件夹，媒体项 `ZIP_STORED`），并自动运行校验。
- **iOS 局域网快传与曲库维护**：Malody V iOS 局域网快传走 **SMB**（`\\<IP>\Malody`，用户名 `Malody`，密码留空），**不是 HTTP**。完整连接、扫描 `chart.bin / collection.bin`、主题曲包（如周杰伦曲包）目录命名规范与覆盖更新步骤见 [references/ipad-lan-share-and-library.md](references/ipad-lan-share-and-library.md)，操作脚本见 `scripts/sync_ipad.py`。
- **推送后清理残留**：确认谱面成功推送到平板且目标目录文件完整后，默认**彻底删除本次创作的本地临时工作目录**（含 `.mcz`、平铺副本、`.mc`、`.ogg`、`bg.jpg`、生成脚本与预览听测文件），不留本地残留；仅在尚未推送设备或用户明确要求本地留档/分发时保留 `.mcz`。确认无需继续试打微调后，一并清理 `nas` 上 `/tmp/` 中对应的分轨与预览缓存。

## 资源导航

| 资源 | 用途与读取/调用时机 |
| --- | --- |
| [references/mc-format-and-mcz.md](references/mc-format-and-mcz.md) | 编写或排错 `.mc` JSON、核对 `offset` 正负号与 `.mcz` ZIP 结构时阅读 |
| [references/charting-and-dan-calibration.md](references/charting-and-dan-calibration.md) | 制定段落剧本、标定商店级 4K 难度、参考防单调指标与实战技法或音频分轨定轴时阅读 |
| [references/ipad-lan-share-and-library.md](references/ipad-lan-share-and-library.md) | 连接 iPad SMB 快传、扫描平板已有谱库、组织主题曲包或排错连接失败时阅读 |
| `scripts/validate_mcz.py` | 校验任意 `.mc` / `.mcz` 格式合法性，输出多维难度估算、人体工学与防单调变化度体检 |
| `scripts/pack_mcz.py` | 一键转码 `.ogg` / 生成 16:9 `bg.jpg`、平铺打包 `.mcz` 并自动校验 |
| `scripts/render_preview.py` | 生成全曲 NPS 曲线 + 6 段 4K 谱面图，并合成带打击音的对音听测片段 |
| `scripts/sync_ipad.py` | 探测并挂载 iPad SMB 快传、解析 `chart.bin` 扫描实谱、安全推送/覆盖曲包 |

## 安全边界

- **保护平板现有数据**：切勿删除或覆盖用户平板上与当前任务无关的谱面、`chart.bin`、`score.bin`、`collection.bin` 或 `config.json`；同一曲目修改难度名/文件名时，先确认旧 `.mc` 是否需清理，避免同目录残留重复谱面。
- **不盲猜协议与端口**：遇到局域网快传不可达先以 1.5–2 秒超时探测 TCP 445，确认平板是否熄屏或切出「工作中」状态，不要用 `curl` 或浏览器瞎扫未知 HTTP 端口。
- **诚实标定与底线守恒**：以歌曲自身特点与商店精品谱标准优先，严禁为凑平均 NPS 把全曲压平，亦**绝不产出 Lv.20 以下的偏水谱面**；成谱后按实测多维体感诚实标注等级。若为真鼓飘速或变速曲，明确告知需试打后微调偏移或局部 BPM；创作与迭代期间保留可回溯的脚本与校验结果，待确认推送至设备后再按步骤 6 清理本地临时目录。
