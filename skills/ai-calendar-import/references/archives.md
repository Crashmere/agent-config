# 完整对话存档

## 数据与范围

为每个对话保存不可变快照，并通过 `source + conversation_id` 与每日记录关联；对话内容增长时保存新快照并保留旧快照。相同内容的重复上传会自动去重；绝不覆盖已完成的快照。不要用摘要替代消息正文、代码或工具结果。规范化格式为 UTF-8 JSONL + gzip；超长消息分段保存而不截断。原始源文件按字节原样保留并校验 SHA-256。权威服务端 Schema 为 AICalendar 的 `api/archive.schema.json`，不要复制到本技能中。

日历计数依然只统计实际用户发送；存档总消息数包含 AI、工具、系统内容与其他事件，二者语义不同。隐藏日历摘要不会删除对应的完整存档。

完整保留用户指定的导出材料，包括随附的图片、音频、附件文件与未知字段。若材料中仅含 URL、本地路径或临时资源 ID，请保留引用并说明未提供原始文件；不要擅自读取对话之外的本地文件或抓取外部链接。Trae 提取器默认保留完整的 rollout 与历史投影，不会自动读取日志中提到的附件路径、其他项目文件或独立子代理数据库。其 `coverage` 为 `partial`，表示本地可获取材料的快照，无法证明平台历史从未丢失。

## Trae 导入

`extract_trae.py` 默认生成 `archives/index.json`。对其中的每一份存档依次执行：

```sh
python3 scripts/archive_conversations.py prepare --archive /private/task/archives/THREAD.jsonl.gz --out /private/task/archive-plan.json
python3 scripts/archive_conversations.py submit --plan /private/task/archive-plan.json
```

上述命令默认通过 `ssh nas` stdio 桥接直连 `nas` 回环端口，无需配置文件或令牌。开始前先用 `import_records.py status` 检查连通性，连接失败则停止。外出不在局域网时，可在存档和摘要命令的子命令前都加上 `--ssh vps`。每份固定计划都必须与准备时使用的目标一致，详见 [API 与客户端](api.md)。

超大的 Trae 对话会自动拆分为有序分卷，`archives/index.json` 会包含全部分卷。第一卷沿用原对话 ID，后续分卷追加 `-volume-NNN`。每一卷都会附带一个 `reassembly.json` 源文件，记录有序消息分卷、原始源文件名、字节长度、SHA-256 哈希以及精确的源文件分片顺序。按顺序读取消息分卷，并按序拼接每个原始文件的分片以校验原始 SHA-256。在导入日历摘要前，必须先上传并校验索引中的每一个分卷。上传中断后不要重新执行提取，应复用已有存档与固定上传计划。

务必先完成存档导入，再导入日历摘要；两个步骤各自独立可续传，因此不要声称两个 API 之间存在原子批次提交。Trae 提取支持 `--source-label "Trae · 工作电脑"`；通用 `pack` 命令也接受同名参数以覆盖显示的来源标签。重命名标签时稳定的 `source` 保持不变。如果存档成功而摘要导入失败，请保留存档与原摘要计划；发生局域网故障时立即停止，待原已授权入口恢复可达后继续提交原计划。

标签保存在服务端清单（manifest）中。当 gzip 内容不变、仅修改清单中的 `source_label` 并重新生成计划执行 `prepare`/`submit` 时，服务端会更新显示标签而不创建新快照。不要为改标签而手动编辑已有固定计划或改写原始导出文件。省略或留空标签会保留服务端现有值。日历记录的标签需通过摘要 upsert 单独同步；两套 API 互不修改对方。网页端存档列表支持按标签关键词筛选。

## 其他平台

