# Folio 书库集成工作流

当用户要求精修、审计、拆分或升级其个人 **Folio** 书库中的书籍（或希望将新精修的本地 EPUB 直接交付到 Folio）时，使用 `scripts/folio_sync.py`，使“拉取 -> 精修 -> 校验 -> 发布”闭环无缝运行，无需手动导出或浏览器上传。

## 连接方式与安全边界

- `scripts/folio_sync.py` 仅使用 Python 标准库，且完全通过 `nas` 上 Folio 的 HTTP API（`127.0.0.1:18090`）通信——严禁直接修改磁盘上的 `/opt/folio/data/`。
- **默认传输模式（`--transport auto` / `ssh-exec`）**：通过单条持久 SSH stdio 桥接直连 `nas` 上的 `python3`（启动快、无需本地监听端口，且在 SSH 密钥限制 `no-port-forwarding` 时也能正常工作）。身处局域网外时可用 `--host nas-via-vps` 覆盖，直接在 `nas` 本机运行时可用 `--direct-url http://127.0.0.1:18090`，仅在确需本地 `-L` TCP 转发时才指定 `--transport tunnel`。
- **跨平台调用方式**：
  - macOS/Linux：`python3 scripts/folio_sync.py ...`
  - Windows（`python`/`python3` 可能命中 Microsoft Store 占位符）：使用 `uv run --no-project python scripts/folio_sync.py ...` 或明确的 `uv` 托管 Python 可执行文件。
  - 若需无本地 Python 执行快速只读查询（`list`/`audit`），可直接通过 SSH 管道在 `nas` 上运行脚本：
    - macOS/Linux：`ssh nas "python3 - --direct-url http://127.0.0.1:18090 list" < scripts/folio_sync.py`
    - Windows PowerShell 5.1（不支持 `<` 输入重定向）：`Get-Content -Raw scripts/folio_sync.py | ssh nas "python3 - --direct-url http://127.0.0.1:18090 list"`
- **快速故障分诊**：若 Folio 命令失败，先执行 `ssh -o BatchMode=yes <host> true` 排查，再决定是否重试或切换主机。除非 `~/.ssh/config` 中确实存在 `nas-via-vps` 别名，否则不要猜测使用 `--host nas-via-vps`；当错误源自 SSH 认证或 `no-port-forwarding` 时，不要去折腾本地代理设置。
- **默认覆盖全部可见范围**：`list`、`audit`、`pull`、`replace` 与 `publish-split` 默认同时查询 `normal` 和 `hidden` 两个 Folio 范围（默认 `--scope all`，输出中以 `[hidden]` 标记），方便 agent 直接发现和管理隐藏书库中的书籍，无需额外切换隐藏模式。`replace` 保留目标书原有的 `hidden` 状态；`publish-split` 让所有分卷继承源合集的可见范围（`normal` 或 `hidden`），并在源书所属范围内将其移入回收站；`upload` 支持通过 `--scope hidden` 将新书直接投递到隐藏书库。
- **不写入持久化精修标记**：不要为了记录“是否精修过”而注入专有标签或自定义元数据标记。需要排查哪些书待处理时，随时按需运行 `folio_sync.py audit`。
- **隔离任务工作区**：将拉取的 Folio 源文件以及所有页面渲染图、OCR 缓存、封面候选图、预览图、脚本与暂存 `.epub` 输出集中在同一个任务专用本地工作目录中（切勿放在本 skill 目录内，也不要散落在 `~/Downloads` 或 `/tmp` 等公共目录）。
- **写回 Folio 前先确认**：除非用户在同一次请求中已明确要求替换或发布到 Folio，否则写回 Folio 前需先确认（遵循共享的 `server-operations` 真实书库数据修改授权规则）。
- **Folio 确认后清理本地残留**：一旦 Folio 上传/替换完成并通过核验，删除所有任务创建的本地工作产物与临时缓存，不留中间文件。

## 无缝工作流

### 1. 按需发现与审计书籍

查看最近上传的书籍（查找 PDF 源时使用 `--format all` 或 `--format pdf`），或扫描书库中待精修的粗糙 EPUB（EPUB 2、缺失/低分辨率封面、元数据不全、硬编码深色字色、失效设备字体 URL、Calibre/旧版 CSS 或疑似合集）：

```sh
python3 scripts/folio_sync.py list --recent 10
python3 scripts/folio_sync.py list --format all --query "书名"
python3 scripts/folio_sync.py audit --recent 10
python3 scripts/folio_sync.py audit --only-issues
python3 scripts/folio_sync.py audit --query "三体"
```

### 2. 从 Folio 拉取目标书籍

