# 本地 Codex 与 Cursor 历史

采集本地对话时遵循以下针对不同来源的规则。下文目录结构已在 macOS 上验证；复用此前任务的私有提取脚本前，请先核查实际表结构。转换代码与真实材料须保存在 Git 仓库之外，执行前务必替换硬编码的任务目录和日期。

## Codex

数据位于 `CODEX_HOME`（未设置时默认为 `~/.codex`）：

- `state_5.sqlite`：线程标识、来源、标题与 rollout 路径。
- `thread_history_1.sqlite`：实际的 `thread_items.userMessage` 投影与轮次元数据。
- `sessions/**/rollout-*.jsonl`：完整消息、多模态内容、工具事件、系统上下文与压缩事件。
- `history.jsonl`：补充性的用户输入历史；若投影已代表该次发送，不得重复累加计数。

请以只读模式并开启 `query_only` 打开 SQLite；使用只读事务或 SQLite backup 获取一致性快照。转换前先对观测到的 rollout 字节流制作快照（包含尚未写完的尾行）。在源元数据中保留原始路径/文件名，而非新建的任务临时快照路径：仅仅更换暂存路径不应导致每次导入都生成不同的对话快照。

从交互式线程中统计可恢复的用户消息投影。在已验证结构中，这类线程的 `source` 为 `cli`；子代理来源是结构化 JSON，并非另一个用户账号。遇到其他 `source` 值时请逐一核查，不要默认全都属于交互式线程。AGENTS 指令、环境消息、技能内容、工具输出与自动续跑均不计为独立用户发送。

当 rollout 消息包含图片时，优先通过原始轮次标识与未改动的原始用户文本将其与投影匹配。投影时间戳与 rollout 的 `create_time` 之间可能存在略大于 2 毫秒的偏差，因此僵化的 2 毫秒断言并不足够；应保留两份原始记录并校验身份，而不是放宽模糊合并把相邻消息混为一谈。内嵌图片数据与结构化内容应原样保留，不要跟随外部图片路径。日历计数以投影为准，而不是按匹配到的 rollout 条目数计算。

将请求时间窗口内所有包含投影发送的交互式线程与最终选出的对话逐一核对。仅扫描 `sessions` 目录可能会漏掉 rollout 已缺失的线程；应保留仍可恢复的投影并说明日志缺失。修订元数据在不同版本中有所差异：已验证的 Codex 投影状态表中并没有 `has_revision_controls` 列，相关时应直接检查实际的回退事件，不要照搬 Trae 的表结构。

沿用既定的单日 ID 格式（例如 `conversation_id:YYYY-MM-DD`），并在存档中保留日期窗口之外的完整对话上下文。

## Cursor

已验证的数据来源：

- macOS：`~/Library/Application Support/Cursor/User/globalStorage/state.vscdb`；Windows：`%APPDATA%\Cursor\User\globalStorage\state.vscdb`（含 `composerHeaders`、`composerData:*`、`bubbleId:*` 以及被引用的 `agentKv:blob:*` 数据）。
- `~/.cursor/projects/*/agent-transcripts/**/*.jsonl`：主线程及关联子代理的对话记录。

请使用只读 SQLite 事务。按字节原样保留所选数据库原始值、完整的原始 transcript 以及限定范围内的引用内容。不要导出无关的应用凭据或项目文件。关联子代理可提供存档上下文，但不增加用户发送数。

Cursor 的活跃分支头与关联 composer 可能会在同一个存档中产生重复的 bubble ID。打包或分卷前须检查规范化 ID 的唯一性：保留首次出现的 ID，后续重复条目按出现顺序添加确定性后缀，并在 `attributes` 中保留原始 ID。保留原始行与消息顺序。存档中的去重后缀不计为新的独立用户发送。

仅统计真实用户 bubble，排除草稿与自动模拟消息。请结合当前数据解读模拟标志，仅凭标志本身不足以证明消息是自动生成的。保留稳定的 bubble/server 标识以区分真实重复发送与分支重放；文本相同但属于不同原始发送的消息不得合并。

务必审计请求窗口内主 transcript 中显式的 `user_query` 条目，包括那些具有非草稿 header 但缺少用户 bubble 或 `fullConversationHeadersOnly` 为空的对话。即使 SQLite 正文缺失，真实发送仍可能仅保存在 transcript 中。请补齐其每日记录与存档，不要把空消息投影当成空历史。复用既定的 `source` 与对话 ID，不要新建命名空间。

在增加计数前，先将 transcript 中的发送与 SQLite 表示进行比对。重复的时间戳/文本块可能是重放上下文，但分钟级精度的时间戳本身不足以区分全部重复：须结合来源标识、主投影或逐条人工复核确认是否重复。排除纯时间戳消息、可用子代理说明以及自动完成指令，但原始材料中应全部保留。按日历时区分组前，先解析 transcript 时间戳中显式的 UTC 偏移，不要默认其他地区记录的历史都是 UTC+8。若只能确定日期而无确切发送时间，使用 `quality.time=date_only` 并将首末时间置为 `null`，不要借用 composer 创建时间充当精确发送时间。

将新提取的计数与历史记录对账，尤其是此前通过 transcript 补充过的记录。绝不要因为主数据库里仍然缺少这些消息就调低已确认计数。当无法确定是否存在已删除或未同步历史时，来源 `coverage` 仍保持 `partial`；但当前可用的单日材料仍可整理完毕并标记为 `final`。
