# Windows OpenSSH 准备指南

当 Windows 电脑尚未配置好 SSH 时，在目标机上以管理员权限打开 PowerShell 会话执行以下命令。先检查当前状态，跳过已经满足的步骤。

同时检查 `sshd` 服务及其可执行文件路径，以及 Windows 可选功能（capability）状态。独立安装的 OpenSSH 服务端可能会从 `C:\Program Files\OpenSSH\sshd.exe` 等路径运行，同时 `OpenSSH.Server~~~~0.0.1.0` 显示为 `NotPresent`；不要仅凭可选功能状态就重装或替换已在正常运行的 SSH 服务。

## 安装并启动服务端

```powershell
Get-WindowsCapability -Online -Name 'OpenSSH.Server*'
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Set-Service -Name sshd -StartupType Automatic
Start-Service sshd
Get-Service sshd
```

仅在不存在等效且已启用的防火墙规则时创建新规则：

```powershell
$rule = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
if (-not $rule) {
    New-NetFirewallRule `
        -Name 'OpenSSH-Server-In-TCP' `
        -DisplayName 'OpenSSH Server (sshd)' `
        -Enabled True `
        -Direction Inbound `
        -Protocol TCP `
        -Action Allow `
        -LocalPort 22 `
        -Profile Private
}
```

局域网访问优先限定在 `Private` 网络配置文件。不要静默放宽规则到公用网络（Public）。

## 安装公钥

对于普通 Windows 账户，将公钥按每行一条放入：

```text
C:\Users\<username>\.ssh\authorized_keys
```

尽可能以该用户身份创建目录和文件。将 ACL 限制为仅允许该用户和 SYSTEM 访问；在确认确切路径和账户之后再移除继承权限。

对于属于本地 Administrators 组的账户，Windows OpenSSH 默认配置通常使用：

```text
C:\ProgramData\ssh\administrators_authorized_keys
```

在管理员权限的 PowerShell 会话中写入公钥并收紧 ACL：

```powershell
$keyFile = 'C:\ProgramData\ssh\administrators_authorized_keys'
$publicKey = '<PUBLIC KEY>'.Trim()
New-Item -ItemType Directory -Path (Split-Path $keyFile) -Force | Out-Null
if (-not (Test-Path -LiteralPath $keyFile)) {
    New-Item -ItemType File -Path $keyFile | Out-Null
}
$existingKeys = @(Get-Content -LiteralPath $keyFile -ErrorAction Stop)
if ($existingKeys -cnotcontains $publicKey) {
    Add-Content -LiteralPath $keyFile -Value $publicKey -Encoding ascii
}

$system = [Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$administrators = [Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
$acl = [Security.AccessControl.FileSecurity]::new()
$acl.SetAccessRuleProtection($true, $false)
$acl.SetOwner($administrators)
foreach ($sid in @($system, $administrators)) {
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $sid,
        [Security.AccessControl.FileSystemRights]::FullControl,
        [Security.AccessControl.AccessControlType]::Allow
    )
    $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $keyFile -AclObject $acl
icacls.exe $keyFile
```

基于 SID 的 ACL 设置不受系统语言影响，会将继承权限或无关的显式权限替换为仅授予 SYSTEM 与内置 Administrators 组的完全控制权限。绝不要将私钥放到远程 Windows 主机上。

## 结束当前会话前验证

```powershell
sshd.exe -t
Restart-Service sshd
Get-NetTCPConnection -LocalPort 22 -State Listen
```

从客户端发起第二条独立连接，确认成功后再关闭第一条连接：

```bash
ssh -o BatchMode=yes -o ConnectTimeout=5 user@host 'whoami'
```

如果认证失败，应先检查实际生效的 `sshd_config`、选用的密钥文件、ACL 权限、用户名、主机密钥以及 OpenSSH 操作事件日志，再决定下一步，切勿直接放宽认证安全设置。
