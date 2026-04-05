import argparse
import sys

from aw_core.config import load_config_toml

default_config = """
[aw-watcher-claude]
poll_time = 30
history_path = "~/.claude/history.jsonl"

[aw-watcher-claude-testing]
poll_time = 5
history_path = "~/.claude/history.jsonl"
""".strip()


def load_config(testing: bool):
    section = "aw-watcher-claude" + ("-testing" if testing else "")
    return load_config_toml("aw-watcher-claude", default_config)[section]


def parse_args():
    testing = "--testing" in sys.argv
    config = load_config(testing)

    parser = argparse.ArgumentParser(
        description="A watcher that tracks Claude Code prompts and sends them to ActivityWatch."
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
        "--history-path",
        dest="history_path",
        default=config.get("history_path", "~/.claude/history.jsonl"),
        help="path to Claude Code history.jsonl",
    )
    return parser.parse_args()
