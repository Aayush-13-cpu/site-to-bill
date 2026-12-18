#!/usr/bin/env python3
"""Build the project book: join src/*.html, render with headless Chrome, then fill TOC page numbers (2 passes).

Usage: python3 docs/project-book/build.py  -> docs/Site-to-Bill-Project-Book.pdf
Needs: google-chrome (or chromium) and pdftotext (poppler-utils). No Python packages.
"""
import html
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "Site-to-Bill-Project-Book.pdf"
TMP_HTML = HERE / "book.html"
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
SECTION = re.compile(r'<section class="(part|chapter|appendix)" id="([\w-]+)" data-label="([^"]+)" data-title="([^"]+)"')


def toc_html(sections, pages):
    rows = []
    for kind, sid, label, title in sections:
        pg = pages.get(sid, "000")
        if kind == "part":
            rows.append(f'<li class="toc-part"><a href="#{sid}"><span class="t">{label} · {title}</span>'
                        f'<span class="dots"></span><span class="pg">{pg}</span></a></li>')
        else:
            num = label.split()[-1]
            rows.append(f'<li class="toc-ch"><a href="#{sid}"><span class="n">{num}</span><span class="t">{title}</span>'
                        f'<span class="dots"></span><span class="pg">{pg}</span></a></li>')
    return "<ol>" + "".join(rows) + "</ol>"


def render(body, sections, pages):
    doc = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Site-to-Bill Project Book</title>'
           '<link rel="stylesheet" href="style.css"></head><body>'
           + body.replace("<!--TOC-->", toc_html(sections, pages)) + "</body></html>")
    TMP_HTML.write_text(doc, encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", f"--print-to-pdf={OUT}", TMP_HTML.as_uri()],
                   check=True, capture_output=True)


def locate(sections):
    """Page number of each section = first page with a line equal to its label and its title on that page."""
    text = subprocess.run(["pdftotext", str(OUT), "-"], capture_output=True, text=True, check=True).stdout
    pages = text.split("\f")
    squash = lambda s: re.sub(r"\s+", "", s).lower()  # letter-spaced labels extract as "PA R T I"
    found = {}
    for _kind, sid, label, title in sections:
        head = html.unescape(title).split()[0]
        for i, page in enumerate(pages):
            lines = [squash(ln) for ln in page.splitlines()]
            if squash(label) in lines and head.lower() in page.lower():
                found[sid] = i + 1
                break
        else:
            sys.exit(f"build.py: could not find the page for {label} ({title})")
    return found


def main():
    if not CHROME:
        sys.exit("build.py: google-chrome or chromium is required")
    body = "\n".join(p.read_text(encoding="utf-8") for p in sorted((HERE / "src").glob("*.html")))
    sections = SECTION.findall(body)
    render(body, sections, {})                 # pass 1: placeholder page numbers
    pages = locate(sections)
    render(body, sections, pages)              # pass 2: real page numbers
    assert locate(sections) == pages, "TOC page numbers shifted between passes"
    TMP_HTML.unlink()
    print(f"{OUT}  ({len(sections)} sections, {max(pages.values())}+ pages)")


if __name__ == "__main__":
    main()
