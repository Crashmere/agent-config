# 本地 Antigravity Desktop 历史

采集 Antigravity 桌面端对话时遵循以下规则。下文目录结构已在 macOS 上验证（Windows 上数据同样位于 `%USERPROFILE%\.gemini\antigravity\`）；复用此前任务的提取脚本前，请先核查实际文件与 SQLite 表结构。临时草稿与快照须保存在 Git 仓库之外。

## 已验证的数据来源

对话数据位于 `~/.gemini/antigravity/`（Electron 运行时目录 `~/Library/Application Support/Antigravity/` 仅存浏览器/窗口状态，不存聊天历史）：

- `conversation_summaries.db`：
  - `conversation_summaries`：`conversation_id`、`title`、`step_count`、`last_modified_time`、`workspace_uris`、`status`、`source`、`agent_name`、`parent_conversation_id`、`nesting_depth`、`last_user_input_time`、`last_user_input_step_index`。
  - `conversation_parents`：将子 `conversation_id` 映射到 `parent_id`。
  - `conversations_fts`：全文索引（`user_body`、`agent_body`、`last_step_created_at`）。
- `brain/<conversation_id>/.system_generated/logs/transcript_full.jsonl`：完整且未截断的对话步骤 JSONL 日志（`step_index`、`source`、`type`、`status`、`created_at`、`content`、`model`、`input_tokens`、`output_tokens`、`thinking`、`tool_calls`）。优先读取该文件，而非会截断长字段（`truncated_fields`）的 `transcript.jsonl`。
- `conversations/<conversation_id>.db`：按对话拆分的 SQLite WAL 数据库（`trajectory_meta`、`steps`、`gen_metadata`、`executor_metadata`、`parent_references`、`trajectory_metadata_blob`、`battle_mode_infos`），其中 `steps.metadata` 与 `steps.step_payload` 为 protobuf 二进制块（`step_type = 14` 对应用户输入）。

请以只读模式打开 SQLite 数据库（`mode=ro` / `query_only`）；需要对 WAL 数据库制作一致性快照时，应使用 SQLite backup API，而非仅复制主 `.db` 文件。

## 计数与存档规则

1. 区分桌面端对话、CLI 与子代理线程：在已验证结构中，桌面端对话的 `source = ""`（而 CLI 条目的 `source = "CORTEX_TRAJECTORY_SOURCE_CLI"`）。将 `parent_conversation_id != ""` 或 `nesting_depth > 0`（或出现在 `conversation_parents` 中）的子代理/嵌套线程排除在独立用户发送计数之外；它们仅可作为上下文参考。
2. 仅将 `transcript_full.jsonl` 中 `source == "USER_EXPLICIT"` 且 `type == "USER_INPUT"` 的条目计为可恢复的用户发送（`user_message_count`）。不要统计 `SYSTEM` / `SYSTEM_MESSAGE` 通知、`MODEL` / `PLANNER_RESPONSE` 或 `GENERIC` 工具输出步骤。
3. 每条 `USER_INPUT.content` 会在 `<USER_REQUEST>...</USER_REQUEST>` 中包裹用户文本，并附带 `<ADDITIONAL_METADATA>`、`<USER_SETTINGS_CHANGE>` 等注入的系统块。归纳主题时读取 `<USER_REQUEST>`，同时在存档中完整保留原始 `content` 不变。
4. `created_at` 时间戳为 UTC ISO-8601（`...Z`）。先转换为记录的目标时区（例如 `Asia/Shanghai`），再按天分组生成每日快照（`<conversation_id>:YYYY-MM-DD`）。`first_activity_at` / `last_activity_at` 仅保留观测到的消息时间戳（`quality.time = observed_timestamps`，`spans = []`）。
5. 在规范化存档（`archive_conversations.py pack`）中完整保留跨天对话上下文，并通过 `--source-file` 附加 `transcript_full.jsonl`（以及限定范围内的 `.db` 快照或用户提供的文件），不要截断跨多天的线程。
6. 当 `conversation_summaries.db` 中某条记录缺少 `transcript_full.jsonl` 时（例如没有本地 brain/conversation 文件的旧 CLI 摘要），不要静默地将零次发送报为完整历史：若存在 `conversations/<id>.db` 则检查其内容，将 `coverage` 保持为 `partial` 或 `unknown`，并明确记录缺失的日志。
7. 打开中的活跃桌面对话会持续增长；若当天对话仍在进行，可将草稿标为 `partial`，若当前可用材料已审阅完成则可标为 `final`，后续使用相同的 `source` 与 `external_id` 通过 `--upsert` 更新。
