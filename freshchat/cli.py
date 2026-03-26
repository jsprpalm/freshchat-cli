"""Freshchat CLI — entry point and command registration."""

import functools
from typing import Any

import typer
from rich.console import Console

from freshchat.client import FreshchatClient, FreshchatError
from freshchat.commands.agents import app as agents_app
from freshchat.commands.channels import app as channels_app
from freshchat.commands.conversations import app as conversations_app
from freshchat.commands.export import app as export_app
from freshchat.commands.groups import app as groups_app
from freshchat.commands.users import app as users_app

_console = Console(stderr=True)

app = typer.Typer(
    name="freshchat",
    help="CLI tool for interacting with the Freshchat API.",
    no_args_is_help=True,
)

app.add_typer(users_app, name="users", help="Manage users")
app.add_typer(conversations_app, name="conversations", help="Manage conversations")
app.add_typer(agents_app, name="agents", help="Manage agents")
app.add_typer(groups_app, name="groups", help="Manage groups")
app.add_typer(channels_app, name="channels", help="Manage channels")
app.add_typer(export_app, name="export", help="Export data")


@app.callback()
def main_callback() -> None:
    """Global error handling is done via the wrapper below."""


def _handle_errors(func: Any) -> Any:
    """Decorator that catches FreshchatError and prints a friendly message."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except FreshchatError as e:
            _console.print(f"[red]Error:[/red] {e}")
            raise typer.Exit(1)
        except KeyboardInterrupt:
            _console.print("\n[dim]Interrupted.[/dim]")
            raise typer.Exit(130)

    return wrapper


# Wrap all registered commands with error handling
for _typer_instance in [app, users_app, conversations_app, agents_app,
                         groups_app, channels_app, export_app]:
    for _info in _typer_instance.registered_commands:
        if _info.callback:
            _info.callback = _handle_errors(_info.callback)


@app.command()
@_handle_errors
def config():
    """Verify connection by listing agents."""
    from rich.panel import Panel

    client = FreshchatClient()

    _console.print(f"[dim]URL:[/dim]   {client.base_url}")
    _console.print(f"[dim]Token:[/dim] {client.token[:8]}...{client.token[-4:]}")
    _console.print()

    agents = client.get_agents()
    _console.print(
        Panel(
            f"[green]Connected successfully.[/green]\n"
            f"Found {len(agents)} agent(s).",
            title="Freshchat Connection",
        )
    )


@app.command()
@_handle_errors
def account():
    """Show account configuration and info."""
    from freshchat.output import print_item

    client = FreshchatClient()
    data = client.get_account()
    print_item(data, title="Account")
