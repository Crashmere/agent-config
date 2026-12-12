# 平台说明

## 通用安装结构

在不同平台上保持以下目录概念一致：

```text
<comfy-root>/
├── .venv/
├── models/
├── user/
├── input/
├── output/
├── temp/
└── logs/
```

源码树可替换，而模型、用户工作流/设置以及选定输出属于用户数据。尽可能将启动配置放在上游 Git 跟踪文件之外。安装任务涉及的所有解释器、`.venv`、依赖、PyTorch 包与导入决策一律交由 `$python-environment` 处理。

## Windows

- 远程操作时配合 `$windows-ssh` 使用本技能。
- 远程命令参数中优先使用正斜杠路径（例如 `C:/AI/ComfyUI`），以减少转义问题。
- 启动器与计划任务中显式使用 `$python-environment` 选定的解释器路径，不要依赖 PATH。
- 创建计划任务（Scheduled Task）前先在前台测试。后台启动器应使用 `Start-Process`、明确指定工作目录、隐藏窗口样式，并分别记录标准输出与标准错误日志。
- 桌面快捷方式可调用包装脚本：启动服务、轮询 `/system_stats` 并在就绪后打开 URL。另设单独的停止快捷方式，用于解析配置端口上的监听进程。
- 复杂配置或启动器创建建议上传 `.ps1` 文件并用 `powershell.exe -File` 执行，不要硬扛嵌套的 SSH/CMD/PowerShell 引号转义。
- Windows PowerShell 5.1 脚本若包含非 ASCII 字符，须保存为带 BOM 的 UTF-8。检查类命令优先输出 JSON。

## macOS

- 区分 Apple Silicon 与 Intel，并要求对应的 Metal/MPS 或 CPU 后端。Python 与 PyTorch 选型及后端验证委派给 `$python-environment`。不要套用 CUDA 专用参数。
- 手动源码安装时，除非用户明确要求开发版，否则优先选用最新稳定 ComfyUI 发布 tag，而非未打标签的 `master` 提交。若当前 ComfyUI 元数据允许，默认使用项目本地 Python 3.12 环境，这对自定义节点是更稳妥的兼容性选择。按检出版本自身的依赖声明安装，不要照搬过时的包列表。
- 在 Apple Silicon 上，同时验证 `torch.backends.mps.is_available()` 以及在 `device="mps"` 上实际执行张量计算；随后在启动日志中确认 `Device: mps`，并在 `/system_stats` 中确认 `type: mps`。仅能 import 包并不算通过。当选定设备为 MPS 时，CUDA、ROCm、Triton 与 `comfy-aimdo` 不可用提示属于正常现象，只要不阻碍启动即可忽略。
- 除非明确需要局域网访问，否则本地绑定 `127.0.0.1`。
- 首次启动留出更充足的等待时间。在出现 MPS 设备日志行之后，原生库加载、节点模块、前端资源与初始数据库迁移仍可能推迟端口监听。持续观察存活进程与日志，不要仅因 `8188` 端口未立刻监听就判定安装失败。
- 交互式本地启动器优先选用 `.command` 脚本：保持 Terminal 前台附着、写入日志、轮询 `/system_stats`，就绪后再打开浏览器。从代理或自动化 shell 中以 `nohup ... &` 拉起的子进程，即使就绪检查通过，仍可能在宿主命令退出时被回收。合适时运行 `scripts/install_macos_launchers.sh <comfy-root>` 安装维护好的启停脚本对。
- 停止脚本必须解析出实际监听端口的 PID，同时校验其当前工作目录与 `main.py` 命令行后才发送终止信号。包装 shell 的 PID 未必等于 Python 监听进程 PID，尤其是输出通过管道接给 `tee` 时。
- 仅在前台执行与实际生成均通过后，再配置用户级 LaunchAgent。明确设置 `WorkingDirectory`、显式解释器与脚本路径、日志路径和重启策略。
- 兼顾 LaunchAgent 的极简环境变量：不要依赖交互式 shell 的 PATH 或启动文件。

## Linux

- 明确 ComfyUI 使用 NVIDIA、AMD/ROCm、Intel 还是 CPU。兼容 PyTorch 的选型、安装与后端验证委派给 `$python-environment`。
- 持久化优先采用用户级 systemd 服务，明确配置工作目录、解释器、启动参数、重启策略与日志。
- 避免以 root 运行 ComfyUI。按实际访问范围绑定地址并配置防火墙。

## 跨平台通用验证

安装或启动完成后，依次验证：

1. 通过 `$python-environment` 选定并验证的解释器能够启动 ComfyUI。
2. 启动日志显示预期的后端与设备。
3. 配置的主机地址与端口处于监听状态。
4. `GET /system_stats` 返回成功。
5. 预期的 checkpoint 出现在对象/模型列表中。如果尚未安装模型，记录为“未测试”，不要把默认工作流校验报错误判为服务故障。
6. 最小工作流能够生成并保存视觉正常的图像。若模型准备不在请求范围内，此项标为未验证。
