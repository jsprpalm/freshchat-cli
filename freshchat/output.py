"""Shared output helpers for Rich formatting."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.json import JSON
from rich.panel import Panel
from rich.table import Table

console = Console()


def print_json(data: Any, title: str | None = None) -> None:
    """Pretty-print JSON data."""
    import json

    text = json.dumps(data, indent=2, default=str, ensure_ascii=False)
    if title:
        console.print(Panel(JSON(text), title=title))
    else:
        console.print(JSON(text))


def print_table(
    rows: list[dict[str, Any]],
    columns: list[str],
    title: str | None = None,
) -> None:
    """Print a Rich table from a list of dicts."""
    table = Table(title=title, show_lines=False)
    for col in columns:
        table.add_column(col)

    for row in rows:
        table.add_row(*[str(row.get(col, "")) for col in columns])

    console.print(table)


def print_item(data: dict[str, Any], title: str | None = None) -> None:
    """Print a single item as a formatted panel."""
    print_json(data, title=title)
