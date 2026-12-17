#!/usr/bin/env bash
set -euo pipefail

# Universal zero-Node installer for the `exec-iq` Agent Skill and always-on rules.
# Default auto-detected targets are verified skill paths:
#   agents      -> ~/.agents/skills          (shared standard: OpenAI Codex, Gemini CLI, etc.)
#   antigravity -> ~/.gemini/config/skills   (Google Antigravity)
#   claude      -> ~/.claude/skills          (Claude Code)
#   cursor      -> ~/.cursor/skills          (Cursor)
# Optional explicit target:
#   codex       -> ~/.codex/skills           (opt-in only; avoid duplicating ~/.agents/skills)
#
# With --with-rules, cleanly inserts/updates/removes a marked block
# (<!-- exec-iq:start --> ... <!-- exec-iq:end -->) in:
#   ~/.codex/AGENTS.md, ~/.gemini/GEMINI.md, ~/.claude/CLAUDE.md

SKILL_NAME="exec-iq"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="${REPO_DIR}/skills/${SKILL_NAME}"
CLI_PY="${SKILL_SRC}/scripts/exec_iq.py"
COPY_MARKER=".exec-iq-copy"

MODE="symlink"
DRY_RUN=0
UNINSTALL=0
TARGETS=""
BACKUP=0
WITH_RULES=0
RULE_LANG="zh"

DEFAULT_TARGETS=(agents antigravity claude cursor)

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Install the `exec-iq` skill (and optionally its always-on rule block) into
verified local AI agent directories.

Options:
  --target LIST      Comma-separated skill targets:
                     agents,antigravity,claude,cursor (optional: codex)
                     Note: Codex reads ~/.agents/skills by default; only pass
                     `codex` explicitly if your build uses ~/.codex/skills.
  --with-rules       Insert/update (or remove on --uninstall) a marked always-on
                     rule block in ~/.codex/AGENTS.md, ~/.gemini/GEMINI.md,
                     and ~/.claude/CLAUDE.md for detected/targeted agents.
  --rule-lang LANG   Always-on rule language: zh (default, section-05 prompt), en, bilingual
  --copy             Copy skill files instead of creating symlinks
  --backup           Move a conflicting installation to a hidden backup folder
                     (.exec-iq-backup.XXXXXXXX) so agents do not double-load it
  --uninstall        Remove matching symlinks, archive managed copies, and
                     remove marked rule blocks (with --with-rules)
  --dry-run          Show planned actions without modifying files
  -h, --help         Show this help message

Examples:
  ./install.sh --dry-run
  ./install.sh --with-rules
  ./install.sh --with-rules --rule-lang en --target agents,antigravity,claude
  ./install.sh --with-rules --uninstall
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      if [[ ! "${2:-}" =~ ^[a-z]+(,[a-z]+)*$ ]]; then
        echo "Expected a comma-separated target list." >&2
        exit 2
      fi
      TARGETS="$2"
      shift 2
      ;;
    --with-rules) WITH_RULES=1; shift ;;
    --rule-lang)
      case "${2:-}" in
        zh|en|bilingual) RULE_LANG="$2"; shift 2 ;;
        *) echo "Invalid --rule-lang (expected zh, en, or bilingual)." >&2; exit 2 ;;
      esac
      ;;
    --backup) BACKUP=1; shift ;;
    --copy) MODE="copy"; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "${SKILL_SRC}/SKILL.md" ]]; then
  echo "Error: skill source not found at ${SKILL_SRC}/SKILL.md" >&2
  exit 1
fi

target_dir_for() {
  case "$1" in
    agents)      echo "${HOME}/.agents/skills" ;;
    antigravity) echo "${HOME}/.gemini/config/skills" ;;
    claude)      echo "${HOME}/.claude/skills" ;;
    cursor)      echo "${HOME}/.cursor/skills" ;;
    codex)       echo "${HOME}/.codex/skills" ;;
    *)
      echo "Error: unknown target '$1'" >&2
      exit 1
      ;;
  esac
}

parent_dir_for() {
  case "$1" in
    agents)      echo "${HOME}/.agents" ;;
    antigravity) echo "${HOME}/.gemini/config" ;;
    claude)      echo "${HOME}/.claude" ;;
    cursor)      echo "${HOME}/.cursor" ;;
    codex)       echo "${HOME}/.codex" ;;
  esac
}

SELECTED=()
if [[ -n "${TARGETS}" ]]; then
  IFS=',' read -r -a SELECTED <<< "${TARGETS}"
