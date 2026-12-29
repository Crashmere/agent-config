---
name: comfyui-operations
description: "在本地或远程 Windows、macOS、Linux 系统上安装、运行、维护与排查 ComfyUI。"
---

# ComfyUI 运维与操作

将 ComfyUI 作为完整应用栈来运维：源码检出、加速器集成、模型、工作流、服务进程以及浏览器/API 客户端。Python 环境层委派给 `$python-environment`。主机地址、凭据、受版权保护的模型、用户提示词与生成图片均不得放入本技能。

## 按执行上下文路由

- 当已安装官方 `comfy` CLI 时，阅读 [references/cli.md](references/cli.md) 了解后端选择、能力发现、提交、任务恢复与错误信封。不要仅仅为了阅读这些参考而安装 CLI。
- 涉及工作流创建、转换、可复用配方或并发画布编辑时，阅读 [references/workflows.md](references/workflows.md)。涉及视频、音频、条件控制或多镜头制作时，同时阅读 [references/media.md](references/media.md)。
- 当用户要求打包环境或部署 Comfy 开发者平台端点时，阅读 [references/cloud-builds.md](references/cloud-builds.md)。构建发布（release）、部署（deployment）与生成任务（job）具有不同的重试与计费语义。
- 编写、修复或审查自定义节点包时，阅读 [references/custom-nodes.md](references/custom-nodes.md)，保持与已安装 ComfyUI API 及既有工作流节点标识兼容。
- 操作远程 Windows 目标时，通过 `$windows-ssh` 处理连接、命令传输、文件传输、引号转义与编码，本技能只负责 ComfyUI 相关决策。
- 操作本地 Windows、macOS 或 Linux 时，使用各平台原生 shell 直接运行命令。
- 安装系统级前置组件（如 Git、Python、GPU 驱动、包管理器或启动服务）时，使用 `$software-installation`。
- 凡涉及检查、创建、选择、修改或修复 Python 解释器、虚拟环境、依赖集、PyTorch 安装、包导入或依赖清单，一律使用 `$python-environment`。向其提供 ComfyUI 根目录与所需加速器后端，并使用其选定的解释器运行 ComfyUI 命令。

安装或创建持久化启动行为前，阅读 [references/platforms.md](references/platforms.md)。验收安装、保存已知正常基线或排查回归问题时，阅读 [references/baselines.md](references/baselines.md)。当生成、预览、模型加载或重复运行出现异常时，阅读 [references/troubleshooting.md](references/troubleshooting.md)。

## 先检查，再改动

1. 明确操作系统、架构、GPU/后端、驱动/运行时、可用内存、剩余磁盘空间以及是否已安装 ComfyUI。
2. 检查安装方式、Git 状态与修订版本、ComfyUI 版本、启动参数、监听地址、端口、模型、自定义节点、工作流、日志及当前进程。需要 Python 或 PyTorch 信息时，通过 `$python-environment` 获取。
3. 保留无关的用户改动。不要仅仅因为存在新版本就升级 ComfyUI、其 Python 环境、前端包或自定义节点。
4. 如果任务是诊断，先检查并解释原因。只有在用户明确要求修复或请求显然包含修复时，才修改配置。

## 安装与部署

1. 优先选用适合当前平台的官方 ComfyUI 仓库或官方发行版，并记录安装方式，确保后续更新一致。
2. 调用 `$python-environment` 检查或创建项目本地环境、选择解释器与依赖工作流、安装 ComfyUI 依赖、按所需加速器挑选兼容的 PyTorch 构建，并验证模块导入与后端可用性。不要在此重复这些流程。
3. 先在前台启动一次 ComfyUI，验证启动日志、`/system_stats` 与浏览器界面后再配置后台启动。这一步仅算运行时验收；在安装合适模型并完成至少一次经目视检查的最小生成前，不得宣称完成生成验收。
4. 将每个模型放到 `models/` 下对应的正确类别目录；怀疑损坏或架构不明时检查文件大小与 safetensors 元数据，不凭文件名推断架构。移动或删除模型前核验空间、命名冲突与字节长度/SHA-256（需保留单份独立文件时执行真实移动而非硬链接）。
5. 运行覆盖 checkpoint 加载、文本编码、latent 创建、采样、VAE 解码与输出保存的最小端到端冒烟测试并目视核验；任务状态成功不等于输出正常。长期维护的安装或升级前按 [references/baselines.md](references/baselines.md) 保存已知正常基线（放技能仓库外、不含凭据或私密提示词）。

