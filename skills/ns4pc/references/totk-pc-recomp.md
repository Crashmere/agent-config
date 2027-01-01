# 《王国之泪》原生 PC 重编译版（totk-pc-recomp）与 TOTKNavi 运维参考

记录本机 Windows（`Ryzen 9 9950X3D` + `RTX 5080` + `DualSense Edge`）上 `valentderah/totk-pc-recomp` 的从零部署复现、绿色便携基线、内置多存档槽、Mod/贴图/金手指维护、崩溃排障以及与 `TOTKNavi` 的联动配置。

## 定位与适用场景

- **定位**：将 Switch 版《塞尔达传说：王国之泪》静态重编译为原生 Windows x86-64 + Vulkan 程序（`totk.exe`），彻底摆脱模拟器单核指令翻译瓶颈。
- **核心优势**：突破 60 FPS 上限、原生支持 NVIDIA DLSS/DLAA 与 AMD FSR、HDR10、超宽屏、内置简体中文 UI、游戏内 **`F1`** 实时设置菜单与 **`F10`** 性能监控，并原生兼容常见 `romfs` / `exefs` Mod 与 4K 高清贴图包。
- **与 Eden 的关系**：本机保留 Eden 作为其他 Switch 游戏及兜底环境；《王国之泪》主力游玩走 `totk-pc-recomp`，原 `.xci` 与 Eden 存档备份保留不动。

## 本机便携基线（绿色自包含）

- **安装目录**：`C:\Users\Administrator\Documents\Switch\totk-pc-recomp\game\`
  - **完全绿色便携**：无硬编码外部路径，不依赖 Eden、原 `.xci`、`split-nsp\` 或外部固件目录；整个 `game\` 目录可直接移动、改名或打包备份。
  - **关键目录结构**：
    - `totk.exe` / `totk-config.exe` / `totk_xlate.exe`：重编译主程序、独立启动前配置器（等同 `totk --config`）与着色器翻译器
    - `build-kit\` / `build-cache\`：内置 LLVM/Ninja/Python 重编译工具链与构建缓存（后续增删代码 Mod 会自动增量重编译）
    - `romfs\`（`romfs.bin` + `index.json`）& `exefs\` & `shared-fonts\`：已解包的原版 `v1.2.1` 资源（同时可作为 [merge_totk_sarc.py](../scripts/merge_totk_sarc.py) 的原版基准与 `ZsDic.pack.zs` 来源）
    - `totk.ini` / `totk-install.json`：运行配置与安装元数据
    - `profile\`：默认玩家 1 存档与 `account.uid`、`player-2\`（内置玩家 2 槽位）
    - `mods\`：Mod 根目录
    - `logs\`：`totk.log` 及轮转日志 `totk.*.log`
- **当前已安装版本**（来自 `totk-install.json`）：
  - `totk-pc-recomp`：`0.6.0+934ff4c1`（`cpu: v3`；已内置独立配置器 `totk-config.exe`、DLSS + FSR 3 帧生成、DLSS 4.5 M/L 模型、成就系统与崩溃诊断打包）
  - 游戏版本：`v1.2.1`（`lang: zh-Hans`）
  - 缩放运行库：DLSS `310.9.1`（`nvngx_dlss.dll`）、FSR `2.4.0`
- **当前 `totk.ini` 关键生效参数**：
  - 显示与画质：`window_size = 3840x2160`、`output_res = 3840x2160`、`fullscreen = 1`、`render_scale = 100`、`dynamic_res = 0`、`fps_limit = display`、`aniso = 16`、`shadow_res = 2048`、`shadow_scale = 4`、`shadow_range = 300`、`grass_range = 400`、`draw_distance = extended`、`lod_steady = 1`、`pcss = 50`、`reflex = on`、`fov = 100`
  - 输入与提示：`rumble_triggers = 1`、`pad_layout = nintendo`、`prompts = live`（键鼠/手柄热切换并实时跟随 F1 改键；外部 `Dualsense Controller UI` 已在 `mods_disabled` 中禁用，切回前备份为 `totk.ini.before-live.bak`）
  - 游戏玩法与作弊：`gameplay_tweaks_enabled = 1`、`cheat_6aba6d66 = 1`（`#67 月跳 左摇杆下压`），以及 `物品不减与拾取倍率` 的 4 项使用不减（`cheat_f596b095` 道具不减、`cheat_d38b8c29` 弓箭不减、`cheat_6d974b97` 食物不减、`cheat_1f69b52a` 左纳乌装置不减；同 Mod 内 2/4/8 倍拾取倍率默认关，可在 `F1 → Cheats` 单选启用）

