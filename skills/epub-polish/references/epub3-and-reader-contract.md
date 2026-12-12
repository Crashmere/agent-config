# EPUB 3 与阅读器兼容性规范

本文档定义精修 EPUB 3 成品的客观技术要求与阅读器兼容性约束。这些条款规定**必须满足的不变量**，而视觉美学、CSS 架构与字体选择完全由每本书的设计自主决定。

## 1. EPUB 3 容器与结构不变量

- `mimetype` 必须是 ZIP 归档的第一个条目，以无压缩方式存储（`ZIP_STORED`），内容为精确的 `application/epub+zip` 且无尾随换行符。
- `META-INF/container.xml` 指向包描述文件 OPF（`version="3.0"`）。
- 同时提供：
  - EPUB 3 导航文档（`properties="nav"`、`<nav epub:type="toc">`）
  - EPUB 2 兼容 `toc.ncx`（`<spine toc="ncx">`）
- spine 中的每个内容文档都必须是良构的 XML/XHTML，且具有明确、有意义的 `<title>`（绝不留空或使用占位 `<title>未知</title>`）。
- 只要使用了 `epub:type` 属性（如 `noteref` 或 `footnote`），就必须在 `<html>` 上声明 `xmlns:epub="http://www.idpf.org/2007/ops"`。
- 非空元素必须使用显式闭合标签（`<span></span>`、`<div></div>`），不得使用 XML 自闭合语法（`<span/>`、`<div/>`）；浏览器预览及部分基于 WebView 的阅读器采用 HTML5 解析器，会将非空自闭合标签当作未闭合元素处理，从而破坏后续标题或正文结构。
- 若某个 XHTML 文档包含内联 `<svg>`（装饰线条、分隔符、图表等），必须在 OPF manifest 对应的 `<item>` 上声明 `properties="svg"`，以确保 EPUB 3.3 / `EPUBCheck` 顺利通过校验。
- 在 OPF manifest 中为封面图片标记 `properties="cover-image"`，并同时写入 `<meta name="cover" content="<cover-id>"/>` 以兼容 EPUB 2 / Calibre，另在 spine 开头放置干净的满幅封面 XHTML 页面。

## 2. 完整书目元数据规范

在 `<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">` 中填全所有适用字段：

| 字段 | 标准 OPF 表示 | 填写指引 |
|---|---|---|
| 书名 | `<dc:title>` | 规范干净的书名（系列作品包含卷号/副题） |
| 作者 | `<dc:creator id="author">...</dc:creator>` + `<meta refines="#author" property="role" scheme="marc:relators">aut</meta>` | 干净的作者姓名，去除风格不统一的冗余方括号；有帮助时可补充 `file-as` |
| 译者 | `<dc:contributor id="trl">...</dc:contributor>` + `<meta refines="#trl" property="role" scheme="marc:relators">trl</meta>` | 翻译作品需填写；仅在该版本通行习惯如此时，方可在作者展示中附注译者 |
| 语种 | `<dc:language>` | 准确的 BCP 47 标签（`zh-CN`、`zh-TW`、`en` 等） |
| 出版社 | `<dc:publisher>` | 规范的纸书/电子版出版社名称（无明确出版社时写明干净的版本归属） |
| 出版日期 | `<dc:date>` | 原始或对应版本的出版日期（`YYYY` 或 `YYYY-MM-DD`）——Folio 及其他阅读器会读取为 `publishedDate` |
| 标识符 | `<dc:identifier id="pub-id">` | 已知时填经核实的 ISBN（`urn:isbn:...`），否则填稳定的唯一 `urn:uuid:...` |
| 简介 | `<dc:description>` | 面向该特定卷册的纯文本、简明、无剧透简介（避免混入原始 HTML 标签） |
| 主题/标签 | `<dc:subject>`（可重复） | 2–5 个精选的题材/主题标签，同一系列各卷保持一致 |
| 系列（EPUB 3） | `<meta property="belongs-to-collection" id="series-id">Series Name</meta>` + `<meta refines="#series-id" property="collection-type">series</meta>` + `<meta refines="#series-id" property="group-position">1</meta>` | 所有多卷作品必填，确保现代阅读器自动按序分组 |
| 系列（Calibre） | `<meta name="calibre:series" content="Series Name"/>` + `<meta name="calibre:series_index" content="1"/>` | 与 EPUB 3 系列元数据并行输出，获得最佳阅读器兼容性 |
| 修改时间 | `<meta property="dcterms:modified">YYYY-MM-DDTHH:MM:SSZ</meta>` | EPUB 3.0+ 必需字段 |

## 3. 亮色与暗色主题兼容性

