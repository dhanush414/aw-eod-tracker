import logging
import os
import subprocess
from datetime import datetime, timedelta, timezone
from time import sleep
from typing import Dict, List, Set

from aw_client import ActivityWatchClient
from aw_core.models import Event

logger = logging.getLogger(__name__)


def discover_repos(repo_dirs: List[str], scan_depth: int) -> List[str]:
    """Walk directories to find git repos."""
    repos = []
    for repo_dir in repo_dirs:
        repo_dir = os.path.expanduser(repo_dir)
        if not os.path.isdir(repo_dir):
            continue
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


def get_new_commits(
    repo_path: str,
    user_email: str,
    since: datetime,
    seen_hashes: Set[str],
) -> List[Dict]:
    """Get new commits from a repo since a given time."""
    repo_name = os.path.basename(repo_path)
    commits = []

    try:
        author_flag = [f"--author={user_email}"] if user_email else []
        since_str = since.strftime("%Y-%m-%dT%H:%M:%S")
        result = subprocess.run(
            [
                "git",
                "log",
                *author_flag,
                f"--since={since_str}",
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
            return []

        current_commit = None
        for line in result.stdout.strip().split("\n"):
            if not line:
                if current_commit and current_commit["hash"] not in seen_hashes:
                    commits.append(current_commit)
                current_commit = None
                continue

            if "|" in line and len(line.split("|")) >= 3:
                if current_commit and current_commit["hash"] not in seen_hashes:
                    commits.append(current_commit)

                parts = line.split("|", 3)
                full_hash = parts[0]
                branch_info = parts[3] if len(parts) > 3 else ""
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
                    "hash": full_hash,
                    "timestamp": parts[1],
                    "message": parts[2],
                    "repo": repo_name,
                    "branch": branch,
                    "files": [],
                }
            elif current_commit:
                current_commit["files"].append(line)

        if current_commit and current_commit["hash"] not in seen_hashes:
            commits.append(current_commit)

    except Exception as e:
        logger.warning(f"Error reading git log for {repo_path}: {e}")

    return commits


class GitWatcher:
    def __init__(self, args):
        self.poll_time = args.poll_time
        self.repo_dirs = [os.path.expanduser(r) for r in args.repos] if args.repos else []
        self.scan_depth = args.scan_depth
        self.user_email = args.git_email
        self.seen_hashes: Set[str] = set()
        self.repos: List[str] = []
        self.last_repo_scan = datetime.min

        self.client = ActivityWatchClient(
            "aw-watcher-git",
            host=args.host,
            port=args.port,
            testing=args.testing,
        )
        self.bucket_id = f"{self.client.client_name}_{self.client.client_hostname}"

    def _refresh_repos(self):
        """Re-discover repos periodically."""
        now = datetime.now()
        if (now - self.last_repo_scan).total_seconds() > 600:
            self.repos = discover_repos(self.repo_dirs, self.scan_depth)
            self.last_repo_scan = now
            logger.info(f"Discovered {len(self.repos)} git repos")

    def run(self):
        logger.info("Starting aw-watcher-git")
        logger.info(f"Scanning directories: {self.repo_dirs}")
        logger.info(f"User email: {self.user_email}")

        self.client.wait_for_start()
        self.client.create_bucket(self.bucket_id, "gitcommit", queued=True)

        # Initialize: mark all existing recent commits as seen
        self._refresh_repos()
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        for repo_path in self.repos:
            existing = get_new_commits(repo_path, self.user_email, since, set())
            for c in existing:
                self.seen_hashes.add(c["hash"])
        logger.info(f"Initialized with {len(self.seen_hashes)} existing commits")

        with self.client:
            while True:
                try:
                    self._poll()
                except KeyboardInterrupt:
                    logger.info("Stopped")
                    break
                except Exception as e:
                    logger.error(f"Error in poll loop: {e}")
                sleep(self.poll_time)

    def _poll(self):
        self._refresh_repos()
        since = datetime.now(timezone.utc) - timedelta(hours=1)

        for repo_path in self.repos:
            new_commits = get_new_commits(
                repo_path, self.user_email, since, self.seen_hashes
            )
            for commit in new_commits:
                try:
                    ts = datetime.fromisoformat(commit["timestamp"])
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except (ValueError, KeyError):
                    ts = datetime.now(timezone.utc)

                event = Event(
                    timestamp=ts,
                    duration=timedelta(0),
                    data={
                        "repo": commit["repo"],
                        "branch": commit["branch"],
                        "commit_hash": commit["hash"][:8],
                        "message": commit["message"],
                        "files_changed": commit["files"][:20],
                        "files_count": len(commit["files"]),
                    },
                )
                self.client.insert_event(self.bucket_id, event)
                self.seen_hashes.add(commit["hash"])
                logger.info(
                    f"New commit in {commit['repo']}: {commit['message'][:60]}"
                )
