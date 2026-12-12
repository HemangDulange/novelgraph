"""Capture README screenshots and the scrubber GIF from the built viewer.

Usage: python scripts/capture.py        (after `cd web && npm run build`)
Needs: playwright (pip), a Chromium/Chrome (Playwright's own, or CHROME_PATH), ffmpeg.
Writes docs/screenshots/*.png and docs/screenshots/scrubber.gif.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
PORT = 4179
BASE = f"http://localhost:{PORT}/novelgraph/"

SHOTS = [
    # name, hash, viewport, wait (ms)
    ("library", "#/", (1280, 900), 1200),
    ("dracula-mid-book", "#/book/dracula?ch=14", (1280, 1060), 4500),
    ("character-panel", "#/book/pride-and-prejudice?ch=40&c=elizabeth-bennet", (1280, 1060), 4500),
    ("pride-and-prejudice-chapter-1", "#/book/pride-and-prejudice?ch=1", (1280, 1060), 4500),
    ("pride-and-prejudice-final", "#/book/pride-and-prejudice?ch=61", (1280, 1060), 4500),
    ("phone", "#/book/little-women?ch=30&c=jo-march", (390, 844), 4500),
]


def chrome_path() -> str | None:
    for p in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium"):
        if p and Path(p).exists():
            return p
    return None  # Playwright's bundled Chromium


def wait_for_server(url: str, timeout: float = 30) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never proxy localhost
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            opener.open(url, timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"preview server did not start at {url}")


def stage_clip(page: Page) -> dict:
    """Scrubber, insights and graph: the part of the page the GIF shows."""
    top = page.locator(".scrubber").bounding_box()
    graph = page.locator(".graph-wrap").bounding_box()
    return {
        "x": graph["x"] - 8,
        "y": top["y"] - 8,
        "width": graph["width"] + 16,
        "height": graph["y"] + graph["height"] - top["y"] + 16,
    }


def capture_gif(page: Page, frames_dir: Path, out: Path) -> None:
    page.set_viewport_size({"width": 1000, "height": 980})
    page.goto(BASE + "#/book/pride-and-prejudice?ch=1")
    page.wait_for_timeout(4000)
    clip = stage_clip(page)
    n = 0

    def snap(count: int, gap: int) -> None:
        nonlocal n
        for _ in range(count):
            page.screenshot(path=str(frames_dir / f"f{n:04d}.jpg"), type="jpeg", quality=88, clip=clip)
            n += 1
            page.wait_for_timeout(gap)

    snap(4, 150)  # hold on chapter 1
    for ch in list(range(4, 62, 4)) + [61]:
        page.evaluate(f"window.location.hash = '#/book/pride-and-prejudice?ch={ch}'")
        snap(3, 260)
    snap(8, 150)  # hold on the final network
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-framerate",
            "6",
            "-i",
            str(frames_dir / "f%04d.jpg"),
            "-vf",
            "scale=600:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=48:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
            str(out),
        ],
        check=True,
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        ["npx", "vite", "preview", "--port", str(PORT), "--strictPort"],
        cwd=ROOT / "web",
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_server(BASE)
        with sync_playwright() as p:
            exe = chrome_path()
            browser = (
                p.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else p.chromium.launch()
            )
            page = browser.new_page(device_scale_factor=1)
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            for name, h, (w, hh), wait in SHOTS:
                page.set_viewport_size({"width": w, "height": hh})
                page.goto(BASE + h)
                page.wait_for_timeout(wait)
                page.screenshot(path=str(OUT / f"{name}.png"), full_page=name in ("library", "phone"))
                print("saved", name)
            frames = Path(tempfile.mkdtemp())
            try:
                capture_gif(page, frames, OUT / "scrubber.gif")
                print("saved scrubber.gif")
            finally:
                shutil.rmtree(frames, ignore_errors=True)
            browser.close()
            if errors:
                raise SystemExit(f"page errors: {errors}")
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
