# freshchat-cli

A command-line tool for interacting with the [Freshchat API](https://developers.freshchat.com/api/). Browse users, conversations, agents, and more — or bulk-export all conversations to structured JSON files.

Built with [Typer](https://typer.tiangolo.com/) + [Rich](https://github.com/Textualize/rich) for a pleasant terminal experience.

## Setup

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

### Configuration

Create a `.env` file in the project root (or export the variables):

```bash
FRESHCHAT_URL=https://your-account.freshchat.com
FRESHCHAT_TOKEN=your-api-token-here
```

Get your API token from **Admin > Configure > API Tokens** in Freshchat.

> **Note:** `FRESHCHAT_URL` should _not_ include `/v2` — the tool adds that automatically.

### Install dependencies

```bash
uv sync
```

### Running

The quickest way is via `uv run`:

```bash
uv run freshchat config
```

### Installing globally

If you want to use `freshchat` directly without `uv run`, install the tool into an isolated environment with `uv tool`:

```bash
uv tool install .
```

Now you can run `freshchat` from anywhere:

```bash
freshchat config
freshchat agents list
freshchat export conversations
```

To uninstall: `uv tool uninstall freshchat-cli`

## Commands

### Connection & account

```bash
freshchat config              # Verify connection
freshchat account             # Show account info
```

### Users

```bash
freshchat users list --email "user@example.com"
freshchat users list --created-from "2024-01-01T00:00:00Z"
freshchat users get <user-id>
```

At least one filter is required by the API when listing users.

### Conversations

```bash
freshchat conversations list <user-id>
freshchat conversations get <conversation-id>
freshchat conversations messages <conversation-id>
```

### Agents, groups & channels

```bash
freshchat agents list
freshchat agents list --include-deactivated
freshchat agents get <agent-id>
freshchat groups list
freshchat channels list
```

### Export

Export all conversations to JSON:

```bash
freshchat export conversations
```

Options:

```bash
freshchat export conversations --output ./my-export    # Custom output directory
freshchat export conversations --created-from "2024-01-01T00:00:00Z"  # Filter by user creation date
```

The export shows progress for each step and produces the following structure:

```
export/
├── metadata/
│   ├── agents.json
│   ├── groups.json
│   ├── channels.json
│   └── users.json
├── conversations/
│   └── <conversation-id>.json   # Conversation metadata + all messages
└── export_summary.json
```

Each conversation file includes resolved agent/user names so you don't have to cross-reference IDs manually.

### Export to Markdown

Convert an existing JSON export to readable markdown files — useful for analysis, searching, or feeding into other tools:

```bash
freshchat export markdown
```

Options:

```bash
freshchat export markdown --input ./my-export       # Read from a custom export directory
freshchat export markdown --output ./my-markdown     # Custom output directory
```

By default it reads from `./export/` and writes to `./export/markdown/`.

Files are named for easy browsing: `2024-03-15_anna-svensson_abc12345.md` (date, user name, short conversation ID). Each file contains a metadata header followed by the full conversation:

```markdown
# Conversation abc12345-full-uuid-here

- **User:** Anna Svensson (anna@example.com)
- **Status:** resolved
- **Assigned to:** Erik Agent
- **Group:** Support
- **Created:** 2024-03-15 09:23

---

**Anna Svensson** (2024-03-15 09:23)
Hej, jag har problem med att logga in.

**Erik Agent** (2024-03-15 09:25)
Hej Anna! Jag kollar på det direkt.
```

## Getting help

Every command supports `--help`:

```bash
freshchat --help
freshchat export conversations --help
```
