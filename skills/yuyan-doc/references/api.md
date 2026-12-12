# API 与知识库操作

`api --path` 使用相对于 `/api/` 的路径，默认方法为 `GET`。JSON 请求体通过 `--input file.json` 读取，传 `-` 可从标准输入读取。脚本会自动为 JSON 请求体设置 `Content-Type: application/json`——服务端对缺少该请求头的 JSON 写入返回 `400`，对浏览器跨站写入返回 `403 cross_origin`，自行发起请求时也须遵守同样约束。该命令仅放行下文列出的已知端点。创建与修改文档正文务必通过 `create`/`edit`，不要用通用 API 绕过格式与冲突校验。查询参数值须做 URL 编码，严禁把凭据放进 URL。

## 搜索与关联关系

| GET 路径 | 用途 |
|---|---|
| `books` / `books/ID` | 知识库列表 / 详情 |
| `books/ID/tree` | 有序文档树；节点含 `id`、`kind`、`title`、`children`，`kind` 区分 `doc`/`group`。网页编辑器打开较慢的文档带 `heavy: true`（见下文） |
| `book-groups` | 首页知识库分组与版本号 |
| `recent` / `titles` | 最近文档 / 文档标题索引 |
| `stats` | 全站及各知识库正文字数统计；返回 `{chars: number, bookChars: {[bookId: string]: number}}`，与首页总字数及每张知识库卡片右下角一致 |
| `search?q=关键词` | 服务端全文匹配。空格分隔的所有词项均须出现在标题或正文中（最多取前 10 个不重复词项）；标题命中词项更多者排前。最多返回 50 条，并非无上限分页搜索 |
| `link-targets` | 在线文档与 H1–H6 章节及实际 slug；不含回收站 |
| `docs/ID/preview?heading=slug` | 文档/章节摘要 |
| `docs/ID/backlinks` | 反向链接与来源上下文 |
| `docs/ID/view` | 阅读 HTML、大纲、相邻文档与图片尺寸。`images` 将媒体 ID 映射到原始 `[width, height]`；若存在展示变体，则为 `[width, height, 文件列表]`；若还为 2x 及以上高分屏单独生成了变体，则追加第 4 项 `高分屏文件列表`（此时第 3 项可能为空） |
| `docs/ID/recent-changes?revision=N` | 最近修改的历史基线与摘要；`revision` 可选，详见历史一节 |
| `templates` / `templates/ID` | 模板/片段列表 / 完整内容与预览 |
| `docs/ID/versions` / `versions/ID` | 历史版本列表 / 单条历史记录的原生内容 |
| `versions/ID/view` | 单条历史记录的阅读 HTML 与元数据 |
| `drawings/CONTENT_ID` | 受支持的不可变绘图包、场景、预览图与派生文本 |
| `trash` | 回收站 |
| `attachments/CONTENT_ID/preview?name=文件名` | 媒体预览类型、受限文本预览或压缩包目录列表 |

渲染 HTML 超过 256 KiB 的文档会在阅读页分段加载。网页端还会通过 `docs/ID/view?segments=1`、`docs/ID/segments` 与 `docs/ID/segments/matches` 按版本令牌拉取分段；文档变更或服务重启后旧令牌返回 `409`。脚本始终通过不带参数的 `docs/ID/view` 读取 HTML，该接口永远返回整篇文档。分段文档在阅读页标注最近修改、打印或页内搜索前会先加载完整正文。

编辑负载（正文节点数（含文本节点）+ 字符数 ÷ 100）达到 40,000 的文档，在目录树中会带有 `heavy: true`。网页端打开编辑器前会提示打开可能较慢并建议拆分文档；直接访问 `/docs/ID/edit` 会先重定向至阅读页确认。该限制仅影响网页编辑器，脚本的 `read`/`create`/`edit` 不受限制。规划超长文档时可参考此阈值向用户说明网页编辑成本。

