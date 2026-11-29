"""Tests for plan-keeper plan.py in a throwaway HOME. Usage: python3 -m unittest plan_keeper_test.py"""
import fcntl
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

SCRIPT = Path(os.environ.get("PLAN_SCRIPT", Path(__file__).resolve().parent.parent / "skills/plan-keeper/scripts/plan.py"))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.plans = self.home / ".agents" / "plans"
        self.env = {**os.environ, "PLAN_KEEPER_HOME": str(self.home)}
        self.env.pop("PLAN_KEEPER_PLANS", None)

    def tearDown(self):
        self.tmp.cleanup()

    def run_plan(self, *args, cwd=None, code=0):
        r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.home, env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def new_concept(self, desc, text="started"):
        out = self.run_plan("init", "--desc", desc)
        plan = [ln.split(": ", 1)[1] for ln in out.splitlines() if ln.startswith("plan: ")][0]
        self.run_plan("add", "--plan", plan, "Done", text)
        return plan


class HomeRouter(Base):
    def test_find_new_on_empty_router(self):
        out = self.run_plan("find", "write", "a", "paper", "about", "privacy")
        self.assertIn("verdict: new", out)
        self.assertIn("init --desc", out)

    def test_add_in_home_needs_plan(self):
        out = self.run_plan("add", "Done", "x", code=1)
        self.assertIn("--plan", out)

    def test_add_to_unknown_home_plan_is_refused(self):
        out = self.run_plan("add", "--plan", str(self.plans / "deadbeef"), "Done", "x", code=1)
        self.assertIn("init --desc", out)

    def test_portuguese_text_gets_a_warning(self):
        out = self.run_plan("init", "--desc", "preparar um curso de IA para a UNAVE com 12 horas")
        self.assertIn("in English", out)
        out = self.run_plan("init", "--desc", "course on AI for the university")
        self.assertNotIn("in English", out)
        out = self.run_plan("find", "preciso", "de", "um", "curso", "de", "IA")
        self.assertIn("translate", out)

    def test_init_needs_description(self):
        self.run_plan("init", code=1)

    def test_create_find_continue(self):
        plan = self.new_concept("tune the forge hints file for the agents")
        self.assertRegex(plan, r"/\.agents/plans/[0-9a-f]{8}/PLAN\.md$|^~/\.agents/plans/[0-9a-f]{8}/PLAN\.md$")
        router = (self.plans / "PLAN.md").read_text()
        self.assertIn("- tune the forge hints file for the agents | ~/.agents/plans/", router)
        out = self.run_plan("find", "update", "the", "forge", "hints", "file")
        self.assertIn("verdict: continue", out)
        self.assertIn("description: tune the forge hints file", out)
        out = self.run_plan("find", "write", "a", "paper", "about", "differential", "privacy")
        self.assertIn("verdict: new", out)

    def test_two_concepts_get_two_folders(self):
        self.new_concept("tune the forge hints file for the agents")
        self.new_concept("paper on differential privacy for smart meters")
        self.assertEqual(len([d for d in self.plans.iterdir() if d.is_dir()]), 2)
        out = self.run_plan("find", "continue", "the", "privacy", "paper", "on", "smart", "meters")
        self.assertIn("description: paper on differential privacy", out)

    def test_other_project_gets_entry_and_gitignore(self):
        proj = self.home / "git" / "demo"
        (proj / ".git").mkdir(parents=True)
        out = self.run_plan("add", "--plan", str(proj), "Done", "fixed typo in README")
        self.assertIn("added .agents/ to", out)
        self.assertIn(".agents/", (proj / ".gitignore").read_text())
        self.assertIn("fixed typo in README", (proj / ".agents" / "PLAN.md").read_text())
        self.assertIn(str(proj).replace(str(self.home), "~"), (self.plans / "PLAN.md").read_text())
        # a second add does not duplicate the gitignore line or the router row
        self.run_plan("add", "--plan", str(proj), "--desc", "demo project for tests", "Done", "second")
        self.assertEqual((proj / ".gitignore").read_text().count(".agents/"), 1)
        self.assertEqual((self.plans / "PLAN.md").read_text().count("/.agents/PLAN.md"), 1)
        self.assertIn("- demo project for tests | ", (self.plans / "PLAN.md").read_text())

    def test_project_add_uses_cwd_plan(self):
        proj = self.home / "git" / "demo"
        proj.mkdir(parents=True)
        out = self.run_plan("add", "Current", "doing X", cwd=proj)
        self.assertIn("ok:", out)
        self.assertTrue((proj / ".agents" / "PLAN.md").exists())
        self.assertFalse((self.plans / "PLAN.md").exists())


