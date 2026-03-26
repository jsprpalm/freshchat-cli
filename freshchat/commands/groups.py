"""Group commands."""

import typer

from freshchat.client import FreshchatClient
from freshchat.output import print_table

app = typer.Typer(no_args_is_help=True)


@app.command("list")
def list_groups():
    """List all groups."""
    client = FreshchatClient()
    groups = client.get_groups()

    if not groups:
        typer.echo("No groups found.")
        return

    print_table(
        groups,
        columns=["id", "name", "description"],
        title=f"Groups ({len(groups)})",
    )
