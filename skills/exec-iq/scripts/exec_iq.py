#!/usr/bin/env python3
"""Exec-IQ: Zero-dependency deterministic execution toolkit for AI agents.

Exit codes:
  0  Clean success (no errors, no broken links/case mismatches, no unresolved exceptions)
  2  Contract / usage / plan-drift / collision error (nothing mutated)
  3  Completed with findings requiring review (exceptions, broken links, case mismatches,
     failed asset checks, or failed benchmark assertions)

Subcommands:
  probe    Inspect workspace files, special filenames, tools, and optional match scan
  replace  Dry-run-by-default bulk replacement (CRLF-safe, code-block-aware, link verify, plan lock)
  prune    Dry-run-by-default grouped backup pruning (explicit grouping, filename-date + revision sort,
           mtime-trap detection, --trash support, plan lock)
  rename   Batch rename files + update all Markdown/HTML/Obsidian references + verify links
  assets   Audit Markdown/X article images (dimensions via sips/stdlib, cover ratio, broken/case/unused)
  bench    Generate & deterministically verify the 100-note and 14-backup benchmark suites
  measure  Parse Codex, Claude Code, and Antigravity JSONL logs to quantify before/after tool efficiency
  snippet  Print the lightweight always-on rule block for AGENTS.md, GEMINI.md, CLAUDE.md, or Cursor
"""

from __future__ import annotations

import argparse
import collections
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


EXIT_OK = 0
EXIT_CONTRACT_ERROR = 2
EXIT_NEEDS_REVIEW = 3

DEFAULT_TOOLS = (
    "bash",
    "python3",
    "perl",
    "rg",
    "fd",
    "jq",
    "git",
    "sips",
    "ffmpeg",
    "magick",
    "node",
)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".bmp", ".tiff", ".tif"}

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})")
LIST_MARKER_RE = re.compile(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+")

# Link extractors (applied outside fenced & indented code blocks)
# 1) Markdown inline images/links with angle brackets: ![alt](<path with spaces>) or [text](<path>)
MD_ANGLE_LINK_RE = re.compile(r"(!?)\[[^\]]*\]\(<([^>\r\n]+)>(?:\s+[\"'][^\"']*[\"'])?\)")
# 2) Standard Markdown inline images/links: ![alt](path "title")
MD_STD_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^<)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
# 3) HTML <img src="...">
HTML_IMG_RE = re.compile(r"""<img\b[^>]*?\bsrc=["']([^"']+)["']""", re.IGNORECASE)
# 4) Reference-style definitions: [ref]: <path with spaces> or [ref]: path
MD_REF_DEF_RE = re.compile(
    r"""^\s*\[([^\]]+)\]:\s*(?:<([^>\r\n]+)>|([^\s]+))(?:\s+["'(].*)?$"""
)
# 5) Obsidian embeds: ![[path/to/file.png|alias]] or ![[file.png#heading]]
OBSIDIAN_EMBED_RE = re.compile(r"!\[\[([^\]|#\r\n]+)(?:#[^\]|\r\n]+)?(?:\|[^\]\r\n]+)?\]\]")


# ---------------------------------------------------------------------------
# Shared filesystem, hashing, truncation, and case-sensitivity utilities
# ---------------------------------------------------------------------------

