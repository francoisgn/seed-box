# README diagrams

`functional*.svg` (how a library gets seeded) and `architecture*.svg` (what
seedbox is made of), light and dark, are generated from code, Excalidraw style.
The module map has its own generator in
[../assets/src/](../assets/src/README.md).

- `gen.py OUTDIR`: layout as code, writes the four `.excalidraw` scenes. Seeds
  are fixed: a second run gives the same files. The scenes open at
  excalidraw.com, but the next run overwrites hand edits: change `gen.py`.
- `render.py OUTDIR NAME...`: exports each scene to a self-contained `.svg`
  (Excalifont embedded, no external URL) and a 2x `.png` preview, through
  headless Chrome (`$CHROME`, default: the macOS location).

| Diagram | Code it follows |
|---|---|
| `functional` | `cli.py` (service, API), `collect.py`, `actions.py`, `match.py`, `create.py`, `upload.py`; defaults in `config.py` |
| `architecture` | the repository layout, `.github/workflows/`, `deploy/deploy.sh`, `compose.example.yaml`, and the imports and API clients of `seedbox/` |

Update a diagram in the same commit as the change it describes. No real tracker
name, release name, title or host in a label.

## Regenerate

`render.py` needs a tools folder that is not committed (`$EXCALIDRAW_TOOLS`).
Build it once, outside the repository (Node.js and npm required):

```sh
tools=$HOME/.cache/excalidraw-tools && mkdir -p "$tools" && cd "$tools"
npm init -y >/dev/null
npm install --no-fund --no-audit --save-exact \
  @excalidraw/excalidraw@0.18.0 react@18.3.1 react-dom@18.3.1 esbuild@0.25.12
printf '%s\n' 'export { exportToSvg } from "@excalidraw/excalidraw";' >entry.js
npx esbuild entry.js --bundle --minify --format=iife --global-name=ExcalidrawLib \
  --define:process.env.NODE_ENV='"production"' --define:import.meta.env='{}' \
  --define:import.meta.url='"http://localhost/"' --loader:.css=empty \
  --outfile=excalidraw.bundle.js
mkdir -p fonts && cp -R node_modules/@excalidraw/excalidraw/dist/prod/fonts/Excalifont fonts/
```

Then, from the root of the repository:

```sh
python3 docs/diagrams/gen.py docs/diagrams
EXCALIDRAW_TOOLS=$HOME/.cache/excalidraw-tools python3 docs/diagrams/render.py docs/diagrams \
  functional functional-dark architecture architecture-dark
rm docs/diagrams/*.png   # previews: look at them, do not commit them
```
