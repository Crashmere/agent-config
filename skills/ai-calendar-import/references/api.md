# AICalendar API 与客户端

权威服务契约：[API 文档](https://github.com/Crashmere/AICalendar/blob/main/docs/API.md)、[JSON Schema](https://github.com/Crashmere/AICalendar/blob/main/api/import.schema.json) 以及 [合成示例](https://github.com/Crashmere/AICalendar/blob/main/api/import-example.json)。本地已有仓库检出时请直接阅读本地文件；完成配置后可 GET `/ingest/v1/schema` 查看当前运行版本。

## 私有配置

默认配置路径为 `~/.config/aicalendar/client.json`，指向直连 `nas` 局域网 443 端口 HTTPS。配置文件与令牌文件的权限都必须为 `0600`：

```json
{
  "base_url": "https://YOUR_NAS_LAN_IPV4/aicalendar",
  "token_file": "/private/path/import-token",
  "ca_file": "/private/path/nas-local-ca.crt"
}
```

不要将地址或密钥写入代码仓库。令牌必须从文件读取，禁止出现在命令行、URL、对话内容或环境日志中。未传 `--via-vps` 时，客户端仅接受指向 RFC1918 字面 IPv4 局域网地址的 HTTPS（本地回环演示除外）。对局域网请求，客户端会禁用环境变量代理并禁止重定向，以防凭据和上传内容被转发至其他入口。

维护中的所有私有配置均引用同一个现有 `token_file`；切换入口无需复制或轮换导入令牌。

| 配置文件 | 入口 | 用途 |
| --- | --- | --- |
| `client.json` | 局域网 `nas` HTTPS 443 | 所有服务请求与新建计划的默认配置 |
| `client-nas.json` | 局域网 `nas` HTTPS 443 | 供已有绑定 NAS 的计划使用的显式局域网配置 |
| `client-vps.json` | 主 `vps` HTTPS 8443 | 仅在用户明确要求经由 VPS 上传并携带 `--via-vps` 时使用 |
| `client-ali.json` | 兼容 `ali` HTTPS 443 | 保留的旧配置；不在本局域网/VPS 导入流程的授权路由范围内 |

可选字段 `ca_file` 用于将公开的 NAS 本地 CA 加载到 Python 的已校验 TLS 上下文中。该公开证书并非机密，无需 `0600` 权限；切勿使用 CA 私钥。配置此文件后，默认命令即可使用局域网 HTTPS，而无需依赖浏览器信任库。若省略 `ca_file`，则沿用 Python 默认 TLS 信任链（包括仅作用于单条命令的 `SSL_CERT_FILE`）。对于未配置 `ca_file` 的旧局域网配置文件，可执行：

```sh
SSL_CERT_FILE="$HOME/ali/nas-local-ca.crt" \
  python3 scripts/import_records.py --config "$HOME/.config/aicalendar/client-nas.json" status
```

获得明确授权经由 VPS 上传时，请使用独立的私有配置：目标为主公网 IPv4 的 8443 端口入口、引用现有 `token_file`，且不设 NAS `ca_file`。当传入 `--via-vps` 且省略 `--config` 时，两个脚本都会自动选用 `~/.config/aicalendar/client-vps.json`。自定义 VPS 配置的 `base_url` 必须与该主配置完全一致；仅传 `--config` 永远不会授权公网请求。

```sh
python3 scripts/import_records.py --via-vps status
python3 scripts/archive_conversations.py --via-vps submit --plan /private/task/vps-archive-plan.json
python3 scripts/import_records.py --via-vps submit --plan /private/task/vps-plan.json
```

开始导入前，先通过选定路由检查 `status`。发生局域网连接失败时直接停止，不得自动重试，也不得回退到 VPS、ALI、隧道或环境变量代理。每个客户端在发送首个上传请求体之前还会做一次 8 秒的只读探测，不会为每个存档分片重复探测。VPS 请求失败同样不会改变选定路由，仅在该明确授权路由内执行有界重试。

公网 VPS 与兼容 ALI 入口使用常规公网证书信任链。三个入口均指向 NAS 上的同一份在线 AICalendar 状态，但路由存在并不代表已授权用于导入。已冻结的原 ALI 部署是独立的迁移点回退方案，并非兼容客户端请求的目标。主机角色与恢复边界见 [服务器运维主机文档](../../server-operations/references/hosts.md)。

导入凭据权限仅限于 `/ingest/v1/`：Schema 查询、批次预览/提交、批次列表/回执、规范化记录查询，以及完整对话存档的分片导入、查询与下载。该凭据无法编辑网页端批注、使用日历摘要导出、删除数据、管理门户设备或读取其他应用。下载完整存档不同于日历摘要导出，详见 [archives.md](archives.md)。

## 固定计划

`prepare` 会为本次任务生成固定请求：默认每批最多 200 条记录，并在请求体体积上限以下留出余量。`--upsert` 会先读取已有记录版本。计划中包含目标地址、内容摘要、稳定幂等键与全部批次；覆盖度声明放在最后，仅在前面所有记录批次成功后提交。

活动计划与存档计划均记录精确的 `base_url`（包含端口与应用前缀）；客户端会拒绝目标地址与当前配置不一致的计划。每次预览、提交或重试都必须使用对应的已授权路由。既有绑定 VPS 的计划需要明确 VPS 授权与 `--via-vps`；既有绑定 ALI 的计划予以保留，但不属于本局域网/VPS 工作流的授权范围。请保留原计划及其摘要；更换默认入口并不授权改写计划目标或改走公网路由。若确需更换目标地址，应从审阅后的源材料重新生成新计划，同时保持原有 ID 不变，并尊重同一 NAS 服务上已提交的数据。

`preview` 不写入业务数据；存在冲突时会输出完整 JSON 并返回退出码 `2`，普通错误返回 `1`。`submit` 会逐批重新预览、提交并回读回执；若中途失败，保留原计划并再次提交同一计划即可续传。服务端按 `source + external_id` 去重，并通过幂等键防止网络重试导致重复写入。

重放一个此前已成功的旧计划时，当前记录可能已被后续批次更新。客户端会根据回执区分版本：与回执版本一致的记录会逐条核对并计入 `verified_records`；更高版本会列在 `superseded_records` 中，并返回 `committed=true, exact_current=false`。这说明原提交已成功且当前已有更新写入，而非网络失败——不要因此反复重试或覆盖新版本。若出现记录缺失、版本回退或同版本内容不一致，客户端仍会报错退出。

不同请求不得共用同一个幂等键。对已有记录的并发更新可能导致旧计划冲突；此时应回读最新版本与差异，再依据用户目标准备新输入与新计划。不要擅自覆盖用户在网页端的展示修改，也不要降低已确认计数。

JSON 文件中的数值代表当前完整快照的值。如果某条记录之前已确认 6 次发送，新材料确认是 8 次，则应提交 8，不要相加写成 14。

`source_label` 是用户提供的可选来源标签，最多 80 个字符，允许中文与空格，日历与存档页都会展示。保持 `source` 与 `external_id` 稳定；重命名标签应通过新计划执行 upsert，而不改动 `source` 或累加计数。当输入省略 `source_label` 时，`prepare --upsert` 会保留已有标签；提供非空值时则使用新标签。日历搜索参数 `q` 会检索来源标签，参数 `tag` 可精确匹配来源标签。

## 常见错误

| 错误 | 处理方式 |
| --- | --- |
| 401 | 检查私有配置与当前有效令牌；不要尝试门户 Cookie 或关闭鉴权 |
| 400 | 对照运行中服务的 Schema 修正字段、时间范围或质量说明 |
| 409 | 逐条阅读原因，区分版本变化、旧快照、计数下降与幂等键复用 |
| 网络故障 | 局域网故障时立即停止，不自动重试、不回退公网；待已授权路由恢复可达后，续传原计划并核对回执与回读 |
| 计划摘要/目标不匹配 | 不要手动篡改计划绕过校验；请从审阅后的输入重新生成新计划 |

服务端按事务提交每个批次；若某批次冲突，该批次不会写入任何数据，但此前已成功的批次保持已提交状态。客户端回读除了检查批次状态，还会比对实际记录的日期、计数、主题与标签。
