---
name: server-operations
description: "维护个人 Linux 服务器（ali、nas、vps）与托管应用：共享基础设施、部署、备份与服务器文档。"
---

# 服务器运维

以 `nas`（家庭局域网 Linux 主机）为核心的单用户个人基础设施，由 `vps` 和 `ali` 作为公网 HTTPS 网关转发至 `nas`。

## 核心运行模式

- **`nas` 既是应用宿主机，也是主要的原生开发机。** 所有服务均直接以 `root` 身份运行在 `/opt/<app>/` 下，使用精简的 systemd 单元（不设按应用划分的 Linux 用户、sudoers 或 systemd 沙箱）。
- **源码存放在 `nas` 上：** 共享配置位于 `/root/agent-config`，全部 11 个服务仓库位于 `/root/src/<App>`。任意电脑均可通过 SSH / Remote-SSH 以 `root@nas` 连接，原生完成开发、构建与部署。
- **`nas` 的出站 GitHub/包代理：** `nas-proxy.service` 在 `127.0.0.1:7890` 运行 `sing-box`，复用现有的 `vps` VLESS/REALITY 节点。`/root/.bashrc`、`/root/.gitconfig`、`/root/.ssh/config`（`github.com`）以及 `scripts/deploy.sh` 会自动使用该代理。
- **在 `nas` 上一条命令完成部署：** 在 `/root/src/<App>` 中运行 `make deploy`（调用 `scripts/deploy.sh`）。它会在本地构建、备份 `<bin>.prev`、重启服务、同步 `deploy/portal.json`，并校验 `127.0.0.1:<port>/healthz`（失败时自动回滚）。`make rollback`、`make portal` 和 `make nginx` 分别用于回滚与配置更新。Git 提交与 `git push` 仍作为独立的源码备份方式保留。
- **无需额外的文档同步：** `nas` 上的 `/root/agent-config` 和 `/root/src/<App>` 即为直接副本。保持 `/opt/AGENTS.md` 为指向 `/root/agent-config/skills/server-operations/SKILL.md` 的简短指引。

## 授权边界

日常开发、构建、部署、重启、配置更新、文档编辑、提交与推送均可直接完成，完成后汇报结果。

执行以下操作前必须向用户确认：
1. 删除、覆盖或恢复真实应用数据或备份，或执行破坏性数据库迁移。
2. 变更公网暴露方式、代理端口或云端计费/服务商资源。
3. 重启 `nas`、`vps` 或 `ali`。

## 参考文档

- [应用清单、部署契约、GPU 与 UI 规范](references/inventory.md)
- [主机、网关、HTTPS、反向隧道与 `nas-proxy`](references/hosts.md)
- [VPS 个人代理（`vps-proxy` 与 `nas-proxy`）](references/vps-proxy.md)
- [外接 T7 硬盘备份与恢复](references/backup.md)
- [已知坑点与故障排查](references/pitfalls.md)
