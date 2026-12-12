# 本地阅读页预览

仅在本次改动需要依据实际渲染判断排版，或用户明确要求视觉验收时使用。普通写作在 `verified:true` 后直接交付，不要默认追加预览。

## 首次准备与版本更新

预览直接复用 Yuyan 自身的 Go 程序、Vue 阅读页、CSS、公式与图表增强，不另实现一套 HTML 渲染器。可选浏览器依赖仅安装在本技能目录并通过 `software-installation` 维护，不要写进 Yuyan 的 `package.json`。依赖与浏览器已就绪时直接跳过安装：

```sh
skill_dir="$HOME/agent-config/skills/yuyan-doc"
npm --prefix "$skill_dir" ci --ignore-scripts
# 仅在未安装浏览器时执行；不要每次预览都重装。
node "$skill_dir/node_modules/playwright/cli.js" install webkit
node "$YUYAN_DOC" preview-setup
```

支持 macOS/Linux 的 arm64 与 x64。默认浏览器为 WebKit；如需使用 `--browser chromium`，需先安装对应的 Playwright 浏览器。`preview-setup` 要求 Yuyan 仓库源码已提交、已按 lockfile 安装好 Web 依赖，并具备可用的 Go 工具链与模块缓存。它不会自动下载 Go 工具链/模块，也不会安装 npm 依赖。脚本会通过 Git 导出隔离源码副本、复用原有的 `web/node_modules`，仅在副本中完成构建，项目目录全程保持只读。

构建缓存默认位于 `~/.cache/yuyan-doc/preview`，遵循 `XDG_CACHE_HOME`，也可用 `YUYAN_PREVIEW_CACHE` 覆盖。缓存键包含操作系统、架构与 Go/Web 源码树指纹；仅修改文档不会触发重建。代码更新后重新运行 `preview-setup` 即可；命中缓存时会立即返回。普通 `preview` 在构建缺失或过期时会立即报错，不会按需隐式构建。

报告中会记录构建对应的源码 commit 与指纹。它验证的是本地版本的排版，不代表该版本已经部署到线上。若要与生产页面严格比对，请先查阅项目发布记录确认版本一致，不要每次文档预览都反复检查线上部署。

## 基于已保存快照预览

```sh
# 默认截取首屏 1280×900 视口；out 必须是尚不存在的新目录。
node "$YUYAN_DOC" preview --snapshot "$work_dir/after.json" --out "$work_dir/preview"

# 仅检查顶级标题 path=3 开始的章节，并只收集该章节引用的图片。
# 单次启动与单次媒体准备即可同时产出两个所需视口。
node "$YUYAN_DOC" preview --snapshot "$work_dir/after.json" \
  --scope section --path 3 --viewport 1280x900,375x667 \
  --media-dir "$work_dir/images" --out "$work_dir/section-preview"
```

- 输入必须是由 `read`/`create`/`edit --out` 产出的完整原始快照；脚本会校验完整性，既不重读远端正文也不修改快照。仅支持预览文档，不支持目录分组。
- `--scope` 可选 `full`（默认）或 `section`；章节路径遵循编辑参考文档规则。`--viewport` 最多指定 4 个不同尺寸，宽度 320–3840、高度 320–2160。需要窄屏时请显式指定，默认不会同时检查桌面端和移动端。
- 默认仅截取当前视口；需要检查所选范围全文时再加 `--full-page`。折叠块会保持文档自身的折叠状态，截图不代表折叠隐藏的内容已经被目视检查过。
- `--theme light|dark` 默认 `light`；`--browser webkit|chromium` 默认 `webkit`。
- 预览默认总超时 45 秒，构建准备默认 180 秒。`--timeout` 接受 1000–600000 毫秒，不支持 `0`。无隐式重试。

## 媒体与连接

优先复用本地图片文件，并将内容哈希与 Yuyan 媒体 ID 比对校验。同一图片被多次引用或用于多个视口时只准备一次。拉取缺失图片最多 4 并发，单张维持平台 25 MiB 上限。

- `--media-dir DIR` 依次查找 `DIR/<media-ID>.<ext>`、`DIR/assets/...` 或 `DIR/attachments/...`，兼容已下载媒体与单篇文档导出目录。
- 若原图保留了原始文件名，使用 `--media-map FILE`：JSON 对象将 `/assets/<ID>.png` 映射到文件路径，相对路径以 map 文件所在目录为基准。指定文件缺失或哈希不符均直接报错，绝不静默替换图片。
- 本地未找到图片时，沿用原任务的 `--server`/`--ssh`/鉴权参数，仅从快照所属服务 GET 所需图片。不下载外链图片、不重读远端全文、也不写回原服务。远端读取仍遵循 `server-operations` 的连接规则。
- `--offline` 彻底禁止连接原服务，本地缺图立即报错。若文档无图片或全部媒体本地均已命中，即使未传 `--offline` 也不会联系原服务。
- 对于绘图，读取精确原始绘图包并校验内容哈希，在临时实例中重新注册绘图包及其依赖图片，并沿用相同的静态预览。`--media-dir` 支持直接放在该目录或其 `attachments` 子目录下的绘图包与图片；map 中可用 `/drawings/ID/file` 显式指定绘图包。本地缺失时仅作为媒体从快照所属服务拉取；离线模式立即报错。未知版本无法在本地重导，请保留源文件并升级程序。
- 附件保留节点的名称、大小与 MIME，在临时实例中使用本地占位资源渲染卡片，不下载真实附件。不检查附件预览、下载内容与文本链接目标。

## 输出与停止条件

输出目录包含 `<width>x<height>.png` 与 `report.json`，目录权限 `0700`、文件权限 `0600`，绝不覆盖已有路径。请直接用 `view_image` 查看截图，不要通过浏览器 MCP 另行截屏。无论成功、失败、超时还是收到 Ctrl+C，脚本都会关闭浏览器、临时服务与隧道，并清理临时数据库与媒体；输出截图与报告保留供审阅。仅在强杀 `SIGKILL` 或主机断电时可能来不及清理。

报告记录了源文档版本、构建来源、媒体来源计数、截图范围、图片尺寸、加载/渲染错误与警告。浏览器仅允许向临时实例发起 GET/HEAD 请求，无法访问生产服务、外部地址或其他本地服务。截图前会等待公式与 Mermaid 渲染完毕以及字体与图片就绪。

- `rendered:true` 表示已为选定视口产出截图。`checksPassed:true` 表示自动检查未发现加载或渲染错误；**但这不代表排版已通过视觉验收**。请审阅与本次改动相关的截图，确认无误即停止。
- 图片失败、公式/图表错误、非预期网络请求或页面报错都会返回非零退出码。错误回执中的 `preview` 字段会指向已生成的报告与截图，切勿因此擅自重写文档。
- 页面横向溢出与浏览器的 `ResizeObserver loop` 提示记作警告（warnings）。不要隐藏它们，也不要一律视为排版失败，应结合截图判断其对本次任务目标的实际影响。
- 遇到依赖缺失、构建过期或预览失败时遵循编辑文档的停止规则：不要当场安装环境，也不要把可选检查扩大成全站排障。若用户明确要求的验收或已知缺陷尚未解决，请如实说明。
