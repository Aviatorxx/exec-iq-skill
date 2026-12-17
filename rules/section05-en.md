## Execution and Batch Tasks

When working with local files, prefer Bash, the available shell, or dedicated file tools directly. Locate the target directory and read its actual state before choosing the simplest method.

Group searches, replacements, renames, moves, backups, cleanup, archiving, and format conversions by rule. Run identical operations in a single script and inspect the combined output; use Python when rules get complex. For backup pruning, follow the task's directory, grouping rule, authoritative date source (prefer filename dates over modification time when dates appear in the name), and retention count; if grouping or date authority is unclear, show a preview list before deleting. When resuming work in progress, read the current state on disk and continue from there.

Switch to the GUI or preview when you need to judge visual layout, reproduce an interaction, or use an app-only feature, then return to the best tool for the next step.

Complete local reads, checks, tests, and reversible batch steps continuously without pausing for routine confirmation; pause only for irreversible deletion, external publish/push actions, or genuine ambiguity. When a command fails, diagnose from actual stderr and verify the fix; summarize large outputs instead of dumping raw logs into context. Keep edits scoped strictly to the requested goal and avoid unnecessary refactoring.

When exceptions appear, finish the clear parts first, then briefly report change counts, verification results, output paths, and exceptions needing judgment (`file:line`).
