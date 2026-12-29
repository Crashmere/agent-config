# 仓库维护流程

当改动涉及仓库文档、校验、本机客户端发现、Git 提交或 GitHub 同步时，阅读本参考文档。

## 准备与文档更新

1. 检查 Git 状态、当前分支与远程配置、`AGENTS.md`、`README.md`、受影响的 Skill 以及相关本机链接。工作区干净且本地分支落后于远程时，仅执行 fast-forward 拉取（`git pull --ff-only`）。
2. 当 Skill 新增、重命名、删除或核心用途发生实质变化时更新 `README.md`。保持现有精简中文清单风格，每项只链接到 `./skills/<skill-name>/SKILL.md`，不列出附属参考文档、脚本、测试或元数据文件。
3. 仅在确实需要稳定的路由规则或安全边界时，调整 `AGENTS.md` 中的对应表述。

## 按比例校验

1. 运行 `python3 scripts/audit-repo.py`（Windows 无 `python3` 时用 `uv run --no-project python scripts/audit-repo.py`，仅依赖标准库），一次性检查 frontmatter 合法性、描述元数据预算、`agents/openai.yaml`、`README.md` 清单对齐、失效的本地 Markdown 链接、未被索引的 `references/*.md`、`skills/` 下的孤立目录以及客户端链接（POSIX 环境调用 `sync-skill-links.sh`，Windows/无 `bash` 环境自动启用内置 Python 链接核查）。按需结合可用的 `skill-creator` 校验器、定向脚本运行及 `git diff --check`。
2. 仅在涉及共享基础设施、跨 Skill 行为、高风险变更，或定向检查不足以建立信心时扩大校验范围。默认不重跑无关的端到端流程。
3. 不要为了可选的大范围验证而安装缺失依赖、重建不可用环境或改动仓库。使用当前可用的定向检查，并如实说明未验证的关键区域。

## 检查共享 Skill 元数据预算

1. 仅在新增、删除、重命名个人 Skill，或修改 frontmatter `description` 时执行本节。仅改动 Skill 正文、参考文档、脚本、Agent 指令或项目文档时不运行本检查。
2. 一次性统计所有启用中的个人 Skill frontmatter 描述长度（不只看本次修改的文件），然后运行 `traecli debug prompt-input 'skill budget probe'` 并检查渲染出的 `### Available skills` 目录。单条描述通常控制在 160 字符以内，总量控制在 2,400 字符以内；确认修改后的目录项已生效。结果未变且通过后不要重复探测。
3. 仅当独立命令输出显示截断，或有具体理由怀疑当前会话缓存了旧元数据时，才开启新的 TUI 会话并检查其最新的 `traex_core_skills::render` 日志。独立调试命令不会把结果写入 `traecli-tui.log`。
4. 如果仍然存在截断，保留关键路由词并再次精简用户自有描述。仅对确实闲置或冗余的能力，考虑使用当前 TRAE 版本支持的 `name` 或绝对 `path` 选择器在 `[[skills.config]]` 中设置 `enabled = false`。
5. 切勿编辑已安装的系统 Skill、插件缓存、安装器管理的 Skill 或其他第三方元数据来换取预算。若所有 Skill 仍在列表中、且有用的第三方来源占用了大部分固定预算，保留这些能力并如实汇报测得的限制，不必为了“零警告”而强行裁剪。

## 让 Skill 可被客户端发现

1. 新增、重命名或删除 Skill 后，在 Skill 目录运行 `scripts/sync-skill-links.sh`。默认模式只汇报缺失、冲突和过期链接，不做修改。
2. 审阅报告后，运行 `scripts/sync-skill-links.sh --apply` 为受支持的客户端创建缺失链接（审阅因重命名或删除产生的过期链接后，可加 `--prune-stale` 清理）。脚本会自动创建客户端 `skills` 目录，绝不覆盖已有路径，且只清理指向本仓库的过期符号链接。冲突需显式处理。
3. 再次运行只读报告模式，确认至少 Trae 和 Codex 能正确解析仓库拥有的 `SKILL.md`。

Antigravity App 的全局 Skill 目录是 `~/.gemini/config/skills/`，同步脚本同样管理该路径。App 仅在工作区向上追溯至仓库根目录的范围内发现 `.agents/skills/`；仅靠 `~/.agents/skills/` 无法为其他路径的项目提供全局发现。请以本仓库作为唯一数据源，并将每个个人 Skill 链接到 App 的全局目录。可通过 App 的 **Customizations > Installed** 视图或其 `/` 命令菜单确认加载的名称。App 会在每轮对话前重新读取 Skill，并在打开自定义视图时刷新列表。检查其他 Antigravity 形态或版本时，在改动链接前先对照[官方发现文档](https://antigravity.google/docs/customization-discovery/)确认路径；旧版 IDE 路径可能与 App 不同。

## 保持全局指令联通

1. 维护仓库根目录的 `AGENTS.md` 后，先运行 `scripts/sync-skill-links.sh --instructions-only`，再运行 `scripts/sync-skill-links.sh --instructions-only --apply` 补齐缺失的指令链接。这些链接将 Trae 的 `~/.trae/AGENTS.md` 与 Codex 的 `~/.codex/AGENTS.md` 指向共享仓库文件，后续编辑自动生效无需复制。
2. 显式处理报告中的冲突；脚本会保留已有文件和链接。重新运行只读模式，并在可用时通过客户端提示词检查确认共享指令已加载。
3. Cursor 的全局 User Rules 属于客户端托管设置，独立于其 Skill 目录。通过规则要求在开始任务前读取并遵循 `~/agent-config/AGENTS.md`，修改该集成时在 Cursor 中验证当前 User Rules。保持这种“读取源文件”的规则，不要维护第二份指令副本。不要仅凭 `~/.cursor/skills` 或 `~/.agents/skills` 链接推断全局指令已加载。

## 提交与汇报

1. 审阅最终 diff，保留无关改动。
2. 当任务包含完成或维护本仓库时，提交范围聚焦的 commit 并推送当前分支：
   - 防止 HTTPS 推送时凭据助手非交互挂起：禁用交互提示（`GIT_TERMINAL_PROMPT=0` 和 `GCM_INTERACTIVE=never`）并设置较短超时，不要让缓慢或卡死的 HTTPS 推送一直等待。
   - 若 HTTPS `origin` 推送卡顿、超时或认证失败，立即取消并测试 GitHub SSH（`ssh -T -o BatchMode=yes -o ConnectTimeout=5 git@github.com`）；SSH 认证通过时，直接推送至 `git@github.com:<owner>/<repo>.git`，并在 HTTPS 不可达时通过 SSH 更新远程跟踪引用（`git fetch git@github.com:<owner>/<repo>.git <branch>:refs/remotes/origin/<branch>`），不要再用 `git fetch origin`。
   - 验证本地 `HEAD` 与远程分支一致。
3. 在非 `nas` 主机推送后，如果可通过 SSH 连通 `nas`（`ssh -o BatchMode=yes -o ConnectTimeout=3 nas`），在 `nas` 上执行 `git -C /root/agent-config pull --ff-only origin main` 同步 `/root/agent-config`（若新增、重命名或删除了 Skill，同时在 `nas` 上运行 `bash /root/agent-config/skills/personal-skill-management/scripts/sync-skill-links.sh --apply --prune-stale`）。如果 `nas` 不可达或其工作区不干净，跳过同步但不视为失败，并在汇报中说明。
4. 汇报内容应包括：修改的 Skill 路径、文档或路由更新、执行的定向校验、有意义的未验证区域、commit 哈希、推送结果以及仍需用户处理的事项。