标题拼音由服务端返回并可用于过滤，不要自行引入另一套拼音字典。遇到重名文档时，同时核对知识库与父节点，再返回所选文档的真实链接。

使用 `node "$YUYAN_DOC" api --path stats` 获取全站与各知识库字数。`chars` 为全站总字数；`bookChars` 以知识库 ID 字符串为键，涵盖每一个在线知识库，空知识库为 `0`（例如知识库 ID 12 对应 `bookChars["12"]`）。统计口径与阅读页及目录树一致：每个非空白 Unicode 字符计 1，且只统计当前在线文档正文，不含文档标题、目录分组、回收站中的文档/知识库、历史版本与模板。没有任何知识库时返回 `{chars: 0, bookChars: {}}`。

## 文档树与知识库

| 方法与路径 | 请求体 |
|---|---|
| `POST books` | `name`、`description`、可选 `groupId`；创建知识库并加入指定分组在同一事务内完成 |
| `POST books/ID/to-group` | 源知识库当前 `name`、另一个在线知识库的 `targetBookId`，以及完整的有序在线根节点 ID 列表 `rootIds`（空库传 `[]`）；需传 `--confirm` |
| `PATCH books/ID` | 仅传需要修改的 `name` / `description` 字段 |
| `PUT books/order` | `ids`，完整的知识库顺序列表 |
| `PUT book-groups` | `baseRevision`、`groups: [{id,name,bookIds}]`、可选 `bookOrder`（全部在线知识库的有序 ID）；分组与排序在同一事务内保存 |
| `POST docs/ID/move` | `bookId`、`parentId`（根目录传 `null`）、`index`（目标位置） |
| `POST docs/ID/dissolve` | 目录分组当前 `bookId`、`parentId`（根目录传 `null`）、`childIds`（当前全部在线直接子节点的完整有序 ID；空分组传 `[]`）；需传 `--confirm` |
| `POST docs/ID/extract` | 目录分组当前 `bookId`、显式 `parentId`（根目录传 `null`）、`title`、`childIds`（当前全部在线直接子节点的完整有序 ID；空分组传 `[]`）；需传 `--confirm` |
| `POST docs/batch` | `bookId`、`ids`、`action: copy / move / trash`；`copy`/`move` 还需 `targetBookId` 与 `parentId`；`move` 可选 `index` |

`batch` 单次最多接受 5000 个条目。选中父节点时必须一并包含其全部在线后代节点；请先读取目录树展开选中集合。服务端会对选中的子树去重，并按源目录树顺序排列其根节点（不受提交 ID 顺序影响），随后在单个事务内完成校验与执行。若因目录树变化返回 `409`，请重读后再操作。`copy` 会复制所选结构、重写复制范围内的内部文档链接并共享原始媒体；`move` 保留文档 ID、正文、版本号、历史与内部层级，且禁止把条目移入自身子树。成功后读取一次目标目录树以确认位置与数量。

对 `action: "move"`，可选的 `index` 表示：先把目标父节点下已选中的根节点移除后，在剩余在线子节点中的从 0 开始插入位置；`parentId: null` 表示知识库根目录。服务端会将 `index` 钳制在 `0` 到剩余同级节点数之间，并按源树顺序将选中的根节点整体插入。省略 `index` 时追加到末尾，与移动弹窗行为一致。对 `copy` 或 `trash` 传入 `index` 返回 `400`。网页侧栏在多选模式下支持拖动任意已勾选行在当前知识库内整体移动所选条目，其前插/后插/移入与顶层末尾指示器均与单项拖动一致。

例如，知识库 1 的顶级叶子条目为 `[101,102,103,104]`，以下请求将 102 与 104 一起移至 101 之后，得到 `[101,102,104,103]`：

```sh
printf '%s\n' '{"bookId":1,"ids":[102,104],"action":"move","targetBookId":1,"parentId":null,"index":1}' | \
  node "$YUYAN_DOC" api --method POST --path docs/batch --input -
```

