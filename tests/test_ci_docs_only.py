"""Path rule of .github/scripts/docs_only.py (CI: documentation-only pull requests)."""

import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", ".github", "scripts", "docs_only.py")
if not os.path.isfile(SCRIPT):
    # The image ships the tests but not .github/.
    raise unittest.SkipTest(".github/ not present")
SPEC = importlib.util.spec_from_file_location("docs_only", SCRIPT)
ci = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ci)


class IsDoc(unittest.TestCase):
    def test_documentation(self):
        for path in (
            "README.md",
            "CHANGELOG.md",
            "toolbox/video/README.md",
            "docs/faq.md",
            "docs/assets/dashboard.png",
            "docs/assets/src/gen.py",
            "docs/diagrams/gen.py",
            "docs/é à.md",
        ):
            self.assertTrue(ci.is_doc(path), path)

    def test_read_by_the_tests_the_image_or_the_ci(self):
        for path in (
            "LICENSE",
            "Dockerfile",
            "pyproject.toml",
            "seedbox/cli.py",
            "seedbox/web/logo.svg",
            "seedbox/web/help.md",
            "tests/fixture.md",
            "toolbox/upload/inject.py",
            ".github/workflows/ci.yml",
            "seedbox/docs/x.py",
            "docs.py",
            "README.md.py",
        ):
            self.assertFalse(ci.is_doc(path), path)


class PullRequest(unittest.TestCase):
    """Real git merges, laid out as actions/checkout leaves them."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        # A git hook exports GIT_DIR and GIT_INDEX_FILE: never touch the real repository.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        for who in ("AUTHOR", "COMMITTER"):
            env |= {f"GIT_{who}_NAME": "t", f"GIT_{who}_EMAIL": "t@example.com"}
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.git("init", "-q", "-b", "main")
        for path in ("README.md", "docs/faq.md", "seedbox/cli.py", "seedbox/old.py"):
            self.write(path, path * 20)
        self.commit()
        self.git("checkout", "-q", "-b", "pr")

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, stdout=subprocess.DEVNULL)

    def write(self, path, text="new"):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")

    def decide(self, event="pull_request"):
        with contextlib.redirect_stdout(io.StringIO()):
            return ci.docs_only(event, self.repo)

    def merged(self):
        """Commit the PR, let main move on with code, then merge."""
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("seedbox/main_only.py")
        self.commit()
        self.git("merge", "-q", "--no-ff", "-m", "merge", "pr")
        return self.decide()

    def test_docs_only_even_when_main_moved(self):
        self.write("README.md")
        self.write("docs/diagrams/gen.py")
        self.assertTrue(self.merged())

    def test_docs_and_code(self):
        self.write("README.md")
        self.write("seedbox/cli.py")
        self.assertFalse(self.merged())

    def test_deleted_doc(self):
        os.remove(os.path.join(self.repo, "docs/faq.md"))
        self.assertTrue(self.merged())

    def test_deleted_code(self):
        os.remove(os.path.join(self.repo, "seedbox/old.py"))
        self.assertFalse(self.merged())

    def test_code_renamed_into_docs(self):
        self.git("mv", "seedbox/old.py", "docs/old.py")
        self.assertFalse(self.merged())

    def test_non_ascii_and_newline_names(self):
        self.write("docs/schéma d'été.md")
        self.write("docs/a\nseedbox.md")
        self.assertTrue(self.merged())

    def test_non_ascii_code(self):
        self.write("seedbox/été.py")
        self.assertFalse(self.merged())

    def test_empty_diff(self):
        self.assertFalse(self.merged())

    def test_not_a_merge(self):
        self.write("README.md")
        self.commit()
        self.assertFalse(self.decide())

    def test_unreadable_diff(self):
        self.write("README.md")
        self.assertTrue(self.merged())
        with mock.patch.object(ci.subprocess, "run", side_effect=subprocess.CalledProcessError(128, "git")):
            self.assertFalse(self.decide())

    def test_other_events_run_everything(self):
        self.write("README.md")
        self.assertTrue(self.merged())
        for event in ("push", "schedule", "workflow_dispatch", "workflow_call", ""):
            self.assertFalse(self.decide(event), event)


if __name__ == "__main__":
    unittest.main()
