import json
import logging
import os
from datetime import datetime, timedelta, timezone
from time import sleep

from aw_client import ActivityWatchClient
from aw_core.models import Event

logger = logging.getLogger(__name__)


class ClaudeWatcher:
    def __init__(self, args):
        self.poll_time = args.poll_time
        self.history_path = os.path.expanduser(args.history_path)
        self.file_position = 0
        self.file_size = 0

        self.client = ActivityWatchClient(
            "aw-watcher-claude",
            host=args.host,
            port=args.port,
            testing=args.testing,
        )
        self.bucket_id = f"{self.client.client_name}_{self.client.client_hostname}"

    def _initialize_position(self):
        """On first run, seek to process only today's entries."""
        if not os.path.exists(self.history_path):
            logger.warning(f"History file not found: {self.history_path}")
            return

        today_start = datetime.combine(
            datetime.now().date(), datetime.min.time()
        ).astimezone(timezone.utc)
        today_start_ms = int(today_start.timestamp() * 1000)

        # Scan the file to find today's entries
        # Start from the end and work backwards would be optimal,
        # but for simplicity we scan forward and remember position of first today entry
        first_today_pos = None
        with open(self.history_path, "r") as f:
            while True:
                pos = f.tell()
                line = f.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    ts = entry.get("timestamp", 0)
                    if ts >= today_start_ms and first_today_pos is None:
                        first_today_pos = pos
                except json.JSONDecodeError:
                    continue

        if first_today_pos is not None:
            self.file_position = first_today_pos
            logger.info(f"Starting from position {first_today_pos} (today's entries)")
        else:
            # No entries today yet — start from end of file
            self.file_position = os.path.getsize(self.history_path)
            logger.info("No entries for today, watching for new ones")

        self.file_size = os.path.getsize(self.history_path)

    def run(self):
        logger.info("Starting aw-watcher-claude")
        logger.info(f"Watching: {self.history_path}")

        self.client.wait_for_start()
        self.client.create_bucket(self.bucket_id, "claudeprompt", queued=True)
        self._initialize_position()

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
        if not os.path.exists(self.history_path):
            return

        current_size = os.path.getsize(self.history_path)

        # Handle file truncation/rotation
        if current_size < self.file_position:
            logger.info("History file was truncated, resetting position")
            self.file_position = 0

        if current_size == self.file_position:
            return  # No new data

        with open(self.history_path, "r") as f:
            f.seek(self.file_position)

            while True:
                line = f.readline()
                if not line:
                    break
                # Only process complete lines (ending with newline)
                if not line.endswith("\n"):
                    # Incomplete line — don't advance position
                    break

                self.file_position = f.tell()
                line = line.strip()
                if not line:
                    continue

                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                self._send_event(entry)

    def _send_event(self, entry: dict):
        ts_ms = entry.get("timestamp", 0)
        if not ts_ms:
            return

        try:
            ts = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
        except (ValueError, OSError):
            return

        project_path = entry.get("project", "")
        project_name = os.path.basename(project_path) if project_path else "unknown"
        prompt = entry.get("display", "")

        event = Event(
            timestamp=ts,
            duration=timedelta(0),
            data={
                "prompt": prompt[:500],
                "project": project_name,
                "project_path": project_path,
                "session_id": entry.get("sessionId", ""),
            },
        )

        self.client.insert_event(self.bucket_id, event)
        logger.info(f"New prompt in {project_name}: {prompt[:60]}")
