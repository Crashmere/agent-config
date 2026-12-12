# Comfy CLI 操作

本参考整合了官方 [comfy-cli 技能系列](https://github.com/Comfy-Org/comfy-cli/tree/main/comfy_cli/skills) 中的关键契约，审阅版本为 1.18.0 与 1.21.0。命令示例遵循 1.21.0 资料。遇到版本差异时，以当前已安装命令的 `--help`、`comfy --json discover` 及实时 schema 为准，不要仅为对齐示例而升级安装。特别注意：较新接口使用 `model` 而非旧版 `models`，且默认隐藏已弃用节点。

## 执行前选定后端

路由优先级为：`--where` > `COMFY_WHERE` > 生效的 `comfy.yaml` 项目中的 `defaults.where` > 持久化的 `comfy set-default --where` > 自动检测。存在云端凭据时，自动检测可能选中 cloud。仅限本地的任务应显式指定 `--where local`，不要默认本地 CLI 就等于本地执行。

`COMFY_LOCAL_URL` 指定本地服务地址，而非后端类型。其优先级为：命令级 `--host`/`--port` > `COMFY_LOCAL_URL` > CLI 托管后台服务 > `127.0.0.1:8188`。在不提取密钥的前提下检查解析后的工作区与凭据状态：

```bash
comfy --json env
comfy --json which
comfy --json cloud whoami
comfy --json cloud status
```

云端认证优先使用活跃的 OAuth 会话，其次是 `COMFY_CLOUD_API_KEY`，再次是已存储密钥。设置密钥不会覆盖活跃会话；`cloud whoami` 会指出当前生效方式与基础 URL。更换凭据请使用 CLI 的 login/logout 流程，不要把 token 上传到第三方解码器。

当 `cloud status` 返回 `balance_confirmed: false` 时，空余额表示未知而非零。在汇报资金或选择付费任务前，先阅读其解释性的 `message`。

## 发现能力与解析结果

使用 `comfy --json discover` 获取命令树、输出 schema 与错误码。常规命令返回包含 `ok`、`command`、`version`、`where`、`data` 与 `error` 的统一信封。阅读 `error.code`、`hint` 与 `details`；提示中的建议命令仍须符合用户授权范围与实际故障原因。

```bash
comfy --json nodes ls --produces IMAGE --limit 10
comfy --json nodes search 'checkpoint loader'
comfy --json nodes show KSampler
comfy --json model list-folders
comfy --json model list-folder checkpoints
comfy --json templates ls --type image --limit 10
```

- `nodes show` 展示目标服务器的精确节点类、输入类型、输出以及枚举选项。本地与云端目录可能不同。无服务器时，支持离线模式的发现命令可接收 `--input object_info.json`。
- `data.close_match: true` 表示未找到实际匹配项，只返回了相似名称。非空结果行本身不代表请求的节点类确实存在。
- `data.total` 可能大于 `--limit` 返回的行数。节点行的 `is_api_node` 用于区分合作方 API 节点；云端上的开源权重节点依然会消耗云端算力。
- `data.stale: true` 或 `object_info_stale` 警告表示 schema 来自缓存。`nodes refresh` 刷新的是注解信息，而不是实时 `object_info` schema。
- 可选的 `data.knowledge` 或 `knowledge pick` 结果属于推荐信息，不是可执行目录。缺少该字段或返回 `zero_hit` 不代表某能力不受支持。实时 schema 优先级高于缓存说明文字，且不应仅因排名替换用户明确指定的模型。
- 使用 `knowledge pick --check-local` 时，缺失模型与 `available_locally: false` 标识安装缺口。缺失或失败的 `local_check` 不能证明替代方案可运行。`templates check` 可在下载前识别所需文件。

对于提供商直调接口，`generate list --json` 与 `generate schema <alias> --json` 展示别名和参数 schema。成功的 `generate <alias> --json` 调用可能直接返回原始提供商响应而非普通信封；`generate upload --json` 返回签名 URL 结构。不要解析排版表格，也不要假设所有成功响应都包含 `data.prompt_id`。

## 提交、追踪与收集结果

先按 [workflows.md](workflows.md) 校验工作流，再选择一种等待方式：

```bash
comfy --json run --workflow workflow.json --where local
comfy --json jobs watch <prompt_id> --where local
comfy --json download <prompt_id> --where local
```

`run` 默认异步执行，返回 prompt id 与状态文件路径。`jobs watch` 附着监听该任务；`run --wait` 则是同步替代方式。监听断开或等待中断不会取消服务端执行。重新提交前，先执行 `jobs status <prompt_id>` 并尝试重新附着。

`jobs ls` 的范围限定在当前解析出的后端；`jobs ls --all` 包含跨目标追踪的全部任务。对于一批彼此独立的任务，使用 `jobs wait <id>...`，不要手写 sleep 轮询循环。`jobs watch` 仅在成功完成时返回成功；下载或启动下游阶段前，先检查失败/取消等终态结果。优先按 `outputs_by_node` 与 `outputs_by_item` 定位产物，而非依赖输出数组顺序。

在审阅的 CLI 版本中，`run --timeout` 限制的是进度事件之间的静默间隔，而非总运行时长。若用户需要墙钟时间上限，请使用受支持的超时控制（如 `jobs watch --max-wait`）或有界批量等待。

`generate` 是独立的提供商调用接口，不是工作流任务。它通常在内部等待完成；刻意异步调用时使用该接口对应的 `resume` 命令。`generate --emit-workflow` 可在不执行生成的情况下产出合作方节点工作流，便于把一次性原型沉淀为可复用资产。

合作方节点工作流运行使用 `--allow-spend`，提供商 `generate` 调用使用 `--yes`。非交互调用可能因 `spend_consent_required` 失败。仅对用户实际批准的消费传递该参数，绝不得为了消除报错而修改持久化授权设置。CLI 接受参数本身也不代表云端算力免费。

## 按失败类别恢复

| 证据 | 恰当的下一步 |
| --- | --- |
| `server_not_running` | 检查 `env` 与 `which`；若启动在任务范围内，启动目标本地安装。 |
| `cloud_not_configured` / 提交前 `cloud_unauthorized` | 检查活跃会话与基础 URL，然后走授权登录流程。 |
| 终态云端任务在执行中途报 `transient_auth` | 这是服务端合作方 token 故障，未必是 CLI 登录问题。确认任务确已失败后，可在已批准的消费/重试范围内考虑重提一次。 |
| `prompt_rejected` | 阅读 `details.node_errors`；核对精确节点类、加载器选项、必填输入与图连线。 |
| `workflow_invalid_json` | 检查保存的文件是否确为 JSON，而非 HTML 下载错误页。 |
| `workflow_not_api_format` / `conversion_error` | 使用目标 schema 执行 UI 到 API 转换，或从 ComfyUI 直接导出 API 格式。 |
| `cql_no_graph` | 恢复目标连通性，或提供有效的离线 `object_info.json`。 |
| `ws_timeout` / `ws_disconnected` | 查询现有任务并重新附着；服务端可能仍在执行。 |
| `cloud_timeout` | 重新提交前先检查现有任务；静默超时不代表执行已结束。 |
| 返回带 XML 鉴权文本的 HTTP 错误 | 核对基础 URL 与路由；云端 ComfyUI 端点位于 `/api/` 下，其他路径可能落入 CDN 兜底响应。 |

排队中任务检查队列位置；运行中任务将无进度时长与当前节点预期耗时对比；终态失败任务阅读错误详情与服务端日志。涉及模型/后端故障或“看似成功实则损坏”的图像，见 [troubleshooting.md](troubleshooting.md)。

如果专门在本地 `comfy-agent` 内运行，请遵守其暴露的路径/主机权限工具与用户审批通道。仅记录请求并不授予访问权限，聊天中的口头同意也不能替代该应用的技术审批机制。其沙箱规则属于该应用专属约束，并非所有编码代理的通用规则。
