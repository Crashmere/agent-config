---
name: eden-operations
description: "维护本机 Eden Switch 模拟器：管理安装路径、固件与密钥版本、游戏存档与 Mod 迁移、键鼠映射、图形设置及日志崩溃排查。"
---

# Eden 模拟器维护

用于在本机 Windows 上维护 Eden Switch 模拟器（尤其是《塞尔达传说：王国之泪》环境），沉淀关键路径、已验证参数、键鼠方案与排查纪律，便于新会话直接接手。

## 本机环境基线

- **主机硬件**：Windows、`AMD Ryzen 9 9950X3D`（16C/32T）、`NVIDIA GeForce RTX 5080`
- **Eden 安装（WinGet）**：包 ID `Utopia.Eden.MinGW-PGO`（基线版本 `0.2.1`）
  - 安装目录：`C:\Users\Administrator\AppData\Local\Microsoft\WinGet\Packages\Utopia.Eden.MinGW-PGO_Microsoft.Winget.Source_8wekyb3d8bbwe`
  - 主程序：`eden.exe`（另有 `eden-cli.exe`）
  - 稳定性回退：若 `MinGW-PGO` 在管线编译等场景持续崩溃，优先改用 `MSVC` 构建对照。
- **用户数据目录**：`C:\Users\Administrator\AppData\Roaming\eden`（`%APPDATA%\eden`）
  - 全局配置：`config\qt-config.ini`（备份：`config\qt-config.ini.bak`）
  - 《王国之泪》独立配置：`config\custom\0100F2C0115B6000.ini`（全部 `use_global=true` 跟随全局）
  - 密钥：`keys\prod.keys`、`keys\title.keys`（已匹配 `23.5.0`）
  - 固件：`nand\system\Contents\registered\`（已安装 Firmware `23.5.0`，238 个 `.nca`）
  - 存档：`nand\user\save\0000000000000000\DF8E06A9A13F1AF842536B3303B67C93\0100F2C0115B6000\`
  - 账户匹配文件：`nand\system\save\8000000000000010\su\avators\profiles.dat`
  - Mod 目录：`load\0100F2C0115B6000\`
  - 日志：`log\eden_log.txt`、`log\eden_log.txt.old.txt`
  - 着色器缓存：`shader\`（不从旧 Yuzu 迁移，现场编译）
- **旧 Yuzu 与游戏资产目录**（保留作为原始备份与游戏本体位置）：
  - 旧模拟器：`C:\Users\Administrator\App\Yuzu\yuzu-windows-msvc-early-access\`（EA 4176，因 `Controller Applet` 内核事件泄漏崩溃已迁出）
  - 《王国之泪》游戏本体（合并 v1.2.1 的 `.xci`）：`C:\Users\Administrator\App\Yuzu\yuzu-windows-msvc-early-access\games\TheLegendOfZelda TearsOfTheKingdom\`（Eden 通过 `Paths\gamedirs` 直接引用）
  - 其他游戏目录：`E:\Yuzu\` 下的 `UNICORN OVERLORD` 目录（原目录名含 `[圣兽之王]` 与 `(1)` 后缀）
  - 归档资源：`C:\Users\Administrator\App\Yuzu\` 下的 `Firmware 17.0.0.zip`（旧 Yuzu 备用）、`Firmware.23.5.0.zip`、`ProdKeys.NET-v23.5.0.zip`、`王泪\`（amiibo/Mod整合/存档编辑器/蓝图）

> 维护时如发现路径、版本或已启用 Mod 有变化，以现场检查结果为准，并按需同步更新本基线。

## 配置修改铁律

1. **先确认进程已退出**：修改 `qt-config.ini` 或 `custom\*.ini` 前必须检查 `eden.exe` 是否在运行；Eden 运行时不会热加载，正常退出时会用内存配置覆盖文件。
2. **先备份再写入**：保留 `qt-config.ini.bak`，写回时保持原行尾与 UTF-8 无 BOM 编码。
3. **不要盲套旧 Yuzu 枚举值**：Eden `0.2.1` 部分整数枚举与 Yuzu 不同。实测差异：
   - `resolution_setup=3` 在 Eden 为 `Res1X`（不是旧 Yuzu 的 `2X`）
   - `scaling_filter=5` 在 Eden 为 `ScaleForce`（不是 FSR）
   - `gpu_accuracy=1` 在 Eden 为 `Medium`
   直接改数值前，优先在 Eden UI 里调整，或改完后用 `eden_log.txt` 中 `Renderer.*` 的打印值核验。
4. **图形设置以 `use_global=true` 为主**：排查“全局没生效”时，检查 `config\custom\<TitleID>.ini` 中是否有 `use_global=false` 或残留覆盖行。

## 键鼠映射基准（《王国之泪》`0100F2C0115B6000`）

| 手柄按键 | 功能 | 键位 / 备注 |
| :--- | :--- | :--- |
| 左摇杆 | 移动 | `W / A / S / D` |
| 左摇杆 `modifier` | 慢走（`modifier_scale:0.500000`） | `Left Alt`（`code:16777251`） |
| 右摇杆 | 视角 / 瞄准 | 鼠标移动（`Ctrl + F9` 开关 Mouse Panning） |
| `Y` | 攻击 | 鼠标左键（`engine:mouse,port:0,pad:0,button:0,toggle:0`） |
| `ZR` | 拉弓 / 发射 | 鼠标右键（`engine:mouse,port:0,pad:0,button:2,toggle:0`） |
| `ZL` | 举盾 / 锁定 | `Enter`（`code:16777220`，鼠标侧键映射；避开 `Ctrl+S` 状态栏快捷键冲突） |
| `X` | 跳跃 / 滑翔伞 | `Space`（`code:32`） |
| `B` | 冲刺 / 取消 | `Left Shift`（`code:16777248`） |
| `A` | 交互 / 拾取 / 确认 | `E`（`code:69`） |
| `L` | 能力轮盘 | `Tab`（`code:16777217`；留意勿与 `Alt` 同按触发窗口切换） |
| `R` | 投掷 / 究极手旋转 | `R`（`code:82`） |
| `L3` | 蹲下 / 潜行 | `C`（`code:67`） |
| `R3` | 望远镜 | `V`（`code:86`） |
| `+` | 菜单 / 背包 | `I`（`code:73`；避开 `Esc` 退出全屏快捷键） |
| `-` | 地图 | `M`（`code:77`） |
| `D-Pad` | 十字键 / 旋转方向 | `↑ ↓ ← →` |

> `engine:mouse` 按钮编号：`0`=左键、`1`=中键、`2`=右键、`3`=后退侧键、`4`=前进侧键。原键鼠方案已另存为 `config\input\KeyboardMouse.ini`，可在 Eden 控制设置顶部的 Profile 下拉框中随时切回。

## 手柄映射基准（DualSense Edge，USB 有线）

- **设备与 GUID**：`DualSense Edge Wireless Controller`（`VID_054C:PID_0DF2`），Eden `0.2.1` 内置 `SDL-2.33.0`（含 `SDL_JOYSTICK_HIDAPI_PS5`），实测 USB GUID 为 `030000004c050000f20d000000016800`（前段 CRC 为 `0000`、版本号 `0001`、驱动签名 `68`）。
- **改键经验**：不要盲算 SDL CRC GUID 写入 `qt-config.ini`；只要 `guid` 与 SDL 实际读到的不一致，Eden 会静默忽略全部按键且不报错。首次接入新手柄时，优先在 Eden UI 的“输入设备”下拉框选中一次并绑定保存，让 Eden 写入真实 GUID。
- **备份**：切换前配置已备份至 `config\qt-config.ini.before-dse.bak`。

| Switch 按键 | DualSense Edge | 已验证 SDL 绑定（`engine:sdl,port:0,guid:030000004c050000f20d000000016800,...`） |
| :--- | :--- | :--- |
| `A`（右） / `B`（下） | `○` / `×` | `button:1` / `button:0` |
| `X`（上） / `Y`（左） | `△` / `□` | `button:3` / `button:2` |
| `L` / `R` | `L1` / `R1` | `button:9` / `button:10` |
| `ZL` / `ZR` | `L2` / `R2` | `axis:4,threshold:0.5,invert:+` / `axis:5,threshold:0.5,invert:+` |
| `L3` / `R3` | 按下左/右摇杆 | `button:7` / `button:8` |
| `+` / `-` | `Options` / `Create` | `button:6` / `button:4` |
| `Home` / `截图` | `PS 键` / `Mute`（或触控板） | `button:5` / `button:16` |
| 十字键 `↑ / ↓ / ← / →` | 方向键 | `button:11` / `button:12` / `button:13` / `button:14` |
| 左摇杆 | 左摇杆 | `axis_x:0,axis_y:1,offset_x:-0.000000,offset_y:0.000000,invert_x:+,invert_y:+,range:0.950000` |
| 右摇杆 | 右摇杆 | `axis_x:2,axis_y:3,offset_x:-0.000000,offset_y:0.000000,invert_x:+,invert_y:+,range:0.950000` |
| 体感（陀螺仪） | 手柄内置陀螺仪 | `engine:sdl,motion:0,port:0,guid:030000004c050000f20d000000016800` |

> 上述面键按 Switch 原生平面位置映射；若后续改用蓝牙连接，SDL GUID 会变为 `0500...`，需在“输入设备”下拉框重选一次。

## 常见维护与排查流程

### 1. 崩溃与黑屏排查
1. 读取 `%APPDATA%\eden\log\eden_log.txt` 尾部及 `<Critical>` / `<Error>` / `Assertion` 行；若日志被截断，同时查 Windows Application Event Log 中 `eden.exe` 的异常代码（如 `0xc0000005`）和偏移。
2. 核对日志开头的 `Installed firmware`、`Renderer.*` 实际生效参数及已加载补丁/Mod。
3. **已知稳定性结论**：在 `Eden 0.2.1 MinGW-PGO` 下同时开启 `use_asynchronous_shaders=true` 与 `async_presentation=true`，加载《王国之泪》存档时曾在 `CreateGraphicsPipeline` 触发 `0xc0000005`；**保持这两项为 `false`** 后稳定运行。
4. 推荐保持：`backend=1`（Vulkan）、`use_disk_shader_cache=true`、`use_asynchronous_gpu_emulation=true`、`accelerate_astc=1`、`astc_recompression=0`、`nvdec_emulation=2`、`max_anisotropy=5`（16x）、`anti_aliasing=2`（SMAA）。

### 2. 存档、Mod 与固件迁移/备份
- **存档迁移**：同时拷贝 `nand\user\save\0000000000000000\<profile_uuid>\<title_id>` 与 `nand\system\save\8000000000000010\su\avators\profiles.dat`，确保账户 UUID 一致。
- **Mod 迁移**：拷贝 `load\<title_id>\`；涉及 `60帧` 等补丁时，先排查 Mod 冲突再怀疑模拟器本体。
- **着色器缓存**：升级版本或跨模拟器迁移时不复制旧缓存，避免渲染异常或崩溃。
- **固件与密钥**：必须使用版本匹配的 `prod.keys` / `title.keys` 与固件包；仅操作用户本地已提供的文件，不主动搜集或分发第三方受版权保护的固件/密钥下载链接。

### 3. 升级与变更
- 通过 WinGet 升级 Eden 时，用户数据仍在 `%APPDATA%\eden`，不会被安装目录覆盖；**不要**在 WinGet `Packages` 目录下创建便携 `user` 文件夹。
- 迁移或修改旧 Yuzu 目录前保留原样，不擅自删除备份文件。
