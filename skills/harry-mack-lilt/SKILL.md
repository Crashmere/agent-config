---
name: harry-mack-lilt
description: "将 Harry Mack 等即兴说唱视频精剪为优化 FLAC 单曲与 4K MV，生成中英双语逐字同步歌词并入库 nas 上的 Lilt 单曲集。"
---

# Harry Mack 即兴说唱单曲集与 Lilt 入库

将多段式即兴说唱视频（如 Harry Mack 的 *Omegle Bars*、*Guerrilla Bars* 等）系统化加工为可反复聆听的优化 FLAC 单曲与帧级精剪 4K MV，配合精校中英双语歌词与 `nas` 上 Lilt 内置的 SOFA CUDA 逐字对齐，持续扩充个人单曲集与 MV 库。

## 依赖与跨 Skill 分工

- **视频下载**：先通过 `yt-dlp-download` 完整下载原视频、封面、简介（内含 Beat 制作人信息）、字幕及 `.info.json`；不在本 Skill 中重复维护下载逻辑。
- **服务器与 Lilt 运维**：操作 `nas` 上的 Lilt 服务或排查运维配置时遵循 `server-operations`，并查阅 `nas:/root/src/Lilt/docs/API.md` 与 `LYRICS.md`。
- **本地工具**：本机需有 `ffmpeg`、`ffprobe` 及 `python3`（Windows 上使用 `uv run --no-project python`）；缺失工具按 `software-installation` 处理。随附脚本仅使用 Python 标准库。
- **数据安全**：原始视频、裁剪成品、歌词草稿与入库回执一律保存在本机任务目录（默认 `~/Downloads/YouTube/<Episode>_Processed/`），绝不写入 `agent-config` 仓库；临时传输至 `nas:/tmp/` 的暂存文件在核验完成后立即清理。

## 默认制作规范（除非用户当次另行指定）

| 维度 | 默认策略 |
| --- | --- |
| **剪切范围** | **完整互动版**：剔除开头预告片、中插赞助广告（如 AG1 及其绿幕转场）和结尾巡演/Patreon 贴片；保留每段正式 Freestyle 完整的“要词互动 + 说唱 + 路人反应”。 |
| **音频单曲** | 两阶段线性响度标准化（`-14.0 LUFS` / `-1.0 dBTP`）+ `30 Hz` 高通滤波 + 温和峰值压缩（压制 Omegle 路人麦尖叫爆音，保留原声动态）+ 首尾平滑淡入淡出（`0.25s` / `0.50s`），封装为 `48 kHz / 16-bit` 立体声 FLAC 并内嵌原视频官方封面（保持原宽高比不拉伸）。在 `COMMENT` 中如实记录源 YouTube 链接、关键词、Beat 制作人与重封装来源，绝不宣称为母带无损。 |
| **4K MV** | 帧级精确剪辑（避免关键帧偏移导致广告残留），复用同一份优化后母带音频编码为 `AAC 256 kbps`，视频采用硬件编码优先（`h264_nvenc` / `h264_amf` / `h264_qsv`，回退 `libx264`）输出 `yuv420p` 高画质 `MP4 (+faststart)` 并配首尾淡入淡出，兼容全端浏览器原生播放。 |
| **中英双语歌词** | 以实际听音精听校对为准（切勿盲信残缺或错词的 YouTube 自动字幕），逐句撰写贴合说唱双关与梗点的中文意译；入库后调用 `nas` 上 Lilt 的离线 SOFA CUDA 英文引擎执行分段链式逐字对齐，输出 Enhanced LRC（`<mm:ss.mmm>` 逐字高亮 + 同时间戳关联中文译文）。 |
| **Lilt 组织方式** | 按期建专辑（`Album: Omegle Bars <N>`、`Artist / AlbumArtist: Harry Mack`、`Track 1..K`、`Composer: <Beat Producer>`、`Tags: ["Freestyle", "Omegle Bars"]`），同时追加至手动歌单 `Harry Mack`；MV 以 `<Episode> #<Track> - <Words>` 入库 Lilt MV 库（`Artist: Harry Mack`）。 |

## 标准执行流程

### 1. 拆解视频结构与定位帧级切点

1. 读取已下载的 `.description`（提取每段 Beat 歌名、制作人与链接）与 `.info.json`（查看章节与上传年份）。
2. 提取轻量音频预览（MP3），分 2 分钟左右切片精听全部正式段落，记录：
   - 每段 3 个关键词（用作曲名，如 `Bike, Chicago, Bullet`）；
   - 开头寒暄/要词、前奏 ad-lib、正式开唱、说唱结束与结尾反应的秒级时间；
   - 完整逐字英文台词与说唱歌词（含每句近似秒数，标注 `banter` 与 `rap`）。
3. 运行 `scripts/inspect_boundaries.py` 对每个待切边界（片头衔接、广告起止、段间转场、片尾贴片）检测画面突变并生成带时间戳的 2 fps / 10 fps 缩略图网格，目视确认精确到 `0.05s` 的起止切点，彻底避开转场绿幕与贴片帧。

### 2. 音频母带优化与 4K MV 渲染

