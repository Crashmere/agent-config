---
name: epub-polish
description: "Convert PDFs (including scanned OCR) and polish, split, or upgrade local or Folio EPUB books with bespoke typography, metadata, covers, and EPUB 3 checks."
---

# EPUB Polish

Transform raw, omnibus, poorly formatted EPUB files—or local and Folio PDF books (born-digital or scanned)—into collector-grade EPUB 3 editions tailored to each book's literary identity. Define clear quality goals and hard verification boundaries while leaving typographic design, visual motifs, font choices, and implementation craft to the agent working on that specific book. For PDF-to-DOCX document conversion, use `pdf-to-word` instead.

## Core principles

1. **One work at a time.** Treat each standalone book or single series as an individual craft project. Never batch multiple unrelated works through one generic pipeline; depth of literary and visual attention is the entire point.
2. **Design from the book outward.** Read the work's structure, genre, era, language, and in-world textual artifacts first, then craft a bespoke editorial and visual treatment. Do not impose a one-size-fits-all stylesheet or canned component set.
3. **Preserve originals.** Never overwrite or mutate source EPUBs or PDFs. Keep polished outputs, OCR caches, build scripts, and downloaded cover assets in a dedicated task workspace (never inside this skill directory), and remove task-local leftovers once Folio delivery is confirmed.
4. **Define outcomes, not rigid CSS.** This skill specifies what a finished EPUB must achieve (editorial fidelity, visual coherence, complete metadata, theme compatibility, valid EPUB 3 packaging), not how individual visual effects or stylesheets must be coded.
5. **Verify semantic boundaries, not just source markup.** Raw EPUBs routinely have messy conversions at structural transitions—such as fused opening/closing lines, split blocks, or inconsistent tagging. Treat heuristic detection as a starting point and verify that every transformed block forms a complete, accurate semantic unit.

## Workflow

### 0. Convert PDF sources to a verified draft EPUB (PDF inputs only)

When the source book is a local or Folio PDF (born-digital or scanned):
- Read [references/pdf-to-epub.md](references/pdf-to-epub.md) before rendering, OCR, or reflowing.
- Triage page boundaries, embedded text reliability, and archive junk first; convert clean text layers natively and scanned/broken layers via benchmarked local OCR (using `python-environment` for OCR/imaging dependencies).
- Avoid silent edge-stroke erasure, dust-speck indent collapse, and sparse-page baseline drift; cross-check the full book (for scans, pair a secondary OCR engine with automated full-book checks for missing characters, false paragraph splits/merges, unbalanced quotes/brackets, footnote pairing, and scan-verified anomalies) rather than trusting a small page sample.
- Once the converted text, chapter/scene structure, footnotes, and semantic front matter pass the full-book OCR verification gate, proceed directly through steps 1–5 below to finish editorial polish, metadata, cover verification, and EPUB 3 / Folio delivery.

### 1. Audit the source EPUB

Inspect the archive before writing any build script:
- Packaging & health: EPUB version, OPF metadata gaps, spine order, NCX/NAV hierarchy, inline HTML TOCs, broken internal links, missing assets, dead local/device font URLs (`res:///`, `file:///`), hard-coded colors or pixel widths.
- Edition tier:
  - **High-craft / commercial edition** (rich publisher layouts, curated illustrations, working interactive footnotes, custom ornaments): default to **lossless preservation**—keep the original DOM, effects, artwork, and notes intact while splitting cleanly per volume, pruning unused assets, upgrading OPF/NAV/metadata to EPUB 3, and applying minimal Light/Dark contrast safeguards.
  - **Rough conversion / web-novel / fan omnibus** (Calibre scrapes, broken legacy `epubBuilder` styles, `<title>未知</title>`, flat unstyled dumps): rebuild cleanly into modern semantic EPUB 3 XHTML + bespoke CSS.
- Literary inventory: identify every recurring or distinctive textual form inside *this* book—epigraphs, poems/songs, letters, diaries, official dossiers, newspaper clippings, inscriptions, computer/system terminals, tables, chronologies, appendices, footnotes, illustrations, and dialogue conventions.

### 2. Design a bespoke editorial plan

