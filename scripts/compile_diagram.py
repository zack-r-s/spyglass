#!/usr/bin/env python3
"""Compile a Spyglass YAML/JSON diagram into a standalone Antigravity HTML viewer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


class YamlParseError(ValueError):
    """Raised when the YAML subset parser encounters malformed syntax."""


def _strip_inline_comment(line: str) -> str:
    """Strip an unquoted YAML `#` comment (must start at col 0 or follow whitespace)."""
    in_single = False
    in_double = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "'" and not in_double:
            if in_single and i + 1 < n and line[i + 1] == "'":
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            if ch == '"' and i > 0 and line[i - 1] == "\\":
                pass
            else:
                in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if i == 0 or line[i - 1].isspace():
                return line[:i].rstrip()
        i += 1
    return line.rstrip()


def _unquote_scalar(raw: str) -> Any:
    """Parse a YAML scalar token into a Python primitive."""
    val = raw.strip()
    if not val:
        return ""
    if (val.startswith('"') and val.endswith('"')) or (
        val.startswith("'") and val.endswith("'")
    ):
        quote = val[0]
        inner = val[1:-1]
        if quote == "'":
            return inner.replace("''", "'")
        # Double-quoted escapes
        out: list[str] = []
        i = 0
        while i < len(inner):
            ch = inner[i]
            if ch == "\\" and i + 1 < len(inner):
                nxt = inner[i + 1]
                escapes = {
                    "n": "\n",
                    "t": "\t",
                    "r": "\r",
                    "\\": "\\",
                    '"': '"',
                    "/": "/",
                    "0": "\0",
                }
                if nxt in escapes:
                    out.append(escapes[nxt])
                    i += 2
                    continue
                if nxt == "u" and i + 5 < len(inner):
                    hex_part = inner[i + 2 : i + 6]
                    try:
                        out.append(chr(int(hex_part, 16)))
                        i += 6
                        continue
                    except ValueError:
                        pass
            out.append(ch)
            i += 1
        return "".join(out)

    # Flow list or flow dict
    if val.startswith("[") and val.endswith("]"):
        return _parse_flow_list(val[1:-1])
    if val.startswith("{") and val.endswith("}"):
        return _parse_flow_dict(val[1:-1])

    lower = val.lower()
    if lower in ("true", "yes", "on"):
        return True
    if lower in ("false", "no", "off"):
        return False
    if lower in ("null", "~"):
        return None
    if re.fullmatch(r"-?[0-9]+", val):
        try:
            return int(val)
        except ValueError:
            pass
    if re.fullmatch(r"-?[0-9]+\.[0-9]+", val):
        try:
            return float(val)
        except ValueError:
            pass
    return val


def _split_flow_items(inner: str) -> list[str]:
    """Split comma-separated flow items respecting quotes and nested brackets."""
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    in_single = False
    in_double = False
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single and (i == 0 or inner[i - 1] != "\\"):
            in_double = not in_double
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth = max(0, depth - 1)
            elif ch == "," and depth == 0:
                token = "".join(buf).strip()
                if token:
                    items.append(token)
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _parse_flow_list(inner: str) -> list[Any]:
    return [_unquote_scalar(item) for item in _split_flow_items(inner)]


def _parse_flow_dict(inner: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in _split_flow_items(inner):
        idx = _find_mapping_colon(item)
        if idx == -1:
            raise YamlParseError(f"Invalid flow mapping entry: {item!r}")
        key = str(_unquote_scalar(item[:idx].strip()))
        val = _unquote_scalar(item[idx + 1 :].strip())
        result[key] = val
    return result


def _find_mapping_colon(text: str) -> int:
    """Return index of key:value separator colon outside quotes/brackets, or -1."""
    in_single = False
    in_double = False
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single and (i == 0 or text[i - 1] != "\\"):
            in_double = not in_double
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth = max(0, depth - 1)
            elif ch == ":" and depth == 0:
                if i + 1 == n or text[i + 1].isspace():
                    return i
        i += 1
    return -1


def _is_sequence_line(stripped: str) -> bool:
    return stripped == "-" or stripped.startswith("- ")


class _YamlParser:
    """Indentation-aware parser for Spyglass YAML (including compact sequences)."""

    def __init__(self, text: str) -> None:
        self.lines: list[tuple[int, int, str]] = []  # (line_no, indent, stripped_no_comment)
        self.raw_lines: list[str] = text.splitlines()
        for line_no, raw in enumerate(self.raw_lines, start=1):
            if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
                raise YamlParseError(f"Line {line_no}: tabs are not allowed for indentation")
            cleaned = _strip_inline_comment(raw)
            stripped = cleaned.lstrip(" ")
            if not stripped:
                continue
            if stripped in ("---", "..."):
                continue
            indent = len(cleaned) - len(stripped)
            self.lines.append((line_no, indent, stripped))
        self.pos = 0

    def _peek(self) -> tuple[int, int, str] | None:
        if self.pos < len(self.lines):
            return self.lines[self.pos]
        return None

    def parse(self) -> Any:
        nxt = self._peek()
        if nxt is None:
            return {}
        _, indent, stripped = nxt
        if _is_sequence_line(stripped):
            return self._parse_sequence(indent)
        return self._parse_mapping(indent)

    def _parse_block_scalar(self, header: str, parent_indent: int, start_line_no: int) -> str:
        style = header[0]  # '|' or '>'
        chomp = ""
        explicit_indent: int | None = None
        for ch in header[1:]:
            if ch in ("-", "+"):
                chomp = ch
            elif ch.isdigit():
                explicit_indent = int(ch)

        # Gather raw lines starting right after start_line_no
        raw_idx = start_line_no  # 0-based index of next line after start_line_no
        collected: list[str] = []
        base_indent: int | None = (
            parent_indent + explicit_indent if explicit_indent is not None else None
        )

        while raw_idx < len(self.raw_lines):
            raw_line = self.raw_lines[raw_idx]
            if not raw_line.strip():
                collected.append("")
                raw_idx += 1
                continue
            line_indent = len(raw_line) - len(raw_line.lstrip(" "))
            if base_indent is None:
                if line_indent <= parent_indent:
                    break
                base_indent = line_indent
            elif line_indent < base_indent:
                break
            collected.append(raw_line[base_indent:])
            raw_idx += 1

        # Advance tokenized cursor past all lines consumed by block scalar
        last_consumed_line_no = raw_idx  # 1-based line number of last consumed line
        while self.pos < len(self.lines) and self.lines[self.pos][0] <= last_consumed_line_no:
            self.pos += 1

        # Apply chomping
        while collected and collected[-1] == "" and chomp != "+":
            collected.pop()

        if style == ">":
            paragraphs: list[str] = []
            buf: list[str] = []
            for ln in collected:
                if ln == "":
                    if buf:
                        paragraphs.append(" ".join(buf))
                        buf = []
                    else:
                        paragraphs.append("")
                else:
                    buf.append(ln.strip())
            if buf:
                paragraphs.append(" ".join(buf))
            text = "\n".join(paragraphs)
        else:
            text = "\n".join(collected)

        if chomp == "-":
            return text
        if chomp == "+":
            return text + ("\n" if collected else "")
        return text + ("\n" if text else "")

    def _parse_value(self, inline_val: str, parent_indent: int, line_no: int) -> Any:
        if inline_val and re.fullmatch(r"[|>][+-]?[1-9]?|[|>][1-9]?[+-]?", inline_val):
            return self._parse_block_scalar(inline_val, parent_indent, line_no)

        if inline_val:
            # Handle multi-line plain scalar continuation (only for unquoted scalars)
            if not (
                inline_val.startswith(('"', "'", "[", "{"))
                and inline_val.endswith(('"', "'", "]", "}"))
            ):
                parts = [inline_val]
                while True:
                    nxt = self._peek()
                    if nxt is None:
                        break
                    _, n_indent, n_text = nxt
                    if (
                        n_indent > parent_indent
                        and not _is_sequence_line(n_text)
                        and _find_mapping_colon(n_text) == -1
                    ):
                        self.pos += 1
                        parts.append(n_text)
                    else:
                        break
                if len(parts) > 1:
                    return " ".join(parts)
            return _unquote_scalar(inline_val)

        # Empty inline value: inspect next token
        nxt = self._peek()
        if nxt is None:
            return None
        _, n_indent, n_text = nxt
        if _is_sequence_line(n_text) and n_indent >= parent_indent:
            return self._parse_sequence(n_indent)
        if n_indent > parent_indent:
            return self._parse_mapping(n_indent)
        return None

    def _parse_mapping(
        self, expected_indent: int, initial_entry: tuple[int, str] | None = None
    ) -> dict[str, Any]:
        mapping: dict[str, Any] = {}
        if initial_entry is not None:
            init_line_no, init_text = initial_entry
            colon_idx = _find_mapping_colon(init_text)
            if colon_idx == -1:
                raise YamlParseError(f"Line {init_line_no}: expected key: value, got {init_text!r}")
            key = str(_unquote_scalar(init_text[:colon_idx].strip()))
            inline_val = init_text[colon_idx + 1 :].strip()
            mapping[key] = self._parse_value(inline_val, expected_indent, init_line_no)

        while True:
            nxt = self._peek()
            if nxt is None:
                break
            line_no, indent, text = nxt
            if indent < expected_indent:
                break
            if indent > expected_indent:
                raise YamlParseError(
                    f"Line {line_no}: unexpected indentation ({indent} > {expected_indent}) at {text!r}"
                )
            if _is_sequence_line(text):
                break
            colon_idx = _find_mapping_colon(text)
            if colon_idx == -1:
                raise YamlParseError(f"Line {line_no}: expected mapping key at {text!r}")
            self.pos += 1
            key = str(_unquote_scalar(text[:colon_idx].strip()))
            inline_val = text[colon_idx + 1 :].strip()
            mapping[key] = self._parse_value(inline_val, expected_indent, line_no)

        return mapping

    def _parse_sequence(self, seq_indent: int) -> list[Any]:
        items: list[Any] = []
        while True:
            nxt = self._peek()
            if nxt is None:
                break
            line_no, indent, text = nxt
            if indent < seq_indent:
                break
            if indent > seq_indent:
                raise YamlParseError(
                    f"Line {line_no}: unexpected sequence indentation ({indent} > {seq_indent})"
                )
            if not _is_sequence_line(text):
                break

            self.pos += 1
            after_dash = text[1:]
            if not after_dash.strip():
                # Bare '-' on line; child starts on next line
                child_nxt = self._peek()
                if child_nxt is None or child_nxt[1] <= seq_indent:
                    items.append(None)
                    continue
                _, child_indent, child_text = child_nxt
                if _is_sequence_line(child_text):
                    items.append(self._parse_sequence(child_indent))
                elif _find_mapping_colon(child_text) != -1:
                    items.append(self._parse_mapping(child_indent))
                else:
                    self.pos += 1
                    items.append(_unquote_scalar(child_text))
                continue

            leading_spaces = len(after_dash) - len(after_dash.lstrip(" "))
            item_indent = seq_indent + 1 + leading_spaces
            item_body = after_dash.lstrip(" ")

            if _is_sequence_line(item_body):
                # Nested sequence directly after '-'
                raise YamlParseError(f"Line {line_no}: inline nested sequences are not supported")

            colon_idx = _find_mapping_colon(item_body)
            if colon_idx != -1:
                items.append(self._parse_mapping(item_indent, initial_entry=(line_no, item_body)))
            else:
                if re.fullmatch(r"[|>][+-]?[1-9]?|[|>][1-9]?[+-]?", item_body):
                    items.append(self._parse_block_scalar(item_body, seq_indent, line_no))
                else:
                    items.append(_unquote_scalar(item_body))
        return items


def parse_input(raw_text: str, path: Path) -> dict[str, Any]:
    """Parse YAML or JSON input into a top-level dictionary."""
    stripped = raw_text.lstrip()
    if path.suffix.lower() == ".json" or stripped.startswith("{"):
        data = json.loads(raw_text)
    else:
        data = _YamlParser(raw_text).parse()
    if not isinstance(data, dict):
        raise ValueError("Top-level diagram document must be a mapping/object")
    return data


def _extract_git_metadata(raw_text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in raw_text.splitlines():
        m_repo = re.match(r"^\s*#\s*REPO URL:\s*(.+?)\s*$", line)
        if m_repo:
            meta["repoUrl"] = m_repo.group(1)
        m_hash = re.match(r"^\s*#\s*COMMIT HASH:\s*(.+?)\s*$", line)
        if m_hash:
            meta["commitHash"] = m_hash.group(1)
    return meta


AWS_TYPE_DEFAULTS: dict[str, tuple[str, str]] = {
    "lambda": ("Dev/javascript.svg", "#D97706"),
    "apigateway": ("Networking/router.svg", "#7C3AED"),
    "cloudfront": ("Networking/cloud-hosting.svg", "#7C3AED"),
    "s3": ("Networking/hard-drive.svg", "#16A34A"),
    "dynamodb": ("Dev/postgresql.svg", "#2563EB"),
    "rds": ("Dev/postgresql.svg", "#2563EB"),
    "aurora": ("Dev/postgresql.svg", "#2563EB"),
    "elasticache": ("Dev/redis.svg", "#DC2626"),
    "sqs": ("Networking/data-synchronization.svg", "#DB2777"),
    "sns": ("Networking/data-synchronization.svg", "#DB2777"),
    "eventbridge": ("Networking/data-synchronization.svg", "#DB2777"),
    "ecs": ("Networking/server.svg", "#D97706"),
    "eks": ("Networking/server.svg", "#D97706"),
    "ec2": ("Networking/server.svg", "#D97706"),
    "cognito": ("Networking/encryption.svg", "#DC2626"),
    "iam": ("Networking/encryption.svg", "#DC2626"),
    "route53": ("Networking/internet.svg", "#7C3AED"),
    "vpc": ("Networking/firewall.svg", "#4B5563"),
}


def _aws_defaults(type_name: str) -> dict[str, str]:
    lower = type_name.lower()
    for key, (icon, color) in AWS_TYPE_DEFAULTS.items():
        if key in lower:
            return {"icon": icon, "color": color}
    return {"icon": "Networking/cloud-hosting.svg", "color": "#D97706"}


_LEVEL_ALIASES: dict[str, str] = {
    "architecture": "architecture",
    "system": "architecture",
    "service": "architecture",
    "package": "architecture",
    "layer": "architecture",
    "file": "file",
    "module": "file",
    "source": "file",
    "unit_file": "file",
    "symbol": "symbol",
    "type": "symbol",
    "class": "symbol",
    "struct": "symbol",
    "interface": "symbol",
    "trait": "symbol",
    "component": "symbol",
    "namespace": "symbol",
    "callable": "callable",
    "function": "callable",
    "fn": "callable",
    "method": "callable",
    "handler": "callable",
    "hook": "callable",
    "unit": "callable",
    "procedure": "callable",
}


def _normalize_level(raw: Any) -> str:
    if raw is None:
        return "architecture"
    key = str(raw).strip().lower()
    return _LEVEL_ALIASES.get(key, "architecture")


class DiagramCompiler:
    """Resolve abstract templates, resource tree, relations, and sequences."""

    def __init__(self, doc: dict[str, Any], raw_text: str, source_name: str) -> None:
        self.doc = doc
        self.raw_text = raw_text
        self.source_name = source_name
        self.errors: list[str] = []
        self.warnings: list[str] = []

        self.abstract_by_id: dict[str, dict[str, Any]] = {}
        self.abstract_by_name: dict[str, dict[str, Any]] = {}

        self.resources: list[dict[str, Any]] = []
        self.nodes_by_id: dict[str, dict[str, Any]] = {}
        self.ids_by_name: dict[str, list[str]] = {}
        self.ids_by_path: dict[str, str] = {}

    def compile(self) -> dict[str, Any]:
        raw_resources = self.doc.get("resources") or []
        if not isinstance(raw_resources, list):
            self.errors.append("'resources' must be a list")
            raw_resources = []

        # Pass 1: collect abstract templates
        concrete_raw: list[dict[str, Any]] = []
        for item in raw_resources:
            if not isinstance(item, dict):
                self.errors.append(f"Resource entry must be a mapping, got {type(item).__name__}")
                continue
            if item.get("abstract") is True:
                abs_id = str(item.get("id") or item.get("name") or "")
                abs_name = str(item.get("name") or abs_id)
                if abs_id:
                    self.abstract_by_id[abs_id] = item
                if abs_name:
                    self.abstract_by_name[abs_name] = item
            else:
                concrete_raw.append(item)

        # Pass 2: normalize concrete resource tree
        self.resources = self._normalize_tree(concrete_raw, parent_id=None, parent_path=[])

        # Pass 3: compile perspectives
        raw_perspectives = self.doc.get("perspectives") or []
        if not isinstance(raw_perspectives, list):
            self.errors.append("'perspectives' must be a list")
            raw_perspectives = []

        compiled_perspectives: list[dict[str, Any]] = []
        for idx, p in enumerate(raw_perspectives):
            if not isinstance(p, dict):
                self.errors.append(f"Perspective #{idx + 1} must be a mapping")
                continue
            if "sequence" in p and isinstance(p["sequence"], dict):
                compiled_perspectives.append(self._compile_sequence(p, idx))
            else:
                compiled_perspectives.append(self._compile_relation(p, idx))

        # Pass 4: build overview/topology metadata
        title = str(self.doc.get("name") or self.source_name)
        subtitle = str(self.doc.get("subtitle") or "")
        description = str(self.doc.get("description") or "").strip()
        git_meta = _extract_git_metadata(self.raw_text)

        return {
            "meta": {
                "title": title,
                "subtitle": subtitle,
                "description": description,
                "source": self.source_name,
                "hasCodeLevel": any(
                    n.get("level", "architecture") != "architecture"
                    for n in self.nodes_by_id.values()
                ),
                **git_meta,
            },
            "resources": self.resources,
            "perspectives": compiled_perspectives,
        }

    def _resolve_abstract_props(self, instance_of: str | None) -> dict[str, Any]:
        if not instance_of:
            return {}
        chain: list[dict[str, Any]] = []
        visited: set[str] = set()
        curr: str | None = instance_of
        while curr and curr not in visited:
            visited.add(curr)
            tpl = self.abstract_by_id.get(curr) or self.abstract_by_name.get(curr)
            if tpl is None:
                if curr.startswith("AWS::"):
                    chain.append(_aws_defaults(curr))
                else:
                    self.warnings.append(f"Unknown abstract template in instanceOf: {curr!r}")
                break
            chain.append(tpl)
            curr = tpl.get("instanceOf")

        merged: dict[str, Any] = {}
        for tpl in reversed(chain):
            for field in ("icon", "color", "backgroundColor", "style", "subtitle", "level"):
                if tpl.get(field) not in (None, ""):
                    merged[field] = tpl[field]
        return merged

    def _normalize_tree(
        self,
        items: list[dict[str, Any]],
        parent_id: str | None,
        parent_path: list[str],
        parent_file: str = "",
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                self.errors.append(f"Child resource under {parent_id or 'root'} must be a mapping")
                continue
            if item.get("abstract") is True:
                continue

            name = str(item.get("name") or item.get("id") or "").strip()
            if not name:
                self.errors.append(f"Resource under {parent_id or 'root'} is missing 'name'")
                continue

            explicit_id = item.get("id")
            if explicit_id is not None and str(explicit_id).strip():
                uid = str(explicit_id).strip()
                if uid in self.nodes_by_id:
                    self.errors.append(f"Duplicate explicit resource id: {uid!r}")
            else:
                uid = name if name not in self.nodes_by_id else f"{parent_id}/{name}" if parent_id else name
                suffix = 2
                base_uid = uid
                while uid in self.nodes_by_id:
                    uid = f"{base_uid}_{suffix}"
                    suffix += 1

            instance_of = item.get("instanceOf")
            inherited = self._resolve_abstract_props(str(instance_of) if instance_of else None)

            raw_level = item.get("level") if item.get("level") not in (None, "") else inherited.get("level")
            level = _normalize_level(raw_level)
            file_val = str(item.get("file") or "").strip()
            if not file_val and level in ("symbol", "callable") and parent_file:
                file_val = parent_file
            line_val = str(item.get("line") if item.get("line") is not None else "").strip()
            sig_val = str(item.get("signature") or "").strip()

            path_parts = [*parent_path, name]
            path_str = "/".join(path_parts)

            node: dict[str, Any] = {
                "id": uid,
                "name": name,
                "parentId": parent_id,
                "path": path_str,
                "level": level,
                "file": file_val,
                "line": line_val,
                "signature": sig_val,
                "instanceOf": str(instance_of) if instance_of else "",
                "subtitle": str(item.get("subtitle") or inherited.get("subtitle") or "").strip(),
                "description": str(item.get("description") or "").strip(),
                "icon": str(item.get("icon") or inherited.get("icon") or "").strip(),
                "color": str(item.get("color") or inherited.get("color") or "").strip(),
                "backgroundColor": str(
                    item.get("backgroundColor") or inherited.get("backgroundColor") or ""
                ).strip(),
                "style": str(item.get("style") or inherited.get("style") or "").strip(),
                "children": [],
            }

            self.nodes_by_id[uid] = node
            self.ids_by_name.setdefault(name, []).append(uid)
            self.ids_by_path[path_str] = uid

            raw_children = item.get("children") or []
            if raw_children:
                if not isinstance(raw_children, list):
                    self.errors.append(f"Resource {uid!r} 'children' must be a list")
                else:
                    node["children"] = self._normalize_tree(
                        raw_children, uid, path_parts, parent_file=file_val
                    )

            result.append(node)
        return result

    def _infer_perspective_scope(self, p: dict[str, Any], participants: list[str]) -> str:
        explicit = str(p.get("scope") or "").strip().lower()
        if explicit in ("architecture", "code"):
            return explicit
        if not participants:
            return "architecture"
        code_count = sum(
            1
            for uid in participants
            if self.nodes_by_id.get(uid, {}).get("level", "architecture") != "architecture"
        )
        return "code" if code_count * 2 >= len(participants) else "architecture"

    def _resolve_ref(self, ref: str, context: str) -> str | None:
        token = ref.strip()
        if not token:
            return None
        if token in self.nodes_by_id:
            return token
        if token in self.ids_by_path:
            return self.ids_by_path[token]
        matches = self.ids_by_name.get(token)
        if matches:
            if len(matches) == 1:
                return matches[0]
            self.errors.append(
                f"{context}: ambiguous resource name {token!r} matches {matches}; assign unique 'id'"
            )
            return matches[0]
        self.errors.append(f"{context}: unresolved resource reference {token!r}")
        return None

    def _compile_relation(self, p: dict[str, Any], idx: int) -> dict[str, Any]:
        name = str(p.get("name") or f"Perspective {idx + 1}").strip()
        options = p.get("options") if isinstance(p.get("options"), dict) else {}
        default_dir = str(options.get("arrowDirection") or "forward")
        default_label = str(
            p.get("defaultArrowLabel") or options.get("defaultArrowLabel") or ""
        ).strip()
        orientation = str(p.get("orientation") or "leftToRight")
        if orientation not in ("leftToRight", "topToBottom"):
            orientation = "leftToRight"

        raw_relations = p.get("relations") or []
        if not isinstance(raw_relations, list):
            self.errors.append(f"Perspective {name!r}: 'relations' must be a list")
            raw_relations = []

        edges: list[dict[str, Any]] = []
        participants: list[str] = []
        seen_participants: set[str] = set()

        def add_participant(uid: str) -> None:
            if uid not in seen_participants:
                seen_participants.add(uid)
                participants.append(uid)

        for r_idx, rel in enumerate(raw_relations):
            if not isinstance(rel, dict):
                self.errors.append(f"Perspective {name!r} relation #{r_idx + 1}: must be a mapping")
                continue
            from_raw = str(rel.get("from") or "")
            to_raw = str(rel.get("to") or "")
            if not from_raw or not to_raw:
                self.errors.append(
                    f"Perspective {name!r} relation #{r_idx + 1}: missing 'from' or 'to'"
                )
                continue

            from_refs = [s.strip() for s in from_raw.split(",") if s.strip()]
            to_refs = [s.strip() for s in to_raw.split(",") if s.strip()]
            arrow_dir = str(rel.get("arrowDirection") or default_dir)
            label = str(rel.get("label") or default_label).strip()
            desc = str(rel.get("description") or "").strip()
            color = str(rel.get("color") or "").strip()

            for f_ref in from_refs:
                f_id = self._resolve_ref(f_ref, f"Perspective {name!r} relation #{r_idx + 1}")
                if not f_id:
                    continue
                for t_ref in to_refs:
                    t_id = self._resolve_ref(t_ref, f"Perspective {name!r} relation #{r_idx + 1}")
                    if not t_id:
                        continue
                    src, dst = (t_id, f_id) if arrow_dir == "backward" else (f_id, t_id)
                    add_participant(src)
                    add_participant(dst)
                    edges.append(
                        {
                            "id": f"rel-{idx}-{len(edges)}",
                            "from": src,
                            "to": dst,
                            "label": label,
                            "description": desc,
                            "color": color,
                            "arrowDirection": arrow_dir,
                        }
                    )

        return {
            "id": f"p-{idx}",
            "name": name,
            "kind": "relation",
            "scope": self._infer_perspective_scope(p, participants),
            "color": str(p.get("color") or "").strip(),
            "orientation": orientation,
            "notes": str(p.get("notes") or "").strip(),
            "participants": participants,
            "relations": edges,
        }

    def _compile_sequence(self, p: dict[str, Any], idx: int) -> dict[str, Any]:
        name = str(p.get("name") or f"Sequence {idx + 1}").strip()
        seq = p["sequence"]
        start_raw = str(seq.get("start") or "").strip()
        if not start_raw:
            self.errors.append(f"Sequence perspective {name!r}: missing 'sequence.start'")
            start_id = None
        else:
            start_id = self._resolve_ref(start_raw, f"Sequence {name!r} start")

        steps_out: list[dict[str, Any]] = []
        participants: list[str] = []
        seen_participants: set[str] = set()

        def add_participant(uid: str | None) -> None:
            if uid and uid not in seen_participants:
                seen_participants.add(uid)
                participants.append(uid)

        add_participant(start_id)
        current: str | None = start_id

        def walk_steps(raw_steps: list[Any], phase_stack: list[dict[str, str]]) -> None:
            nonlocal current
            for s_idx, item in enumerate(raw_steps):
                if not isinstance(item, dict):
                    self.errors.append(f"Sequence {name!r}: step #{s_idx + 1} must be a mapping")
                    continue

                if "subSequence" in item and isinstance(item["subSequence"], dict):
                    sub = item["subSequence"]
                    phase_entry = {
                        "name": str(sub.get("name") or "Phase").strip(),
                        "color": str(sub.get("color") or "").strip(),
                        "notes": str(sub.get("notes") or "").strip(),
                    }
                    sub_steps = sub.get("steps") or []
                    if isinstance(sub_steps, list):
                        walk_steps(sub_steps, [*phase_stack, phase_entry])
                    continue

                step_kind: str | None = None
                target_raw: str | None = None
                for candidate in ("to", "toAndBack", "toAsync", "restartAt"):
                    if candidate in item and item[candidate] is not None:
                        step_kind = candidate
                        target_raw = str(item[candidate]).strip()
                        break

                if not step_kind or not target_raw:
                    self.errors.append(
                        f"Sequence {name!r}: step #{len(steps_out) + 1} missing target ('to'/'toAsync'/'toAndBack'/'restartAt')"
                    )
                    continue

                target_id = self._resolve_ref(
                    target_raw, f"Sequence {name!r} step #{len(steps_out) + 1}"
                )
                if not target_id:
                    continue

                add_participant(target_id)
                from_id = current or target_id
                label = str(item.get("label") or "").strip()
                desc = str(item.get("description") or "").strip()
                color = str(item.get("color") or "").strip()

                if step_kind == "restartAt":
                    steps_out.append(
                        {
                            "index": len(steps_out),
                            "kind": "restartAt",
                            "from": from_id,
                            "to": target_id,
                            "label": label or f"Resume at {self.nodes_by_id[target_id]['name']}",
                            "description": desc,
                            "color": color,
                            "phases": list(phase_stack),
                        }
                    )
                    current = target_id
                    continue

                steps_out.append(
                    {
                        "index": len(steps_out),
                        "kind": step_kind,
                        "from": from_id,
                        "to": target_id,
                        "label": label,
                        "description": desc,
                        "color": color,
                        "phases": list(phase_stack),
                    }
                )
                if step_kind == "to":
                    current = target_id

        raw_steps = seq.get("steps") or []
        if not isinstance(raw_steps, list):
            self.errors.append(f"Sequence {name!r}: 'sequence.steps' must be a list")
        else:
            walk_steps(raw_steps, [])

        return {
            "id": f"p-{idx}",
            "name": name,
            "kind": "sequence",
            "scope": self._infer_perspective_scope(p, participants),
            "color": str(p.get("color") or "").strip(),
            "notes": str(p.get("notes") or "").strip(),
            "start": start_id or "",
            "participants": participants,
            "steps": steps_out,
        }


def inject_viewer_html(compiled: dict[str, Any], template_path: Path) -> str:
    """Inject compiled diagram JSON into viewer.html safely."""
    template = template_path.read_text(encoding="utf-8")
    marker = "/*__DIAGRAM_JSON__*/null"
    if marker not in template:
        raise RuntimeError(f"Template {template_path} is missing injection marker {marker!r}")

    payload = json.dumps(compiled, ensure_ascii=False, separators=(",", ":"))
    # Escape sequences that could close a <script> tag in HTML
    payload = payload.replace("</", "<\\/").replace("<!--", "<\\!--")
    html = template.replace(marker, payload, 1)

    if "<!-- RENDER_STATUS:" not in html:
        html = "<!-- RENDER_STATUS: PENDING_ARTIFACT_REGISTER -->\n" + html
    return html


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate and compile a Spyglass YAML/JSON diagram to HTML."
    )
    parser.add_argument("input", help="Path to spyglass.yaml or diagram JSON file")
    parser.add_argument("--output", "-o", help="Path to write standalone rendered HTML artifact")
    parser.add_argument("--json-out", help="Optional path to write compiled diagram JSON")
    parser.add_argument("--validate", action="store_true", help="Validate only and print summary")
    parser.add_argument(
        "--lenient",
        action="store_true",
        help="Downgrade unresolved reference errors to warnings",
    )
    args = parser.parse_args(argv)

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1

    raw_text = input_path.read_text(encoding="utf-8")
    try:
        doc = parse_input(raw_text, input_path)
    except (YamlParseError, json.JSONDecodeError, ValueError) as exc:
        print(f"Parse error in {input_path}: {exc}", file=sys.stderr)
        return 1

    compiler = DiagramCompiler(doc, raw_text, input_path.name)
    compiled = compiler.compile()

    if args.lenient and compiler.errors:
        compiler.warnings.extend(compiler.errors)
        compiler.errors = []

    for warn in compiler.warnings:
        print(f"WARNING: {warn}", file=sys.stderr)
    for err in compiler.errors:
        print(f"ERROR: {err}", file=sys.stderr)

    rel_count = sum(1 for p in compiled["perspectives"] if p["kind"] == "relation")
    seq_count = sum(1 for p in compiled["perspectives"] if p["kind"] == "sequence")
    print(
        f"Summary: {len(compiler.nodes_by_id)} concrete resources, "
        f"{len(compiler.abstract_by_id)} abstract templates, "
        f"{len(compiled['perspectives'])} perspectives ({seq_count} sequence, {rel_count} relation)."
    )

    if compiler.errors:
        return 1

    if args.json_out:
        json_path = Path(args.json_out).expanduser().resolve()
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(compiled, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote JSON: {json_path}")

    if args.output and not args.validate:
        template_path = Path(__file__).resolve().parent.parent / "resources" / "viewer.html"
        if not template_path.is_file():
            print(f"Error: viewer template not found: {template_path}", file=sys.stderr)
            return 1
        html = inject_viewer_html(compiled, template_path)
        out_path = Path(args.output).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(html, encoding="utf-8")
        print(f"Wrote HTML: {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