## 原地增量升级 SOP（已有 `game\` 目录）

对已有 `totk-install.json` 的安装目录升级新版时，**无需重新拆分 `.xci` 或再次提供密钥/固件**（除非新版本要求重新解包游戏资源）：

1. **退出并备份**：确认 `totk.exe`、`totk-config.exe` 与 `totknavi*.exe` 已完全退出，将 `game\profile\`、`game\totk.ini` 与 `game\totk-install.json` 备份到同级 `backup-before-<ver>\`。
2. **下载并解压新安装包**：用 `aria2c` / `curl.exe` 下载 `TotK-Setup-<ver>-windows.zip` 并用 `tar.exe -xf` 解压到临时 `setup-<ver>\`（也可在游戏内 `F1 → 游戏 → 更新` 触发 `--self-update`）。
3. **执行 CLI 原地升级**（跳过已匹配哈希的 `fonts` / `extract` / `dlss` / `fsr`，自动更新 `build-kit\`、将 `mods\` 中的 `exefs` 插件编入新 `totk.exe` 并重准备着色器，完整保留存档与 `totk.ini`）：
   ```powershell
   & "<setup>\python\python.exe" -m installer --dest "C:\Users\Administrator\Documents\Switch\totk-pc-recomp\game" --root "<setup>" --dlss --fsr
   ```
4. **核验与清理**：核对 `totk-install.json` 版本、`build-cache\plugins.status` / `cheats.status`、`profile\` 存档文件数及 `totk.ini` 有效项无损；清理临时 `.zip` 与 `setup-<ver>\` 目录（升级前备份待进游戏实测无误后再决定是否删除）。

## 从零复现安装 SOP

重装或迁移到新机器时，按以下顺序可 100% 复现：

1. **下载安装器**：从 GitHub Releases（`valentderah/totk-pc-recomp`）用 `curl.exe -fL` 下载最新 `TotK-Setup-<ver>-windows.zip` 并解压到临时 `setup\` 目录（预留至少 30–40 GB 磁盘空间）。
2. **拆分合并 `.xci` 为独立 `.nsp`（必做）**：`TotK-Setup.exe` 不接受合并的 `1G+1U` `.xci`，须先按 [rom-packaging.md](rom-packaging.md) 第 5 步用 `nscb_rust.exe --dspl` 拆出独立本体 `[v0].nsp` 与更新 `[v393216].nsp` 到临时 `split-nsp\` 目录（原 `.xci` 不动）。
3. **运行 `TotK-Setup.exe` 填入 4 项输入**：
   - 游戏本体（Base）：`split-nsp\... [0100f2c0115b6000] [v0].nsp`
   - 更新补丁（Update）：`split-nsp\... [0100f2c0115b6800] [v393216].nsp`
   - 密钥：`%APPDATA%\eden\keys\prod.keys`
   - **固件（必须填已解压文件夹，不要填 `.zip`）**：直接复用 Eden 现成目录 `%APPDATA%\eden\nand\system\Contents\registered`（238 个 `.nca`）
   - 输出目录：`C:\Users\Administrator\Documents\Switch\totk-pc-recomp\game`
   - 按检测结果保留勾选 NVIDIA DLSS / FSR，执行编译安装（`9950X3D` 约 12 分钟）。
4. **首次启动建档**：双击 `game\totk.exe` 进入主界面（确认生成 `profile\save\<UID>\` 与 `account.uid`）后退出，再迁入存档与 Mod。
5. **安装后空间清理**：确认能正常启动后，可安全删除临时 `split-nsp\`（~16.7 GB）、`TotK-Setup-*.zip` 与解压的 `setup\` 目录（`game\build-kit\` 已自带完整重编译链）。

## 内置多存档槽与存档迁移纪律

- **使用内置多玩家管理，无需外部 `--profile` 快捷方式**：
  - `totk-pc-recomp >= 0.5.4` 的 **`F1` →「游戏」** 菜单已原生支持多存档/多玩家切换。
  - 在游戏内新建第二个槽位后，会在 `game\profile\player-2\save\<新UID>\` 下生成隔离存档目录；日常永远只需双击 `totk.exe`，在 `F1` 菜单切换玩家即可。
- **本机双槽位映射**：
  - **玩家 1（默认）**：`game\profile\save\feaa8a80674e852554a888fa0ca769bd`（原 Eden 主存档，32 文件）
  - **玩家 2（`F1 → 游戏` 切换）**：`game\profile\player-2\save\24856ae0baaa6f80bc05ec2207bd2349`（两贤者存档，37 文件）
- **存档迁移铁律**：
  1. 确认 `totk.exe` 已完全退出。
  2. 拷贝覆盖目标 `save\<UID>\` 后，**必须删除同级 `save-tx\work` 目录**，防止旧事务缓存回滚覆盖刚迁入的存档。
  3. **PowerShell 复制避坑**：复制目录内容时**切勿**使用 `Copy-Item -LiteralPath "<src>\*"`（`-LiteralPath` 不会展开通配符 `*`，会导致目标目录静默为空）；应使用 `Copy-Item -Path "<src>\*"` 或用 Python `shutil.copytree(..., dirs_exist_ok=True)`，并在拷贝后核对文件数、总字节数与 `slot_*\progress.sav` SHA-256。

## Mod、4K 贴图包与按键提示维护

### 当前已验证稳定的 7 个 Mod（`game\mods\`，全量零冲突）

| Mod 目录名 | 作用与关键说明 |
| :--- | :--- |
| `4kTextures` | `HDPacks.com` `v1.0` 4K 高清贴图包（10,421 文件）；内部资源目录须保持全小写 **`romfs`**。自带 `HeapDef` 会被 Recomp 自动识别并扩容纹理堆（`+3339 MiB`）。RTX 5080 16GB 默认无需开启 `astc_bc = 1`；若长时游玩显存吃紧，可在 `[performance]` 开启 `astc_bc = 1` 将显存占用降至约 1/4。 |
| `Dualsense Controller UI` | PlayStation DualSense 按键图标替换（当前因启用 `prompts = live` 已在 `mods_disabled` 中禁用；若切回纯手柄美化体验，需重新启用并将 `prompts` 改回 `nintendo`）。 |
| `SageWheel + Better Sages (Merged)` | 由 [merge_totk_sarc.py](../scripts/merge_totk_sarc.py) 对 `SageWheel 1.3.3` + `Better Sages Mod` 无损 3-way SARC 合并生成（保留 `exefs\subsdk4` 轮盘触发 + 110 项零冷却/强攻击/长风/阿陨 x3 速度参数；原独立版备份见 [local-baseline.md](local-baseline.md)）。 |
| `Sages Physical Appearance` | 仅提取 `Aggressive Unlimited Sages` 中零冲突的 11 个 `Model\`（实体化外观与武器）+ 2 个 `TexToGo\`（去冷却光环贴图），与贤者轮盘完美并存。 |
| `Serfrosts Defogger` | 原生去雾，提升远景通透度。 |
| `英雄装备无限耐久` | 装备耐久修改。 |
| `#67 月跳 左摇杆下压` | 实时内存数据写入类金手指（`cheat_6aba6d66 = 1`）。 |
| `物品不减与拾取倍率` | 转换自本地 `v1.2.1` 整合包的标准 `040A0000` 代码类金手指（`道具不减`、`弓箭不减`、`食物不减`、`左纳乌装置不减`、`道具入手量2/4/8倍`），已增量编入 `totk.exe`，在 `F1 → Cheats` 独立开关（2/4/8 倍互斥，仅开其一）。 |