由外部代理将导出转换为本地规范化 JSON，包含：`source`、`conversation_id`、`title`、`coverage`、`note`、`messages`，以及可选的 `source_label`（用户提供的来源标签）。`messages` 中每条记录包含稳定 `id`、`role`、`at`（带时区或 `null`）、`content`（未改动的文本或结构）与 `attributes`（可选轻量元数据，如原始模型或工具名）。`role` 取值为 `user`、`assistant`、`tool`、`system`、`developer` 或 `unknown`。保留消息顺序、空消息与原始语种，不要把多轮对话折叠为摘要。转换格式无法表达的字段必须继续保留在原始导出文件中。

规范化 `content` 中的结构化值会转为 JSON 文本以便展示；精确的原始类型与平台未知字段则按字节原样保存在源文件中。无论内部临时快照文件名如何，都应单独保留原始文件名。

```sh
python3 scripts/archive_conversations.py pack --file /private/task/conversation.json --source-file /private/export.json --source-file /private/attachment.png --out /private/task/conversation.jsonl.gz
```

规范化输入文件本身也会作为原始材料一并保存。多次传入 `--source-file` 可附加更多文件；打包时会先复制出固定快照，后续上传严格使用这些精确字节。单个存档的上限为压缩后 128 MiB / 解压后 512 MiB；超出限制时必须明确报错，拆分为连续分卷并在 `note` 中写明范围。不要丢弃超限内容或声称已完成。

## 可靠上传与取回

`prepare` 会锁定目标地址、文件路径、整体 SHA-256 与分片列表；`submit` 仅上传缺失的 384 KiB 分片，随后请求服务端校验 gzip、规范化消息顺序、原始材料分片以及每个源文件的 SHA-256。只有完整校验通过后才允许浏览。最后下载服务端实际存储的字节流并比对整体哈希与长度。对已完成存档重试原计划会返回 `replay`，不会产生副本。

发生网络故障时保留文件与计划并停止导入，不要自动切换主机。待同一目标恢复可达后，执行相同的 `submit` 即可续传。遇到 400/409 响应时检查具体报错，切勿通过篡改哈希、丢弃分片或减少计数来绕过校验。返回 503 表示服务端尚未启用存档扩展，须先完成维护再重试。

使用 `GET /ingest/v1/archives?source=...&offset=0&limit=100` 分批回读清单，每页最多 100 条。当前 API 始终返回等于 `offset` 加上当前页条数的 `next_offset`，不会用 `null` 标记尾页。当当前页为空或条数少于请求的 `limit` 时停止翻页；否则继续使用返回的 `next_offset`。核对所有快照 ID、提交状态、清单哈希与对话关联；不要把修订后的快照重复计为新对话。

网页端的“聊天存档”视图支持按快照浏览消息并下载 `.jsonl.gz`。完整解包还原可执行：

```sh
python3 scripts/archive_conversations.py unpack --archive /private/download.jsonl.gz --out /private/new-directory
```

输出包含重组长消息后的 `messages.jsonl`、逐个还原的 `original-NNN.bin` 源文件以及映射文件名/类型/哈希的 `sources.json`；每个原始文件都会经过校验。输出目录必须尚不存在。不要依据源文件名写出任意路径。服务端不提供自动清理完整存档或删除原文的接口。

上传保存的是 NAS 上的在线状态，并不等同于独立备份。当前 AICalendar 原生 SQLite 备份包含完整数据库：活动记录、批注、导入审计、完整对话清单、原始材料分片、消息索引以及未完成上传。仅有数据库快照并不包含应用程序、私有配置、主机身份或维护客户端凭据。请参照服务端的 [运维文档](https://github.com/Crashmere/AICalendar/blob/main/docs/OPERATIONS.md) 与 [外置 T7 备份指南](../../server-operations/references/backup.md)，在已校验的外部存储上手动制作完整压缩恢复集；NAS 常规备份不包含内部兜底或自动计划。

维护侧的原始文件、明文导入令牌与未完成上传计划属于独立材料，请妥善保留以便继续访问和断点续传，或在代理执行外部备份时显式纳入。不要仅因为上传成功就删除本地原始文件。
