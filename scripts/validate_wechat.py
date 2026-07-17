#!/usr/bin/env python3
"""Validate a WeChat HTML fragment against conservative compatibility rules."""

from __future__ import annotations

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path


ALLOWED_TAGS = {"section", "p", "span", "strong", "a", "img", "ol", "ul", "li", "br"}
VOID_TAGS = {"img", "br"}
FORBIDDEN_ATTRS = {"class", "id", "onclick", "onload", "onerror"}
FORBIDDEN_CSS = (
    "position:",
    "float:",
    "display:grid",
    "display: grid",
    "@media",
    "@keyframes",
    "var(",
    "url(",
)


class FragmentValidator(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, dict[str, str | None]]] = []
        self.errors: list[str] = []
        self.root_sections = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if not self.stack:
            if tag == "section":
                self.root_sections += 1
            else:
                self.errors.append(f"top-level tag must be <section>, found <{tag}>")
        if tag not in ALLOWED_TAGS:
            self.errors.append(f"forbidden or unsupported tag: <{tag}>")
        for name in attr_map:
            if name.lower() in FORBIDDEN_ATTRS or name.lower().startswith("on"):
                self.errors.append(f"forbidden attribute on <{tag}>: {name}")
        style = (attr_map.get("style") or "").lower().replace(" ", "")
        for fragment in FORBIDDEN_CSS:
            if fragment.replace(" ", "") in style:
                self.errors.append(f"forbidden CSS on <{tag}>: {fragment}")
        if tag == "span" and "leaf" in attr_map and attr_map.get("leaf") not in ("", None):
            self.errors.append('<span leaf> must use leaf=""')
        if tag == "img" and not attr_map.get("src"):
            self.errors.append("<img> is missing src")
        if tag not in VOID_TAGS:
            self.stack.append((tag, attr_map))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS:
            return
        if not self.stack:
            self.errors.append(f"unexpected closing tag: </{tag}>")
            return
        open_tag, _ = self.stack.pop()
        if open_tag != tag:
            self.errors.append(f"mismatched closing tag: expected </{open_tag}>, found </{tag}>")

    def handle_data(self, data: str) -> None:
        if not data.strip():
            return
        inside_leaf = any(tag == "span" and "leaf" in attrs for tag, attrs in self.stack)
        if not inside_leaf:
            snippet = re.sub(r"\s+", " ", data.strip())[:40]
            self.errors.append(f'text is not wrapped by <span leaf="">: {snippet!r}')

    def close(self) -> None:
        super().close()
        if self.stack:
            self.errors.append("unclosed tags: " + ", ".join(tag for tag, _ in self.stack))
        if self.root_sections != 1:
            self.errors.append(f"expected exactly one root <section>, found {self.root_sections}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()
    source = args.html.read_text(encoding="utf-8")
    validator = FragmentValidator()
    validator.feed(source)
    validator.close()
    if validator.errors:
        for error in validator.errors:
            print(f"ERROR: {error}")
        print(f"FAILED: {len(validator.errors)} error(s)")
        return 1
    print("PASS: 0 errors")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