### 按键提示（`[input]` `prompts`）规则

- `prompts = live`（当前启用，`v1.2.1` / `v1.4.3` 原生支持）：**键鼠 ↔ DualSense / Xbox / Nintendo 热切换**，且键鼠图标**实时同步 `F1 → 控制` 中的 `bind_*` 改键**（通过 `romfs-patches-live` 的 `U+E900+` 88 个键帽字形 + `prompts_hud` Vulkan 动态纹理替换 + `prompts_diamond` Hook 实现）。**注意**：与覆盖 `Font/*.bfarc.zs` 的外部图标 Mod 互斥（如启用 `Dualsense Controller UI`，`romfs.c` 会因 `overlay_clash` 自动关闭 `live`）；同一动作多键绑定时显示首个键盘键位，`Y` 在战斗 HUD 显示鼠标左键、菜单文本默认显示键盘辅助键（如 `T`）。
- `prompts = pc`：纯键鼠静态图标；若需匹配自定义改键，可用 `build-kit\tools\make_romfs_patches.py --prompts pc --binds totk.ini` 静态烘焙，但不会随 `F1` 实时改键动态变化。
- `prompts = nintendo`：**启用外部 `Dualsense Controller UI` 等 RomFS 图标 Mod 时必须设为 `nintendo`**，避免 Recomp 内置提示补丁与外部 Mod 冲突。
- `prompts = xbox`：若不使用外部图标 Mod 且偏好原生固定 Xbox 图标，显式设为 `xbox`。

