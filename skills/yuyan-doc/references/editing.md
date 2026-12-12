# 读取、编写与精准编辑

下文中的 `YUYAN_DOC` 同入口说明，`work_dir` 表示本次任务的专用临时目录；实际执行时请将示例 ID 替换为真实查询结果。整个任务期间保持 `--server`/`YUYAN_SERVER` 指向同一实例。

## 读取与定位内容

```sh
work_dir=$(mktemp -d "${TMPDIR:-/tmp}/yuyan-doc.XXXXXX")
node "$YUYAN_DOC" api --path books
node "$YUYAN_DOC" api --path 'search?q=部署'
node "$YUYAN_DOC" read --doc 42 --scope outline --out "$work_dir/before.json"
node "$YUYAN_DOC" read --doc 42 --scope section --path 3
node "$YUYAN_DOC" read --doc 42 --scope keyword --keyword 超时
node "$YUYAN_DOC" read --doc 42 --scope node --path 3/0
```

- 默认 `full` 返回完整原生 JSON；`outline` 返回所有标题及其路径；`keyword` 执行不区分大小写的字面匹配，最多返回 30 条命中并标记是否截断。
- `node` 路径是从根节点起的 `content` 数组下标，例如 `3/0` 表示 `doc.content[3].content[0]`，根节点路径为空字符串 `""`。返回的节点哈希可作为补丁的额外 `expect` 校验值。
- `section` 仅接受顶级标题路径，范围从该标题起直至下一个同级或更高级标题之前（不含后者）。对于容器内的嵌套标题，应使用 `node` 读取其外层容器，不要假定它是顶级标题。
- 无论屏幕输出哪种 `scope`，`--out` 始终写入完整快照；每次输出请使用新路径。读取结果包含 `revision`，准备补丁时确保与快照一致。
- `--format markdown` 仅适用于整篇阅读，复杂格式可能夹带 HTML。不要去掉其中的转义，也不要把这份阅读输出当作无损编辑快照。

## 创建文档

先查询知识库与父节点。未指定目标位置时根据当前任务上下文推断；仅当存在多个合理目标时才向用户确认。标题是独立字段，正文中不必重复写 H1。

```sh
node "$YUYAN_DOC" create --book 1 --parent 10 --title '部署指南' --input "$work_dir/article.md" --format markdown --out "$work_dir/created.json"
node "$YUYAN_DOC" create --book 1 --title '资料分组' --kind group
node "$YUYAN_DOC" create --book 1 --title '新周记' --template TEMPLATE_ID
node "$YUYAN_DOC" create --book 1 --template TEMPLATE_ID --work-month 2026-12
```

`create` 内置转换与格式校验；不传输入时创建空文档。同时指定 `--template` 与 `--work-month YYYY-MM` 时，`--title` 可省略，默认采用模板生成的工作月标题（如 `2026年12月`）。目录分组（`group`）仅有标题，不接受正文。仅在需要提前查看转换后的 JSON 或排查格式错误时单独运行 `validate --input article.md --format markdown --out article.json`；它在本地解析而不访问服务，并非每次创建的前置步骤。Markdown 中的图片必须先上传并引用 `/assets/...`；`[[名称]]` 必须先解析为真实文档链接。转换器若报告降级或未解析粗体，会阻断写入——先处理诊断信息，确属 Markdown 无法表达的格式再改用原生 JSON。

## Markdown 粗体检查

项目转换器已支持 `**标签：**正文` 等中文标点边界。诸如 `**重点 **` 内部多余空格、缺少闭合 `**`，以及正文公式里的单个 `*` 被误配对为斜体/粗体，属于不同问题。转换器会依据语法树中的原始文本位置报告残留的未转义 `**`。`fromMarkdown`、`validate` 与 `create --format markdown` 会返回带行列号的 `conversion_error`，并在应用写入前终止。

