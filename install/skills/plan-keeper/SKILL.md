---
name: plan-keeper
description: "Create, update, route and compact PLAN.md files: pick or continue a project or home plan, add entries, keep a plan under 8k tokens, prune old home plans. Use at the start of every task and whenever reading, updating or compacting any PLAN.md."
---

# plan-keeper

Command: `uv run ~/.agents/skills/plan-keeper/scripts/plan.py` (below: `plan.py`). Details: `references/format.md`.

## Pick the plan

1. In a project folder the plan is `./.agents/PLAN.md`: run `plan.py check` first, and if it reports `verdict compact` or `OVER CAP`, compact it (below) before adding new work.
2. In the home folder run `plan.py prune`, then `plan.py find "<task in a few English words>"`.
3. `verdict: continue`: use the printed plan.
4. `verdict: new`: run `plan.py init --desc "<one line: what the work is, with its key nouns>"` and use the printed plan path (`init` and `add` update `~/.agents/plans/PLAN.md` automatically; do not edit the router by hand).
5. A chat that writes no files needs no plan.
6. A task that changes files in another project folder: write its entry to `<folder>/.agents/PLAN.md` with `plan.py add --plan <folder> ...` (also links `<folder>` in the home router).
7. Once the plan exists, record the skills you loaded: `plan.py add [--plan P] Key "Skills loaded: <names>"`.

## Write

1. Add an entry with `plan.py add [--plan P] <Done|Current|Next|Aborted|Key> "<text>"`.
   The five required headings are `## Done`, `## Current`, `## Next`, `## Aborted`, `## Key knowledge`.
2. The home router holds one line per concept; `find` matches the task against that line, so reword it when the work shifts (`add --desc "<new line>"`).
3. One entry: what was done, output paths, the rerun command, the decision, the next step.
4. Text over 3 lines goes to `notes/` by itself; the entry keeps a link.
5. A subagent never runs `add`; the parent records its result.
6. Before retrying an approach, grep the plan and `.agents/notes/` (`notes/tried.md` too) for it.
7. At the end of the task run `plan.py check [--plan P]`.
8. If any output says `OVER CAP` or `verdict compact`, compact (below) before continuing.

## Spec and issues

1. When the plan links `SPEC.md`, read it before changing anything: its rules must not be violated.
2. Change a spec only after the user agreed to the exact wording, then run `plan.py spec confirm`.
3. Keep unresolved problems in `ISSUES.md`: `plan.py issues link` creates it. Remove an entry once its fix is checked.
4. Read `references/spec-and-issues.md` before writing either file, and when `plan.py check` reports a problem in one.

## Compact (plan over 8k tokens)

1. `plan.py archive --plan P`: a verbatim copy in `plan-archive/` (the newest 3 are kept); note the printed hash.
2. Read the plan and write a draft to `/tmp/<project>/plan-draft.md`.
3. Draft rules: at most 3 lines per entry; target 4k tokens; exactly these headings, in this order:
   `## Done`, `## Current`, `## Next`, `## Aborted`, `## Key knowledge`.
4. Keep the `Spec:` and `Issues:` lines above the first heading unchanged. Keep every output path and rerun command that is still live; keep open Next items and the Current state verbatim.
5. Put each tested idea as one line in `### Tried` under Key knowledge: idea, result, evidence path (at most 40; older ones go to `notes/tried.md`).
6. Move run lists, result tables and long findings to `notes/<topic>.md` and link them.
7. `plan.py verify --plan P --new <draft>`: restore each missing path or command, or drop it on purpose.
8. `plan.py replace --plan P --new <draft> --expect <hash>`.
9. If replace says the plan changed, run `archive` again and merge the new entries into the draft.
10. Compacting the home router: only rows of closed or broken concepts go; `plan.py prune` does it.

## Home plans

- `plan.py prune` adopts old dated folders, merges concepts whose descriptions overlap, archives concepts idle for 14 days without Next items, and deletes archive items after 30 days.
- A folder with open issues or a spec is not archived or deleted; two folders that both have records are not merged.
- It runs without asking; merged and archived folders stay in `~/.agents/plans/.archive/` for 30 days.
- Plans of other projects are linked from the router, never moved.

Notes:
- Beside the plan: no logs or scratch (use `/tmp/<project>`), helpers only while the plan names them, unlinked notes deleted only if the user agrees.
- The first `add` in a git project also writes `.agents/` to its `.gitignore`: say so in the final report.
- Plans, descriptions and notes are English even when the chat is not: translate the task before `find` and `init`.
- Write nothing to `~/.agents/PLAN.md`; the home plan is `~/.agents/plans/PLAN.md`.
