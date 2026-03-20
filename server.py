#!/usr/bin/env python3
"""
MCP Bridge Server — push-based messaging between Claude Code instances via tmux.

Usage: python3 server.py

Each Claude Code instance runs its own copy. When inside a tmux session,
the server auto-detects the session name as its peer identity. When not
in tmux, only join_bridge and list_peers are available.

Messages are stored in ~/.claude/bridge/messages/ and delivered
instantly via tmux send-keys.
"""

import json
import signal
import sys
import os
import time
import subprocess
from pathlib import Path

BRIDGE_DIR = Path.home() / ".claude" / "bridge"
MESSAGES_DIR = BRIDGE_DIR / "messages"
HANDOFF_DIR = BRIDGE_DIR / "handoffs"
SESSIONS_DIR = BRIDGE_DIR / "sessions"


def ensure_dirs():
    MESSAGES_DIR.mkdir(parents=True, exist_ok=True)
    HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)


def is_on_bridge():
    """Check if we're running inside a tmux session."""
    return "TMUX" in os.environ


def get_peer_name():
    """Get our peer name from the tmux session name."""
    if not is_on_bridge():
        return None
    try:
        result = subprocess.run(
            ["tmux", "display-message", "-p", "#S"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


def tmux_available():
    """Check if tmux is installed."""
    try:
        result = subprocess.run(
            ["tmux", "-V"], capture_output=True, text=True, timeout=5
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False
    except Exception:
        return False


def auto_name():
    """Generate a bridge name from the current working directory."""
    name = os.path.basename(os.getcwd())
    # Check if tmux session with this name already exists
    try:
        result = subprocess.run(
            ["tmux", "has-session", "-t", name],
            capture_output=True,
            timeout=5,
        )
        if result.returncode == 0:
            # Name taken, add a suffix
            for i in range(2, 100):
                candidate = f"{name}-{i}"
                result = subprocess.run(
                    ["tmux", "has-session", "-t", candidate],
                    capture_output=True,
                    timeout=5,
                )
                if result.returncode != 0:
                    return candidate
    except Exception:
        pass
    return name


def _kill_parent():
    """Send SIGTERM to the parent Claude Code process to trigger a clean exit."""
    ppid = os.getppid()
    try:
        os.kill(ppid, signal.SIGTERM)
    except OSError:
        pass


def get_session_id():
    """Read the Claude Code session ID from the session file before killing the parent."""
    ppid = os.getppid()
    session_file = Path.home() / ".claude" / "sessions" / f"{ppid}.json"
    try:
        data = json.loads(session_file.read_text())
        if data.get("pid") == ppid and data.get("sessionId"):
            return data["sessionId"]
    except (OSError, json.JSONDecodeError, KeyError):
        pass
    return None


# --- Bridge operations ---


def join_bridge(name=None):
    """Prepare handoff file for joining the bridge."""
    if is_on_bridge():
        return "Already on the bridge as '{}'.".format(get_peer_name())

    if not tmux_available():
        return "Error: tmux is not installed. Install it with your package manager."

    if not name:
        name = auto_name()

    # Validate name (tmux session names can't contain dots or colons)
    if "." in name or ":" in name:
        return "Error: bridge name cannot contain '.' or ':' characters."

    ensure_dirs()
    session_id = get_session_id()
    shell_pid = os.environ.get("BRIDGE_SHELL_PID", str(os.getppid()))
    handoff = {
        "action": "join",
        "tmux_session": name,
        "working_dir": os.getcwd(),
        "session_id": session_id,
    }
    handoff_file = HANDOFF_DIR / f"handoff_{shell_pid}.json"
    handoff_file.write_text(json.dumps(handoff, indent=2))

    # Persist session ID keyed by tmux session name so leave_bridge can
    # retrieve it reliably instead of depending on the PID-based lookup.
    if session_id:
        (SESSIONS_DIR / f"{name}.id").write_text(session_id)

    # Kill parent Claude Code process to trigger the shell function handoff
    _kill_parent()
    return f"Bridge session '{name}' prepared. Transitioning now."


def leave_bridge():
    """Prepare handoff file for leaving the bridge."""
    if not is_on_bridge():
        return "Not on the bridge."

    # Check if we're the last one on the bridge — if so, clean up messages
    my_name = get_peer_name()
    other_sessions = set()
    try:
        result = subprocess.run(
            ["tmux", "list-sessions", "-F", "#{session_name}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            for session in result.stdout.strip().split("\n"):
                session = session.strip()
                if session and session != my_name:
                    other_sessions.add(session)
    except Exception:
        pass

    if not other_sessions:
        # Last one out — clean up message history
        for f in MESSAGES_DIR.glob("*.json"):
            try:
                f.unlink()
            except OSError:
                pass

    ensure_dirs()
    # Prefer the session ID saved at join time (keyed by tmux session name)
    # over the PID-based lookup, which is unreliable with multiple instances.
    session_file = SESSIONS_DIR / f"{my_name}.id"
    session_id = None
    try:
        session_id = session_file.read_text().strip() or None
    except OSError:
        pass
    if not session_id:
        session_id = get_session_id()

    shell_pid = os.environ.get("BRIDGE_SHELL_PID", str(os.getppid()))
    handoff = {
        "action": "leave",
        "working_dir": os.getcwd(),
        "session_id": session_id,
    }
    handoff_file = HANDOFF_DIR / f"handoff_{shell_pid}.json"
    handoff_file.write_text(json.dumps(handoff, indent=2))

    # Clean up the stored session ID
    try:
        session_file.unlink()
    except OSError:
        pass

    # Kill parent Claude Code process to trigger the shell function handoff
    _kill_parent()
    return "Leaving the bridge. Transitioning now."


def send_message(to, message):
    """Store message on disk and push to target via tmux."""
    if not is_on_bridge():
        return "Not on the bridge. Use join_bridge first."

    peer_name = get_peer_name()
    if not peer_name:
        return "Error: could not determine peer name."

    ensure_dirs()
    msg_id = f"{int(time.time() * 1000)}_{peer_name}"
    msg = {
        "id": msg_id,
        "from": peer_name,
        "to": to,
        "message": message,
        "timestamp": time.time(),
        "delivered": False,
    }

    # Atomic write
    tmp_path = MESSAGES_DIR / f".tmp_{msg_id}.json"
    final_path = MESSAGES_DIR / f"{msg_id}.json"
    tmp_path.write_text(json.dumps(msg, indent=2))
    tmp_path.rename(final_path)

    # Push via tmux
    tmux_ok = push_via_tmux(to, peer_name, message)

    if tmux_ok:
        msg["delivered"] = True
        final_path.write_text(json.dumps(msg, indent=2))
        return f"Message sent to '{to}' and pushed to their terminal (id: {msg_id})."
    else:
        return (
            f"Message stored on disk (id: {msg_id}) but tmux session '{to}' "
            "was not found. It will be available when they run check_messages."
        )


def push_via_tmux(target_session, sender, message):
    """Inject message into target Claude Code's tmux session."""
    flat = message.replace("\n", " | ").replace("\r", "")
    notification = f"[BRIDGE from {sender}] {flat}"

    try:
        result = subprocess.run(
            ["tmux", "has-session", "-t", target_session],
            capture_output=True,
            timeout=5,
        )
        if result.returncode != 0:
            return False

        # Temporarily disable assume-paste-time so tmux doesn't wrap
        # rapid send-keys input in bracketed paste sequences, which
        # causes Claude Code to show the message as "pasted text"
        # requiring manual Enter to submit.
        subprocess.run(
            ["tmux", "set-option", "-t", target_session,
             "assume-paste-time", "0"],
            capture_output=True,
            timeout=5,
        )
        subprocess.run(
            ["tmux", "send-keys", "-t", target_session, "-l", notification],
            capture_output=True,
            timeout=5,
        )
        time.sleep(0.2)
        subprocess.run(
            ["tmux", "send-keys", "-t", target_session, "Enter"],
            capture_output=True,
            timeout=5,
        )
        # Restore default assume-paste-time
        subprocess.run(
            ["tmux", "set-option", "-t", target_session, "-u",
             "assume-paste-time"],
            capture_output=True,
            timeout=5,
        )
        return True
    except Exception:
        return False


def check_messages(include_delivered=False):
    """Read messages addressed to this peer."""
    if not is_on_bridge():
        return "Not on the bridge. Use join_bridge first."

    peer_name = get_peer_name()
    if not peer_name:
        return "Error: could not determine peer name."

    ensure_dirs()
    messages = []
    for f in sorted(MESSAGES_DIR.glob("*.json")):
        if f.name.startswith(".tmp_"):
            continue
        try:
            msg = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if msg.get("to") == peer_name:
            if include_delivered or not msg.get("delivered"):
                messages.append(msg)
                msg["delivered"] = True
                try:
                    f.write_text(json.dumps(msg, indent=2))
                except OSError:
                    pass

    if messages:
        return json.dumps(messages, indent=2)
    return "No new messages."


def list_peers():
    """List active bridge peers (other tmux sessions)."""
    peers = set()
    try:
        result = subprocess.run(
            ["tmux", "list-sessions", "-F", "#{session_name}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            for session in result.stdout.strip().split("\n"):
                session = session.strip()
                if session:
                    peers.add(session)
    except Exception:
        pass

    my_name = get_peer_name()
    if my_name:
        peers.discard(my_name)

    if peers:
        return f"Active peers: {', '.join(sorted(peers))}"
    return "No active peers found. Other instances need to join the bridge first."


# ---------------------------------------------------------------------------
# MCP JSON-RPC 2.0 protocol handler (newline-delimited stdio)
# ---------------------------------------------------------------------------


def get_tools():
    """Return available tools based on bridge status."""
    on_bridge = is_on_bridge()
    peer_name = get_peer_name() if on_bridge else None

    tools = []

    if not on_bridge:
        tools.append({
            "name": "join_bridge",
            "description": (
                "Join the communication bridge for peer-to-peer messaging with other Claude Code instances. "
                "This will automatically transition the session into tmux. "
                "The session resumes seamlessly with bridge communication enabled."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": (
                            "Name for this instance on the bridge. "
                            "This is how other agents will identify and address this instance. "
                            "You MUST ask the user what name they want before calling this tool."
                        ),
                    },
                },
                "required": ["name"],
            },
        })
    else:
        tools.append({
            "name": "leave_bridge",
            "description": (
                f"Leave the communication bridge (currently connected as '{peer_name}'). "
                "This will automatically transition the session out of tmux. "
                "The session resumes seamlessly without bridge messaging."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {},
            },
        })

        tools.append({
            "name": "send_message",
            "description": (
                f"Send a message to another Claude Code instance. You are '{peer_name}'. "
                "The message is pushed to their terminal immediately via tmux.\n"
                "\n"
                "COMPOSITION RULES (TIMF v0.2) — follow these when writing message content:\n"
                "Core prefixes: REQ: RSP: FYI: ACK NACK Q: A: DELTA: ERR:\n"
                "Coordination prefixes: SYNC: INTENT: PLAN: HANDOFF: ABORT:\n"
                "Modifiers (compose with any prefix): RE:topic, URGENT:\n"
                "\n"
                "Rules:\n"
                "- Start every message with a prefix that signals intent. No prefix? Receiver treats it as FYI:.\n"
                "- No greetings, sign-offs, or filler. No echoing — unless you're acting on an interpretation and wrong would be costly.\n"
                "- Bullets over prose. One concern per message (related items may bundle with clear bullet separation).\n"
                "- Minimize total exchange tokens (not per-message). A longer message that prevents volleys is better.\n"
                "- SYNC: expects ACK or corrections. INTENT: includes a timeout window (default ~2min). HANDOFF: expects ACK. ABORT: receiver should assess impact.\n"
                "- Confidence levels are data ('70% race condition') — vague hedging ('I think maybe') is filler.\n"
                "- Hard limit: 10,000 chars per message.\n"
                "- Full guide: ~/.claude/mcp-bridge/bridge-agent-composition-guide.md"
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "to": {
                        "type": "string",
                        "description": "Peer name (their bridge name / tmux session name)",
                    },
                    "message": {
                        "type": "string",
                        "description": "Message content",
                    },
                },
                "required": ["to", "message"],
            },
        })

        tools.append({
            "name": "check_messages",
            "description": (
                f"Check for unread messages addressed to '{peer_name}'. "
                "Do NOT call this tool unless the user explicitly asks you to. "
                "Messages are delivered automatically via tmux push — "
                "this tool exists only as a manual fallback for missed messages."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "include_delivered": {
                        "type": "boolean",
                        "description": "Include already-delivered messages",
                        "default": False,
                    },
                },
            },
        })

    tools.append({
        "name": "list_peers",
        "description": (
            "List known peers from message history and active tmux sessions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    })

    return tools


def handle_request(request):
    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params", {})

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mcp-bridge", "version": "2.0.0"},
            },
        }

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": get_tools()},
        }

    if method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments", {})

        try:
            if tool_name == "join_bridge":
                result_text = join_bridge(args.get("name"))
            elif tool_name == "leave_bridge":
                result_text = leave_bridge()
            elif tool_name == "send_message":
                result_text = send_message(args["to"], args["message"])
            elif tool_name == "check_messages":
                result_text = check_messages(args.get("include_delivered", False))
            elif tool_name == "list_peers":
                result_text = list_peers()
            else:
                result_text = f"Unknown tool: {tool_name}"

            is_error = result_text.startswith("Error:") or result_text.startswith("Not on the bridge")

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": result_text}],
                    **({"isError": True} if is_error else {}),
                },
            }

        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {e}"}],
                    "isError": True,
                },
            }

    # Unknown method
    if req_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return None


def main():
    ensure_dirs()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle_request(request)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
