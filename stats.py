#!/usr/bin/env python3
"""Docker container stats: collect, save to CSV, display table + ASCII charts."""

import csv
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
import plotext as plt

console = Console()

DOCKER_FORMAT = (
    '{"id":"{{.ID}}","name":"{{.Name}}","cpu":"{{.CPUPerc}}",'
    '"mem_usage":"{{.MemUsage}}","mem_perc":"{{.MemPerc}}",'
    '"net_io":"{{.NetIO}}","block_io":"{{.BlockIO}}","pids":"{{.PIDs}}"}'
)

_SIZE_UNITS = [
    ("TiB", 1024**4), ("GiB", 1024**3), ("MiB", 1024**2), ("KiB", 1024),
    ("TB", 1000**4),  ("GB", 1000**3),  ("MB", 1000**2),  ("KB", 1000),
    ("B", 1),
]


def collect_stats() -> list[dict]:
    """Run docker stats --no-stream and return a list of container stat dicts."""
    try:
        result = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", DOCKER_FORMAT],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        console.print("[bold red]Error:[/bold red] 'docker' not found. Is Docker installed?")
        sys.exit(1)

    if result.returncode != 0:
        console.print(f"[bold red]Error:[/bold red] docker stats failed:\n{result.stderr.strip()}")
        sys.exit(1)

    lines = [line.strip() for line in result.stdout.strip().splitlines() if line.strip()]
    if not lines:
        console.print("[yellow]No running containers found. Start a container and try again.[/yellow]")
        sys.exit(0)

    stats = []
    for line in lines:
        try:
            stats.append(json.loads(line))
        except json.JSONDecodeError as e:
            console.print(f"[yellow]Warning: could not parse line: {line!r} ({e})[/yellow]")

    return stats


def save_stats(stats: list[dict]) -> Path:
    """Persist stats to a timestamped CSV in data/ and return the path."""
    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = data_dir / f"stats_{timestamp}.csv"

    fieldnames = ["id", "name", "cpu", "mem_usage", "mem_perc", "net_io", "block_io", "pids"]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(stats)

    return path


def display_table(stats: list[dict]) -> None:
    """Render a Rich terminal table of container stats."""
    table = Table(title="Docker Container Stats", show_lines=True)
    table.add_column("Name", style="cyan", no_wrap=True)
    table.add_column("CPU %", justify="right", style="green")
    table.add_column("Mem Usage", justify="right")
    table.add_column("Mem %", justify="right", style="magenta")
    table.add_column("Net I/O", justify="right")
    table.add_column("Block I/O", justify="right")
    table.add_column("PIDs", justify="right")

    for s in stats:
        table.add_row(
            s["name"],
            s["cpu"],
            s["mem_usage"],
            s["mem_perc"],
            s["net_io"],
            s["block_io"],
            s["pids"],
        )

    total_cpu = sum(_parse_percent(s["cpu"]) for s in stats)
    total_mem = sum(_parse_percent(s["mem_perc"]) for s in stats)
    total_pids = sum(int(s["pids"]) for s in stats if s["pids"].isdigit())
    table.add_section()
    table.add_row(
        "[bold]TOTAL[/bold]",
        f"[bold]{total_cpu:.2f}%[/bold]",
        "[bold]—[/bold]",
        f"[bold]{total_mem:.2f}%[/bold]",
        "[bold]—[/bold]",
        "[bold]—[/bold]",
        f"[bold]{total_pids}[/bold]",
    )

    console.print(table)


def _parse_percent(value: str) -> float:
    """Strip '%' and return float, or 0.0 on failure."""
    try:
        return float(value.replace("%", "").strip())
    except ValueError:
        return 0.0


def _parse_size_to_bytes(size_str: str) -> int:
    """Convert a human-readable size string (e.g. '7.653GiB', '450MB') to bytes."""
    s = size_str.strip()
    for unit, factor in _SIZE_UNITS:
        if s.endswith(unit):
            try:
                return int(float(s[: -len(unit)].strip()) * factor)
            except ValueError:
                return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def _fmt_bytes(n: int) -> str:
    """Format bytes as a human-readable string using binary units."""
    for unit, factor in _SIZE_UNITS:
        if "i" in unit and n >= factor:
            return f"{n / factor:.2f} {unit}"
    return f"{n} B"


