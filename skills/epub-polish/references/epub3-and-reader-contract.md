# EPUB 3 & Reader Compatibility Contract

Objective technical requirements and reader compatibility constraints for polished EPUB 3 deliverables. These define **invariants to satisfy**, leaving visual aesthetics, CSS architecture, and font choices entirely open to each book's design.

## 1. EPUB 3 container & structure invariants

- `mimetype` MUST be the first entry in the ZIP archive, stored uncompressed (`ZIP_STORED`), containing `application/epub+zip` with no trailing newline.
- `META-INF/container.xml` points to the package OPF (`version="3.0"`).
- Provide BOTH:
  - EPUB 3 navigation document (`properties="nav"`, `<nav epub:type="toc">`)
  - EPUB 2 compatibility `toc.ncx` (`<spine toc="ncx">`)
- Every content document in the spine must be well-formed XML/XHTML with an explicit, meaningful `<title>` (never blank or placeholder `<title>未知</title>`).
- Declare `xmlns:epub="http://www.idpf.org/2007/ops"` on `<html>` whenever `epub:type` attributes (such as `noteref` or `footnote`) are used.
- Use explicit closing tags on non-void elements (`<span></span>`, `<div></div>`) rather than XML self-closing syntax (`<span/>`, `<div/>`); HTML5 parsers used by browser previews and some WebView-based readers leave self-closing non-void elements open and corrupt following headings or prose.
- Declare `properties="svg"` on every OPF manifest `<item>` whose XHTML document contains inline `<svg>` (ornaments, dividers, diagrams) so EPUB 3.3 / `EPUBCheck` validates cleanly.
- Mark the cover image in the OPF manifest with `properties="cover-image"` AND include `<meta name="cover" content="<cover-id>"/>` for EPUB 2 / Calibre compatibility, plus a clean full-bleed cover XHTML page at the start of the spine.

## 2. Complete bibliographic metadata contract

Populate every applicable field in `<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">`:

| Field | Standard OPF representation | Guidance |
|---|---|---|
| Title | `<dc:title>` | Clean canonical book title (include volume number/subtitle when part of a series) |
| Author | `<dc:creator id="author">...</dc:creator>` + `<meta refines="#author" property="role" scheme="marc:relators">aut</meta>` | Clean author name without junk brackets if inconsistent; add `file-as` if helpful |
| Translator | `<dc:contributor id="trl">...</dc:contributor>` + `<meta refines="#trl" property="role" scheme="marc:relators">trl</meta>` | Include for translated works; optionally note translator in author display only when standard for the edition |
| Language | `<dc:language>` | Accurate BCP 47 tag (`zh-CN`, `zh-TW`, `en`, etc.) |
| Publisher | `<dc:publisher>` | Canonical print/digital publisher (or clean edition attribution when none exists) |
| Publication date | `<dc:date>` | Original or edition publication date (`YYYY` or `YYYY-MM-DD`) — read by Folio and other readers as `publishedDate` |
| Identifier | `<dc:identifier id="pub-id">` | Verified ISBN (`urn:isbn:...`) when known, else stable unique `urn:uuid:...` |
| Description | `<dc:description>` | Plain-text, concise, spoiler-free synopsis tailored to the specific volume (avoid raw HTML tags) |
| Subjects / tags | `<dc:subject>` (repeatable) | 2–5 curated genre/theme tags consistent across volumes of a series |
| Series (EPUB 3) | `<meta property="belongs-to-collection" id="series-id">Series Name</meta>` + `<meta refines="#series-id" property="collection-type">series</meta>` + `<meta refines="#series-id" property="group-position">1</meta>` | Required for every multi-volume work so modern readers auto-group volumes in order |
| Series (Calibre) | `<meta name="calibre:series" content="Series Name"/>` + `<meta name="calibre:series_index" content="1"/>` | Emit alongside EPUB 3 collection metadata for maximum reader compatibility |
| Modified time | `<meta property="dcterms:modified">YYYY-MM-DDTHH:MM:SSZ</meta>` | Required by EPUB 3.0+ |

## 3. Light & Dark theme compatibility

