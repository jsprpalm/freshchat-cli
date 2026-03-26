"""Channel commands."""

from typing import Annotated, Optional

import typer

from freshchat.client import FreshchatClient
from freshchat.output import print_table

app = typer.Typer(no_args_is_help=True)


@app.command("list")
def list_channels(
    locale: Annotated[
        Optional[str], typer.Option(help="Filter by locale (e.g. en)")
    ] = None,
):
    """List all channels/topics."""
    client = FreshchatClient()
    channels = client.get_channels(locale=locale)

    if not channels:
        typer.echo("No channels found.")
        return

    print_table(
        channels,
        columns=["id", "name", "enabled"],
        title=f"Channels ({len(channels)})",
    )