现代阅读器（包括 Folio 的 6 套主题、Apple Books、Foliate 与 Kindle）会在纯白、羊皮纸、柔灰及深色/OLED 背景下渲染同一份 XHTML：

- **绝不要对无底框的正文或标题硬编码深色字色（`#000`、`#222`、`#333`）。** 应使用 `color: inherit` / `currentColor` 以及半透明的 `rgba(128, 128, 128, ...)` 边框与底色，使文字能够自动适配任意主题。
- **在非透明着色框体上显式配对前景色与背景色。** 若某定制元素（如羊皮纸书信、剪报或终端屏幕）有意绘制了不透明的浅色或深色背景，必须在该框体内显式声明匹配的高对比度前景 `color`，避免暗色模式下出现“浅底浅字”（或反之）。
- **杜绝失效的设备专属字体 URL**（`res:///sdcard/DuoKan/...`、`res:///opt/sony/...`、`file:///mnt/us/...`）。选用特色字体时，使用干净的 CSS 字体栈（确有书籍工艺需要时，可将 WOFF2/TTF/OTF 字体文件嵌入包内并在 manifest 中声明）。
- **保持图片自适应**：确保插图在窄屏或双栏视口下不溢出（`max-width: 100%; height: auto;`）。

## 4. 阅读器自定义字体兼容性（Folio 及基于 Foliate 的阅读器）

当阅读器提供“仅正文换字体”模式（如 Folio 的 `customFontScope: 'body'`）时，阅读器会覆盖普通 `<p>` 元素的字体，同时保留特殊块上刻意设计的字体。

具体到 Folio，位于 `<blockquote>` 内的段落，或者 class 名包含以下任意语义词元的元素，在用户覆盖正文字体时都会保留书籍自定义的字体族：
`blockquote`、`poem`、`letter`、`quote`、`epi`、`note`、`script`、`block`、`ref`、`kai`、`kaiti`、`xchar`、`introduce`、`lk`。

为非正文文本块使用语义化 `<blockquote>` 标签，或在 class 名中自然包含匹配的语义词（如 `poem`、`letter`、`quote`、`epi`、`note`、`script`），即可确保诗歌、书信、题记、铭文或终端等定制字体在正文字体被覆盖时依然完好保留——而无需限定任何特定 CSS 框架或视觉风格。

## 5. 交互式 EPUB 3 脚注

优先使用原生 EPUB 3 语义脚注，让阅读器以清爽弹窗呈现注释，而非生硬跳页：
- 引用链接：`<a epub:type="noteref" role="doc-noteref" id="ref-1" href="#fn-1">...</a>`
- 脚注目标：`<aside epub:type="footnote" role="doc-footnote" id="fn-1"><p>...</p></aside>`
- 确保每个 `noteref` 的 `href` 都指向同一卷内同文档或目标文档中真实存在的 `id`（拆分多卷后绝不遗留悬空的跨卷锚点）。
- 保持 `a.noteref` 为 `display: inline`（或显式设置 `text-indent: 0`），避免其继承父级正文段落的 `text-indent: 2em` 而在注标前插入异常空白；选择在亮暗主题下都清晰可辨的强调色。

## 6. 封面筛选与目视核验清单

- **格式**：JPEG/PNG/WebP 格式的平面 2D 封面正图。
- **分辨率**：优先宽度 `>= 600px`（理想 `800–1500px`），具备规整的竖版书籍宽高比（约 2:3 至 3:4）。
- **系列统一性**：拆分系列作品时，选用同一出版版本的统一封面，确保书架观感协调。
- **一票否决**：3D 透视立体书效果图、叠放/套装实拍图、大面积遮挡画面的促销腰封/宣传贴条、电商水印、错书/错版，或模糊的低分辨率缩略图。
- **强制核验**：每张下载的封面在嵌入 EPUB 前都必须实际打开并目视检查。

## 7. 商业精排本无损拆分规则

拆分已具备高水准排版的商业 EPUB（例如多看/出版社精排插图注释本）时：
- 完整保留原始 XHTML 标记、CSS 类名、插图与脚注机制。
- 同时追踪 XHTML（`src`、`href`、`xlink:href`、内联 `url(...)`）**以及** CSS（选择器在当前卷出现过的 `@font-face` 与 `url(...)` 规则）中的资源引用，确保背景装饰图、首字下沉图案与字体绝不被误删。
- 将跨卷超链接（例如总目录中指向已拆分至其他卷章节的链接）去链或移除，确保零失效链接。
- 仅修补破坏暗色模式的纯黑字色以及缺失的图片自适应保护，切勿推翻重写原本运行良好的出版社 CSS。
