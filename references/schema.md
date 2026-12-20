# Spyglass Diagram Schema

Spyglass uses a YAML (or compiled JSON) definition file—typically `spyglass.yaml` or `<name>.spyglass.yaml`—to define architecture resources, nested containment hierarchies, code-level drill-downs, relation perspectives, and sequence perspectives.

## 1. Top-Level Structure

```yaml
name: Example Platform          # Optional diagram title (defaults to filename)
subtitle: Architecture & Flows  # Optional short subtitle shown in header
description: |                  # Optional overview shown in Topology inspector
  High-level architecture of the platform.

resources:
- name: Package
  abstract: true
  style: dashed
  backgroundColor: "#fafafa"

- name: Client
  instanceOf: Package
  children:
  - name: Web App
    icon: Dev/react.svg

perspectives:
- name: Request Flow
  notes: |
    This perspective traces an end-to-end user request.
  sequence:
    start: User
    steps:
    - to: Web App
      label: Submit action
      description: |
        User triggers an action in `Web App`.
```

## 2. YAML Formatting Rules

1. **Compact block sequences**: Align list dashes (`- `) with their parent key rather than indenting an extra 2 spaces. Indented sequences are also parsed by the compiler, but compact block style is preferred:
   ```yaml
   resources:
   - name: Server
     children:
     - name: API Gateway
   ```
2. **Literal block scalars (`|`)**: Use `|` for multi-sentence `description` and `notes` fields. Write each paragraph as a single flowing line so rendered text does not show awkward hard-wrapped line breaks; use blank lines only between paragraphs.
3. **Code formatting in prose**: Wrap symbol names, filenames, and identifiers in backticks inside `description` and `notes` (e.g., `` `AuthService` ``). Never put backticks inside `label` values.
4. **Code citations & git footer**:
   - Outgoing code-level sequence steps may end their `description` with:
     ```markdown
     ##### [src/auth/service.ts:42](https://github.com/org/repo/blob/<hash>/src/auth/service.ts#L42)
     ```
   - Track the repository URL and commit hash at the bottom of the YAML file so updates can diff against it:
     ```yaml
     # PLEASE DO NOT REMOVE
     # REPO URL: https://github.com/org/repo
     # COMMIT HASH: abc1234
     ```

## 3. `resources` Section

Each item in `resources` is either an **abstract template** (`abstract: true`) or a **concrete resource** in the containment tree.

| Field | Type | Description |
| :--- | :--- | :--- |
| `name` | string (required) | Display label shown on the diagram node. |
| `id` | string | Unique identifier used in perspective references. Required when `name` contains `/`, `^`, `*`, `[`, `]`, or `,`, or when two resources share the same `name`. |
| `abstract` | boolean | When `true`, defines a reusable template inherited via `instanceOf` and is not rendered as a node. |
| `instanceOf` | string | Name or `id` of an abstract resource (or built-in `AWS::<Service>` / `AWS::<Service>::<Resource>`) to inherit `icon`, `color`, `backgroundColor`, `style`, `subtitle`, and `level` from. |
| `level` | string | Granularity tier: `"architecture"` (default), `"file"`, `"symbol"` (optional mid-level container such as class/struct/trait/component/namespace), or `"callable"` (function/method/handler/hook). |
| `file` | string | Relative source file path (e.g., `src/server/jobs.py`). Automatically inherited by nested `symbol` and `callable` children when omitted. |
| `line` | string/int | Source line number or range (e.g., `42` or `42-68`). |
| `signature` | string | Language-neutral callable or interface signature shown in `Standard`/`Detailed` modes and the inspector. |
| `subtitle` | string | Secondary badge/caption displayed beneath the node title. |
| `description` | string | 1–3 sentences explaining the resource's role and public API. |
| `icon` | string | Built-in icon path from Section 5 (e.g., `Dev/typescript.svg`, `Networking/server.svg`). |
| `color` | string | Accent color (CSS color name or `#hex`) for borders, badges, and edges. |
| `backgroundColor` | string | Subtle tint (`#hex`) for container backgrounds. |
| `style` | string | `"dashed"` for logical groupings, packages, or layer containers. |
| `children` | list | Nested child resources rendered inside this container. |

### 3.1 Code-Level Modeling (Paradigm-Agnostic)

Use `level: file`, optional `level: symbol`, and `level: callable` when drilling down from services/modules into source files and individual functions:

```yaml
# Functional / procedural (direct file -> callable)
- name: jobs.py
  level: file
  file: src/server/services/jobs.py
  children:
  - name: create_job
    level: callable
    line: 42
    signature: "create_job(workspace_id, doc_meta) -> JobRecord"

# OOP / trait / component-based (file -> symbol -> callable)
- name: TokenVerifier.ts
  level: file
  file: src/auth/TokenVerifier.ts
  children:
  - name: TokenVerifier
    level: symbol
    line: 12
    children:
    - name: verify
      level: callable
      line: 24
      signature: "verify(jwt: string): Promise<Principal>"
```

## 4. `perspectives` Section

Perspectives represent views over the `resources` tree. Two perspective kinds are supported (plus an automatic **Topology** tab, and an automatic **Code Map** tab whenever code-level resources are defined):

