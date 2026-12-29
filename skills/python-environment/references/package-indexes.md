# Python 包索引源

在不改变依赖关系图、不削弱安全校验的前提下，可使用镜像源提升可用性与下载速度。务必先检查项目既有的索引配置；若属于刻意配置，则予以保留。

## 临时 PyPI 镜像

优先采用单条命令级覆盖。针对中国大陆网络环境，优先尝试 HTTPS 的清华 TUNA PyPI 镜像：

```bash
uv pip install --default-index https://pypi.tuna.tsinghua.edu.cn/simple <package>
.venv/bin/python -m pip install --index-url https://pypi.tuna.tsinghua.edu.cn/simple <package>
```

在 Windows 上，使用 `.venv\Scripts\python.exe -m pip install` 并配合相同的 `--index-url`。如果项目环境位于其他路径，请将 `.venv` 替换为实际选定的环境路径。

当 `uv sync` 或 `uv run` 需要执行依赖解析时，同样应用该 `uv` 选项。如果已安装的 `uv` 版本不识别 `--default-index`，应查看 `uv <command> --help` 并使用文档记录的索引参数，不要靠猜测。

如果单次任务包含多条命令，优先继续传递 `--default-index` / `--index-url` 以避免跨 Shell 语法差异；也可使用任务作用域的环境变量，并在任务结束后取消设置：

```bash
# POSIX (bash/zsh)
UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple uv sync
PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple .venv/bin/python -m pip install <package>
```

```powershell
# Windows PowerShell
$env:UV_DEFAULT_INDEX = 'https://pypi.tuna.tsinghua.edu.cn/simple'; uv sync; Remove-Item Env:UV_DEFAULT_INDEX
$env:PIP_INDEX_URL = 'https://pypi.tuna.tsinghua.edu.cn/simple'; & .venv\Scripts\python.exe -m pip install <package>; Remove-Item Env:PIP_INDEX_URL
```

除非用户明确要求，否则不要写入持久化的全局 `pip`、`uv`、Poetry 或 Conda 配置。若用户要求持久化配置，应先检查现有配置、说明影响范围、保留需认证源或私有源，并在完成后验证实际生效的配置。

## 包源选择

- 仅对原本从 PyPI 解析的普通包使用通用 PyPI 镜像。
- 保留项目声明的索引和私有仓库。不要在命令或日志中泄露凭据。
- 对于 CUDA、ROCm、CPU 或其他加速器专用的 wheel 包，使用官方 PyTorch 索引或项目文档指定的包源；通用镜像可能不提供所需构建版本。
- 对于通过自定义索引或直链分发的包，遵循厂商说明。
- Git、本地路径和直链（direct-URL）依赖保持使用其声明的来源。
- 将 Conda 频道（channel）与 PyPI 索引分开处理，并保留项目的频道顺序和严格模式设置。

## 回退与验证

如果镜像超时、缺少目标版本、返回过期元数据、改变依赖解析结果或哈希校验失败，应先改回原始源或官方源重试，再考虑调整依赖约束。安装完成后，验证选定的解释器、解析到的包版本及来源（如相关）、模块导入情况，以及需要该包的目标任务。
