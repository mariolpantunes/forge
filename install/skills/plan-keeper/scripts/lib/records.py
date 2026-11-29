"""SPEC.md and ISSUES.md: format checks and the link lines a plan keeps above its first section.

Check lines of a spec are only listed in the file; nothing here runs them.
"""
import hashlib
import re
from pathlib import Path

LINK = re.compile(r"^(?P<kind>Spec|Issues): `(?P<path>[^`]+)`(?P<rest>.*)$")
CONFIRMED = re.compile(r"confirmed (\d{4}-\d{2}-\d{2}) sha ([0-9a-f]{16})")
DATE = r"\d{4}-\d{2}-\d{2}"
NAMES = {"Spec": "SPEC.md", "Issues": "ISSUES.md"}
# field: pattern its value must match
SPEC_FIELDS = {"Rule": r".*\bMUST\b.*", "Why": r".+", "Check": r".+", "Confirmed": DATE}
ISSUE_FIELDS = {"Type": r"bug|blocker|debt", "Status": r"open|blocked", "Opened": DATE, "Problem": r".+", "Next": r".+"}


def issues_skeleton(project: str) -> str:
    return f"# ISSUES: {project}\nNext id: I-1\n"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def entry_errors(text: str, prefix: str, fields: dict) -> list[str]:
    """Check `## <prefix>-n title` entries, their `- Field: value` lines and the `Next id` counter."""
    errs = []
    counter = re.findall(rf"^Next id: {prefix}-(\d+)\s*$", text, re.MULTILINE)
    if len(counter) != 1:
        errs.append(f"needs one `Next id: {prefix}-<n>` line")
    seen = set()
    for block in re.split(r"^(?=## )", text, flags=re.MULTILINE)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(rf"^## {prefix}-(\d+) \S", head)
        if not m:
            errs.append(f"heading is not `## {prefix}-<n> <title>`: {head[:60]}")
            continue
        n = int(m.group(1))
        label = f"{prefix}-{n}"
        if n in seen:
            errs.append(f"{label}: used twice")
        seen.add(n)
        if len(counter) == 1 and n >= int(counter[0]):
            errs.append(f"{label}: not below `Next id: {prefix}-{counter[0]}` (IDs are never reused)")
        for name, pattern in fields.items():
            values = re.findall(rf"^- {name}:[ \t]*(.*?)[ \t]*$", body, re.MULTILINE)
            if len(values) != 1:
                errs.append(f"{label}: needs one `- {name}:` line")
            elif not re.fullmatch(pattern, values[0]):
                errs.append(f"{label}: bad {name}: {values[0][:40]!r}")
    return errs


def preamble(text: str) -> str:
    return re.split(r"^## ", text, maxsplit=1, flags=re.MULTILINE)[0]


def links(text: str) -> dict:
    """{kind: (whole line, path, rest)} from the lines above the first section."""
    found = {}
    for line in preamble(text).split("\n"):
        m = LINK.match(line)
        if m:
            found[m["kind"]] = (line, m["path"], m["rest"])
    return found


def with_link(text: str, kind: str, line: str) -> str:
    """The plan text with the `kind` link replaced by `line`, kept above the first section."""
    head = preamble(text)
    body = text[len(head):]
    kept = [ln for ln in head.rstrip("\n").split("\n") if not ln.startswith(f"{kind}: `")]
    return "\n".join(kept + [line]) + "\n\n" + body


def problems(plan: Path, text: str, home: bool) -> list[str]:
    """Everything wrong with the spec and issues of `plan`; `home` marks a home concept, which has no spec."""
    errs = []
    found = links(text)
    for kind, name in NAMES.items():
        if kind == "Spec" and home:
            if kind in found or (plan.parent / name).is_file():
                errs.append("a home plan has no spec: specs belong to projects")
            continue
        if kind not in found:
            if (plan.parent / name).is_file():
                errs.append(f"{name} exists but the plan has no `{kind}:` link")
            continue
        _, path, rest = found[kind]
        if path != name:
            errs.append(f"{kind} link must be `{name}`, the file beside the plan: {path}")
            continue
        file = plan.parent / name
        if not file.is_file():
            errs.append(f"{kind} link points to a missing file: {path}")
            continue
        fields, prefix = (SPEC_FIELDS, "S") if kind == "Spec" else (ISSUE_FIELDS, "I")
        errs += [f"{path}: {e}" for e in entry_errors(file.read_text(), prefix, fields)]
        if kind == "Spec":
            m = CONFIRMED.search(rest)
            if not m or m.group(2) != sha(file):
                errs.append(f"{path} differs from the confirmed version: show the user the change and wait for "
                            "a yes, then run `plan.py spec confirm`, or restore the file")
    return errs


def lost_links(old: str, new: str) -> list[str]:
    """A compact draft must keep every link line unchanged."""
    kept = links(new)
    return [f"{kind} link line dropped or changed: {line}"
            for kind, (line, _, _) in links(old).items() if kept.get(kind, ("",))[0] != line]


def has_spec(folder: Path) -> bool:
    return (folder / NAMES["Spec"]).is_file()


def open_issues(folder: Path) -> bool:
    """True when ISSUES.md still has an entry. Any `## ` heading counts, so a malformed file is kept too."""
    f = folder / NAMES["Issues"]
    return f.is_file() and bool(re.search(r"^## ", f.read_text(errors="ignore"), re.MULTILINE))


def protected(folder: Path) -> bool:
    """A folder that must not be archived or deleted automatically."""
    return folder.is_dir() and (has_spec(folder) or open_issues(folder))


def has_records(folder: Path) -> bool:
    return any((folder / name).is_file() for name in NAMES.values())
