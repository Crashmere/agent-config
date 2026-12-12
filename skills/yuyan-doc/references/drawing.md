# 可编辑绘图

适用于需要精确指定空间布局的树结构、数据页、扫描路径、架构图与事务时序图。普通文字说明、SQL 与表格优先使用原生文档块；自动布局的流程图优先使用 Mermaid。`imageBoard` 仅用于图片拼贴，而 `drawing` 存储可编辑图形，二者不可互换。

## 生成、审查与插入

绘图生成复用 Yuyan 自带的 Excalidraw 适配器，避免手动拼凑随机种子、版本号等内部字段。首次使用前，按预览参考文档基于已提交源码准备好浏览器与构建产物，不要重装已有依赖：

```sh
node "$YUYAN_DOC" preview-setup
node "$YUYAN_DOC" drawing --input "$work_dir/spec.json" --out "$work_dir/drawing"
node "$YUYAN_DOC" upload --kind drawing --input "$work_dir/drawing/drawing.yuyan.json" --dry-run
node "$YUYAN_DOC" upload --kind drawing --input "$work_dir/drawing/drawing.yuyan.json"
```

`drawing` 默认使用 Chromium，并支持 `--browser webkit`；默认总超时为 60000 毫秒。生成过程仅启动临时本地实例，将浏览器访问限制在同源内，既不连接生产环境也不修改用户文档。它复用 `preview-setup` 的缓存，若缓存缺失或相对源码已过期则立即报错，不会隐式构建或安装。输出目录必须尚不存在，内含绘图包、预览图及所需图片；返回值会汇报包与图片字节数以及可检索文本。绘图包本身已包含预览数据，计算长期存储占用时不要重复叠加预览文件大小。

最简输入示例：`{"template":"tree"}`。内置模板支持 `page`（数据页）、`tree`（B+ 树）、`scan`（索引扫描）与 `timeline`（事务时间线）。空白画布仅供交互式手绘使用，无法作为无元素绘图包持久化。也可用 Excalidraw 元素骨架的 `elements` 数组替代 `template`：

```json
{
  "background": "#ffffff",
  "elements": [
    {"id":"root","type":"rectangle","x":20,"y":20,"width":160,"height":70,"label":{"text":"索引页"}},
    {"id":"leaf","type":"rectangle","x":20,"y":180,"width":160,"height":70,"label":{"text":"数据页"}},
    {"id":"edge","type":"arrow","x":100,"y":90,"width":0,"height":90,"points":[[0,0],[0,90]],"start":{"id":"root"},"end":{"id":"leaf"}}
  ]
}
```

需要内嵌图片时，`files` 使用引擎的 BinaryFiles 格式（`fileId`、`dataURL`、`mimeType`、`created`），图像元素通过 `fileId` 引用。仅支持 PNG/JPEG/GIF/WebP/BMP。Base64 仅在生成/编辑时的内存中以及独立导出时使用；上传后的绘图包内图片采用 Yuyan 内容寻址引用。

务必先实际检查预览图，核对中文文字、数字、箭头方向、起止端点与图例。SVG 可用浏览器查看，PNG 用看图工具查看。若需核查整篇文档排版，插入后再按预览参考文档预览对应章节。生成成功不能替代对图示含义的核查。

生成的预览图采用固定的 1x 导出缩放，尺寸不随设备像素密度变化。SVG 采用 XML 序列化，保留不换行空格与画框裁剪。如果旧版网页在高分屏下即使对简单图形也报 `unsupported or unsafe SVG preview`，请先通过“下载 → 可编辑文件”保存尚未应用的绘图，再加载已修复的网页恢复草稿或导入该文件；同时也应基于已提交的 Yuyan 源码重新运行 `preview-setup` 更新 CLI 生成缓存。不要手工篡改预览尺寸，也不要关闭服务端安全校验来绕过报错。

`upload` 会先读取绘图包同目录的依赖图片并校验哈希，再上传图片与绘图包，最后返回完整的 `node`。`--dry-run` 仅检查本地输入，不连接生产服务。随后先 `read --out` 获取当前文档快照，再用 `edit` 的 `splice`/`replace` 插入整个块；新建文档则用 `create`。服务端会校验绘图包、派生文本与预览属性，切勿伪造 `src`/`text` 绕过上传。

## 编辑与读取

- 用 `schema --node drawing` 查看节点属性。`read --scope keyword` 可匹配绘图中的派生文本并返回包含该文本的绘图节点。
- 仅调整显示效果时，只改 `width`（100–2400）、`blockAlign`（`left`/`center`/`right`）与 `caption`，不要改动 `src` 或派生字段。
- 需要修改图形本身时，可在网页端直接打开绘图编辑，或读取 `api --path drawings/ID`、修改元素、重新生成并审查预览，然后上传新包并仅替换原节点，保留原有的 `caption`、`width` 与对齐方式。
- 绘图内的文字不直接参与正文文本替换。不要通过修改派生 `text` 假装改图；新文字必须进入场景并重新生成预览。
- 同一实例内复制可复用原绘图包。跨实例时必须完整上传绘图包及依赖图片，不要直接复用另一实例的媒体 URL。

## 导出、预览与兼容性

单篇文档导出包含原生 JSON、Markdown/HTML、绘图包、每张图一份预览图以及依赖图片。绘图包文件名为 `<ID>.yuyan.json`，依赖图片放在同目录；HTML `figure` 保留预览图与源文件链接。可通过 `download --src /drawings/ID/file|preview --out FILE` 下载对应内容。网页绘图界面的“可编辑文件”可下载独立 `.excalidraw` 文件，所需图片会临时内嵌其中。

若要重新导入完整的 Markdown 文件夹，请使用项目导入工具，且仅在空的隔离实例上预演。向已有知识库做局部恢复时，应使用 `upload` 配合带版本保护的 `edit`，不要整库重导覆盖已有修改。遇到缺失源文件、缺失图片或哈希不匹配时立即停止。

`preview --media-dir <导出目录或 attachments 目录> --offline` 可复用本地绘图包与图片。远端读取仅向快照所属实例 GET 实际媒体。哈希不匹配的包或图片会被预览拒绝。遇到未知格式或引擎版本时，保留原包并停止写入，不要删除未知内容；服务端仍可能提供安全静态预览。

绘图包及其依赖图片受正文、回收站、历史与模板中的引用共同保护；未引用绘图包的一小时宽限期同样保护其依赖图片。上传后应及时插入文档，未引用媒体不构成长期存储。若要重绘既有图片，需逐图单独审查；单纯把位图塞进绘图本身并不会减小位图存储占用。
