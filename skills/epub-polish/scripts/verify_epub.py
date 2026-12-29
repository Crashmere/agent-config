#!/usr/bin/env python3
"""
面向 epub-polish 成品的确定性 EPUB 3 校验器。

检查项目：
  1. ZIP 容器合规性（`mimetype` 位于首位且无压缩存储，container.xml -> OPF）
  2. OPF、NAV、NCX 及所有 XHTML/HTML spine 文档的严格 XML 良构性
  3. 零失效内部超链接、片段 ID、样式表、图片或字体引用
  4. 元数据完整性报告（书名、作者、语种、出版社、日期、简介、主题标签、
     cover-image 以及可选系列字段）
  5. 可选的与源 EPUB 纯文本字符忠实度对比

仅使用 Python 标准库。
"""
from __future__ import annotations

import argparse
import html
import json
import os
import posixpath
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

NS_CONTAINER = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}
NS_OPF = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}


def normalize_text(raw: str) -> str:
    """归一化文本以用于字符忠实度对比（去除空白字符）。"""
    txt = html.unescape(raw)
    txt = re.sub(r"\s+", "", txt)
    return txt


def extract_body_text(raw_doc: str) -> str:
    m = re.search(r"<body[^>]*>(.*)</body>", raw_doc, re.S | re.I)
    body = m.group(1) if m else raw_doc
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", body, flags=re.S | re.I)
    return normalize_text(re.sub(r"<[^>]+>", "", body))


def total_epub_chars(epub_path: str) -> int:
    total = 0
    with zipfile.ZipFile(epub_path, "r") as zf:
        for name in zf.namelist():
            low = name.lower()
            if not low.endswith((".xhtml", ".html", ".htm")):
                continue
            base = posixpath.basename(low)
            if any(k in base for k in ("nav.", "toc.", "cover.", "titlepage")):
                continue
            total += len(extract_body_text(zf.read(name).decode("utf-8", "ignore")))
    return total