Modern readers (including Folio's 6 themes, Apple Books, Foliate, and Kindle) render the same XHTML under white, sepia, muted gray, and dark/OLED backgrounds:

- **Never hard-code dark ink (`#000`, `#222`, `#333`) on unboxed body text or headings.** Use `color: inherit` / `currentColor` and translucent `rgba(128, 128, 128, ...)` borders/surfaces so text automatically adapts to any theme.
- **Explicitly pair ink and paper on opaque tinted boxes.** If a bespoke element (such as a parchment letter, newspaper clipping, or terminal screen) deliberately paints an opaque light or dark background, explicitly declare a matching high-contrast foreground `color` inside that box so dark mode does not produce light text on light paper (or vice versa).
- **Avoid broken device-specific font URLs** (`res:///sdcard/DuoKan/...`, `res:///opt/sony/...`, `file:///mnt/us/...`). When choosing distinctive font families, use clean CSS font stacks (and embedded WOFF2/TTF/OTF files declared in the manifest when truly needed for the book's craft).
- **Keep images responsive**: ensure illustrations never overflow narrow or dual-column viewports (`max-width: 100%; height: auto;`).

## 4. Reader custom-font compatibility (Folio & Foliate-based readers)

When readers offer a "custom font for body prose only" mode (such as Folio's `customFontScope: 'body'` / 仅正文换字体), they override normal `<p>` elements while preserving intentional typography on special blocks.

In Folio specifically, paragraphs inside `<blockquote>` OR elements whose class name contains any of these semantic tokens retain their book-defined font family when the user overrides body prose font:
`blockquote`, `poem`, `letter`, `quote`, `epi`, `note`, `script`, `block`, `ref`, `kai`, `kaiti`, `xchar`, `introduce`, `lk`.

Using semantic `<blockquote>` tags or including a natural matching semantic word (such as `poem`, `letter`, `quote`, `epi`, `note`, `script`) in class names for non-prose artifacts ensures bespoke fonts on poems, letters, epigraphs, inscriptions, or terminals survive body-font overrides cleanly—without dictating any specific CSS framework or visual style.

## 5. Interactive EPUB 3 footnotes

Prefer native EPUB 3 semantic footnotes so readers render clean pop-up annotations instead of jarring page jumps:
- Reference link: `<a epub:type="noteref" role="doc-noteref" id="ref-1" href="#fn-1">...</a>`
- Footnote target: `<aside epub:type="footnote" role="doc-footnote" id="fn-1"><p>...</p></aside>`
- Ensure every `noteref` href resolves to an existing `id` in the same or target document within the same volume (never leave dangling cross-volume anchors after splitting).
- Keep `a.noteref` `display: inline` (or explicitly set `text-indent: 0`) so it does not inherit `text-indent: 2em` from parent prose paragraphs and inject phantom whitespace before the marker; choose an accent color with legible contrast on both Light and Dark themes.

## 6. Cover selection & visual inspection checklist

- **Format**: Flat 2D front cover artwork in JPEG/PNG/WebP.
- **Resolution**: Prefer `>= 600px` wide (ideally `800–1500px` wide) with a clean book portrait aspect ratio (~2:3 to 3:4).
- **Series cohesion**: When splitting a series, pick covers from one unified publisher edition so the bookshelf looks cohesive.
- **Reject on sight**: 3D perspective book mockups, stack/box-set photos, giant promotional belly-bands/obi overlays that obscure artwork, retailer watermarks, wrong books/editions, or blurry low-res thumbnails.
- **Mandatory check**: Always visually open and inspect every downloaded cover before embedding it into an EPUB.

## 7. Lossless splitting rules for commercial editions

When splitting an already high-craft commercial EPUB (e.g., illustrated annotated Duokan/publisher editions):
- Keep original XHTML markup, CSS classes, illustrations, and footnote mechanisms intact.
- Trace assets from **both** XHTML (`src`, `href`, `xlink:href`, inline `url(...)`) **and** CSS (`@font-face` and `url(...)` rules whose selectors appear in the volume) so background ornaments, drop-caps, and fonts are never accidentally pruned.
- Neutralize or remove cross-volume hyperlinks (e.g., global TOC links targeting chapters moved to another volume) so zero broken links remain.
- Patch only dark-mode-breaking bare black text colors and missing responsive image safeguards rather than rewriting working publisher CSS.
