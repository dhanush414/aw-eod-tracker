import argparse
import subprocess
import sys

from aw_core.config import load_config_toml

default_config = """
[aw-watcher-git]
poll_time = 60
repos = []
scan_depth = 2

[aw-watcher-git-testing]
poll_time = 5
repos = []
scan_depth = 2
""".strip()


def get_git_user_email() -> str:
    try:
        result = subprocess.run(
            ["git", "config", "user.email"],
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()
    except Exception:
        return ""


def load_config(testing: bool):
    section = "aw-watcher-git" + ("-testing" if testing else "")
    return load_config_toml("aw-watcher-git", default_config)[section]


def parse_args():
    testing = "--testing" in sys.argv
    config = load_config(testing)

    parser = argparse.ArgumentParser(
        description="A watcher that tracks git commits and sends them to ActivityWatch."
    )
    parser.add_argument("--host", dest="host")
    parser.add_argument("--port", dest="port")
    parser.add_argument(
        "--testing", dest="testing", action="store_true", help="run in testing mode"
    )
    parser.add_argument(
        "--verbose", dest="verbose", action="store_true", help="verbose logging"
    )
    parser.add_argument(
        "--poll-time",
        dest="poll_time",
        type=float,
        default=config["poll_time"],
    )
    parser.add_argument(
        "--repos",
        dest="repos",
        nargs="*",
        default=config.get("repos", []),
        help="directories to scan for git repos",
    )
    parser.add_argument(
        "--scan-depth",
        dest="scan_depth",
        type=int,
        default=config.get("scan_depth", 2),
    )
    parser.add_argument(
        "--git-email",
        dest="git_email",
        default=get_git_user_email(),
        help="git user email to filter commits (default: from git config)",
    )
    return parser.parse_args()