- 对照原稿修正工作副本。例如将 `**重点 **` 改为 `**重点** `；乘号转义为 `\*` 以保留字面含义，或把完整公式放进行内代码；缺少闭合标记时先确认原意加粗范围再补齐，不要盲目在段尾塞一个 `**`。
- 若本意就是展示 Markdown 语法，请用代码块或 `\*\*字面\*\*`。检查会跳过代码、公式、HTML、链接 URL 与已转义星号，并非每个 `**` 都是错误。原生 JSON 不会自动解释或删除字面星号。
- 修复已保存文档中的残留标记时，先回溯原始导入材料核实，再重读最新快照，仅 `replace` 受影响段落，保留其他 mark、媒体与链接。不要拿已经转义过的 Markdown 导出稿冒充原稿，也不要整篇重导覆盖后续编辑。
- 批量修复应先在隔离实例验证，保存前跑 `edit --dry-run`。利用结果快照检查已确认的残留标记是否消除且乘号与代码保持完好。仅当修复实际显示问题时抽查对应阅读章节，不要重下整个知识库。

这些诊断属于共享转换器；本技能直接复用项目实现，绝不另抄一套 Markdown 解析规则。较早的 `migrate-strong` 只处理严格规则与中文标点规则之间的差异，无法修复上述源语法问题。

## 迁移语义与截图处理

当迁移任务涉及保留版式、减少截图或修复原编辑器样式时，除了结构校验外还须对照原稿核查以下要点——仅凭转换或保存成功不足以代表完成。

- **区分代码与文本强调。** 作者在 Typora 等编辑器中常借行内代码的颜色来强调普通文本。先结合上下文列出候选片段，确认语义后将这类 `code` 改为 `textColor`（如品红 `#d63384`），同时保留粗体、链接等其他 mark。切勿因为包含中文就全局去除 `code`：SQL、命令、标识符、文件路径、公式、语法占位符与查询结果里的中文字符串依然可能是真正的代码。
- **拆分混合内容。** 例如“自增字段 itemnumber”，应只给说明文字上色，保留 `itemnumber` 为 `code`；参数赋值后的中文解释亦然。保留文本本身、代码空格与顺序。不要修改全站行内代码 CSS 来迁就个别素材，也不要把在 `code` 上叠加颜色当作已转成普通文本。
- **审视混合截图。** 不要简单地把图片二分为“纯文字”或“整张保留”。检查说明段落加示意图、SQL 编辑区加执行计划、表格加图形等混合内容。对照原图将可分离部分还原为正文、原生表格或代码块；OCR 仅作辅助，务必核对符号、列对齐与代码。图形内必要的标注、箭头与图例应保留。
- **按目的决定裁剪方式。** 当用户要求去除已提取文字或缩减上传内容时，对工作副本做物理裁剪、`upload` 后替换媒体引用，并保留原图供对照。仅在阅读局部展示或互补拆分时复用 `crop` 属性。新图应使用真实像素尺寸填写 `sourceWidth`/`sourceHeight`，设置合理的显示宽度与 `height:null` 以防拉伸或过度放大，且裁剪框内不要残留图外的 SQL 碎片。
- **核对完整性。** 批量修复前维护一份分类、转录与裁剪边界清单，再针对原始快照做精准修改。合并同一章节的修改以减少重复保存。确认改色未打乱文本顺序、真正代码、表格或链接，且已提取的文字不再在图片中重复出现。返回 `verified:true` 后，复用结果快照仅对本次改动的配色与图片比例做必要的定向视觉检查。

## 补丁格式

将 JSON 写入独立的补丁文件。`operations` 会按顺序作用于前一步的结果，插入或删除节点后需相应调整后续下标；对互不重叠的位置从后往前编辑往往更省心。所有操作最终会随同版本号一次性保存。

```json
{
  "operations": [
    {"op":"text","path":"1/0","text":"修改后的文字"},
    {"op":"attrs","path":"2","attrs":{"textAlign":"center"}},
    {"op":"splice","path":"","index":4,"deleteCount":0,"nodes":[
      {"type":"paragraph","content":[{"type":"text","text":"新增段落"}]}
    ]}
  ]
}
```

