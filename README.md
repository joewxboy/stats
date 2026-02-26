# stats

A simple, maintainable tool that discovers running Docker containers and collects operational statistics (CPU, memory, storage, network I/O). Stats are persisted to CSV and displayed in both tabular and graphical formats in the terminal.

## Features

- **Collect**: Shells out to `docker stats --no-stream` to capture a point-in-time snapshot of all running containers
- **Persist**: Saves each snapshot to a timestamped CSV file under `data/`
- **Tabular display**: Renders a rich terminal table with per-container and aggregate totals
- **ASCII charts**: Renders horizontal bar charts for CPU % and Memory % using `plotext`

## Requirements

- Python 3.10+
- Docker (running, with at least one container active)
- Python dependencies listed in `requirements.txt`

## Installation

```bash
git clone https://github.com/joewxboy/stats.git
cd stats
pip install -r requirements.txt
```

## Usage

```bash
python stats.py
```

Output includes:
1. A saved CSV snapshot at `data/stats_YYYYMMDD_HHMMSS.csv`
2. A Rich terminal table of all running containers
3. ASCII bar charts for CPU % and Memory %

## Project Structure

```
stats/
├── data/               # Saved CSV snapshots (auto-created)
├── tasks/              # Planning docs and lessons learned
│   ├── todo.md
│   └── lessons.md
├── stats.py            # Main script
├── requirements.txt    # Python dependencies
├── CLAUDE.md           # Guidance for Claude Code
├── AGENTS.md           # Guidance for AI agents
└── README.md           # This file
```

## License

See [LICENSE](LICENSE) for details.
