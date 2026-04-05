import json
import logging
import os
import socket
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class DayData:
    target_date: date
    active_duration: timedelta = field(default_factory=timedelta)
    apps: List[Dict[str, Any]] = field(default_factory=list)
    window_titles: List[Dict[str, Any]] = field(default_factory=list)
    git_commits: List[Dict[str, Any]] = field(default_factory=list)
    claude_prompts: List[Dict[str, Any]] = field(default_factory=list)
    browser_domains: List[Dict[str, Any]] = field(default_factory=list)
    browser_urls: List[Dict[str, Any]] = field(default_factory=list)


def _day_bounds(target_date: date):
    """Return (start, end) as timezone-aware UTC datetimes for the given local date."""
    day_start = datetime.combine(target_date, time()).astimezone(timezone.utc)
    day_end = day_start + timedelta(days=1)
    return day_start, day_end


def collect_aw_data(
    aw_client, target_date: date, hostname: str
) -> Dict[str, Any]:
    """Query ActivityWatch for window, AFK, and browser data."""
    day_start, day_end = _day_bounds(target_date)
    result: Dict[str, Any] = {
        "active_duration": timedelta(),
        "apps": [],
        "window_titles": [],
        "browser_domains": [],
    }

    buckets = {}
    try:
        buckets = aw_client.get_buckets()
    except Exception as e:
        logger.warning(f"Could not connect to ActivityWatch server: {e}")
        return result

    # Find relevant bucket IDs
    bid_window = None
    bid_afk = None
    bid_browsers = []
    for bid in buckets:
        if bid.startswith("aw-watcher-window") and hostname in bid:
            bid_window = bid
        elif bid.startswith("aw-watcher-afk") and hostname in bid:
            bid_afk = bid
        elif bid.startswith("aw-watcher-web") and hostname in bid:
            bid_browsers.append(bid)

    # Get AFK data for active duration
    if bid_afk:
        try:
            afk_events = aw_client.get_events(
                bid_afk, start=day_start, end=day_end, limit=-1
            )
            not_afk = [e for e in afk_events if e.data.get("status") == "not-afk"]
            result["active_duration"] = sum(
                (e.duration for e in not_afk), timedelta()
            )
        except Exception as e:
            logger.warning(f"Could not get AFK data: {e}")

    # Get window/app data
    if bid_window:
        try:
            window_events = aw_client.get_events(
                bid_window, start=day_start, end=day_end, limit=-1
            )

            # Aggregate by app
            app_durations: Dict[str, float] = {}
            title_durations: Dict[str, Dict[str, float]] = {}

            for evt in window_events:
                app = evt.data.get("app", "unknown")
                title = evt.data.get("title", "")
                dur = evt.duration.total_seconds()

                app_durations[app] = app_durations.get(app, 0) + dur

                key = f"{app}||{title}"
                if key not in title_durations:
                    title_durations[key] = {"app": app, "title": title, "duration": 0}
                title_durations[key]["duration"] += dur

            # Sort by duration descending
            result["apps"] = sorted(
                [{"app": k, "duration_seconds": v} for k, v in app_durations.items()],
                key=lambda x: x["duration_seconds"],
                reverse=True,
            )[:20]

            result["window_titles"] = sorted(
                [
                    {
                        "app": v["app"],
                        "title": v["title"],
                        "duration_seconds": v["duration"],
                    }
                    for v in title_durations.values()
                ],
                key=lambda x: x["duration_seconds"],
                reverse=True,
            )[:50]

        except Exception as e:
            logger.warning(f"Could not query window data: {e}")

    # Get browser data
    for bid_browser in bid_browsers:
        try:
            browser_events = aw_client.get_events(
                bid_browser, start=day_start, end=day_end, limit=-1
            )

            domain_durations: Dict[str, float] = {}
            for evt in browser_events:
                url = evt.data.get("url", "")
                title = evt.data.get("title", "")
                dur = evt.duration.total_seconds()

                # Extract domain from URL
                try:
                    from urllib.parse import urlparse
                    domain = urlparse(url).netloc or url
                except Exception:
                    domain = url

                domain_durations[domain] = domain_durations.get(domain, 0) + dur

            result["browser_domains"] = sorted(
                [
                    {"domain": k, "duration_seconds": v}
                    for k, v in domain_durations.items()
                ],
                key=lambda x: x["duration_seconds"],
                reverse=True,
            )[:20]

            # Also collect top URLs with titles for richer context
            url_durations: Dict[str, Dict[str, Any]] = {}
            for evt in browser_events:
                url = evt.data.get("url", "")
                title = evt.data.get("title", "")
                dur = evt.duration.total_seconds()
                if url not in url_durations:
                    url_durations[url] = {"url": url, "title": title, "duration": 0}
                url_durations[url]["duration"] += dur

            result["browser_urls"] = sorted(
                [
                    {
                        "url": v["url"],
                        "title": v["title"],
                        "duration_seconds": v["duration"],
                    }
                    for v in url_durations.values()
                ],
                key=lambda x: x["duration_seconds"],
                reverse=True,
            )[:30]

        except Exception as e:
            logger.warning(f"Could not query browser data: {e}")

    return result


