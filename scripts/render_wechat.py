#!/usr/bin/env python3
"""Render a focused Markdown subset as WeChat-friendly inline-styled HTML."""

from __future__ import annotations

import argparse
import html
import re
from pathlib import Path


FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',Arial,sans-serif"
MONO = "'SFMono-Regular',Consolas,'Liberation Mono',monospace"
ACCENT = "#CF5148"
TEXT = "#3F3F3F"
PAREN_TEXT = "#8A8A8A"
PAREN_RE = re.compile(r"(（[^（）]*）|\([^()]*\))")
REFERENCE_HEADING_RE = re.compile(
    r"^(?:#{1,3}\s*)?(?:相关链接|参考链接|引用链接|来源链接|参考资料)[：:]?\s*$"
)


def leaf(text: str) -> str:
    return f'<span leaf="">{text}</span>'


def styled_plain(text: str) -> str:
    rendered: list[str] = []
    for part in PAREN_RE.split(text):
        if not part:
            continue
        if PAREN_RE.fullmatch(part):
            rendered.append(f'<span style="color:{PAREN_TEXT};">{leaf(part)}</span>')
        else:
            rendered.append(leaf(part))
    return "".join(rendered)


def inline_markup(value: str, link_color: str = ACCENT) -> str:
    tokens: list[str] = []

    def stash(fragment: str) -> str:
        tokens.append(fragment)
        return f"\x00{len(tokens) - 1}\x00"

    value = html.escape(value.strip(), quote=True)
    value = re.sub(
        r"\[([^]]+)]\(([^)]+)\)",
        lambda m: stash(
            f'<a href="{html.escape(html.unescape(m.group(2)), quote=True)}" '
            f'style="color:{link_color};text-decoration:underline;word-break:break-all;">'
            f'{styled_plain(m.group(1))}</a>'
        ),
        value,
    )
    value = re.sub(
        r"`([^`]+)`",
        lambda m: stash(
            f'<span style="font-family:{MONO};font-size:14px;color:#A63D40;'
            f'background:#F6F6F6;padding:2px 5px;">{leaf(m.group(1))}</span>'
        ),
        value,
    )
    value = re.sub(
        r"\*\*(.+?)\*\*",
        lambda m: stash(f'<strong style="color:#222222;font-weight:700;">{styled_plain(m.group(1))}</strong>'),
        value,
    )
    value = re.sub(
        r"(?:\+\+|==)(.+?)(?:\+\+|==)",
        lambda m: stash(styled_plain(m.group(1))),
        value,
    )
    parts = re.split(r"(\x00\d+\x00)", value)
    rendered: list[str] = []
    for part in parts:
        token = re.fullmatch(r"\x00(\d+)\x00", part)
        if token:
            rendered.append(tokens[int(token.group(1))])
        elif part:
            rendered.append(styled_plain(part))
    return "".join(rendered)


def split_references(source: str) -> tuple[str, list[str]]:
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    heading_index = -1
    for index, line in enumerate(lines):
        if REFERENCE_HEADING_RE.fullmatch(line.strip()):
            heading_index = index
    if heading_index < 0:
        return source, []

    references: list[str] = []
    for line in lines[heading_index + 1 :]:
        value = line.strip()
        if not value:
            continue
        value = re.sub(r"^(?:[-+*]|\d+[.)])\s+", "", value)
        references.append(value)
    if not references:
        return source, []
    return "\n".join(lines[:heading_index]).rstrip(), references


def render_references(references: list[str]) -> str:
    if not references:
        return ""
    output = [
        f'<section style="margin:0 0 8px;font-family:{FONT};color:{PAREN_TEXT};text-align:justify;">',
        f'<p style="margin:0 0 18px;font-size:12px;font-weight:700;line-height:2;letter-spacing:1px;'
        f'text-align:justify;text-indent:0;">'
        f'{leaf("相关链接：")}</p>',
    ]
    for reference in references:
        is_url = re.fullmatch(r"https?://\S+", reference) is not None
        margin = "0 0 20px" if is_url else "0 0 4px"
        output.append(
            f'<p style="margin:{margin};font-size:12px;line-height:2;letter-spacing:1px;'
            f'color:{PAREN_TEXT};text-align:justify;text-indent:0;word-break:break-all;">'
            f'{inline_markup(reference, link_color=PAREN_TEXT)}</p>'
        )
    output.append("</section>")
    return "".join(output)


