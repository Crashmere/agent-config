# 原生文档格式

目录：基础结构与文本、代码与公式、容器块、表格、图片与拼贴、附件、链接、兼容性边界、文档日历。

本参考介绍当前格式与常见用法。实际节点与属性定义以 Yuyan 仓库检出下 `schema [--node TYPE]` 的输出为准。格式真源在 Yuyan 的 `web/src/schema`，维护本技能时不要复制或另行维护第二份 schema。写入统一走 `validate` / `create` / `edit`，不要试图从 DOM HTML 逆向还原原文。

## 基础结构与文本

文档根节点为 `doc`，其 `content` 至少包含一个块级节点。空文档为 `{"type":"doc","content":[{"type":"paragraph"}]}`。节点字段仅限 `type` / `attrs` / `content` / `text` / `marks`。`text` 节点必须有非空 `text` 且无 `content`。

| 节点 | 内容 / 属性 |
|---|---|
| `paragraph` | 行内内容；`textAlign`: `null` / `left` / `center` / `right` |
| `heading` | 行内内容；`level`: 1–6；没有段落对齐属性 |
| `hardBreak` | 行内换行，无 `content` |
| `horizontalRule` | 块级分割线 |
| `blockquote` | 一个或多个块级节点 |
| `bulletList` / `orderedList` | 一个或多个 `listItem`；有序列表 `start` 默认为 `1`，`type` 通常保持默认 `null` |
| `listItem` | 必须以 `paragraph` 开头，其后可选块级节点或嵌套列表 |
| `taskList` / `taskItem` | `taskList` 包含 `taskItem`，内容结构同列表项；`taskItem.checked` 为布尔值 |

文本 marks：`bold`、`italic`、`strike`、`underline`、`code`；`highlight` 默认无颜色值，对应 `==高亮==`。marks 存于 `text.marks`，而非独立节点。