要在指定分组中新建知识库，先读取 `book-groups` 获取目标分组 ID，再 `POST books`，例如 `{"name":"新知识库","description":"","groupId":"目标分组ID"}`。创建与追加分组成员在同一事务内完成，新知识库出现在该分组末尾，无需额外发起移动请求。省略 `groupId` 或传空字符串会创建到“未分组”。传入不存在的非空 `groupId` 会返回 `404` 且不创建记录——此时请先刷新分组并按用户意图处理，不要静默退回未分组。该接口仅向最新配置追加新 ID，保留既有成员与顺序，无需 `baseRevision`；成功归组会递增分组版本号，持有旧版本号的整表分组写入仍会冲突。成功后各读一次 `books` 与 `book-groups`，确认新 ID、所属分组与最终位置。失败时先确认是否已创建再继续，不要自动重试非幂等请求。网页端分组菜单中的“新建知识库”使用同一接口，且在首页创建后会停留在首页，保持滚动位置与分组折叠状态。

要移动知识库并指定其在分组中的位置，先读取 `books` 与 `book-groups`。保留其他分组与回收站中知识库的既有成员关系，只将目标 ID 从旧分组的 `bookIds` 移至新分组；移至“未分组”则从所有分组中移除。`bookIds` 仅决定归属，实际展示顺序由 `books` 返回的全局顺序决定，只改 `bookIds` 数组并不足够。

从全部在线知识库的有序 ID 列表中移除待移动 ID，再将其插到目标卡片之前或之后（放到分组末尾时插在该分组最后一个在线 ID 之后），然后将完整列表作为 `bookOrder` 连同更新后的 `groups` 与原始 `baseRevision` 一起 `PUT`。例如，全局顺序为 `[1,2,3,4]`，把知识库 1 移入含 2 和 3 的分组且排在二者之间，应提交 `bookOrder: [2,1,3,4]`，同时保持知识库 4 的归属不变。目标分组为空时，移入后该分组只有这一项，其在全局列表中的位置不必改动。

`bookOrder` 必须精确包含全部在线知识库（含其他分组与未分组），且不含回收站。缺失、重复、未知或已删除 ID 返回 `400`，旧版本号返回 `409`，成员与顺序不会出现部分保存。省略 `bookOrder` 则保留原有顺序以兼容旧调用。失败后重读并按用户意图重新构造请求，不要套用新版本号强推旧快照。成功后各读一次 `books` 与 `book-groups`，核对归属、组内顺序及其他分组是否完好。网页拖拽会即时预览落点，失败时回滚至已确认状态。

要解散目录分组，先在 `books/ID/tree` 中定位 `kind=group` 节点，再将其当前 `parentId` 与直接 `children` 的精确有序 ID 提交至 `docs/GROUP_ID/dissolve`。服务端在单个事务内用其子节点在原位置替代该分组，保留子分组与文档的内部层级、正文、ID、版本号与历史，仅将清空后的分组移入回收站。已在回收站中的直接子节点也会随之上移至父节点并保持删除状态；后续恢复或永久删除该空分组均不影响已移出的内容。该操作不写正文，无需正文 `baseRevision`。非分组目标或缺少 `childIds` 返回 `400`；知识库、父节点、子节点或顺序不匹配返回 `409`；已删分组或知识库返回 `404`。失败后重读目录树再选，切勿拆成多次移动加删除。在用户明确要求解散后带 `--confirm` 执行，可先用 `--dry-run` 预览。成功后读一次对应知识库目录树，核对替换位置与全部子节点。

