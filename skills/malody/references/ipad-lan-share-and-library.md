# Malody V iOS 局域网快传（SMB）与平板曲库维护

以下协议细节已对照 Malody 官方飞书文档（`m.mugzone.net/wiki/2243` → 飞书《局域网快传》）及用户 iPad 实机验证。

## 一、官方协议与连接参数

- **适用平台**：仅 **iOS**（Malody V 5.1.0+ 引入；Steam 与 Android 端无此内置服务）。
- **底层协议**：**SMB**（TCP 445），**不是 HTTP**。
- **共享地址**：
  - Windows：`\\<平板IP>\Malody`（例：`\\192.168.1.4\Malody`）
  - macOS：`smb://<平板IP>/Malody`
- **认证凭据**：
  - 用户名：`Malody`
  - 密码：**留空**（`""`）
- **平板开启路径**：主页顶栏 `导入 (Import)` → `导入谱面 (Import charts)` → `启动 (Start)`，保持界面停留在 **「工作中（Working）」** 且亮屏。
- **导入生效步骤**：将 `.mcz` 或谱面目录复制到 `\Malody\chart\` 后，**必须回到平板点击「结束（Finish）」**，游戏才会自动刷新并写入本地索引库。

## 二、Windows 命令行挂载与常见排障

推荐使用附带脚本 `scripts/sync_ipad.py`，手动操作参考以下命令：

```powershell
# 1. 快速探测 TCP 445（2 秒超时，避免 net use 干等超时）
# 2. 清理残留连接并挂载
net use \\192.168.1.4\Malody /delete /y
net use \\192.168.1.4\Malody "" /user:Malody

# 3. 推送谱面目录（纯 ASCII 目录名与文件名）
Copy-Item -Recurse -Force ".\Jay_Chou_-_Uncle_Joker" "\\192.168.1.4\Malody\chart\Jay_Chou_-_Uncle_Joker"
```

### 高频坑点与排查
1. **`TCP 445: CLOSED` / `System error 67`**：
   - iPad 能 `ping` 通但 445 端口无响应，99% 是因为平板锁屏、切后台或已点过「结束」，iOS 会立即中止应用内 SMB 服务。请让用户唤醒平板并重新停留在「局域网快传 → 工作中」界面。
   - 若确认亮屏工作中仍不通，检查电脑与平板是否在同一局域网子网（避免仅通代理 TUN 接口），以及 iOS「设置 → Malody → 本地网络」权限是否开启。
2. **中文目录/文件名 SMB 乱码**：
   - iOS 内置 SMB 与 Windows 编码交互会导致中文目录名出现 `十锟斤拷` 类乱码。**所有推入 `\Malody\chart\` 的目录名、`.mc`、`.ogg`、`.jpg` 必须使用纯 ASCII**；游戏内中文曲名由 `.mc` 内 UTF-8 `meta.song.title` 控制，完全不受文件名影响。
3. **重命名 `.mc` 覆盖时的重复残留与合集目录红线**：
   - 若修改了单曲目录内的 `.mc` 文件名（例如 `lv25.mc` 改为 `dan3.mc`），推送前需先删除平板同目录下的旧 `.mc`，否则游戏里同一首歌会冒出两张几乎一样的谱面。
   - **多曲合集目录严禁加 `--clean-old-mc`**：若平板采用单目录合集（如 `Jay_Chou_Pack/` 同时存放多首周杰伦歌曲的 `.mc`），覆盖更新其中一首时**只推送目标 `.mc` 且绝不可加 `--clean-old-mc`**，否则会清空同目录下其他歌曲的谱面。

## 三、平板目录结构与高效曲库扫描

挂载 `\Malody\` 后可见典型目录与数据库文件：
- `chart/`：所有已安装谱面所在目录。
  - **注意嵌套结构**：自导入谱常平铺在 `chart/<Folder>/*.mc`，但官方商店与 Dan 段位谱大多存放在 **`chart/_song_<id>/0/*.mc`**（多一层 `0/` 子目录，扫描时切忌只查第一层）。
- `chart.bin`、`song.bin`、`score.bin`、`collection.bin`：Malody 本地索引数据库（**UnQLite 二进制格式**，非 SQLite）。
  - 可将 `.bin` 复制到本地后直接正则提取 `Documents/chart/(...\.mc)` 路径与 `collection.bin` 中的 Dan 集合名称，比通过 Wi-Fi SMB 递归遍历数百个目录快 10 倍以上（`scripts/sync_ipad.py scan` 已内置该逻辑）。
- `skin/`、`replay/`、`sounds/`、`config.json`：非明确要求切勿改动。

## 四、主题曲包维护约定（如周杰伦曲包）

当用户希望把多首同歌手/同主题自制谱整理成一个系列曲包（例如「周杰伦曲包」）：
1. **目录与文件命名统一前缀**：
   - 每首歌使用独立纯 ASCII 目录，建议 `<Artist>_-_<Song>`（如 `Jay_Chou_-_Uncle_Joker`、`Jay_Chou_-_Ye_Qu`、`Jay_Chou_-_Qi_Li_Xiang`），内部统一放置 `<song>_4k_<tier>.mc`、`<song>.ogg`、`bg.jpg`。
   - 同一首歌若仅保留单一难度，改版时直接替换旧 `.mc`；若明确需要多难度，同目录共用一份 `.ogg` 和 `bg.jpg` 以节省空间。
2. **元数据一致性**：
   - `meta.song.artist` 与 `meta.song.artistorg` 统一写为 `"周杰伦"`，方便在 Malody 曲库按曲师搜索聚合，或直接在游戏内新建「周杰伦」收藏夹（Collection）一键收入。
   - `meta.version` 统一采用 `4K <段位/风格> Lv.<数字>`（如 `4K Dan3 Lv.27`、`4K Lv.25`），保证列表排序与体感一致。
3. **推送后无残留清理**：推送成功并核对平板目标目录文件完整后，默认**彻底删除本地该曲目的临时工作目录**（含 `.mcz`、平铺目录、`.mc`、`.ogg`、`bg.jpg`、生成脚本与预览听测文件），避免堆积本地残留；仅在尚未推送设备，或用户明确要求本地留档/外发 `.mcz` 时保留成品文件。确认不再需要紧接着试打微调时，也一并清理 `nas` 上 `/tmp/` 内的分轨与预览缓存。
