from aw_core.log import setup_logging

from .config import parse_args
from .claude_watcher import ClaudeWatcher


def main() -> None:
    args = parse_args()
    setup_logging(
        "aw-watcher-claude",
        testing=args.testing,
        verbose=args.verbose,
        log_stderr=True,
        log_file=True,
    )
    watcher = ClaudeWatcher(args)
    watcher.run()


if __name__ == "__main__":
    main()
