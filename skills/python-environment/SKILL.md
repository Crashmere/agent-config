---
name: python-environment
description: "管理隔离的 Python 环境、第三方包安装、解释器选择以及依赖与原生导入故障排查。"
---

# Python 环境管理

## 工作流

1. 在创建环境或安装包之前，先定位项目根目录（通常是最近的 Git 根目录）。
2. 检查项目是否已有既定环境和依赖管理工作流，包括 `.venv`、`pyproject.toml`、`uv.lock`、`requirements*.txt`、`poetry.lock`、`Pipfile`、Conda 配置文件以及项目文档中说明的命令。
3. 当项目既有的工具和环境状态正常时，直接复用它们。不要在执行其他任务时顺带迁移依赖管理工具。
4. 若项目尚无既定工作流，优先使用 `uv` 和项目本地的 `.venv`。除非用户明确要求，否则绝不要向全局 Python 环境安装包。
5. 当所处网络位置使用就近镜像更有利，或默认包索引速度慢、不稳定时，对普通 PyPI 包优先选用可信镜像（如清华 TUNA）。除非用户要求持久化配置，否则仅将覆盖范围限定在当前命令或任务内。
6. 判断新依赖属于项目本身，还是仅用于临时实验。仅当依赖归属项目或用户明确要求时，才更新项目依赖文件。
7. 始终显式通过选定环境运行 Python 和包管理命令。
8. 验证解释器路径、所需模块导入，以及促成本次环境变更的目标命令或测试。

在 Windows 上，当包已安装但导入 `.pyd` 或其依赖 DLL 失败，或错误可能源于 ABI、架构、原生运行时、Mark-of-the-Web、应用程序控制或杀毒软件拦截时，阅读 [references/windows-native-imports.md](references/windows-native-imports.md)。在重安装包之前，先诊断失败类型。

当需要选择或排查镜像源、私有索引或框架专用包源时，阅读 [references/package-indexes.md](references/package-indexes.md)。

## 默认命令

新建 macOS 或 Linux 环境：

```bash
uv venv .venv
uv pip install --python .venv/bin/python <package>
.venv/bin/python <script>
```

新建 Windows 环境：

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe <package>
.venv\Scripts\python.exe <script>
```

当项目存在 `uv.lock` 时，优先使用 `uv sync` 和 `uv run`。当项目声明了其他包管理器时，遵循该管理器在项目文档中的工作流。

## 安全边界

- 安装新依赖前，说明需要该依赖的原因。
- 避免使用 `pip install --user`、全局 `pip install` 和 `sudo pip`。
- 不要仅仅为了迎合偏好的工具而删除或重建正常工作的环境。
- 除非确有必要且获得授权，否则不要为一次性诊断修改锁文件或依赖清单。
- 不要用通用 PyPI 镜像替换项目声明的索引、私有索引、需认证索引或框架专用索引。当兼容性依赖于官方 PyTorch 加速器索引或其他厂商指定源时，使用对应官方源。
- 如果镜像源缺少某个包、返回过期元数据、校验完整性失败或导致依赖解析差异，应先改回项目原始源或官方源重试相同操作，再考虑修改版本或约束条件。
- 使用 HTTPS 镜像并保留包哈希与签名校验。绝不要仅仅为了提速而绕过 TLS 或 trusted-host 检查。
- 汇报最终使用的环境路径及验证结果。
