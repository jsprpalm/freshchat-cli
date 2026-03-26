"""Conversation commands."""

from typing import Annotated, Optional

import typer

from freshchat.client import FreshchatClient
from freshchat.output import console, print_item, print_table

app = typer.Typer(no_args_is_help=True)


@app.command("list")
def list_conversations(
    user_id: Annotated[str, typer.Argument(help="User ID to list conversations for")],
):
    """List all conversations for a user."""
    client = FreshchatClient()
    conversations = client.get_user_conversations(user_id)

    if not conversations:
        typer.echo("No conversations found.")
        return

    # Conversations from user endpoint may just be IDs or full objects
    if conversations and isinstance(conversations[0], str):
        # Just IDs — display as simple list
        console.print(f"[bold]Conversations for user {user_id}[/bold] ({len(conversations)})")
        for conv_id in conversations:
            console.print(f"  {conv_id}")
    else:
        print_table(
            conversations,
            columns=["conversation_id", "status", "created_time"],
            title=f"Conversations for {user_id} ({len(conversations)})",
        )


@app.command("get")
def get_conversation(
    conversation_id: Annotated[str, typer.Argument(help="Conversation ID")],
):
    """Show details for a single conversation."""
    client = FreshchatClient()
    conversation = client.get_conversation(conversation_id)
    print_item(conversation, title=f"Conversation {conversation_id}")


@app.command("messages")
def list_messages(
    conversation_id: Annotated[str, typer.Argument(help="Conversation ID")],
    max_pages: Annotated[
        Optional[int], typer.Option(help="Max pages to fetch (50 msgs/page)")
    ] = None,
):
    """Show messages in a conversation."""
    client = FreshchatClient()
    messages = client.get_messages(conversation_id, max_pages=max_pages)

    if not messages:
        typer.echo("No messages found.")
        return

    console.print(f"[bold]Messages in {conversation_id}[/bold] ({len(messages)})\n")

    for msg in messages:
        actor_type = msg.get("actor_type", "unknown")
        actor_id = msg.get("actor_id", "")
        created = msg.get("created_time", "")

        # Extract message text from parts
        parts = msg.get("message_parts", [])
        text = ""
        for part in parts:
            if "text" in part:
                content = part["text"].get("content", "")
                text += content

        style = "blue" if actor_type == "agent" else "green"
        console.print(f"[dim]{created}[/dim] [{style}]{actor_type}[/{style}] [dim]{actor_id}[/dim]")
        if text:
            console.print(f"  {text}")
        console.print()
