"""Agent commands."""

from typing import Annotated, Optional

import typer

from freshchat.client import FreshchatClient
from freshchat.output import print_item, print_table

app = typer.Typer(no_args_is_help=True)


@app.command("list")
def list_agents(
    include_deactivated: Annotated[
        bool, typer.Option("--include-deactivated", help="Include deactivated agents")
    ] = False,
):
    """List all agents."""
    client = FreshchatClient()
    filters = {}
    if not include_deactivated:
        filters["is_deactivated"] = False

    agents = client.get_agents(**filters)

    if not agents:
        typer.echo("No agents found.")
        return

    print_table(
        agents,
        columns=["id", "email", "first_name", "last_name", "availability_status"],
        title=f"Agents ({len(agents)})",
    )


@app.command("get")
def get_agent(
    agent_id: Annotated[str, typer.Argument(help="Agent ID")],
):
    """Show details for a single agent."""
    client = FreshchatClient()
    agent = client.get_agent(agent_id)
    print_item(agent, title=f"Agent {agent_id}")
