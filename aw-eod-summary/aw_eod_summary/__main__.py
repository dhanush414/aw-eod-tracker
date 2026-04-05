import logging
import sys
from datetime import date

from .collector import collect_all
from .config import default_config, parse_args
from .prompt import format_raw_dump

logger = logging.getLogger(__name__)


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    target_date = args.target_date or date.today()
    repo_dirs = args.repos or default_config["repos"]

    logger.info(f"Collecting activity data for {target_date}")

    day_data = collect_all(
        target_date=target_date,
        aw_host=args.host,
        aw_port=args.port,
        repo_dirs=repo_dirs,
        scan_depth=args.scan_depth,
        user_email=default_config["git_user_email"],
        claude_history_path=default_config["claude_history_path"],
    )

    if args.no_llm:
        print(format_raw_dump(day_data))
        return

    try:
        from .summary import generate_summary

        summary = generate_summary(day_data, model=args.model)
        print(summary)
    except Exception as e:
        logger.error(f"LLM summary generation failed: {e}")
        logger.info("Falling back to raw data dump")
        print(format_raw_dump(day_data))
        sys.exit(1)


if __name__ == "__main__":
    main()
