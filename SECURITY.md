# Security & Data-Safety Model

`exec-iq-skill` runs entirely offline using Python 3.9+ standard library and POSIX shell, with zero external dependencies and zero network calls.

## Built-In Safety Guarantees

1. **Dry-run by default:** `replace`, `prune`, and `rename` never modify or delete files unless `--apply` is explicitly passed.
2. **Explicit grouping required for pruning:** `prune` refuses to run (exit `2`) without either `--group-regex` or explicit `--single-group`, preventing unrelated files from being merged into one deletion bucket.
3. **Reversible deletion option:** `prune --apply --trash` (or `--trash-dir <DIR>`) moves pruned files to Trash with collision-safe unique names instead of unlinking permanently.
4. **Two-phase atomic renames:** `rename --apply` stages every move through unique temporary names with best-effort rollback so chains (`1.png -> 2.png`, `2.png -> 3.png`), swaps, and case-only renames never overwrite files.
5. **Non-idempotent rewrite protection:** `replace` refuses replacements whose output still matches `--find` (e.g., `images/ -> images/v2/`) unless written with a lookahead regex or explicitly overridden with `--allow-non-idempotent`.
6. **Plan locking (TOCTOU guard):** `replace` and `prune` support `--plan-out <plan.json>` and `--from-plan <plan.json>` to verify SHA-256 file fingerprints before applying.
7. **Symlink & root-escape protection:** Directory walkers skip symlinks (`followlinks=False`), and mutating commands verify targets stay within the requested root directory.
8. **Benchmark marker guard:** `bench init --force` refuses to delete any non-empty directory that does not contain the `.exec-iq-bench-fixture` marker created by `bench init`.
9. **Safe installer & rule management:** `install.sh` archives replaced/uninstalled copies inside hidden `.exec-iq-backup.XXXXXXXX` directories (preventing duplicate skill loads) and updates global rule files strictly inside `<!-- exec-iq:start -->` ... `<!-- exec-iq:end -->` markers without touching existing user rules.

## Reporting Issues

If you discover a file-loss edge case or security bug, open an issue with a minimal reproduction fixture and the exact command invoked.