### 代码 Mod 增量重编译

- 增删含 `exefs\subsdk*` 的代码 Mod 或代码类金手指后，只要 `mods_rebuild = auto` 且未在 `mods_no_code` 中禁用，下次启动 `totk.exe` 会自动执行短暂增量重编译。
- 涉及大体积 Mod/贴图包下载与 SARC 合并流程，见 [mod-optimization.md](mod-optimization.md)。

## 金手指机制与兼容红线

1. **默认全关与键名规则**：
   - `totk.ini` 的 `[cheats]` 默认不会自动启用 `mods\` 下的作弊码。
   - 键名格式为 `cheat_<FNV-1a-32("<Mod目录名>/<作弊名>")> = 1`（例如 `#67 月跳 左摇杆下压` → `cheat_6aba6d66 = 1`）：
     ```python
     def fnv1a_32(s: str) -> str:
         h = 0x811c9dc5
         for b in s.encode("utf-8"):
             h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
         return f"{h:08x}"
     ```
   - 金手指 `.txt` **严禁携带 UTF-8 BOM**，否则 Recomp 的 C 解析器无法识别首行 `[作弊名]`。
2. **`data` 与 `code` 两类金手指兼容边界**：
   - Recomp 运行原生 x86-64 代码，**不执行 Switch 内存中的 ARM64 指令**，但 `build-kit\tools\cheats.py` 会将合法的 `040A0000` / `080A0000` 代码补丁提升为可运行时切换的 C 补丁并增量编译进 `totk.exe`：
   - **原生可用（`data` 类）**：直接修改实时内存数值/指针链的 VM 作弊码（如 `#67 月跳`、`#121/#126/#127/#129` 改背包数量），无需重编译。
   - **原生可用（`code` 类）**：标准 `040A0000` / `080A0000` 单条或无分支 Code Cave 指令补丁，且**替换指令与原指令的 CPU 标志位影响一致**（例如 `#24 道具不减`、`#25 弓箭不减`、`#27 食物不减`、`#29–#31 道具入手量2/4/8倍`、`#32 左纳乌装置不减`、`#40/#41`）。
   - **中文 `#0110` 整合包转换规则（`v1.2.1` / `9B4E43650501A4D4`）**：本地 `1.2.1版本177项金手指` 中的 `#0110` 系条目使用 `400B0000` + `640F01B0` 寄存器间接写入，直接放进 Recomp 会被误判为 `data` 而静默失效；其中 `#0110` 读取 `main+0x04616BF8` 指针的重定位基址为 **`+0x18040`**。将每条写入偏移量 **加上 `0x18040`** 改写为标准 `040A0000 <偏移+0x18040> <指令>` 后，即可用 `build-kit\tools\cheats.py` 校验并编入 `totk.exe`。
   - **仍不兼容项**：破坏原指令 CPU 标志位的补丁（如 `#37 道具消耗后888`、`#38 道具消耗后999` 将 `subs` 改为 `mov`，报 `the cheat changes the CPU flags differently from the game`），以及 Code Cave 内含条件分支或 PC 相对寻址指令的补丁（如社区常见 `Inf. Materials & Zonai Devices (Set To Minimum Qty.500)`）。

