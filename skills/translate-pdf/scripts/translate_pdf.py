#!/usr/bin/env python3
"""
使用扁平映射替换独立的 PDF 短标签，不适用于正文段落排版。

用法：
    python translate_pdf.py <input.pdf> <translations.json> <output.pdf> [--font <fontname>]

参数：
    input.pdf         输入 PDF 文件路径
    translations.json 翻译映射 JSON 文件：{"原文": "译文", ...}
    output.pdf        输出 PDF 文件路径
    --font            目标语言字体名称（默认：helv，中文使用 china-ss，日文使用 japan）
"""

import json
import sys
import argparse
import math
from pathlib import Path

try:
    import pymupdf
except ImportError:
    print("Error: pymupdf not installed. Use python-environment to select an isolated environment with pymupdf.")
    sys.exit(1)


def translate_pdf(input_path: str, translations: dict, output_path: str, fontname: str = "helv",
                  min_font_size: float = 8.0):
    """
    使用给定的翻译映射替换 PDF 中的文本。

    Args:
        input_path: 输入 PDF 路径
        translations: 原文到译文的映射字典
        output_path: 输出 PDF 路径
        fontname: 译文字体名称（helv、china-ss、japan、korea 等）
        min_font_size: 拒绝低于该磅值的不可读缩放（默认 8）。
    """
    if Path(input_path).resolve() == Path(output_path).resolve():
        raise ValueError("Save the translation to a new path; do not overwrite the source PDF.")
    if not isinstance(translations, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in translations.items()
    ):
        raise ValueError("Expected a flat string-to-string mapping for labels; structured documents require paragraph layout.")
    if not math.isfinite(min_font_size) or min_font_size <= 0:
        raise ValueError("min_font_size must be a finite positive number.")
    normalized = {}
    for key, value in translations.items():
        key = key.strip()
        if not key or not value.strip():
            raise ValueError("Empty keys or translations are not allowed; retain content explicitly instead of deleting it.")
        if key in normalized and normalized[key] != value:
            raise ValueError(f"Conflicting translations for the same trimmed label: {key!r}")
        normalized[key] = value
    # extract_texts 会去除 span 首尾空白，因此替换时必须采用相同的规范化方式。
    translations = normalized
    font = pymupdf.Font(fontname)
    doc = pymupdf.open(input_path)

    translated_count = 0
    total_spans = 0
    matched = set()

    for page in doc:
        text_dict = page.get_text("dict")
        replacements = []

        for block in text_dict["blocks"]:
            if block.get("type") != 0:
                continue

            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    total_spans += 1
                    original_text = span.get("text", "").strip()

                    if not original_text.strip():
                        continue

                    if original_text in translations:
                        matched.add(original_text)
                        new_text = translations[original_text]

                        if new_text != original_text:
                            bbox = span["bbox"]
                            font_size = span["size"]
                            color = span.get("color", 0)

                            if isinstance(color, int):
                                r = (color >> 16 & 0xFF) / 255
                                g = (color >> 8 & 0xFF) / 255
                                b = (color & 0xFF) / 255
                                text_color = (r, g, b)
                            else:
                                text_color = (0, 0, 0)

                            # 使用同一嵌入字体进行度量与渲染。PDF 内置 CJK 字体
                            # 的拉丁字形宽度可能与常规字体不同。
                            lines = new_text.splitlines() or [""]
                            scale = 0.9 if fontname in ["china-ss", "china-ts", "japan", "korea"] else 1
                            rect = pymupdf.Rect(bbox)
                            fs = font_size * scale
                            longest = max(font.text_length(line, fontsize=1) for line in lines)
                            if longest:
                                fs = min(fs, rect.width / longest)
                            fs = min(fs, rect.height / (
                                font.ascender - font.descender + 1.35 * (len(lines) - 1)))
                            if fs <= 0:
                                raise ValueError(f"Cannot fit translation on page {page.number + 1}: {original_text!r}")
                            if fs < min_font_size:
                                doc.close()
                                raise ValueError(
                                    f"Translation would require {fs:.2f} pt, below {min_font_size:g} pt. "
                                    "Use paragraph layout; do not shorten the translation to fit."
                                )
                            replacements.append({
                                "bbox": bbox,
                                "new_text": new_text,
                                "font_size": fs,
                                "text_color": text_color
                            })
                            translated_count += 1

        # 步骤 1：以透明填充遮盖旧文本
        for repl in replacements:
            rect = pymupdf.Rect(repl["bbox"])
            page.add_redact_annot(rect, fill=False)

        links = page.get_links()
        if replacements:
            # 仅设透明填充无法保留相交的图片或矢量图形。
            page.apply_redactions(images=0, graphics=0, text=0)

        # 步骤 2：写入译文文本
        for repl in replacements:
            bbox = repl["bbox"]
            fs = repl["font_size"]
            baseline = bbox[1] + font.ascender * fs
            writer = pymupdf.TextWriter(page.rect)
            for line in repl["new_text"].splitlines():
                writer.append((bbox[0], baseline), line, font=font, fontsize=fs)
                baseline += fs * 1.35
            writer.write_text(page, color=repl["text_color"])

        # 遮盖会移除与旧文本相交的超链接，此处恢复其目标链接。
        remaining_links = page.get_links()
        for link in links:
            if not any(existing.get("uri") == link.get("uri") and
                       existing.get("page") == link.get("page") and
                       existing["from"] == link["from"] for existing in remaining_links):
                page.insert_link({key: value for key, value in link.items()
                                  if key not in ("xref", "id")})

    doc.save(output_path, garbage=4, deflate=True)
    doc.close()

    return {"total_spans": total_spans, "translated": translated_count,
            "unmatched_keys": sorted(set(translations) - matched)}


def extract_texts(input_path: str) -> list:
    """
    提取 PDF 中所有去重后的文本字符串。

    Args:
        input_path: 输入 PDF 路径

    Returns:
        去重后的文本字符串列表
    """
    doc = pymupdf.open(input_path)
    all_texts = set()

    for page in doc:
        text_dict = page.get_text("dict")

        for block in text_dict["blocks"]:
            if block.get("type") != 0:
                continue

            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "").strip()
                    if text:
                        all_texts.add(text)

    doc.close()
    return sorted(all_texts)


def main():
    parser = argparse.ArgumentParser(description="替换简单的 PDF 标签；正文段落请使用段落排版方案")
    parser.add_argument("input_pdf", help="输入 PDF 文件")
    parser.add_argument("translations_json", help="包含翻译映射的 JSON 文件")
    parser.add_argument("output_pdf", help="输出 PDF 文件")
    parser.add_argument("--font", default="helv", help="字体名称（helv、china-ss、japan、korea）")
    parser.add_argument("--min-font-size", type=float, default=8.0,
                        help="允许自适应缩放的最小字号，单位磅（默认 8）")

    args = parser.parse_args()

    with open(args.translations_json, "r", encoding="utf-8") as f:
        translations = json.load(f)

    result = translate_pdf(args.input_pdf, translations, args.output_pdf, args.font, args.min_font_size)

    print("Label replacement saved; semantic and visual review are still required.")
    print(f"Total text spans: {result['total_spans']}")
    print(f"Translated: {result['translated']}")
    print(f"Output: {args.output_pdf}")
    if result["unmatched_keys"]:
        print(f"Warning: {len(result['unmatched_keys'])} mapping keys were not found in the PDF.", file=sys.stderr)


if __name__ == "__main__":
    main()
