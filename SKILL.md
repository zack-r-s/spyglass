---
name: spyglass
description: >-
  Create, update, validate, and render interactive Spyglass architecture and
  code-level diagrams from spyglass.yaml / *.spyglass.yaml definitions as
  standalone Antigravity UI artifacts. Use when asked to map a codebase or
  system architecture, maintain a spyglass.yaml file, or render zoomable
  multi-perspective and sequence diagrams.
---

# Spyglass

Maintain a Spyglass YAML definition (`spyglass.yaml` or `<name>.spyglass.yaml`) in the workspace and compile it into a self-contained, interactive Antigravity HTML UI artifact:

- Nested containers with semantic zoom (collapse/expand with edge rollup)
- Code-level views (`file` → optional `symbol` → `callable`) with `Files | Symbols | Callables` depth zoom and an automatic `Code Map` tab
- Relation perspectives (LR/TB layout, edge bundling, path highlighting)
- Sequence perspectives (phase badges, step player, animated flow overlay)
- Smooth damped zoom, trackpad pinch/pan, and snap-to-node `Focus` (`Shift + Click` or `F`)
- Built-in inline SVG icons, detail levels (`Overview` / `Standard` / `Detailed`), search filter (`/`), and collapsible inspector drawer

Read [schema.md](./references/schema.md) when authoring or editing diagram YAML.

---

## Accuracy & Evidence Standards

Treat every modeled node and edge as an empirical claim about the system:

- **Source-grounded topology**: Every resource, `relations` edge, `sequence` step, `file` path, `line`, and `signature` must correspond directly to inspected source code, configuration/IaC manifests, runtime schemas, or explicit user statements.
- **No speculative connections**: Do not infer or synthesize call paths, data flows, queues, auth checks, or external integrations from naming conventions, framework defaults, or common patterns alone.
- **Explicit boundaries over assumptions**: When a target is dynamically dispatched, behind an uninspected boundary, or unverified, omit the unconfirmed edge and document the boundary or open question in `notes` / `description` (or ask the user) rather than guessing.
- **Cite outgoing code calls**: Attach `file:line` citations to outgoing code-level sequence steps so each hop is auditable.

---

## Code-Level Views (Optional Drill-Down)

When reasoning over fine-grained details (hot paths, state transitions, multi-file call chains), nest code-level resources inside architectural components:

- **Paradigm-agnostic hierarchy**: Use `level: file`, optional `level: symbol` (classes, structs, traits, interfaces, components, namespaces), and `level: callable` (functions, methods, handlers, hooks, closures). Omit `symbol` whenever callables live directly in a file.
- **Scoped drill-down**: Model only the files and callables relevant to the question or perspective rather than dumping an entire repository.
- **Depth zoom & Code Map**: Perspectives with `scope: code` (auto-inferred when at least half of participants are code-level) and the auto-generated `Code Map` tab expose a `Files | Symbols | Callables` depth toggle that rolls edges up to file or symbol boundaries.

---

## Workflows

### 1. Create a New Diagram

1. **Explore the system or codebase**: Identify languages, frameworks, entry points, layered packages, external actors, data stores, key runtime flows (sequence perspectives), and structural relationships (relation perspectives).
2. **Author `spyglass.yaml` (or `docs/<name>.spyglass.yaml`)** following [schema.md](./references/schema.md). In a git repo, capture `git remote -v` and `git rev-parse --short HEAD` in code citations and the `# REPO URL:` / `# COMMIT HASH:` footer.
3. **Validate, compile, and register the HTML artifact** (below).

### 2. Update an Existing Diagram

1. Check `git diff <old_hash>..HEAD` using `# COMMIT HASH:` (or re-inspect the codebase if untracked).
2. Update resources, edges, sequence steps, citation line numbers, and `# COMMIT HASH:`. Ask before adding or removing entire perspectives on large refactors unless requested.
3. Validate, compile, and re-register the HTML artifact.

### 3. Render an Existing Diagram

Compile any existing `spyglass.yaml` or JSON file directly to a standalone HTML artifact.

---

## Compile & Register Artifact

Run [compile_diagram.py](./scripts/compile_diagram.py):

```bash
python3 ~/.agents/skills/spyglass/scripts/compile_diagram.py \
  <path/to/spyglass.yaml> \
  --output <Artifact Directory Path>/<name>.html
```

Flags:
- `--validate`: Validate syntax, inheritance, and references without writing HTML.
- `--json-out <path>`: Also emit normalized JSON.
- `--lenient`: Downgrade unresolved reference errors to warnings.

### Artifact Registration (Required)

1. Call `edit_file` on `<Artifact Directory Path>/<name>.html`:
   - `Target`: `<!-- RENDER_STATUS: PENDING_ARTIFACT_REGISTER -->`
   - `Replacement`: `<!-- RENDER_STATUS: REGISTERED -->`
   - `ArtifactMetadata`: `{ "UserFacing": true, "RequestFeedback": false, "Summary": "<concise summary>" }`
2. Present as a standalone side-pane artifact (do **not** wrap in `<agent-embed>`). Link directly to both the YAML file and rendered HTML artifact.

---

## Verification Checklist

- [ ] Every resource, relation, and sequence step is grounded in inspected code, configuration, or explicit user input (no speculative connections).
- [ ] `compile_diagram.py` exited with code `0` and zero unresolved references.
- [ ] Output HTML was registered via `edit_file` with `UserFacing: true`.
- [ ] Response includes clickable `file://` links to both the source YAML and rendered `.html` artifact.
