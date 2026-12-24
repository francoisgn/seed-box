# Image sources

The two README diagrams (functional and architecture) have their own sources
in [docs/diagrams/](../../diagrams/README.md).

## Module map

`modules*.svg` (light and dark) in `docs/assets/` are generated from code,
Excalidraw style:

- `gen.py OUTDIR`: layout as code, writes `modules.excalidraw` and its `-dark`
  variant. The light `.excalidraw` file is kept here: it opens at
  excalidraw.com for a quick edit (but the next `gen.py` run overwrites hand
  edits: change `gen.py` instead).
- `render.py OUTDIR NAME...`: exports each `.excalidraw` to `.svg` and a 2x
  `.png` through headless Chrome. It needs, next to it and not committed:
  `react.production.min.js`, `react-dom.production.min.js` (React 18),
  `excalidraw.production.min.js` + `excalidraw-assets/`
  (`@excalidraw/excalidraw@0.17.6`, `dist/`) and `fonts/Virgil.woff2`.

```sh
out=$(mktemp -d)
python3 gen.py "$out" && python3 render.py "$out" modules modules-dark
cp "$out"/*.svg ..
```

Update the module map in the same commit as a change to the modules or their
imports (see docs/internals.md, Modules).

## Dashboard screenshot

`dashboard.png` comes from `demo.py`: a fake library (sparse files,
placeholder titles), a fake qBittorrent and Prowlarr with three placeholder
trackers, a real collection, then headless Chrome. No network, no real name.

```sh
python3 docs/assets/src/demo.py "$(mktemp -d)" --png docs/assets/dashboard.png
```

## Social preview

`../social-preview.html` is the source of `../social-preview.png` (1280×640,
uploaded by hand in the repository Settings → Social preview):

```sh
"$CHROME" --headless --hide-scrollbars --force-device-scale-factor=1 \
  --window-size=1280,640 --virtual-time-budget=5000 \
  --screenshot=docs/assets/social-preview.png "file://$PWD/docs/assets/social-preview.html"
```
