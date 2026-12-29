# 执行与配置

## 目录

- 工作区与依赖
- 主流程命令
- 文档配置
- 第二套 OCR 引擎与公式工具
- 工具维护与验证

## 工作区与依赖

直接运行仓库 `scripts` 目录中的代码，并将工作数据保存在仓库之外。`PDF_WORD_WORKSPACE` 默认指向当前目录；若指向 skill 仓库内部，主入口会拒绝运行。切勿在 skill 目录内创建 `.venv`、`models`、输入、输出或 OCR 缓存。

| 任务目录路径 | 内容 |
| --- | --- |
| `input/` | 待转换的 PDF；每个文件使用唯一文件名并保留来源信息 |
| `config/overrides.json` | 可选的文档级配置；缺失时使用默认策略 |
| `work/batch/<filename>/` | 哈希、版面、OCR、图片、审计与检查结果 |
| `work/batch/rendered/` | 由 LibreOffice 实际导出的预览 PDF |
| `output/` | Word 成品、汇总报告及可选交付压缩包 |
| `models/` | 默认本地 OCR 模型缓存；也可指向外部共享路径 |

使用 `python-environment` 选择健康的隔离环境，并确认 PyMuPDF、python-docx、Pillow、OpenCV、RapidOCR、ONNX Runtime 等依赖均可正常导入。如需安装依赖，使用 [scripts/requirements.txt](../scripts/requirements.txt) 中经验证的依赖清单并按该 skill 的安装方式执行；不要仅仅为了运行本 skill 而重建已可用的现有环境。

XSD 校验复用 `docx` skill 的 `office/validate.py`。脚本默认按序探测 `.trae`、`.gemini/config`、`.codex`、`.claude` 下的 `skills/docx/scripts/office/validate.py`，必要时可通过 `DOCX_VALIDATOR` 指定实际安装路径。若缺少必需 skill，通过 `personal-skill-management` 排查其来源，切勿跳过校验却宣称通过。

预览导出依赖 LibreOffice，无需激活 Microsoft Word。可通过 `SOFFICE` 指定可执行文件路径；未设置时自动查找 `PATH`、macOS 应用路径及 Windows `Program Files\LibreOffice\program\soffice.exe`。默认中文字体在 macOS 为 `Songti SC` / `Heiti SC`，在 Windows 为 `SimSun` / `SimHei`（可通过 `PDF_WORD_CJK_SERIF` / `PDF_WORD_CJK_SANS` 覆盖），英文字体为 `Times New Roman`。Apple Vision 仅在 macOS 上可用；Windows/Linux 可用第二套 RapidOCR 模型变体交叉比对或人工对照原图抽检。

## 主流程命令

在实际任务目录中运行以下示例（Windows PowerShell 使用 `$env:PDF_WORD_WORKSPACE = $PWD; $env:PYTHONDONTWRITEBYTECODE = '1'` 与 `.venv\Scripts\python.exe`）。将 `PDF_WORD_SKILL` 与 `PDF_WORD_PY` 设为当前机器上的 skill 路径和隔离环境解释器，避免照搬旧机器路径。

~~~sh
PDF_WORD_SKILL="$HOME/agent-config/skills/pdf-to-word"
PDF_WORD_PY="$PWD/.venv/bin/python"
export PDF_WORD_WORKSPACE="$PWD"
export PYTHONDONTWRITEBYTECODE=1

"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/convert_batch.py" --help
"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/convert_batch.py" prepare
# 在决定配置或 OCR 策略前，先将 work/batch 中的 layout.txt 与原图对照检查。
"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/convert_batch.py" build
"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/convert_batch.py" render
"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/convert_batch.py" check
"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/batch_coverage.py"
~~~

在阶段名后追加文件名即可只处理单个文档，例如 `prepare example --mode ocr`。支持的模式为 `auto`、`native` 与 `ocr`；`--mode` 仅对 `prepare` 或 `all` 生效。`all` 阶段会串联执行主要阶段，但其输出仍需目视检查与源覆盖率核查。面对陌生文档类型时，切勿跳过试转直接对整批文件套用默认参数。

重复运行 `build` 会覆盖同名生成的 Word 文件；用户手工修改过的文件应另行保存，切勿作为重建目标。缓存绑定源文件哈希，审计绑定 Word 哈希，渲染记录绑定 Word 与预览哈希。若同名源文件发生变更，应改用新文件名，或仅在确认旧缓存可删除后移除对应工作目录，再重新运行 `prepare`。

## 文档配置

参考 [assets/overrides.example.json](../assets/overrides.example.json) 在任务目录创建 `config/overrides.json`。示例仅展示格式结构，切勿未经检查直接照抄其中的页数或封面策略。