要将目录分组提取为知识库，先在 `books/ID/tree` 中定位 `kind=group` 节点，再将其当前 `title`、`parentId`、有序直接子节点 ID 与源 `bookId` 提交至 `docs/GROUP_ID/extract`。服务端在同一事务内以分组名新建知识库、将所有后代归属该库、将直接子节点提升至新库根目录，并仅将清空后的原分组移入回收站。子节点顺序、内部层级、正文、ID、版本号、时间戳与历史全部保留；已删除的后代也会归属到新库并保持删除状态，后续恢复不依赖原分组。恢复原空分组不会撤销提取。空分组也可提取为空知识库；同名知识库不会自动合并或覆盖。

新知识库会自动追加到源知识库所在的首页分组中；若源知识库未分组，新库也未分组，调用方无需传目标 `groupId`。成功返回 `201` 及 `{book, bookGroups}`（新建知识库与文档数，以及已提交的首页分组配置）；存在首页归组时会递增分组版本号。参数无效或目标不是目录分组返回 `400`；名称、源知识库、父节点或在线直接子节点顺序变化返回 `409`；已删分组或源库返回 `404`。任一步失败则整体回滚，切勿拆分为新建库、逐个移动与删除调用。

在用户明确要求提取后使用 `--confirm` 执行，可先用 `--dry-run`。成功后合并各读一次源库与新库目录树、`books` 与 `book-groups`，核对名称、归属、根节点位置与子树。遇到 `409` 重读并按用户意图重新准备；遇到网络故障先核查原分组与新库是否已变化，切勿盲目重试非幂等的提取请求。网页侧栏与目录分组菜单共用“提取为知识库”，确认后会先保存并结束当前编辑会话，再执行提取并打开新库；若刷新失败仍报告提取成功以避免重复创建。

要将知识库转为分组，先读取源 `books/ID` 与 `books/ID/tree`，并确认目标是另一个在线知识库。将源库当前 `name`、有序根节点 ID `rootIds` 与 `targetBookId` 提交至 `books/SOURCE_ID/to-group`。服务端在单个事务内于目标库根目录末尾创建同名分组，并将源库全部文档与分组移入其中；原根节点变为新分组的直接子节点，完整保留内部层级与顺序。原知识库作为空库移入回收站，保留其名称、简介与首页分组归属；恢复该空库不会撤销转换。已删除的文档/分组也会归属到目标库并保持删除状态，日后可在目标库恢复。正文、文档 ID、版本号、时间戳、历史、媒体与链接均保持不变，仅新建分组会生成新的创建快照。空库也可转为空分组，不会与目标库中已有的同名分组自动合并或覆盖。

转换成功返回 `201` 及 `{group: DocMeta, book: targetBook}`。`name`/`rootIds`/目标缺失或无效、或目标与源库相同返回 `400`；源库名或在线根顺序过期返回 `409`；源库或目标缺失/已删返回 `404`。失败则全部回滚，切勿拆分为新建分组、多次移动与删除知识库。在用户明确要求转换后带 `--confirm` 执行，可先 `--dry-run`。成功后读取目标目录树与 `books`/`trash`，核对新分组位置、完整子树及原空库状态。网络故障后先确认是否已转换再重试。网页端的“转为分组…”按首页分组与知识库选择目标，确认后先保存并结束当前编辑，成功后打开新分组；刷新失败仍提示转换成功，若用户已切换页面则不强行跳转。

首页知识库更多菜单仅提供知识库级操作，不含“新建文档”“从模板新建”或“新建目录分组”；知识库内部菜单保留这些入口。知识库菜单中的“移动到”用于选择首页知识库分组，与“转为分组…”属于不同操作。

要从其他知识库移入文档到指定知识库根目录，直接复用 `POST docs/batch`，参数为 `bookId: 源知识库ID`、`ids: 所选节点及其全部在线后代ID`、`action: "move"`、`targetBookId: 目标知识库ID`、`parentId: null`。每次选定一个源知识库，可在其内部跨目录多选。根节点按源树顺序追加到目标库末尾，保留文档 ID、正文、历史、内部链接与子树。网页首页知识库卡片上的“从其他知识库移入”会打开分栏选择器（支持复选框、Command/Ctrl 多选与 Shift 范围选择），API 本身不依赖该界面。成功后各读一次源库与目标库目录树。遇到 `409` 重新选择；非幂等移动失败后先核查结果再继续。

