---
name: ai-calendar-import
description: "将 AI 使用历史导入或补录至 AICalendar，涵盖 TraeX 日志、用户导出文件、预览与回读核验。"
---

# AICalendar 导入

将服务端视为规范化记录的存储与展示层。原始材料的解析与转换在本地完成；服务端无需连接任何 AI 平台。

## 边界与权威来源

- 服务源码与 API 契约：`Crashmere/AICalendar`，通常位于 `~/ali/AICalendar`。请先阅读 [API 与客户端](references/api.md) 和 [完整对话存档](references/archives.md)。权威 JSON Schema 为服务端的 `api/import.schema.json` 与 `api/archive.schema.json`；不要在本技能中保留独立副本。
- 读取 TraeX / traecli 时，请同时阅读 [Trae 历史](references/trae-history.md)；读取本地 Codex 或 Cursor 时，请阅读 [Codex 与 Cursor 历史](references/codex-cursor-history.md)；读取本地 Antigravity Desktop 时，请阅读 [Antigravity 历史](references/antigravity-history.md)；读取 ChatGPT 网页导出时，请阅读 [ChatGPT 导出](references/chatgpt-export.md)。对于其他平台，直接解析提供的文件，保留原始标识与不确定性，不要套用 Trae 格式。
- 仅在用户要求整理时运行。不要向全局 AGENTS 文件、钩子（hooks）、常驻进程或定时任务中添加上报规则。
- 当前代理负责总结标题、摘要与标签；确定性脚本负责提取时间、计数与稳定标识。不要根据主题内容反推次数、耗时或日期。
- 将原始对话、临时 JSON、导入计划与凭据保存在 Git 仓库外的私有目录中。用户要求完整留存对话：默认情况下，每次导入同时将规范化消息与原始导出材料保存到已鉴权的服务端。不要把摘要或少量审阅片段当作完整存档。读取本地文件时仍可能将所选片段带入当前模型上下文；不要将其描述为本地模型推理。

## 连接策略

默认对所有服务请求使用直连 `nas` 局域网 HTTPS，包括覆盖范围查询、完整存档、摘要预览/提交以及回读校验下载。开始导入前，使用与上传相同的配置和路由先执行 `status`。若局域网连接、TLS 校验或鉴权失败，则报告失败并立即停止，保留已有本地材料与固定计划。不要自动重试网络故障、自行选用公网配置、使用 SSH 隧道或环境变量代理，也不要切换到 `vps` 或 `ali`。

仅当用户明确要求通过 `vps` 上传时，在两个上传脚本的子命令前都加上 `--via-vps`。该参数会选用独立的私有配置文件 `client-vps.json`；若同时提供可选的 `--config`，其目标必须指向同一个主 VPS 入口。自定义配置或旧的绑定公网的计划不构成使用公网路由的授权。VPS 失败时同样停止导入，而不是回退到其他入口。配置、本地 CA 信任与固定计划的目标地址规则见 [API 与客户端](references/api.md)。

## 完整工作流

1. **发现本地代理并与服务端状态对齐**：
   - 当用户触发本技能且未限定单一来源或导出文件时，按上述参考文档自动检查所有受支持的本地代理数据目录（`TraeX / traecli`、`Codex`、`Cursor` 与 `Antigravity Desktop`），跳过本地无数据的代理（在最终报告中列出已跳过/无数据的代理）。
   - 先按连接策略运行 `status`，查看服务端已有的 `source` 命名空间及最新覆盖日期。对每个发现的本地代理，将其匹配到服务端已有的 `source`，并通过 `lookup --source <source>`（或已有存档清单）复用先前上传的精确 `source` 与 `source_label`（“沿用之前上传的 agent 名字”），不要凭空编造新名称或新标签。仅当某代理在服务端尚无历史记录且用户未提供标签时，才选择稳定的默认 `source` 与 `source_label`。
   - 保留用户提供的 `source_label` 含义（最多 80 个字符，允许中文和空格）；修改显示标签不得重建 `source` 或 `external_id`。用户指定的日期范围优先；否则按各来源在服务端最近一次成功覆盖的日期起，向前重叠 7 天以纳入迟到记录（首次导入默认最近 7 天）。不要将未知范围当作已经完整覆盖。