### 4.1 Relation Perspectives

Show structural dependencies, ownership, inheritance, or data flow across resources.

| Field | Type | Description |
| :--- | :--- | :--- |
| `name` | string (required) | Tab title (e.g., `Runtime Dependencies`). |
| `scope` | string | `"architecture"` or `"code"`. Auto-inferred as `"code"` when at least half of participants have `level` in `file`/`symbol`/`callable`. Enables the `Files` / `Symbols` / `Callables` depth zoom bar. |
| `color` | string | Default accent color for the perspective's edges. |
| `orientation` | string | `"leftToRight"` (default) or `"topToBottom"`. |
| `defaultArrowLabel` | string | Fallback label when a relation omits `label`. |
| `options` | mapping | Optional `{ arrowDirection: "forward" \| "backward", defaultArrowLabel: "..." }`. When `arrowDirection: backward`, arrows point from `to` toward `from` (useful for inheritance trees). |
| `notes` | string | Overview of what the perspective shows. Supports `[Other Perspective]` links that switch tabs on click. |
| `relations` | list | List of edge definitions (see below). |

Each relation item supports:
- `from`: resource `id` or `name` (comma-separated lists supported, e.g., `ServiceA, ServiceB`)
- `to`: resource `id` or `name` (comma-separated lists supported)
- `label`: short edge label (≤6 words)
- `description`: explanatory prose shown in the inspector
- `color`: optional edge color override
- `arrowDirection`: optional `"forward"` or `"backward"` override

### 4.2 Sequence Perspectives

Trace an end-to-end runtime flow step by step over the participating resource hierarchy.

| Field | Type | Description |
| :--- | :--- | :--- |
| `name` | string (required) | Verb-first flow title (e.g., `Process Order`). |
| `scope` | string | `"architecture"` or `"code"` (auto-inferred if omitted). |
| `notes` | string | Overview starting with `"This perspective..."`. In the first perspective, include an `#### Other Perspectives` section with `[Perspective Name] - description` entries. |
| `sequence` | mapping | `{ start: <resource>, steps: [...] }`. |

Step item properties inside `steps`:
- `to: <resource>`: Synchronous control transfer from current active resource to `<resource>`.
- `toAndBack: <resource>`: Call and automatic return in a single step; control remains on caller.
- `toAsync: <resource>`: Fire-and-forget async notification; renders dashed arrow; control remains on caller.
- `restartAt: <resource>`: Moves control to `<resource>` without drawing an arrow (for async workers or polling).
- `subSequence`: Visual phase wrapper `{ name, color, notes, steps }` that groups nested steps under a colored phase banner.
- `label`: Short caption for the step (≤6 words, no backticks).
- `description`: Detailed explanation (supports `` `code` `` and markdown links).
- `color`: Optional arrow color (use `gray` or `DimGray` for return-path hops).

## 5. Built-In Inline SVG Icon Catalog

All icons below render inline with zero external network dependencies.

### Languages (`Dev/*.svg`)
`Dev/bash.svg`, `Dev/c.svg`, `Dev/cplusplus.svg`, `Dev/csharp.svg`, `Dev/go.svg`, `Dev/java.svg`, `Dev/javascript.svg`, `Dev/python.svg`, `Dev/ruby.svg`, `Dev/rust.svg`, `Dev/swift.svg`, `Dev/typescript.svg`

### Frameworks & Libraries (`Dev/*.svg`)
`Dev/django.svg`, `Dev/express.svg`, `Dev/fastapi.svg`, `Dev/nestjs.svg`, `Dev/nextjs.svg`, `Dev/rails.svg`, `Dev/react.svg`, `Dev/spring.svg`, `Dev/svelte.svg`, `Dev/tailwindcss.svg`, `Dev/vuejs.svg`

### Databases & Data Stores (`Dev/*.svg`)
`Dev/clickhouse.svg`, `Dev/duckdb.svg`, `Dev/elasticsearch.svg`, `Dev/mongodb.svg`, `Dev/mysql.svg`, `Dev/postgresql.svg`, `Dev/redis.svg`, `Dev/sqlite.svg`, `Dev/supabase.svg`, `Dev/surrealdb.svg`

### Networking, Actors & Infrastructure (`Networking/*.svg`)
`Networking/browser-search.svg`, `Networking/cloud-hosting.svg`, `Networking/data-synchronization.svg`, `Networking/database.svg`, `Networking/encryption.svg`, `Networking/firewall.svg`, `Networking/hard-drive.svg`, `Networking/internet.svg`, `Networking/router.svg`, `Networking/server.svg`, `Networking/user.svg`, `Networking/web-server.svg`

### Code-Level Symbols (`Code/*.svg`)
`Code/file.svg`, `Code/function.svg`, `Code/type.svg`, `Code/data.svg`, `Code/event.svg` (also applied automatically as defaults when `level` is `file`, `symbol`, or `callable`).

### Cloud / Generic Fallbacks
- Any `AWS::*` `instanceOf` automatically receives a clean cloud service badge and icon fallback (compute, storage, database, queue, network, security, or generic AWS).
- Unlisted `Dev/*` or `Networking/*` paths gracefully resolve to a category-appropriate fallback icon.