def discover_repos(repo_dirs: List[str], scan_depth: int) -> List[str]:
    """Walk directories to find git repos."""
    repos = []
    for repo_dir in repo_dirs:
        repo_dir = os.path.expanduser(repo_dir)
        if not os.path.isdir(repo_dir):
            continue

        # Check if the directory itself is a repo
        if os.path.isdir(os.path.join(repo_dir, ".git")):
            repos.append(repo_dir)
            continue

        for root, dirs, _ in os.walk(repo_dir):
            depth = root[len(repo_dir) :].count(os.sep)
            if depth >= scan_depth:
                dirs.clear()
                continue
            if ".git" in dirs:
                repos.append(root)
                dirs.remove(".git")
    return repos


def collect_git_commits(
    repo_dirs: List[str],
    scan_depth: int,
    target_date: date,
    user_email: str,
) -> List[Dict[str, Any]]:
    """Collect git commits from discovered repos for the target date."""
    repos = discover_repos(repo_dirs, scan_depth)
    commits = []
    after = target_date.isoformat()
    before = (target_date + timedelta(days=1)).isoformat()

    for repo_path in repos:
        repo_name = os.path.basename(repo_path)
        try:
            author_flag = [f"--author={user_email}"] if user_email else []
            result = subprocess.run(
                [
                    "git",
                    "log",
                    *author_flag,
                    f"--after={after}",
                    f"--before={before}",
                    "--format=%H|%aI|%s|%D",
                    "--name-only",
                    "--all",
                ],
                capture_output=True,
                text=True,
                cwd=repo_path,
                timeout=10,
            )
            if result.returncode != 0:
                continue

            current_commit = None
            for line in result.stdout.strip().split("\n"):
                if not line:
                    if current_commit:
                        commits.append(current_commit)
                        current_commit = None
                    continue

                if "|" in line and len(line.split("|")) >= 3:
                    # This is a commit line
                    if current_commit:
                        commits.append(current_commit)
                    parts = line.split("|", 3)
                    branch_info = parts[3] if len(parts) > 3 else ""
                    # Extract branch name from ref info like "HEAD -> main, origin/main"
                    branch = ""
                    if branch_info:
                        for ref in branch_info.split(","):
                            ref = ref.strip()
                            if "->" in ref:
                                branch = ref.split("->")[1].strip()
                                break
                            elif not ref.startswith("origin/") and not ref.startswith("tag:"):
                                branch = ref
                                break
                            elif ref.startswith("origin/"):
                                branch = ref.replace("origin/", "")

                    current_commit = {
                        "repo": repo_name,
                        "repo_path": repo_path,
                        "hash": parts[0][:8],
                        "timestamp": parts[1],
                        "message": parts[2],
                        "branch": branch,
                        "files": [],
                    }
                elif current_commit:
                    current_commit["files"].append(line)

            if current_commit:
                commits.append(current_commit)

        except Exception as e:
            logger.warning(f"Could not get git log for {repo_path}: {e}")

    return commits


def collect_claude_prompts(
    history_path: str, target_date: date
) -> List[Dict[str, Any]]:
    """Parse Claude Code history.jsonl for the target date."""
    history_path = os.path.expanduser(history_path)
    prompts = []

    if not os.path.exists(history_path):
        logger.info(f"Claude history not found at {history_path}")
        return prompts

    day_start = datetime.combine(target_date, time()).astimezone(timezone.utc)
    day_end = day_start + timedelta(days=1)
    start_ms = int(day_start.timestamp() * 1000)
    end_ms = int(day_end.timestamp() * 1000)

    try:
        with open(history_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                ts = entry.get("timestamp", 0)
                if start_ms <= ts < end_ms:
                    project_path = entry.get("project", "")
                    prompts.append(
                        {
                            "prompt": entry.get("display", ""),
                            "project": os.path.basename(project_path) if project_path else "unknown",
                            "project_path": project_path,
                            "session_id": entry.get("sessionId", ""),
                            "timestamp": datetime.fromtimestamp(
                                ts / 1000, tz=timezone.utc
                            ).isoformat(),
                        }
                    )
    except Exception as e:
        logger.warning(f"Could not read Claude history: {e}")

    return prompts


def collect_all(
    target_date: date,
    aw_host: Optional[str] = None,
    aw_port: Optional[str] = None,
    repo_dirs: Optional[List[str]] = None,
    scan_depth: int = 2,
    user_email: str = "",
    claude_history_path: str = "~/.claude/history.jsonl",
) -> DayData:
    """Collect all activity data for the target date."""
    from .config import default_config

    if repo_dirs is None:
        repo_dirs = default_config["repos"]

    hostname = socket.gethostname()
    day_data = DayData(target_date=target_date)

    # Collect from ActivityWatch
    try:
        import aw_client as awc

        client = awc.ActivityWatchClient(
            "aw-eod-summary", host=aw_host, port=aw_port
        )
        aw_data = collect_aw_data(client, target_date, hostname)
        day_data.active_duration = aw_data["active_duration"]
        day_data.apps = aw_data["apps"]
        day_data.window_titles = aw_data["window_titles"]
        day_data.browser_domains = aw_data["browser_domains"]
        day_data.browser_urls = aw_data.get("browser_urls", [])
    except Exception as e:
        logger.warning(f"Could not collect ActivityWatch data: {e}")

    # Collect git commits
    day_data.git_commits = collect_git_commits(
        repo_dirs, scan_depth, target_date, user_email
    )

    # Collect Claude Code prompts
    day_data.claude_prompts = collect_claude_prompts(
        claude_history_path, target_date
    )

    return day_data
