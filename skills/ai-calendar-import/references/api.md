# AICalendar API 与客户端

权威服务契约：[API 文档](https://github.com/Crashmere/AICalendar/blob/main/docs/API.md)、[JSON Schema](https://github.com/Crashmere/AICalendar/blob/main/api/import.schema.json) 以及 [合成示例](https://github.com/Crashmere/AICalendar/blob/main/api/import-example.json)。本地已有仓库检出时请直接阅读本地文件；服务端的 `/api/v1/` 与 `/ingest/v1/` 提供一致的导入与存档接口。

## 零配置连接方式

`scripts/import_records.py` 与 `scripts/archive_conversations.py` 仅依赖 Python 标准库，默认通过**单条持久 SSH stdio 桥接**连接远端主机的回环地址 `127.0.0.1:18086`（`/aicalendar/api/v1/`），复用本机已有 SSH 密钥鉴权，无需本地 `client.json`、明文导入令牌文件或 NAS CA 证书，且在 SSH 密钥设置 `no-port-forwarding` 时依然可用。

| 参数 / 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `--ssh <host>` / `AICALENDAR_SSH_HOST` | `nas` | 局域网默认直连 `nas`；外出不在局域网时可传 `--ssh vps`（复用 `reverse-tunnel@vps` 转发的 `127.0.0.1:18086`） |
| `--direct-url <url>` / `AICALENDAR_DIRECT_URL` | 未设置 | 在 `nas` 本机或本地开发实例上直接请求 HTTP/HTTPS，例如 `http://127.0.0.1:18086/aicalendar` |
| `--remote-port <port>` / `AICALENDAR_REMOTE_PORT` | `18086` | 远端回环监听端口 |
| `--origin <origin>` | 自动推导 | 写入请求附带的 `Origin` 头（默认按 `ssh -G <host>` 的主机名推导为 `https://<hostname>`，`vps` 附带 `:8443`） |

示例：

```sh
python3 scripts/import_records.py status
python3 scripts/import_records.py --ssh vps status
python3 scripts/archive_conversations.py submit --plan /private/task/archive-plan.json
python3 scripts/import_records.py submit --plan /private/task/plan.json
```

开始导入前，先通过选定目标检查 `status`。发生连接失败时停止导入，保留已有本地材料与固定计划，不要自动切换主机。

浏览器端与公网/局域网 Nginx 网关上的 ServerPortal Cookie 鉴权，以及独立 `/ingest/v1/` Bearer 令牌接口保持原样，不受本客户端 SSH 桥接方式影响。主机角色与隧道拓扑见 [服务器运维主机文档](../../server-operations/references/hosts.md)。

## 固定计划

`prepare` 会为本次任务生成固定请求：默认每批最多 200 条记录，并在请求体体积上限以下留出余量。`--upsert` 会先读取已有记录版本。计划中包含目标标识（如 `ssh://nas:18086/aicalendar`）、内容摘要、稳定幂等键与全部批次；覆盖度声明放在最后，仅在前面所有记录批次成功后提交。

活动计划与存档计划均记录 `base_url`；客户端会拒绝目标与当前连接参数不一致的计划。若需更换连接目标（例如从 `--ssh nas` 改为 `--ssh vps`），应从审阅后的源材料重新生成新计划，同时保持原有 `source` 与 `external_id` 不变，并尊重同一 `nas` 服务上已提交的数据。

`preview` 不写入业务数据；存在冲突时会输出完整 JSON 并返回退出码 `2`，普通错误返回 `1`。`submit` 会逐批重新预览、提交并回读回执；若中途失败，保留原计划并再次提交同一计划即可续传。服务端按 `source + external_id` 去重，并通过幂等键防止网络重试导致重复写入。

重放一个此前已成功的旧计划时，当前记录可能已被后续批次更新。客户端会根据回执区分版本：与回执版本一致的记录会逐条核对并计入 `verified_records`；更高版本会列在 `superseded_records` 中，并返回 `committed=true, exact_current=false`。这说明原提交已成功且当前已有更新写入，而非网络失败——不要因此反复重试或覆盖新版本。若出现记录缺失、版本回退或同版本内容不一致，客户端仍会报错退出。

不同请求不得共用同一个幂等键。对已有记录的并发更新可能导致旧计划冲突；此时应回读最新版本与差异，再依据用户目标准备新输入与新计划。不要擅自覆盖用户在网页端的展示修改，也不要降低已确认计数。

JSON 文件中的数值代表当前完整快照的值。如果某条记录之前已确认 6 次发送，新材料确认是 8 次，则应提交 8，不要相加写成 14。

`source_label` 是用户提供的可选来源标签，最多 80 个字符，允许中文与空格，日历与存档页都会展示。保持 `source` 与 `external_id` 稳定；重命名标签应通过新计划执行 upsert，而不改动 `source` 或累加计数。当输入省略 `source_label` 时，`prepare --upsert` 会保留已有标签；提供非空值时则使用新标签。日历搜索参数 `q` 会检索来源标签，参数 `tag` 可精确匹配来源标签。

## 常见错误

| 错误 | 处理方式 |
| --- | --- |
| SSH 连接失败 | 检查本机 `~/.ssh/config` 与 `nas`/`vps` 连通性；不要自动切换主机，待目标可达后用原计划续传 |
| 400 | 对照运行中服务的 Schema 修正字段、时间范围或质量说明 |
| 403 | 写入请求的 `Origin` 头不在服务端 `AICALENDAR_ALLOWED_ORIGINS` 中，检查主机名或传入正确的 `--origin` |
| 409 | 逐条阅读原因，区分版本变化、旧快照、计数下降与幂等键复用 |
| 计划摘要/目标不匹配 | 不要手动篡改计划绕过校验；请从审阅后的输入重新生成新计划 |

服务端按事务提交每个批次；若某批次冲突，该批次不会写入任何数据，但此前已成功的批次保持已提交状态。客户端回读除了检查批次状态，还会比对实际记录的日期、计数、主题与标签。