| 字段 | 含义 |
| --- | --- |
| `source_sha256` | 源 PDF 哈希；非空配置必须绑定到当前源文件 |
| `cover_image` | 默认为 `true`（将首页保留为封面图）；无封面时显式设为 `false` |
| `page_methods` | 可选的逐物理页 `native`/`ocr` 列表，长度必须等于总页数 |
| `full_image_pages` | 额外需要保留为整页图的页码列表（从 1 开始编号） |
| `regions` | 页码字符串到 `[x0,y0,x1,y1]` 矩形列表的映射 |
| `replace` | 对照原图核实过的文本替换映射；属文档专属配置，不自动泛化 |

矩形坐标以左上角为原点，页面宽度归一化为 `595.276 pt`，高度按源页宽高比折算。裁切框必须完整覆盖被图片替代的所有文本框，同时核查图注与页边标记。保留为原图并不会让其中文字变得可编辑。

| 环境变量 | 用途 |
| --- | --- |
| `PDF_WORD_WORKSPACE` | 外部任务目录，默认为当前工作目录 |
| `PDF_WORD_MODELS` | 外部模型缓存目录，默认为任务目录下的 `models/` |
| `SOFFICE` | LibreOffice 可执行文件路径 |
| `DOCX_VALIDATOR` | 已安装 `docx` skill 提供的校验脚本路径 |

执行期间保持源代码只读，使用 `PYTHONDONTWRITEBYTECODE=1` 避免在源码目录生成字节码缓存。模型首次运行时按 RapidOCR 配置自动下载；可将 `PDF_WORD_MODELS` 指向已有缓存目录复用，切勿将模型复制到仓库中。

生成器会替换为默认字体、限制正文与表格字号，并启发式对齐表头与首列，以优先保障内容准确与分页稳定。若版式保真要求更高，应按源样式调优并验证；仅具备可编辑性不代表格式完全保真。

## 第二套 OCR 引擎与公式工具

在 macOS 上，可将 Vision 辅助工具编译至任务目录中：

~~~sh
mkdir -p work/bin
swiftc "$PDF_WORD_SKILL/scripts/vision_ocr.swift" -o work/bin/vision_ocr
work/bin/vision_ocr work/batch/example/page-*.png
"$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/batch_scan_review.py" example
~~~

扫描比对会从版面记录中筛选 OCR 页，并将分歧写入 `scan-review.json`。各引擎优势因语种与字形而异，切勿盲目用第二套引擎的输出直接覆盖主结果。

`word_math.py` 提供 `text`、`subscript`、`superscript`、`fraction` 与 `append_equation` 函数，用于在人工确认公式结构后构造 OMML。该脚本不识别 PDF 中的公式。每个 XML 节点只能插入一次，组装公式时必须传入新创建的元素，并验证上下标、分式与渲染效果；固定行距可能会截断公式。

## 工具维护与验证

| 脚本 | 职责 |
| --- | --- |
| `convert_batch.py` / `pipeline_config.py` | 阶段编排、外部工作区保护、哈希校验与文档配置 |
| `batch_layout.py` | 文本提取、字体修复、物理行重建、表格与 OCR 版面解析 |
| `batch_convert.py` | DOCX 段落、表格、标题、图片与分页构建 |
| `ocr_batch.py` / `vision_ocr.swift` | 本地主 OCR 与可选第二套 OCR 引擎 |
| `batch_check.py` / `batch_coverage.py` | 渲染与结构校验；源字形与表格单元格覆盖率核查 |
| `batch_scan_review.py` | 扫描文本分歧与漏检区域线索 |
| `package_results.py` | 校验当前文件哈希并打包交付归档，不虚构人工复核结论 |
| `word_math.py` | 可编辑数学公式构造辅助函数 |
| `smoke_pipeline.py` | 使用临时合成输入的端到端验证，不保留真实文档 |

改动共享转换流程后，先通过 `PDF_WORD_MODELS` 指向既有共享 OCR 模型目录（否则脚本会在临时目录重新下载全套 PP-OCRv5 server 模型后再销毁），再运行合成验证，无需真实 PDF：

~~~sh
PDF_WORD_MODELS="/path/to/shared/models" "$PDF_WORD_PY" "$PDF_WORD_SKILL/scripts/smoke_pipeline.py"
# 在 macOS 上需要验证第二套 OCR 引擎时，追加 --with-vision。
~~~

自检覆盖原生文本、可编辑数字表格、中文扫描页、空白页、渲染、XSD、覆盖率、哈希保护、打包与公式。仅传入 `--with-vision` 时才在临时目录编译并运行 Apple Vision。如实汇报未执行的分支，不要将检查扩大到无关 skill。