## 模板与片段

```sh
node "$YUYAN_DOC" api --path templates
node "$YUYAN_DOC" api --path 'templates/TEMPLATE_ID?workMonth=2026-12'
node "$YUYAN_DOC" api --method POST --path templates --input "$work_dir/template.json"
node "$YUYAN_DOC" create --book 1 --title '新笔记' --template TEMPLATE_ID
node "$YUYAN_DOC" create --book 1 --template TEMPLATE_ID --work-month 2026-12
```

创建请求体：`{"name":"模板名","kind":"document","content":{"type":"doc","content":[...]}}`。`kind` 取 `document` 或 `snippet`；名称最长 100 字符。文档模板还可配置 `"workMonth":{"enabled":true,"titlePattern":"{YYYY}年{M}月"}`（支持 `{YYYY}`、`{M}`、`{MM}`），以及可选的 `"cleanWorkMonth":true`，用于在从现有月度文档保存模板时剥离临时日历区间与已有 `W1..WN` 条目。从现有文档或选区保存模板时，须保留完整 JSON 与真实媒体引用。片段同样需要合法的 `doc` 根节点，并包含必要的外层表格、分栏或 Callout 容器，不要抽取无法构成完整结构的节点序列。

实例化工作月模板时，请求 `GET templates/ID?workMonth=YYYY-MM`（或在 `create` 中传 `--work-month YYYY-MM`）。服务端会自动配置每个 `calendar` 节点（`grain: "day"`、`workdaysOnly: true`、`workWeeks: true`、按周三归属月计算的 `displayRange` 以及 `periods: []`），重新生成 `W1..WN` 与周一至周五标题，保留周边章节（如 `# TODO`），并返回 `generatedTitle`。若要把模板插入已有文档，先 `GET templates/ID`（可附 `?workMonth=YYYY-MM`），再用 `edit` 将其 `content.content` 通过 `splice` 插入合适容器。模板是独立快照，删除或修改来源文档不会影响模板。

`PATCH templates/ID` 用于更新 `name` 和/或 `workMonth`（启用 `workMonth` 时可附 `"cleanWorkMonth": true`），必须提供 `baseRevision`（冲突返回 `409`）。`DELETE` 同样需要 `baseRevision` 与 `--confirm`。服务端没有原地任意修改模板正文的端点；若要修改模板结构，应新建修订模板，确认替换范围后再删除旧模板。

## 历史与删除