2. **按代理分别提取并上传**：对每个发现的代理在其各自的 `source` 与 `source_label` 下分别执行步骤 2–8——绝不把不同代理合并到同一个 `source`。在 `~/.local/state/aicalendar/` 下为每个任务/来源创建独立的私有目录。读取源材料；对于 Trae，使用提取脚本生成候选记录、独立的审阅片段以及完整对话存档（默认开启）。对于涉及的对话，保存当前可获取的全部上下文；日期过滤仅控制日历统计，不要截断跨多天对话的原文。
3. 审阅片段，必要时对单个对话补充只读查询，生成简洁的标题、1–3 句摘要与若干标签。保留 `source_label`，在候选 `records` 中编辑主题字段，并将 `quality.topic` 设为 `agent_summary`。对于长对话，不要仅凭前几条片段就推断整天主题，应扩大该对话的抽样范围或采用更宽泛的标题。逐条核对记录整理进度：当所选材料已全部提取并审阅、不再有待整理工作时，设 `record_state=final`；当仍有补录或审阅未完成时，保持 `partial`。不要直接沿用候选状态，也不要根据来源覆盖度反推记录状态。
4. 确认每条记录都是某一来源单个对话的单日完整快照。`source` 是账号命名空间，`external_id` 必须稳定；重新导入时不得生成随机 ID，也不得把消息数累加到旧值上。原始信息不足时使用 `null`/`unknown`。仅当用户明确要求只要摘要时，才使用 `--summary-only` 跳过原始材料。
5. 按照 `archives.md` 为 `archives/index.json` 中的每一份完整存档生成固定上传计划，提交分片，校验服务端回执，并下载比对哈希。中断后复用原计划，不要重新打包。务必先提交完整存档，再导入日历摘要。保持原文不变，包括未知字段、工具参数/结果、原始多模态结构以及导出中包含的附件文件；不要擅自读取无关本地文件或下载外部链接来填补附件缺失。
6. 先运行本地 `validate`，再运行 `prepare` 生成不可覆盖的固定计划。对于用户希望补全的已有记录，使用 `--upsert` 读取当前版本；普通首次导入使用 `insert_only`。
7. 运行 `preview`，核对 `final` / `partial` 记录数量以及保留待整理状态的具体原因。对已获授权的新导入可直接继续；若存在实质性的覆盖冲突、已确认计数下降、删除或回退，请展示具体差异并在现有授权范围内处理，不要通过改写 ID 绕过去重。
8. 运行 `submit`。脚本会逐批重新预览、幂等提交、核验回执并在最后回读记录。若发生局域网故障，立即停止导入；待同一已授权入口恢复可达后，使用**原计划**续传。不要更改幂等键，也不要跳过失败批次提前提交完整覆盖声明。
9. 汇报完整存档数量、原始材料哈希校验结果、缺失的附件/来源、实际来源与日期范围、新增与更新条数、跳过重试情况、未解决冲突以及数据局限，并提供日历链接。重放（replay）时，回执中的 `inserted` 代表原批次的结果，不要将其表述为本次重试的新增数量。`superseded_records` 表示原计划成功后已有更新版本写入；应说明当前数据已更新，而不要把旧计划当作失败反复提交。

## 命令

以下路径均相对于本技能实际根目录解析。脚本仅依赖 Python 标准库。

```sh
python3 scripts/import_records.py status
python3 scripts/extract_trae.py --from 2026-10-01 --to 2026-10-07 \
  --source-label "Trae · 工作电脑" \
  --out /private/task/draft.json --context-out /private/task/context.json
python3 scripts/import_records.py validate --file /private/task/reviewed.json
python3 scripts/import_records.py prepare --file /private/task/reviewed.json --out /private/task/plan.json
python3 scripts/import_records.py preview --plan /private/task/plan.json
python3 scripts/import_records.py submit --plan /private/task/plan.json
```

`--config /private/client.json` 必须放在子命令之前；默认配置文件为 `~/.config/aicalendar/client.json`，指向直连 NAS 局域网 HTTPS 及对应的公开本地 CA。仅靠 `--config` 不能启用公网访问。若用户明确授权经由 VPS 上传，请在每个联网子命令前加上 `--via-vps`，从 `python3 scripts/import_records.py --via-vps status` 开始。存档计划、摘要计划与回读校验必须走同一路由。`status` 用于查询导入覆盖范围，`lookup --source trae-personal` 用于查询已有记录（包括已隐藏条目和版本号）。

## 记录语义

- `user_message_count` 仅统计可恢复且确实由用户发出的消息，包括执行过程中追加的用户消息；子代理、工具调用、自动续跑与上下文压缩均不计为用户发送。
- 日期、源对话与时区一经确定，不得通过普通 upsert 修改。第一版服务端会自动拦截已确认计数下降或数据质量降级；确需更正时须走受控维护流程。
- `first_activity_at` / `last_activity_at` 可能仅代表消息时间戳；仅有时间戳时使用 `quality.time=observed_timestamps` 与 `spans=[]`。不要用末次时间减去首次时间来估算投入时长。
- 单日内的多段活动区间可写入 `spans`；跨天区间按时区拆分。未知时间填 `null`；未知计数填 `null` 并设置 `quality.count=unknown`。
- `record_state` 表示该条日历记录的整理进度。`final` 表示所选材料的单日快照已整理完成，网页端显示为“已整理”；`partial` 表示本次任务中仍有待整理工作，网页端显示为“记录待补全”。`final` 仍允许后续通过带版本校验的 upsert 补充新材料，并不意味着已拿到全部平台历史。
- `quality.count=observed` 仅表示在所选材料中可直接识别用户发送，不能保证平台保留了全部历史。来源与日期范围的完整性通过 `coverage[].status` 单独声明；不确定时保持 `partial` 或 `unknown`。完整对话快照的 `manifest.coverage` 同样独立于日历 `record_state`。对缺失源图片、缺失消息正文等缺口应保留具体说明；一条将当前可用材料整理完毕的记录可以同时具有 `record_state=final` 与 `partial` 的来源覆盖度。
- 用户在网页端修改的标题、摘要、标签与可见性独立存储；重新导入不得覆盖该展示层。
- 导出包包含 `activities[].record` 与 `activities[].annotation`。重新导入前须显式提取 `record`；恢复批注属于独立操作，不要直接把导出包当作导入请求提交。

若本技能或脚本遇到源格式的实际变化，请先解决当前任务，再通过 `personal-skill-management` 修正本技能；绝不要把旧格式当成空数据并报告成功。
