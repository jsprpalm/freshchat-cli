"""User commands."""

from typing import Annotated, Optional

import typer

from freshchat.client import FreshchatClient
from freshchat.output import print_item, print_table

app = typer.Typer(no_args_is_help=True)


@app.command("list")
def list_users(
    email: Annotated[Optional[str], typer.Option(help="Filter by email")] = None,
    first_name: Annotated[
        Optional[str], typer.Option(help="Filter by first name")
    ] = None,
    last_name: Annotated[
        Optional[str], typer.Option(help="Filter by last name")
    ] = None,
    phone: Annotated[Optional[str], typer.Option(help="Filter by phone")] = None,
    created_from: Annotated[
        Optional[str], typer.Option(help="Created from (ISO datetime)")
    ] = None,
    created_to: Annotated[
        Optional[str], typer.Option(help="Created to (ISO datetime)")
    ] = None,
):
    """List users with optional filters.

    At least one filter is required by the API.
    """
    client = FreshchatClient()

    filters = {}
    if email:
        filters["email"] = email
    if first_name:
        filters["first_name"] = first_name
    if last_name:
        filters["last_name"] = last_name
    if phone:
        filters["phone_no"] = phone
    if created_from:
        filters["created_from"] = created_from
    if created_to:
        filters["created_to"] = created_to

    if not filters:
        typer.echo(
            "Error: At least one filter is required (--email, --first-name, etc.)",
            err=True,
        )
        raise typer.Exit(1)

    users = client.get_users(**filters)

    if not users:
        typer.echo("No users found.")
        return

    print_table(
        users,
        columns=["id", "email", "first_name", "last_name", "created_time"],
        title=f"Users ({len(users)})",
    )


@app.command("get")
def get_user(
    user_id: Annotated[str, typer.Argument(help="User ID")],
):
    """Show details for a single user."""
    client = FreshchatClient()
    user = client.get_user(user_id)
    print_item(user, title=f"User {user_id}")
