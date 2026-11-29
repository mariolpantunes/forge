"""Keep a plan folder small: lock files in one place, few safety copies, a report of unlinked notes."""
import fcntl
import re
from pathlib import Path

NOTE_ROOTS = ("PLAN.md", "SPEC.md", "ISSUES.md")


def lock_file(locks: Path, path: Path) -> Path:
    """The lock for `path`, kept in `locks`.

    Named by the identity of the parent folder, not by its spelling: symlinks and, on a case-insensitive
    disk, differently cased paths must share one lock. Lock files are never deleted, since two processes
    could then lock different files.
    """
    st = path.parent.stat()
    return locks / f"{st.st_dev}-{st.st_ino}-{path.name}.lock"


def drop_legacy_lock(plan: Path) -> bool:
    """Remove the unused `<plan>.lock` of older versions, unless a process holds it or it has content."""
    old = plan.with_name(plan.name + ".lock")
    if old.is_symlink() or not old.is_file() or old.stat().st_size:
        return False
    with open(old, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        old.unlink(missing_ok=True)
    return True


def trim_copies(arch: Path, keep: int) -> int:
    """Delete all but the newest `keep` safety copies; their names sort by time."""
    old = sorted(arch.glob("PLAN-*.md"))[:-keep] if arch.is_dir() else []
    for f in old:
        f.unlink(missing_ok=True)
    return len(old)


def unlinked_notes(folder: Path) -> list[str]:
    """Files in notes/ that neither the plan, the spec, the issues nor a linked note mentions.

    `notes/tried.md` is the ledger overflow the skill searches by name, so it always counts as linked.
    """
    notes = folder / "notes"
    if not notes.is_dir():
        return []
    left = {f.relative_to(notes).as_posix(): f for f in notes.rglob("*") if f.is_file() and not f.name.startswith(".")}
    texts = [(folder / n).read_text(errors="ignore") for n in NOTE_ROOTS if (folder / n).is_file()]
    if "tried.md" in left:
        texts.append(left.pop("tried.md").read_text(errors="ignore"))
    from_note = False
    while texts:
        found = []
        for rel in left:
            # the plan writes `notes/<file>`; a note may name its neighbour by the bare file name
            prefix = "(?:notes/)?" if from_note else "notes/"
            rx = re.compile(rf"(?<![\w-]){prefix}{re.escape(rel)}(?![\w/-]|\.\w)")
            if any(rx.search(t) for t in texts):
                found.append(rel)
        texts = [left.pop(rel).read_text(errors="ignore") for rel in found]
        from_note = True
    return [f"notes/{rel}" for rel in sorted(left)]
