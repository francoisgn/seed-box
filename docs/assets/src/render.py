#!/usr/bin/env python3
"""Export .excalidraw files to .svg (fonts embedded) and .png 2x.

Usage: python3 render.py OUTDIR name [name...]
Uses headless Google Chrome + the Excalidraw 0.17.6 UMD bundle in this folder.
"""

import base64
import functools
import html
import http.server
import json
import os
import re
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
# Headless Chrome/Chromium: $CHROME, else the macOS default location.
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


FONTS = {n: b64(os.path.join(HERE, "fonts", f"{n}.woff2")) for n in ("Virgil",)}

PAGE = """<!doctype html><meta charset="utf-8">
<style>
@font-face{font-family:"Virgil";src:url(data:font/woff2;base64,%(virgil)s)}
</style>
<script>window.EXCALIDRAW_ASSET_PATH = "/";</script>
<script src="react.production.min.js"></script>
<script src="react-dom.production.min.js"></script>
<script src="excalidraw.production.min.js"></script>
<textarea id="out"></textarea>
<script>
const scene = %(scene)s;
(async () => {
  try {
    await document.fonts.load('20px Virgil');
    const svg = await ExcalidrawLib.exportToSvg({
      elements: scene.elements,
      appState: {...scene.appState, exportBackground: true,
                 exportWithDarkMode: false, exportEmbedScene: false},
      files: {}, exportPadding: 24});
    document.getElementById('out').textContent = svg.outerHTML;
  } catch (e) {
    document.getElementById('out').textContent = 'ERROR ' + e + ' ' + e.stack;
  }
})();
</script>
"""


def font_css():
    return "".join(
        f'@font-face{{font-family:"{n}";src:url(data:font/woff2;base64,{d}) format("woff2")}}' for n, d in FONTS.items()
    )


def export(out, name):
    with open(os.path.join(out, name + ".excalidraw")) as f:
        scene = json.load(f)
    page = os.path.join(HERE, "_render.html")
    with open(page, "w") as f:
        f.write(PAGE % {"virgil": FONTS["Virgil"], "scene": json.dumps(scene)})
    dom = subprocess.run(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--allow-file-access-from-files",
            "--virtual-time-budget=15000",
            "--dump-dom",
            f"http://127.0.0.1:{PORT}/_render.html",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    ).stdout
    os.remove(page)
    m = re.search(r'<textarea id="out">(.*?)</textarea>', dom, re.S)
    svg = html.unescape(m.group(1)) if m else ""
    if not svg.startswith("<svg"):
        sys.exit(f"{name}: export failed: {svg[:500] or dom[-500:]}")
    # replace Excalidraw's remote font-face rules by embedded fonts
    svg = re.sub(
        r'<style class="style-fonts">.*?</style>',
        '<style class="style-fonts">' + font_css() + "</style>",
        svg,
        flags=re.S,
    )
    if "style-fonts" not in svg:
        svg = svg.replace("<defs>", "<defs><style>" + font_css() + "</style>", 1)
    svg_path = os.path.join(out, name + ".svg")
    with open(svg_path, "w") as f:
        f.write(svg)
    w = float(re.search(r'width="([\d.]+)"', svg).group(1))
    h = float(re.search(r'height="([\d.]+)"', svg).group(1))
    subprocess.run(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={int(w + 0.99)},{int(h + 0.99)}",
            "--force-device-scale-factor=2",
            "--screenshot=" + os.path.join(out, name + ".png"),
            "file://" + svg_path,
        ],
        capture_output=True,
        timeout=120,
    )
    print(f"{name}: {int(w)}x{int(h)} svg {len(svg) // 1024} KiB")


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    h = functools.partial(Quiet, directory=HERE)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def main():
    global PORT
    PORT = serve()
    out = os.path.abspath(sys.argv[1])
    for name in sys.argv[2:]:
        export(out, name)


if __name__ == "__main__":
    main()
