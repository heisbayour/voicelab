"""Rebuild GUIDE.pdf from GUIDE.md (run before each release).

Usage (from the repo root):  python dev/build_guide.py
Needs: the `markdown` package (pip install --user markdown) and Microsoft Edge.
Converts the guide to HTML with a clean light style, then prints it to PDF
with headless Edge. Same headings as the .md, so the two never drift.
"""
import html
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import markdown

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "GUIDE.md"
OUT = ROOT / "GUIDE.pdf"

EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.5;
       color: #1d2433; background: #fff; margin: 0; }
.cover { border-left: 6px solid #F5C518; padding: 4px 0 4px 16px; margin-bottom: 18px; }
.cover .brand { font-size: 9pt; letter-spacing: .12em; text-transform: uppercase; color: #0B1F3A; font-weight: 700; }
h1 { font-size: 22pt; color: #0B1F3A; margin: 4px 0 2px; line-height: 1.2; }
h2 { font-size: 14.5pt; color: #0B1F3A; margin: 22px 0 8px; padding-bottom: 4px;
     border-bottom: 2px solid #F5C518; break-after: avoid; }
h3 { font-size: 11.5pt; color: #0B1F3A; margin: 16px 0 6px; break-after: avoid; }
p { margin: 6px 0; }
ul, ol { margin: 6px 0; padding-left: 22px; }
li { margin: 2px 0; }
strong { color: #0B1F3A; }
a { color: #1a56b0; text-decoration: none; word-break: break-all; }
hr { border: 0; border-top: 1px solid #e3e6ec; margin: 18px 0; }
code { font-family: Consolas, "Cascadia Mono", monospace; font-size: 9pt;
       background: #f2f4f8; border-radius: 3px; padding: 1px 4px; word-break: break-word; }
pre { background: #f6f7fa; border: 1px solid #e3e6ec; border-left: 4px solid #0B1F3A;
      border-radius: 4px; padding: 8px 10px; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: 8.8pt; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 10px; font-size: 9.3pt; break-inside: auto; }
th { background: #0B1F3A; color: #fff; text-align: left; font-weight: 600; padding: 5px 7px; }
td { border-bottom: 1px solid #e3e6ec; padding: 5px 7px; vertical-align: top; }
tr { break-inside: avoid; }
tbody tr:nth-child(even) td { background: #fafbfc; }
"""


def find_edge():
    for p in EDGE_PATHS:
        if os.path.exists(p):
            return p
    sys.exit("Microsoft Edge not found. Install it or add its path to EDGE_PATHS.")


def build_html(md_text):
    lines = md_text.splitlines()
    title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("# ") else "Guide"
    body_md = "\n".join(lines[1:]) if lines and lines[0].startswith("# ") else md_text
    body = markdown.markdown(body_md, extensions=["tables", "fenced_code", "sane_lists"])
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{CSS}</style></head><body>
<div class="cover"><div class="brand">Voice Lab</div><h1>{html.escape(title)}</h1></div>
{body}
</body></html>"""


def main():
    page = build_html(SRC.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src = pathlib.Path(tmp) / "guide.html"
        src.write_text(page, encoding="utf-8")
        out_tmp = pathlib.Path(tmp) / "guide.pdf"
        cmd = [find_edge(), "--headless", "--disable-gpu", "--no-pdf-header-footer",
               "--print-to-pdf-no-header", f"--user-data-dir={tmp}\\edge",
               f"--print-to-pdf={out_tmp}", src.as_uri()]
        subprocess.run(cmd, check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Edge's launcher can exit before the PDF is written: wait for it.
        last, deadline = -1, time.time() + 90
        while time.time() < deadline:
            size = out_tmp.stat().st_size if out_tmp.exists() else 0
            if size and size == last:
                break
            last = size
            time.sleep(1.5)
        if not out_tmp.exists() or out_tmp.stat().st_size == 0:
            sys.exit("Edge did not produce a PDF.")
        time.sleep(1)
        OUT.write_bytes(out_tmp.read_bytes())
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
