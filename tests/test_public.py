"""Integration tests with isolated local repositories and synthetic values."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CHECK = Path(__file__).resolve().parents[1] / "scripts/check_public.py"
PRIVATE = "private-" + "person@" + "mail.invalid"
TOKEN = "ghp_" + "Z" * 36


class PublicCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                        GIT_AUTHOR_EMAIL="test@example.org",
                        GIT_COMMITTER_EMAIL="123+public@users.noreply.github.com")
        self.git("init", "-q")
        self.file = self.root / "sample"
        self.file.write_text("public")
        self.commit("baseline")
        self.git("branch", "base")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True,
                       stdout=subprocess.DEVNULL)

    def commit(self, message):
        self.git("add", ".")
        self.git("commit", "-qm", message)

    def scan(self, *args, blocked=None):
        p = subprocess.run([sys.executable, CHECK, *args], cwd=self.root, env=self.env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for value in (PRIVATE, TOKEN, "hiddenvalue", str(self.root)):
            self.assertNotIn(value, p.stdout)
        self.assertEqual(p.returncode, 1 if blocked else 0, p.stdout)
        if blocked:
            self.assertIn(blocked, p.stdout)
        return p.stdout

    def test_portable(self):
        self.file.write_text("~/.local/bin $HOME/.config /Users/… 127.0.0.1 localhost "
                             "Jlosev/agent-skills https://github.com/public git@github.com:org/repo 10.1.2 "
                             "name@example.com name@example.net Bearer lm-studio")
        skill = self.root / "skills/demo/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("demo")
        (self.root / ".gitignore").write_text("ignored\n")
        (self.root / "ignored").write_text(TOKEN)
        self.commit("portable")
        self.scan("--base", "base")

    def test_working_content(self):
        for content in ["/Users/" + "hiddenvalue", "/home/" + "hiddenvalue",
                        "C:\\Users\\" + "hiddenvalue", PRIVATE, TOKEN,
                        "10." + "0.1.2", "172." + "31.1.2", "192." + "168.0.1",
                        "secret=" + "hiddenvalue", 'api_key": "' + 'hiddenvalue"',
                        "-----BEGIN " + "OPENSSH PRIVATE KEY-----"]:
            with self.subTest(content=content):
                self.file.write_text(content)
                self.scan(blocked="worktree")

    def test_untracked(self):
        for name, data in [("extra", TOKEN.encode()), ("binary", b"text\x00"),
                           ("nonutf8", b"\xff"), (".env.local", b""),
                           ("skills/demo/sub/SKILL.md", b""), (PRIVATE, b"")]:
            with self.subTest(name=name):
                f = self.root / name
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(data)
                self.scan(blocked="worktree")
                f.unlink()

    def test_index_only(self):
        self.file.write_text(TOKEN)
        self.git("add", "sample")
        self.file.write_text("safe")
        self.scan(blocked="index")

    def test_symlink(self):
        link = self.root / "link"
        link.symlink_to("hiddenvalue")
        self.scan(blocked="worktree")
        self.git("add", "link")
        link.unlink()
        self.scan(blocked="index")

    def test_symlink_parent(self):
        folder = self.root / "folder"
        folder.mkdir()
        (folder / "child").write_text("safe")
        self.git("add", "folder")
        with tempfile.TemporaryDirectory() as external:
            (Path(external) / "child").write_text(TOKEN)
            (folder / "child").unlink()
            folder.rmdir()
            folder.symlink_to(external, target_is_directory=True)
            out = self.scan(blocked="symlink")
            self.assertNotIn("secret", out)

    def test_intermediate_commit(self):
        self.file.write_text(TOKEN)
        self.commit("first")
        self.file.unlink()
        self.commit("second")
        self.scan()
        self.scan("--base", "base", blocked="secret")

    def test_commit_metadata(self):
        self.file.write_text("changed")
        self.env["GIT_AUTHOR_EMAIL"] = PRIVATE
        self.commit("subject " + TOKEN)
        self.scan("--base", "base", blocked="email")
        self.scan("--base", "base", blocked="secret")

    def test_committer_email(self):
        self.file.write_text("changed")
        self.env["GIT_COMMITTER_EMAIL"] = PRIVATE
        self.commit("email test")
        self.scan("--base", "base", blocked="email")

    def test_unknown_base(self):
        self.scan("--base", "hiddenvalue", blocked="failed")
