from datetime import timedelta
from typing import Any, Dict, List

from .collector import DayData

SYSTEM_PROMPT = """You are an assistant that generates end-of-day (EOD) developer activity summaries.
You will receive structured data about a developer's day: which applications they used,
what files they edited, git commits they made, and prompts they sent to Claude Code.

Your job is to synthesize this into a concise, actionable EOD summary that:
1. Groups activities by PROJECT (inferred from repo names, file paths, project directories)
2. Within each project, describes WHAT FEATURES/TASKS were worked on (inferred from commit messages, file names, Claude prompts)
3. Highlights key accomplishments (commits, PRs)
4. Notes approximate time spent per project (from window focus data)
5. Mentions any research/reading done (from browser data)

Format the output as a clean markdown document with sections per project.
Be specific about features, not generic. Say "implemented OAuth token refresh flow" not "worked on backend".
Keep it concise — this is for a standup/status update, not a novel."""


def _format_duration(td: timedelta) -> str:
    total_seconds = int(td.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes = remainder // 60
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _format_seconds(seconds: float) -> str:
    return _format_duration(timedelta(seconds=seconds))


def build_user_message(data: DayData) -> str:
    sections = []
    sections.append(f"# Developer Activity Data — {data.target_date.isoformat()}\n")

    # Active time
    sections.append(f"## Active Time\nTotal: {_format_duration(data.active_duration)} (not-afk)\n")

    # Top apps
    if data.apps:
        sections.append("## Applications Used (by time)")
        for app in data.apps[:15]:
            sections.append(
                f"- {app['app']}: {_format_seconds(app['duration_seconds'])}"
            )
        sections.append("")

    # Window titles (most informative — shows file paths)
    if data.window_titles:
        sections.append("## Window Titles (top by time)")
        for wt in data.window_titles[:30]:
            sections.append(
                f"- [{wt['app']}] {wt['title']}: {_format_seconds(wt['duration_seconds'])}"
            )
        sections.append("")

    # Git commits
    if data.git_commits:
        sections.append(f"## Git Commits ({len(data.git_commits)} total)")
        # Group by repo
        repos: Dict[str, List[Dict[str, Any]]] = {}
        for commit in data.git_commits:
            repos.setdefault(commit["repo"], []).append(commit)

        for repo, commits in repos.items():
            branches = set(c.get("branch", "") for c in commits if c.get("branch"))
            branch_str = f" (branch: {', '.join(branches)})" if branches else ""
            sections.append(f"### {repo}{branch_str}")
            for c in commits:
                files_str = f" [{', '.join(c['files'][:5])}]" if c["files"] else ""
                ts = c["timestamp"].split("T")[1][:5] if "T" in c["timestamp"] else ""
                sections.append(f"- {ts} \"{c['message']}\"{files_str}")
            sections.append("")

    # Claude Code prompts
    if data.claude_prompts:
        sections.append(f"## Claude Code Prompts ({len(data.claude_prompts)} total)")
        # Group by project
        projects: Dict[str, List[Dict[str, Any]]] = {}
        for prompt in data.claude_prompts:
            projects.setdefault(prompt["project"], []).append(prompt)

        for project, prompts in projects.items():
            sections.append(f"### Project: {project}")
            for p in prompts[:30]:
                ts = p["timestamp"].split("T")[1][:5] if "T" in p["timestamp"] else ""
                prompt_text = p["prompt"][:200]
                sections.append(f'- {ts} "{prompt_text}"')
            if len(prompts) > 30:
                sections.append(f"  ... and {len(prompts) - 30} more prompts")
            sections.append("")

    # Browser domains
    if data.browser_domains:
        sections.append("## Browser Activity (top domains)")
        for bd in data.browser_domains[:10]:
            sections.append(
                f"- {bd['domain']}: {_format_seconds(bd['duration_seconds'])}"
            )
        sections.append("")

    # Browser URLs with titles (shows what was actually read/searched)
    if data.browser_urls:
        sections.append("## Browser Pages Visited (top by time)")
        for bu in data.browser_urls[:20]:
            title = bu.get("title", "")[:80]
            url = bu.get("url", "")[:100]
            sections.append(
                f"- [{title}]({url}): {_format_seconds(bu['duration_seconds'])}"
            )
        sections.append("")

    return "\n".join(sections)


def format_raw_dump(data: DayData) -> str:
    """Format data as a readable raw dump (for --no-llm mode)."""
    return build_user_message(data)
