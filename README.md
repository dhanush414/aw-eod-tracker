# AW EOD Tracker

LLM-powered end-of-day activity tracker built on top of [ActivityWatch](https://activitywatch.net/). Tracks your coding activity across git, Claude Code, browser, and desktop — then generates a structured EOD summary using Gemini.

## Components

| Component | Description |
|---|---|
| **aw-eod-summary** | CLI tool that collects all daily activity and generates an LLM-powered EOD summary |
| **aw-watcher-git** | Background daemon that tracks git commits across your repos |
| **aw-watcher-claude** | Background daemon that tracks Claude Code usage and prompts |

## Prerequisites

1. **ActivityWatch** installed and running — [download here](https://activitywatch.net/downloads/)
2. **Python 3.8+**
3. **Google Gemini API key** (free) — [get one here](https://aistudio.google.com/apikeys)

### Recommended ActivityWatch extensions

- [aw-watcher-web](https://chrome.google.com/webstore/detail/activitywatch-web-watcher/nglaklhklhcoonedhgnpgddginnjdadi) — Chrome extension for tracking browser activity
- [aw-watcher-vscode](https://marketplace.visualstudio.com/items?itemName=ActivityWatch.aw-watcher-vscode) — VS Code extension for tracking editor activity

## Setup

```bash
# Clone the repo
git clone <repo-url>
cd aw-eod-tracker

# Install all components
pip install -e aw-eod-summary/
pip install -e aw-watcher-git/
pip install -e aw-watcher-claude/

# Set your Gemini API key
export GOOGLE_API_KEY="your-key-here"
```

## Usage

### Start the watchers (run in background)

```bash
# Track git commits across your project directories
python3 -m aw_watcher_git --repos ~/projects ~/work ~/Desktop &

# Track Claude Code prompts
python3 -m aw_watcher_claude &
```

### Generate EOD summary

```bash
# Today's summary
python3 -m aw_eod_summary --repos ~/projects ~/work ~/Desktop

# Specific date
python3 -m aw_eod_summary --date 2024-12-15 --repos ~/projects

# Raw data dump (no LLM)
python3 -m aw_eod_summary --no-llm --repos ~/projects
```

### Options

```
--date YYYY-MM-DD    Date to generate summary for (default: today)
--repos DIR [DIR]    Directories to scan for git repos
--scan-depth N       How deep to recurse when finding repos (default: 2)
--model MODEL        Gemini model to use (default: gemini-2.5-flash)
--no-llm             Dump raw collected data without calling LLM
--host HOST          ActivityWatch server host
--port PORT          ActivityWatch server port
```

## What gets tracked

| Source | Data collected | Where it goes |
|---|---|---|
| ActivityWatch (window) | Active app + window title | Local AW server (localhost:5600) |
| ActivityWatch (AFK) | Active vs idle time | Local AW server |
| ActivityWatch (browser) | URLs, page titles, search queries | Local AW server |
| Git repos | Commits, branches, files changed | Local AW server |
| Claude Code | Prompts, project context, sessions | Local AW server |

**All data stays on your machine.** The only external call is when generating the EOD summary via the Gemini API.

## How it works

```
Desktop watchers (window, AFK, browser)  ──┐
Git watcher (commits, branches)           ──┼──► ActivityWatch Server (localhost:5600)
Claude Code watcher (prompts, projects)   ──┘           │
                                                        ▼
                                              aw-eod-summary
                                                        │
                                                        ▼
                                              Gemini API (summary)
                                                        │
                                                        ▼
                                              Formatted EOD Report
```
