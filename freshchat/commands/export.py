"""Export commands — bulk export conversations to JSON and markdown."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Optional

import typer
from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)

from freshchat.client import FreshchatClient

app = typer.Typer(no_args_is_help=True)
console = Console()


def _write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(path: Path, data: Any) -> None:
    _write_file(path, json.dumps(data, indent=2, default=str, ensure_ascii=False))


def _make_progress() -> Progress:
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    )


def _fetch_all_users(client: FreshchatClient) -> list[Any]:
    """Fetch all users by using a wide created_from filter."""
    return client.get_users(
        created_from="2000-01-01T00:00:00.000Z",
        items_per_page=100,
    )


def _build_agent_lookup(agents: list[Any]) -> dict[str, str]:
    """Build agent_id -> display name lookup."""
    lookup = {}
    for agent in agents:
        agent_id = agent.get("id", "")
        first = agent.get("first_name", "")
        last = agent.get("last_name", "")
        email = agent.get("email", "")
        name = f"{first} {last}".strip() or email or agent_id
        lookup[agent_id] = name
    return lookup


def _build_user_lookup(users: list[Any]) -> dict[str, str]:
    """Build user_id -> display name lookup."""
    lookup = {}
    for user in users:
        user_id = user.get("id", "")
        first = user.get("first_name", "")
        last = user.get("last_name", "")
        email = user.get("email", "")
        name = f"{first} {last}".strip() or email or user_id
        lookup[user_id] = name
    return lookup


def _enrich_conversation(
    conversation: dict[str, Any],
    messages: list[Any],
    agent_lookup: dict[str, str],
    user_lookup: dict[str, str],
) -> dict[str, Any]:
    """Combine conversation metadata with messages and resolve names."""
    # Resolve assigned agent name
    assigned_agent_id = conversation.get("assigned_agent_id")
    if assigned_agent_id:
        conversation["assigned_agent_name"] = agent_lookup.get(
            assigned_agent_id, assigned_agent_id
        )

    # Resolve actor names in messages
    for msg in messages:
        actor_id = msg.get("actor_id", "")
        actor_type = msg.get("actor_type", "")
        if actor_type == "agent":
            msg["actor_name"] = agent_lookup.get(actor_id, actor_id)
        elif actor_type == "user":
            msg["actor_name"] = user_lookup.get(actor_id, actor_id)

    return {
        "conversation": conversation,
        "messages": messages,
        "message_count": len(messages),
    }


@app.command("conversations")
def export_conversations(
    output_dir: Annotated[
        Path,
        typer.Option("--output", "-o", help="Output directory"),
    ] = Path("export"),
    created_from: Annotated[
        Optional[str],
        typer.Option(help="Only users created from (ISO datetime)"),
    ] = None,
):
    """Export all conversations to JSON files.

    Fetches all users, their conversations, and all messages.
    Writes one JSON file per conversation plus metadata files.
    """
    client = FreshchatClient()
    started_at = datetime.now(timezone.utc)

    # ── Step 1: Fetch metadata (agents, groups, channels) ────────────
    console.print("[bold]Step 1/4:[/bold] Fetching metadata...")

    with _make_progress() as progress:
        task = progress.add_task("Metadata", total=3)

        agents = client.get_agents()
        progress.advance(task)

        groups = client.get_groups()
        progress.advance(task)

        channels = client.get_channels()
        progress.advance(task)

    agent_lookup = _build_agent_lookup(agents)
    console.print(
        f"  Found {len(agents)} agents, {len(groups)} groups, {len(channels)} channels"
    )

    # ── Step 2: Fetch all users ──────────────────────────────────────
    console.print("[bold]Step 2/4:[/bold] Fetching users...")

    user_filters: dict[str, Any] = {"items_per_page": 100}
    if created_from:
        user_filters["created_from"] = created_from
    else:
        user_filters["created_from"] = "2000-01-01T00:00:00.000Z"

    with _make_progress() as progress:
        task = progress.add_task("Users", total=None)

        def _on_user_page(current: int, total: int, count: int) -> None:
            progress.update(task, total=total, completed=current)

        users = client.get_users(**user_filters, on_page=_on_user_page)

    user_lookup = _build_user_lookup(users)
    console.print(f"  Found {len(users)} users")

    # ── Step 3: Collect unique conversation IDs ──────────────────────
    console.print("[bold]Step 3/4:[/bold] Collecting conversations...")

    # Map conversation_id -> user_id for reference
    conversation_user_map: dict[str, str] = {}

    with _make_progress() as progress:
        task = progress.add_task("Users", total=len(users))

        for user in users:
            user_id = user.get("id", "")
            try:
                convs = client.get_user_conversations(user_id)
                for conv in convs:
                    conv_id = conv.get("id", "") if isinstance(conv, dict) else conv
                    if conv_id and conv_id not in conversation_user_map:
                        conversation_user_map[conv_id] = user_id
            except Exception as e:
                console.print(
                    f"  [yellow]Warning: Failed to get conversations for user "
                    f"{user_id}: {e}[/yellow]"
                )
            progress.advance(task)

    conversation_ids = list(conversation_user_map.keys())
    console.print(f"  Found {len(conversation_ids)} unique conversations")

    if not conversation_ids:
        console.print("[yellow]No conversations found. Nothing to export.[/yellow]")
        return

    # ── Step 4: Fetch each conversation + messages ───────────────────
    console.print("[bold]Step 4/4:[/bold] Exporting conversations...")

    conv_dir = output_dir / "conversations"
    meta_dir = output_dir / "metadata"
    exported = 0
    errors = 0
    total_messages = 0

    with _make_progress() as progress:
        task = progress.add_task("Conversations", total=len(conversation_ids))

        for conv_id in conversation_ids:
            try:
                conversation = client.get_conversation(conv_id)
                messages = client.get_messages(conv_id)

                enriched = _enrich_conversation(
                    conversation, messages, agent_lookup, user_lookup
                )
                enriched["user_id"] = conversation_user_map.get(conv_id)

                _write_json(conv_dir / f"{conv_id}.json", enriched)
                exported += 1
                total_messages += len(messages)

            except Exception as e:
                console.print(
                    f"  [yellow]Warning: Failed to export conversation "
                    f"{conv_id}: {e}[/yellow]"
                )
                errors += 1

            progress.advance(task)

    # ── Write metadata files ─────────────────────────────────────────
    _write_json(meta_dir / "agents.json", agents)
    _write_json(meta_dir / "groups.json", groups)
    _write_json(meta_dir / "channels.json", channels)
    _write_json(meta_dir / "users.json", users)

    # ── Write summary ────────────────────────────────────────────────
    finished_at = datetime.now(timezone.utc)
    summary = {
        "exported_at": finished_at.isoformat(),
        "started_at": started_at.isoformat(),
        "duration_seconds": (finished_at - started_at).total_seconds(),
        "total_users": len(users),
        "total_conversations": exported,
        "total_messages": total_messages,
        "errors": errors,
        "filters": {
            "created_from": user_filters.get("created_from"),
        },
    }
    _write_json(output_dir / "export_summary.json", summary)

    # ── Done ─────────────────────────────────────────────────────────
    console.print()
    console.print(f"[bold green]Export complete![/bold green]")
    console.print(f"  Conversations: {exported}")
    console.print(f"  Messages:      {total_messages}")
    if errors:
        console.print(f"  [yellow]Errors:        {errors}[/yellow]")
    console.print(f"  Duration:      {summary['duration_seconds']:.1f}s")
    console.print(f"  Output:        {output_dir.resolve()}")


# ── Markdown export ──────────────────────────────────────────────────


def _format_timestamp(ts: str) -> str:
    """Format an ISO timestamp to a readable string."""
    if not ts:
        return ""
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, AttributeError):
        return ts


def _extract_message_text(msg: dict[str, Any]) -> str:
    """Extract readable text from message_parts."""
    parts = msg.get("message_parts", [])
    chunks: list[str] = []

    for part in parts:
        if "text" in part:
            content = part["text"].get("content", "")
            if content:
                chunks.append(content)
        if "file" in part:
            file_info = part["file"]
            name = file_info.get("name", "file")
            url = file_info.get("url", "")
            if url:
                chunks.append(f"[{name}]({url})")
            else:
                chunks.append(f"[Attachment: {name}]")
        if "image" in part:
            image_info = part["image"]
            url = image_info.get("url", "")
            if url:
                chunks.append(f"![image]({url})")
            else:
                chunks.append("[Image]")

    return "\n".join(chunks)


def _conv_to_markdown(
    data: dict[str, Any],
    user_lookup: dict[str, dict[str, Any]],
    agent_lookup: dict[str, dict[str, Any]],
    group_lookup: dict[str, dict[str, Any]],
    channel_lookup: dict[str, dict[str, Any]],
) -> str:
    """Convert a conversation JSON to a markdown string."""
    conv = data.get("conversation", {})
    messages = data.get("messages", [])
    conv_id = conv.get("conversation_id", "unknown")

    # ── Header ───────────────────────────────────────────────────
    lines: list[str] = [f"# Conversation {conv_id}", ""]

    # User info
    user_id = data.get("user_id") or conv.get("user_id", "")
    user = user_lookup.get(user_id, {})
    if user:
        first = user.get("first_name", "")
        last = user.get("last_name", "")
        email = user.get("email", "")
        name = f"{first} {last}".strip()
        user_str = name
        if email:
            user_str = f"{name} ({email})" if name else email
        lines.append(f"- **User:** {user_str}")
    elif user_id:
        lines.append(f"- **User:** {user_id}")

    # Status
    status = conv.get("status", "")
    if status:
        lines.append(f"- **Status:** {status}")

    # Assigned agent
    agent_name = conv.get("assigned_agent_name", "")
    if not agent_name:
        agent_id = conv.get("assigned_agent_id", "")
        if agent_id:
            agent = agent_lookup.get(agent_id, {})
            first = agent.get("first_name", "")
            last = agent.get("last_name", "")
            agent_name = f"{first} {last}".strip() or agent_id
    if agent_name:
        lines.append(f"- **Assigned to:** {agent_name}")

    # Group
    group_id = conv.get("assigned_group_id", "")
    if group_id:
        group = group_lookup.get(group_id, {})
        group_name = group.get("name", group_id)
        lines.append(f"- **Group:** {group_name}")

    # Channel
    channel_id = conv.get("channel_id", "")
    if channel_id:
        channel = channel_lookup.get(channel_id, {})
        channel_name = channel.get("name", channel_id)
        lines.append(f"- **Channel:** {channel_name}")

    # Created time
    created = conv.get("created_time", "")
    if created:
        lines.append(f"- **Created:** {_format_timestamp(created)}")

    lines.append("")
    lines.append("---")
    lines.append("")

    # ── Messages ─────────────────────────────────────────────────
    if not messages:
        lines.append("*No messages*")
    else:
        for msg in sorted(messages, key=lambda m: m.get("created_time", "")):
            actor_name = msg.get("actor_name", "")
            actor_type = msg.get("actor_type", "unknown")
            timestamp = _format_timestamp(msg.get("created_time", ""))
            msg_type = msg.get("message_type", "normal")

            # Build actor display
            if not actor_name:
                actor_id = msg.get("actor_id", "")
                if actor_type == "user" and actor_id in user_lookup:
                    u = user_lookup[actor_id]
                    actor_name = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
                elif actor_type == "agent" and actor_id in agent_lookup:
                    a = agent_lookup[actor_id]
                    actor_name = f"{a.get('first_name', '')} {a.get('last_name', '')}".strip()
                else:
                    actor_name = actor_type

            text = _extract_message_text(msg)

            # System/private messages get a note
            prefix = ""
            if msg_type == "private":
                prefix = " *(private note)*"
            elif msg_type == "system":
                prefix = " *(system)*"

            lines.append(f"**{actor_name}** ({timestamp}){prefix}")
            if text:
                # Indent message text for readability
                for text_line in text.split("\n"):
                    lines.append(text_line)
            lines.append("")

    return "\n".join(lines)


def _slugify(text: str) -> str:
    """Turn a name into a filename-safe slug."""
    import re
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_-]+", "-", slug)
    return slug.strip("-")


def _make_md_filename(
    data: dict[str, Any],
    user_lookup: dict[str, dict[str, Any]],
) -> str:
    """Build a readable markdown filename: date_user-name_shortid.md"""
    conv = data.get("conversation", {})
    conv_id = conv.get("conversation_id", "unknown")

    # Date part
    created = conv.get("created_time", "")
    date_str = ""
    if created:
        try:
            dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            date_str = dt.strftime("%Y-%m-%d")
        except (ValueError, AttributeError):
            pass

    # User name part
    user_id = data.get("user_id") or conv.get("user_id", "")
    user = user_lookup.get(user_id, {})
    first = user.get("first_name", "")
    last = user.get("last_name", "")
    email = user.get("email", "")
    name = f"{first} {last}".strip() or email.split("@")[0] if email else ""
    name_slug = _slugify(name) if name else "unknown"

    # Short ID (first 8 chars)
    short_id = conv_id[:8]

    parts = [p for p in [date_str, name_slug, short_id] if p]
    return "_".join(parts) + ".md"


def _load_metadata_lookup(
    meta_dir: Path, filename: str, key: str = "id"
) -> dict[str, dict[str, Any]]:
    """Load a metadata JSON file into a lookup dict."""
    path = meta_dir / filename
    if not path.exists():
        return {}
    items = json.loads(path.read_text(encoding="utf-8"))
    return {item.get(key, ""): item for item in items if isinstance(item, dict)}


@app.command("markdown")
def export_markdown(
    input_dir: Annotated[
        Path,
        typer.Option("--input", "-i", help="Path to JSON export directory"),
    ] = Path("export"),
    output_dir: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output directory for markdown files"),
    ] = None,
):
    """Convert exported JSON conversations to readable markdown files.

    Reads from a previous JSON export (from 'export conversations').
    """
    conv_dir = input_dir / "conversations"
    meta_dir = input_dir / "metadata"

    if not conv_dir.exists():
        console.print(
            f"[red]No conversations found at {conv_dir}[/red]\n"
            f"Run 'freshchat export conversations' first."
        )
        raise typer.Exit(1)

    # Default output alongside the JSON export
    if output_dir is None:
        output_dir = input_dir / "markdown"

    # Load metadata lookups
    user_lookup = _load_metadata_lookup(meta_dir, "users.json")
    agent_lookup = _load_metadata_lookup(meta_dir, "agents.json")
    group_lookup = _load_metadata_lookup(meta_dir, "groups.json")
    channel_lookup = _load_metadata_lookup(meta_dir, "channels.json")

    # Find all conversation JSON files
    conv_files = sorted(conv_dir.glob("*.json"))

    if not conv_files:
        console.print("[yellow]No conversation files found.[/yellow]")
        return

    console.print(
        f"Converting {len(conv_files)} conversations to markdown..."
    )

    converted = 0
    errors = 0

    with _make_progress() as progress:
        task = progress.add_task("Converting", total=len(conv_files))

        for conv_file in conv_files:
            try:
                data = json.loads(conv_file.read_text(encoding="utf-8"))
                md = _conv_to_markdown(
                    data, user_lookup, agent_lookup, group_lookup, channel_lookup
                )
                md_filename = _make_md_filename(data, user_lookup)
                _write_file(output_dir / md_filename, md)
                converted += 1
            except Exception as e:
                console.print(
                    f"  [yellow]Warning: Failed to convert {conv_file.name}: {e}[/yellow]"
                )
                errors += 1

            progress.advance(task)

    console.print()
    console.print(f"[bold green]Conversion complete![/bold green]")
    console.print(f"  Files:  {converted}")
    if errors:
        console.print(f"  [yellow]Errors: {errors}[/yellow]")
    console.print(f"  Output: {output_dir.resolve()}")
