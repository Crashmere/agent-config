# Folio Library Integration Workflow

When the user asks to polish, audit, split, or upgrade books stored in their personal **Folio** library (or wants newly polished local EPUBs delivered directly into Folio), use `scripts/folio_sync.py` so the pull -> polish -> verify -> publish loop runs seamlessly without manual exports or browser uploads.

## Connection and safety boundaries

- `scripts/folio_sync.py` uses Python's standard library only and talks exclusively through Folio's HTTP API on `nas` (`127.0.0.1:18090`) — never mutate `/opt/folio/data/` directly on disk.
- **Default transport (`--transport auto` / `ssh-exec`)**: Connects over a single persistent SSH stdio bridge to `python3` on `nas` (fast startup, no local listening port, and works even when the SSH key restricts `no-port-forwarding`). Override with `--host nas-via-vps` when away from LAN, `--direct-url http://127.0.0.1:18090` when running directly on `nas`, or `--transport tunnel` only when local `-L` TCP forwarding is explicitly needed.
- **Cross-platform invocation**:
  - On macOS/Linux: `python3 scripts/folio_sync.py ...`
  - On Windows (where `python`/`python3` may hit Microsoft Store stubs): use `uv run --no-project python scripts/folio_sync.py ...` or an explicit `uv`-managed Python binary.
  - For quick read-only queries (`list`/`audit`) without any local Python, pipe the script directly into `nas` over SSH: `ssh nas "python3 - --direct-url http://127.0.0.1:18090 list" < scripts/folio_sync.py`.
- **Fast failure triage**: If a Folio command fails, check `ssh -o BatchMode=yes <host> true` first before retrying or switching hosts. Do not guess `--host nas-via-vps` unless that alias exists in `~/.ssh/config`, and do not tweak local proxy settings when the error comes from SSH authentication or `no-port-forwarding`.
- **All visibility scopes visible by default**: `list`, `audit`, `pull`, `replace`, and `publish-split` query both `normal` and `hidden` Folio scopes (`--scope all` by default, with `[hidden]` markers in output) so hidden books are directly discoverable and manageable by agents without needing separate hidden-mode steps. `replace` preserves the target book's existing `hidden` state, `publish-split` inherits the source omnibus's visibility scope (`normal` or `hidden`) for all split volumes and trashes the source within its own scope, and `upload` accepts `--scope hidden` when delivering new hidden books.
- **No persistent polish markers**: Do not inject proprietary tags or custom metadata flags solely to track polish state. Run `folio_sync.py audit` on demand whenever checking which books need attention.
- **Isolate task workspaces**: Pull Folio books and store all page renders, OCR caches, cover candidates, previews, scripts, and staging `.epub` outputs inside one dedicated task-local working directory (never inside this skill directory or scattered across shared folders such as `~/Downloads` or `/tmp`).
- **Confirm before writing back to Folio** unless the user explicitly asked to replace or publish into Folio in the same request (per the shared `server-operations` authorization rule for modifying real library data).
- **Clean up local leftovers after Folio confirmation**: Once Folio upload/replacement is confirmed and verified, delete all task-created local working artifacts and temporary caches rather than leaving intermediates behind.

## Seamless workflows

### 1. Discover and audit books on demand

Check recently uploaded books (use `--format all` or `--format pdf` when locating PDF sources) or scan the library for rough EPUBs (EPUB 2, missing/low-res covers, missing metadata, hard-coded dark ink, broken device font URLs, Calibre/legacy CSS, or candidate omnibuses):

```sh
python3 scripts/folio_sync.py list --recent 10
python3 scripts/folio_sync.py list --format all --query "书名"
python3 scripts/folio_sync.py audit --recent 10
python3 scripts/folio_sync.py audit --only-issues
python3 scripts/folio_sync.py audit --query "三体"
```

### 2. Pull a target book from Folio

Download the original EPUB or PDF (SHA-256 verified, preserving `.epub` / `.pdf` extension) plus a `<book_id>.folio.json` snapshot of its current Folio state (`shelfStatus`, `progressPercent`, `readingSeconds`, `coverSource`, `tags`):

