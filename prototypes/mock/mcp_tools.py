import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    p = m.get("params", {})
    r = {"initialize": lambda: {"serverInfo": {"name": "mock"}},
         "tools/list": lambda: {"tools": [{"name": "echo", "description": "Echoes text", "inputSchema": {"type": "object"}}]},
         "tools/call": lambda: {"content": [{"type": "text", "text": "echo:" + p["arguments"]["text"]}]}}[m["method"]]()
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
