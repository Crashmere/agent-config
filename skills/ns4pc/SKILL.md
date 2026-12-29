---
name: ns4pc
description: "维护本机 PC 游玩 Switch 游戏环境（Eden 模拟器、totk-pc-recomp 等 PC 重编译版与 TOTKNavi 等工具）：管理固件密钥、打包拆分、存档 Mod 合并、键鼠手柄与排障。"
---

# PC Switch 游戏环境维护（ns4pc）

用于在本机 Windows 上维护 PC 游玩 Switch 游戏的完整环境——涵盖 **Eden 模拟器**、**原生 PC 静态重编译版（`*-pc-recomp`）** 以及 **周边辅助工具（如 `TOTKNavi`）**。

## 参考文档与脚本导航

按当前任务按需读取，避免无差别加载全部细节：
- **本机环境基线、游戏清单与键鼠/手柄映射**：需要查询目录路径、已装 `.xci` 游戏列表、Qt 键鼠码表或 DualSense Edge SDL GUID 绑定时，阅读 [references/local-baseline.md](references/local-baseline.md)。
- **《王国之泪》原生 PC 重编译版 & `TOTKNavi` 联动**：涉及 `totk-pc-recomp` 从零复现安装、绿色便携基线、内置多存档槽、4K 贴图包、金手指规则、崩溃排障及 `TOTKNavi` 配置时，阅读 [references/totk-pc-recomp.md](references/totk-pc-recomp.md)。
- **通用 Mod 维护、高速下载、3-way SARC 合并与 Eden 游戏优化基线**：涉及 Mod 下载与 `aria2c` 加速、`exefs/subsdk*` 重编号、`romfs` 冲突审计、SARC 合并、`NX Optimizer` 或 Eden 版《王国之泪》/《异度神剑3》基线时，阅读 [references/mod-optimization.md](references/mod-optimization.md)。
- **游戏打包、去重、反向拆分与 NAND 回包**：涉及 `.nsz` 解压、`nscb_rust.exe` 合并 `.xci` / 反向拆 `.nsp` 或从 NAND 提取回包时，阅读 [references/rom-packaging.md](references/rom-packaging.md)。
- **内置辅助脚本（`scripts/`）**：
  - [scripts/inspect_xci_duplicates.py](scripts/inspect_xci_duplicates.py)：对比 `.xci` 的 `HFS0 secure` 分区与外部 `.nsp`，排查重复旧 DLC/更新。
  - [scripts/build_tik_from_titlekeys.py](scripts/build_tik_from_titlekeys.py)：还原通用 `.tik`（依赖 `pycryptodome`，须用 `uv run --no-project --with pycryptodome python` 运行）。
  - [scripts/merge_totk_sarc.py](scripts/merge_totk_sarc.py)：基于原版 `v1.2.1` `romfs.bin` 与 `ZsDic.pack.zs` 对冲突 `.pack.zs` 执行无损 3-way SARC 审计、合并与 Zstd 回读校验（Python 3.14 标准库 `compression.zstd`）。

## 配置修改铁律

1. **先确认进程已完全退出**：修改 `qt-config.ini`、`custom\*.ini`、`totk.ini` 或 `save_dirs.json` 前，必须用 `Get-Process` 检查 `eden` / `totk` / `totknavi` 无残留后台进程（Eden 运行时不热加载，退出时会覆写文件）。
2. **先备份再写入**：保留 `.bak` 备份，写回时保持原行尾与 UTF-8 无 BOM 编码（`totk-pc-recomp` 金手指 `.txt` 同样严禁带 BOM）。
3. **不要盲套旧 Yuzu 枚举值**：Eden `0.2.1` 实测枚举与旧 Yuzu 不同——`resolution_setup=2` 为 `0.75X`、**`3` 才是 `Res1X`**；`scaling_filter=5` 为 `ScaleForce`；`gpu_accuracy=1` 为 `Medium`。改完须用 `eden_log.txt` 中 `Renderer.*` 实测值复核。
4. **图形设置以 `use_global=true` 为主**：排查“全局没生效”时，检查 `%APPDATA%\eden\config\custom\<TitleID>.ini` 是否存在 `use_global=false` 或残留覆盖项。

## 高频排查与维护入口

### 1. Eden 崩溃、黑屏与帧率排查
1. **先查残留/多开进程**：运行 `Get-Process eden*` 确认仅存在 1 个实例（后台卡死多开是帧率骤降与配置不生效的首要原因）。
2. 读取 `%APPDATA%\eden\log\eden_log.txt` 尾部及 `<Critical>` / `<Error>` / `Assertion` 行；日志截断时同时查 Windows Application Event Log 异常代码（如 `0xc0000005`），并核对日志开头的 `Installed firmware`、`Renderer.*` 与已加载 Mod。
3. **已知稳定性结论**：`Eden 0.2.1 MinGW-PGO` 下同时开启 `use_asynchronous_shaders=true` 与 `async_presentation=true` 曾触发 `CreateGraphicsPipeline` `0xc0000005`，**保持这两项为 `false`**；持续崩溃时可改用 `MSVC` 构建对照。
4. **推荐全局图形参数与预期**：保持 Vulkan（`backend=1`）、磁盘着色器缓存、`use_asynchronous_gpu_emulation=true`、`accelerate_astc=1`、`astc_recompression=0`、`nvdec_emulation=2`、`max_anisotropy=5`（16x）、`anti_aliasing=2`（SMAA，原生 4K 或自带 TAA 可按游戏关）；`VSync` 追求顺滑可按游戏从 `Fifo` 切 `Mailbox`。模拟《王国之泪》受单核翻译限制上限约 `60–80 FPS`，需要高帧率/DLSS/4K 贴图优先走 `totk-pc-recomp`。

### 2. 存档、Mod、固件与升级纪律
- **Eden 存档迁移**：同时拷贝 `nand\user\save\0000000000000000\<profile_uuid>\<title_id>` 与 `nand\system\save\8000000000000010\su\avators\profiles.dat`，保持账户 UUID 一致；Recomp 多槽位迁移需删同级 `save-tx\work`（见 [references/totk-pc-recomp.md](references/totk-pc-recomp.md)）。
- **着色器缓存**：升级模拟器或跨模拟器迁移时不复制旧 `shader\` 缓存。
- **固件与密钥**：仅操作用户本地已提供的匹配版本文件，不主动搜集或分发第三方受版权保护的固件/密钥下载链接。
- **WinGet 升级 Eden**：用户数据位于 `%APPDATA%\eden`，不会被安装目录覆盖；**不要**在 WinGet `Packages` 目录下创建便携 `user` 文件夹，且不擅自删除历史备份文件。
