#!/usr/bin/env python3
"""Tell CI whether a pull request only changes documentation.

Writes `docs_only=true|false` to $GITHUB_OUTPUT; ci.yml and scan.yml skip their
heavy steps on `true`. The jobs themselves always run: the ruleset requires
their checks by name, and a skipped matrix job never reports `tests (3.11)`.

`true` needs proof. Any other event (push, release, schedule, manual), an
unreadable diff or an empty one gives `false`: everything runs.
"""

import os
import subprocess
import sys


def is_doc(path):
    """docs/ and Markdown, except under the folders the tests or the image read."""
    if path.startswith("docs/"):
        return True
    return path.endswith(".md") and not path.startswith(("seedbox/", "tests/"))


def changed_files(repo="."):
    """Paths the pull request changes; both names of a renamed file.

    actions/checkout leaves HEAD on GitHub's test merge of the PR into its base:
    the diff with the first parent is what merging brings in. fetch-depth: 2.
    """

    def git(*args):
        return subprocess.run(["git", "-C", repo, *args], check=True, stdout=subprocess.PIPE).stdout

    if len(git("rev-list", "--parents", "-n", "1", "HEAD").split()) != 3:
        raise ValueError("HEAD is not a merge of two commits")
    out = git("diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD")
    return [os.fsdecode(p) for p in out.split(b"\0") if p]


def docs_only(event, repo="."):
    if event != "pull_request":
        print(f"event {event!r}: everything runs")
        return False
    try:
        files = changed_files(repo)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"unreadable diff ({exc}): everything runs")
        return False
    others = [p for p in files if not is_doc(p)]
    # ascii(): a file name cannot forge a workflow command in the log.
    print(f"{len(files)} changed, not documentation: {ascii(others[:20])}")
    return bool(files) and not others


def main():
    result = "true" if docs_only(os.environ.get("GITHUB_EVENT_NAME", "")) else "false"
    print(f"docs_only={result}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
        handle.write(f"docs_only={result}\n")


if __name__ == "__main__":
    sys.exit(main())