else
  for name in "${DEFAULT_TARGETS[@]}"; do
    pdir="$(parent_dir_for "${name}")"
    if [[ -d "${pdir}" ]]; then
      SELECTED+=("${name}")
    fi
  done
  if [[ ${#SELECTED[@]} -eq 0 ]]; then
    SELECTED=(agents)
  fi
fi

# Validate all destinations before modifying anything.
for name in "${SELECTED[@]}"; do
  root="$(target_dir_for "${name}")"
  dest="${root}/${SKILL_NAME}"
  if [[ -L "${dest}" && "$(readlink "${dest}")" == "${SKILL_SRC}" ]]; then
    continue
  fi
  if [[ -e "${dest}" || -L "${dest}" ]]; then
    if [[ ${UNINSTALL} -eq 1 ]]; then
      if [[ -L "${dest}" || ! -f "${dest}/${COPY_MARKER}" ]]; then
        echo "Refusing to uninstall an unmanaged target: ${dest}" >&2
        exit 1
      fi
    elif [[ ${BACKUP} -ne 1 ]]; then
      echo "Existing target: ${dest}. Pass --backup to archive it into a hidden folder." >&2
      exit 1
    fi
  fi
done

archive_hidden() {
  local root="$1"
  local dest="$2"
  local folder
  # Hidden dot-directory prevents agents from scanning and double-loading the archived SKILL.md
  folder="$(mktemp -d "${root}/.exec-iq-backup.XXXXXXXX")"
  mv "${dest}" "${folder}/${SKILL_NAME}"
  echo "  archived previous installation -> ${folder}/${SKILL_NAME}"
}

for name in "${SELECTED[@]}"; do
  root="$(target_dir_for "${name}")"
  dest="${root}/${SKILL_NAME}"
  ours=0
  if [[ -L "${dest}" && "$(readlink "${dest}")" == "${SKILL_SRC}" ]]; then
    ours=1
  fi

  echo "[skill:${name}] ${dest}"
  if [[ ${UNINSTALL} -eq 1 ]]; then
    if [[ ! -L "${dest}" && ! -e "${dest}" ]]; then
      echo "  absent"
      continue
    fi
    if [[ ${DRY_RUN} -eq 1 ]]; then
      echo "  [dry-run] uninstall ${dest}"
    elif [[ ${ours} -eq 1 ]]; then
      unlink "${dest}"
      echo "  removed symlink"
    else
      archive_hidden "${root}" "${dest}"
    fi
    continue
  fi

  if [[ ${ours} -eq 1 && "${MODE}" == "symlink" ]]; then
    echo "  ok: already linked -> ${SKILL_SRC}"
    continue
  fi
  if [[ ${DRY_RUN} -eq 1 ]]; then
    echo "  [dry-run] ${MODE} ${SKILL_SRC} -> ${dest}"
    continue
  fi

  mkdir -p "${root}"
  stage="$(mktemp -d "${root}/.exec-iq-stage.XXXXXXXX")"
  if [[ "${MODE}" == "copy" ]]; then
    cp -R "${SKILL_SRC}" "${stage}/${SKILL_NAME}"
    touch "${stage}/${SKILL_NAME}/${COPY_MARKER}"
  else
    ln -s "${SKILL_SRC}" "${stage}/${SKILL_NAME}"
  fi
  if [[ -L "${dest}" || -e "${dest}" ]]; then
    archive_hidden "${root}" "${dest}"
  fi
  mv "${stage}/${SKILL_NAME}" "${dest}"
  rmdir "${stage}"
  echo "  installed (${MODE})"
done

# Manage marked always-on rule blocks safely without clobbering existing user rules.
manage_rule_file() {
  local label="$1"
  local file_path="$2"
  local action="$3"

  echo "[rule:${label}] ${file_path}"
  if [[ ${DRY_RUN} -eq 1 ]]; then
    echo "  [dry-run] ${action} marked block (lang=${RULE_LANG}) in ${file_path}"
    return 0
  fi

  python3 - "${file_path}" "${action}" "${CLI_PY}" "${RULE_LANG}" <<'PY'
from pathlib import Path
import re
import subprocess
import sys

file_path = Path(sys.argv[1])
action = sys.argv[2]
cli_py = sys.argv[3]
lang = sys.argv[4]

START = "<!-- exec-iq:start -->"
END = "<!-- exec-iq:end -->"
BLOCK_RE = re.compile(r"\n?<!-- exec-iq:start -->.*?<!-- exec-iq:end -->\n?", re.DOTALL)

if action == "remove":
    if not file_path.is_file():
        print("  absent")
        sys.exit(0)
    raw = file_path.read_text(encoding="utf-8")
    if START not in raw:
        print("  no exec-iq block present")
        sys.exit(0)
    cleaned = BLOCK_RE.sub("\n", raw).strip()
    file_path.write_text((cleaned + "\n") if cleaned else "", encoding="utf-8")
    print("  removed marked block")
    sys.exit(0)

# upsert
block = subprocess.check_output(
    [sys.executable, cli_py, "snippet", "--lang", lang, "--marked"],
    text=True,
).strip()

file_path.parent.mkdir(parents=True, exist_ok=True)
existing = file_path.read_text(encoding="utf-8") if file_path.is_file() else ""
if START in existing and END in existing:
    updated = BLOCK_RE.sub("\n" + block + "\n", existing).strip() + "\n"
    state = "updated marked block"
elif existing.strip():
    updated = existing.rstrip() + "\n\n" + block + "\n"
    state = "appended marked block"
else:
    updated = block + "\n"
    state = "created with marked block"
file_path.write_text(updated, encoding="utf-8")
print(f"  {state}")
PY
}

if [[ ${WITH_RULES} -eq 1 ]]; then
  rule_action="upsert"
  if [[ ${UNINSTALL} -eq 1 ]]; then
    rule_action="remove"
  fi
  if [[ -d "${HOME}/.codex" ]]; then
    manage_rule_file "codex" "${HOME}/.codex/AGENTS.md" "${rule_action}"
  fi
  if [[ -d "${HOME}/.gemini" ]]; then
    manage_rule_file "antigravity" "${HOME}/.gemini/GEMINI.md" "${rule_action}"
  fi
  if [[ -d "${HOME}/.claude" ]]; then
    manage_rule_file "claude" "${HOME}/.claude/CLAUDE.md" "${rule_action}"
  fi
fi
