# AGENTS.md

This file provides guidance to AI coding agents (e.g. OpenAI Codex, GitHub Copilot Workspace, and similar tools) when working with code in this repository.

---

## Additional Instructions

> **Important:** This repository also contains a [`CLAUDE.md`](./CLAUDE.md) file with detailed guidance on workflow orchestration, task management, subagent strategy, and core principles. All agents should read and follow the instructions in `CLAUDE.md` in addition to this file.

---

## Project Overview

`stats` is a lightweight Python tool that:
- Discovers running Docker containers
- Collects CPU, memory, network I/O, and block I/O statistics via `docker stats`
- Persists snapshots to timestamped CSV files under `data/`
- Displays results as a Rich terminal table and ASCII bar charts

**Entry point:** `stats.py`  
**Dependencies:** `rich`, `plotext` (see `requirements.txt`)

---

## Repository Layout

```
stats/
├── data/               # Auto-created; stores CSV snapshots
├── tasks/              # Planning and lessons learned docs
│   ├── todo.md
│   └── lessons.md
├── stats.py            # Main script
├── requirements.txt    # Python dependencies
├── CLAUDE.md           # Detailed agent/workflow guidance (READ THIS)
├── AGENTS.md           # This file
└── README.md           # Human-facing project documentation
```

---

## Key Guidelines

1. **Always query the user before taking action** on their environment (installing packages, running Docker commands, writing files outside `data/`, etc.).
2. **Plan before implementing** non-trivial changes — write a plan to `tasks/todo.md` and confirm before proceeding.
3. **Minimal impact** — touch only the files necessary for the task; avoid collateral changes.
4. **Verify correctness** — do not mark a task complete without demonstrating it works.
5. **Capture lessons** — after any user correction, update `tasks/lessons.md` with the pattern to avoid repeating it.

---

## Development Setup

```bash
pip install -r requirements.txt
python stats.py
```

Docker must be installed and have at least one running container for the tool to produce output.
