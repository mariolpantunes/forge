"""Tests for skill-authoring/scripts/skill.py (find, put, rm, check, merge) in a temp skills root.

Run: python3 -m unittest install/tests/skill_authoring_test.py
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-authoring/scripts/skill.py"
NEW = SCRIPT.with_name("new_skill.py")
DESC = "Convert audio files. Use when audio must be converted."
MD = '---\nname: {n}\ndescription: "{d}"\n---\n\n# {n}\n\n1. Run `uv run ~/.agents/skills/{n}/scripts/x.py`.\n'


def sk(root, name, desc, files=None):
    d = root / name
    (d / "scripts").mkdir(parents=True)
    (d / "SKILL.md").write_text(MD.format(n=name, d=desc))
    for rel, text in (files or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text)
    return d


class SkillPy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "skills"
        self.root.mkdir()
        sk(self.root, "pdf-notes", "Extract notes from PDF files. Use when a PDF must be summarised.", {"scripts/x.py": "print(1)\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def sp(self, *args, stdin=None):
        r = subprocess.run([str(SCRIPT), "--root", str(self.root), *args], input=stdin, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_find_extend_and_new(self):
        rc, out = self.sp("find", "extract notes from a PDF file")
        self.assertIn("verdict: extend pdf-notes", out)
        rc, out = self.sp("find", "train a neural network on images")
        self.assertIn("verdict: new", out)

    def test_put_writes_and_updates_sha(self):
        rc, out = self.sp("show", "pdf-notes")
        sha = out.split("tree-sha: ")[1].split()[0]
        rc, out = self.sp("put", "pdf-notes", "references/a.md", "--base", sha, stdin="detail\n")
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.root / "pdf-notes/references/a.md").read_text(), "detail\n")

    def test_put_refuses_stale_base(self):
        rc, out = self.sp("put", "pdf-notes", "references/a.md", "--base", "deadbeef", stdin="x\n")
        self.assertEqual(rc, 3)
        self.assertFalse((self.root / "pdf-notes/references/a.md").exists())

    def test_put_refuses_personal_content_and_restores(self):
        rc, out = self.sp("put", "pdf-notes", "references/a.md", stdin="see /home/someone/data and a@b.org\n")
        self.assertEqual(rc, 2, out)
        self.assertIn("not generic", out)
        self.assertFalse((self.root / "pdf-notes/references/a.md").exists())

    def test_put_refuses_path_escape(self):
        rc, out = self.sp("put", "pdf-notes", "../other/SKILL.md", stdin="x\n")
        self.assertNotEqual(rc, 0)

    def test_parallel_puts_are_not_corrupted(self):
        procs = [subprocess.Popen([str(SCRIPT), "--root", str(self.root), "put", "pdf-notes", f"references/r{i}.md"],
                                  stdin=subprocess.PIPE, text=True, stdout=subprocess.DEVNULL) for i in range(6)]
        for i, p in enumerate(procs):
            p.communicate(f"content {i}\n")
        for i in range(6):
            self.assertEqual((self.root / f"pdf-notes/references/r{i}.md").read_text(), f"content {i}\n")

    def mode_ok(self, rel):
        return bool((self.root / "pdf-notes" / rel).stat().st_mode & 0o111)

    def test_put_new_script_is_executable(self):
        rc, out = self.sp("put", "pdf-notes", "scripts/z.sh", stdin="#!/usr/bin/env bash\nset -euo pipefail\n")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.mode_ok("scripts/z.sh"))

    def test_put_takes_exec_bit_from_source_only_when_set(self):
        src = Path(self.tmp.name) / "tool"
        src.write_text("data\n")
        self.sp("put", "pdf-notes", "templates/plain", "--from", str(src))
        self.assertFalse(self.mode_ok("templates/plain"))
        src.chmod(0o755)
        self.sp("put", "pdf-notes", "templates/tool", "--from", str(src))
        self.assertTrue(self.mode_ok("templates/tool"))

    def test_merge_keeps_copied_scripts_executable(self):
        d = sk(self.root, "pdf-summary", "Summarise PDF files. Use when a PDF needs a summary.", {"scripts/y.py": "print(2)\n"})
        (d / "scripts/y.py").chmod(0o755)
        self.sp("merge", "pdf-notes", "pdf-summary", "--apply")
        self.assertTrue(self.mode_ok("scripts/y.py"))

    def sha(self):
        return self.sp("show", "pdf-notes")[1].split("tree-sha: ")[1].split()[0]

    def test_rm_deletes_file_and_empty_folder(self):
        self.sp("put", "pdf-notes", "templates/old.txt", stdin="old\n")
        rc, out = self.sp("rm", "pdf-notes", "templates/old.txt", "--base", self.sha())
        self.assertEqual(rc, 0, out)
        self.assertFalse((self.root / "pdf-notes/templates").exists())
        self.assertIn(f"tree-sha: {self.sha()}", out)

    def test_rm_refuses_stale_base(self):
        self.sp("put", "pdf-notes", "references/a.md", stdin="detail\n")
        rc, out = self.sp("rm", "pdf-notes", "references/a.md", "--base", "deadbeef")
        self.assertEqual(rc, 3, out)
        self.assertTrue((self.root / "pdf-notes/references/a.md").exists())

    def test_rm_refuses_file_named_by_skill_md_and_keeps_mode(self):
        (self.root / "pdf-notes/scripts/x.py").chmod(0o755)
        rc, out = self.sp("rm", "pdf-notes", "scripts/x.py")
        self.assertEqual(rc, 2, out)
        self.assertTrue(self.mode_ok("scripts/x.py"))

    def test_rm_refuses_file_named_by_a_reference_or_another_skill(self):
        self.sp("put", "pdf-notes", "references/a.md", stdin="detail\n")
        self.sp("put", "pdf-notes", "references/b.md", stdin="Read `references/a.md`.\n")
        rc, out = self.sp("rm", "pdf-notes", "references/a.md")
        self.assertEqual(rc, 2, out)
        self.assertIn("references/b.md", out)
        sk(self.root, "audio", DESC, {"references/n.md": "see ~/.agents/skills/pdf-notes/references/b.md\n"})
        rc, out = self.sp("rm", "pdf-notes", "references/b.md")
        self.assertEqual(rc, 2, out)
        self.assertIn("audio/references/n.md", out)

    def test_rm_ignores_same_path_in_another_skill(self):
        self.sp("put", "pdf-notes", "references/a.md", stdin="detail\n")
        self.sp("put", "pdf-notes", "references/b.md", stdin="see ~/.agents/skills/other/references/a.md\n")
        rc, out = self.sp("rm", "pdf-notes", "references/a.md")
        self.assertEqual(rc, 0, out)

    def test_rm_refuses_skill_md_missing_file_folder_and_escape(self):
        for rel in ("SKILL.md", "references/none.md", "scripts", "../pdf-notes", "/etc/hosts"):
            rc, _ = self.sp("rm", "pdf-notes", rel)
            self.assertNotEqual(rc, 0, rel)
        self.assertTrue((self.root / "pdf-notes/SKILL.md").exists())
        self.assertTrue((self.root / "pdf-notes/scripts/x.py").exists())

    def test_check_warns_about_empty_files(self):
        (self.root / "pdf-notes/scripts/x.py").chmod(0o755)
        (self.root / "pdf-notes/references").mkdir()
        (self.root / "pdf-notes/references/e.md").write_text("")
        _, out = self.sp("check", "pdf-notes")
        self.assertIn("warn: references/e.md: empty file", out)

    def test_parallel_new_skill_same_name_has_one_winner(self):
        cmd = [str(NEW), "audio-tools", DESC, "--script", "a.py", "--root", str(self.root)]
        procs = [subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(8)]
        codes = [p.wait() for p in procs]
        self.assertEqual(codes.count(0), 1, codes)
        self.assertTrue((self.root / "audio-tools/SKILL.md").exists())
        self.assertTrue((self.root / "audio-tools/scripts/a.py").exists())
        self.assertEqual(list(self.root.glob(".new-*")), [])

    def test_parallel_new_skill_different_names_all_created(self):
        procs = [subprocess.Popen([str(NEW), f"tool-{n}", DESC, "--root", str(self.root)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for n in "abcdef"]
        self.assertEqual([p.wait() for p in procs], [0] * 6)
        for n in "abcdef":
            self.assertTrue((self.root / f"tool-{n}/SKILL.md").exists())

    def test_parallel_puts_same_base_only_one_wins(self):
        _, out = self.sp("show", "pdf-notes")
        sha = out.split("tree-sha: ")[1].split()[0]
        procs = [subprocess.Popen([str(SCRIPT), "--root", str(self.root), "put", "pdf-notes", "references/same.md", "--base", sha],
                                  stdin=subprocess.PIPE, text=True, stdout=subprocess.DEVNULL) for _ in range(6)]
        codes = []
        for i, p in enumerate(procs):
            p.communicate(f"writer {i}\n")
            codes.append(p.returncode)
        self.assertEqual(sorted(codes), [0, 3, 3, 3, 3, 3])
        self.assertRegex((self.root / "pdf-notes/references/same.md").read_text(), r"^writer \d\n$")

    def test_put_during_merge_keeps_a_valid_skill(self):
        sk(self.root, "pdf-summary", "Summarise PDF files. Use when a PDF needs a summary.", {"scripts/y.py": "print(2)\n"})
        m = subprocess.Popen([str(SCRIPT), "--root", str(self.root), "merge", "pdf-notes", "pdf-summary", "--apply"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ps = [subprocess.Popen([str(SCRIPT), "--root", str(self.root), "put", "pdf-notes", f"references/p{i}.md"],
                               stdin=subprocess.PIPE, text=True, stdout=subprocess.DEVNULL) for i in range(4)]
        for i, p in enumerate(ps):
            p.communicate(f"p{i}\n")
        m.wait()
        keep = self.root / "pdf-notes"
        self.assertFalse((self.root / "pdf-summary").exists())
        self.assertTrue((keep / "SKILL.md").exists() and (keep / "scripts/y.py").exists())
        for i in range(4):
            self.assertEqual((keep / f"references/p{i}.md").read_text(), f"p{i}\n")
        self.assertEqual(list(keep.rglob(".*.tmp")), [])

    def test_merge_dry_run_then_apply(self):
        sk(self.root, "pdf-summary", "Summarise PDF files. Use when a PDF needs a summary.",
           {"scripts/y.py": "print(2)\n", "scripts/x.py": "print('other')\n", "references/r.md": "see ~/.agents/skills/pdf-summary/scripts/y.py\n"})
        rc, out = self.sp("merge", "pdf-notes", "pdf-summary")
        self.assertIn("dry run", out)
        self.assertTrue((self.root / "pdf-summary").exists())
        rc, out = self.sp("merge", "pdf-notes", "pdf-summary", "--apply")
        self.assertFalse((self.root / "pdf-summary").exists(), out)
        keep = self.root / "pdf-notes"
        self.assertTrue((keep / "scripts/y.py").exists())
        self.assertTrue((keep / "references/merged-from-pdf-summary/scripts/x.py").exists())
        self.assertIn("skills/pdf-notes/scripts/y.py", (keep / "references/r.md").read_text())
        self.assertTrue((keep / "references/pdf-summary.md").exists())
        self.assertEqual(len(list((Path(self.tmp.name) / "skill-archive").iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
