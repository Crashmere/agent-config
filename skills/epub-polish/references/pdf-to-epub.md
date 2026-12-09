# PDF-to-EPUB Conversion & OCR Quality Guide

When a source book arrives as a local or Folio PDF (born-digital or scanned), convert it into a verified, structurally faithful draft EPUB first, then complete the standard `epub-polish` workflow (editorial typography, metadata enrichment, cover verification, EPUB 3 validation, visual checks, and Folio delivery).

Keep all task-specific renders, OCR caches, crop coordinates, and build scripts in a dedicated local workspace—never overwrite the original PDF or store book-specific artifacts inside this skill directory. Use the `python-environment` skill whenever imaging or OCR packages require a dedicated environment.

## 1. Triage the source PDF before rendering

Inspect the PDF structure before choosing a conversion pipeline:
- **Verify page boundaries and archive junk**: Check page count, dimensions, and attachments. Scanned library/archive PDFs (such as DuXiu or Anna's Archive exports) frequently append non-book metadata sheets at the end, omit or reorder cover/back-cover pages, or include blank guard sheets. Visually inspect front matter, chapter openers, and the final pages to confirm exact body-page bounds so neither book endings are truncated nor archive pages are ingested as prose.
- **Test text layer reliability**: Never trust an embedded text layer blindly. Compare extracted text on representative pages against rendered page images. Use native text extraction only for clean born-digital text layers; use full-page raster OCR for scanned PDFs, broken font encodings/CMaps, or low-accuracy hidden OCR layers.
- **Watch renderer warnings**: Record warnings from `pdftoppm` / PDF renderers (e.g., JBIG2/CCITT decode errors) and visually inspect affected pages to confirm glyphs rendered intact.
- **Inventory print layout features**: Note running headers, footers, vertical spine bars, page-number ornaments, bleed-through pages, chapter opener decorations, footnote divider rules and symbols, scene breaks (extra vertical spacing or ornaments), and non-prose blocks (letters, reports, tables, verse, illustrations).

## 2. Render, crop, and denoise without silent text loss

Aggressive preprocessing is the single largest source of systematic silent character loss in scanned-book OCR:
- **Render at crisp resolution**: Rasterize body pages cleanly (typically 200–300 DPI grayscale; full RGB for cover artwork) before line segmentation.
- **Protect thin strokes at line edges**: Separate margin decorations (spine bars, decorative page-number crosshairs, black scan borders) from body text strictly by **calibrated spatial zone** (outside the true text measure) rather than shape heuristics alone.
  - Never strip thin horizontal components solely by aspect ratio near text boundaries: single-stroke characters (such as CJK `一` or dashes `—`) match thin horizontal line dimensions and will be systematically erased whenever they fall at the start or end of a line.
  - Never apply overly strict vertical ink-projection cutoffs (e.g., requiring `>= 3` ink pixels per column) when tightening horizontal line crops; thin strokes and slim punctuation (`一`, `—`, `‘`, `“`, `.`, `,`) get clipped off, causing both missing characters and false rightward shifts of detected line-start coordinates.
- **Filter isolated margin specks before measuring indentation**: Tiny scan dust specks floating to the left of an indented paragraph opener pull the detected left coordinate (`x`) leftward—simultaneously flattening the paragraph indent (causing a **false paragraph merge**) and injecting phantom leading punctuation (such as `·` or `,`). Remove only tiny isolated specks clearly separated by whitespace from real text before recording line geometry, while keeping generous padding around the final crop sent to OCR.
- **Protect short trailing lines and crop bounds**: Verify that minimum connected-component mass thresholds do not drop 1–2 character paragraph-ending lines (such as `了。`, `说。`, `一。`), and scan outside the assumed body crop rectangle (`top`, `bottom`, `left`, `right`) across all pages so slightly shifted scans or low footnotes are never sliced off.

## 3. Select OCR engines and cross-check the full book

- **Benchmark locally on hard pages first**: Trial available local OCR engines (for example, PaddleOCR/RapidOCR vs OS-native Vision OCR) on representative difficult pages—dense prose, bleed-through, dialogue punctuation, footnotes, mixed scripts/digits—before running the full book. Prefer local OCR; confirm with the user before uploading copyrighted or private books to any remote OCR service.
- **Use a second OCR engine as a full-book anomaly detector**: Spot-checking 2–3 pages (<1% of a book) misses systematic bugs and gives false confidence. Run a fast secondary engine across all pages and cross-diff primary vs secondary output:
  - **Secondary longer than primary**: rapidly exposes edge-clipped or systematically erased characters at line starts/ends.
  - **Same-length character diffs** (after filtering the secondary engine's known systematic confusions): exposes high-confidence single-character errors (`自己`/`自已`, visually similar CJK glyphs, faded strokes, proper nouns) that confidence scores alone never flag.
  - **Punctuation-only diffs**: exposes missing opening/closing quotes, book-title brackets misread as parentheses (`《...）`), stray border marks turned into commas/periods, and malformed dashes (`—` / `———` vs `——`).
- **Audit short lines regardless of confidence score**: Line-recognition models frequently misread 1–3 character lines as short Latin/digit strings (`Jo`, `J0`, `7”`, `1”`) even at moderate confidence (`0.73–0.88`). Audit every short line and every unexpected script/ASCII fragment inside CJK prose rather than trusting a single confidence cutoff.
- **Verify anomalies against the actual scan crop**: Never guess or "correct" unusual words from memory alone. Inspect the cropped source scan so genuine original-edition wording, translations, or print idiosyncrasies are preserved while real OCR defects are fixed accurately.

## 4. Reconstruct paragraphs, footnotes, and front matter cleanly

- **Calibrate per-page paragraph baselines robustly**:
  - On normal prose pages with enough full-width non-indented lines, fit the left margin and a realistically bounded page-skew slope.
  - On **sparse or dialogue-heavy pages** (few or zero full-width non-indented lines), do not fall back to an uncalibrated global left margin and do not estimate page tilt from noisy right edges or narrow vertical spans—both trigger widespread false mid-sentence splits or multi-paragraph merges. Derive sparse-page baselines from true right-aligned full lines (`right_margin - calibrated_body_measure`, zero slope) or bimodal left-coordinate clustering, and place the indent threshold cleanly in the valley between wrap lines (`~0 em`) and indented openers (`~2 em`).
- **Capture all footnotes and renumber per chapter**:
  - Scan every page for footnote divider rules, marker glyphs (`①②③`, `[1]`, `*`), and abnormal bottom gaps so no footnote is missed.
  - Convert footnotes into interactive EPUB 3 `noteref` / `<aside epub:type="footnote">` pairs. When print editions reset footnote numbering on every page, **renumber sequentially per chapter** so reflowable EPUB chapters never display duplicate `①`, `①` markers.
- **Make scene breaks explicit and preserve print page anchors**:
  - Detect extra vertical gaps across all pages to capture every in-chapter scene break, and render breaks with a subtle centered divider (such as `· · ·`) rather than empty vertical margin alone so breaks remain legible across page turns.
  - Preserve print page boundaries via EPUB 3 `epub:type="pagebreak"` markers and a hidden `nav[epub:type="page-list"]` when mapping back to the print edition is helpful.
- **Rebuild front matter semantically and check covers/ISBNs**:
  - Transcribe title pages, CIP blocks, and colophons into clean semantic XHTML instead of embedding raw white-background page scans (which introduce black borders, library markings, and harsh Dark Mode glare).
  - Verify the cover against `epub-polish` standards: prefer a clean high-resolution flat 2D publisher cover; if only a high-res print scan with minor physical blemishes (such as a library call-number sticker) exists and online copies are low-resolution thumbnails, inspect candidates and either source a clean edition cover or restore the blemish seamlessly and verify at 100% zoom.
  - When converting a print 10-digit ISBN from the colophon to ISBN-13, **always recompute the ISBN-13 check digit** (verify against the back-cover barcode when present; never simply prepend `978`).

## 5. Mandatory full-book OCR & reflow verification gate

Before moving on to final styling verification or publishing to Folio, run automated **full-book** checks over the rebuilt EPUB (in addition to `verify_epub.py` and `EPUBCheck` when available):
1. **Coverage integrity**: Confirm every printed body page and chapter is present, zero extra archive pages leaked in, and zero uncaptured text bands remain outside crop bounds or below ink-mass cutoffs.
2. **Two-way paragraph boundary check**:
   - *False splits*: inspect every paragraph that does not end with standard terminal punctuation (`。！？…”’）》—:：`) and audit twilight-zone indent deltas near the threshold.
   - *False merges*: flag every line transition where the previous printed line ended well short of the right margin (guaranteed paragraph end) yet was not followed by a paragraph break, as well as merged multi-speaker dialogue (`。”“` / `？”“`).
3. **Punctuation and delimiter balance**: Verify per-paragraph balance of double/single quotes (`“”`, `‘’`), book-title brackets (`《》`), and parentheses (`（）`), zero stray ASCII quotes/noise symbols in CJK prose, and consistent `——` / `……` usage.
4. **Character and proper-noun anomaly sweep**: Scan for unexpected Latin/digit fragments, isolated CJK radicals, common OCR confusion pairs, and spelling drift across recurring character and place names.
5. **Footnote and structural check**: Verify 1:1 `noteref`-to-footnote pairing, unique sequential footnote numbers within each chapter, and clean Light/Dark browser rendering of front matter, chapter openers, body prose, scene breaks, and footnotes.

Once this gate passes with zero unresolved defects, complete the remaining `epub-polish` steps (metadata, cover, `verify_epub.py`, browser visual inspection, and Folio delivery).
