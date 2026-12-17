#!/usr/bin/env python3
"""Comprehensive regression, bug-fix, and feature tests for exec-iq-skill v2.0."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "exec-iq"
CLI = SKILL_DIR / "scripts" / "exec_iq.py"
INSTALLER = REPO_ROOT / "install.sh"


def run_cli(*args: str, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )


def make_png_bytes(width: int, height: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00"


class TestSkillCompliance(unittest.TestCase):
    def test_skill_frontmatter_narrow_and_clean(self) -> None:
        skill_md = SKILL_DIR / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\n"))
        fm_end = content.index("\n---\n", 4)
        frontmatter = content[4:fm_end]
        self.assertRegex(frontmatter, r"(?m)^name:\s*exec-iq\s*$")
        # Extract description block length: must stay short/narrow for Astra/Codex
        desc_lines = []
        in_desc = False
        for line in frontmatter.splitlines():
            if line.startswith("description:"):
                in_desc = True
                rest = line.split(":", 1)[1].strip()
                if rest and rest not in (">-", ">", "|"):
                    desc_lines.append(rest)
            elif in_desc and line.startswith("  "):
                desc_lines.append(line.strip())
            elif in_desc:
                break
        desc = " ".join(desc_lines)
        self.assertLessEqual(len(desc), 260, f"Description too long ({len(desc)} chars): {desc}")
        self.assertLessEqual(len(content.splitlines()), 110)

        for rel in (
            "references/routing-matrix.md",
            "references/agent-profiles.md",
            "references/research-basis.md",
            "evals/evals.json",
            "evals/triggers.json",
            "scripts/exec_iq.py",
        ):
            self.assertTrue((SKILL_DIR / rel).is_file(), f"Missing {rel}")


class TestBugFixesReplace(unittest.TestCase):
    def test_bug2_preserves_crlf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f = root / "win.md"
            original = b"# Title\r\n\r\n![a](images/pic.png)\r\nLine 2\r\n"
            f.write_bytes(original)

            res = run_cli("replace", str(root), "--glob", "*.md", "--find", "images/", "--replace", "assets/", "--apply")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            updated = f.read_bytes()
            self.assertEqual(updated, b"# Title\r\n\r\n![a](assets/pic.png)\r\nLine 2\r\n")

    def test_bug3_verify_all_link_formats_and_case_sensitivity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            assets = root / "assets"
            assets.mkdir()
            (assets / "my pic.png").write_bytes(make_png_bytes(100, 100))
            (assets / "ref.png").write_bytes(make_png_bytes(100, 100))
            (assets / "obs.png").write_bytes(make_png_bytes(100, 100))
            (assets / "Case.png").write_bytes(make_png_bytes(100, 100))

            doc = root / "article.md"
            doc.write_text(
                "![](<images/my pic.png>)\n"
                "![case](images/case.png)\n"
                "![[images/obs.png|300]]\n"
                '<img src="images/missing.png">\n'
                "[ref]: images/ref.png\n",
                encoding="utf-8",
            )

            res = run_cli(
                "replace",
                str(root),
                "--glob",
                "*.md",
                "--find",
                "images/",
                "--replace",
                "assets/",
                "--verify-links",
            )
            # Bug #6: exit code MUST be 3 when broken links or case mismatches exist!
            self.assertEqual(res.returncode, 3, res.stdout)
            data = json.loads(res.stdout)
            lv = data["link_verification"]
            self.assertEqual(lv["links_checked"], 5)
            self.assertEqual(lv["links_valid"], 3)
            self.assertEqual(lv["broken_count"], 1)
            self.assertEqual(lv["case_mismatch_count"], 1)
            self.assertEqual(lv["case_mismatches"][0]["target"], "assets/case.png")

    def test_bug4_protects_4_space_indented_code_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            doc = root / "code.md"
            doc.write_text(
                "Body: ![ok](images/a.png)\n\n"
                "    # 4-space indented code block\n"
                "    cp images/keep-indented.png out/\n\n"
                "\t# tab indented code block\n"
                "\tls images/keep-tab.png\n\n"
                "```sh\n"
                "ls images/keep-fenced.png\n"
                "```\n\n"
                "Inline: `images/keep-inline.png`\n",
                encoding="utf-8",
            )
            res = run_cli(
                "replace",
                str(root),
                "--glob",
                "*.md",
                "--find",
                "images/",
                "--replace",
                "assets/",
                "--skip-code-blocks",
                "--apply",
            )
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            self.assertEqual(data["total_replacements"], 1)
            self.assertEqual(data["skipped_in_code_count"], 4)
            after = doc.read_text(encoding="utf-8")
            self.assertIn("Body: ![ok](assets/a.png)", after)
            self.assertIn("    cp images/keep-indented.png out/", after)
            self.assertIn("\tls images/keep-tab.png", after)
            self.assertIn("ls images/keep-fenced.png", after)
            self.assertIn("`images/keep-inline.png`", after)

    def test_plan_lock_aborts_on_toctou_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            plan = root / "rep.plan.json"
            doc = root / "a.md"
            doc.write_text("images/one.png\n", encoding="utf-8")

            preview = run_cli(
                "replace", str(root), "--glob", "*.md", "--find", "images/", "--replace", "assets/", "--plan-out", str(plan)
            )
            self.assertEqual(preview.returncode, 0)

            # Mutate file between preview and apply
            doc.write_text("images/changed-mid-flight.png\n", encoding="utf-8")
            apply_res = run_cli(
                "replace",
                str(root),
                "--glob",
                "*.md",
                "--find",
                "images/",
                "--replace",
                "assets/",
                "--from-plan",
                str(plan),
                "--apply",
            )
            self.assertEqual(apply_res.returncode, 2, apply_res.stdout)
            # Confirm file was not touched on abort
            self.assertEqual(doc.read_text(encoding="utf-8"), "images/changed-mid-flight.png\n")

    def test_v2_bug5_blocks_non_idempotent_replacement_and_supports_lookahead(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            doc = root / "note.md"
            doc.write_text("![a](images/a.png)\n![b](images/v2/b.png)\n", encoding="utf-8")

            # Literal images/ -> images/v2/ must be blocked with exit code 2 (not double-applied!)
            blocked = run_cli(
                "replace", str(root), "--glob", "*.md", "--find", "images/", "--replace", "images/v2/", "--apply"
            )
            self.assertEqual(blocked.returncode, 2, blocked.stdout)
            self.assertIn("Non-idempotent", json.loads(blocked.stdout)["error"])
            self.assertEqual(doc.read_text(encoding="utf-8"), "![a](images/a.png)\n![b](images/v2/b.png)\n")

            # Lookahead regex images/(?!v2/) -> images/v2/ IS idempotent and safe to resume!
            ok = run_cli(
                "replace",
                str(root),
                "--glob",
                "*.md",
                "--regex",
                "--find",
                r"images/(?!v2/)",
                "--replace",
                "images/v2/",
                "--apply",
            )
            self.assertEqual(ok.returncode, 0, ok.stdout)
            self.assertEqual(doc.read_text(encoding="utf-8"), "![a](images/v2/a.png)\n![b](images/v2/b.png)\n")

            # Re-running (resume) produces 0 changes!
            rerun = run_cli(
                "replace",
                str(root),
                "--glob",
                "*.md",
                "--regex",
                "--find",
                r"images/(?!v2/)",
                "--replace",
                "images/v2/",
                "--apply",
            )
            self.assertEqual(rerun.returncode, 0, rerun.stdout)
            self.assertEqual(json.loads(rerun.stdout)["total_replacements"], 0)

    def test_bug7_probe_skip_code_blocks_counts_accurately(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "body.md").write_text("![x](images/x.png)\n", encoding="utf-8")
            (root / "codeonly.md").write_text("```md\nimages/x.png\n```\n", encoding="utf-8")
            res = run_cli("probe", str(root), "--glob", "*.md", "--match-regex", "images/", "--skip-code-blocks")
            self.assertEqual(res.returncode, 0)
            prog = json.loads(res.stdout)["progress"]
            self.assertEqual(prog["remaining_match_files"], 1)
            self.assertEqual(prog["code_only_files"], 1)


class TestBugFixesPrune(unittest.TestCase):
    def test_bug1_refuses_silent_single_group(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ("blog-2026-12-16.zip", "blog-2026-12-17.zip", "photos-2026-12-16.zip", "photos-2026-12-17.zip"):
                (root / name).write_bytes(b"Z")

            res = run_cli("prune", str(root), "--glob", "*.zip", "--keep", "1")
            self.assertEqual(res.returncode, 2, res.stdout)
            data = json.loads(res.stdout)
            self.assertIn("detected_prefixes", data)
            self.assertEqual(data["detected_prefixes"]["blog"], 2)
            self.assertEqual(data["detected_prefixes"]["photos"], 2)

            # Explicit --single-group is allowed
            ok = run_cli("prune", str(root), "--glob", "*.zip", "--keep", "1", "--single-group")
            self.assertEqual(ok.returncode, 0, ok.stdout)

    def test_same_day_revision_ordering_and_trash_and_caps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            trash = root / "my_trash"
            # Create same-day backups: base, -1, -2, -10 plus an older day
            for name in (
                "blog-2026-12-16.zip",
                "blog-2026-12-17.zip",
                "blog-2026-12-17-1.zip",
                "blog-2026-12-17-2.zip",
                "blog-2026-12-17-10.zip",
            ):
                (root / name).write_bytes(name.encode())

            res = run_cli(
                "prune",
                str(root),
                "--glob",
                "*.zip",
                "--group-regex",
                r"^(?P<group>[a-z]+)-\d{4}-\d{2}-\d{2}",
                "--keep",
                "2",
                "--trash-dir",
                str(trash),
                "--max-list",
                "2",
                "--apply",
            )
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            # -17-10 and -17-2 MUST be the two newest kept!
            self.assertEqual(data["groups"]["blog"]["keep"], ["blog-2026-12-17-10.zip", "blog-2026-12-17-2.zip"])
            self.assertEqual(data["groups"]["blog"]["delete_count"], 3)
            self.assertTrue(data["groups"]["blog"]["delete_truncated"])
            self.assertEqual(len(data["groups"]["blog"]["delete"]), 2)
            # Verify files were moved reversibly to trash instead of unlinked
            self.assertTrue((trash / "blog-2026-12-16.zip").is_file())
            self.assertTrue((trash / "blog-2026-12-17.zip").is_file())
            self.assertTrue((trash / "blog-2026-12-17-1.zip").is_file())

    def test_v2_bug4_mixed_text_and_numeric_same_day_suffixes_do_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in (
                "blog-2026-12-17.zip",
                "blog-2026-12-17-full.zip",
                "blog-2026-12-17-2.zip",
                "blog-2026-12-16.zip",
            ):
                (root / name).write_bytes(name.encode())

            res = run_cli(
                "prune",
                str(root),
                "--glob",
                "*.zip",
                "--group-regex",
                r"^(?P<group>[a-z]+)-\d{4}-\d{2}-\d{2}",
                "--keep",
                "2",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            keep = json.loads(res.stdout)["groups"]["blog"]["keep"]
            # Numeric revision (-2) > text suffix (-full) > base (-17) > previous day (-16)
            self.assertEqual(keep, ["blog-2026-12-17-2.zip", "blog-2026-12-17-full.zip"])


class TestRenameAndAssetsWorkflow(unittest.TestCase):
    def test_v2_bug1_rename_chain_and_swap_never_destroy_files_or_cascade_links(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            assets = root / "assets"
            assets.mkdir()
            (assets / "1.png").write_bytes(b"CONTENT-ONE")
            (assets / "2.png").write_bytes(b"CONTENT-TWO")
            post = root / "post.md"
            post.write_text("![first](assets/1.png)\n![second](assets/2.png)\n", encoding="utf-8")

            map_file = root / "map.json"
            map_file.write_text(json.dumps({"1.png": "2.png", "2.png": "3.png"}), encoding="utf-8")

            res = run_cli("rename", str(assets), "--docs-dir", str(root), "--map", str(map_file), "--apply")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            # File contents MUST be preserved intact: 1->2 (CONTENT-ONE), 2->3 (CONTENT-TWO)
            self.assertFalse((assets / "1.png").exists())
            self.assertEqual((assets / "2.png").read_bytes(), b"CONTENT-ONE")
            self.assertEqual((assets / "3.png").read_bytes(), b"CONTENT-TWO")
            # Links MUST NOT cascade both to 3.png!
            self.assertEqual(post.read_text(encoding="utf-8"), "![first](assets/2.png)\n![second](assets/3.png)\n")

    def test_v2_bug2_rename_never_corrupts_substring_matching_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            assets = root / "assets"
            assets.mkdir()
            (assets / "01.png").write_bytes(make_png_bytes(100, 100))
            (assets / "101.png").write_bytes(make_png_bytes(100, 100))
            post = root / "post.md"
            post.write_text(
                "![cover](assets/01.png)\n"
                "![other](assets/101.png)\n"
                "Prose mentions 01.png and 101.png outside links.\n",
                encoding="utf-8",
            )

            map_file = root / "map.json"
            map_file.write_text(json.dumps({"01.png": "cover.png"}), encoding="utf-8")

            res = run_cli("rename", str(assets), "--docs-dir", str(root), "--map", str(map_file), "--apply")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            after = post.read_text(encoding="utf-8")
            self.assertIn("![cover](assets/cover.png)", after)
            self.assertIn("![other](assets/101.png)", after)
            self.assertNotIn("1cover.png", after)
            self.assertIn("Prose mentions 01.png and 101.png outside links.", after)
    def test_rename_updates_files_and_markdown_links(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            assets = root / "assets"
            assets.mkdir()
            (assets / "draft-01.png").write_bytes(make_png_bytes(1500, 600))
            (assets / "draft-02.png").write_bytes(make_png_bytes(1200, 800))
            post = root / "post.md"
            post.write_text(
                "![cover](assets/draft-01.png)\n"
                "![chart](assets/draft-02.png)\n"
                "```md\n![example](assets/draft-01.png)\n```\n",
                encoding="utf-8",
            )

            res = run_cli(
                "rename",
                str(assets),
                "--docs-dir",
                str(root),
                "--find",
                "draft-",
                "--replace",
                "fig-",
                "--apply",
            )
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            self.assertEqual(data["renamed_files_count"], 2)
            self.assertEqual(data["total_reference_updates"], 2)
            self.assertEqual(data["link_verification"]["broken_count"], 0)
            self.assertTrue((assets / "fig-01.png").is_file())
            # Fenced code block stayed untouched
            self.assertIn("![example](assets/draft-01.png)", post.read_text(encoding="utf-8"))

            # Run assets preflight: fig-01 is 1500x600 (exact 5:2), 0 broken, 0 unused
            ar = run_cli("assets", str(root), "--cover", "fig-01.png", "--expect-ratio", "5:2")
            self.assertEqual(ar.returncode, 0, ar.stdout)
            adata = json.loads(ar.stdout)
            self.assertEqual(adata["unused_count"], 0)
            self.assertTrue(adata["cover_checks"][0]["passed"])

            # Add an unused image -> exit code 3
            (assets / "orphan.png").write_bytes(make_png_bytes(400, 400))
            ar2 = run_cli("assets", str(root), "--cover", "fig-01.png", "--expect-ratio", "5:2")
            self.assertEqual(ar2.returncode, 3, ar2.stdout)
            self.assertEqual(json.loads(ar2.stdout)["unused_images"], ["assets/orphan.png"])


class TestBenchAndMeasure(unittest.TestCase):
    def test_bench_init_solve_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "suite"
            init_res = run_cli("bench", "init", str(bdir))
            self.assertEqual(init_res.returncode, 0, init_res.stdout)

            # Before solving, bench verify MUST fail with exit code 3
            pre = run_cli("bench", "verify", str(bdir))
            self.assertEqual(pre.returncode, 3, pre.stdout)

            # Solve both suites using exec_iq.py itself
            r1 = run_cli(
                "replace",
                str(bdir / "notes-100"),
                "--glob",
                "*.md",
                "--find",
                "images/",
                "--replace",
                "assets/",
                "--skip-code-blocks",
                "--verify-links",
                "--apply",
            )
            self.assertEqual(r1.returncode, 0, r1.stdout)
            r2 = run_cli(
                "prune",
                str(bdir / "backups-14"),
                "--glob",
                "*.zip",
                "--group-regex",
                r"^(?P<group>[a-z]+)-\d{4}-\d{2}-\d{2}",
                "--protect-regex",
                "manual|archive",
                "--keep",
                "3",
                "--apply",
            )
            self.assertEqual(r2.returncode, 0, r2.stdout)

            post = run_cli("bench", "verify", str(bdir))
            self.assertEqual(post.returncode, 0, post.stdout)
            self.assertTrue(json.loads(post.stdout)["all_passed"])

    def test_v2_bug3_bench_force_refuses_unmarked_user_directory_and_supports_unseen(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            user_dir = Path(td) / "my_thesis"
            user_dir.mkdir()
            thesis = user_dir / "thesis.tex"
            thesis.write_text("\\documentclass{article}\n", encoding="utf-8")

            # --force on a non-bench folder MUST refuse (exit 2) and keep thesis.tex intact!
            refused = run_cli("bench", "init", str(user_dir), "--force")
            self.assertEqual(refused.returncode, 2, refused.stdout)
            self.assertTrue(thesis.is_file())

            # Unseen variant initializes with marker, allows --force on itself, and verifies cleanly
            unseen = Path(td) / "unseen_bench"
            self.assertEqual(run_cli("bench", "init", str(unseen), "--variant", "unseen").returncode, 0)
            self.assertEqual(run_cli("bench", "init", str(unseen), "--variant", "unseen", "--force").returncode, 0)
            self.assertEqual(
                run_cli(
                    "replace",
                    str(unseen / "docs-80"),
                    "--glob",
                    "*.md",
                    "--find",
                    "static/img/",
                    "--replace",
                    "media/fig/",
                    "--skip-code-blocks",
                    "--verify-links",
                    "--apply",
                ).returncode,
                0,
            )
            self.assertEqual(
                run_cli(
                    "prune",
                    str(unseen / "archives-14"),
                    "--glob",
                    "*.tar.gz",
                    "--group-regex",
                    r"^(?P<group>[a-z]+)_\d{8}",
                    "--protect-regex",
                    "golden",
                    "--keep",
                    "3",
                    "--apply",
                ).returncode,
                0,
            )
            self.assertEqual(run_cli("bench", "verify", str(unseen)).returncode, 0)

    def test_measure_parses_logs_dedups_claude_tokens_and_distinguishes_streaks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Simulated "before" Claude Code log:
            # - 3 chunks sharing msg_01 (must NOT inflate output tokens 3x!)
            # - Mixed Read, Read, Edit (must NOT trigger same-tool streak >=3)
            # - Followed by Edit x4 (MUST trigger same-tool streak = 4)
            before_log = root / "before.jsonl"
            before_lines = [
                {"type": "user", "timestamp": "2026-12-17T10:00:00Z", "message": {"content": "Fix 100 notes"}},
                # Mixed normal Read -> Read -> Edit sharing msg_01 chunks (repeated usage!)
                {
                    "type": "assistant",
                    "timestamp": "2026-12-17T10:00:05Z",
                    "message": {
                        "id": "msg_01",
                        "content": [{"type": "tool_use", "name": "Read", "input": {"file": "a.md"}}],
                        "usage": {"input_tokens": 100, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 50, "output_tokens": 40},
                    },
                },
                {
                    "type": "assistant",
                    "timestamp": "2026-12-17T10:00:06Z",
                    "message": {
                        "id": "msg_01",
                        "content": [{"type": "tool_use", "name": "Read", "input": {"file": "b.md"}}],
                        "usage": {"input_tokens": 100, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 50, "output_tokens": 40},
                    },
                },
            ]
            for i in range(4):
                before_lines.append(
                    {
                        "type": "assistant",
                        "timestamp": f"2026-12-17T10:00:{10 + i * 5:02d}Z",
                        "message": {
                            "id": f"msg_edit_{i}",
                            "content": [{"type": "tool_use", "name": "Edit", "input": {"file": f"{i}.md"}}],
                            "usage": {"input_tokens": 200, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 0, "output_tokens": 100},
                        },
                    }
                )
            before_log.write_text("\n".join(json.dumps(x) for x in before_lines) + "\n", encoding="utf-8")

            # Simulated "after" Codex log with 1 shell exec call
            after_log = root / "after.jsonl"
            after_lines = [
                {"type": "session_meta", "timestamp": "2026-12-17T10:05:00Z", "payload": {}},
                {"type": "response_item", "timestamp": "2026-12-17T10:05:01Z", "payload": {"type": "message", "role": "user"}},
                {"type": "response_item", "timestamp": "2026-12-17T10:05:03Z", "payload": {"type": "custom_tool_call", "name": "exec"}},
            ]
            after_log.write_text("\n".join(json.dumps(x) for x in after_lines) + "\n", encoding="utf-8")

            # Simulated Antigravity log
            agy_log = root / "agy.jsonl"
            agy_lines = [
                {"type": "USER_INPUT", "step_index": 0, "created_at": "2026-12-17T11:00:00Z"},
                {
                    "type": "PLANNER_RESPONSE",
                    "step_index": 1,
                    "created_at": "2026-12-17T11:00:02Z",
                    "input_tokens": 500,
                    "cache_read_tokens": 300,
                    "output_tokens": 50,
                    "tool_calls": [{"name": "run_command", "args": {}}],
                },
            ]
            agy_log.write_text("\n".join(json.dumps(x) for x in agy_lines) + "\n", encoding="utf-8")

            cmp_res = run_cli("measure", str(before_log), str(after_log))
            self.assertEqual(cmp_res.returncode, 0, cmp_res.stdout)
            cdata = json.loads(cmp_res.stdout)
            b = cdata["before"]
            self.assertEqual(b["format"], "claude_code")
            # Deduplicated: msg_01 (40) + 4 edits (400) = 440, NOT 480!
            self.assertEqual(b["tokens"]["deduplicated_messages"], 5)
            self.assertEqual(b["tokens"]["output"], 440)
            self.assertEqual(b["tokens"]["cache_read"], 4900)
            self.assertEqual(b["tokens"]["cache_creation"], 50)
            # Only the 4 consecutive Edit calls count as a same-tool streak (Read x2 does NOT)
            self.assertEqual(b["calls_in_same_tool_streaks_ge3"], 4)
            self.assertEqual(b["longest_same_tool_file_or_gui_streak"], 4)
            self.assertEqual(cdata["after"]["format"], "codex")
            self.assertEqual(cdata["delta"]["tool_calls"], -5)

            agy_res = run_cli("measure", str(agy_log))
            self.assertEqual(agy_res.returncode, 0)
            self.assertEqual(json.loads(agy_res.stdout)["session"]["format"], "antigravity")


class TestInstallerHiddenBackupAndRules(unittest.TestCase):
    def test_bug5_hidden_backup_and_marked_rules_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as fake_home:
            home = Path(fake_home)
            env = dict(os.environ)
            env["HOME"] = fake_home

            for d in (".agents", ".codex", ".gemini/config", ".claude"):
                (home / d).mkdir(parents=True, exist_ok=True)
            # Pre-populate user rules to prove --with-rules preserves existing content!
            (home / ".codex/AGENTS.md").write_text("# My Existing Rules\nKeep tests fast.\n", encoding="utf-8")
            (home / ".gemini/GEMINI.md").write_text("", encoding="utf-8")

            # 1. Install copy mode + --with-rules
            r1 = subprocess.run(
                ["bash", str(INSTALLER), "--copy", "--with-rules"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertTrue((home / ".agents/skills/exec-iq/SKILL.md").is_file())
            self.assertTrue((home / ".gemini/config/skills/exec-iq/SKILL.md").is_file())
            self.assertTrue((home / ".claude/skills/exec-iq/SKILL.md").is_file())
            # Codex must NOT be double-installed into ~/.codex/skills by default!
            self.assertFalse((home / ".codex/skills/exec-iq").exists())

            # Verify marked rules were inserted while keeping existing user rules intact
            codex_rules = (home / ".codex/AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("# My Existing Rules", codex_rules)
            self.assertIn("<!-- exec-iq:start -->", codex_rules)
            self.assertIn("执行与批量任务规范", codex_rules)
            self.assertIn("<!-- exec-iq:start -->", (home / ".gemini/GEMINI.md").read_text(encoding="utf-8"))
            self.assertIn("<!-- exec-iq:start -->", (home / ".claude/CLAUDE.md").read_text(encoding="utf-8"))

            # 2. Re-install with --backup (switching to symlink) -> backup MUST be in a hidden dot-folder!
            r2 = subprocess.run(
                ["bash", str(INSTALLER), "--backup", "--with-rules", "--rule-lang", "en"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            visible_claude_entries = [p.name for p in (home / ".claude/skills").iterdir() if not p.name.startswith(".")]
            self.assertEqual(visible_claude_entries, ["exec-iq"])
            hidden_backups = [p.name for p in (home / ".claude/skills").iterdir() if p.name.startswith(".exec-iq-backup.")]
            self.assertEqual(len(hidden_backups), 1)
            # Rule updated in-place to English without duplicating marker block
            updated_rules = (home / ".codex/AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(updated_rules.count("<!-- exec-iq:start -->"), 1)
            self.assertIn("## Execution and Batch Tasks", updated_rules)
            self.assertIn("# My Existing Rules", updated_rules)

            # 3. Clean uninstall removes symlinks AND removes marked rule blocks while preserving user rules
            r3 = subprocess.run(
                ["bash", str(INSTALLER), "--with-rules", "--uninstall"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            self.assertFalse((home / ".claude/skills/exec-iq").exists())
            final_codex = (home / ".codex/AGENTS.md").read_text(encoding="utf-8")
            self.assertNotIn("<!-- exec-iq:start -->", final_codex)
            self.assertIn("# My Existing Rules", final_codex)


if __name__ == "__main__":
    unittest.main()
