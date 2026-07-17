#!/usr/bin/env python3
"""Extract DOCX paragraphs, simple tables, and images into Markdown."""

from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
W = "{%s}" % NS["w"]
R = "{%s}" % NS["r"]


def paragraph_markdown(node: ET.Element, relationships: dict[str, str], media_dir: Path, archive: zipfile.ZipFile) -> list[str]:
    style_node = node.find("./w:pPr/w:pStyle", NS)
    style = style_node.get(W + "val", "") if style_node is not None else ""
    prefix = ""
    lowered = style.lower()
    if "heading1" in lowered or "标题1" in style:
        prefix = "# "
    elif "heading2" in lowered or "标题2" in style:
        prefix = "## "
    elif "heading3" in lowered or "标题3" in style:
        prefix = "### "
    elif node.find("./w:pPr/w:numPr", NS) is not None:
        prefix = "- "

    parts: list[str] = []
    for child in node.iter():
        if child.tag == W + "t" and child.text:
            parts.append(child.text)
        elif child.tag == "{%s}blip" % NS["a"]:
            rel_id = child.get(R + "embed")
            target = relationships.get(rel_id or "", "")
            if target:
                source_name = "word/" + target.lstrip("/")
                destination = media_dir / Path(target).name
                with archive.open(source_name) as source, destination.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
                parts.append(f"\n\n![]({media_dir.name}/{destination.name})\n\n")
    text = "".join(parts).strip()
    return [prefix + text] if text else []


def table_markdown(node: ET.Element) -> list[str]:
    rows: list[list[str]] = []
    for row in node.findall("./w:tr", NS):
        cells: list[str] = []
        for cell in row.findall("./w:tc", NS):
            value = " ".join(text.text or "" for text in cell.findall(".//w:t", NS)).strip()
            cells.append(value.replace("|", "\\|"))
        if cells:
            rows.append(cells)
    if not rows:
        return []
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows[1:])
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docx", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.docx.with_suffix(".md")
    media_dir = output.with_name(f"{output.stem}_media")

    with zipfile.ZipFile(args.docx) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
        relationships: dict[str, str] = {}
        try:
            rels = ET.fromstring(archive.read("word/_rels/document.xml.rels"))
            for rel in rels:
                relationships[rel.get("Id", "")] = rel.get("Target", "")
        except KeyError:
            pass
        if any("media/" in target for target in relationships.values()):
            media_dir.mkdir(parents=True, exist_ok=True)

        markdown: list[str] = []
        body = document.find("./w:body", NS)
        if body is None:
            raise SystemExit("DOCX has no document body")
        for child in body:
            if child.tag == W + "p":
                markdown.extend(paragraph_markdown(child, relationships, media_dir, archive))
            elif child.tag == W + "tbl":
                markdown.extend(table_markdown(child))
            if markdown and markdown[-1] != "":
                markdown.append("")

    output.write_text("\n".join(markdown).rstrip() + "\n", encoding="utf-8")
    print(f"Extracted: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
