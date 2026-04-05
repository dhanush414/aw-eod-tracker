import argparse
import os
import subprocess
from datetime import date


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


default_config = {
    "repos": [os.path.expanduser("~/projects"), os.path.expanduser("~/work")],
    "scan_depth": 2,
    "claude_history_path": os.path.expanduser("~/.claude/history.jsonl"),
    "model": "gemini-2.5-flash",
    "git_user_email": get_git_user_email(),
}


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate an LLM-powered end-of-day activity summary from ActivityWatch data."
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        type=date.fromisoformat,
        default=None,
        help="date to generate summary for (YYYY-MM-DD, default: today)",
    )
    parser.add_argument(
        "--no-llm",
        dest="no_llm",
        action="store_true",
        help="dump raw collected data without calling LLM",
    )
    parser.add_argument(
        "--repos",
        dest="repos",
        nargs="*",
        default=None,
        help="directories to scan for git repos",
    )
    parser.add_argument(
        "--scan-depth",
        dest="scan_depth",
        type=int,
        default=default_config["scan_depth"],
        help="how deep to recurse when discovering git repos",
    )
    parser.add_argument(
        "--host",
        dest="host",
        default=None,
        help="ActivityWatch server host",
    )
    parser.add_argument(
        "--port",
        dest="port",
        default=None,
        help="ActivityWatch server port",
    )
    parser.add_argument(
        "--model",
        dest="model",
        default=default_config["model"],
        help="Gemini model to use for summary generation",
    )
    return parser.parse_args()
