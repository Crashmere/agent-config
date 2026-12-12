# 工作流编写与复用

涉及图构建、UI/API 格式转换、可复用源以及并发画布编辑时使用本参考。CLI 版本与能力发现约定见 [cli.md](cli.md)。

## 区分两种格式

编辑格式（UI 格式）工作流包含 `nodes`、`links`、控件值，以及可能的子图定义。API 提示词将节点 ID 映射到 `class_type` 与 `inputs`，连线表示为 `[source_node_id, output_index]`。两者都可能内嵌在生成的 PNG 中，但彼此不可直接互换。

CLI 在客户端借助目标服务的 `object_info` 将 UI 工作流转为 API 格式，不能假设服务端提供转换接口。正式提交前先预览并校验：

```bash
comfy run --workflow workflow.json --where local --print-prompt
comfy --json workflow validate --workflow api.json --where local
```

`--print-prompt` 只生成图而不提交。schema 校验只检查结构、类型与枚举值，不验证模型完整性、加速器兼容性或图像质量。Comfy 开发者平台的 `deploy run` 明确要求 API 格式；常规 `run` 在目标节点目录可用时支持自动转换。

## 按编辑场景选择表示形式

| 任务 | 推荐表示形式 |
| --- | --- |
| 对现有工作流做小幅数值修改 | 先通过 `workflow slots` 发现槽位，再使用 `set-slot` 或 `vary`。 |
| 可复用工作流或实时画布变更 | 带类型的结构化操作与参数化配方（recipe），使用 `workflow apply` / `capture`。 |
| 既有无头 fragment/blueprint 项目 | 保留其源码并用 `compose` 重新编译；该旧路径输出的是 API 产物，不是可合并的画布操作。 |
| 简单独立且无复用需求的 API 提示词 | 直接编辑 JSON 即可；保持连线完整并针对实际目标校验。 |

模板提供的是可运行的连线与控件值，不是通用模型推荐。获取匹配模板后，先检查其槽位与节点 schema，再选择模型文件或调整参数。当用户正在并发编辑画布时，避免整份重新生成工作流文档。

标量修改时，槽位地址由节点 ID 加输入名组成，而非显示标题。子图内部可能使用 `<instance>/<inner>.<input>`，直接复制 CLI 实际报告的地址。`workflow vary` 按位置拉链（zip）配对槽位列表并要求长度一致，不会做笛卡尔积。

## 结构化操作与配方

`add-node`、`connect`、`set-widget`、`delete-node` 与 `apply` 会对照 `object_info` 校验常规编辑并返回可重放操作序列。使用别名批量组织关联改动，无需猜测新分配的随机 ID：

```json
[
  {"op": "add_node", "class_type": "CheckpointLoaderSimple", "as": "checkpoint"},
  {"op": "add_node", "class_type": "KSampler", "as": "sampler"},
  {"op": "connect", "from": "checkpoint.MODEL", "to": "sampler.model"},
  {"op": "set_widget", "node": "sampler", "widget": "steps", "value": 30}
]
```

```bash
comfy --json workflow apply draft.json --ops ops.json --where local
```

上例仅演示一批编辑操作，并非完整生图工作流。通过 `data.aliases` 与 `data.ops` 识别新建内容，不要假设节点 ID 是连续小整数。控件地址使用名称，连接槽位则可使用 schema 名称或索引。`workflow slots` 只列出控件，不含所有连接插槽。

操作对象携带标识与排序信息（`op_id`、`actor`、`base_version`、`stamp`），供支持合并的消费方使用；整文档 `compose` 结果不具备等价的操作语义。`insert-workflow` 是特殊的仅发射（emit-only）操作：CLI 只校验 JSON 形态，语义校验与 ID 重映射由服务端应用器执行，因此发射成功并不证明插入已被接受。

`delete-node` 删除图中的节点；`workflow delete` 删除账号中保存的云端工作流。操作前务必确认删除对象。