def paragraph(text: str) -> str:
    return (
        f'<p style="margin:0 0 24px;font-family:{FONT};font-size:16px;line-height:2;'
        f'color:{TEXT};letter-spacing:1px;text-align:justify;text-indent:0;word-break:break-word;">'
        f'{inline_markup(text)}</p>'
    )


def render_blocks(source: str) -> tuple[str, bool]:
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    output: list[str] = []
    paragraph_lines: list[str] = []
    list_items: list[tuple[str, str]] = []
    quote_lines: list[str] = []
    code_lines: list[str] = []
    code_language = ""
    in_code = False
    section_number = 0
    saw_divider = False

    def flush_paragraph() -> None:
        if paragraph_lines:
            output.append(paragraph(" ".join(item.strip() for item in paragraph_lines)))
            paragraph_lines.clear()

    def flush_list() -> None:
        if not list_items:
            return
        ordered = list_items[0][0] == "ordered"
        tag = "ol" if ordered else "ul"
        output.append(
            f'<{tag} style="margin:0 0 22px;padding-left:24px;font-family:{FONT};font-size:16px;'
            f'line-height:2;color:{TEXT};">'
        )
        for _, item in list_items:
            output.append(f'<li style="margin:0 0 8px;padding-left:4px;">{inline_markup(item)}</li>')
        output.append(f'</{tag}>')
        list_items.clear()

    def flush_code() -> None:
        language = html.escape(code_language or "code")
        output.append(
            f'<section style="margin:0 0 24px;background:{ACCENT};'
            'padding:13px 15px;overflow:hidden;">'
            f'<p style="margin:0 0 8px;font-family:{MONO};font-size:11px;color:#F7D7D4;">{leaf(language)}</p>'
        )
        for code_line in code_lines or [""]:
            safe = html.escape(code_line).replace(" ", "&#160;")
            output.append(
                f'<p style="margin:0;font-family:{MONO};font-size:13px;line-height:1.7;color:#FFFFFF;'
                f'word-break:break-all;">{leaf(safe)}</p>'
            )
        output.append('</section>')
        code_lines.clear()

    def flush_quote() -> None:
        if not quote_lines:
            return
        output.append(
            '<section style="display:flex;align-items:flex-start;margin:0 0 26px;padding:20px 18px;'
            'background:#F6F6F5;border-radius:6px;">'
            f'<p style="flex:0 0 24px;margin:0 10px 0 0;font-family:Georgia,serif;font-size:32px;'
            f'font-weight:700;line-height:1;color:{ACCENT};">{leaf("“")}</p>'
            '<section style="flex:1;min-width:0;">'
        )
        for index, quote_line in enumerate(quote_lines):
            margin = "0" if index == len(quote_lines) - 1 else "0 0 12px"
            output.append(
                f'<p style="margin:{margin};font-family:{FONT};font-size:15px;line-height:1.9;'
                f'color:#5A5A5A;">{inline_markup(quote_line)}</p>'
            )
        output.append('</section></section>')
        quote_lines.clear()

    for raw_line in lines:
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            flush_paragraph()
            flush_list()
            flush_quote()
            if in_code:
                flush_code()
                in_code = False
                code_language = ""
            else:
                in_code = True
                code_language = stripped[3:].strip()
            continue
        if in_code:
            code_lines.append(raw_line)
            continue
        if not stripped:
            flush_paragraph()
            flush_list()
            flush_quote()
            continue

        placeholder_match = re.fullmatch(r"【(?:图片|截图)(?:待补)?(?:[：:](.+))?】", stripped)
        if placeholder_match:
            flush_paragraph()
            flush_list()
            flush_quote()
            description = placeholder_match.group(1) or "此处补充原文图片"
            output.append(
                '<section style="margin:4px 0 24px;padding:24px 16px;border:1px dashed #D7D7D7;'
                'background:#FAFAFA;text-align:center;">'
                f'<p style="margin:0 0 5px;font-family:{FONT};font-size:13px;font-weight:700;'
                f'line-height:1.6;color:#999999;">{leaf("图片待补")}</p>'
                f'<p style="margin:0;font-family:{FONT};font-size:12px;line-height:1.6;color:#B8B8B8;">'
                f'{leaf(html.escape(description))}</p></section>'
            )
            continue

        image_match = re.fullmatch(r"!\[([^]]*)]\(([^)]+)\)", stripped)
        if image_match:
            flush_paragraph()
            flush_list()
            flush_quote()
            alt, src = image_match.groups()
            output.append(
                '<section style="margin:4px 0 8px;text-align:center;">'
                f'<span leaf=""><img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}" '
                'style="max-width:100%;height:auto;display:block;margin:0 auto;"></span></section>'
            )
            if alt:
                output.append(
                    f'<p style="margin:0 0 24px;text-align:center;font-family:{FONT};font-size:12px;'
                    f'line-height:1.6;color:#A5A5A5;">{leaf(html.escape(alt))}</p>'
                )
            continue

        heading = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            flush_list()
            flush_quote()
            level, title = len(heading.group(1)), heading.group(2)
            if level == 1:
                continue
            elif level == 2:
                section_number += 1
                output.append(
                    f'<section style="margin:38px 0 24px;padding:0 0 13px;">'
                    f'<p style="margin:0 0 9px;font-family:{MONO};font-size:12px;line-height:1.2;color:{ACCENT};">'
                    f'{leaf(f"{section_number:02d}")}</p>'
                    '<section style="border-top:2px dotted #D7D7D7;margin:0 0 11px;"></section>'
                    f'<p style="margin:0;font-family:{FONT};font-size:21px;font-weight:800;line-height:1.45;'
                    f'color:{ACCENT};">{inline_markup(title)}</p></section>'
                )
            else:
                output.append(
                    f'<p style="margin:28px 0 14px;padding:0 0 8px;border-bottom:1px solid #E5E5E5;'
                    f'font-family:{FONT};font-size:17px;font-weight:700;line-height:1.6;color:#222222;">'
                    f'{inline_markup(title)}</p>'
                )
            continue

        list_match = re.match(r"^(?:([-+*])|(\d+)[.)])\s+(.+)$", stripped)
        if list_match:
            flush_paragraph()
            flush_quote()
            kind = "ordered" if list_match.group(2) else "unordered"
            if list_items and list_items[0][0] != kind:
                flush_list()
            list_items.append((kind, list_match.group(3)))
            continue

        if stripped.startswith("> "):
            flush_paragraph()
            flush_list()
            quote_lines.append(stripped[2:])
            continue

        flush_quote()

        if re.fullmatch(r"(?:---+|\*\*\*+)", stripped):
            flush_paragraph()
            flush_list()
            saw_divider = True
            output.append(
                f'<p style="margin:38px 0;text-align:center;font-size:13px;line-height:1;color:{ACCENT};'
                f'letter-spacing:13px;">{leaf("◇ ◆ ◇")}</p>'
            )
            continue

        paragraph_lines.append(stripped)

    flush_paragraph()
    flush_list()
    flush_quote()
    if in_code:
        flush_code()
    return "".join(output), saw_divider


def render_document(source: str, include_divider: bool) -> str:
    body_source, references = split_references(source)
    blocks, saw_divider = render_blocks(body_source)
    divider = ""
    if include_divider and not saw_divider:
        divider = (
            f'<p style="margin:38px 0;text-align:center;font-size:13px;line-height:1;color:{ACCENT};'
            f'letter-spacing:13px;">{leaf("◇ ◆ ◇")}</p>'
        )
    return (
        f'<section style="max-width:100%;box-sizing:border-box;margin:0 auto;padding:24px 16px 36px;'
        f'background:#FFFFFF;font-family:{FONT};">{blocks}{divider}{render_references(references)}</section>\n'
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Markdown input file")
    parser.add_argument("-o", "--output", type=Path, help="Output HTML fragment")
    parser.add_argument("--no-divider", action="store_true", help="Do not append the closing diamond divider")
    args = parser.parse_args()

    output = args.output or args.input.with_name(f"{args.input.stem}-wechat.html")
    source = args.input.read_text(encoding="utf-8")
    rendered = render_document(source, not args.no_divider)
    output.write_text(rendered, encoding="utf-8")
    print(f"Rendered: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