下载原始 EPUB 或 PDF（自动校对 SHA-256，保留 `.epub` / `.pdf` 扩展名），同时保存当前 Folio 状态快照 `<book_id>.folio.json`（含 `shelfStatus`、`progressPercent`、`readingSeconds`、`coverSource`、`tags`）：

```sh
python3 scripts/folio_sync.py pull --query "三体" --out-dir ./work/source
# 按格式或精确 book ID 拉取 PDF 源：
python3 scripts/folio_sync.py pull --format pdf --query "神秘的杀手" --out-dir ./work/source
# 多本书匹配时按精确 ID 拉取：
python3 scripts/folio_sync.py pull --book-id b_... --out-dir ./work/source
```

发布回 Folio 前先查看 `<book_id>.folio.json`：
- 若 `coverSource == "custom"`，确认用户是否想保留其自定义 Folio 封面（`--preserve-custom-cover`），还是用新嵌入封面替换。
- 若该书已有用户精心整理的个人 Folio 标签且希望保留，传入 `--preserve-tags`。

### 3. 精修、校验并发布回 Folio

执行标准 `epub-polish` 流程（审计 -> 设计 -> 补全元数据 -> 目视核验封面 -> 构建 -> `scripts/verify_epub.py` -> 亮/暗主题浏览器目视抽检）。仅在**全部检查通过后**再发布至 Folio。

- **单本精修 -> 原地替换**（保留 `bookId`、`hidden` 可见性、`shelfStatus`、`readingSeconds`、`bookmarks`、`highlights` 与 `reading_progress`；轮换 `sha256`、`epubUrl?v=...`、封面、目录、章节与 FTS5 索引；自动清理不再被引用的旧原件）：

```sh
python3 scripts/folio_sync.py replace \
  --book-id b_... \
  --epub ./work/out/book-polished.epub
```

- **合集拆分（1 本 -> N 卷）-> 上传各卷并将旧合集移入回收站**（先将全部 N 卷上传至源合集所在可见范围，除非用 `--scope` 覆盖；仅在所有分卷均上传成功后才将源合集移入回收站，保留安全的回收站恢复点而非永久删除）：

```sh
python3 scripts/folio_sync.py publish-split \
  --source-book-id b_... \
  ./work/out/vol1.epub ./work/out/vol2.epub ./work/out/vol3.epub
```

在活跃书库中核验新上传的分卷，并在 `list --trashed --json` 中核对原合集的 book ID（列出回收站时，Folio 会忽略书名、系列和格式过滤条件）。

- **本地源 EPUB -> 直接投递到 Folio**：

```sh
python3 scripts/folio_sync.py upload ./work/out/book-polished.epub
```

- **Folio PDF 源 -> 转换精修后的 EPUB 交付**：由于 PDF 与 EPUB 在 Folio 中属于不同格式，切勿对 PDF 的 `bookId` 调用 `replace`。完成 [pdf-to-epub.md](pdf-to-epub.md) 以及全部 `epub-polish` 校验后，可使用 `publish-split --source-book-id <pdf_book_id> ./work/out/book.epub`（将精修 EPUB 上传至源 PDF 所在可见范围，上传成功后把源 PDF 安全移入回收站；若用户希望保留源 PDF 为活跃状态则加 `--keep-source`），或先 `upload` EPUB 再确认是否将源 PDF 移入回收站。最后同时核验活跃 EPUB（`audit`）与回收站中的原 PDF ID（`list --trashed --json`）。

### 4. Folio 确认后清理本地残留

在 Folio 交付通过核验之前**切勿**删除本地工作文件。待 `replace`、`publish-split` 或 `upload` 完成，且同步后检查确认书籍已在 Folio 中生效（`folio_sync.py audit`，拆分和 PDF 转换另加 `list --trashed --json`）后：

- 删除整个任务专用工作区（拉取的 Folio 源文件与 `.folio.json` 快照、提取的页面图像、OCR 缓存/JSONL、审校拼图、封面候选、浏览器预览图、构建脚本与暂存 `.epub` 文件）。
- 删除本次运行在 `/tmp`、`$TMPDIR` 或本地缓存中创建的任务级临时文件（如无头浏览器配置目录、一次性 `epubcheck` 解包/归档、调试日志、编译产物 `vision_ocr` 二进制文件或 `vision_ocr_bundle` 缓存）。
- 收尾前确认工作区及任务临时路径已彻底删除。
- 仅当用户明确要求在交付 Folio 之外保留本地副本时才保留本地 `.epub` 成品；未经明确确认，严禁删除公共目录中的无关文件或任务工作区之外用户预先提供的源文件。