需要复用时，捕获一个可运行的工作流，并将应参数化的控件抽成命名参数：

```bash
comfy --json workflow capture draft.json --name portrait --param 6.text=positive --param 3.seed=seed -o portrait.recipe.json --where local
comfy --json workflow apply next.json --ops portrait.recipe.json --param positive='a fox' --param seed=42 --where local
```

上方数字地址仅作示例，实际使用前先查询真实地址。当配方中的 `${parameter}` 占位符占据整个字段值时，会保留标量类型。缺少必填参数、传入未知参数或类型错误均会报错。捕获过程可能会省略未参数化的默认控件值，也会跳过纯画布装饰、折叠 reroute/get/set 连线并提升原始值。捕获得到的可执行配方不是对每条注释或画布排版的视觉级无损往返。

在旧式 fragment 项目中，尽量用 `decompose` 从可运行工作流提取片段：它会保留有效控件类型与连线，同时提升加载器、输出与标量参数。修改片段与蓝图后再重新 `compose`；不要直接修补编译产物而让可复用源码失步。新建画布原生复用资产时优先使用 recipe。

## 模型与复合输入连线

从选定目标发现模型文件名，并在加载器的实时枚举选项中确认。LoRA 输出的已修改 `MODEL` 接往采样器，已修改 `CLIP` 同时接往正向与负向文本编码器。把模型家族、latent 构建与 VAE 作为连通整体一并核对。

动态下拉（dynamic combo）schema 可能呈现空选项，因为其选项在运行时解析。查看当前提供商模板及所选选项的 schema，不要径直判定该输入不受支持。API 输入使用扁平点分键（如 `model.resolution`），而非任意嵌套对象。自动扩展输入（autogrow）要求为每条连接提供单独的扁平键（如 `images.image0`、`images.image1`），裸 `images` 连线可能无效。遵循 schema 的 `wire_as` 形式，并保留枚举类型（包括字符串形式的数字选项）。

## 项目资产与多阶段任务

CLI 的 `project/1` 约定包含 `comfy.yaml`、`assets/`、`fragments/`、`blueprints/`、`outputs/` 以及机器管理的 `.comfy/` 状态目录。仅在需要引入该约定时运行 `project init`，检查既有项目时运行 `project status`。最终输出保存在持久的项目目录中，避免遗失在临时存储里。

`assets push` 上传变更后的资产，并将其哈希、服务端文件名与后端记录到 `.comfy/assets.lock.json`。目标为云端时它属于外部文件传输，授权前先检查待传文件。旧式蓝图中的整值引用如下：

| 整值引用 | 含义 |
| --- | --- |
| `$alias.output` | 上一步骤的输出连接。 |
| `$item.field` | `foreach` 条目的标量或输入。 |
| `$asset.relative/path` | 通过锁条目解析的已推送资产。 |
| `$var.name` | 来自项目 `vars` 映射的标量。 |

这些引用不会在普通文本中间插值。资产变动可能引发 `asset_stale`，未推送会引发 `asset_not_pushed`；有计划地完成传输后再重新编译。保持 `.comfy/` 日志与锁文件由工具自动管理；仅针对它们未涵盖的决策（如退回某个镜头或更换标准参考图）补充人工决策记录。

若多阶段可共享加载器、参考图与服务端内输出且无需中途审片，合并为同一张图；当需要中间审批、跨后端运行、显存隔离或独立重试时，拆分为独立任务。仅靠图结构或 CLI 特性本身并不保证多 GPU 并行执行。

做变体批量生成时，使用受支持的 recipe `foreach` 或既有蓝图机制。旧版 `compose` 分块会返回 `written[]` 与 `out: null`，应读取实际返回路径。始终按 `outputs_by_item` 或节点 ID 匹配输出，切勿依赖数组顺序。当独立故障恢复与人工审片很重要时，有意识地拆分付费视频镜头，并对已提交 ID 使用等待命令，不要自建第二套轮询调度器。
