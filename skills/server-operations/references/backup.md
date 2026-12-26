# 外接硬盘备份与恢复

`nas` 使用两块 1 TB NVMe 固态硬盘组成线性 LVM（`nasvg/root`），没有磁盘冗余。日常备份通过 `/opt/server-recovery`（源码位于 `scripts/recovery-tool/`）将 `nas` 完整的应用/主机冷备状态与 `vps` 网关/代理配置打包为单个压缩 `.tar.gz` 文件，保存到外接三星 T7 移动固态硬盘。

## 已知外接硬盘与默认操作

- **硬盘**：三星 Portable SSD T7（4 TB，exFAT，卷标 `T7`，UUID `BCDD-941E`），挂载于 `/mnt/nas-backup`，导出包写入 `/mnt/nas-backup/agent/`（保留盘内原有用户文件）。
- **常用简短请求**：
  - `通过 nas 备份到外接硬盘`：使用局域网 SSH 别名 `nas` + `vps`。
  - `通过 vps 备份到外接硬盘`：使用 SSH 别名 `nas-via-vps` + `vps`。
- **用户明确请求备份时的授权默认流程**：识别并挂载 `BCDD-941E`（不得格式化），暂停 `nas` 上已注册的写入服务/定时器，采集 `vps` + `nas`，压缩并复制、回读校验一个新的归档包到 `/mnt/nas-backup/agent/`，恢复此前处于活跃状态的单元，仅清理 `/var/lib/server-backups/` 下本次成功任务的暂存目录，并在本任务执行了挂载的情况下安全卸载 T7。

## 预检与执行

```sh
# 1. 在 nas 上执行预检
ssh nas '/opt/server-recovery status'
ssh nas '/opt/server-recovery capture-plan'

# 2. 若已知磁盘未挂载，则先通过 lsblk -f 确认 UUID=BCDD-941E 后再挂载
ssh nas 'mkdir -p /mnt/nas-backup && mount -t exfat UUID=BCDD-941E /mnt/nas-backup'

# 3. 执行 NAS + VPS 联合备份（在 agent-config 仓库目录下运行）
bash ~/agent-config/skills/server-operations/scripts/backup-system.sh nas   # 或：vps
```

- `/etc/server-recovery.json`（模板：`assets/nas/server-recovery.json`）定义了 `mount`、`uuid`、`exports`、`registryDir`、`expectedApps`（全部 11 个业务应用；`serverportal` 会自动追加）、`appExclusions`（可选的按应用相对路径排除规则）、`hostUnits` 以及 `shared` 主机路径（包括 `/etc/nas-ca`、`/etc/nas-tunnels`、`/etc/nas-proxy`、`/etc/nginx`、`/etc/systemd/system`）。
- 排除规则：所有应用的 `bin`、`staging`、`backups` 和 `releases` 目录自动排除，以免 `bin` 下的可下载模型或 Python 运行时导致归档包膨胀。对于 `kino`，`appExclusions.kino` 额外排除 `data/media`、`data/cache`、`data/uploads`、`data/trash`，整机冷备只保留轻量的 `data/catalog/`（数据库、海报、字幕、字体与高光）与 `config/`，视频原件通过 `/root/src/Kino/deploy/sync-media-t7.sh` 独立增量同步至 T7。新增应用时，需将其 ID 追加到 `/etc/server-recovery.json` 和 `assets/nas/server-recovery.json` 的 `expectedApps` 中。
- **进度汇报**：在长时间传输、压缩或复制到外接硬盘期间，轮询 `journalctl -u agent-system-backup-gateway-<id> --no-pager -n 20`，至少每 30 秒汇报一次当前阶段、已处理/总字节数、吞吐速率和预计剩余时间（ETA）。
- 完成后，核对最终归档包的路径、大小和 SHA-256，确认所有此前活跃的单元均已恢复运行，并卸载 `/mnt/nas-backup`。

## 校验与隔离恢复

由于 exFAT 不支持 Unix 符号链接或硬链接，必须显式指定 POSIX 临时父目录（例如 `/var/lib/server-backups`）：

```sh
/opt/server-recovery verify --work-dir /mnt/nas-backup/agent /mnt/nas-backup/agent/<id>.tar.gz
/opt/server-recovery restore --host nas --work-dir /var/lib/server-backups --out /var/lib/server-backups/isolated-nas /mnt/nas-backup/agent/<id>.tar.gz
/opt/server-recovery restore --host vps --work-dir /var/lib/server-backups --out /var/lib/server-backups/isolated-vps /mnt/nas-backup/agent/<id>.tar.gz
```

旧版单主机 / `age` 加密 / 增量备份链仍可通过配合 `--identity` 使用 `verify`、`restore` 和 `merge` 来处理。覆盖线上 `/opt/<app>/data/` 之前，务必先检查恢复出来的 SQLite 完整性，并与用户确认恢复点。

## 重新构建 `/opt/server-recovery`

当 `scripts/recovery-tool/` 有改动时，直接在 `nas` 上构建：
```sh
cd /root/agent-config/skills/server-operations/scripts/recovery-tool
go test ./... && CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o /opt/server-recovery .
```

## 迁移前快速 SQLite 快照

对单个应用执行高风险表结构迁移或批量数据修改前，无需运行完整的 T7 备份，可直接制作一份即时一致的 SQLite 备份：
```sh
systemctl stop <app>
sqlite3 /opt/<app>/data/<db>.sqlite ".backup '/opt/<app>/data/<db>.sqlite.bak'"
```
