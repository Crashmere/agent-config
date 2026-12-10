# External Backup and Recovery

`nas` uses two 1 TB NVMe drives in a linear LVM (`nasvg/root`) with no disk redundancy. Routine backups capture full cold `nas` application/host state plus `vps` gateway/proxy configuration into one compressed `.tar.gz` on the external Samsung T7 SSD, operated via `/opt/server-recovery` (`scripts/recovery-tool/`).

## Known external disk and defaults

- **Drive**: Samsung Portable SSD T7 (4 TB, exFAT, label `T7`, UUID `BCDD-941E`), mounted at `/mnt/nas-backup`, exports written under `/mnt/nas-backup/agent/` (preserving existing user files).
- **Short user requests**:
  - `通过 nas 备份到外接硬盘`: uses `nas` LAN SSH alias + `vps`.
  - `通过 vps 备份到外接硬盘`: uses `nas-via-vps` SSH alias + `vps`.
- **Authorized defaults on an explicit backup request**: identify and mount `BCDD-941E` without formatting, pause registered writers/timers on `nas`, capture `vps` + `nas`, compress and copy/read-back verify one new package under `/mnt/nas-backup/agent/`, resume previously active units, remove only successful task staging under `/var/lib/server-backups/`, and safely unmount T7 if this task mounted it.

## Preflight and execution

```sh
# 1. Preflight on nas
ssh nas '/opt/server-recovery status'
ssh nas '/opt/server-recovery capture-plan'

# 2. Mount known disk if unmounted (after verifying UUID=BCDD-941E via lsblk -f)
ssh nas 'mkdir -p /mnt/nas-backup && mount -t exfat UUID=BCDD-941E /mnt/nas-backup'

# 3. Run combined NAS + VPS backup (from agent-config checkout)
bash ~/agent-config/skills/server-operations/scripts/backup-system.sh nas   # or: vps
```

- `/etc/server-recovery.json` (template: `assets/nas/server-recovery.json`) defines `mount`, `uuid`, `exports`, `registryDir`, `expectedApps` (all 10 business apps; `serverportal` is added automatically), `hostUnits`, and `shared` host paths (including `/etc/nas-ca`, `/etc/nas-tunnels`, `/etc/nas-proxy`, `/etc/nginx`, `/etc/systemd/system`).
- Exclusions: application `bin`, `staging`, `backups`, and `releases` directories are excluded automatically so downloadable models/Python runtimes under `bin` do not bloat archives. When adding a new app, append its ID to `expectedApps` in `/etc/server-recovery.json` and `assets/nas/server-recovery.json`.
- **Progress reporting**: poll `journalctl -u agent-system-backup-gateway-<id> --no-pager -n 20` and report phase, processed/total bytes, throughput, and ETA at least every 30 seconds during long transfers, compression, or external copies.
- After completion, verify final package path/size/SHA-256, confirm all previously active units are running, and unmount `/mnt/nas-backup`.

## Verification and isolated restoration

Use an explicit POSIX scratch parent (such as `/var/lib/server-backups`) because exFAT cannot hold Unix symlinks or hard links:

```sh
/opt/server-recovery verify --work-dir /mnt/nas-backup/agent /mnt/nas-backup/agent/<id>.tar.gz
/opt/server-recovery restore --host nas --work-dir /var/lib/server-backups --out /var/lib/server-backups/isolated-nas /mnt/nas-backup/agent/<id>.tar.gz
/opt/server-recovery restore --host vps --work-dir /var/lib/server-backups --out /var/lib/server-backups/isolated-vps /mnt/nas-backup/agent/<id>.tar.gz
```

Legacy single-host / `age`-encrypted / incremental chains remain supported via `verify`, `restore`, and `merge` with `--identity`. Always inspect restored SQLite integrity and confirm the recovery point with the user before overwriting live `/opt/<app>/data/`.

## Rebuilding `/opt/server-recovery`

Build directly on `nas` when `scripts/recovery-tool/` changes:
```sh
cd /root/agent-config/skills/server-operations/scripts/recovery-tool
go test ./... && CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o /opt/server-recovery .
```

## Quick pre-migration SQLite snapshot

Before risky schema migrations or bulk data edits on a single app, take an instant consistent SQLite backup without running a full T7 job:
```sh
systemctl stop <app>
sqlite3 /opt/<app>/data/<db>.sqlite ".backup '/opt/<app>/data/<db>.sqlite.bak'"
```
