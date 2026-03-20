#!/usr/bin/env bash
# MCP Bridge setup script
# Adds the shell function to .bashrc/.zshrc and configures global MCP settings.

set -e

BRIDGE_DIR="$HOME/.claude/mcp-bridge"

# --- Check dependencies ---

echo "Checking dependencies..."

missing=0

if ! command -v tmux &>/dev/null; then
    echo "ERROR: tmux is not installed."
    echo "  Debian/Ubuntu: sudo apt install tmux"
    echo "  macOS: brew install tmux"
    missing=1
else
    echo "  tmux: $(tmux -V)"
fi

if ! command -v jq &>/dev/null; then
    echo "ERROR: jq is not installed."
    echo "  Debian/Ubuntu: sudo apt install jq"
    echo "  macOS: brew install jq"
    missing=1
else
    echo "  jq: $(jq --version)"
fi

if ! command -v claude &>/dev/null; then
    echo "ERROR: claude is not installed."
    echo "  See https://docs.anthropic.com/en/docs/claude-code"
    missing=1
else
    echo "  claude: found"
fi

if [ "$missing" -eq 1 ]; then
    echo ""
    echo "Install the missing dependencies above and re-run this script."
    exit 1
fi

echo ""

# --- Shell function ---

SHELL_FUNC='
# Claude Code Bridge — seamless tmux handoff for inter-instance messaging
claude() {
  command claude "$@"
  local cpid=$?  # capture exit, but we need PID — use glob instead
  while true; do
    # Find any handoff file for this terminal
    local handoff=""
    for f in ~/.claude/bridge/handoffs/handoff_*.json; do
      [ -f "$f" ] && handoff="$f" && break
    done
    [ -z "$handoff" ] && break
    action=$(jq -r .action "$handoff")
    if [ "$action" = "join" ]; then
      name=$(jq -r .tmux_session "$handoff")
      dir=$(jq -r .working_dir "$handoff")
      session_id=$(jq -r '.session_id // empty' "$handoff")
      rm "$handoff"
      if tmux has-session -t "$name" 2>/dev/null; then
        tmux attach -t "$name"
      elif [ -n "$session_id" ]; then
        tmux new-session -s "$name" -c "$dir" "claude --resume '$session_id'"
      else
        tmux new-session -s "$name" -c "$dir" "claude --continue"
      fi
      # After tmux exits, loop checks for leave handoff
    elif [ "$action" = "leave" ]; then
      dir=$(jq -r .working_dir "$handoff")
      session_id=$(jq -r '.session_id // empty' "$handoff")
      rm "$handoff"
      cd "$dir"
      if [ -n "$session_id" ]; then
        command claude --resume "$session_id"
      else
        command claude --continue
      fi
      # After claude exits, loop checks for another handoff
    else
      rm "$handoff"
      break
    fi
  done
}
'

add_shell_function() {
    local rc_file="$1"
    if [ -f "$rc_file" ] && grep -q "Claude Code Bridge" "$rc_file"; then
        echo "  Already in $rc_file, skipping."
        return
    fi
    echo "$SHELL_FUNC" >> "$rc_file"
    echo "  Added to $rc_file"
}

echo "Adding shell function..."
if [ -n "$BASH_VERSION" ] || [ -f "$HOME/.bashrc" ]; then
    add_shell_function "$HOME/.bashrc"
fi
if [ -f "$HOME/.zshrc" ]; then
    add_shell_function "$HOME/.zshrc"
fi

# --- Register MCP server ---

echo "Registering MCP server..."
if claude mcp list 2>/dev/null | grep -q '"bridge"'; then
    echo "  Bridge MCP server already registered, skipping."
else
    claude mcp add --transport stdio --scope user bridge -- python3 "$BRIDGE_DIR/server.py"
    echo "  Registered bridge MCP server (user scope)."
fi

echo ""
echo "Setup complete."
echo ""
echo "  1. Restart your shell or run: source ~/.bashrc"
echo "  2. Start claude and say 'join the bridge' to enable communication."
