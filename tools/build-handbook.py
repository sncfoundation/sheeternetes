#!/usr/bin/env python3
"""Builds the Sheeternetes handbook from the repository's own documentation.

The handbook is not a second copy of the docs that could fall behind: every
chapter is a section of README.md (split at its `## ` headings), INSTALL.md, or a file of
docs/, rendered at build time. The Russian handbook is built the same way from
web/handbook/ru/*.md.

    tools/build-handbook.py <output directory>
"""
import html
import pathlib
import re
import sys

import markdown

ROOT = pathlib.Path(__file__).resolve().parent.parent
GITHUB = "https://github.com/sncfoundation/sheeternetes/blob/master/"

PAGE = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — Sheeternetes handbook</title>
<link rel="stylesheet" href="{up}handbook.css"><link rel="icon" href="{up}../logo.svg">
</head><body>
<header class="top"><img src="{up}../logo.svg" alt=""><span class="name">Sheeternetes handbook</span>
<nav><a href="{up}../labs/">Labs</a><a href="{home}">Contents</a>{other}</nav></header>
<main>{nav}{body}{nav}</main>
</body></html>
"""

CSS = """body{margin:0;font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#202124}
header.top{display:flex;align-items:center;gap:.75rem;padding:.6rem 1rem;border-bottom:1px solid #dadce0}
header.top img{width:28px;height:28px}header.top .name{font-weight:600}
header.top nav{margin-left:auto;display:flex;gap:1rem}
main{max-width:52rem;margin:1.5rem auto 4rem;padding:0 1rem}
a{color:#1a73e8}pre{background:#f6f8fa;padding:.8rem;overflow:auto;border-radius:6px}
code{font:13.5px ui-monospace,SFMono-Regular,Menlo,monospace}
table{border-collapse:collapse;margin:1rem 0}td,th{border:1px solid #dadce0;padding:.3rem .6rem;vertical-align:top}
blockquote{margin:1rem 0;padding:.2rem 1rem;border-left:4px solid #188038;background:#f6fbf7}
img{max-width:100%}.pager{display:flex;justify-content:space-between;margin:1.5rem 0;font-size:.95rem}
ol.toc li{margin:.35rem 0}
"""


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s or "chapter"


def split_readme(text: str) -> list[tuple[str, str]]:
    """README.md -> [(title, markdown)]; the part before the first `## ` is the introduction."""
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    chapters = [("Introduction", parts[0])]
    for i in range(1, len(parts), 2):
        chapters.append((parts[i].strip(), "## " + parts[i] + parts[i + 1]))
    return chapters


def links_to_github(md: str) -> str:
    """Relative links of the repository point at GitHub: the handbook is served elsewhere."""
    def fix(m):
        target = m.group(2)
        if re.match(r"^(https?:|mailto:|#)", target):
            return m.group(0)
        return f"{m.group(1)}({GITHUB}{target})"
    return re.sub(r"(\[[^\]]*\])\(([^)\s]+)\)", fix, md)


def render(md: str) -> str:
    return markdown.markdown(links_to_github(md), extensions=["tables", "fenced_code"], output_format="html")


def build(chapters, out: pathlib.Path, lang: str, title: str, up: str, other: str) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    pages = []
    seen = set()
    for t, md in chapters:
        s = slug(t)
        while s in seen:
            s += "-2"
        seen.add(s)
        pages.append((t, s, md))
    for i, (t, s, md) in enumerate(pages):
        prev = f'<a href="{pages[i-1][1]}.html">&larr; {html.escape(pages[i-1][0])}</a>' if i else "<span></span>"
        nxt = f'<a href="{pages[i+1][1]}.html">{html.escape(pages[i+1][0])} &rarr;</a>' if i + 1 < len(pages) else "<span></span>"
        nav = f'<div class="pager">{prev}{nxt}</div>'
        body = render(md)
        if not body.lstrip().startswith("<h"):
            body = f"<h1>{html.escape(t)}</h1>" + body
        (out / f"{s}.html").write_text(PAGE.format(lang=lang, title=html.escape(t), up=up, home="index.html",
                                                   other=other, nav=nav, body=body), encoding="utf-8")
    toc = "".join(f'<li><a href="{s}.html">{html.escape(t)}</a></li>' for t, s, _ in pages)
    body = f"<h1>{html.escape(title)}</h1><ol class=\"toc\">{toc}</ol>"
    (out / "index.html").write_text(PAGE.format(lang=lang, title=html.escape(title), up=up, home="index.html",
                                                other=other, nav="", body=body), encoding="utf-8")
    return [s for _, s, _ in pages]


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: build-handbook.py <output directory>")
    out = pathlib.Path(sys.argv[1])
    en = split_readme((ROOT / "README.md").read_text(encoding="utf-8"))
    en.insert(1, ("Installing Sheeternetes", (ROOT / "INSTALL.md").read_text(encoding="utf-8")))
    for doc in sorted((ROOT / "docs").glob("*.md")):
        if doc.name.endswith(".ru.md"):
            continue
        text = doc.read_text(encoding="utf-8")
        m = re.search(r"^# (.+)$", text, flags=re.M)
        en.append((m.group(1).strip() if m else doc.stem, text))
    (out / "handbook").mkdir(parents=True, exist_ok=True)
    (out / "handbook" / "handbook.css").write_text(CSS, encoding="utf-8")
    pages = build(en, out / "handbook", "en", "Sheeternetes handbook", "", '<a href="../ru/handbook/">RU</a>')

    ru = []
    for doc in sorted((ROOT / "web/handbook/ru").glob("*.md")):
        text = doc.read_text(encoding="utf-8")
        m = re.search(r"^# (.+)$", text, flags=re.M)
        ru.append((m.group(1).strip() if m else doc.stem, text))
    if not ru:
        sys.exit("web/handbook/ru/ is empty: the Russian handbook has no chapters")
    (out / "ru" / "handbook").mkdir(parents=True, exist_ok=True)
    (out / "ru" / "handbook" / "handbook.css").write_text(CSS, encoding="utf-8")
    build(ru, out / "ru" / "handbook", "ru", "Sheeternetes handbook (RU)", "", '<a href="../../handbook/">EN</a>')
    # the Russian pages sit one level deeper: fix the shared relative paths
    for p in (out / "ru" / "handbook").glob("*.html"):
        t = p.read_text(encoding="utf-8").replace('href="../labs/"', 'href="../../labs/"') \
                                         .replace('href="../logo.svg"', 'href="../../logo.svg"') \
                                         .replace('src="../logo.svg"', 'src="../../logo.svg"')
        p.write_text(t, encoding="utf-8")
    print(f"  handbook: {len(pages)} chapters in English, {len(ru)} in Russian")


if __name__ == "__main__":
    main()
