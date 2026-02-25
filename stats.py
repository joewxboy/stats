#!/usr/bin/env python3
"""Docker container stats: collect, save to CSV, display table + ASCII charts."""

import csv
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.table import Table
import plotext as plt

console = Console()

DOCKER_FORMAT = (
    '{"id":"{{.ID}}","name":"{{.Name}}","cpu":"{{.CPUPerc}}",'
    '"mem_usage":"{{.MemUsage}}","mem_perc":"{{.MemPerc}}",'
    '"net_io":"{{.NetIO}}","block_io":"{{.BlockIO}}","pids":"{{.PIDs}}"}'
)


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


if __name__ == "__main__":
    main()