class Entries(Base):
    def test_long_entry_goes_to_notes(self):
        proj = self.home / "p"
        proj.mkdir()
        long = "result table\n" + "\n".join(f"row {i} " + "x" * 60 for i in range(20))
        self.run_plan("add", "Key", long, cwd=proj)
        text = (proj / ".agents" / "PLAN.md").read_text()
        self.assertIn("-> notes/", text)
        self.assertEqual(len(list((proj / ".agents" / "notes").glob("*.md"))), 1)
        self.assertNotIn("row 19", text)

    def test_section_order_and_alias(self):
        proj = self.home / "p"
        proj.mkdir()
        self.run_plan("add", "Done", "a", cwd=proj)
        self.run_plan("add", "key", "b", cwd=proj)
        text = (proj / ".agents" / "PLAN.md").read_text()
        self.assertLess(text.index("## Done"), text.index("## Key knowledge"))
        self.assertLess(text.index("- " + date.today().isoformat() + " a"), text.index("## Current"))

    def test_over_cap_warning(self):
        proj = self.home / "p"
        (proj / ".agents").mkdir(parents=True)
        (proj / ".agents" / "PLAN.md").write_text("# P\n\n## Done\n" + "- line of history, filler text here\n" * 1000
                                                  + "\n## Current\n\n## Next\n\n## Aborted\n\n## Key knowledge\n")
        out = self.run_plan("add", "Next", "one more", cwd=proj)
        self.assertIn("OVER CAP", out)
        out = self.run_plan("check", cwd=proj)
        self.assertIn("verdict compact", out)

    def test_parallel_adds_lose_nothing(self):
        proj = self.home / "p"
        proj.mkdir()
        self.run_plan("add", "Done", "seed", cwd=proj)
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda i: self.run_plan("add", "Done", f"parallel entry {i}", cwd=proj), range(16)))
        text = (proj / ".agents" / "PLAN.md").read_text()
        for i in range(16):
            self.assertIn(f"parallel entry {i}\n", text)


class Compact(Base):
    def setUp(self):
        super().setUp()
        self.proj = self.home / "p"
        self.proj.mkdir()
        self.plan = self.proj / ".agents" / "PLAN.md"
        self.run_plan("add", "Done", "ran `uv run train.py --seed 1` -> `out/m1.pt`", cwd=self.proj)
        self.run_plan("add", "Aborted", "tried dropout 0.9: worse, see `out/log1.txt`", cwd=self.proj)

    def test_flow(self):
        out = self.run_plan("archive", cwd=self.proj)
        h = [ln.split(": ")[1] for ln in out.splitlines() if ln.startswith("hash:")][0]
        draft = self.proj / "draft.md"
        good = self.plan.read_text()
        draft.write_text(good.replace("`out/m1.pt`", ""))
        out = self.run_plan("verify", "--new", str(draft), cwd=self.proj)
        self.assertIn("missing from the new plan: 1", out)
        self.assertIn("out/m1.pt", out)
        (self.proj / ".agents" / "notes").mkdir()
        (self.proj / ".agents" / "notes" / "moved.md").write_text("`out/m1.pt`\n")
        out = self.run_plan("verify", "--new", str(draft), cwd=self.proj)
        self.assertIn("missing from the new plan: 0", out)
        (self.proj / ".agents" / "notes" / "moved.md").unlink()
        draft.write_text("# P\n\n## Done\n")
        out = self.run_plan("verify", "--new", str(draft), cwd=self.proj, code=1)
        self.assertIn("missing section", out)
        draft.write_text(good)
        self.run_plan("add", "Done", "written by another session", cwd=self.proj)
        out = self.run_plan("replace", "--new", str(draft), "--expect", h, cwd=self.proj, code=3)
        self.assertIn("changed since", out)
        h2 = [ln.split(": ")[1] for ln in self.run_plan("archive", cwd=self.proj).splitlines() if ln.startswith("hash:")][0]
        draft.write_text(self.plan.read_text().replace("seed", "SEED"))
        out = self.run_plan("replace", "--new", str(draft), "--expect", h2, cwd=self.proj)
        self.assertIn("replaced", out)
        self.assertTrue(list((self.proj / ".agents" / "plan-archive").glob("PLAN-*.md")))

    def test_archive_expires(self):
        self.run_plan("archive", cwd=self.proj)
        f = next((self.proj / ".agents" / "plan-archive").glob("PLAN-*.md"))
        old = time.time() - 40 * 86400
        os.utime(f, (old, old))
        out = self.run_plan("check", cwd=self.proj)
        self.assertIn("expired 1", out)
        self.assertFalse(f.exists())


