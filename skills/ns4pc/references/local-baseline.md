# 本机环境基线与键鼠/手柄映射

记录本机 Windows 的硬件配置、Eden / Recomp / 游戏与备份目录盘点，以及已验证的键鼠与 DualSense Edge 手柄底层映射参数。现场检查若发现路径、版本或游戏列表变化，以现场为准并按需同步本基线。

## 主机与软件目录基线

- **主机硬件**：Windows、`AMD Ryzen 9 9950X3D`（16C/32T）、`NVIDIA GeForce RTX 5080`
- **Eden 模拟器（WinGet）**：包 ID `Utopia.Eden.MinGW-PGO`（基线版本 `0.2.1`）
  - 安装目录：`%LOCALAPPDATA%\Microsoft\WinGet\Packages\Utopia.Eden.MinGW-PGO_Microsoft.Winget.Source_8wekyb3d8bbwe`
  - 主程序：`eden.exe`（另有 `eden-cli.exe`）
  - 稳定性回退：若 `MinGW-PGO` 在管线编译等场景持续崩溃，优先改用 `MSVC` 构建对照。
- **Eden 用户数据目录**：`%APPDATA%\eden`
  - 全局配置：`config\qt-config.ini`（备份：`config\qt-config.ini.bak`）
  - 游戏独立配置：`config\custom\<TitleID>.ini`（默认 `use_global=true` 跟随全局；《王国之泪》因使用 `NX Optimizer` 存在独立覆盖）
  - 密钥：`keys\prod.keys`、`keys\title.keys`（匹配 `23.5.0`）
  - 固件：`nand\system\Contents\registered\`（Firmware `23.5.0`，238 个 `.nca`；同时可作为 Recomp 安装器的已解压固件目录）
  - 存档：`nand\user\save\0000000000000000\DF8E06A9A13F1AF842536B3303B67C93\`（含《王国之泪》`0100F2C0115B6000`、《旷野之息》`01007EF00011E000`、《十三机兵防卫圈》`01008D7016438000`）
  - 账户匹配文件：`nand\system\save\8000000000000010\su\avators\profiles.dat`
  - Mod 目录：`load\<TitleID>\`；日志：`log\eden_log.txt`、`log\eden_log.txt.old.txt`；着色器缓存：`shader\`（跨版本/跨模拟器不复用）
- **原生 PC 重编译版基线**：`%USERPROFILE%\Documents\Switch\totk-pc-recomp\game\`（`0.5.4+9cca9c9a` / `v1.2.1` / `zh-Hans`，绿色便携自包含；详见 [totk-pc-recomp.md](totk-pc-recomp.md)）
- **周边辅助工具**：`TOTKNavi` 位于 `%USERPROFILE%\App\TOTKNavi-v4.1.0\`（桌面快捷方式 `totknavi.exe - 快捷方式.lnk`，`save_dirs.json` 已屏蔽 Eden 自动扫描并指向 Recomp 玩家 1；详见 [totk-pc-recomp.md](totk-pc-recomp.md)）
- **Switch 游戏与归档资产目录**：
  - 游戏本体目录：`%USERPROFILE%\Documents\Switch\games\`（Eden 开启 `deep_scan=true`，10 款游戏均为英文规范目录 + 单个自包含 `.xci`）：
    - `13 Sentinels\`（`.xci`）
    - `Clubhouse Games 51 Worldwide Classics\`（`v2.0.1`，`1G+1U`）
    - `Super Mario Odyssey\`（`1G+1U`）
    - `TheLegendOfZelda BreathOfTheWild\`（`v1.6.0 + 2 DLC`，`1G+1U+2D`）
    - `TheLegendOfZelda TearsOfTheKingdom\`（`v1.2.1`，`1G+1U`）
    - `Unicorn Overlord\`（`v1.05 + 2 DLC`，`1G+1U+2D`）
    - `Xenoblade Chronicles 2\`（`v3.0.0 + 6 DLC`，`1G+1U+6D`）
    - `Xenoblade Chronicles 3\`（`v3.0.0 + 4 DLC`，`1G+1U+4D`）
    - `Xenoblade Chronicles Definitive Edition\`（`v2.0.0`，`1G+1U`）
    - `Xenoblade Chronicles X Definitive Edition\`（`v2.0.0 + 1 DLC`，`1G+1U+1D`）
  - 归档资源：`%USERPROFILE%\Documents\Switch\` 下的 `firmware-keys\`（`Firmware.23.5.0.zip`、`ProdKeys.NET-v23.5.0.zip`）、`王泪\`（amiibo/Mod整合/存档编辑器/蓝图/`totk-mods-backup-20261227\`）、`saves-backup\`（含 `0100F2C0115B6000-before-switch-20261227\`）、`amiibo-backup\`。

## 键鼠映射基准（Eden 《王国之泪》`0100F2C0115B6000`）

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

> `engine:mouse` 按钮编号：`0`=左键、`1`=中键、`2`=右键、`3`=后退侧键、`4`=前进侧键。原键鼠方案另存为 `config\input\KeyboardMouse.ini`，可在 Eden 控制设置顶部的 Profile 下拉框切回。

## 手柄映射基准（DualSense Edge，USB 有线）

- **设备与 GUID**：`DualSense Edge Wireless Controller`（`VID_054C:PID_0DF2`），Eden `0.2.1` 内置 `SDL-2.33.0`（含 `SDL_JOYSTICK_HIDAPI_PS5`），实测 USB GUID 为 `030000004c050000f20d000000016800`（前段 CRC `0000`、版本号 `0001`、驱动签名 `68`）。
- **改键经验**：不要盲算 SDL CRC GUID 写入 `qt-config.ini`；只要 `guid` 与 SDL 实际读到的不一致，Eden 会静默忽略全部按键且不报错。首次接入新手柄或改用蓝牙连接（GUID 会变为 `0500...`）时，优先在 Eden UI 的“输入设备”下拉框选中一次并绑定保存，让 Eden 写入真实 GUID。
- **备份**：切换前配置备份在 `config\qt-config.ini.before-dse.bak`。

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