def verify_epub(epub_path: str, expect_series: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, Any] = {
        "spine_docs": 0,
        "manifest_items": 0,
        "images": 0,
        "noterefs": 0,
        "footnotes": 0,
        "total_chars": 0,
        "size_kb": round(os.path.getsize(epub_path) / 1024.0, 1),
    }
    metadata_report: dict[str, Any] = {}

    if not zipfile.is_zipfile(epub_path):
        return {"ok": False, "errors": ["Not a valid ZIP archive"], "warnings": [], "stats": stats, "metadata": {}}

    with zipfile.ZipFile(epub_path, "r") as zf:
        infos = zf.infolist()
        names = set(zf.namelist())

        # 1. mimetype 检查
        if not infos or infos[0].filename != "mimetype":
            errors.append("First ZIP entry is not 'mimetype'")
        else:
            if infos[0].compress_type != zipfile.ZIP_STORED:
                errors.append("'mimetype' is compressed; must be ZIP_STORED")
            if zf.read("mimetype") != b"application/epub+zip":
                errors.append("'mimetype' content does not equal exact 'application/epub+zip'")

        # 2. container.xml -> OPF
        if "META-INF/container.xml" not in names:
            errors.append("Missing META-INF/container.xml")
            return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats, "metadata": {}}

        try:
            container = ET.fromstring(zf.read("META-INF/container.xml"))
            rf = container.find(".//c:rootfile", NS_CONTAINER)
            opf_path = rf.attrib["full-path"] if rf is not None else ""
        except Exception as exc:
            errors.append(f"Invalid container.xml: {exc}")
            return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats, "metadata": {}}

        if not opf_path or opf_path not in names:
            errors.append(f"OPF not found in archive: {opf_path}")
            return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats, "metadata": {}}

        opf_dir = posixpath.dirname(opf_path)
        opf_raw = zf.read(opf_path).decode("utf-8", "ignore")
        try:
            opf = ET.fromstring(opf_raw)
        except Exception as exc:
            errors.append(f"OPF XML parse error: {exc}")
            return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats, "metadata": {}}

        if opf.attrib.get("version", "").split(".")[0] != "3":
            warnings.append(f"OPF version is '{opf.attrib.get('version')}', expected 3.0")

        # 3. 元数据完整性审计
        meta_el = opf.find("opf:metadata", NS_OPF)
        def dc_values(tag: str) -> list[str]:
            if meta_el is None:
                return []
            return ["".join(e.itertext()).strip() for e in meta_el.findall(f"dc:{tag}", NS_OPF) if "".join(e.itertext()).strip()]

        titles = dc_values("title")
        creators = dc_values("creator")
        langs = dc_values("language")
        publishers = dc_values("publisher")
        dates = dc_values("date")
        descs = dc_values("description")
        subjects = dc_values("subject")
        identifiers = dc_values("identifier")

        ep3_series = None
        ep3_pos = None
        cal_series = None
        cal_idx = None
        has_modified = False
        if meta_el is not None:
            for m in meta_el.findall("opf:meta", NS_OPF):
                prop = m.attrib.get("property", "")
                name_attr = m.attrib.get("name", "")
                text = (m.text or "").strip()
                if prop == "belongs-to-collection":
                    ep3_series = text
                elif prop == "group-position":
                    ep3_pos = text
                elif prop == "dcterms:modified" and text:
                    has_modified = True
                elif name_attr == "calibre:series":
                    cal_series = m.attrib.get("content", "").strip()
                elif name_attr == "calibre:series_index":
                    cal_idx = m.attrib.get("content", "").strip()

        metadata_report = {
            "title": titles[0] if titles else None,
            "creators": creators,
            "language": langs[0] if langs else None,
            "publisher": publishers[0] if publishers else None,
            "date": dates[0] if dates else None,
            "identifier": identifiers[0] if identifiers else None,
            "has_description": bool(descs),
            "subjects": subjects,
            "series_epub3": ep3_series,
            "group_position": ep3_pos,
            "series_calibre": cal_series,
            "series_index_calibre": cal_idx,
            "has_modified": has_modified,
        }

        if not titles:
            errors.append("Missing <dc:title>")
        if not creators:
            warnings.append("Missing <dc:creator>")
        if not langs:
            errors.append("Missing <dc:language>")
        if not identifiers:
            errors.append("Missing <dc:identifier>")
        if not has_modified:
            warnings.append("Missing <meta property='dcterms:modified'>")
        if not descs:
            warnings.append("Missing <dc:description>")
        if not dates:
            warnings.append("Missing <dc:date>")
        if not publishers:
            warnings.append("Missing <dc:publisher>")
        if not subjects:
            warnings.append("Missing <dc:subject> tags")
        if expect_series:
            if not (ep3_series and ep3_pos):
                warnings.append("Missing EPUB 3 belongs-to-collection / group-position")
            if not (cal_series and cal_idx):
                warnings.append("Missing calibre:series / calibre:series_index")

        # 4. Manifest 与 Spine 审计
        manifest: dict[str, tuple[str, str, set[str]]] = {}
        nav_zip_path = None
        ncx_zip_path = None
        has_cover_prop = False

        for item in opf.findall(".//opf:manifest/opf:item", NS_OPF):
            iid = item.attrib.get("id", "")
            href = urllib.parse.unquote(item.attrib.get("href", ""))
            mt = item.attrib.get("media-type", "")
            props = set(item.attrib.get("properties", "").split())
            full = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir else posixpath.normpath(href)
            manifest[iid] = (full, mt, props)
            if full not in names:
                errors.append(f"Manifest item missing from ZIP: {full}")
            if "nav" in props:
                nav_zip_path = full
            if mt == "application/x-dtbncx+xml" or full.endswith(".ncx"):
                ncx_zip_path = full
            if "cover-image" in props:
                has_cover_prop = True
            if mt.startswith("image/"):
                stats["images"] += 1

        stats["manifest_items"] = len(manifest)
        metadata_report["has_cover_image"] = has_cover_prop
        if not has_cover_prop:
            warnings.append("Manifest has no item with properties='cover-image'")
        if not nav_zip_path:
            errors.append("Missing EPUB 3 navigation document (properties='nav')")

        spine_paths: list[str] = []
        for iref in opf.findall(".//opf:spine/opf:itemref", NS_OPF):
            idref = iref.attrib.get("idref", "")
            if idref not in manifest:
                errors.append(f"Spine idref missing from manifest: {idref}")
            else:
                spine_paths.append(manifest[idref][0])
        stats["spine_docs"] = len(spine_paths)

        # 5. 解析所有 XHTML/HTML 文档，收集 ID，校验 XML 并检查标题
        manifest_props_by_path = {full: props for full, _, props in manifest.values()}
        doc_ids: dict[str, set[str]] = {}
        doc_links: list[tuple[str, str]] = []
        doc_assets: list[tuple[str, str]] = []
        blank_titles = 0
        placeholder_titles = 0
        self_closing_docs = 0

        docs_to_check = list(dict.fromkeys(spine_paths + ([nav_zip_path] if nav_zip_path else [])))
        for zpath in docs_to_check:
            if zpath not in names:
                continue
            raw = zf.read(zpath).decode("utf-8", "ignore")
            try:
                root = ET.fromstring(raw)
            except Exception as exc:
                errors.append(f"XML parse error in {zpath}: {exc}")
                continue

            ids: set[str] = set()
            for el in root.iter():
                if "id" in el.attrib:
                    ids.add(el.attrib["id"])
                etype = el.attrib.get("{http://www.idpf.org/2007/ops}type", "")
                if "noteref" in etype.split():
                    stats["noterefs"] += 1
                if "footnote" in etype.split() or "endnote" in etype.split():
                    stats["footnotes"] += 1
            doc_ids[zpath] = ids

            # 存在内联 <svg> 时验证 OPF manifest 声明了 properties="svg"
            has_svg = any(el.tag.endswith("}svg") or el.tag == "svg" for el in root.iter())
            if has_svg and "svg" not in manifest_props_by_path.get(zpath, set()):
                errors.append(f"Inline <svg> in {zpath} missing OPF manifest properties='svg'")

            # 警告使用会破坏 HTML5 解析器 / WebView 的非空自闭合 XHTML 标签
            if re.search(r"<(span|div|p|a|em|strong|section|aside|header|footer|h[1-6])\b[^>]*/>", raw, re.I):
                self_closing_docs += 1

            base_low = posixpath.basename(zpath).lower()
            if zpath != nav_zip_path and not any(k in base_low for k in ("cover.", "titlepage")):
                stats["total_chars"] += len(extract_body_text(raw))
                tm = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
                tval = html.unescape(tm.group(1)).strip() if tm else ""
                if not tval:
                    blank_titles += 1
                elif tval in ("未知", "Unknown", "Untitled"):
                    placeholder_titles += 1

            # 收集相对 href/src 引用（兼容双引号与单引号属性，并对百分号编码路径解码）
            base_dir = posixpath.dirname(zpath)
            for m in re.finditer(r"""\b(?:href|src|xlink:href)\s*=\s*(["'])([^"']+)\1""", raw, re.I):
                val = m.group(2).strip()
                if not val or val.startswith(("http://", "https://", "mailto:", "data:", "javascript:", "res:", "file:")):
                    continue
                if val.startswith("#"):
                    doc_links.append((zpath, f"{zpath}{val}"))
                    continue
                target, _, frag = val.partition("#")
                target = urllib.parse.unquote(target.split("?", 1)[0])
                resolved = posixpath.normpath(posixpath.join(base_dir, target)) if base_dir else posixpath.normpath(target)
                if resolved.lower().endswith((".xhtml", ".html", ".htm")):
                    doc_links.append((zpath, f"{resolved}#{frag}" if frag else resolved))
                else:
                    doc_assets.append((zpath, resolved))

        if blank_titles:
            warnings.append(f"{blank_titles} content document(s) have blank <title>")
        if placeholder_titles:
            warnings.append(f"{placeholder_titles} content document(s) have placeholder <title> (e.g. 未知)")
        if self_closing_docs:
            warnings.append(
                f"{self_closing_docs} document(s) use self-closing non-void tags (e.g. <span/>); prefer explicit closing tags for HTML5 reader safety"
            )

        # 若存在 NCX 则解析
        if ncx_zip_path and ncx_zip_path in names:
            try:
                ncx = ET.fromstring(zf.read(ncx_zip_path))
                ncx_dir = posixpath.dirname(ncx_zip_path)
                for content in ncx.findall(".//{http://www.daisy.org/z3986/2005/ncx/}content"):
                    src = content.attrib.get("src", "")
                    if not src:
                        continue
                    target, _, frag = src.partition("#")
                    target = urllib.parse.unquote(target.split("?", 1)[0])
                    resolved = posixpath.normpath(posixpath.join(ncx_dir, target)) if ncx_dir else posixpath.normpath(target)
                    doc_links.append((ncx_zip_path, f"{resolved}#{frag}" if frag else resolved))
            except Exception as exc:
                errors.append(f"NCX XML parse error: {exc}")

        # 6. 校验内部链接、片段锚点与资源引用
        for src_doc, target in doc_links:
            tfile, _, frag = target.partition("#")
            if tfile not in names:
                errors.append(f"Broken link in {src_doc} -> missing file {tfile}")
            elif frag and tfile in doc_ids and frag not in doc_ids[tfile]:
                errors.append(f"Broken fragment in {src_doc} -> {tfile}#{frag}")

        for src_doc, asset in doc_assets:
            if asset not in names:
                errors.append(f"Missing asset referenced by {src_doc} -> {asset}")

        # 检查 CSS url(...) 引用
        for _, (full, mt, _) in manifest.items():
            if (mt == "text/css" or full.lower().endswith(".css")) and full in names:
                css_txt = zf.read(full).decode("utf-8", "ignore")
                css_dir = posixpath.dirname(full)
                for um in re.finditer(r'url\(\s*[\'"]?([^\'")]+)[\'"]?\s*\)', css_txt, re.I):
                    val = um.group(1).strip()
                    if not val or val.startswith(("http://", "https://", "data:")):
                        continue
                    if val.startswith(("res:", "file:")):
                        warnings.append(f"Device-specific URL in {full}: {val}")
                        continue
                    target = urllib.parse.unquote(val.split("#", 1)[0].split("?", 1)[0])
                    resolved = posixpath.normpath(posixpath.join(css_dir, target)) if css_dir else posixpath.normpath(target)
                    if resolved not in names:
                        errors.append(f"Missing CSS asset in {full} -> {resolved}")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
        "metadata": metadata_report,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="校验精修后的 EPUB 3 文件。")
    parser.add_argument("epubs", nargs="+", help="一个或多个待校验的输出 EPUB 文件")
    parser.add_argument("--source", help="可选的原始源 EPUB，用于计算汇总纯文本忠实度")
    parser.add_argument("--expect-series", action="store_true", help="缺失 EPUB 3 或 Calibre 系列元数据时发出警告")
    parser.add_argument("--json", action="store_true", help="输出机器可读的 JSON 结果")
    args = parser.parse_args()

    results = []
    all_ok = True
    total_out_chars = 0

    for ep in args.epubs:
        res = verify_epub(ep, expect_series=args.expect_series)
        res["file"] = ep
        results.append(res)
        total_out_chars += res["stats"]["total_chars"]
        if not res["ok"]:
            all_ok = False

    fidelity = None
    if args.source:
        src_chars = total_epub_chars(args.source)
        ratio = (total_out_chars / src_chars * 100.0) if src_chars else 100.0
        fidelity = {"source_chars": src_chars, "output_chars": total_out_chars, "ratio_percent": round(ratio, 3)}

    if args.json:
        print(json.dumps({"ok": all_ok, "fidelity": fidelity, "results": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            status = "PASS" if r["ok"] else "FAIL"
            st = r["stats"]
            md = r["metadata"]
            print(
                f"[{status}] {os.path.basename(r['file'])} | title={md.get('title')} | "
                f"docs={st['spine_docs']} imgs={st['images']} notes={st['footnotes']} "
                f"chars={st['total_chars']:,} size={st['size_kb']}KB"
            )
            for e in r["errors"][:10]:
                print(f"  ERROR: {e}")
            for w in r["warnings"][:10]:
                print(f"  WARN:  {w}")
        if fidelity:
            print(
                f"FIDELITY vs {os.path.basename(args.source)}: "
                f"{fidelity['ratio_percent']:.3f}% ({fidelity['output_chars']:,} / {fidelity['source_chars']:,} chars)"
            )

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
