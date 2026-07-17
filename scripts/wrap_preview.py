#!/usr/bin/env python3
"""Wrap a clean WeChat fragment in a browser preview with a copy button."""

from __future__ import annotations

import argparse
from pathlib import Path


TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: #eeeeee; color: #222; }}
    .toolbar {{ position: sticky; top: 0; z-index: 10; display: flex; justify-content: flex-end; padding: 12px 20px; background: rgba(255,255,255,.95); border-bottom: 1px solid #ddd; }}
    button {{ border: 0; border-radius: 4px; background: #ff5357; color: #fff; padding: 10px 18px; font: 600 14px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; cursor: pointer; }}
    button:focus-visible {{ outline: 3px solid #8ddba5; outline-offset: 2px; }}
    main {{ width: min(100%, 677px); min-height: 100vh; margin: 24px auto; background: #fff; box-shadow: 0 8px 28px rgba(0,0,0,.08); }}
    @media (max-width: 720px) {{ main {{ margin: 0 auto; box-shadow: none; }} .toolbar {{ padding: 8px 12px; }} }}
  </style>
</head>
<body>
  <div class="toolbar"><button id="copy" type="button">复制到公众号</button></div>
  <main id="article">{fragment}</main>
  <script>
    const button = document.getElementById('copy');
    button.addEventListener('click', async () => {{
      const article = document.getElementById('article');
      let copied = false;
      try {{
        const item = new ClipboardItem({{
          'text/html': new Blob([article.innerHTML], {{ type: 'text/html' }}),
          'text/plain': new Blob([article.innerText], {{ type: 'text/plain' }})
        }});
        await navigator.clipboard.write([item]);
        copied = true;
      }} catch (modernError) {{
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(article);
        selection.removeAllRanges();
        selection.addRange(range);
        try {{ copied = document.execCommand('copy'); }} catch (legacyError) {{ copied = false; }}
        selection.removeAllRanges();
      }}
      button.textContent = copied ? '已复制，去公众号粘贴' : '请手动复制正文';
    }});
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path, help="Clean HTML fragment")
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.html.with_name(f"{args.html.stem}-preview.html")
    fragment = args.html.read_text(encoding="utf-8")
    output.write_text(TEMPLATE.format(title=args.html.stem, fragment=fragment), encoding="utf-8")
    print(f"Preview: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