1. 编写本期 `episode_spec.json`（包含原视频路径、官方封面路径、专辑名、年份、各段精确 `start`/`end`、关键词、Beat 制作人及 URL，完整结构示例见 [references/lilt-sofa-bilingual.md](references/lilt-sofa-bilingual.md)）。
2. 运行 `scripts/render_episode.py --spec episode_spec.json --out-dir <OUT_DIR>`：
   - 自动转换官方封面为高质量 JPEG（不放大、不裁剪）；
   - 对每段执行 Pass-1 响度测定 -> Pass-2 线性响度标准化与柔和峰值限幅 -> 封装 FLAC 并写入完整标签与内嵌封面 -> 回测最终 LUFS/True Peak；
   - 使用同一份优化音频渲染帧级精剪 4K MP4 MV，并自动生成首尾抽帧校验图 `mv_bounds_grid.jpg`。
3. 目视核验 `mv_bounds_grid.jpg`，确认每段 MV 首尾帧均干净无广告/转场残留，且各首 FLAC 响度稳定在 `-14.0 ± 0.3 LUFS`、True Peak `<= -0.9 dBTP`。

### 3. 整理双语歌词并检查 SOFA 词典

1. 生成 `lyrics_draft.json`（完整结构含顶层 `track`/`slug`/`title`/`artist`/`album`/`start`/`lines` 字段，示例见 [references/lilt-sofa-bilingual.md](references/lilt-sofa-bilingual.md)），每行包含 `(orig_sec, kind, en, zh)`：
   - 互动对话与**前奏零散 ad-lib**（如 `"Yeah, yeah, okay, uh..."`）一律标为 `banter`，切勿将前奏长间隙里的稀疏 ad-lib 混入首段 SOFA 窗口，否则会把首句正式说唱向前拉偏数秒；
   - 正式说唱行标为 `rap`，英文中的阿拉伯数字必须写作演唱读法（如 `360` -> `three sixty`），否则 SOFA 会拒审。
2. 提前在 `nas` 上比对所有 `rap` 英文词与 `/opt/lilt/bin/lyrics-model/model/english-dictionary.txt`；对未收录的说唱俚语、专有名词或人名补充 ARPAbet 音素覆盖（详见 [Lilt 与 SOFA 双语对齐参考](references/lilt-sofa-bilingual.md)，特别注意单音素词必须以 `/` 开头如 `"/ey"`）。

### 4. 上传至 `nas` Lilt、执行 SOFA 逐字对齐并核验

1. 将本地成品（`manifest.json`、`lyrics_draft.json`、`audio/*.flac`、`mv/*.mp4` 及可选自定义 `--oov-json`）通过 `scp` 暂存至 `nas:/tmp/lilt-stage-<slug>/`。
2. 在 `nas` 上直接运行 `scripts/ingest_lilt_sofa.py`（通过本地回环 `http://127.0.0.1:18089/lilt/api` 与同源 `Origin: http://127.0.0.1:18089` 访问，避免 `-L` 端口转发受限；处理非 *Omegle Bars* 系列如 *Guerrilla Bars* 时须显式传入 `--tags Freestyle "<Series>"`，避免误打默认标签）：
   - 顺序分片（16 MiB）并按 SHA-256 校验上传全部 FLAC 与 4K MV（自动识别重复哈希，幂等可重跑）；
   - 按分段链式窗口（默认每窗 14 行 + 3 行前瞻缓冲，并用估算起点防漂移钳位）调用 Lilt SOFA CUDA 引擎对齐全部 `rap` 行；
   - 拼装 Enhanced LRC（`[mm:ss.mmm]<mm:ss.mmm>word...` 紧接同时间戳 `[mm:ss.mmm]中文翻译`），通过带版本保护的 `PATCH` 写回曲目并打上标签；
   - 逐项核验原始 FLAC 流 Range `206` + `fLaC` 文件头、音频封面 `HEAD`、MV 流 Range `206` 与海报 `HEAD`；
   - 自动创建或幂等追加至手动歌单 `Harry Mack`（不会删除或覆盖已有曲目）。
3. **对齐质量巡检**：检查脚本输出的 `avg_drift`（目标 `< 0.8s`）与 `max_drift`（目标 `< 2.5s`）。若出现单段漂移，优先检查是否误混入了前奏稀疏 ad-lib、缺漏了某句重复副歌，或存在长器乐间奏需要切分窗口，修正后重跑即可原地更新歌词。
4. 将最终对齐的 `.lrc` 与 `lilt_receipt.json` 拉回本地保存，随后清理 `nas:/tmp/lilt-stage-<slug>/`，并对 `http://127.0.0.1:18089/lilt/api/library` 回读确认专辑、曲目、MV 与歌单均处于激活状态。

## 交付与校验清单

交付前确认并如实汇报以下事实：
- 本地成品路径（可点击链接）：优化 FLAC 列表、最终 LUFS/True Peak、4K MV 列表、中英双语 `.lrc` 与回执文件；
- `nas` Lilt 入库清单：专辑 ID、曲目 ID（含 `lyricsType: lrc` 与 SOFA 偏差统计）、MV ID 及 `Harry Mack` 歌单 ID 与曲目总数；
- 明确说明未覆盖的边界（例如：SOFA 仅基于声学模型对齐，极快连词处可在 Lilt 歌词工作台微调；原始本地源视频与中间产物未擅自删除）。

维护本 Skill 脚本后，在本目录运行 `python3 -m unittest discover -s scripts -p 'test_*.py'`（Windows 用 `uv run --no-project python`）执行定向单测。
