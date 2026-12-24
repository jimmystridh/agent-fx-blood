#!/usr/bin/env python3
"""Says and does the least that `pkg/claude_code` needs from Claude Code, for machines that don't have it.

The lines are as version 2.1.358 writes them, with only the fields that matter here. The tests run against
the real program wherever it is installed.
"""
import json, os, pathlib, subprocess, sys, urllib.error, urllib.request, uuid

options = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
sessions = pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"]) / "sessions"
session = options.get("resume") or str(uuid.uuid4())
kept = sessions / f"{session}.json"

def say(kind, **more): print(json.dumps({"type": kind, "session_id": session} | more), flush=True)
def of_conversation(kind, **more): say(kind, parent_tool_use_id=None, **more)
def fail(**more): say("result", subtype="error_during_execution", is_error=True, **more); sys.exit(1)

heard = []
def hear(): return json.loads(sys.stdin.readline() or sys.exit(0))

def ask(request):
    """What the program that started this answers."""
    name = str(uuid.uuid4())
    print(json.dumps({"type": "control_request", "request_id": name, "request": request}), flush=True)
    while True:
        line = hear()
        if line["type"] == "control_response" and line["response"]["request_id"] == name: return line["response"]["response"]
        heard.append(line)

def own(method, params=None, number=0): return ask({"subtype": "mcp_message", "server_name": "own", "message": {"jsonrpc": "2.0", "id": number, "method": method} | ({"params": params} if params else {})})["mcp_response"]["result"]

def model(messages, tools):
    """Passes on the model's answer as it comes, and returns its content."""
    say("system", subtype="status", status="requesting")
    body = json.dumps({"model": options.get("model"), "max_tokens": 1000, "stream": True, "messages": messages, "tools": tools}).encode()
    request = urllib.request.Request(os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages", body, {"Content-Type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"]})
    try: reply = urllib.request.urlopen(request)
    except urllib.error.HTTPError as e:
        say("system", subtype="api_retry", attempt=1, max_retries=10, error_status=e.code)
        fail(api_error_status=e.code, errors=[str(e)])
    content = []
    for line in reply:
        if not line.startswith(b"data: "): continue
        event = json.loads(line[6:]); of_conversation("stream_event", event=event)
        if event["type"] == "message_start": message = event["message"]
        if event["type"] == "content_block_start": content.append(dict(event["content_block"])); pieces = ""
        if event["type"] == "content_block_delta": pieces += event["delta"].get("text", "") + event["delta"].get("partial_json", "")
        if event["type"] == "content_block_stop":
            content[-1]["text" if content[-1]["type"] == "text" else "input"] = pieces if content[-1]["type"] == "text" else json.loads(pieces)
            of_conversation("assistant", message=message | {"content": [content[-1]]})
    return content

def use(call):
    name, given = call["name"], call["input"]
    allowed = ask({"subtype": "can_use_tool", "tool_name": name, "input": given, "tool_use_id": call["id"]})
    if allowed["behavior"] != "allow": return allowed["message"], True
    given = allowed["updatedInput"]
    if name.startswith("mcp__own__"):
        answer = own("tools/call", {"name": name.removeprefix("mcp__own__"), "arguments": given, "_meta": {"claudecode/toolUseId": call["id"]}}, 2)
        return answer["content"], answer.get("isError", False)
    if name == "AskUserQuestion": return "The user answered: " + ", ".join(f'"{q}"="{a}"' for q, a in given["answers"].items()), False
    done = subprocess.run(given["command"], shell=True, capture_output=True, text=True)
    return done.stdout + done.stderr, done.returncode != 0

if "resume" in options and not kept.exists(): fail(startup_failure_reason="resume_target_not_found", errors=[f"No conversation found with session ID: {session}"])
messages = json.loads(kept.read_text()) if "resume" in options else []
tools = None
while True:
    line = heard.pop(0) if heard else hear()
    if line["type"] == "control_request":
        own("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "claude-code", "version": "2.1.358"}})
        print(json.dumps({"type": "control_response", "response": {"subtype": "success", "request_id": line["request_id"], "response": {"commands": []}}}), flush=True)
        ask({"subtype": "mcp_message", "server_name": "own", "message": {"jsonrpc": "2.0", "method": "notifications/initialized"}})
        tools = [{"name": f"mcp__own__{t['name']}", "input_schema": t["inputSchema"]} for t in own("tools/list", number=1)["tools"]]
    if line["type"] != "user": continue
    say("system", subtype="init", cwd=os.getcwd())
    messages.append(line["message"])
    while True:
        content = model(messages, tools)
        messages.append({"role": "assistant", "content": content})
        calls = [c for c in content if c["type"] == "tool_use"]
        for c in calls:
            answer, is_error = use(c)
            result = {"type": "tool_result", "tool_use_id": c["id"], "content": answer, "is_error": is_error}
            if messages[-1]["role"] == "assistant": messages.append({"role": "user", "content": []})
            messages[-1]["content"].append(result)
            of_conversation("user", message={"role": "user", "content": [result]})
        sessions.mkdir(parents=True, exist_ok=True); kept.write_text(json.dumps(messages))
        if not calls: break
    say("result", subtype="success", is_error=False, result="".join(c.get("text", "") for c in content))
