---
name: server-operations
description: "Maintain personal Linux servers (ali, nas, vps) and hosted apps: shared infra, deployments, backups, and server docs."
---

# Server Operations

Single-user personal infrastructure centered on `nas` (home LAN Linux host), with `vps` and `ali` acting as public HTTPS gateways forwarding to `nas`.

## Core operating model

- **`nas` is both the app host and the primary native development machine.** All services run directly as `root` under `/opt/<app>/` with simple systemd units (no per-app Linux users, sudoers, or systemd sandboxes).
- **Source code lives on `nas`:** shared config at `/root/agent-config`, all 11 service repositories at `/root/src/<App>`. Any computer connects via SSH / Remote-SSH as `root@nas` to develop, build, and deploy natively.
- **Outbound GitHub/package proxy on `nas`:** `nas-proxy.service` runs `sing-box` on `127.0.0.1:7890` using the existing `vps` VLESS/REALITY node. `/root/.bashrc`, `/root/.gitconfig`, `/root/.ssh/config` (`github.com`), and `scripts/deploy.sh` use it automatically.
- **Deployment is one command on `nas`:** run `make deploy` inside `/root/src/<App>` (calls `scripts/deploy.sh`). It builds locally, saves `<bin>.prev`, restarts the service, syncs `deploy/portal.json`, and checks `127.0.0.1:<port>/healthz` (auto-rolling back on failure). `make rollback`, `make portal`, and `make nginx` handle rollback and config updates. Git commits and `git push` remain independent source backups.
- **No separate doc sync:** `/root/agent-config` and `/root/src/<App>` on `nas` are the direct copies. Keep `/opt/AGENTS.md` as a short pointer to `/root/agent-config/skills/server-operations/SKILL.md`.

## Authorization boundary

Complete routine development, builds, deployments, restarts, config updates, documentation edits, commits, and pushes directly, then report the result.

Confirm with the user before:
1. Deleting, overwriting, or restoring real application data or backups, or running destructive database migrations.
2. Changing public internet exposure, proxy ports, or cloud billing/provider resources.
3. Rebooting `nas`, `vps`, or `ali`.

## References

- [Application inventory, deploy contract, GPU & UI conventions](references/inventory.md)
- [Hosts, gateways, HTTPS, reverse tunnels, and `nas-proxy`](references/hosts.md)
- [VPS personal proxy (`vps-proxy` and `nas-proxy`)](references/vps-proxy.md)
- [External T7 backup and recovery](references/backup.md)
- [Known pitfalls and troubleshooting](references/pitfalls.md)