## 配置服务访问

- 仅本机使用时绑定回环地址（loopback）。仅当其他受信任设备需要访问时绑定局域网地址，并将防火墙暴露范围限制在预期网络内。
- 将公网暴露、路由器端口转发、隧道和第三方组网视为独立的安全决策，必须获得明确授权。
- 启动与停止操作须保持幂等（端口已占拒绝二启），后台输出重定向至日志并验证 `/system_stats`；分离启动器须确认宿主 shell 退出后进程仍存活，否则改用平台原生托管机制（Windows 计划任务 / macOS LaunchAgent / Linux 用户级 systemd，详见 [references/platforms.md](references/platforms.md)）。停止脚本须精确锁定 ComfyUI 进程，不粗暴终止全部 Python。

## 管理工作流与输出

- 保留配置用户目录下的用户工作流，进行结构性编辑前先备份。仅做诊断时不要改写工作流。
- 将生成的 PNG 元数据视为可执行证据。对工作流 JSON 或 ComfyUI PNG 文件运行 `scripts/inspect_workflow.py`，提取节点、连线、模型、提示词、latent 尺寸与采样器参数。
- 对比最后一张已知正常输出与第一张异常输出。每次只改一个变量，先重放已知正常图，再怀疑提示词内容。
- 使用 `scripts/run_prompt.py` 进行受控 API 运行（支持图像及 `gifs`/`videos`/`audio` 输出，默认不覆盖本地文件除非显式传 `--overwrite`）：需要证明真实发生计算时传 `--require-execution`（或显式指定 `--require-node <id>`），同时更改 seed 等真实上游输入（仅改前缀可能命中缓存）。
- 区别对待 `input/`、`output/`、`temp/`、日志、模型目录与用户数据。输出与临时文件可视情况清理，而模型与工作流必须明确范围并谨慎处理。

## 诊断出图失败

按以下顺序排查，完整决策树与参数检查表见 [references/troubleshooting.md](references/troubleshooting.md)：

1. 区分请求被拒、执行中失败、成图异常或返回了不可读旧路径；检查 `/queue`、`/history/<prompt_id>`、服务日志、`execution_cached` 与 `/view`。
2. 调整提示词前，先核对工作流拓扑、模型家族、采样器/调度器与基础参数，并重放已知正常基线（配合新 seed 与 `--require-execution` 证明真实计算）。
3. 重启清空进程与 GPU 状态后再测；若重启恢复、连跑复现，逐项排查显存加载优化与后端兼容参数，交替提交多组提示词验证通过后再持久化。

## 验证与汇报

- 按请求范围验证进程、端口、API、模型发现、一次完整生成、输出落盘与浏览器访问。若未要求或无可用兼容模型，明确说明运行时/UI 验收已完成，而模型发现/生成/视觉验收尚未验证。
- 涉及稳定性改动时，交替变更提示词或模型输入连续生成多张图片，并逐张目视检查，不能只看最后一次状态。
- 汇报安装路径、环境、模型位置、启动方式与参数、访问 URL、工作流改动、执行的测试以及任何未验证的平台相关区域。
- 若本技能自带的可复用命令或脚本在实际使用中出错，先完成当前任务，再通过 `$personal-skill-management` 更新仓库中的技能源码。

## 安全准则

- 不要将关闭杀毒软件、应用控制、防火墙、代码签名校验或其他系统安全机制作为通用绕过方案。如实报告被拦截的具体组件，交由用户决定。
- 未经用户明确指定具体目标，不得删除模型、工作流或生成图片。
- 未经受控重放验证，不要把技术性损坏归咎于模型或提示词内容。
- 不得隐式将服务发布到预期本机或局域网之外。
- 诊断完成前保留日志与失败产物；事后清理临时诊断副本。
