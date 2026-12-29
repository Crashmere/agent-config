---
name: windows-ssh
description: "通过 OpenSSH 安全操作经授权的远程 Windows 电脑，涵盖配置、CMD/PowerShell 执行、文件传输、编码与日志排查。"
---

# Windows SSH 远程操作

将 SSH 视为经用户授权的 Windows 电脑的传输层。不要将具体主机的地址、用户名、密钥或凭据写入本技能。

## 工作流

1. 将目标明确为 `user@host`。如果已知主机但不知道用户名，先尝试一次以 `administrator@host` 进行的非交互式公钥连接；`Administrator` 是英文版 Windows 上常规的内置管理员账户名，且 SSH 用户名匹配通常不区分大小写。仅将其作为候选尝试，因为该账户可能被禁用、重命名或本地化。若尝试失败，不要枚举更多用户名；应检查已知配置或询问用户。如果主机也未知，检查本地路由表和邻居表，然后仅在用户的本地网络内、且仅针对所请求的服务进行探测。考虑 VPN 路由变化的影响；不要假设连接到同名 Wi-Fi 就一定能够直连。
2. 在改动任何一台机器之前，先以非交互方式测试 SSH 连通性：

   ```bash
   ssh -o BatchMode=yes -o ConnectTimeout=5 user@host 'whoami'
   ```

   首次连接时通过可信渠道核对主机密钥指纹。绝不要仅仅为了让连接成功而禁用主机密钥校验。
3. 如果 Windows SSH 尚未就绪，阅读 [references/windows-openssh.md](references/windows-openssh.md) 并向用户提供准备命令。防火墙规则的开放范围不得超出用户的网络与访问目标所需。
4. 先查明事实再做变更。按后文的“上传脚本”模式运行 `scripts/inspect-windows.ps1`，利用其 JSON 输出识别 Windows、PowerShell、SSH、编码、架构、网络与权限状态。
5. 以所需的最小权限执行请求的工作。应用层面的决策归属对应的专项技能；本技能负责连接、命令传输、文件传输、引号转义与状态验证。
6. 每次实质性变更后验证远程真实状态。只要可以直接检查端口、文件、进程、服务或计划任务，就不要仅凭 SSH 退出码认定成功。

## 选择远程命令执行路径

- 对于不含 PowerShell 管道、嵌套引号、脚本块、重定向或 `$` 变量的简短命令，直接使用简单远程命令。
- 需要 PowerShell 语义时，显式调用 Windows PowerShell：

  ```bash
  ssh user@host powershell.exe -NoProfile -NonInteractive -Command '<simple command>'
  ```

- 对于复杂的 PowerShell 逻辑，先在本地编写 `.ps1` 文件，通过 `scp` 上传后使用 `-File` 执行（非管理员会话优先上传至目标用户的 `%TEMP%` 而非 `C:/Windows/Temp`）。优先采用该方式，而不是层层叠加转义：

  ```bash
  scp ./task.ps1 user@host:C:/Windows/Temp/task.ps1
  ssh user@host powershell.exe -NoProfile -NonInteractive \
    -ExecutionPolicy Bypass -File C:/Windows/Temp/task.ps1
  ```

- 当本地发起端本身也是 Windows PowerShell 5.1 时，不要使用 bash 风格反斜杠 `\` 续行或在参数中嵌套双引号（PowerShell 5.1 会剥离传给原生可执行程序的内层双引号）；改用单行命令、上传 `.ps1` 或通过单引号 here-string（`@' ... '@ | ssh ...`）从 stdin 传入脚本。

- 当参数包含任意用户文本或大量特殊字符时，将参数放入单独的 JSON 文件中，在远程脚本内解析 JSON，而不是把它们拼接进命令行。
- 使用兼容 Windows 的远程路径格式（例如 `C:/path/file`）。包含空格的路径应在使用该路径的对应层级加引号。

## 安全传输文件

- 常规传输使用 `scp` 或 `sftp`。传输前先明确确切的源路径和目标路径。
- 传输大文件后核对字节长度；对完整性要求高时核对 SHA-256。
- 向已有目标位置上传新文件时，先上传到目标旁边的临时文件，验证无误后再替换原目标。不要盲目覆盖重要配置。
- 除非用户明确要求共享存储语义，否则不要用硬链接代替移动或复制用户数据。
- 包含任务特定数据的临时远程脚本在使用成功后应及时删除。绝不要上传私钥或凭据。

## 处理 Windows 输出与编码

- 优先让 PowerShell 输出结构化 JSON：

  ```powershell
  [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
  $OutputEncoding = [Console]::OutputEncoding
  $result | ConvertTo-Json -Depth 5 -Compress
  ```

- 在远程 PowerShell 进程内部设置 UTF-8，而不是依赖另一个 Shell 进程里的 `chcp`。
- 如果要上传的 Windows PowerShell 5.1 脚本包含非 ASCII 字符，请保存为带 BOM 的 UTF-8（UTF-8 with BOM）。条件允许时优先编写纯 ASCII 的运维脚本。
- 遇到乱码（mojibake）时，首先将其视为传输或显示编码问题。通过退出状态、JSON 或二次读取确认命令真实结果，再决定是否改动远程系统。

## 持久化与访问边界

- 明确区分启用 OpenSSH、配置密钥认证、开放防火墙规则、创建计划任务以及将机器暴露到局域网之外。这些是风险各不相同的独立变更。
- 未经明确授权，不要通过路由器端口映射、公网 IP、隧道或第三方网络暴露 22 端口。
- 修改 `sshd_config` 前，先备份原文件，在支持的情况下校验新配置，重启服务，并在关闭当前会话前验证第二条独立连接能够登录。
- 配置管理员公钥认证时，注意 Windows OpenSSH 的 `administrators_authorized_keys` 机制；遵循 [references/windows-openssh.md](references/windows-openssh.md)。
- 不要把全局关闭杀毒软件、防火墙、Smart App Control、执行策略或其他安全防护当作常规排障手段。

## 安全要求

- 执行删除、覆盖、停止服务、修改防火墙规则或更改认证配置前，先确认确切目标。
- 保留用户无关的文件、进程、防火墙规则、计划任务和本地更改。
- 不要打印私钥、密码、令牌或完整的敏感配置。仅在用户要求时可以打印公钥。
- 避免将具体主机的信息硬编码进仓库文件或可复用脚本中。
- 汇报目标主机、使用的命令或脚本、产生的持久化变更、验证证据以及仍需用户完成的操作。