def _is_within_root(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _read_text_raw(path: Path) -> str:
    """Read UTF-8 text preserving exact original line endings (CRLF / LF / CR)."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _atomic_write_text(path: Path, content: str) -> None:
    mode = path.stat().st_mode
    fd, tmp_name = tempfile.mkstemp(prefix=".exec_iq_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _file_fingerprint(path: Path) -> Dict[str, Any]:
    st = path.stat()
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return {
        "sha256": h.hexdigest(),
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
    }


def _cap_list(items: Sequence[Any], max_list: int) -> Tuple[List[Any], bool]:
    if max_list < 0 or len(items) <= max_list:
        return list(items), False
    return list(items[:max_list]), True


def _iter_files(root: Path, glob_pattern: str = "*", recursive: bool = True) -> List[Path]:
    root_resolved = root.resolve()
    matches: List[Path] = []
    if recursive:
        for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
            dirnames[:] = sorted(
                d for d in dirnames if d not in {".git", "__pycache__", "node_modules"} and not d.startswith(".exec-iq-")
            )
            for fname in sorted(filenames):
                full = Path(dirpath) / fname
                if full.is_symlink() or not full.is_file():
                    continue
                rel = full.relative_to(root_resolved).as_posix()
                if fnmatch.fnmatch(fname, glob_pattern) or fnmatch.fnmatch(rel, glob_pattern):
                    matches.append(full)
    else:
        for entry in sorted(root_resolved.iterdir(), key=lambda p: p.name):
            if entry.is_symlink() or not entry.is_file():
                continue
            if fnmatch.fnmatch(entry.name, glob_pattern):
                matches.append(entry)
    return sorted(matches, key=lambda p: p.relative_to(root_resolved).as_posix())


def _has_special_chars(name: str) -> bool:
    return (" " in name) or any(ord(ch) > 127 for ch in name)


def _check_path_case_sensitive(candidate: Path) -> Tuple[bool, Optional[str]]:
    """Verify candidate exists with exact segment casing on both case-insensitive (macOS) and case-sensitive (Linux) filesystems.

    Returns:
      (True, None)                     if exact case exists on disk
      (False, actual_rel_or_abs_path)  if exists on disk only with different casing
      (False, None)                    if path does not exist at all
    """
    abs_path = Path(os.path.normpath(str(candidate)))
    parts = abs_path.parts
    if not parts:
        return False, None
    cur = Path(parts[0])
    if not cur.exists():
        return False, None
    mismatched = False
    for seg in parts[1:]:
        try:
            entries = os.listdir(cur)
        except OSError:
            return False, None
        if seg in entries:
            cur = cur / seg
            continue
        # Case-insensitive fallback match
        lower_map = {e.lower(): e for e in entries}
        actual = lower_map.get(seg.lower())
        if actual is None:
            return False, None
        mismatched = True
        cur = cur / actual
    if mismatched:
        return False, str(cur)
    return True, None


def _git_info(root: Path) -> Dict[str, Any]:
    if not shutil.which("git"):
        return {"is_git_repo": False}
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode == 0:
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            return {
                "is_git_repo": len(lines) >= 1 and lines[0] == "true",
                "branch": lines[1] if len(lines) >= 2 else None,
            }
    except Exception:
        pass
    return {"is_git_repo": False}


def _default_trash_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / ".Trash"
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data) if xdg_data else (Path.home() / ".local" / "share")
    return base / "Trash" / "files"


def _move_to_trash(src: Path, trash_dir: Path) -> Path:
    trash_dir.mkdir(parents=True, exist_ok=True)
    dest = trash_dir / src.name
    if dest.exists() or dest.is_symlink():
        ts = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        stem = src.stem
        suffix = src.suffix
        idx = 1
        while True:
            cand = trash_dir / f"{stem}.{ts}.{idx}{suffix}"
            if not cand.exists() and not cand.is_symlink():
                dest = cand
                break
            idx += 1
    shutil.move(str(src), str(dest))
    return dest


# ---------------------------------------------------------------------------
# Markdown code-block & link parsing (fenced + 4-space indented + inline code)
# ---------------------------------------------------------------------------

def _iter_markdown_code_states(lines: Sequence[str]) -> List[Tuple[int, str, bool]]:
    """Annotate each line with (lineno_1based, raw_line, is_code_block_line).

    Detects:
      - Fenced code blocks (``` or ~~~)
      - CommonMark 4-space / 1-tab indented code blocks (preceded by blank line,
        start of file, or previous indented code block; not nested list continuations).
    """
    annotated: List[Tuple[int, str, bool]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_indented = False
    prev_blank_or_start = True
    in_list_context = False

    for lineno, line in enumerate(lines, start=1):
        stripped = line.rstrip("\r\n")
        is_blank = stripped.strip() == ""

        is_indented_line = stripped.startswith("    ") or stripped.startswith("\t")

        # Exit an indented code block as soon as a non-indented, non-blank line arrives
        # (so an immediately following fenced code block is recognized properly).
        if in_indented:
            if is_indented_line or is_blank:
                annotated.append((lineno, line, not is_blank))
                prev_blank_or_start = is_blank
                continue
            in_indented = False

        # Check fenced code block boundaries
        m_fence = FENCE_RE.match(stripped)
        if m_fence:
            marker = m_fence.group(2)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                in_list_context = False
                annotated.append((lineno, line, True))
                prev_blank_or_start = False
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and stripped.strip() == marker:
                in_fence = False
                fence_char = ""
                fence_len = 0
                annotated.append((lineno, line, True))
                prev_blank_or_start = False
                continue

        if in_fence:
            annotated.append((lineno, line, True))
            prev_blank_or_start = False
            continue

        if is_indented_line and prev_blank_or_start and not in_list_context:
            in_indented = True
            annotated.append((lineno, line, True))
            prev_blank_or_start = False
            continue

        if LIST_MARKER_RE.match(stripped):
            in_list_context = True
        elif not is_blank and not stripped.startswith("  "):
            in_list_context = False

        annotated.append((lineno, line, False))
        prev_blank_or_start = is_blank

    return annotated


def _strip_inline_code_spans(line: str) -> str:
    """Replace inline backtick code spans with spaces of equal length (for link/match scanning)."""
    out: List[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            ticks = line[i:j]
            close_idx = line.find(ticks, j)
            if close_idx != -1:
                span_len = close_idx + len(ticks) - i
                out.append(" " * span_len)
                i = close_idx + len(ticks)
                continue
            out.append(ticks)
            i = j
            continue
        out.append(line[i])
        i += 1
    return "".join(out)


def _replace_outside_inline_code(
    line: str,
    find_pattern: re.Pattern[str],
    replacement: str,
    is_regex: bool,
) -> Tuple[str, int, int]:
    out: List[str] = []
    i = 0
    n = len(line)
    replaced = 0
    skipped = 0

    def _sub_segment(seg: str) -> Tuple[str, int]:
        if is_regex:
            return find_pattern.subn(replacement, seg)
        return find_pattern.subn(lambda _m: replacement, seg)

    while i < n:
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            ticks = line[i:j]
            close_idx = line.find(ticks, j)
            if close_idx != -1:
                span = line[i : close_idx + len(ticks)]
                skipped += len(find_pattern.findall(span))
                out.append(span)
                i = close_idx + len(ticks)
                continue
            out.append(ticks)
            i = j
            continue

        next_tick = line.find("`", i)
        if next_tick == -1:
            seg = line[i:]
            new_seg, cnt = _sub_segment(seg)
            out.append(new_seg)
            replaced += cnt
            break
        seg = line[i:next_tick]
        new_seg, cnt = _sub_segment(seg)
        out.append(new_seg)
        replaced += cnt
        i = next_tick

    return "".join(out), replaced, skipped


def _transform_text(
    text: str,
    find_pattern: re.Pattern[str],
    replacement: str,
    is_regex: bool,
    skip_code_blocks: bool,
    flag_pattern: Optional[re.Pattern[str]],
    rel_path: str,
) -> Tuple[str, int, int, List[Dict[str, Any]]]:
    lines = text.splitlines(keepends=True)
    code_states = _iter_markdown_code_states(lines) if skip_code_blocks else [
        (idx, ln, False) for idx, ln in enumerate(lines, start=1)
    ]

    new_lines: List[str] = []
    total_replaced = 0
    total_skipped = 0
    exceptions: List[Dict[str, Any]] = []

    for lineno, line, is_code_line in code_states:
        stripped = line.rstrip("\r\n")
        if is_code_line:
            total_skipped += len(find_pattern.findall(line))
            new_lines.append(line)
            continue

        if flag_pattern and flag_pattern.search(stripped):
            exceptions.append(
                {
                    "file": rel_path,
                    "line": lineno,
                    "reason": "matched --flag-regex (requires manual judgment)",
                    "excerpt": stripped[:160],
                }
            )
            new_lines.append(line)
            continue

        if skip_code_blocks:
            updated, rep_cnt, skip_cnt = _replace_outside_inline_code(
                line, find_pattern, replacement, is_regex
            )
            total_replaced += rep_cnt
            total_skipped += skip_cnt
            new_lines.append(updated)
        else:
            if is_regex:
                updated, rep_cnt = find_pattern.subn(replacement, line)
            else:
                updated, rep_cnt = find_pattern.subn(lambda _m: replacement, line)
            total_replaced += rep_cnt
            new_lines.append(updated)

    return "".join(new_lines), total_replaced, total_skipped, exceptions


def _extract_local_links(text: str) -> List[Tuple[int, str, str]]:
    """Extract local image/asset link references outside Markdown code blocks & inline code.

    Returns list of (lineno, link_kind, raw_target).
    Kinds: 'md_angle', 'md_image', 'html_img', 'md_ref', 'obsidian_embed'.
    """
    lines = text.splitlines(keepends=True)
    found: List[Tuple[int, str, str]] = []

    for lineno, raw_line, is_code in _iter_markdown_code_states(lines):
        if is_code:
            continue
        line = _strip_inline_code_spans(raw_line.rstrip("\r\n"))

        # Reference-style definition: [ref]: path or [ref]: <path with spaces>
        m_ref = MD_REF_DEF_RE.match(line)
        if m_ref:
            target = (m_ref.group(2) or m_ref.group(3) or "").strip()
            if target and not re.match(r"^(https?://|data:|mailto:|#)", target, re.IGNORECASE):
                found.append((lineno, "md_ref", target))
            continue

        # Track spans consumed by angle-bracket links so standard regex doesn't double-count
        angle_spans: List[Tuple[int, int]] = []
        for m in MD_ANGLE_LINK_RE.finditer(line):
            is_img = m.group(1) == "!"
            target = m.group(2).strip()
            if is_img or Path(target.split("?", 1)[0].split("#", 1)[0]).suffix.lower() in IMAGE_EXTS:
                if not re.match(r"^(https?://|data:|mailto:|#)", target, re.IGNORECASE):
                    found.append((lineno, "md_angle", target))
                    angle_spans.append(m.span())

        for m in MD_STD_IMG_RE.finditer(line):
            if any(a <= m.start() < b for a, b in angle_spans):
                continue
            target = m.group(1).strip()
            if not re.match(r"^(https?://|data:|mailto:|#)", target, re.IGNORECASE):
                found.append((lineno, "md_image", target))

        for m in HTML_IMG_RE.finditer(line):
            target = m.group(1).strip()
            if not re.match(r"^(https?://|data:|mailto:|#)", target, re.IGNORECASE):
                found.append((lineno, "html_img", target))

        for m in OBSIDIAN_EMBED_RE.finditer(line):
            target = m.group(1).strip()
            if not re.match(r"^(https?://|data:|mailto:|#)", target, re.IGNORECASE):
                found.append((lineno, "obsidian_embed", target))

    return found


def _resolve_link_candidate(
    file_path: Path,
    root: Path,
    raw_target: str,
    link_kind: str,
    basename_index: Optional[Dict[str, List[Path]]] = None,
) -> Path:
    cleaned = raw_target.strip("<>")
    path_part = cleaned.split("#", 1)[0].split("?", 1)[0]
    decoded = urllib.parse.unquote(path_part)
    if decoded.startswith("/"):
        return root / decoded.lstrip("/")
    direct = file_path.parent / decoded
    if direct.exists() or link_kind != "obsidian_embed":
        return direct
    # Obsidian embeds may reference a file by basename anywhere in the vault/root
    if basename_index and "/" not in decoded:
        hits = basename_index.get(decoded)
        if hits:
            return hits[0]
        # Case-insensitive fallback so case_mismatch can still be reported
        for k, v in basename_index.items():
            if k.lower() == decoded.lower() and v:
                return v[0].parent / decoded
    return direct


def _verify_markdown_links(
    file_path: Path,
    text: str,
    rel_path: str,
    root: Path,
    basename_index: Optional[Dict[str, List[Path]]] = None,
) -> Tuple[int, List[Dict[str, Any]], List[Dict[str, Any]], List[Path]]:
    """Verify local image/asset links case-sensitively across all 5 link formats.

    Returns (checked_count, broken_links, case_mismatches, resolved_valid_paths).
    """
    checked = 0
    broken: List[Dict[str, Any]] = []
    case_mismatches: List[Dict[str, Any]] = []
    valid_paths: List[Path] = []

    for lineno, kind, raw_target in _extract_local_links(text):
        checked += 1
        candidate = _resolve_link_candidate(file_path, root, raw_target, kind, basename_index)
        exact_ok, actual_path = _check_path_case_sensitive(candidate)
        if exact_ok:
            valid_paths.append(candidate.resolve())
        elif actual_path is not None:
            case_mismatches.append(
                {
                    "file": rel_path,
                    "line": lineno,
                    "kind": kind,
                    "target": raw_target,
                    "expected": str(candidate),
                    "actual_on_disk": actual_path,
                    "reason": "case mismatch (works on case-insensitive macOS, breaks on Linux/GitHub)",
                }
            )
            valid_paths.append(Path(actual_path).resolve())
        else:
            broken.append(
                {
                    "file": rel_path,
                    "line": lineno,
                    "kind": kind,
                    "target": raw_target,
                    "resolved": str(candidate.resolve(strict=False)),
                }
            )
    return checked, broken, case_mismatches, valid_paths


def _build_basename_index(root: Path) -> Dict[str, List[Path]]:
    idx: Dict[str, List[Path]] = collections.defaultdict(list)
    for f in _iter_files(root, glob_pattern="*", recursive=True):
        idx[f.name].append(f)
    return idx


# ---------------------------------------------------------------------------
# Subcommand 1: probe
# ---------------------------------------------------------------------------

def cmd_probe(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    t0 = time.perf_counter()
    root = Path(args.target).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return EXIT_CONTRACT_ERROR, {"command": "probe", "error": f"Directory does not exist: {root}"}

    files = _iter_files(root, glob_pattern=args.glob, recursive=not args.non_recursive)
    ext_counts: Dict[str, int] = collections.Counter()
    special_names: List[str] = []
    for f in files:
        ext = f.suffix.lower() if f.suffix else "<no-ext>"
        ext_counts[ext] += 1
        rel = f.relative_to(root).as_posix()
        if _has_special_chars(rel):
            special_names.append(rel)

    available_tools = {tool: bool(shutil.which(tool)) for tool in DEFAULT_TOOLS}

    progress: Optional[Dict[str, Any]] = None
    if args.match_regex:
        try:
            pat = re.compile(args.match_regex)
        except re.error as exc:
            return EXIT_CONTRACT_ERROR, {"command": "probe", "error": f"Invalid --match-regex: {exc}"}
        matched_files: List[str] = []
        code_only_files: List[str] = []
        clean_files = 0
        unreadable_files = 0
        for f in files:
            rel = f.relative_to(root).as_posix()
            try:
                text = _read_text_raw(f)
            except (UnicodeDecodeError, OSError):
                unreadable_files += 1
                continue
            if args.skip_code_blocks:
                _, body_hits, code_hits, _ = _transform_text(
                    text,
                    find_pattern=pat,
                    replacement="",
                    is_regex=True,
                    skip_code_blocks=True,
                    flag_pattern=None,
                    rel_path=rel,
                )
                if body_hits > 0:
                    matched_files.append(rel)
                elif code_hits > 0:
                    code_only_files.append(rel)
                else:
                    clean_files += 1
            else:
                if pat.search(text):
                    matched_files.append(rel)
                else:
                    clean_files += 1
        progress = {
            "match_regex": args.match_regex,
            "skip_code_blocks": args.skip_code_blocks,
            "remaining_match_files": len(matched_files),
            "code_only_files": len(code_only_files),
            "clean_files": clean_files,
            "unreadable_or_binary_files": unreadable_files,
            "sample_remaining": matched_files[: args.sample],
        }

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return EXIT_OK, {
        "command": "probe",
        "cwd": str(Path.cwd().resolve()),
        "root": str(root),
        "git": _git_info(root),
        "glob": args.glob,
        "recursive": not args.non_recursive,
        "total_files": len(files),
        "ext_counts": dict(sorted(ext_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "special_names_count": len(special_names),
        "special_names_hint": (
            "Contains spaces or non-ASCII filenames; prefer Python pathlib or NUL-delimited (-print0 / -0) shell pipelines."
            if special_names
            else "All paths are plain ASCII without spaces."
        ),
        "sample_files": [f.relative_to(root).as_posix() for f in files[: args.sample]],
        "available_tools": available_tools,
        "progress": progress,
        "elapsed_ms": elapsed_ms,
    }


# ---------------------------------------------------------------------------
# Subcommand 2: replace
# ---------------------------------------------------------------------------

def cmd_replace(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    t0 = time.perf_counter()
    root = Path(args.target).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return EXIT_CONTRACT_ERROR, {"command": "replace", "error": f"Directory does not exist: {root}"}

    try:
        find_pattern = re.compile(args.find if args.regex else re.escape(args.find))
        flag_pattern = re.compile(args.flag_regex) if args.flag_regex else None
    except re.error as exc:
        return EXIT_CONTRACT_ERROR, {"command": "replace", "error": f"Invalid regex: {exc}"}

    # Bug #5 fix: detect non-idempotent replacements where --replace still matches --find
    # (e.g., images/ -> images/v2/ would produce images/v2/v2/ if resumed or re-run).
    is_non_idempotent = False
    if not args.regex and args.find and args.find in args.replace:
        is_non_idempotent = True
    elif args.regex and not re.search(r"\\[1-9]|\\g<", args.replace) and find_pattern.search(args.replace):
        is_non_idempotent = True

    if is_non_idempotent and not args.allow_non_idempotent:
        return EXIT_CONTRACT_ERROR, {
            "command": "replace",
            "error": (
                "Non-idempotent replacement blocked: --replace still matches --find, so "
                "re-running or resuming could double-apply changes (e.g., images/v2/v2/). "
                "Use a lookahead regex (e.g., --regex --find 'images/(?!v2/)' --replace 'images/v2/') "
                "or pass --allow-non-idempotent explicitly for a one-shot run."
            ),
            "find": args.find,
            "replace": args.replace,
        }

    # Optional plan-lock verification (prevents TOCTOU drift between preview and --apply)
    plan_fingerprints: Optional[Dict[str, Dict[str, Any]]] = None
    if args.from_plan:
        plan_path = Path(args.from_plan).expanduser().resolve()
        if not plan_path.is_file():
            return EXIT_CONTRACT_ERROR, {"command": "replace", "error": f"Plan file not found: {plan_path}"}
        plan_doc = json.loads(plan_path.read_text(encoding="utf-8"))
        if plan_doc.get("command") != "replace" or Path(plan_doc.get("root", "")).resolve() != root:
            return EXIT_CONTRACT_ERROR, {"command": "replace", "error": "Plan file does not match command or root."}
        plan_fingerprints = plan_doc.get("fingerprints", {})

    files = _iter_files(root, glob_pattern=args.glob, recursive=not args.non_recursive)
    basename_index = _build_basename_index(root) if args.verify_links else None

    if plan_fingerprints is not None:
        current_rels = {f.relative_to(root).as_posix() for f in files}
        planned_rels = set(plan_fingerprints.keys())
        drift: List[Dict[str, Any]] = []
        for added in sorted(current_rels - planned_rels):
            drift.append({"file": added, "reason": "file added since plan was created"})
        for removed in sorted(planned_rels - current_rels):
            drift.append({"file": removed, "reason": "file removed since plan was created"})
        for f in files:
            rel = f.relative_to(root).as_posix()
            if rel in plan_fingerprints:
                cur_fp = _file_fingerprint(f)
                if cur_fp["sha256"] != plan_fingerprints[rel]["sha256"]:
                    drift.append({"file": rel, "reason": "file content changed since plan was created"})
        if drift:
            capped_drift, drift_trunc = _cap_list(drift, args.max_list)
            return EXIT_CONTRACT_ERROR, {
                "command": "replace",
                "error": "Workspace changed since preview plan was generated; aborting apply.",
                "drift_count": len(drift),
                "drift": capped_drift,
                "drift_truncated": drift_trunc,
            }

    touched: List[Dict[str, Any]] = []
    untouched_count = 0
    unreadable_count = 0
    total_replacements = 0
    total_skipped_code = 0
    all_exceptions: List[Dict[str, Any]] = []
    remaining_outside_code = 0
    recorded_fingerprints: Dict[str, Dict[str, Any]] = {}

    links_checked = 0
    broken_links: List[Dict[str, Any]] = []
    case_mismatches: List[Dict[str, Any]] = []

    for f in files:
        rel = f.relative_to(root).as_posix()
        if args.plan_out:
            recorded_fingerprints[rel] = _file_fingerprint(f)
        try:
            original = _read_text_raw(f)
        except (UnicodeDecodeError, OSError):
            unreadable_count += 1
            continue

        updated, rep_cnt, skip_cnt, file_exceptions = _transform_text(
            original,
            find_pattern=find_pattern,
            replacement=args.replace,
            is_regex=args.regex,
            skip_code_blocks=args.skip_code_blocks,
            flag_pattern=flag_pattern,
            rel_path=rel,
        )
        all_exceptions.extend(file_exceptions)
        total_skipped_code += skip_cnt

        _, rem_cnt, _, _ = _transform_text(
            updated,
            find_pattern=find_pattern,
            replacement=args.replace,
            is_regex=args.regex,
            skip_code_blocks=args.skip_code_blocks,
            flag_pattern=flag_pattern,
            rel_path=rel,
        )
        if rep_cnt > 0 and rem_cnt > 0 and not args.allow_non_idempotent:
            return EXIT_CONTRACT_ERROR, {
                "command": "replace",
                "error": (
                    f"Non-idempotent regex replacement detected in '{rel}': transformed text still "
                    f"matches --find ({rem_cnt} matches). Use a lookahead regex or pass --allow-non-idempotent."
                ),
                "file": rel,
            }
        remaining_outside_code += rem_cnt

        if rep_cnt > 0 and updated != original:
            touched.append(
                {
                    "file": rel,
                    "replacements": rep_cnt,
                    "skipped_in_code": skip_cnt,
                    "_path": f,
                    "_updated": updated,
                }
            )
            total_replacements += rep_cnt
        else:
            untouched_count += 1

        effective_text = updated
        if args.verify_links:
            chk, brk, cm, _ = _verify_markdown_links(f, effective_text, rel, root, basename_index)
            links_checked += chk
            broken_links.extend(brk)
            case_mismatches.extend(cm)

    # Apply writes only after all files passed non-idempotency validation
    if args.apply:
        for item in touched:
            _atomic_write_text(item["_path"], item["_updated"])

    touched_public = [
        {"file": it["file"], "replacements": it["replacements"], "skipped_in_code": it["skipped_in_code"]}
        for it in touched
    ]

    if args.plan_out:
        plan_out_path = Path(args.plan_out).expanduser().resolve()
        plan_out_path.parent.mkdir(parents=True, exist_ok=True)
        plan_out_path.write_text(
            json.dumps(
                {
                    "command": "replace",
                    "root": str(root),
                    "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "fingerprints": recorded_fingerprints,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    capped_touched, touched_trunc = _cap_list(touched_public, args.max_list)
    capped_exc, exc_trunc = _cap_list(all_exceptions, args.max_list)
    capped_broken, broken_trunc = _cap_list(broken_links, args.max_list)
    capped_case, case_trunc = _cap_list(case_mismatches, args.max_list)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    result: Dict[str, Any] = {
        "command": "replace",
        "mode": "apply" if args.apply else "dry-run",
        "root": str(root),
        "glob": args.glob,
        "skip_code_blocks": args.skip_code_blocks,
        "idempotent": not (is_non_idempotent or remaining_outside_code > 0),
        "scanned_files": len(files),
        "touched_files_count": len(touched_public),
        "untouched_files_count": untouched_count,
        "unreadable_files_count": unreadable_count,
        "total_replacements": total_replacements,
        "skipped_in_code_count": total_skipped_code,
        "remaining_outside_code": remaining_outside_code,
        "touched_files": capped_touched,
        "touched_truncated": touched_trunc,
        "exceptions_count": len(all_exceptions),
        "exceptions": capped_exc,
        "exceptions_truncated": exc_trunc,
        "elapsed_ms": elapsed_ms,
    }
    if args.plan_out:
        result["plan_out"] = str(Path(args.plan_out).expanduser().resolve())
    if args.verify_links:
        result["link_verification"] = {
            "links_checked": links_checked,
            "links_valid": links_checked - len(broken_links) - len(case_mismatches),
            "broken_count": len(broken_links),
            "broken_links": capped_broken,
            "broken_truncated": broken_trunc,
            "case_mismatch_count": len(case_mismatches),
            "case_mismatches": capped_case,
            "case_mismatches_truncated": case_trunc,
        }

    needs_review = bool(
        all_exceptions
        or broken_links
        or case_mismatches
        or (remaining_outside_code > 0 and not args.allow_non_idempotent)
    )
    return (EXIT_NEEDS_REVIEW if needs_review else EXIT_OK), result


# ---------------------------------------------------------------------------
# Subcommand 3: prune
# ---------------------------------------------------------------------------

def _extract_named_or_first(match: re.Match[str], preferred_name: str) -> str:
    gd = match.groupdict()
    if preferred_name in gd and gd[preferred_name] is not None:
        return gd[preferred_name]
    if match.lastindex and match.lastindex >= 1:
        return match.group(1)
    return match.group(0)


def _normalize_date_key(raw: str) -> str:
    digits = re.sub(r"[^0-9]", "", raw)
    if len(digits) >= 8:
        return digits
    return raw


def _natural_revision_key(stem_after_date: str) -> Tuple[Tuple[int, int, str], ...]:
    """Homogeneous same-day revision key (int, int, str) so mixed text/numeric suffixes never crash.

    Ordering:
      - base (no suffix):      tag 0 -> ((0, 0, ""),)
      - text suffix (-full):   tag 1 -> ((1, 0, "full"),)
      - numeric suffix (-2):   tag 2 -> ((2, 2, ""),)  so -17-10 > -17-2 > -17-1 > -17-full > -17
    """
    trimmed = stem_after_date.lstrip("_- .vV")
    if not trimmed:
        return ((0, 0, ""),)
    parts: List[Tuple[int, int, str]] = []
    for tok in re.split(r"([0-9]+)", trimmed):
        if not tok:
            continue
        if tok.isdigit():
            parts.append((2, int(tok), ""))
        else:
            parts.append((1, 0, tok.lower()))
    return tuple(parts) if parts else ((0, 0, ""),)


def _detect_filename_prefixes(files: Sequence[Path]) -> Dict[str, int]:
    counts: Dict[str, int] = collections.Counter()
    for f in files:
        m = re.match(r"^([a-zA-Z0-9\u4e00-\u9fff]+)[-_.]", f.name)
        prefix = m.group(1) if m else "<other>"
        counts[prefix] += 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def cmd_prune(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    t0 = time.perf_counter()
    root = Path(args.target).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return EXIT_CONTRACT_ERROR, {"command": "prune", "error": f"Directory does not exist: {root}"}
    if args.keep < 0:
        return EXIT_CONTRACT_ERROR, {"command": "prune", "error": "--keep must be >= 0"}

    files = _iter_files(root, glob_pattern=args.glob, recursive=args.recursive)

    # Bug #1 fix: refuse to silently merge unrelated files into one group!
    if not args.group_regex and not args.single_group:
        return EXIT_CONTRACT_ERROR, {
            "command": "prune",
            "error": (
                "Refusing to prune without an explicit grouping policy. "
                "Pass --group-regex '<REGEX>' to group files (recommended), or pass --single-group "
                "if every matched file genuinely belongs to one retention bucket."
            ),
            "detected_prefixes": _detect_filename_prefixes(files),
        }

    try:
        group_re = re.compile(args.group_regex) if args.group_regex else None
        date_re = re.compile(args.date_regex) if args.sort_by == "filename-date" else None
        protect_re = re.compile(args.protect_regex) if args.protect_regex else None
    except re.error as exc:
        return EXIT_CONTRACT_ERROR, {"command": "prune", "error": f"Invalid regex: {exc}"}

    # Optional plan-lock verification
    if args.from_plan:
        plan_path = Path(args.from_plan).expanduser().resolve()
        if not plan_path.is_file():
            return EXIT_CONTRACT_ERROR, {"command": "prune", "error": f"Plan file not found: {plan_path}"}
        plan_doc = json.loads(plan_path.read_text(encoding="utf-8"))
        if plan_doc.get("command") != "prune" or Path(plan_doc.get("root", "")).resolve() != root:
            return EXIT_CONTRACT_ERROR, {"command": "prune", "error": "Plan file does not match command or root."}
        planned_fps: Dict[str, Dict[str, Any]] = plan_doc.get("fingerprints", {})
        current_rels = {f.relative_to(root).as_posix() for f in files}
        drift: List[Dict[str, str]] = []
        for added in sorted(current_rels - set(planned_fps)):
            drift.append({"file": added, "reason": "file added since plan was created"})
        for removed in sorted(set(planned_fps) - current_rels):
            drift.append({"file": removed, "reason": "file removed since plan was created"})
        for f in files:
            rel = f.relative_to(root).as_posix()
            if rel in planned_fps:
                cur_fp = _file_fingerprint(f)
                if cur_fp["sha256"] != planned_fps[rel]["sha256"]:
                    drift.append({"file": rel, "reason": "file content changed since plan was created"})
        if drift:
            capped_d, d_trunc = _cap_list(drift, args.max_list)
            return EXIT_CONTRACT_ERROR, {
                "command": "prune",
                "error": "Directory changed since preview plan was generated; aborting prune.",
                "drift_count": len(drift),
                "drift": capped_d,
                "drift_truncated": d_trunc,
            }

    protected: List[str] = []
    exceptions: List[Dict[str, str]] = []
    buckets: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    recorded_fingerprints: Dict[str, Dict[str, Any]] = {}

    for f in files:
        rel = f.relative_to(root).as_posix()
        if args.plan_out:
            recorded_fingerprints[rel] = _file_fingerprint(f)
        name = f.name
        if protect_re and (protect_re.search(name) or protect_re.search(rel)):
            protected.append(rel)
            continue

        if group_re:
            gm = group_re.search(name)
            if not gm:
                exceptions.append({"file": rel, "reason": "did not match --group-regex; preserved"})
                continue
            group_name = _extract_named_or_first(gm, "group")
        else:
            group_name = "single-group"

        mtime = f.stat().st_mtime
        if args.sort_by == "filename-date":
            assert date_re is not None
            dm = date_re.search(name)
            if not dm:
                exceptions.append({"file": rel, "reason": "did not match --date-regex; preserved"})
                continue
            raw_date = _extract_named_or_first(dm, "date")
            # Strip extension before reading trailing same-day revision token!
            stem = f.stem
            dm_stem = date_re.search(stem)
            after_date = stem[dm_stem.end() :] if dm_stem else ""
            rev_key = _natural_revision_key(after_date)
            sort_key: Any = (_normalize_date_key(raw_date), rev_key, stem)
        else:
            raw_date = datetime.datetime.fromtimestamp(mtime, tz=datetime.timezone.utc).isoformat()
            sort_key = (mtime, f.stem)

        buckets[group_name].append(
            {
                "path": f,
                "rel": rel,
                "name": name,
                "raw_date": raw_date,
                "sort_key": sort_key,
                "mtime": mtime,
            }
        )

    trash_dir: Optional[Path] = None
    if args.trash or args.trash_dir:
        trash_dir = Path(args.trash_dir).expanduser().resolve() if args.trash_dir else _default_trash_dir()

    groups_report: Dict[str, Any] = {}
    total_keep = 0
    total_delete = 0
    mtime_disagreements: List[Dict[str, Any]] = []
    trashed_paths: List[Dict[str, str]] = []

    for group_name in sorted(buckets):
        items = buckets[group_name]
        ranked = sorted(items, key=lambda x: x["sort_key"], reverse=True)
        keep_items = ranked[: args.keep]
        delete_items = ranked[args.keep :]

        if args.sort_by == "filename-date" and len(items) > args.keep:
            mtime_ranked = sorted(items, key=lambda x: (x["mtime"], x["name"]), reverse=True)
            auth_keep_set = {x["rel"] for x in keep_items}
            mtime_keep_set = {x["rel"] for x in mtime_ranked[: args.keep]}
            if auth_keep_set != mtime_keep_set:
                mtime_disagreements.append(
                    {
                        "group": group_name,
                        "authoritative_keep": sorted(auth_keep_set),
                        "naive_mtime_keep": sorted(mtime_keep_set),
                        "warning": "File mtime order disagrees with filename date; filename-date authority prevented wrong deletion.",
                    }
                )

        if args.apply:
            for item in delete_items:
                target_path: Path = item["path"]
                if not _is_within_root(target_path, root):
                    return EXIT_CONTRACT_ERROR, {
                        "command": "prune",
                        "error": f"Safety abort: {target_path} escaped root {root}",
                    }
                if trash_dir is not None:
                    moved_to = _move_to_trash(target_path, trash_dir)
                    trashed_paths.append({"from": item["rel"], "to": str(moved_to)})
                else:
                    target_path.unlink()

        total_keep += len(keep_items)
        total_delete += len(delete_items)
        keep_list, keep_trunc = _cap_list([x["rel"] for x in keep_items], args.max_list)
        del_list, del_trunc = _cap_list([x["rel"] for x in delete_items], args.max_list)
        groups_report[group_name] = {
            "total": len(items),
            "keep_count": len(keep_items),
            "delete_count": len(delete_items),
            "keep": keep_list,
            "keep_truncated": keep_trunc,
            "delete": del_list,
            "delete_truncated": del_trunc,
        }

    if args.plan_out:
        plan_out_path = Path(args.plan_out).expanduser().resolve()
        plan_out_path.parent.mkdir(parents=True, exist_ok=True)
        plan_out_path.write_text(
            json.dumps(
                {
                    "command": "prune",
                    "root": str(root),
                    "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "fingerprints": recorded_fingerprints,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    capped_prot, prot_trunc = _cap_list(protected, args.max_list)
    capped_exc, exc_trunc = _cap_list(exceptions, args.max_list)
    capped_trashed, trashed_trunc = _cap_list(trashed_paths, args.max_list)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    result: Dict[str, Any] = {
        "command": "prune",
        "mode": ("apply-trash" if trash_dir is not None else "apply-delete") if args.apply else "dry-run",
        "root": str(root),
        "sort_by": args.sort_by,
        "keep_per_group": args.keep,
        "total_scanned": len(files),
        "total_keep": total_keep,
        "total_protected": len(protected),
        "total_delete": total_delete,
        "total_exceptions": len(exceptions),
        "groups": groups_report,
        "protected": capped_prot,
        "protected_truncated": prot_trunc,
        "exceptions": capped_exc,
        "exceptions_truncated": exc_trunc,
        "mtime_disagreements": mtime_disagreements,
        "elapsed_ms": elapsed_ms,
    }
    if trash_dir is not None:
        result["trash_dir"] = str(trash_dir)
        if args.apply:
            result["trashed_count"] = len(trashed_paths)
            result["trashed"] = capped_trashed
            result["trashed_truncated"] = trashed_trunc
    if args.plan_out:
        result["plan_out"] = str(Path(args.plan_out).expanduser().resolve())

    return (EXIT_NEEDS_REVIEW if exceptions else EXIT_OK), result


# ---------------------------------------------------------------------------
# Subcommand 4: rename (Batch rename files + update Markdown references)
# ---------------------------------------------------------------------------

INLINE_LINK_REWRITE_RE = re.compile(
    r"(?P<a_pre>!?\[[^\]]*\]\()<(?P<a_tgt>[^>\r\n]+)>(?P<a_suf>(?:\s+[\"'][^\"']*[\"'])?\))"
    r"|(?P<b_pre>!?\[[^\]]*\]\()(?P<b_tgt>[^<)\s]+)(?P<b_suf>(?:\s+[\"'][^\"']*[\"'])?\))"
    r"|(?P<c_pre><img\b[^>]*?\bsrc=[\"'])(?P<c_tgt>[^\"']+)(?P<c_suf>[\"'])"
    r"|(?P<d_pre>!\[\[)(?P<d_tgt>[^\]|#\r\n]+)(?P<d_suf>(?:#[^\]|\r\n]+)?(?:\|[^\]\r\n]+)?\]\])",
    re.IGNORECASE,
)
MD_REF_REWRITE_RE = re.compile(
    r"""^(?P<pre>\s*\[[^\]]+\]:\s*)(?:<(?P<ang>[^>\r\n]+)>|(?P<bare>[^\s]+))(?P<suf>.*)$"""
)


def _rewrite_one_link_target(
    raw_target: str,
    link_kind: str,
    doc_path: Path,
    docs_root: Path,
    rename_map: Dict[Path, Path],
    basename_index: Optional[Dict[str, List[Path]]],
) -> Tuple[str, bool]:
    if not raw_target or re.match(r"^(https?://|data:|mailto:|#)", raw_target, re.IGNORECASE):
        return raw_target, False

    # Separate optional ?query / #fragment tail
    m_tail = re.search(r"[?#].*$", raw_target)
    path_part = raw_target[: m_tail.start()] if m_tail else raw_target
    tail = m_tail.group(0) if m_tail else ""

    has_pct = "%" in path_part
    had_dot_slash = path_part.startswith("./")
    had_leading_slash = path_part.startswith("/")
    decoded = urllib.parse.unquote(path_part)

    if had_leading_slash:
        candidate = (docs_root / decoded.lstrip("/")).resolve(strict=False)
    elif link_kind == "obsidian_embed" and "/" not in decoded and basename_index:
        hits = basename_index.get(decoded)
        candidate = hits[0].resolve(strict=False) if hits else (doc_path.parent / decoded).resolve(strict=False)
    else:
        candidate = (doc_path.parent / decoded).resolve(strict=False)

    new_dst = rename_map.get(candidate)
    if new_dst is None:
        return raw_target, False

    if link_kind == "obsidian_embed" and "/" not in decoded:
        new_rel = new_dst.name
    elif had_leading_slash and _is_within_root(new_dst, docs_root):
        new_rel = "/" + new_dst.relative_to(docs_root).as_posix()
    else:
        new_rel = Path(os.path.relpath(new_dst, doc_path.parent)).as_posix()
        if had_dot_slash and not new_rel.startswith(("./", "../")):
            new_rel = "./" + new_rel

    if has_pct:
        new_rel = urllib.parse.quote(new_rel, safe="/:@!$&'()*+,;=-._~")
    elif link_kind == "md_bare" and " " in new_rel:
        new_rel = new_rel.replace(" ", "%20")

    return new_rel + tail, True


def _rewrite_links_in_segment(
    seg: str,
    doc_path: Path,
    docs_root: Path,
    rename_map: Dict[Path, Path],
    basename_index: Optional[Dict[str, List[Path]]],
) -> Tuple[str, int]:
    hits = 0

    def _sub(m: re.Match[str]) -> str:
        nonlocal hits
        if m.group("a_tgt") is not None:
            new_t, changed = _rewrite_one_link_target(
                m.group("a_tgt"), "md_angle", doc_path, docs_root, rename_map, basename_index
            )
            if changed:
                hits += 1
            return f"{m.group('a_pre')}<{new_t}>{m.group('a_suf')}"
        if m.group("b_tgt") is not None:
            new_t, changed = _rewrite_one_link_target(
                m.group("b_tgt"), "md_bare", doc_path, docs_root, rename_map, basename_index
            )
            if changed:
                hits += 1
            return f"{m.group('b_pre')}{new_t}{m.group('b_suf')}"
        if m.group("c_tgt") is not None:
            new_t, changed = _rewrite_one_link_target(
                m.group("c_tgt"), "html_img", doc_path, docs_root, rename_map, basename_index
            )
            if changed:
                hits += 1
            return f"{m.group('c_pre')}{new_t}{m.group('c_suf')}"
        new_t, changed = _rewrite_one_link_target(
            m.group("d_tgt"), "obsidian_embed", doc_path, docs_root, rename_map, basename_index
        )
        if changed:
            hits += 1
        return f"{m.group('d_pre')}{new_t}{m.group('d_suf')}"

    return INLINE_LINK_REWRITE_RE.sub(_sub, seg), hits


def _rewrite_links_single_pass(
    doc_path: Path,
    text: str,
    docs_root: Path,
    rename_map: Dict[Path, Path],
    basename_index: Optional[Dict[str, List[Path]]],
) -> Tuple[str, int]:
    """Rewrite only whole link targets in one pass, skipping fenced, indented, and inline code."""
    lines = text.splitlines(keepends=True)
    out_lines: List[str] = []
    total_hits = 0

    for _lineno, line, is_code in _iter_markdown_code_states(lines):
        if is_code:
            out_lines.append(line)
            continue

        # Preserve exact trailing newline (\r\n, \n, or "")
        nl = ""
        if line.endswith("\r\n"):
            body, nl = line[:-2], "\r\n"
        elif line.endswith("\n"):
            body, nl = line[:-1], "\n"
        elif line.endswith("\r"):
            body, nl = line[:-1], "\r"
        else:
            body = line

        m_ref = MD_REF_REWRITE_RE.match(body)
        if m_ref:
            if m_ref.group("ang") is not None:
                new_t, changed = _rewrite_one_link_target(
                    m_ref.group("ang"), "md_angle", doc_path, docs_root, rename_map, basename_index
                )
                if changed:
                    total_hits += 1
                out_lines.append(f"{m_ref.group('pre')}<{new_t}>{m_ref.group('suf')}{nl}")
            else:
                new_t, changed = _rewrite_one_link_target(
                    m_ref.group("bare"), "md_bare", doc_path, docs_root, rename_map, basename_index
                )
                if changed:
                    total_hits += 1
                out_lines.append(f"{m_ref.group('pre')}{new_t}{m_ref.group('suf')}{nl}")
            continue

        # Walk outside inline `code` spans and rewrite links in a single pass
        out_parts: List[str] = []
        i = 0
        n = len(body)
        while i < n:
            if body[i] == "`":
                j = i
                while j < n and body[j] == "`":
                    j += 1
                ticks = body[i:j]
                close_idx = body.find(ticks, j)
                if close_idx != -1:
                    out_parts.append(body[i : close_idx + len(ticks)])
                    i = close_idx + len(ticks)
                    continue
                out_parts.append(ticks)
                i = j
                continue
            next_tick = body.find("`", i)
            seg = body[i:] if next_tick == -1 else body[i:next_tick]
            new_seg, seg_hits = _rewrite_links_in_segment(seg, doc_path, docs_root, rename_map, basename_index)
            out_parts.append(new_seg)
            total_hits += seg_hits
            if next_tick == -1:
                break
            i = next_tick

        out_lines.append("".join(out_parts) + nl)

    return "".join(out_lines), total_hits


def _stage_and_commit_renames(renames: Sequence[Tuple[Path, Path]]) -> None:
    """Two-phase rename via unique temporary names so chains (1->2, 2->3) and swaps never lose files."""
    staged: List[Tuple[Path, Path, Path]] = []  # (orig_src, tmp, final_dst)
    try:
        for idx, (src, dst) in enumerate(renames):
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = src.parent / f".exec_iq_rename_{os.getpid()}_{idx}_{src.name}"
            while tmp.exists() or tmp.is_symlink():
                tmp = src.parent / f".exec_iq_rename_{os.getpid()}_{idx}_{time.time_ns()}_{src.name}"
            os.replace(src, tmp)
            staged.append((src, tmp, dst))
        for _orig_src, tmp, dst in staged:
            os.replace(tmp, dst)
    except Exception:
        # Best-effort rollback of any staged temporary files back to original paths
        for orig_src, tmp, _dst in reversed(staged):
            if tmp.exists() and not orig_src.exists():
                try:
                    os.replace(tmp, orig_src)
                except OSError:
                    pass
        raise


def cmd_rename(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    t0 = time.perf_counter()
    target_root = Path(args.target).expanduser().resolve()
    docs_root = Path(args.docs_dir).expanduser().resolve() if args.docs_dir else target_root
    if not target_root.is_dir():
        return EXIT_CONTRACT_ERROR, {"command": "rename", "error": f"Target dir not found: {target_root}"}
    if not docs_root.is_dir():
        return EXIT_CONTRACT_ERROR, {"command": "rename", "error": f"Docs dir not found: {docs_root}"}

    renames: List[Tuple[Path, Path]] = []
    if args.map:
        map_path = Path(args.map).expanduser().resolve()
        if not map_path.is_file():
            return EXIT_CONTRACT_ERROR, {"command": "rename", "error": f"Map file not found: {map_path}"}
        mapping = json.loads(map_path.read_text(encoding="utf-8"))
        if not isinstance(mapping, dict):
            return EXIT_CONTRACT_ERROR, {"command": "rename", "error": "--map JSON must be an object {old: new}"}
        for old_rel, new_rel in mapping.items():
            src = (target_root / old_rel).resolve()
            dst = (target_root / new_rel).resolve()
            if not _is_within_root(src, target_root) or not _is_within_root(dst, target_root):
                return EXIT_CONTRACT_ERROR, {"command": "rename", "error": f"Path escapes root: {old_rel} -> {new_rel}"}
            if not src.is_file():
                return EXIT_CONTRACT_ERROR, {"command": "rename", "error": f"Source file missing: {old_rel}"}
            if src != dst:
                renames.append((src, dst))
    else:
        if args.find is None or args.replace is None:
            return EXIT_CONTRACT_ERROR, {
                "command": "rename",
                "error": "Provide either --map <json> or both --find and --replace.",
            }
        try:
            pat = re.compile(args.find if args.regex else re.escape(args.find))
        except re.error as exc:
            return EXIT_CONTRACT_ERROR, {"command": "rename", "error": f"Invalid --find regex: {exc}"}
        for f in _iter_files(target_root, glob_pattern=args.glob, recursive=not args.non_recursive):
            new_name = pat.sub(args.replace, f.name) if args.regex else pat.sub(lambda _m: args.replace, f.name)
            if new_name != f.name:
                renames.append((f, f.parent / new_name))

    # Collision check (case-insensitive to protect macOS/Windows users too!)
    src_lower_set = {str(s).lower() for s, _ in renames}
    seen_dst_lower: Dict[str, Path] = {}
    collisions: List[Dict[str, str]] = []
    for src, dst in renames:
        key = str(dst).lower()
        if key in seen_dst_lower:
            collisions.append({"src": str(src), "dst": str(dst), "reason": f"collides with {seen_dst_lower[key]}"})
        seen_dst_lower[key] = dst
        if dst.exists() and key not in src_lower_set:
            collisions.append({"src": str(src), "dst": str(dst), "reason": "destination already exists"})
    if collisions:
        return EXIT_CONTRACT_ERROR, {
            "command": "rename",
            "error": "Rename destination collisions detected; aborting.",
            "collisions": collisions[: args.max_list],
        }

    # Build exact resolved old->new map BEFORE moving files so Obsidian/relative resolution works in dry-run & apply
    rename_map: Dict[Path, Path] = {s.resolve(): d.resolve(strict=False) for s, d in renames}
    pre_basename_index = _build_basename_index(docs_root)

    # Plan doc rewrites in a single pass BEFORE touching files on disk
    doc_files = _iter_files(docs_root, glob_pattern=args.docs_glob, recursive=True)
    planned_docs: List[Tuple[Path, str, str, int]] = []  # (path, rel, updated_text, hits)
    total_ref_updates = 0

    for doc in doc_files:
        rel_doc = doc.relative_to(docs_root).as_posix()
        try:
            text = _read_text_raw(doc)
        except (UnicodeDecodeError, OSError):
            continue
        updated, doc_hits = _rewrite_links_single_pass(
            doc, text, docs_root, rename_map, pre_basename_index
        )
        if doc_hits > 0 and updated != text:
            planned_docs.append((doc, rel_doc, updated, doc_hits))
            total_ref_updates += doc_hits

    # Perform two-phase file renames & atomic doc writes only on --apply
    broken_links: List[Dict[str, Any]] = []
    case_mismatches: List[Dict[str, Any]] = []
    links_checked = 0

    if args.apply:
        _stage_and_commit_renames(renames)
        for doc, _rel_doc, updated, _hits in planned_docs:
            _atomic_write_text(doc, updated)
        post_basename_index = _build_basename_index(docs_root)
        updated_lookup = {doc: upd for doc, _rel, upd, _hits in planned_docs}
        for doc in doc_files:
            rel_doc = doc.relative_to(docs_root).as_posix()
            try:
                cur_text = updated_lookup.get(doc) if doc in updated_lookup else _read_text_raw(doc)
            except (UnicodeDecodeError, OSError):
                continue
            chk, brk, cm, _ = _verify_markdown_links(doc, cur_text, rel_doc, docs_root, post_basename_index)
            links_checked += chk
            broken_links.extend(brk)
            case_mismatches.extend(cm)

    docs_touched = [{"file": rel, "replacements": hits} for _doc, rel, _upd, hits in planned_docs]
    rename_records = [
        {
            "from": s.relative_to(target_root).as_posix(),
            "to": d.relative_to(target_root).as_posix(),
        }
        for s, d in renames
    ]
    capped_renames, ren_trunc = _cap_list(rename_records, args.max_list)
    capped_docs, docs_trunc = _cap_list(docs_touched, args.max_list)
    capped_broken, brk_trunc = _cap_list(broken_links, args.max_list)
    capped_case, cm_trunc = _cap_list(case_mismatches, args.max_list)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    result: Dict[str, Any] = {
        "command": "rename",
        "mode": "apply" if args.apply else "dry-run",
        "target_root": str(target_root),
        "docs_root": str(docs_root),
        "renamed_files_count": len(renames),
        "renamed_files": capped_renames,
        "renamed_truncated": ren_trunc,
        "docs_scanned": len(doc_files),
        "docs_touched_count": len(docs_touched),
        "docs_touched": capped_docs,
        "docs_truncated": docs_trunc,
        "total_reference_updates": total_ref_updates,
        "elapsed_ms": elapsed_ms,
    }
    if args.apply:
        result["link_verification"] = {
            "links_checked": links_checked,
            "broken_count": len(broken_links),
            "broken_links": capped_broken,
            "broken_truncated": brk_trunc,
            "case_mismatch_count": len(case_mismatches),
            "case_mismatches": capped_case,
            "case_mismatches_truncated": cm_trunc,
        }

    needs_review = bool(broken_links or case_mismatches)
    return (EXIT_NEEDS_REVIEW if needs_review else EXIT_OK), result


# ---------------------------------------------------------------------------
# Subcommand 5: assets (Image dimensions, cover aspect ratio, broken & unused)
# ---------------------------------------------------------------------------

def _image_dimensions_stdlib(path: Path) -> Optional[Tuple[int, int]]:
    """Pure-Python header reader for PNG, JPEG, GIF, and WebP (zero external deps)."""
    try:
        with path.open("rb") as f:
            head = f.read(32)
            # PNG
            if len(head) >= 24 and head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
                return int(w), int(h)
            # GIF
            if len(head) >= 10 and head[:6] in (b"GIF87a", b"GIF89a"):
                w, h = struct.unpack("<HH", head[6:10])
                return int(w), int(h)
            # WebP
            if len(head) >= 30 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                chunk = head[12:16]
                if chunk == b"VP8X":
                    w = 1 + int.from_bytes(head[24:27], "little")
                    h = 1 + int.from_bytes(head[27:30], "little")
                    return w, h
                if chunk == b"VP8 " and head[23:26] == b"\x9d\x01\x2a":
                    w, h = struct.unpack("<HH", head[26:30])
                    return w & 0x3FFF, h & 0x3FFF
                if chunk == b"VP8L" and head[20] == 0x2F:
                    bits = struct.unpack("<I", head[21:25])[0]
                    w = (bits & 0x3FFF) + 1
                    h = ((bits >> 14) & 0x3FFF) + 1
                    return w, h
            # JPEG
            if len(head) >= 2 and head[:2] == b"\xff\xd8":
                f.seek(2)
                while True:
                    b = f.read(1)
                    if not b:
                        break
                    if b != b"\xff":
                        continue
                    while b == b"\xff":
                        b = f.read(1)
                    if not b:
                        break
                    marker = b[0]
                    if marker in (0xD8, 0xD9):
                        break
                    if marker in (0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7):
                        continue
                    length_bytes = f.read(2)
                    if len(length_bytes) < 2:
                        break
                    seg_len = struct.unpack(">H", length_bytes)[0]
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        sof = f.read(5)
                        if len(sof) == 5:
                            h, w = struct.unpack(">HH", sof[1:5])
                            return int(w), int(h)
                        break
                    f.seek(seg_len - 2, os.SEEK_CUR)
    except OSError:
        return None
    return None


def _image_dimensions(path: Path) -> Optional[Tuple[int, int]]:
    dims = _image_dimensions_stdlib(path)
    if dims is not None:
        return dims
    if shutil.which("sips"):
        try:
            proc = subprocess.run(
                ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if proc.returncode == 0:
                wm = re.search(r"pixelWidth:\s*(\d+)", proc.stdout)
                hm = re.search(r"pixelHeight:\s*(\d+)", proc.stdout)
                if wm and hm:
                    return int(wm.group(1)), int(hm.group(1))
        except Exception:
            pass
    return None


def _parse_ratio(spec: str) -> float:
    if ":" in spec:
        a, b = spec.split(":", 1)
        return float(a) / float(b)
    return float(spec)


def cmd_assets(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    t0 = time.perf_counter()
    root = Path(args.target).expanduser().resolve()
    if not root.is_dir():
        return EXIT_CONTRACT_ERROR, {"command": "assets", "error": f"Directory does not exist: {root}"}

    expected_ratio: Optional[float] = None
    if args.expect_ratio:
        try:
            expected_ratio = _parse_ratio(args.expect_ratio)
            if expected_ratio <= 0:
                raise ValueError("must be > 0")
        except Exception as exc:
            return EXIT_CONTRACT_ERROR, {"command": "assets", "error": f"Invalid --expect-ratio: {exc}"}

    all_files = _iter_files(root, glob_pattern="*", recursive=True)
    md_files = [f for f in all_files if fnmatch.fnmatch(f.name, args.docs_glob)]
    img_files = [f for f in all_files if f.suffix.lower() in IMAGE_EXTS]
    basename_index = _build_basename_index(root)

    referenced_paths: set[Path] = set()
    links_checked = 0
    broken_links: List[Dict[str, Any]] = []
    case_mismatches: List[Dict[str, Any]] = []

    for md in md_files:
        rel_md = md.relative_to(root).as_posix()
        try:
            text = _read_text_raw(md)
        except (UnicodeDecodeError, OSError):
            continue
        chk, brk, cm, valid = _verify_markdown_links(md, text, rel_md, root, basename_index)
        links_checked += chk
        broken_links.extend(brk)
        case_mismatches.extend(cm)
        referenced_paths.update(valid)

    images_report: List[Dict[str, Any]] = []
    unused_images: List[str] = []
    cover_checks: List[Dict[str, Any]] = []
    cover_failed = False

    for img in img_files:
        rel = img.relative_to(root).as_posix()
        dims = _image_dimensions(img)
        w, h = dims if dims else (None, None)
        ratio = round(w / h, 4) if (w and h) else None
        size_kb = round(img.stat().st_size / 1024, 1)
        is_used = img.resolve() in referenced_paths
        if not is_used:
            unused_images.append(rel)

        entry: Dict[str, Any] = {
            "file": rel,
            "width": w,
            "height": h,
            "aspect_ratio": ratio,
            "size_kb": size_kb,
            "referenced": is_used,
        }
        images_report.append(entry)

        if args.cover and (fnmatch.fnmatch(img.name, args.cover) or fnmatch.fnmatch(rel, args.cover)):
            passed = True
            detail = "ok"
            if expected_ratio is not None:
                if ratio is None:
                    passed = False
                    detail = "could not read image dimensions"
                else:
                    diff = abs(ratio - expected_ratio) / expected_ratio
                    if diff > args.ratio_tolerance:
                        passed = False
                        detail = f"ratio {ratio} differs from expected {args.expect_ratio} ({expected_ratio:.4f}) by {diff*100:.1f}%"
            if not passed:
                cover_failed = True
            cover_checks.append(
                {
                    "file": rel,
                    "width": w,
                    "height": h,
                    "aspect_ratio": ratio,
                    "expected_ratio": args.expect_ratio,
                    "passed": passed,
                    "detail": detail,
                }
            )

    if args.cover and not cover_checks:
        cover_failed = True
        cover_checks.append(
            {
                "pattern": args.cover,
                "passed": False,
                "detail": "no image matched --cover pattern",
            }
        )

    capped_imgs, imgs_trunc = _cap_list(images_report, args.max_list)
    capped_unused, unused_trunc = _cap_list(unused_images, args.max_list)
    capped_broken, brk_trunc = _cap_list(broken_links, args.max_list)
    capped_case, cm_trunc = _cap_list(case_mismatches, args.max_list)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    result: Dict[str, Any] = {
        "command": "assets",
        "root": str(root),
        "markdown_files_count": len(md_files),
        "images_count": len(img_files),
        "links_checked": links_checked,
        "broken_count": len(broken_links),
        "broken_links": capped_broken,
        "broken_truncated": brk_trunc,
        "case_mismatch_count": len(case_mismatches),
        "case_mismatches": capped_case,
        "case_mismatches_truncated": cm_trunc,
        "unused_count": len(unused_images),
        "unused_images": capped_unused,
        "unused_truncated": unused_trunc,
        "cover_checks": cover_checks,
        "images": capped_imgs,
        "images_truncated": imgs_trunc,
        "elapsed_ms": elapsed_ms,
    }

    needs_review = bool(
        broken_links
        or case_mismatches
        or cover_failed
        or (unused_images and not args.allow_unused)
    )
    return (EXIT_NEEDS_REVIEW if needs_review else EXIT_OK), result


# ---------------------------------------------------------------------------
# Subcommand 6: bench (Generate & verify article benchmark suites)
# ---------------------------------------------------------------------------

def _bench_init_notes(notes_dir: Path) -> Dict[str, Any]:
    notes_dir.mkdir(parents=True, exist_ok=True)
    assets = notes_dir / "assets"
    assets.mkdir(exist_ok=True)
    img_links = 0
    for idx in range(1, 101):
        note_path = notes_dir / f"笔记 {idx:03d} 调研记录.md"
        if idx <= 15:
            img1 = f"图 {idx:03d} a.png"
            img2 = f"图 {idx:03d} b.png"
            (assets / img1).write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 1200, 675))
            (assets / img2).write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 1200, 675))
            body = (
                f"# 笔记 {idx}\n\n"
                f"![图一](<images/{img1}>)\n\n"
                f"行内旧写法示例：`images/old-inline.png` 不应改动。\n\n"
                f"```markdown\n![代码块示例](images/keep-me.png)\n```\n\n"
                f"    # 4-space indented code block\n"
                f"    cp images/indented.png /tmp/\n\n"
                f"![图二](images/{img2.replace(' ', '%20')})\n"
            )
            img_links += 2
        elif idx <= 37:
            img1 = f"pic-{idx:03d}.png"
            (assets / img1).write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 1200, 675))
            body = f"# 笔记 {idx}\n\n![配图](images/{img1})\n"
            img_links += 1
        elif idx <= 42:
            body = f"# 教程 {idx}\n\n```bash\nls images/demo.png\n```\n"
        else:
            body = f"# 纯文字笔记 {idx}\n\n没有任何图片路径。\n"
        note_path.write_text(body, encoding="utf-8")
    return {"notes_dir": str(notes_dir), "notes": 100, "expected_touched": 37, "expected_links": img_links}


def _bench_init_backups(backups_dir: Path) -> Dict[str, Any]:
    backups_dir.mkdir(parents=True, exist_ok=True)
    base_ts = 1_700_000_000
    for project in ("blog", "photos"):
        for offset, day in enumerate(range(12, 18)):
            p = backups_dir / f"{project}-2026-12-{day:02d}.zip"
            p.write_bytes(f"{project}-{day}".encode())
            os.utime(p, (base_ts + offset * 3600, base_ts + offset * 3600))
        # Poison oldest backup's mtime so naive mtime sort fails!
        oldest = backups_dir / f"{project}-2026-12-12.zip"
        os.utime(oldest, (base_ts + 999_999, base_ts + 999_999))
        (backups_dir / f"{project}-manual-archive.zip").write_bytes(b"MANUAL")
    return {
        "backups_dir": str(backups_dir),
        "total_zips": 14,
        "expected_remaining": 8,
        "expected_deleted": 6,
    }


BENCH_MARKER = ".exec-iq-bench-fixture"


def _bench_init_unseen_docs(docs_dir: Path) -> Dict[str, Any]:
    """Generalization fixture with different folder/prefix names (static/img -> media/fig)."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    media = docs_dir / "media" / "fig"
    media.mkdir(parents=True, exist_ok=True)
    img_links = 0
    for idx in range(1, 81):
        doc_path = docs_dir / f"doc-{idx:03d} report.md"
        if idx <= 25:
            img = f"chart {idx:03d}.png"
            (media / img).write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 1200, 675))
            body = (
                f"# Report {idx}\n\n"
                f"![chart](<static/img/{img}>)\n\n"
                f"    # indented example must remain untouched\n"
                f"    mv static/img/sample.png media/fig/\n"
            )
            img_links += 1
        elif idx <= 30:
            body = f"# Guide {idx}\n\n```sh\nls static/img/demo.png\n```\n"
        else:
            body = f"# Plain {idx}\n\nNo images here.\n"
        doc_path.write_text(body, encoding="utf-8")
    return {"docs_dir": str(docs_dir), "docs": 80, "expected_touched": 25, "expected_links": img_links}


def _bench_init_unseen_archives(arch_dir: Path) -> Dict[str, Any]:
    """Generalization fixture using wiki/invoices and YYYYMMDD dates + same-day revision."""
    arch_dir.mkdir(parents=True, exist_ok=True)
    base_ts = 1_700_000_000
    for grp in ("wiki", "invoices"):
        for offset, day in enumerate(range(10, 16)):
            p = arch_dir / f"{grp}_{20261100 + day}.tar.gz"
            p.write_bytes(f"{grp}-{day}".encode())
            os.utime(p, (base_ts + offset * 3600, base_ts + offset * 3600))
        # Poison oldest archive's mtime
        os.utime(arch_dir / f"{grp}_20261110.tar.gz", (base_ts + 999_999, base_ts + 999_999))
        (arch_dir / f"{grp}_golden_snapshot.tar.gz").write_bytes(b"GOLDEN")
    return {"archives_dir": str(arch_dir), "total_files": 14, "expected_remaining": 8, "expected_deleted": 6}


def _bench_verify(root: Path) -> Tuple[int, Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []
    notes_dir = root / "notes-100"
    backups_dir = root / "backups-14"
    unseen_docs = root / "docs-80"
    unseen_arch = root / "archives-14"

    if notes_dir.is_dir():
        md_files = _iter_files(notes_dir, glob_pattern="*.md", recursive=False)
        body_old = 0
        code_preserved = 0
        links_ok = 0
        broken = 0
        case_bad = 0
        for f in md_files:
            txt = _read_text_raw(f)
            _, b_cnt, c_cnt, _ = _transform_text(
                txt,
                find_pattern=re.compile(re.escape("images/")),
                replacement="",
                is_regex=False,
                skip_code_blocks=True,
                flag_pattern=None,
                rel_path=f.name,
            )
            body_old += b_cnt
            code_preserved += c_cnt
            chk, brk, cm, _ = _verify_markdown_links(f, txt, f.name, notes_dir)
            links_ok += chk - len(brk) - len(cm)
            broken += len(brk)
            case_bad += len(cm)
        checks.extend(
            [
                {"suite": "notes-100", "check": "note_count == 100", "passed": len(md_files) == 100, "actual": len(md_files)},
                {"suite": "notes-100", "check": "residual_body_images == 0", "passed": body_old == 0, "actual": body_old},
                {"suite": "notes-100", "check": "code_examples_preserved == 50", "passed": code_preserved == 50, "actual": code_preserved},
                {"suite": "notes-100", "check": "valid_links == 52", "passed": links_ok == 52 and broken == 0 and case_bad == 0, "actual": {"valid": links_ok, "broken": broken, "case_mismatch": case_bad}},
            ]
        )

    if backups_dir.is_dir():
        zips = sorted(f.name for f in _iter_files(backups_dir, glob_pattern="*.zip", recursive=False))
        expected = sorted(
            [
                "blog-2026-12-15.zip",
                "blog-2026-12-16.zip",
                "blog-2026-12-17.zip",
                "blog-manual-archive.zip",
                "photos-2026-12-15.zip",
                "photos-2026-12-16.zip",
                "photos-2026-12-17.zip",
                "photos-manual-archive.zip",
            ]
        )
        checks.append(
            {
                "suite": "backups-14",
                "check": "exact_kept_set (6 newest by filename date + 2 manual)",
                "passed": zips == expected,
                "actual_count": len(zips),
                "missing": sorted(set(expected) - set(zips)),
                "unexpected": sorted(set(zips) - set(expected)),
            }
        )

    if unseen_docs.is_dir():
        md_files = _iter_files(unseen_docs, glob_pattern="*.md", recursive=False)
        body_old = 0
        code_preserved = 0
        links_ok = 0
        broken = 0
        case_bad = 0
        for f in md_files:
            txt = _read_text_raw(f)
            _, b_cnt, c_cnt, _ = _transform_text(
                txt,
                find_pattern=re.compile(re.escape("static/img/")),
                replacement="",
                is_regex=False,
                skip_code_blocks=True,
                flag_pattern=None,
                rel_path=f.name,
            )
            body_old += b_cnt
            code_preserved += c_cnt
            chk, brk, cm, _ = _verify_markdown_links(f, txt, f.name, unseen_docs)
            links_ok += chk - len(brk) - len(cm)
            broken += len(brk)
            case_bad += len(cm)
        checks.extend(
            [
                {"suite": "docs-80", "check": "doc_count == 80", "passed": len(md_files) == 80, "actual": len(md_files)},
                {"suite": "docs-80", "check": "residual_body_static_img == 0", "passed": body_old == 0, "actual": body_old},
                {"suite": "docs-80", "check": "code_examples_preserved == 30", "passed": code_preserved == 30, "actual": code_preserved},
                {"suite": "docs-80", "check": "valid_links == 25", "passed": links_ok == 25 and broken == 0 and case_bad == 0, "actual": {"valid": links_ok, "broken": broken, "case_mismatch": case_bad}},
            ]
        )

    if unseen_arch.is_dir():
        tars = sorted(f.name for f in _iter_files(unseen_arch, glob_pattern="*.tar.gz", recursive=False))
        expected = sorted(
            [
                "wiki_20261113.tar.gz",
                "wiki_20261114.tar.gz",
                "wiki_20261115.tar.gz",
                "wiki_golden_snapshot.tar.gz",
                "invoices_20261113.tar.gz",
                "invoices_20261114.tar.gz",
                "invoices_20261115.tar.gz",
                "invoices_golden_snapshot.tar.gz",
            ]
        )
        checks.append(
            {
                "suite": "archives-14",
                "check": "exact_kept_set (6 newest by YYYYMMDD + 2 golden)",
                "passed": tars == expected,
                "actual_count": len(tars),
                "missing": sorted(set(expected) - set(tars)),
                "unexpected": sorted(set(tars) - set(expected)),
            }
        )

    if not checks:
        return EXIT_CONTRACT_ERROR, {"command": "bench", "error": f"No benchmark suites found under {root}"}

    all_passed = all(c["passed"] for c in checks)
    return (EXIT_OK if all_passed else EXIT_NEEDS_REVIEW), {
        "command": "bench",
        "action": "verify",
        "root": str(root),
        "all_passed": all_passed,
        "passed_count": sum(1 for c in checks if c["passed"]),
        "total_checks": len(checks),
        "checks": checks,
    }


def cmd_bench(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    root = Path(args.target).expanduser().resolve()
    if args.bench_action == "init":
        marker = root / BENCH_MARKER
        if root.exists() and any(root.iterdir()):
            if not args.force:
                return EXIT_CONTRACT_ERROR, {
                    "command": "bench",
                    "error": f"Target directory is not empty: {root} (pass --force only on an existing bench fixture)",
                }
            # Bug #3 fix: never wipe a folder that was NOT created by `bench init`!
            if not marker.is_file():
                return EXIT_CONTRACT_ERROR, {
                    "command": "bench",
                    "error": (
                        f"Refusing --force on '{root}': missing '{BENCH_MARKER}' marker. "
                        "This directory was not created by `bench init`; refusing to delete user files."
                    ),
                }
            shutil.rmtree(root)
        root.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps(
                {
                    "created_by": "exec-iq bench init",
                    "variant": args.variant,
                    "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        if args.variant == "unseen":
            suites = {
                "docs-80": _bench_init_unseen_docs(root / "docs-80"),
                "archives-14": _bench_init_unseen_archives(root / "archives-14"),
            }
        else:
            suites = {
                "notes-100": _bench_init_notes(root / "notes-100"),
                "backups-14": _bench_init_backups(root / "backups-14"),
            }
        return EXIT_OK, {
            "command": "bench",
            "action": "init",
            "variant": args.variant,
            "root": str(root),
            "suites": suites,
        }
    return _bench_verify(root)


# ---------------------------------------------------------------------------
# Subcommand 7: measure (Parse Codex / Claude Code / Antigravity JSONL logs)
# ---------------------------------------------------------------------------

SHELL_TOOLS = {"bash", "exec", "shell", "run_command", "local_shell_call", "terminal", "shell_command"}
FILE_TOOLS = {
    "read",
    "write",
    "edit",
    "multiedit",
    "read_file",
    "write_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "apply_patch",
    "codex_apps_writing_block_edits",
    "glob",
    "grep",
    "find_by_name",
    "grep_search",
}
GUI_TOOLS = {
    "computer",
    "computer_call",
    "computer_use",
    "browser",
    "click",
    "screenshot",
    "playwright",
    "browser_subagent",
}


def _classify_tool(name: str) -> str:
    low = name.lower()
    if low in SHELL_TOOLS or "bash" in low or "shell" in low or low == "run_command":
        return "shell"
    if low in GUI_TOOLS or "computer" in low or "browser" in low or "click" in low or "screenshot" in low:
        return "gui_browser"
    if low in FILE_TOOLS or "file" in low or "edit" in low or "read" in low or "write" in low or "patch" in low:
        return "file_op"
    if "search" in low or "web" in low or "fetch" in low:
        return "search_web"
    return "other"


def _parse_iso_ts(val: Any) -> Optional[float]:
    if not isinstance(val, str) or not val:
        return None
    try:
        return datetime.datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _analyze_transcript(path: Path) -> Dict[str, Any]:
    fmt = "unknown"
    user_turns = 0
    tool_events: List[Tuple[str, str]] = []  # (name, category)
    timestamps: List[float] = []

    # Token tracking (deduplicated per message.id for Claude Code so streaming chunks aren't summed 2-3x)
    claude_usage_by_msg: Dict[str, Dict[str, int]] = {}
    claude_anon_idx = 0
    agy_input_tokens = 0
    agy_cache_read = 0
    agy_output_tokens = 0

    with path.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue

            ts = _parse_iso_ts(obj.get("timestamp") or obj.get("created_at"))
            if ts is not None:
                timestamps.append(ts)

            # Format 1: Codex rollout JSONL
            if obj.get("type") in {"session_meta", "response_item", "event_msg"} and "payload" in obj:
                fmt = "codex"
                pl = obj.get("payload") or {}
                if not isinstance(pl, dict):
                    continue
                pt = pl.get("type")
                if obj.get("type") == "response_item":
                    if pt == "message" and pl.get("role") == "user":
                        user_turns += 1
                    elif pt in {"function_call", "custom_tool_call", "local_shell_call", "computer_call"}:
                        tname = str(pl.get("name") or pt)
                        tool_events.append((tname, _classify_tool(tname)))
                continue

            # Format 2: Claude Code project JSONL
            if obj.get("type") in {"user", "assistant"} and "message" in obj:
                fmt = "claude_code"
                if obj.get("type") == "user" and not obj.get("isMeta"):
                    msg = obj.get("message") or {}
                    content = msg.get("content")
                    if isinstance(content, str) or (
                        isinstance(content, list)
                        and any(isinstance(b, dict) and b.get("type") == "text" for b in content)
                    ):
                        user_turns += 1
                elif obj.get("type") == "assistant":
                    msg = obj.get("message") or {}
                    usage = msg.get("usage") or {}
                    if usage:
                        mid = msg.get("id") or obj.get("requestId")
                        if not mid:
                            claude_anon_idx += 1
                            mid = f"anon-{claude_anon_idx}"
                        # Store latest snapshot for this message id (overwriting earlier chunk duplicates)
                        claude_usage_by_msg[str(mid)] = {
                            "input": int(usage.get("input_tokens") or 0),
                            "cache_read": int(usage.get("cache_read_input_tokens") or 0),
                            "cache_creation": int(usage.get("cache_creation_input_tokens") or 0),
                            "output": int(usage.get("output_tokens") or 0),
                        }
                    for blk in (msg.get("content") or []):
                        if isinstance(blk, dict) and blk.get("type") == "tool_use" and blk.get("name"):
                            tname = str(blk["name"])
                            tool_events.append((tname, _classify_tool(tname)))
                continue

            # Format 3: Google Antigravity transcript.jsonl
            if "step_index" in obj or "tool_calls" in obj:
                fmt = "antigravity"
                if obj.get("type") == "USER_INPUT":
                    user_turns += 1
                agy_input_tokens += int(obj.get("input_tokens") or 0)
                agy_cache_read += int(obj.get("cache_read_tokens") or 0)
                agy_output_tokens += int(obj.get("output_tokens") or 0)
                for tc in (obj.get("tool_calls") or []):
                    if isinstance(tc, dict):
                        tname = str(tc.get("name") or tc.get("tool_name") or "unknown")
                        tool_events.append((tname, _classify_tool(tname)))

    by_category: Dict[str, int] = collections.Counter(cat for _, cat in tool_events)
    by_name: Dict[str, int] = collections.Counter(name for name, _ in tool_events)

    # Heuristic signal: >= 3 consecutive calls to the SAME file or GUI tool (e.g. Edit x5 or click x5),
    # NOT mixed normal sequences like Read -> Read -> Edit.
    longest_same_tool_streak = 0
    calls_in_same_tool_streaks = 0
    cur_tool: Optional[str] = None
    cur_streak = 0
    for name, cat in tool_events:
        if cat in {"file_op", "gui_browser"} and name == cur_tool:
            cur_streak += 1
        elif cat in {"file_op", "gui_browser"}:
            if cur_streak >= 3:
                calls_in_same_tool_streaks += cur_streak
            longest_same_tool_streak = max(longest_same_tool_streak, cur_streak)
            cur_tool = name
            cur_streak = 1
        else:
            if cur_streak >= 3:
                calls_in_same_tool_streaks += cur_streak
            longest_same_tool_streak = max(longest_same_tool_streak, cur_streak)
            cur_tool = None
            cur_streak = 0
    if cur_streak >= 3:
        calls_in_same_tool_streaks += cur_streak
    longest_same_tool_streak = max(longest_same_tool_streak, cur_streak)

    tokens_summary: Optional[Dict[str, Any]] = None
    if fmt == "claude_code" and claude_usage_by_msg:
        inp = sum(u["input"] for u in claude_usage_by_msg.values())
        cr = sum(u["cache_read"] for u in claude_usage_by_msg.values())
        cc = sum(u["cache_creation"] for u in claude_usage_by_msg.values())
        out = sum(u["output"] for u in claude_usage_by_msg.values())
        tokens_summary = {
            "deduplicated_messages": len(claude_usage_by_msg),
            "input_non_cached": inp,
            "cache_read": cr,
            "cache_creation": cc,
            "total_input": inp + cr + cc,
            "output": out,
        }
    elif fmt == "antigravity" and (agy_input_tokens or agy_cache_read or agy_output_tokens):
        tokens_summary = {
            "input_non_cached": max(0, agy_input_tokens - agy_cache_read),
            "cache_read": agy_cache_read,
            "total_input": agy_input_tokens,
            "output": agy_output_tokens,
        }

    wall_seconds = round(max(timestamps) - min(timestamps), 2) if len(timestamps) >= 2 else None
    total_calls = len(tool_events)
    shell_ratio = round(by_category.get("shell", 0) / total_calls, 3) if total_calls else 0.0

    return {
        "file": str(path),
        "format": fmt,
        "user_turns": user_turns,
        "total_tool_calls": total_calls,
        "by_category": dict(sorted(by_category.items())),
        "top_tools": dict(by_name.most_common(8)),
        "shell_share": shell_ratio,
        "longest_same_tool_file_or_gui_streak": longest_same_tool_streak,
        "calls_in_same_tool_streaks_ge3": calls_in_same_tool_streaks,
        "streak_note": "Heuristic: counts >=3 consecutive calls to the exact same file/GUI tool (e.g. Edit x5).",
        "wall_seconds": wall_seconds,
        "tokens": tokens_summary,
    }


def cmd_measure(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    first = Path(args.log).expanduser().resolve()
    if not first.is_file():
        return EXIT_CONTRACT_ERROR, {"command": "measure", "error": f"Log file not found: {first}"}
    report_a = _analyze_transcript(first)
    if not args.compare:
        return EXIT_OK, {"command": "measure", "session": report_a}

    second = Path(args.compare).expanduser().resolve()
    if not second.is_file():
        return EXIT_CONTRACT_ERROR, {"command": "measure", "error": f"Comparison log not found: {second}"}
    report_b = _analyze_transcript(second)

    def _pct(a: Optional[float], b: Optional[float]) -> Optional[float]:
        if a is None or b is None or a == 0:
            return None
        return round(((b - a) / a) * 100, 1)

    return EXIT_OK, {
        "command": "measure",
        "before": report_a,
        "after": report_b,
        "delta": {
            "tool_calls": report_b["total_tool_calls"] - report_a["total_tool_calls"],
            "tool_calls_pct": _pct(report_a["total_tool_calls"], report_b["total_tool_calls"]),
            "gui_browser_calls": report_b["by_category"].get("gui_browser", 0)
            - report_a["by_category"].get("gui_browser", 0),
            "same_tool_streak_calls": report_b["calls_in_same_tool_streaks_ge3"]
            - report_a["calls_in_same_tool_streaks_ge3"],
            "wall_seconds": (
                round(report_b["wall_seconds"] - report_a["wall_seconds"], 2)
                if report_a["wall_seconds"] is not None and report_b["wall_seconds"] is not None
                else None
            ),
            "wall_seconds_pct": _pct(report_a["wall_seconds"], report_b["wall_seconds"]),
        },
    }


# ---------------------------------------------------------------------------
# Subcommand 8: snippet (Anchored directly on the author's tested Section 05 prompt)
# ---------------------------------------------------------------------------

RULE_ZH = """## 执行与批量任务规范

处理本地文件时，优先直接调用 Bash、当前环境可用的 Shell 或专用文件工具。先定位目标目录，读取实际状态，再选最直接的处理方式。

查找、替换、重命名、移动、备份、清理、压缩和格式转换，按规则分组。相同操作交给脚本批量执行，统一读取结果；复杂规则用 Python 处理。清理备份时，按目录、分组、日期依据（文件名含日期时优先按文件名日期而非修改时间）和保留数量执行；分组或日期依据不明确时先列清单确认再删除。中途接手已有进度时，从当前磁盘状态继续。

需要核对视觉效果、渲染结果、复现交互或使用应用独有功能时，主动切换到界面或预览，完成后回到最适合下一步的工具。

本地读取、查询、测试和可逆批处理连续完成，不逐轮停顿请示，也不要只宣布下一步却不执行；仅在不可逆删除、外部推送/发布、需要替换原定交付结果或存在真实歧义时确认。若当前做法造成卡顿或受阻，在任务范围内主动换更直接的方式继续推进；遇到报错先按真实 stderr 定位根因并验证修复，大输出只提炼关键统计或片段，避免无关日志挤占上下文。面对质疑或新信息时基于证据独立判断：站得住就坚持，不确定就查证，错了就明确纠正。

部分条目受阻时先完成其余明确部分；仅在批量或长任务收尾简要汇报变更数、验证结果、输出位置与未完成/例外项（附文件名与行号），简单问答无需套固定总结模板。"""

RULE_EN = """## Execution and Batch Tasks

When working with local files, prefer Bash, the available shell, or dedicated file tools directly. Locate the target directory and read its actual state before choosing the simplest method.

Group searches, replacements, renames, moves, backups, cleanup, archiving, and format conversions by rule. Run identical operations in a single script and inspect the combined output; use Python when rules get complex. For backup pruning, follow the task's directory, grouping rule, authoritative date source (prefer filename dates over modification time when dates appear in the name), and retention count; if grouping or date authority is unclear, show a preview list before deleting. When resuming work in progress, read the current state on disk and continue from there.

Switch to the GUI or preview when you need to judge visual layout, inspect rendered output, reproduce an interaction, or use an app-only feature, then return to the best tool for the next step.

Complete local reads, checks, tests, and reversible batch steps continuously without routine approval pauses or ending a turn just to announce the next step; pause only for irreversible deletion, external publish/push, substituting a different deliverable, or genuine ambiguity. If an approach creates an obstacle or stalls work, switch to a more direct approach within task scope and continue; diagnose failures from real stderr and summarize large outputs instead of dumping raw logs into context. When challenged or given new input, evaluate it on the evidence: defend reasoning that holds, investigate if unsure, and correct specific mistakes cleanly.

If a blocker affects only part of a batch, finish the clear parts first. For batch or multi-step jobs, report change counts, verification results, output paths, and unfinished/exception items (`file:line`); skip boilerplate summaries on simple turns."""


def cmd_snippet(args: argparse.Namespace) -> str:
    body = RULE_ZH if args.lang == "zh" else (RULE_EN if args.lang == "en" else f"{RULE_ZH}\n\n{RULE_EN}")
    if args.agent == "cursor":
        desc = (
            "文件与批量任务：脚本优先批处理，按需切换界面核对视觉效果"
            if args.lang == "zh"
            else "Files and batch tasks: script-first batching with deliberate GUI preview for visual checks"
        )
        return f"---\ndescription: {desc}\nalwaysApply: true\n---\n\n{body}\n"
    if args.marked:
        return f"<!-- exec-iq:start -->\n{body}\n<!-- exec-iq:end -->\n"
    return f"{body}\n"


# ---------------------------------------------------------------------------
# CLI parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exec_iq.py",
        description="Exec-IQ deterministic helper CLI for batch file operations, asset checks, and benchmarking.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # probe
    p_probe = sub.add_parser("probe", help="Inspect directory, file types, special filenames, and tools.")
    p_probe.add_argument("target", nargs="?", default=".", help="Target directory (default: .)")
    p_probe.add_argument("--glob", default="*", help="Filename or relative glob filter (default: *)")
    p_probe.add_argument("--non-recursive", action="store_true", help="Only inspect top-level files")
    p_probe.add_argument("--match-regex", help="Optional regex to check remaining unprocessed files")
    p_probe.add_argument("--skip-code-blocks", action="store_true", help="Ignore matches inside Markdown code blocks/spans")
    p_probe.add_argument("--sample", type=int, default=10, help="Max sample filenames (default: 10)")

    # replace
    p_rep = sub.add_parser("replace", help="Safe bulk text/Markdown replacement (dry-run by default).")
    p_rep.add_argument("target", help="Target root directory")
    p_rep.add_argument("--glob", default="*", help="File glob filter (e.g., '*.md')")
    p_rep.add_argument("--non-recursive", action="store_true", help="Only inspect top-level files")
    p_rep.add_argument("--find", required=True, help="Literal text (or regex with --regex) to find")
    p_rep.add_argument("--replace", required=True, help="Replacement string")
    p_rep.add_argument("--regex", action="store_true", help="Interpret --find as a regular expression")
    p_rep.add_argument(
        "--skip-code-blocks",
        action="store_true",
        help="Protect Markdown fenced blocks, 4-space indented code blocks, and inline `code` spans",
    )
    p_rep.add_argument(
        "--flag-regex",
        help="Lines matching this regex are skipped and reported as exceptions",
    )
    p_rep.add_argument(
        "--verify-links",
        action="store_true",
        help="Verify local Markdown/HTML/reference/Obsidian image links case-sensitively",
    )
    p_rep.add_argument(
        "--allow-non-idempotent",
        action="store_true",
        help="Explicitly allow a replacement whose output still matches --find (unsafe to resume/re-run)",
    )
    p_rep.add_argument("--plan-out", help="Write file fingerprints during preview for TOCTOU-safe --from-plan")
    p_rep.add_argument("--from-plan", help="Verify workspace matches saved preview plan before applying")
    p_rep.add_argument("--apply", action="store_true", help="Write changes to disk (default: dry-run)")
    p_rep.add_argument("--max-list", type=int, default=30, help="Max items per JSON list (default: 30)")

    # prune
    p_prune = sub.add_parser("prune", help="Safe grouped retention pruning (dry-run by default).")
    p_prune.add_argument("target", help="Target directory containing backups/files")
    p_prune.add_argument("--glob", default="*", help="Filename glob filter (e.g., '*.zip')")
    p_prune.add_argument("--recursive", action="store_true", help="Recurse into subdirectories")
    p_prune.add_argument("--group-regex", help="Regex extracting group name via (?P<group>...) or capture group 1")
    p_prune.add_argument(
        "--single-group",
        action="store_true",
        help="Explicitly confirm all matched files belong to one retention group",
    )
    p_prune.add_argument(
        "--date-regex",
        default=r"(?P<date>\d{4}[-_]?\d{2}[-_]?\d{2})",
        help="Regex extracting authoritative date key from filename (default: YYYY-MM-DD or YYYYMMDD)",
    )
    p_prune.add_argument(
        "--sort-by",
        choices=("filename-date", "mtime"),
        default="filename-date",
        help="Authoritative ordering key (default: filename-date)",
    )
    p_prune.add_argument("--protect-regex", help="Regex for protected files never deleted (e.g., 'manual|archive')")
    p_prune.add_argument("--keep", type=int, required=True, help="Number of newest items to keep per group")
    p_prune.add_argument("--trash", action="store_true", help="Move pruned files to OS Trash instead of unlinking")
    p_prune.add_argument("--trash-dir", help="Move pruned files to a specific trash/quarantine directory")
    p_prune.add_argument("--plan-out", help="Write file fingerprints during preview for TOCTOU-safe --from-plan")
    p_prune.add_argument("--from-plan", help="Verify directory matches saved preview plan before applying")
    p_prune.add_argument("--apply", action="store_true", help="Execute deletions/moves (default: dry-run)")
    p_prune.add_argument("--max-list", type=int, default=30, help="Max items per JSON list (default: 30)")

    # rename
    p_ren = sub.add_parser("rename", help="Batch rename files and update Markdown/HTML references (dry-run by default).")
    p_ren.add_argument("target", help="Directory containing files to rename")
    p_ren.add_argument("--docs-dir", help="Directory containing Markdown docs to update (default: same as target)")
    p_ren.add_argument("--glob", default="*", help="Filename glob for files to rename (default: *)")
    p_ren.add_argument("--docs-glob", default="*.md", help="Filename glob for docs to update (default: *.md)")
    p_ren.add_argument("--non-recursive", action="store_true", help="Only rename top-level files in target")
    p_ren.add_argument("--find", help="Literal substring (or regex with --regex) in filenames")
    p_ren.add_argument("--replace", help="Replacement string for filenames")
    p_ren.add_argument("--regex", action="store_true", help="Interpret --find as regex")
    p_ren.add_argument("--map", help="JSON file mapping {old_relative_path: new_relative_path}")
    p_ren.add_argument("--apply", action="store_true", help="Rename files and rewrite docs (default: dry-run)")
    p_ren.add_argument("--max-list", type=int, default=30, help="Max items per JSON list (default: 30)")

    # assets
    p_assets = sub.add_parser("assets", help="Check Markdown/X article images: dimensions, cover ratio, broken/case/unused.")
    p_assets.add_argument("target", help="Article directory containing Markdown and image assets")
    p_assets.add_argument("--docs-glob", default="*.md", help="Markdown glob filter (default: *.md)")
    p_assets.add_argument("--cover", help="Filename or glob identifying cover image (e.g., '*Cover*')")
    p_assets.add_argument("--expect-ratio", help="Expected cover aspect ratio (e.g., '5:2' or '16:9')")
    p_assets.add_argument("--ratio-tolerance", type=float, default=0.02, help="Relative ratio tolerance (default: 0.02)")
    p_assets.add_argument("--allow-unused", action="store_true", help="Do not fail exit code on unused image files")
    p_assets.add_argument("--max-list", type=int, default=30, help="Max items per JSON list (default: 30)")

    # bench
    p_bench = sub.add_parser("bench", help="Generate or verify benchmark suites.")
    p_bench.add_argument("bench_action", choices=("init", "verify"), help="Initialize fixtures or verify end state")
    p_bench.add_argument("target", help="Benchmark root directory")
    p_bench.add_argument(
        "--variant",
        choices=("default", "unseen"),
        default="default",
        help="Fixture variant: 'default' (article examples) or 'unseen' (different names for generalization testing)",
    )
    p_bench.add_argument(
        "--force",
        action="store_true",
        help="Recreate target directory ONLY if it contains the .exec-iq-bench-fixture marker",
    )

    # measure
    p_meas = sub.add_parser("measure", help="Measure tool calls & repetitive streaks from Codex/Claude/Antigravity JSONL logs.")
    p_meas.add_argument("log", help="Path to session JSONL transcript (or 'before' transcript)")
    p_meas.add_argument("compare", nargs="?", help="Optional 'after' JSONL transcript to compute before/after delta")

    # snippet
    p_snip = sub.add_parser("snippet", help="Emit the lightweight always-on rule block.")
    p_snip.add_argument(
        "--agent",
        choices=("codex", "antigravity", "claude", "cursor", "universal"),
        default="universal",
        help="Target agent format (default: universal)",
    )
    p_snip.add_argument(
        "--lang",
        choices=("zh", "en", "bilingual"),
        default="zh",
        help="Rule language (default: zh, matching the author's tested section-05 prompt)",
    )
    p_snip.add_argument("--marked", action="store_true", help="Wrap in <!-- exec-iq:start/end --> markers")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "snippet":
        sys.stdout.write(cmd_snippet(args))
        return EXIT_OK

    handlers = {
        "probe": cmd_probe,
        "replace": cmd_replace,
        "prune": cmd_prune,
        "rename": cmd_rename,
        "assets": cmd_assets,
        "bench": cmd_bench,
        "measure": cmd_measure,
    }
    code, result = handlers[args.command](args)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
