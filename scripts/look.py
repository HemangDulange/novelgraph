"""Quick visual check: screenshot a few views of the built viewer (dev aid)."""

import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/novelgraph/"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/look"
views = [
    ("library", "#/", 1280, 860),
    ("pp-ch20", "#/book/pride-and-prejudice?ch=20", 1280, 860),
    ("pp-panel", "#/book/pride-and-prejudice?ch=40&c=elizabeth-bennet", 1280, 860),
    ("phone", "#/book/dracula?ch=14", 390, 844),
    ("phone-lib", "#/", 390, 844),
]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for name, h, w, hh in views:
        page = b.new_page(viewport={"width": w, "height": hh})
        errs = []
        page.on("console", lambda m, errs=errs: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
        page.goto(BASE + h)
        page.wait_for_timeout(3500)
        page.screenshot(path=f"{OUT}-{name}.png", full_page=True)
        print(name, "errors:", errs)
        page.close()
    b.close()
