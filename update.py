"""The "Update Joe" button: gets the newest version from GitHub.

From the branch "stable", which GitHub moves to a version of "main" only after its tests passed on Windows, macOS and
Linux. See the end of .github/workflows/test.yml.
"""
import os
import subprocess

from history import run

HERE = os.path.dirname(os.path.abspath(__file__))


def news(folder=HERE):
    """How many changes are waiting. 0 as well if this copy can't be updated, such as while you work on it."""
    if not os.path.isdir(os.path.join(folder, ".git")) or run("git", "branch", "--show-current", folder=folder) != "main":
        return 0
    run("git", "fetch", "-q", "origin", "stable", folder=folder)
    return int(run("git", "rev-list", "--count", "HEAD..origin/stable", folder=folder))


def update(folder=HERE):
    """"new" if Joe has to start again, or what to tell you."""
    try:
        if not news(folder):
            return "I'm already the newest me."
        run("git", "merge", "-q", "--ff-only", "origin/stable", folder=folder)
        return "new"
    except subprocess.CalledProcessError:
        return "I couldn't update: the files in my folder were changed, or GitHub didn't answer."
    except (OSError, ValueError, subprocess.SubprocessError):
        return "I couldn't reach GitHub. Try again later."
