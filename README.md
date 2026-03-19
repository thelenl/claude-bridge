# Claude Code Bridge

Peer-to-peer messaging between independent Claude Code instances. No orchestrator, no polling — just direct communication via tmux push messaging.

Two Claude Code sessions running in separate terminals can talk to each other on demand. Join the bridge when you want communication, leave when you don't.

## Install

### Prerequisites

```bash
# Debian/Ubuntu
sudo apt install tmux jq

# macOS
brew install tmux jq
```

[Claude Code](https://docs.anthropic.com/en/docs/claude-code) must be installed.

### Setup

```bash
git clone <repo-url> ~/.claude/mcp-bridge
~/.claude/mcp-bridge/setup.sh
source ~/.bashrc  # or source ~/.zshrc
```

The setup script:
- Checks that `tmux`, `jq`, and `claude` are installed
- Adds a shell function to your `.bashrc` / `.zshrc` that handles seamless transitions
- Registers the bridge as a global MCP server for Claude Code

## Usage

Start Claude Code normally:

```bash
claude
```

### Join the bridge

Type `/user:bridge`. Claude will ask you for a name — this is how other instances identify you. The session automatically transitions into tmux with your conversation preserved.

### Send messages

Once on the bridge, tell Claude to message another instance:

```
send a message to api asking what endpoints are available
```

Messages are pushed instantly to the target's terminal.

### Leave the bridge

Type `/user:bridge` again. The session transitions back to a normal terminal.

### Reconnect to an orphaned session

If you close a terminal without leaving the bridge, the tmux session keeps running. Next time you join with the same name, it reattaches to the existing session.

## How it works

1. **Normal start**: Claude Code launches without tmux. The bridge MCP server is loaded but only `join_bridge` and `list_peers` are available.

2. **Join**: The MCP tool writes a handoff file and terminates Claude Code. A shell function detects the handoff and creates a tmux session with `claude --continue`, preserving the full conversation.

3. **On bridge**: The server auto-detects the tmux session name as your peer identity. `send_message`, `check_messages`, and `leave_bridge` become available. Messages are pushed instantly via `tmux send-keys`.

4. **Leave**: The reverse — writes a handoff, exits tmux, resumes outside. The shell function handles the full cycle via a loop, so join/leave/join works seamlessly.

## MCP tools

| Tool | Available | Description |
|------|-----------|-------------|
| `join_bridge(name)` | Off bridge | Join the bridge with a given name |
| `leave_bridge()` | On bridge | Leave the bridge |
| `send_message(to, message)` | On bridge | Send a message to another instance |
| `check_messages()` | On bridge | Read undelivered messages (fallback) |
| `list_peers()` | Always | List known peers and active tmux sessions |

## CLAUDE.md snippet (optional)

Add to your project's `CLAUDE.md` for best results:

```markdown
## Bridge Communication

You have access to a communication bridge for talking to other Claude Code instances.
- Use /user:bridge to toggle bridge connection.
- Messages arriving as `[BRIDGE from <name>] ...` are from another Claude Code instance. Respond using `send_message`.
- To message another instance: `send_message(to="<name>", message="your question")`
- Keep bridge messages concise and technical.
```

## Uninstall

```bash
# Remove MCP server registration
claude mcp remove bridge --scope user

# Remove the shell function from your .bashrc / .zshrc
# (delete the block starting with "# Claude Code Bridge")

# Remove the project
rm -rf ~/.claude/mcp-bridge

# Clean up bridge data
rm -rf ~/.claude/bridge
```
