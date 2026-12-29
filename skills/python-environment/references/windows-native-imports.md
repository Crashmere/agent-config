# Windows 原生模块导入失败排查

当 Windows 上的 Python 提示某个包已安装，但导入该包或其 `.pyd` 模块时失败，使用本流程排查。常见报错包括 `ImportError`、`DLL load failed`、`The specified module could not be found`、`The specified procedure could not be found`，以及访问拒绝或安全拦截类错误。

## 保留首次失败现场

在修改环境之前，先完整记录报错堆栈（traceback）、确切的导入命令、解释器路径、退出码以及所有 Windows 弹窗信息。报错的 `.pyd` 本质上是一个 Windows DLL；该模块文件本身可能存在，真正缺失或被拦截的可能是它所依赖的某个 DLL。

所有 Python 与包状态检查都必须通过项目选定的解释器执行：

```powershell
& .venv\Scripts\python.exe -c "import sys,platform; print(sys.executable); print(sys.version); print(platform.machine()); print(platform.architecture())"
& .venv\Scripts\python.exe -m pip show <package>
& .venv\Scripts\python.exe -m pip check
& .venv\Scripts\python.exe -c "import importlib.util; print(importlib.util.find_spec('<module>'))"
```

不要用裸 `pip` 或其他 Python 安装来推断选定环境的状态。

## 先分类再修复

按以下顺序逐类排查：

1. **解释器选错、命中 WindowsApps 商店占位符或包未安装**
   - 核对 `sys.executable` 与应用或启动器实际使用的解释器是否一致；Windows 上裸 `python` / `python3` 可能解析到 `WindowsApps` 商店 stub 导致静默失败，确认无项目 `.venv` 时改用 `uv run --no-project python` 或明确解释器路径。
   - 通过该确切解释器确认 `pip show` 和 `find_spec` 的输出。
   - 若确认包未安装，按项目既定依赖管理流程安装。

2. **Python ABI 或 CPU 架构不匹配**
   - 检查 Python 主/次版本号、32/64 位架构、处理器架构，以及已安装 wheel 的标签或包元数据。
   - 将 `not a valid Win32 application`、缺少导出过程（missing exported procedures）或 wheel 为其他 Python 版本构建等报错视为兼容性证据。
   - 通过 `$python-environment` 主工作流选择兼容的包构建版本或解释器；不要在不同环境之间直接复制 `.pyd` 文件。

3. **缺少依赖的原生运行时或 DLL**
   - 从堆栈信息或模块 spec 中定位确切的 `.pyd` 文件路径。
   - 查阅包文档，确认是否需要 Microsoft Visual C++ 运行时、CUDA 库、厂商运行时或同级目录（sibling）DLL。
   - 区分“顶层 `.pyd` 文件缺失”与“其依赖 DLL 缺失”。仅在常规证据不足时使用现有的可信依赖分析工具；不要自动安装诊断软件。

4. **安装不完整、文件损坏或版本混杂**
   - 在重装之前，先检查 `pip check`、包元数据及文件完整性。
   - 当同一包的多个版本文件共存、安装曾被中断，或文件/哈希与可信 wheel 不一致时，应怀疑存在混杂安装。
   - 仅在排查完选定解释器、兼容性、依赖运行时和安全事件后再执行重装。除非依赖本身需要变更，否则保留项目清单和锁文件不变。

5. **Mark-of-the-Web 或 Windows 安全策略拦截**
   - 在不做任何修改的情况下，检查目标 wheel、压缩包、`.pyd` 或 DLL 的备用数据流（alternate data stream）与签名：

     ```powershell
     Get-Item -LiteralPath 'C:\path\module.pyd' -Stream * -ErrorAction SilentlyContinue
     Get-Content -LiteralPath 'C:\path\module.pyd' -Stream Zone.Identifier -ErrorAction SilentlyContinue
     Get-AuthenticodeSignature -LiteralPath 'C:\path\module.pyd'
     ```

   - 检查失败时间点前后的相关 Windows 日志。根据启用的安全机制，常用的只读日志来源包括 Code Integrity、AppLocker、Windows Defender 或组织端点安全控制台。将事件中的文件路径、时间戳、规则和处置结果与失败文件进行关联。
   - 将隔离、策略拒绝或应用程序控制拦截视为安全策略结果，而非 Python 依赖损坏的证据。重装同一个 wheel 通常会复现相同失败。

## 按确认的根因修复

- 仅通过选定的项目环境安装缺失的包或兼容的 wheel。
- 通过 `$software-installation` 及其可信来源规则安装所需的原生运行时。
- 仅在环境确实不一致或不兼容时才重建环境；不要把删除健康环境当作第一反应。
- 仅针对来源已验证的单个确切文件或可信下载压缩包，且经用户授权后，才使用 `Unblock-File` 移除 Mark-of-the-Web。适用时应从解除阻止的可信压缩包重新解压，而不是对整个环境批量解除阻止。
- 如果是组织策略或端点防护拦截了文件，应汇报确切组件和证据，交由用户或管理员选择放行规则、经批准的分发版本或合规替代方案。

绝不要作为通用的 Python 排障手段而全局关闭杀毒软件、Smart App Control、AppLocker、Windows Defender Application Control、防火墙、执行策略或相关安全防护。不要递归解除整个项目目录、虚拟环境、Downloads 目录或磁盘分区的阻止状态。

## 验证修复结果

使用确切的解释器重新运行最初的最小导入复现命令，随后运行 `pip check` 以及最初暴露问题的应用命令。确认没有针对该模块生成新的 Code Integrity、AppLocker、Defender 或端点安全事件。汇报最终确认的失败类型、诊断证据、所做变更、使用的解释器以及验证结果。