原生文本中的 `**文字**` 会按字面正文原样保留，阅读页不会把它重新解释成粗体。Markdown 导入会诊断未解析粗体，请在保存前修复边界空格、闭合标记或乘号歧义，详见 [Markdown 粗体检查](editing.md#markdown-粗体检查)；切勿通过全局删星号来模拟格式。

```json
{"type":"paragraph","content":[
  {"type":"text","text":"重要内容","marks":[{"type":"bold"},{"type":"highlight"}]},
  {"type":"text","text":"链接","marks":[{"type":"link","attrs":{"href":"/docs/42"}}]}
]}
```

文字颜色使用 `textColor` mark（`attrs` 含 `color` 与可选 `gradient`）；文字背景使用 `highlight.color`。纯色优先用 `#rrggbb`，不支持任意 CSS、透明背景与自定义渐变。内置文字渐变固定为 `ocean`、`violet`、`sunset`、`flame`，其配套纯色回退值可从 `schema` 返回的 `textGradients` 查询（例如 `ocean` 对应 `#14b8a6`）。同一种 mark 类型在同一文本节点上只出现一次；改色时保留链接、粗体等其他 marks。

普通文本强调可写作 `{"type":"text","text":"性能损耗","marks":[{"type":"textColor","attrs":{"color":"#d63384"}}]}`。若迁移源借用行内代码模拟着色，确认其为普通文本后须移除 `code`，仅叠加颜色是不够的；真正的代码应保留 `code`，混合句拆分为多个 `text` 节点。详见 [迁移语义与截图处理](editing.md#迁移语义与截图处理)。

## 代码、Mermaid 与公式

`codeBlock` 仅包含无格式纯文本。代码直接放入 `text`，保留换行与空格，不在内部解析 Markdown。`attrs`：`language`、`title`、`titleHidden`、`collapsed`。`title` 为 `null` 表示无标题栏，空字符串表示空标题栏；需要折叠代码块时应提供可见标题栏。

```json
{"type":"codeBlock","attrs":{"language":"go","title":"示例","collapsed":false,"titleHidden":false},"content":[{"type":"text","text":"fmt.Println(\"hello\")\n"}]}
```

Mermaid 使用 `language` 为 `mermaid` 的 `codeBlock`，不是单独节点。Markdown 代码围栏支持 `go title="示例" collapsed`，标题与折叠状态均会保留。代码配色、搜索、缩放与编辑快捷键属于网页 UI 行为，不是正文属性。

公式使用 `inlineMath`（放于 `paragraph` 内）或 `blockMath`，表达式放在 `attrs.latex` 中且无 `content`。JSON 中注意转义反斜杠，例如 `{"type":"blockMath","attrs":{"latex":"E=mc^2"}}`。不要把公式当作可执行程序。

## 提示块、折叠块、高亮块与分栏

- `callout`：`content` 必须依次包含 `calloutTitle` 与 `calloutContent`，前者为行内内容，后者至少含一个块。常见 `attrs.type`：`note`、`info`、`tip`、`warning`、`danger`、`success`、`question`、`example`、`quote`。`fold` 为 `""`（不可折叠）、`"+"`（默认展开）或 `"-"`（默认折叠）。代码请使用 `codeBlock`，不要创建旧式 `[!code]` 写法。
- `foldBlock`：`content` 含 `foldTitle` 与 `foldContent`，标题为行内内容，正文至少含一个块；`attrs.collapsed` 为布尔值。
- `highlightBlock`：至少含一个块；`backgroundColor` 必须取自固定色板（通过 `schema` 查询十种浅色，勿填任意值），默认为蓝色 `#e1efff`。
- `columns`：包含 2–4 个 `column` 节点，每栏至少含一个块。`attrs.widths` 为与栏数等长的正整数比例权重数组（每项 1–1000），`null` 表示等宽，例如 `[1,2]`。手机端分栏会自动纵向堆叠。

```json
{"type":"foldBlock","attrs":{"collapsed":true},"content":[
  {"type":"foldTitle","content":[{"type":"text","text":"展开查看"}]},
  {"type":"foldContent","content":[{"type":"paragraph","content":[{"type":"text","text":"说明内容"}]}]}
]}
```

上述容器均可嵌套表格、代码、分栏及其他符合 schema 的块。减少分栏数或移除容器时，应按原顺序移出全部内容，不要只保留第一栏。保存片段时须包含必要的外层容器；选区无法构成完整合法结构时应扩大选区。

## 表格

结构：`table → tableRow → tableCell / tableHeader → block+`。是否表头由实际的 `tableHeader` 节点决定；表格可以没有表头，第一行也未必是表头。切勿在 `table` 上设置不存在的 `rows`、`columns`、`width` 或 `height` 属性。

| 位置 | 属性 |
|---|---|
| `table` | `blockAlign`：整张表格在正文中的对齐方式（`left` / `center` / `right`） |
| `tableRow` | `height`：正像素值或 `null` |
| `tableCell` / `tableHeader` | `colspan`、`rowspan`（正整数，默认 `1`）；`colwidth`（所跨各列的像素宽数组，或 `null`） |
| 单元格 | `align`（整列默认对齐）、`cellAlign`（单格覆盖对齐）、`backgroundColor`（纯色或 `null`） |

合并单元格后须删除被覆盖的单元格并妥善保留其全部内容；拆分时补齐实际所需单元格。按占用网格核对跨行列，确保每一行覆盖的总列数一致。`colwidth` 长度必须等于 `colspan`，同一逻辑列的宽度与 `align` 在各行应保持一致；若已有固定列宽，新增列也要设置宽度。`cellAlign` 是单格独立覆盖，不要为对齐单个单元格而改动整列 `align`。

```json
{"type":"table","content":[
  {"type":"tableRow","content":[
    {"type":"tableHeader","attrs":{"colspan":2,"colwidth":[180,180],"backgroundColor":"#e1efff"},"content":[{"type":"paragraph","content":[{"type":"text","text":"合并表头"}]}]}
  ]},
  {"type":"tableRow","attrs":{"height":48},"content":[
    {"type":"tableCell","attrs":{"colwidth":[180]},"content":[{"type":"paragraph","content":[{"type":"text","text":"左"}]}]},
    {"type":"tableCell","attrs":{"colwidth":[180],"cellAlign":"right"},"content":[{"type":"paragraph","content":[{"type":"text","text":"右"}]}]}
  ]}
]}
```

复杂表格会导出为 HTML 以保留尺寸、合并与底色；普通表格可导出为 Markdown。

网页编辑器支持“按内容适配列宽”：在表内点击浮动工具栏调整单表，或跨表选中内容以调整选区相交的所有表格（含容器内表格）。该功能依据浏览器实际排版计算避免自动换行所需列宽，保留手动换行、合并与行高，宽表支持横向滚动，且整次操作可一步撤销。它仅写入既有的 `colwidth`，不会开启持续自动缩放或写入 `nowrap` 属性，也没有新 API。直接改 JSON 时继续按实际网格为单元格设置一致的 `colwidth`；不要凭字符数估算承诺不换行，也不要发明 `autoFit` 等不存在的字段。

## 图片、裁剪、拆分与拼贴

`image` 是行内节点，应放入 `paragraph` 或其他允许行内内容的容器；`imageBoard` 直接容纳 `image` 节点。务必先通过 `upload` 获取真实 `src`，绝不猜测内容 ID。`src` 形如 `/assets/<32位ID>.<扩展名>`，不带 `/yuyan` 前缀。网页端还会按屏幕宽度与像素密度加载 `/assets/<id>-<width>.<jpg|png|hidpi.jpg>` 等展示变体；这些变体随时可能重建或消失，绝不可写入 `src`。下载、校验与导出始终使用原图。

- 基础属性：`src`、`alt`、`title`、`width`、`height`、`caption`、`shadow`、`blockAlign`。`caption` 是可见图注，独立于 `alt`/`title`；`shadow` 为可选布尔阴影边框。
- `crop`：相对原图的 `{x,y,width,height}`，取值范围 `0–1`，`x+width` 与 `y+height` 不得超过 `1`，`null` 表示整图。`sourceWidth`/`sourceHeight` 记录原图像素尺寸，`width`/`height` 为显示尺寸。裁剪后应相应调整显示宽高比，原媒体文件保持不变。
- 物理裁剪：从混合截图中提取独立文字后，若需把文字区域从上传媒体中彻底剔除，应裁剪工作副本并重新上传；新图设 `crop:null`、按真实像素填 `sourceWidth`/`sourceHeight`、设定易读的显示宽度并设 `height:null` 以保持比例。与仅作阅读遮罩的 `crop` 不同，物理裁剪能真正减小文件体积。
- 互补拆分：复用同一 `src`，用互不重叠的 `crop` 矩形切分区域（例如左右对半分别为 `{x:0,y:0,width:0.5,height:1}` 与 `{x:0.5,y:0,width:0.5,height:1}`），无需修改或重复上传原图；若原本已有 `crop`，则在当前区域内换算。
- `imageBoard`：`attrs.width` 与 `height` 为画布尺寸，`blockAlign` 控制整块对齐。`content` 包含一个或多个真实 `image` 节点，每张图的 `placement` 为相对画布的 `{x,y,width,height}`。数组顺序同时决定叠放层级，超出画布的部分会被裁切。
- 调整画布尺寸与整体缩放拼贴含义不同：仅改画布尺寸并保持图片像素位置时，需按新尺寸重新换算 `placement`；整体缩放则可等比保持相对布局，应依据用户意图选择。批量改样式仅向选中图片合并相同 `attrs`，不影响无关图片。

## 可编辑绘图

`drawing` 是原子块级节点，不同于仅含图片的 `imageBoard`。其 `attrs` 包括：`src`（`/drawings/<32位ID>`）、`version`（`1`）、`width`（100–2400；首次创建时不放大小图且不超过 800）、`blockAlign`（`left`/`center`/`right`）、`caption`，以及服务端派生的 `text`、`previewWidth`、`previewHeight`、`previewMime`。完整节点应由 `upload --kind drawing` 返回，切勿伪造派生值。显示属性可单独修改；图形本身变动须重新生成并上传新包。

支持原生几何图形、文本、绑定连线、手绘笔迹与图片；绘图包完整保留 Excalidraw 场景。Markdown 导出会保留 HTML `figure`、预览图与源文件链接；完整导出还需保留绘图包与依赖图片。生成、审查、编辑与跨实例导入见 [可编辑绘图](drawing.md)。

## 附件

`attachment` 是块级节点，可嵌套于表格、分栏与折叠块正文中。`upload --kind attachment` 返回完整节点：`src`（`/attachments/<32位ID>`）、`name`、`size`（非负字节数）与 `mime`。允许上传空文件；重命名卡片只改 `name`。复制节点直接复用原文件，无需重复上传。

阅读页支持位图、PDF、纯文本、音视频以及常见压缩包目录列表预览。工具可调用预览 API 查看文本与目录列表；复杂格式请交由对应领域工具处理。HTML/SVG/XML 附件按源码对待，不当作可执行网页。删除附件卡片不会立即回收仍被历史、回收站或模板引用的文件。

## 文档与章节链接

`link.attrs.href` 存储 `/docs/<id>` 或 `/docs/<id>#<encoded-slug>`，Web 路径前缀由服务端补全。真实章节锚点通过 `link-targets`/`preview` 查询，不要猜测 slug。移动或重命名文档不会改变其 ID；修改章节标题或调整同名章节顺序则可能改变 slug。

引用链接就是普通的文本 `link` mark，没有飞书式 `@` 提及、评论或同步块。反向链接由在线正文自动派生，无需手工维护。插入的模板或片段均为独立内容副本，之后不会与源模板自动同步。

## 兼容性与能力边界

原生 JSON 覆盖当前已实现的全部正文能力。普通写作可用 Markdown，超出 Markdown 表达范围的内容沿用项目既有 HTML 规则保留。不接受任意 Web 应用、脚本或自定义 CSS。诸如代码视觉格式化、键盘选区、悬停预览与阅读位置等临时界面状态无需还原为 CLI 命令，通过修改最终文档结构满足用户意图即可。

日常维护时对照实际节点、属性、marks 与 API 判断新格式是否需要更新本参考文档的示例或校验逻辑。`schemaVersion` 保持为 `1` 不代表能力未变。优先复用项目共享 schema，脚本中只保留本技能自身的操作编排。

## 文档日历

`calendar` 是无子节点、无 marks 的原子块级节点。每个日历实例在文档正文内独立拥有自身事件；复制出的日历彼此独立。操作日历块统一使用带版本校验的文档 `create`/`edit`。

属性：`version: 1`、`title`（最多 120 个 Unicode 字符）、`grain: year|month|day`、`center`（ISO 日期，或空字符串表示今天）、可选布尔值 `collapsed`、`workdaysOnly` 与 `workWeeks`（默认均为 `false`）、可选数值 `cellWidth`（缺失/`null` 时用对应粒度默认值）、可选整数 `width`（280–10000 像素；缺失/`null` 表示占满可用宽度），以及 `periods`（最多 2,000 条）。界面中每条 period 称为一个“事件”。每条事件在该块内拥有唯一正安全整数 `id`，以及必填的 `title`（1–120 字符）、`note`（0–2,000 字符）、`startDate`、`endDate`、`precision` 与 `color`。日期为公元 1000–9999 年间的含端点 ISO 日期：年精度要求起止为 1 月 1 日与 12 月 31 日；月精度要求起止为其边界月的首日与末日。颜色取值：`emerald`、`blue`、`violet`、`amber`、`rose`、`cyan`、`slate`、`lime`。事件允许重叠；`id` 仅在所属日历块内部有意义。

```json
{"type":"calendar","attrs":{"version":1,"title":"学习与休整","grain":"month","center":"2026-10-18","periods":[{"id":1,"title":"专注学习","note":"完成基础课程","startDate":"2026-09-01","endDate":"2026-12-31","precision":"month","color":"blue"},{"id":2,"title":"休整","note":"与学习状态重叠","startDate":"2026-10-16","endDate":"2026-10-25","precision":"day","color":"rose"}]}}
```

编辑日历时，从完整快照中读取该块，保留其余属性与已有事件 ID，在单次文档补丁中替换 `attrs.periods`。重命名通过 `attrs.title`；设置时间标尺默认单元格宽度通过像素值 `attrs.cellWidth`（年 56–240、月 48–220、日 36–180；默认 88/80/48）。编辑态缩放会随文档撤销栈保存该属性；阅读态打开时沿用已保存宽度，阅读态内临时缩放仅保存在本地；在编辑器中切换配置粒度会将宽度重置为新粒度默认值。设置组件宽度通过 `attrs.width`，传 `null` 恢复默认。界面默认占满侧栏/固定大纲之外的整页区域，并将已保存宽度钳制在可用空间内；编辑态提供左右拖拽手柄（松手一步撤销、取消不写入、双击恢复全宽），嵌套容器内的日历受限于父容器宽度。折叠/展开通过 `attrs.collapsed: true|false`，保留全部事件。设置 `attrs.workdaysOnly: true` 仅在显示的天数总计中统计周一至周五（`false`/缺失统计全部含端点日期），直接排除周末且不做节假日或调休换算，纯周末事件显示 0 个工作日；编辑器提供“仅统计工作日”选项，阅读态沿用已保存设置；月/年时长标签、日期范围、移动跨度与快捷时长按钮仍保持日历单位含义。设置 `attrs.workWeeks: true` 在日视图显示周一至周五工作周表头行（`M月 W1–W5`，按每周周三所在月份归属）及周一分割线，`false`/缺失则保持常规日历月边界；保存或取消编辑含 `workWeeks: true` 的当前文档需要在 `X-Yuyan-Features` 中携带 `calendar-work-weeks-v1`。用 `schema --node calendar` 查看默认值；`validate`、`create` 与 `edit` 复用项目的日历校验器。关键词搜索涵盖标题、日期与备注。导出时会将完整模型（含折叠状态、默认格宽、组件宽度、工作日统计与工作周显示）嵌入 `section[data-calendar]` HTML 块并附带可读回退表格，保留 `data-calendar-content` 供可编辑重导；交互式阅读页会隐藏该源表格并改用事件列表浏览与搜索。文档历史、模板、片段、复制与原生备份均保留该块。一旦启用，回滚需要能识别 `calendar` 的程序版本；较旧的日历程序在编辑时可能丢弃折叠状态、宽度设置或工作日统计，请使用识别这些属性的程序。

设置 `attrs.displayRange` 为 `{"startDate":"2026-10-01","endDate":"2026-12-31"}` 可限定显示的时间轴范围，`null`/缺失则可连续滚动浏览。端点为公元 1000–9999 年的合法含端点 ISO 日期，且开始不晚于结束。界面打开时定位到范围起点，并按已保存粒度包含完整边界单位。范围之外的事件依然完整存储并可在事件列表中搜索；调整显示范围绝不会修改事件日期。导出、历史、模板、片段与复制均保留该属性。保存或取消编辑含非空范围的当前文档需要 `calendar-display-range-v1` 特性令牌，新版 CLI 会自动携带；回滚同样需要识别已保存范围的程序版本。

### 日历剪贴板字符串

组件的“复制日历”操作会导出 `YYCAL1:` 加紧凑 JSON `[title, grain, center, periods, cellWidth?, width?, workdaysOnly?, displayRange?, workWeeks?]`。`grain` 为 `y|m|d`；`center` 为 ISO 日期或空字符串（代表今天）。可选第 5 项为已保存的像素格宽；旧的 4 项字符串仍有效并使用粒度默认值。可选第 6 项为组件宽度；仅设置组件宽度时第 5 项填 `null`，缺失/`null` 表示默认全宽。可选第 7 项为布尔值 `workdaysOnly`：`true` 仅统计工作日，`false`/缺失统计全部日期，此前未设定的宽度项以 `null` 占位。例如 `YYCAL1:["项目","d","",[["冲刺","2026-10-23","2026-10-26"]],null,null,true]` 对周五到周一这四天计为 2 个工作日。可选第 8 项为完整 ISO 日期二元组 `[startDate,endDate]`，缺失/`null` 表示不限范围；例如 `YYCAL1:["项目","m","",[],null,null,false,["2026-10-01","2026-12-31"]]` 显示 10 月至 12 月，若设定显示范围但关闭工作日统计则第 7 项填 `false`。可选第 9 项为布尔值 `workWeeks`：`true` 在日视图显示工作周表头（`M月 W1–W5`），`false`/缺失关闭；在 `workWeeks: true` 之前若未设 `displayRange` 则第 8 项填 `null`。旧版 4 至 8 项字符串均保持兼容，编码时会自动省略尾部未启用的默认项。

每条事件为 `[title, start, end?, color?, note?]`。日期支持 `YYYY`、`YYYY-MM` 或 `YYYY-MM-DD` 并保留精度。`end` 与 `start` 同精度，空或省略表示与起始单位相同。`color` 空或省略默认为 `emerald`；`note` 省略默认为空；尾部空字段可省略。JSON 转义可把所有文本与多行备注无损压缩为单行。ID、版本号、时间戳与折叠状态不随剪贴板传输；解码时会分配本地递增 ID 并默认展开日历。未知版本或非法内容直接报错且不做任何修改。

示例：`YYCAL1:["学习与休整","m","2026-10-18",[["专注学习","2026-09","2026-12","blue","完成基础课程"],["休整","2026-10-16","2026-10-25","rose","与学习状态重叠"]]]`。

`calendar --input FILE --format string|json [--out FILE]` 在本地通过 `document.mjs` 调用 Yuyan 实际的编解码器与校验器；`--format` 指定输出格式。输出为 `string` 时接受单个 `calendar` 节点 JSON；输出为 `json` 时接受完整剪贴板字符串并产出单个可直接插入的 `calendar` 节点。输出文件必须为新路径，输入支持标准输入 `-`，不连接服务也不写入文档。使用常规带版本保护的文档 `edit` 插入或替换解码节点，详见 [日历字符串传输](editing.md#日历字符串传输)。

网页界面中阅读态与编辑态均支持复制。编辑态从剪贴板导入时会直接替换当前组件并支持一步撤销，不弹出预览或确认；仅在剪贴板读取或解析出错时打开纠错提示。导入替换前会保留已合法的待提交编辑，未完成的待提交编辑则继续显示直至完成。