| 操作 | 字段 | 含义 |
|---|---|---|
| `text` | `path`, `text` | 替换一个文本节点的完整非空文本并保留其 marks；删除空文本应对父节点用 `splice` |
| `attrs` | `path`, `attrs` | 合并节点属性；在定义允许时将某属性设为 `null` 可恢复默认值 |
| `replace` | `path`, `node` | 替换单个完整节点；调整文本 marks 并保留其他 marks 时使用此操作。替换根路径会重写整篇文档，必须明确符合用户目标 |
| `splice` | `path`, `index`, `deleteCount`, `nodes` | 在目标容器的 `content` 中插入、删除或替换连续子节点；`nodes` 可为空数组 |

任意操作均可附带 `expect`（读取时返回的节点哈希），在执行前校验目标节点是否一致。需要修改标题时，在顶层添加 `"title":"新标题"`，且仍需保留 `operations:[]`。不要用裸 `PATCH` 改名来绕过这里的版本保护。

```sh
# 批量改写、整篇替换或结构重组前先预览；普通文字修改可直接 edit。
node "$YUYAN_DOC" edit --snapshot "$work_dir/before.json" --patch "$work_dir/patch.json" --dry-run
node "$YUYAN_DOC" edit --snapshot "$work_dir/before.json" --patch "$work_dir/patch.json" --out "$work_dir/after.json"
```

