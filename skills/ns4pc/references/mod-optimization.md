# Mod 优化、高速下载与冲突合并参考

记录在本机 Windows（`Ryzen 9 9950X3D` + `RTX 5080` + `DualSense Edge`）上为 Eden 模拟器与原生 PC 重编译版执行 Mod 下载、版本核对、冲突审计、无损 3-way SARC 合并的标准流程，以及 Eden 侧各游戏的已验证基线。

> 《王国之泪》原生 PC 重编译版（`totk-pc-recomp`）的专属 Mod 清单、金手指规则与 `TOTKNavi` 配置见 [totk-pc-recomp.md](totk-pc-recomp.md)。

## 通用 Mod 维护与冲突排查流程

1. **前置检查与备份**：
   - 改动 `load\<TitleID>\`、`totk-pc-recomp\game\mods\` 或 `*.ini` 前确认 `eden.exe` / `totk.exe` 已全部退出（防止后台残留多开进程）。
   - 完整备份当前 Mod 目录（如放到 `Documents\Switch\<游戏>\<备份目录>`），确保可随时回滚。
2. **以日志核对真实版本与 Build ID**：
   - Eden：从 `%APPDATA%\eden\log\eden_log.txt` 读取 `Booting game: ... | <版本>` 与 `HasNSOPatch: ... build_id=<nsobid>, name=main`。
   - `.pchtxt` 与 `exefs` 补丁**必须严格匹配 `nsobid`**；不要仅凭 `.xci` 文件名或外部网帖猜测版本。
3. **下载、加速与解压纪律**：
   - **常规中小文件**：Windows PowerShell 5.1 下 `Invoke-WebRequest` 下载几十 MB 的 GameBanana/GitHub 文件易卡死在 0 字节；优先使用 `curl.exe -fL --retry 3 --connect-timeout 15 -sS -o <out> <url>`。
   - **大体积贴图包 / Mod 高速下载（Nexus Mods + `aria2c`）**：
     - Nexus Premium 会员可在 `Site preferences → Premium membership → Preferred download location` 切至 **`Cloudflare CDN`**、**`Singapore`** 或 **`Los Angeles`**；开通会员后点 `Manual download` 会跳过选择页直接走会员高速直链（不再显示 `Fast download` 按钮）。
     - 浏览器单线程跑不满跨洋带宽时，由用户把直链写入本地临时 `.txt`（**隐私红线**：不让用户把带签名的会员直链发在聊天或留存在文档中，下载完毕即删），用本机 `aria2c` 16 线程下载：
       ```powershell
       aria2c.exe -d "$env:USERPROFILE\Downloads" -x 16 -s 16 -k 4M --file-allocation=none -c --summary-interval=5 --console-log-level=warn --show-console-readout=false --user-agent="Mozilla/5.0" "$url"
       ```
     - 若进度卡在 99% 尾部慢连接，中断后改小分片并启用最低速重连秒收尾：
       ```powershell
       aria2c.exe -d "$env:USERPROFILE\Downloads" -x 16 -s 16 -k 1M --file-allocation=none -c --lowest-speed-limit=100K --timeout=15 --summary-interval=5 --console-log-level=warn --show-console-readout=false --user-agent="Mozilla/5.0" "$url"
       ```
   - **解包**：`.7z` / `.rar` 归档直接用本机 Scoop 安装的 `7z.exe` 解包。
   - **GameBanana API v11**：
     - 搜索：`https://gamebanana.com/apiv11/Util/Search/Results?_sSearchString=<kw>&_idGameRow=<gameId>&_nPerpage=5`（《王国之泪》`gameId=7617`）
     - 文件列表：`https://gamebanana.com/apiv11/Mod/<modId>/ProfilePage`
   - 临时下载与解包目录统一放在会话 `scratch\`，安装核验后立即清理。
4. **老版本 `romfs` Mod 适配清洗**：
   - 将早期版本（`1.0.0–1.2.0`）Mod 装入 `v1.2.1` 前，主动剔除自带的过时 `romfs\System\Resource\ResourceSizeTable.Product.110..120.rsizetable.zs` 及空作者标记文件，避免覆盖 `1.2.1` 资源表。
   - 贴图包/资源包放入 Recomp 时，确保根目录下的 `RomFS` 统一规范为全小写 **`romfs`**。
5. **全量文件冲突审计**：
   - 递归扫描 Mod 根目录下每个 Mod 的 `romfs\`、`exefs\`、`cheats\` 相对路径（忽略大小写）。
   - `cheats\<BID>.txt` 在多个目录并存属正常现象；**`exefs\` 与 `romfs\` 同路径冲突必须消解**。
6. **`exefs` 代码模块冲突消解**：
   - 多个 `exlaunch` / 代码 Mod 同占 `subsdk9` 等槽位时，先用脚本检查待移动的 NSO 文件是否硬编码引用自身/目标槽位名（例如检查 `b"subsdk8"`、`b"subsdk9"`）。确认无硬编码后，可重命名至空闲槽位（如 `subsdk9` → `subsdk7`），保持其他依赖模块名不变。
   - 多份 `exefs\main.npdm` 并存时，先做 SHA-256 与逐字节 diff，仅保留一份权威版本（另一份移出备份）。
7. **无损 3-way SARC 合并（`.pack.zs` 同文件冲突）**：
   - 本机 `C:\Users\Administrator\Documents\Switch\totk-pc-recomp\game\romfs\` 现成保存了完整解包的原版 `v1.2.1` `romfs.bin` + `index.json`（含 `Pack/ZsDic.pack.zs` 字典）。
   - 面对两个 Mod 同时修改同一个 `.pack.zs`（例如 `SageWheel 1.3.3` 与 `Better Sages Mod` 同时改动 12 个 `Pack/Actor/*Sage*.pack.zs`），无需手搭外部 GUI 合并器，直接用本机 `uv` Python 3.14（内置 `compression.zstd`）运行 [merge_totk_sarc.py](../scripts/merge_totk_sarc.py)：
     ```powershell
     # 1. 先做只读 3-way 冲突审计
     uv run --no-project --python 3.14 python scripts/merge_totk_sarc.py --base-mod "<ModA目录>" --overlay-mod "<ModB目录>" --dry-run

     # 2. 确认零内部键冲突后执行无损合并与 Zstd 回读校验
     uv run --no-project --python 3.14 python scripts/merge_totk_sarc.py --base-mod "<ModA目录>" --overlay-mod "<ModB目录>" --output "<合并输出目录>"
     ```
   - 脚本会自动提取原版 `pack.zsdic` 字典，对每个冲突包计算原版 vs Mod A vs Mod B 的子文件 diff，默认遇到同一内部文件重叠时直接报错中止（也可用 `--prefer base|overlay` 显式裁决；若基础 Mod 含版本变体目录如 `SageWheel_v110`，可追加 `--variant-subdir SageWheel_v110`），并逐包做 Zstd 解压回读校验确保 100% 无损。
8. **避免双重分辨率缩放（Eden）**：
   - 若 Mod（如 `NX Optimizer` / 固定分辨率补丁）接管原生渲染分辨率，需在 Eden 中仅对该游戏设置 `use_global=false` 并把分辨率缩放设为 **`1X`**；全局 `qt-config.ini` 可继续保持 `Res3X`。修改后首次启动通过 `eden_log.txt` 复核 `Renderer.resolution_setup` 实际打印值。

## Eden 版《塞尔达传说：王国之泪》（`0100F2C0115B6000` / `v1.2.1`）基线

### 关键路径与备份
- **Mod 目录**：`%APPDATA%\eden\load\0100F2C0115B6000\`
- **历史 Mod 快照**：`C:\Users\Administrator\Documents\Switch\王泪\totk-mods-backup-20261227\`（含旧版 `60帧` 与独立版 `SageWheel 1.3.3.standalone\`）
- **UltraCam 配置文件**：`%APPDATA%\eden\sdmc\UltraCam\TOTK\Config\maxlastbreath.ini`
- **存档现状与备份**：Eden 当前已切至原压缩包 `0100F2C0115B6000.zip` 中的两贤者存档；切换前的原主存档备份位于 `C:\Users\Administrator\Documents\Switch\saves-backup\0100F2C0115B6000-before-switch-20261227\`。

### 实机验证可用基线（已进游戏确认稳定）

- **当前保留且验证稳定（11 个目录）**：
  - `!!!!TOTK Optimizer`（`main.npdm` + `subsdk3`，`UltraCam 3.0.0`：`3840x2160`、`MaxFPS=120`、`DynamicFPS=On`、`ShadowResolution=4096`、`RenderDistance=25000`、`FXAA=Off`、`FSR=Off`）
  - `SageWheel 1.3.3`（`exefs\subsdk4`，贤者轮盘，`L + 十字键下` 呼出）
  - `Serfrosts Defogger`（原生去雾）
  - 原有保留：`#0110` / `#12` / `#23` / `#32` / `#41` / `#67` 作弊码、`mod兼容补丁`、`英雄装备无限耐久`
- **已排查淘汰项（已清理，勿盲目重装）**：
  - `DualSense UI Black` `v1.5.1`：在 Eden `v1.2.1` 下触发标题画面空指针崩溃（`EX-King.nss + 0x00E98C14`），疑似布局/中文字体替换不兼容。
  - `Master Cycle Zero`：即使补齐完整 `Tag.Product.121.rstbl.byml.zs`，与 `!!!!TOTK Optimizer`（`UltraCam 3.0.0`）同启时仍在读档进世界阶段触发空结构体写入与大量 `Unmapped Read` 无限转圈，确认底层不兼容。
  - `Optimized Arrow Sorting (QOL+Arrowhead)`：实机可用，但用户反馈体感提升有限已移除。
  - `No Intro`、`Skip Any Cutscene`、`No Tutorial Pop-Ups`：含早期版本事件文件，未留用。
  - 旧版 `60帧`：已由 `!!!!TOTK Optimizer` 取代并备份在 `totk-mods-backup-20261227\`。

### `NX Optimizer` 踩坑与 Eden 性能结论
- 若日后重新下载运行 `NX Optimizer`（`MaxLastBreath/NX-Optimizer`），输出目录指向 `%APPDATA%\eden\load\0100F2C0115B6000`。
- `config\custom\0100F2C0115B6000.ini` 预期独立覆盖项（全局 `qt-config.ini` 保持 `resolution_setup=7`=`Res3X`）：
  - `memory_layout_mode=1`（`6GB`）、`vram_usage_mode=1`（`Aggressive`）、`use_docked_mode=1`（`Docked`）。
  - **`resolution_setup` 枚举错位踩坑（必查）**：`NX Optimizer 3.2.0` 会按**旧 Yuzu 枚举值**把“1X”写成 `resolution_setup=2`，但在 **Eden `0.2.1` 中 `2`=`0.75X`、`3` 才是 `1X`（`Res1X`）**，会导致原生 `3840x2160` 被缩水为 `2880x1620`。每次运行 `NX Optimizer` Apply/Save 后务必复查并改回 **`resolution_setup=3`**。
- **帧率预期与排查**：
  - `9950X3D + RTX 5080` 在 Eden 模拟环境下受单核翻译限制，复杂场景约 `60–80 FPS`（村落偶尔 `50–60`）为正常上限；降低 `RenderDistance` / `ShadowResolution` 收益有限。
  - 如遇帧率异常骤降，**优先排查后台是否存在多开/卡死残留的第二个 `eden.exe`**，其次考虑将 `VSync` 从 `Fifo` 切为 `Mailbox`。

## 《异度神剑3》（`010074F013262000` / `v3.0.0`）状态

- **实测版本与 Build ID**：`3.0.0`（2026-12-03 发布的 Switch 2 兼容基础更新），`main` 的 `nsobid` 为 `53C172986A67666338092FDE550DC058633EF211`（短 ID `53C172986A676663`）。
- **已清理**：原目录中不需要的 `异度之刃3中文国语全剧情配音MOD-1.0版.zip`（约 3.8 GB）已按用户要求删除。
- **补丁生态现状（截至 2026-12-27）**：
  - `ChanseyIsTheBest/NX-60FPS-RES-GFX-Cheats`、`Fl4sh9174/Switch-Emulator-Ultrawide-FPS-Mods`、`ADEMOLA200/Switch-Emulator-Mod-Database` 均只更新至 `v2.2.0`（`82D187FE9EF9BE92`），**切勿强行装入 `v3.0.0`**。
  - `masagrator/FPSLocker-Warehouse` 已收录 `53C172986A676663.yaml`，但为实机 `SaltySD / FPSLocker` 格式，Eden 不能直接作为 `.pchtxt` 加载。
  - 后续若需为 `v3.0.0` 优化清晰度，可先在 Eden 内尝试单独关闭 `SMAA` + 切 `FSR` 滤镜，或待社区发布 `53C172986A676663` 对应的 `Emu Scaler` / `60fps` `.pchtxt` 后再安装。