SPEC = ("# SPEC: demo\nNext id: S-2\n\n## S-1 Raw data is read only\n- Rule: code MUST NOT write into data/raw\n"
        "- Why: results must be reproducible\n- Check: `touch {marker}`\n- Confirmed: 2026-01-02\n")
ISSUE = ("\n## I-1 Loader drops a row\n- Type: bug\n- Status: open\n- Opened: 2026-01-02\n"
         "- Problem: the last row is lost\n- Next: add a failing test\n")


class Housekeeping(Base):
    def setUp(self):
        super().setUp()
        self.proj = self.home / "p"
        self.proj.mkdir()
        self.dir = self.proj / ".agents"
        self.plan = self.dir / "PLAN.md"
        self.run_plan("add", "Done", "started", cwd=self.proj)
        self.locks = self.home / ".agents" / ".locks"

    def copies(self):
        return sorted((self.dir / "plan-archive").glob("PLAN-*.md"))

    def test_no_lock_file_beside_plans(self):
        self.new_concept("sort the seed catalogue by family")
        self.assertEqual(list(self.home.rglob("PLAN.md.lock")), [])
        self.assertTrue(list(self.locks.glob("*-PLAN.md.lock")))

    def test_aliases_of_a_plan_share_one_lock(self):
        self.run_plan("add", "--plan", str(self.proj), "Done", "links the project in the router")
        before = set(self.locks.iterdir())
        alias = self.home / "alias"
        alias.symlink_to(self.proj)
        self.run_plan("add", "--plan", str(alias), "Done", "through a symlink")
        upper = self.home / "P"
        if upper.exists():  # case-insensitive disk
            self.run_plan("add", "--plan", str(upper), "Done", "through another spelling")
        self.assertEqual({f.name for f in self.locks.iterdir()} - {f.name for f in before}, set())

    def test_add_waits_for_the_central_lock(self):
        lock = self.locks / f"{self.dir.stat().st_dev}-{self.dir.stat().st_ino}-PLAN.md.lock"
        self.assertTrue(lock.is_file())
        with open(lock, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            p = subprocess.Popen([sys.executable, str(SCRIPT), "add", "Done", "waited"], cwd=self.proj,
                                 env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with self.assertRaises(subprocess.TimeoutExpired):
                p.wait(timeout=1)
            self.assertNotIn("waited", self.plan.read_text())
        self.assertEqual(p.wait(timeout=30), 0)
        self.assertIn("waited", self.plan.read_text())

    def test_check_removes_only_an_idle_empty_legacy_lock(self):
        old = self.dir / "PLAN.md.lock"
        old.write_text("")
        with open(old, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.run_plan("check", cwd=self.proj)
            self.assertTrue(old.exists(), "held by another process")
        self.assertIn("unused lock file", self.run_plan("check", cwd=self.proj))
        self.assertFalse(old.exists())
        old.write_text("something\n")
        self.run_plan("check", cwd=self.proj)
        self.assertTrue(old.exists(), "not empty")

    def test_only_the_newest_three_copies_stay(self):
        for i in range(5):
            self.run_plan("add", "Done", f"step {i}", cwd=self.proj)
            self.run_plan("archive", cwd=self.proj)
        self.assertEqual(len(self.copies()), 3)
        self.assertIn("step 4", self.copies()[-1].read_text())
        self.assertIn("step 2", self.copies()[0].read_text())

    def test_retry_on_unchanged_plan_reuses_the_copy(self):
        for _ in range(4):
            self.run_plan("archive", cwd=self.proj)
        self.assertEqual(len(self.copies()), 1)

    def test_check_trims_copies_left_by_older_versions(self):
        arch = self.dir / "plan-archive"
        arch.mkdir()
        for i in range(6):
            (arch / f"PLAN-2026010{i}-000000.md").write_text(str(i))
        self.assertIn("removed 3 archived copies", self.run_plan("check", cwd=self.proj))
        self.assertEqual([f.read_text() for f in self.copies()], ["3", "4", "5"])

    def test_copy_of_a_long_idle_plan_does_not_expire_at_once(self):
        old = time.time() - 40 * 86400
        os.utime(self.plan, (old, old))
        self.run_plan("archive", cwd=self.proj)
        self.run_plan("check", cwd=self.proj)
        self.assertEqual(len(self.copies()), 1)

    def test_unlinked_notes_are_listed_and_kept(self):
        notes = self.dir / "notes"
        self.run_plan("add", "Done", "a long finding\n" + "detail\n" * 5, cwd=self.proj)  # linked by the script
        for name, text in (("topic.md", "see more.md\n"), ("more.md", "x\n"), ("tried.md", "see `notes/old.md`\n"),
                           ("old.md", "x\n"), ("orphan.md", "see island.md\n"), ("island.md", "x\n"),
                           ("a.md", "x\n")):
            (notes / name).write_text(text)
        self.run_plan("add", "Key", "details in notes/topic.md and notes/data.md", cwd=self.proj)
        out = self.run_plan("check", cwd=self.proj)
        self.assertIn("unlinked notes: 3", out)
        listed = {ln.strip() for ln in out.splitlines() if ln.startswith("    notes/")}
        self.assertEqual(listed, {"notes/a.md", "notes/island.md", "notes/orphan.md"})
        self.assertEqual(len(list(notes.iterdir())), 8)


class Records(Base):
    def setUp(self):
        super().setUp()
        self.proj = self.home / "p"
        (self.proj / ".git").mkdir(parents=True)
        self.dir = self.proj / ".agents"
        self.plan = self.dir / "PLAN.md"
        self.run_plan("add", "Done", "started", cwd=self.proj)
        self.marker = self.home / "ran"
        self.spec = SPEC.format(marker=self.marker)

    def check(self, code=0):
        return self.run_plan("check", cwd=self.proj, code=code)

    def confirm(self, text=None, code=0):
        (self.dir / "SPEC.md").write_text(text or self.spec)
        return self.run_plan("spec", "confirm", cwd=self.proj, code=code)

    def link_issues(self, entries=""):
        self.run_plan("issues", "link", cwd=self.proj)
        f = self.dir / "ISSUES.md"
        if entries:
            f.write_text(f.read_text().replace("I-1", "I-2") + entries)
        return f

    def test_plain_project_needs_neither_file(self):
        self.check()
        self.assertFalse((self.dir / "SPEC.md").exists())
        self.assertFalse((self.dir / "ISSUES.md").exists())

    def test_confirm_links_above_sections_and_never_runs_check_lines(self):
        self.confirm()
        self.confirm()
        self.check()
        head = self.plan.read_text().split("## Done")[0]
        self.assertEqual(head.count("Spec: `SPEC.md` confirmed"), 1)
        self.assertFalse(self.marker.exists())

    def test_edit_after_confirmation_fails_check_until_confirmed_again(self):
        self.confirm()
        (self.dir / "SPEC.md").write_text(self.spec.replace("MUST NOT", "MUST"))
        self.assertIn("differs from the confirmed version", self.check(code=1))
        self.run_plan("spec", "confirm", cwd=self.proj)
        self.check()

    def test_confirm_refuses_bad_format(self):
        for bad in (self.spec.replace("MUST NOT", "should not"), self.spec.replace("Next id: S-2", "Next id: S-1"),
                    self.spec.replace("- Why: results must be reproducible\n", ""), "# SPEC: demo\nNext id: S-1\n",
                    self.spec + "\n## Notes\nfree text\n"):
            with self.subTest(bad=bad[-60:]):
                self.confirm(bad, code=1)
                self.assertNotIn("Spec:", self.plan.read_text())

    def test_unlinked_or_missing_file_fails_check(self):
        (self.dir / "ISSUES.md").write_text("# ISSUES: demo\nNext id: I-1\n")
        self.assertIn("has no `Issues:` link", self.check(code=1))
        self.link_issues()
        self.check()
        (self.dir / "ISSUES.md").unlink()
        self.assertIn("missing file", self.check(code=1))

    def test_link_must_stay_beside_the_plan(self):
        (self.proj / "SPEC.md").write_text(self.spec)
        self.plan.write_text(self.plan.read_text().replace("## Done", "Spec: `../SPEC.md`\n\n## Done", 1))
        self.assertIn("beside the plan", self.check(code=1))

    def test_issue_format(self):
        f = self.link_issues(ISSUE)
        self.check()
        good = f.read_text()
        for old, new in (("Type: bug", "Type: wish"), ("Status: open", "Status: closed"),
                         ("- Next: add a failing test\n", ""), ("Next id: I-2", "Next id: I-1")):
            with self.subTest(new=new):
                f.write_text(good.replace(old, new))
                self.check(code=1)
        f.write_text(good + ISSUE)
        self.assertIn("used twice", self.check(code=1))

    def test_commands_keep_agents_folder_ignored(self):
        gi = self.proj / ".gitignore"
        for cmd in (("issues", "link"), ("spec", "confirm")):
            gi.write_text("venv/\n")
            (self.dir / "SPEC.md").write_text(self.spec)
            self.run_plan(*cmd, cwd=self.proj)
            self.assertEqual(gi.read_text(), "venv/\n.agents/\n")

    def test_home_concept_has_issues_but_no_spec(self):
        plan = self.new_concept("home chores for the lab machines")
        folder = Path(plan.replace("~", str(self.home))).parent
        self.run_plan("issues", "link", "--plan", plan)
        (folder / "SPEC.md").write_text(self.spec)
        self.assertIn("belong to projects", self.run_plan("spec", "confirm", "--plan", plan, code=1))
        self.assertIn("belong to projects", self.run_plan("check", "--plan", plan, code=1))

    def test_compaction_cannot_drop_or_change_links(self):
        self.confirm()
        self.link_issues()
        out = self.run_plan("archive", cwd=self.proj)
        h = next(ln.split(": ")[1] for ln in out.splitlines() if ln.startswith("hash:"))
        good = self.plan.read_text()
        draft = self.proj / "draft.md"
        for bad in (good.replace("Issues: `ISSUES.md`\n", ""), good.replace(" sha ", " sha 0")):
            draft.write_text(bad)
            self.assertIn("link line dropped or changed", self.run_plan("verify", "--new", str(draft), cwd=self.proj, code=1))
            self.run_plan("replace", "--new", str(draft), "--expect", h, cwd=self.proj, code=1)
        draft.write_text(good)
        self.run_plan("replace", "--new", str(draft), "--expect", h, cwd=self.proj)


class Prune(Base):
    def make(self, name, title, nxt=False, age=0):
        d = self.plans / name
        d.mkdir(parents=True)
        (d / "PLAN.md").write_text(f"# {title}\n\n## Done\n- {name} done item\n\n## Current\n\n## Next\n"
                                   + ("- open item\n" if nxt else "") + "\n## Aborted\n\n## Key knowledge\n")
        (d / "extra.txt").write_text(name)
        t = time.time() - age * 86400
        os.utime(d / "PLAN.md", (t, t))

    def test_adopt_merge_archive_expire(self):
        self.make("2026-10-01-forge-hints", "forge hints file tuning for agents")
        self.make("c0ffee01", "tune forge hints file for agents", nxt=True)
        self.make("old-topic", "old stuff to forget", age=40)
        self.make("busy-topic", "busy things in progress", nxt=True, age=40)
        out = self.run_plan("prune")
        self.assertIn("merged", out)
        self.assertIn("archived idle old-topic", out)
        self.assertTrue((self.plans / "busy-topic" / "PLAN.md").exists())
        left = [d for d in (self.plans / "2026-10-01-forge-hints", self.plans / "c0ffee01") if d.exists()]
        self.assertEqual(len(left), 1)
        merged = (left[0] / "PLAN.md").read_text()
        self.assertIn("2026-10-01-forge-hints done item", merged)
        self.assertIn("c0ffee01 done item", merged)
        self.assertTrue((left[0] / "extra.txt").exists())
        self.assertTrue(list((self.plans / ".archive").glob("old-topic-*")))
        router = (self.plans / "PLAN.md").read_text()
        self.assertIn("archived: " + date.today().isoformat(), router)
        # expiry: age the archived folders
        for d in (self.plans / ".archive").iterdir():
            t = time.time() - 40 * 86400
            os.utime(d, (t, t))
        out = self.run_plan("prune")
        self.assertIn("expired", out)
        self.assertFalse(list((self.plans / ".archive").iterdir()))
        self.assertNotIn("old stuff", (self.plans / "PLAN.md").read_text())

    def test_open_issues_and_specs_block_archive_and_expiry(self):
        entry = "# ISSUES: x\nNext id: I-2\n" + ISSUE
        self.make("aaaa1111", "tune the kiln firing schedule", age=20)
        (self.plans / "aaaa1111" / "ISSUES.md").write_text(entry)
        self.make("bbbb2222", "catalogue the herbarium sheets", age=20)
        (self.plans / "bbbb2222" / "SPEC.md").write_text("rules\n")
        self.make("cccc3333", "repair the greenhouse sensors", age=20)
        (self.plans / "cccc3333" / "ISSUES.md").write_text("# ISSUES: x\nNext id: I-2\n")
        old = time.time() - 40 * 86400
        for name, file, text in (("kept-issue", "ISSUES.md", entry), ("kept-spec", "SPEC.md", "rules\n"),
                                 ("gone", "other.txt", "x")):
            d = self.plans / ".archive" / name
            d.mkdir(parents=True)
            (d / file).write_text(text)
            os.utime(d, (old, old))
        self.run_plan("prune")
        self.assertTrue((self.plans / "aaaa1111" / "ISSUES.md").exists())
        self.assertTrue((self.plans / "bbbb2222" / "SPEC.md").exists())
        self.assertFalse((self.plans / "cccc3333").exists(), "no open issue left: archived as before")
        left = {d.name for d in (self.plans / ".archive").iterdir()}
        self.assertTrue({"kept-issue", "kept-spec"} <= left)
        self.assertNotIn("gone", left)

    def test_merge_skips_two_with_records_and_carries_one_issues_link(self):
        title = "grade the compiler course lab reports"
        self.make("aaaa1111", title)
        self.make("bbbb2222", title)
        for name in ("aaaa1111", "bbbb2222"):
            (self.plans / name / "ISSUES.md").write_text(f"# ISSUES: {name}\nNext id: I-1\n")
            (self.plans / name / "extra.txt").unlink()
        self.assertIn("not merged", self.run_plan("prune"))
        self.assertTrue((self.plans / "aaaa1111").exists() and (self.plans / "bbbb2222").exists())
        (self.plans / "bbbb2222" / "ISSUES.md").unlink()
        (self.plans / "bbbb2222" / "PLAN.md").write_text(
            (self.plans / "bbbb2222" / "PLAN.md").read_text() + "- " + "padding " * 50 + "\n")
        self.assertIn("merged aaaa1111 into bbbb2222", self.run_plan("prune"))
        kept = self.plans / "bbbb2222"
        self.assertIn("ISSUES: aaaa1111", (kept / "ISSUES.md").read_text())
        self.assertIn("Issues: `ISSUES.md`", (kept / "PLAN.md").read_text().split("## Done")[0])

    def test_dry_run_changes_nothing(self):
        self.make("2026-10-01-privacy-paper", "paper on privacy of smart meters")
        self.make("a1b2c3d4", "paper on privacy of smart meters data")
        out = self.run_plan("prune", "--dry-run")
        self.assertIn("merged", out)
        self.assertTrue((self.plans / "2026-10-01-privacy-paper").exists())

    def test_prune_without_folder(self):
        self.assertIn("nothing to prune", self.run_plan("prune"))


class SupportFolderRules(Base):
    def test_agents_plan_file_is_refused(self):
        out = self.run_plan("add", "--plan", str(self.home / ".agents" / "PLAN.md"), "Done", "x", code=1)
        self.assertIn("never write ~/.agents/PLAN.md", out)

    def test_support_folder_counts_as_home(self):
        (self.home / ".agents").mkdir(exist_ok=True)
        out = self.run_plan("find", "tune", "the", "hints", cwd=self.home / ".agents")
        self.assertIn("verdict: new", out)

    def test_add_prints_router_and_replace_updates_it(self):
        plan = self.new_concept("tune the forge hints file")
        out = self.run_plan("add", "--plan", plan, "Done", "second step")
        self.assertIn("router:", out)
        out = self.run_plan("archive", "--plan", plan)
        digest = [ln.split()[-1] for ln in out.splitlines() if "hash" in ln or "sha" in ln][-1]
        new = self.home / "compact.md"
        new.write_text(Path(plan.replace("~", str(self.home), 1)).read_text())
        out = self.run_plan("replace", "--plan", plan, "--new", str(new), "--expect", digest)
        self.assertIn("replaced", out)
        self.assertIn("tune the forge hints file", (self.plans / "PLAN.md").read_text())

    def test_project_init_with_plan_links_router_only_when_asked(self):
        proj = self.home / "git" / "demo2"
        (proj / ".git").mkdir(parents=True)
        self.run_plan("init", "--plan", str(proj), "--desc", "second demo project")
        self.assertIn("second demo project", (self.plans / "PLAN.md").read_text())


if __name__ == "__main__":
    unittest.main()
