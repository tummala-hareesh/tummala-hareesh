"""Photograph every live project into assets/, as listed in snapshots.yml.

    python snapshots/capture.py            # all
    python snapshots/capture.py lease      # only files starting with "lease"

A shot that fails keeps its old image; the others still update, and the exit code is 1.
"""
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from PIL import Image

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
SIZE = (540, 300)             # the card's slideshow
VIEWPORT = {"width": 1080, "height": 600}
MAX_BYTES = 40 * 1024         # profile-tiles rejects anything bigger
NAV_TIMEOUT = 90_000          # Render's free tier can take a minute to wake


def load(path=HERE / "snapshots.yml"):
    return yaml.safe_load(Path(path).read_text())


def to_webp(png):
    """Shrink a screenshot to card size, lowering quality until it fits the limit."""
    img = Image.open(io.BytesIO(png)).convert("RGB").resize(SIZE, Image.LANCZOS)
    if len(img.getcolors(SIZE[0] * SIZE[1])) < 16:
        raise ValueError("the page looks blank")
    for quality in range(82, 20, -10):
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=quality, method=6)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue()
    raise ValueError(f"cannot fit {MAX_BYTES} bytes")


def photograph(shot):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport=VIEWPORT, reduced_motion="reduce")
            page.set_default_timeout(15_000)
            response = page.goto(shot["url"], timeout=NAV_TIMEOUT)
            if not response or not response.ok:
                raise ValueError(f"HTTP {response.status if response else 'no response'}")
            for name in shot.get("steps", []):
                page.get_by_role("button", name=name).first.click()
            if "scroll" in shot:
                page.locator(shot["scroll"]).evaluate("e => e.scrollIntoView({behavior: 'instant', block: 'start'})")
            page.get_by_text(shot["expect"]).filter(visible=True).first.wait_for()
            page.evaluate("document.fonts.ready.then(() => true)")
            page.wait_for_timeout(1500)
            return page.screenshot()
        finally:
            browser.close()


def capture(shot, assets=ASSETS, camera=photograph):
    """Return None on success, or a one-line problem. The old file is only replaced by a good new one."""
    try:
        data = to_webp(camera(shot))
    except Exception as e:  # any one site may be down; the rest must still update
        return f"{shot['file']}: {str(e).splitlines()[0]}"
    (Path(assets) / shot["file"]).write_bytes(data)
    return None


def main(argv):
    shots = [s for s in load() if not argv or s["file"].startswith(tuple(argv))]
    if not shots:
        print("no snapshot matches", argv)
        return 1
    with ThreadPoolExecutor(4) as pool:
        problems = [p for p in pool.map(capture, shots) if p]
    print(f"{len(shots) - len(problems)} of {len(shots)} snapshots updated")
    for p in problems:
        print(f"::error::{p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