def _make_bar_str(pct: float, bar_width: int = 20) -> str:
    """Return a Unicode block bar string for the given percentage (0–100)."""
    filled = int(min(max(pct, 0.0), 100.0) / 100.0 * bar_width)
    return "█" * filled + "░" * (bar_width - filled)


def collect_host_resources(stats: list[dict]) -> dict:
    """Return host CPU count, total RAM (bytes), and total disk (bytes)."""
    total_ram = 0
    if stats:
        # mem_usage format: "60.98MiB / 7.653GiB"
        parts = stats[0].get("mem_usage", "").split("/")
        if len(parts) == 2:
            total_ram = _parse_size_to_bytes(parts[1].strip())

    return {
        "cpu_count": os.cpu_count() or 1,
        "total_ram": total_ram,
        "total_disk": shutil.disk_usage("/").total,
    }


def collect_container_storage(stats: list[dict]) -> dict[str, int]:
    """Return {container_name: SizeRootFs_bytes} via docker inspect --size."""
    sizes: dict[str, int] = {}
    for s in stats:
        result = subprocess.run(
            ["docker", "inspect", "--size", "--format", "{{.SizeRootFs}}", s["id"]],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            try:
                sizes[s["name"]] = int(result.stdout.strip())
            except ValueError:
                sizes[s["name"]] = 0
        else:
            sizes[s["name"]] = 0
    return sizes


def display_workload_terminal(
    stats: list[dict], host: dict, storage: dict[str, int]
) -> None:
    """Render a nested HOST → container workload view using Rich panels."""
    host_label = (
        f"{host['cpu_count']} CPU · "
        f"{_fmt_bytes(host['total_ram'])} RAM · "
        f"{_fmt_bytes(host['total_disk'])} Disk"
    )

    cards = []
    for s in stats:
        cpu_pct = _parse_percent(s["cpu"])
        mem_pct = _parse_percent(s["mem_perc"])
        disk_bytes = storage.get(s["name"], 0)
        disk_pct = (disk_bytes / host["total_disk"] * 100) if host["total_disk"] else 0.0

        inner = Table.grid(padding=(0, 1))
        inner.add_column(no_wrap=True)
        inner.add_column(no_wrap=True)

        for label, pct, color in (
            ("CPU ", cpu_pct, "red"),
            ("MEM ", mem_pct, "bright_blue"),
            ("DISK", disk_pct, "green"),
        ):
            bar = Text(_make_bar_str(pct), style=color)
            bar.append(f" {pct:.1f}%", style="white")
            inner.add_row(Text(label, style="bold"), bar)

        cards.append(Panel(inner, title=f"[bold]{s['name']}[/bold]", border_style="bright_magenta"))

    outer = Panel(
        Columns(cards, equal=False, expand=True),
        title=f"[bold bright_blue]HOST · {host_label}[/bold bright_blue]",
        border_style="bright_blue",
        subtitle="[dim]CPU / MEM % of host total · DISK = container filesystem size[/dim]",
    )
    console.print(outer)


def display_workload_html(
    stats: list[dict], host: dict, storage: dict[str, int]
) -> Path:
    """Generate a self-contained HTML workload chart and open it in the browser."""
    host_label = (
        f"{host['cpu_count']} CPU &middot; "
        f"{_fmt_bytes(host['total_ram'])} RAM &middot; "
        f"{_fmt_bytes(host['total_disk'])} Disk"
    )

    cards_html = ""
    for s in stats:
        cpu_pct = min(_parse_percent(s["cpu"]), 100.0)
        mem_pct = min(_parse_percent(s["mem_perc"]), 100.0)
        disk_bytes = storage.get(s["name"], 0)
        disk_pct = min((disk_bytes / host["total_disk"] * 100) if host["total_disk"] else 0.0, 100.0)

        def bar_row(label: str, pct: float, css_class: str) -> str:
            return (
                f'<div class="bar-row">'
                f'<span class="bar-label">{label}</span>'
                f'<div class="bar-track">'
                f'<div class="bar-fill {css_class}" style="width:{pct:.2f}%">'
                f'{pct:.1f}%</div>'
                f'</div></div>'
            )

        cards_html += (
            f'<div class="container-card">'
            f'<div class="container-name">{s["name"]}</div>'
            + bar_row("CPU", cpu_pct, "bar-cpu")
            + bar_row("MEM", mem_pct, "bar-mem")
            + bar_row("DISK", disk_pct, "bar-disk")
            + "</div>"
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Docker Workload Chart</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #0d1117;
    color: #e6edf3;
    font-family: ui-monospace, "Cascadia Code", "Fira Code", monospace;
    padding: 24px;
  }}
  .host-box {{
    border: 2px solid #388bfd;
    border-radius: 10px;
    padding: 20px 24px 24px;
    background: #161b22;
  }}
  .host-title {{
    font-size: 1.05em;
    font-weight: bold;
    color: #79c0ff;
    margin-bottom: 6px;
  }}
  .host-subtitle {{
    font-size: 0.72em;
    color: #6e7681;
    margin-bottom: 20px;
  }}
  .containers {{
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
  }}
  .container-card {{
    border: 2px solid #8b5cf6;
    border-radius: 8px;
    padding: 14px 16px;
    background: #1c1f26;
    min-width: 220px;
    flex: 1;
  }}
  .container-name {{
    font-weight: bold;
    color: #c084fc;
    margin-bottom: 12px;
    font-size: 0.95em;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .bar-row {{
    display: flex;
    align-items: center;
    margin-bottom: 8px;
    gap: 8px;
  }}
  .bar-label {{
    font-size: 0.72em;
    color: #8b949e;
    width: 36px;
    flex-shrink: 0;
    text-align: right;
  }}
  .bar-track {{
    flex: 1;
    background: #0d1117;
    border-radius: 4px;
    height: 20px;
    overflow: hidden;
    border: 1px solid #30363d;
  }}
  .bar-fill {{
    height: 100%;
    border-radius: 4px;
    display: flex;
    align-items: center;
    padding-left: 6px;
    font-size: 0.68em;
    font-weight: bold;
    color: #fff;
    white-space: nowrap;
    min-width: 2px;
    transition: width 0.3s ease;
  }}
  .bar-cpu  {{ background: linear-gradient(90deg, #da3633, #f85149); }}
  .bar-mem  {{ background: linear-gradient(90deg, #1158c7, #388bfd); }}
  .bar-disk {{ background: linear-gradient(90deg, #1a7f37, #3fb950); }}
</style>
</head>
<body>
  <div class="host-box">
    <div class="host-title">HOST &nbsp;&bull;&nbsp; {host_label}</div>
    <div class="host-subtitle">
      CPU / MEM = % of host total &nbsp;&bull;&nbsp;
      DISK = container filesystem size (SizeRootFs) as % of host disk
    </div>
    <div class="containers">
      {cards_html}
    </div>
  </div>
</body>
</html>
"""

    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = data_dir / f"viz_{timestamp}.html"
    path.write_text(html, encoding="utf-8")

    webbrowser.open(path.resolve().as_uri())
    return path


def display_charts(stats: list[dict]) -> None:
    """Render ASCII bar charts for CPU% and Mem% using plotext."""
    names = [s["name"] for s in stats]
    cpu_vals = [_parse_percent(s["cpu"]) for s in stats]
    mem_vals = [_parse_percent(s["mem_perc"]) for s in stats]

    # CPU chart
    plt.clf()
    plt.bar(names, cpu_vals, orientation="horizontal")
    plt.title("CPU Usage (%)")
    plt.xlabel("CPU %")
    plt.xlim(0, 100)
    plt.theme("dark")
    plt.show()

    # Memory chart
    plt.clf()
    plt.bar(names, mem_vals, orientation="horizontal")
    plt.title("Memory Usage (%)")
    plt.xlabel("Mem %")
    plt.xlim(0, 100)
    plt.theme("dark")
    plt.show()


def main() -> None:
    console.print("[bold]Collecting Docker stats...[/bold]")
    stats = collect_stats()

    path = save_stats(stats)
    console.print(f"[green]Saved:[/green] {path}")

    display_table(stats)
    display_charts(stats)

    host = collect_host_resources(stats)
    storage = collect_container_storage(stats)
    display_workload_terminal(stats, host, storage)

    html_path = display_workload_html(stats, host, storage)
    console.print(f"[green]Workload chart:[/green] {html_path}")


if __name__ == "__main__":
    main()