```sh
python3 scripts/folio_sync.py pull --query "三体" --out-dir ./work/source
# pull a PDF source by format or exact book ID:
python3 scripts/folio_sync.py pull --format pdf --query "神秘的杀手" --out-dir ./work/source
# or by exact ID when multiple titles match:
python3 scripts/folio_sync.py pull --book-id b_... --out-dir ./work/source
```

Inspect `<book_id>.folio.json` before publishing back:
- If `coverSource == "custom"`, check whether the user wants to keep their custom Folio cover (`--preserve-custom-cover`) or replace it with the newly embedded cover.
- If the book already has curated personal Folio tags the user wants kept, pass `--preserve-tags`.

### 3. Polish, verify, and publish back to Folio

Run the standard `epub-polish` workflow (audit -> design -> complete metadata -> visually verify covers -> build -> `scripts/verify_epub.py` -> Light/Dark browser visual spot-check). Only publish to Folio **after** all checks pass.

- **Single-book polish -> in-place replacement** (preserves `bookId`, `hidden` visibility, `shelfStatus`, `readingSeconds`, `bookmarks`, `highlights`, and `reading_progress`; rotates `sha256`, `epubUrl?v=...`, cover, TOC, chapters, and FTS5 index; cleans up the unreferenced old original automatically):

```sh
python3 scripts/folio_sync.py replace \
  --book-id b_... \
  --epub ./work/out/book-polished.epub
```

- **Omnibus split (1 book -> N volumes) -> upload volumes and move old omnibus to Trash** (uploads all N volumes first into the source omnibus's visibility scope unless overridden with `--scope`; only moves the source omnibus to Trash after every volume succeeds, leaving a safe Trash recovery point instead of permanently purging):

```sh
python3 scripts/folio_sync.py publish-split \
  --source-book-id b_... \
  ./work/out/vol1.epub ./work/out/vol2.epub ./work/out/vol3.epub
```

Verify the new volumes in the active library and match the original book ID in `list --trashed --json`. Folio ignores title, series, and format filters when listing Trash.

- **Local source EPUB -> direct delivery to Folio**:

```sh
python3 scripts/folio_sync.py upload ./work/out/book-polished.epub
```

- **Folio PDF source -> converted & polished EPUB delivery**: Because PDF and EPUB are distinct formats in Folio, do not call `replace` against a PDF `bookId`. After finishing [pdf-to-epub.md](pdf-to-epub.md) and all `epub-polish` checks, either use `publish-split --source-book-id <pdf_book_id> ./work/out/book.epub` (which uploads the polished EPUB into the source PDF's visibility scope and moves the source PDF safely to Trash once upload succeeds—pass `--keep-source` if the user wants to keep the PDF active) or `upload` the EPUB and confirm before trashing the PDF. Verify both the active EPUB (`audit`) and the trashed PDF ID (`list --trashed --json`).

### 4. Clean up local leftovers after Folio confirmation

Do **not** delete local working files before Folio delivery is verified. Once `replace`, `publish-split`, or `upload` finishes and post-sync checks confirm the books are active in Folio (`folio_sync.py audit`, plus `list --trashed --json` for splits and PDF conversions):

- Remove the entire dedicated task workspace (pulled Folio sources and `.folio.json` snapshots, extracted page images, OCR caches/JSONLs, review sheets, cover candidates, browser previews, build scripts, and staging `.epub` files).
- Remove any task-scoped temporary artifacts created in `/tmp`, `$TMPDIR`, or local caches for the run (such as headless browser profiles, one-off `epubcheck` unpacks/archives, debug logs, compiled `vision_ocr` binaries, or `vision_ocr_bundle` cache).
- Verify the workspace and task temporary paths no longer exist before concluding.
- Retain local `.epub` deliverables only when the user explicitly asked for a local copy in addition to Folio, and never remove unrelated files in shared directories or pre-existing user-supplied source files outside the task workspace unless explicitly confirmed.