- 阅读页顶栏的“最近修改”开关会将最近一次编辑会话的改动渲染为浅紫背景配虚线缝合线的色块：相邻改动合并成一块，块内发生变动的字符背景更深，浏览器会记住开关状态。这是独立的展示层，并非正文高亮 mark，不会被保存、复制或导出为文档格式。对于删除内容，浏览器会在原位置临时渲染一份带洋红虚线边框的基线副本：整块删除标注“已删除”，局部删除在新版本之前显示标为“修改前”的旧版本并对删去文字加删除线，代码块仅显示被删行。这些副本不可选中，不存在于 `docs/ID/view` HTML、正文 JSON、复制内容与导出结果中，绝不可写回正文。底部悬浮栏的“修改”与“删除”可单独或同时开关，并支持上下跳转及自动展开隐藏内容；精确比对请用“完整差异”。
- `GET docs/ID/recent-changes?revision=N` 为只读接口，返回 `{revision, baseline, summary?}`，其中 `baseline` 为 `{id, revision, title, html}` 或 `null`。优先选用当前会话的“编辑前”/“恢复前”快照；若该会话复用了先前的“编辑结束”“恢复”或“新建”快照作基线，则使用该快照；跳过同一编辑会话内的自动快照。不含会话边界的旧客户端回退到最近一条有差异的快照。若无可用基线则返回 `null`，切勿把整篇文档当作新建。传入的可选 `revision` 若与当前版本不一致会返回 `409`，请重读当前文档。读取基线原生 JSON 请用 `versions/BASELINE_ID`；`html` 仅用于阅读比对，不可写回正文。示例：`node "$YUYAN_DOC" api --path 'docs/123/recent-changes?revision=7'`。
- 正文修改请使用 `edit`。它会在同一事务中把编辑前正文留存到历史；若最新快照已是同版本、同标题、同正文且距过期超过一周的会话边界，则会复用而不重复写入；完成后会追加一条结果快照。历史保留 30 天，不保证始终至少留存一条。`GET versions` 返回的历史 ID 不是文档版本号（`revision`）。
- `POST versions/VERSION_ID/restore` 需在请求体中提交当前文档的 `baseRevision` 并带 `--confirm`。先查看该历史条目的正文与当前版本，确认恢复目标。服务端在同一事务内保留“恢复前”快照。恢复完成后重读文档与历史确认结果。
- `POST docs/ID/snapshot` 用于手动记录当前正文以补救完成阶段失败，并非数据库备份。
- `DELETE docs/ID` 与 `DELETE books/ID` 会移入回收站；`POST` 对应的 `/restore` 可还原。知识库/目录树操作会连带影响下属条目，执行前先查看目录树。
- `DELETE trash/docs/ID` 与 `DELETE trash/books/ID` 执行永久删除，`DELETE trash` 清空回收站。这些操作没有基于历史的撤销保障，必须获得用户明确授权并在工具中传 `--confirm`。
- 回收站还原与历史恢复同样需要 `--confirm`。若用户已明确要求具体操作，不必再次追问；但笼统的“清理一下”不构成清空全部数据的授权。

通用 API 写入会返回服务端响应。随后按任务需要读一次对应的目录树、列表、文档或历史，确认受影响对象后即停止；批量操作应合并核查，不要逐篇反复拉取全文与历史。`create`/`edit` 已在脚本内完成回读比对，查阅本 API 参考并不意味着要再查一遍。`--dry-run` 返回请求计划且不执行写入。网络故障后切勿自动重试 `copy`/`create` 等非幂等操作，先核查是否已生效。

## 绘图与客户端兼容性

`api/meta` 的 `features` 字段中的 `drawing-v1`、`calendar-v1`、`calendar-display-range-v1` 与 `calendar-work-weeks-v1` 分别表示支持绘图、日历、已保存的日历显示范围以及工作周显示。CLI 会在 `X-Yuyan-Features` 请求头中发送这些令牌。若当前文档包含绘图、日历、带 `displayRange` 的日历或 `workWeeks: true` 的日历，缺少对应令牌的客户端在保存或取消编辑时会被拒绝（版本校验依然生效）。编辑带有已保存显示范围或工作周设置的日历前，请刷新旧标签页并更新本地 Yuyan 检出。

发布绘图包请使用 `upload --kind drawing`，不要走通用 API 写入。该命令调用 `POST /api/drawings` 并返回完整 `drawing` 节点。绘图包上限 12 MiB，依赖图片须已存在且类型匹配。`GET drawings/ID` 读取绘图包。媒体下载路径省略 `/api`，用 `download` 配 `/drawings/ID/file` 或 `/drawings/ID/preview`。未知版本不可编辑，但允许保留原文件与服务端校验过的静态预览。详见 [可编辑绘图](drawing.md)。

## 运维与维护边界

本技能不提供数据库迁移、直接 SQL、生产垃圾回收、部署、门户鉴权修改或备份恢复端点，这类任务请交由 `server-operations` 与项目文档处理。在为本技能新增 API 支持前，务必先核查实际路由与契约，再更新本参考文档与脚本白名单，不要凭网页按钮文案猜测端点。