复用旧快照会触发冲突，下一轮编辑应基于最新的 `after.json`。未引起实质变更的补丁不会写入也不会递增 `revision`。图片属于行内节点，普通正文中必须放在 `paragraph` 内；表格、代码块、附件、日历与分栏属于块级节点。每个日历在 `attrs` 中独立保存自身事件，详见 [文档日历](format.md#文档日历)。所有容器都必须保留最小合法结构，例如折叠块即便标题为空也必须同时包含标题与正文子节点。

创建或编辑前，脚本会校验所有图片与附件 URL 可访问。`edit` 通过 `baseRevision` 与 `sessionRevision` 保护原文，保存后回读比对标题与完整正文，并请求记录结果快照。成功会返回 `verified:true`，代理无需再发一轮请求重复核对。若写入成功但后续步骤失败，会返回回执（`writeReceipt`）；如果仅仅是记录结果快照失败，核查当前正文后直接调用 `api --method POST --path docs/42/snapshot`，无需重提正文。仅在排查快照失败或用户索要历史时单独读取历史列表。

## 日历字符串传输

使用本地转换器处理剪贴板字符串，不要自行复制逻辑或手工拼接格式。

```sh
node "$YUYAN_DOC" calendar --input calendar-node.json --format string --out calendar.txt
node "$YUYAN_DOC" calendar --input calendar.txt --format json --out imported-calendar.json
```

JSON 输入/输出是单个 `calendar` 节点，而非完整文档快照。提取时，从最新文档快照中按内容路径取出该日历节点；导入时，将解码得到的节点用于该路径的 `replace`，或用 `splice` 插入新的独立组件，同时保留周边文档不变。剪贴板格式导入后会展开日历、不携带折叠状态；常规 JSON/HTML 编辑与导出则保留可选的 `attrs.collapsed`。重命名或折叠现有日历块只需在最新快照补丁中修改 `attrs.title` 或 `attrs.collapsed`。使用最新快照执行普通 `edit` 即可正常走冲突保护与回读校验。在用户要求的范围内直接应用合法字符串，无需额外增加预览或确认；遇到非法输入时，向用户汇报解码器报错并请其提供修正文本。单纯格式转换绝不会写入文档。

## 校验与停止条件

| 场景 | 必须检查项与停止条件 |
| --- | --- |
| 普通新建、措辞修改、润色、改代码或修改既有表格内容 | 提交前核对内容与用户要求；`create`/`edit` 返回 `ok:true, verified:true` 即交付，不追加全文/历史读取或打开阅读页 |
| 用户要求完整导入、指定字数、批量重组或跨文档链接 | 利用输入文件与 `--out` 快照核查一次完整性、字数、顺序或链接目标；涉及目录树改动时再读一次受影响的目录树。无新问题即停止 |
| 本次改动引入/修改了需要渲染才能判断的布局，或用户明确要求排版验收 | 优先用已保存快照运行 [本地预览](preview.md)，仅检查受影响章节与所需视口；修复后仅复查受影响部分。线上访问行为请在真实页面核查 |
| 出现报错、409、`writeReceipt`、写入结果未确认或发现实际缺陷 | 依据报错与具体问题重读、修复并复验；绝不拿停止规则掩盖未完成工作 |

`--out` 快照已经包含脚本回读得到的完整结果，追加内容核对时优先直接读取它，不要重复下载正文。仅仅为了图安心而反复 GET、逐张下载图片算哈希、逐个打开链接、导出再重导、查历史列表或跑项目往返测试，均不属于常规文档交付步骤。仅当用户明确要求逐字节媒体完整性或整库迁移验收时，才针对该要求执行一次定向核验。

视觉检查能发现 JSON 一致性无法排除的排版问题，但须有明确目的（如刚导入图片在窄屏上的比例、刚调整过的合并单元格表格）。`preview` 不会拉取远端正文或写入生产，而是复用本地媒体并按需补拉缺失图片；附件仅按卡片检查。`checksPassed` 仅说明自动检查未发现渲染错误，仍需目视审阅与本次任务相关的截图。可选检查失败时最多做一次基于证据的修正/重试，随后披露视觉尚未验证并交付已保存内容；不要转向搭代理、装浏览器或调试项目运行时。对于用户明确要求的视觉验收未完成或已知排版缺陷，必须如实报告，不得声称全面通过。

## 媒体与导出

```sh
node "$YUYAN_DOC" upload --input ./diagram.png --kind image
node "$YUYAN_DOC" upload --input ./report.pdf --kind attachment --timeout 0
node "$YUYAN_DOC" download --src /attachments/CONTENT_ID --out "$work_dir/report.pdf" --timeout 0
node "$YUYAN_DOC" export --doc 42 --out "$work_dir/export"
```

`upload` 返回媒体元数据与可直接插入的原生节点。图片可附加 `caption`、`shadow`、`crop`、`placement` 等属性，详见格式参考文档。工具以流式方式上传文件；图片上限 25 MiB，工具不对附件大小设限。重命名附件仅改当前节点的 `name`，不改存储对象。不存在“下载并执行附件”的工作流。

`export` 导出当前单篇文档的 Markdown/HTML、原生 JSON 以及实际引用的文件（包含仅被文本链接引用的站内媒体）。Markdown 中的站内媒体链接会替换为本地文件路径，外链保持原样且不下载，文档链接保留为可用网页链接。输出目录必须尚不存在；失败时目录中可能只有残缺文件，不可当作完整导出，应换新目录重试。单篇导出不包含子文档、历史版本、模板库与数据库；整库导出或一致性备份请使用 Yuyan 项目既有工具与 `server-operations`。

绘图请先在本地用 `drawing` 生成并审查。`upload --kind drawing` 返回完整块节点供 `create`/`edit` 插入，详见 [可编辑绘图](drawing.md)。绘图内文字由场景派生，无法用 `text` 操作修改；调整说明、宽度或对齐请用 `attrs`。`export` 也会列出绘图包及其依赖图片；重新导入时务必保持绘图包与依赖图片位于同一目录。

## 格式校验

`schema --node tableCell` 等命令直接从当前 Yuyan 检出读取属性定义与默认值。`validate` 检查 Tiptap 父子结构、未知属性与常见属性取值，不执行任意 HTML、代码或公式。结构合法并不代表表格跨行列、图示语义或排版符合用户意图，请按 [校验与停止条件](#校验与停止条件) 核对受影响内容；文档中已有复杂块本身并不构成扩大到全篇排版验收的理由。

所有写入最终都会经过服务端校验。遇到不兼容或媒体已被垃圾回收时如实报告原因；切勿为了通过校验而删除不理解的属性或把复杂容器降级成纯文本。
