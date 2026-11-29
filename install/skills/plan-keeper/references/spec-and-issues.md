# SPEC.md and ISSUES.md

Read before writing or changing either file.

Both are optional and sit beside the plan. In a project that is `.agents/`, which git always ignores, with every file in it.
A project uses both; a home concept uses only `ISSUES.md`.
Lines above the first `##` of the plan link them. Keep those lines when compacting.

## SPEC.md: core rules that must not be violated

Only invariants: preferences, tasks and findings stay where they are.

    # SPEC: <project>
    Next id: S-2

    ## S-1 <short title>
    - Rule: one statement with MUST or MUST NOT
    - Why: one line
    - Check: a command, or manual
    - Confirmed: YYYY-MM-DD

1. Show the user the exact new or changed wording and wait for an explicit yes before writing it. This covers removing a rule.
2. After the yes, write the file and run `plan.py spec confirm [--plan P]`. It checks the format, stores a hash and links the file.
3. Never run `spec confirm` to silence `check`. When the file differs from the confirmed version, show the user the change.
4. When a task conflicts with a rule, stop and ask. Do not edit the rule to fit the task.
5. Record code that already breaks a rule as an issue.
6. `Check:` lines are only listed. `plan.py` never runs them; read a command before running it yourself.

The hash detects an edit that was not recorded. It cannot prove that the user agreed.

## ISSUES.md: problems the project still has

    # ISSUES: <project>
    Next id: I-2

    ## I-1 <short title>
    - Type: bug, blocker or debt
    - Status: open or blocked
    - Opened: YYYY-MM-DD
    - Problem: what happens and how to see it
    - Next: the next action, or what blocks it
    - Related: a spec rule or an upstream link (optional)

1. Create and link it with `plan.py issues link [--plan P]`, then edit the file.
2. A new entry takes the `Next id`; raise the counter. An ID is never reused.
3. List only unresolved problems. After checking a fix, remove the entry and add one Done line with its ID and the evidence.
4. A planned action in the plan's Next cites the ID without repeating the problem.
5. Link an upstream tracker item instead of copying it. Creating one needs the user's permission.

## What the script protects

- `check` exits 1 on a bad format, a missing or unlinked file, or a spec that differs from the confirmed version.
- `verify` and `replace` refuse a draft that drops or changes a link line.
- `prune` neither archives nor deletes a folder with open issues or a spec.
- `prune` does not merge two concepts that both have one of the files.
