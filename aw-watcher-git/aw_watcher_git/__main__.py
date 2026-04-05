from aw_core.log import setup_logging

from .config import parse_args
from .git_watcher import GitWatcher


def main() -> None:
    args = parse_args()
    setup_logging(
        "aw-watcher-git",
        testing=args.testing,
        verbose=args.verbose,
        log_stderr=True,
        log_file=True,
    )
    watcher = GitWatcher(args)
    watcher.run()


if __name__ == "__main__":
    main()