## 已验证踩坑黑名单与日志排障

- **已验证不兼容项**：
  - `Better Merchants Free`（`1.0.0–1.1.2`）：即便按 [mod-optimization.md](mod-optimization.md) 清洗老旧 `ResourceSizeTable` 并剔除监视堡垒地图 `E-4_Static.bcett.byml.zs`，其 `Npc_TripMaster_*.pack.zs` 在 `v1.2.1` + Recomp 下只要加载到特里就会在 `main+0x174b124`（写地址 `0x18`）触发 `0xc0000005` 闪退。
- **历史本地热修已由上游合并（`0.6.0` / `#2198`）**：
  - 此前 `0.5.4+9cca9c9a` 手工修补的 **v1.2.1 骑马直连鼠标垂直视角失效**（`MODE_HORSE` 垂直轴 `ROLE_BASE` 从自动分支 `0x1d409ac` 改挂到手动分支 `0x1d4092c`）已在 `0.6.0+934ff4c1` 正式合入上游 `recomp\patches-v121.txt` 与 `runtime\mouse_direct.c`，升级后无需再手工应用补丁。
- **排障定位入口**：
  - 运行日志：`game\logs\totk.log`（及历史 `totk.*.log`）——重点查 `FATAL: access violation` 对应的 `lifted function ... = main+0x...`、已加载覆盖文件、`cheats:` 统计行（区分 `code` / `data` / `not supported`）。
  - 代码补丁构建状态：`game\build-cache\cheats.status` 与 `game\build-cache\work\patches-cheats.txt`。
  - 老旧 `romfs` Mod 清洗规范（剔除 `110..120` RSTB 与规范小写 `romfs`）见 [mod-optimization.md](mod-optimization.md)。

## 周边工具联动：`TOTKNavi`

- **安装路径**：`C:\Users\Administrator\App\TOTKNavi-v4.1.0\`（桌面快捷方式 `totknavi.exe - 快捷方式.lnk`）
- **相关进程与日志**：前端 `totknavi.exe` + 后台核心 `totknavi-core.exe`（日志：`totknavi-core-out.log`）。
- **核心配置坑（必查）**：
  - 配置文件 `C:\Users\Administrator\App\TOTKNavi-v4.1.0\save_dirs.json`（已留备份 `save_dirs.json.bak`）中，**`"eden": ""` 留空会触发自动扫描**，导致优先抓走旧的 Eden 存档而无视 Recomp 新存档。
- **已验证配置**：
  ```json
  {
    "eden": "__disabled__",
    "ryujinx": "",
    "totkpc": "C:\\Users\\Administrator\\Documents\\Switch\\totk-pc-recomp\\game\\profile\\save\\feaa8a80674e852554a888fa0ca769bd"
  }
  ```
  - 将 `"eden"` 显式设为 `"__disabled__"` 屏蔽自动扫描；
  - 若需切换到 Recomp **玩家 2**，将 `"totkpc"` 改为 `C:\Users\Administrator\Documents\Switch\totk-pc-recomp\game\profile\player-2\save\24856ae0baaa6f80bc05ec2207bd2349`；
  - **生效步骤**：修改 `save_dirs.json` 后必须**完全退出并重启 `totknavi.exe` 与 `totknavi-core.exe`**，先启动 `totk.exe` 进入大世界，再在 `TOTKNavi` 中开始导航或手动刷新存档时间戳。