Before coding, decide what will make *this specific book* feel authentic and pleasurable to read:
- **Splitting & grouping**: Split multi-book omnibuses into standalone volumes (or merge fragmented `上/中/下` parts into one complete volume) so each output corresponds to a natural book with clean multi-level navigation and zero dropped content.
- **Typography & aesthetic direction**: Choose the visual hierarchy, chapter openers, scene dividers, font pairings (for prose, headings, and special textual artifacts), spacing rhythm, and subtle micro-effects that match the book's world and tone.
- **Special elements**: Give each narrative artifact a distinct, readable presentation suited to its role—for example, interactive EPUB 3 pop-up footnotes (`epub:type="noteref"` / `<aside epub:type="footnote">`), distinct verse rhythm for poetry/songs, authentic framing for letters/dossiers/diaries/terminals, and responsive framing for maps and illustrations. Prefer centered, symmetrical presentation for poetry, songs, riddles, inscriptions, epigraphs, manuscript title lists, and other vertically stacked line-based artifacts (unless the artifact's form specifically calls for flush alignment, such as prose correspondence, dialogue scripts, or terminal logs). Because source files often fuse opening or closing lines of special blocks onto adjacent prose paragraphs (or split one artifact irregularly across tags), inspect surrounding context—lead-in cues, punctuation, and neighboring paragraphs—so complete semantic units are captured cleanly without leaving stray lines behind or swallowing surrounding prose.
- **Conservative text hygiene**: Remove unmistakable junk (scraper ads, "返回总目录" nav spam, redundant inline HTML TOC pages, empty spacer paragraphs) and repair unambiguous technical corruption (broken CJK middle-dots, mojibake, empty `<title>` tags). Preserve the author's wording, dialect, punctuation style, and literary voice; do not aggressively rewrite prose.

### 3. Complete bibliographic metadata

Enrich every output volume with thorough, accurate, verified metadata rather than copying sparse source fields. Research authoritative bibliographic details (publisher catalogs, ISBN records, Douban, Open Library, etc.) as needed so every applicable field is populated cleanly:
- Canonical `dc:title` (clean title and volume subtitle; fix obvious typos in source metadata)
- `dc:creator` (author, plus translator or contributor entries with standard roles/attribution where applicable)
- `dc:language` (accurate BCP 47 tag such as `zh-CN`, `zh-TW`, `en`)
- `dc:publisher` and original `dc:date` (ISO date `YYYY` or `YYYY-MM-DD`)
- `dc:identifier` (verified ISBN when available, or a deterministic unique URN/UUID)
- `dc:description` (concise, well-written, spoiler-free synopsis tailored to that specific volume)
- `dc:subject` (curated, consistent genre/theme tags—not noisy scraper tags)
- Dual series metadata for split/multi-volume works: EPUB 3 `belongs-to-collection` (`collection-type=series`) + `group-position`, paired with `calibre:series` + `calibre:series_index`
- `dcterms:modified` timestamp and proper `cover-image` manifest property

See [references/epub3-and-reader-contract.md](references/epub3-and-reader-contract.md) for exact OPF conventions and reader-compatibility details.

### 4. Source and visually verify covers

When splitting an omnibus or replacing a low-quality cover:
- Source high-resolution **flat 2D official publisher covers**, preferring a unified visual edition across all volumes of a series.
- **Visually inspect every downloaded cover image** before embedding it. Reject 3D angled book mockups, multi-book box-set photos, heavy promotional obi bands, watermarks, low-resolution thumbnails, square padded images (trim clean margins only if the underlying art is flat and crisp), and wrong editions or wrong books.
- If a source EPUB already embeds clean high-resolution per-volume covers matching the edition, compare them against web candidates and pick the best set.

### 5. Build, validate, and visually verify

- Build outputs with deterministic, reproducible Python scripts (standard library preferred; use the `python-environment` skill if third-party packages are needed).
- Prune assets per volume when splitting so each volume carries only its own referenced images, CSS, and fonts (avoiding multi-volume bloat while never dropping CSS `url(...)` ornaments or embedded fonts).
- Run `scripts/verify_epub.py` on every output EPUB to verify:
  - valid ZIP container (`mimetype` first and stored uncompressed), valid XML across OPF, NAV, NCX, and all content documents;
  - zero broken internal links, fragment anchors, stylesheets, fonts, or image references;
  - metadata completeness (flagging missing title, creator, description, date, cover, or series tags);
  - pure-text character fidelity against the source (target ~100% body-text retention, explaining any intentional deletions like stripped inline TOCs or ads).
- **Boundary & content spot-check**: Inspect immediate preceding and following paragraphs around transformed special blocks (and scan for missed lead-ins) to confirm complete semantic units were extracted cleanly without stranded lines, truncated blocks, or false positives.
- **Visual spot-check in a real browser**: Render representative pages (chapter opener, body prose, special elements/illustrations/footnotes) in **both Light and Dark themes**, plus the cover set, and inspect screenshots before concluding. Fix any contrast issues, clipping, broken fonts, or overflow immediately.
- **Post-Folio local cleanup**: When delivering to Folio, wait until upload/replacement and post-sync checks (`folio_sync.py audit`, plus Trash verification for splits/PDFs) succeed, then remove all task-created local working directories, pulled Folio copies, OCR/render caches, previews, scripts, staging `.epub`s, and task-scoped temp profiles/logs. Keep local `.epub` outputs only when requested, and leave pre-existing user files outside the task workspace untouched unless the user asks to remove them.

## References and scripts

- Read [references/pdf-to-epub.md](references/pdf-to-epub.md) whenever the source work is a local or Folio PDF (born-digital or scanned) so PDF triage, safe cropping, dual-engine OCR cross-checking, paragraph reflow, and full-book QA run before final polishing.
- Read [references/epub3-and-reader-contract.md](references/epub3-and-reader-contract.md) before writing a book's OPF metadata, Light/Dark CSS safeguards, reader custom-font hooks, or cover selection logic.
- Read [references/folio-workflow.md](references/folio-workflow.md) whenever the source book lives in (or should be published back to) the user's **Folio** library. Use `scripts/folio_sync.py` to list/audit Folio EPUBs across both normal and hidden scopes on demand, pull a target book locally, replace a single polished book in place (preserving `bookId`, visibility, shelf status, reading sessions, bookmarks, and highlights), or publish split volumes into the source's visibility scope while moving the source omnibus to Trash, then clean up local task leftovers once Folio confirmation passes.
- Run `python3 scripts/verify_epub.py <output.epub> [--source <source.epub>] [--expect-series]` after building to verify structural validity, link/asset integrity, metadata completeness, and optional text fidelity.

## Maintaining this skill

Keep every future addition to this skill **high-level, goal-oriented, and work-agnostic**:
- When polishing a book exposes a new source defect or edge case, abstract the lesson into a general editorial, structural, or verification principle rather than adding book-specific fixes, narrow single-case checklists, or rigid styling/implementation recipes.
- Define *what quality outcome or invariant must hold*, leaving *how to design and implement it* to the agent crafting that specific book.
