# Spyglass

Interactive, zoomable architecture and code-level diagram skill for Antigravity.

Spyglass compiles a concise YAML definition (`spyglass.yaml`) into a single self-contained HTML artifact with nested containers, multi-perspective relation graphs, step-through sequence flows, paradigm-agnostic code-level drill-down (`file` → optional `symbol` → `callable`), damped trackpad zoom, and snap-to-node focus.

## Install

```bash
git clone https://github.com/zack-r-s/spyglass.git ~/.agents/skills/spyglass
```

Requires Python 3 (standard library only; no third-party packages).

## CLI Usage

```bash
# Validate a diagram definition
python3 ~/.agents/skills/spyglass/scripts/compile_diagram.py \
  examples/sample.spyglass.yaml --validate

# Compile to a standalone HTML viewer
python3 ~/.agents/skills/spyglass/scripts/compile_diagram.py \
  examples/sample.spyglass.yaml --output spyglass.html
```

Options: `--validate`, `--output` / `-o`, `--json-out`, `--lenient`.

## Structure

- `SKILL.md` — Antigravity skill workflows, evidence standards, and artifact registration steps
- `references/schema.md` — Spyglass YAML schema and built-in inline SVG icon catalog
- `scripts/compile_diagram.py` — Zero-dependency YAML/JSON parser, validator, and HTML bundler
- `resources/viewer.html` — Self-contained interactive viewer template
- `examples/sample.spyglass.yaml` — Multi-perspective architecture and code-level example

## Viewer Controls

- **Trackpad / Mouse**: Pinch to zoom, horizontal swipe to pan, vertical scroll for soft zoom, drag to pan
- **Snap / Fit**: `Shift + Click` a node, click **Focus** (or press `F`), press `0` to fit all, `+`/`-` for zoom detents
- **Depth & Detail**: Switch `Files | Symbols | Callables` on code-scoped views and `Overview | Standard | Detailed` everywhere
- **Search & Inspector**: Press `/` to filter nodes; toggle the right inspector with **Info** or `✕`

## License

See [LICENSE](./LICENSE).
