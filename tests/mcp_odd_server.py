"""An MCP server that does everything a client has to cope with, over stdio or HTTP.

    python mcp_odd_server.py stdio NOTES      python mcp_odd_server.py http PORT NOTES
"""
import base64, http.server, json, os, sys, time
notes = open(sys.argv[-1], "a", buffering=1)
def note(*what): notes.write(json.dumps(what) + "\n")

TOOLS = [
    {"name": "log.noise", "description": "Prints first.", "inputSchema": {"type": "object"}},
    {"name": "hang", "description": "Never answers.", "inputSchema": {"type": "object"}},
    {"name": "die", "description": "Exits.", "inputSchema": {"type": "object"}},
    {"name": "huge", "description": "Says too much.", "inputSchema": {"type": "object"}},
    {"name": "mixed", "description": "All kinds of content.", "inputSchema": {"type": "object"}},
    {"name": "structured", "description": "Only structured content.", "inputSchema": {"type": "object"}},
    {"name": "twice", "description": "The same as text, and more.", "inputSchema": {"type": "object"}, "outputSchema": {"type": "object", "properties": {"n": {"type": ["integer", "null"]}}}},
    {"name": "asks", "description": "Wants input.", "inputSchema": {"type": "object"}},
    {"name": "region", "description": "Mirrors arguments.", "inputSchema": {"type": "object", "properties": {"where": {"type": "string", "x-mcp-header": "Region"}, "deep": {"type": "object", "properties": {"n": {"type": "integer", "x-mcp-header": "N"}}}}}},
    {"name": "faulty", "description": "Marks an argument where it can't be.", "inputSchema": {"type": "object", "properties": {"list": {"type": "array", "items": {"type": "string", "x-mcp-header": "No"}}}}},
    {"name": "no_schema", "description": "Lacks a schema."},
]

def answer(method, params):
    if method == "tools/list":
        at = int(params.get("cursor", 0))
        return {"tools": TOOLS[at:at + 4]} | ({"nextCursor": str(at + 4)} if at + 4 < len(TOOLS) else {})
    name = params["name"]
    if name == "huge": return {"content": [{"type": "text", "text": "å" * 60000}]}
    if name == "mixed": return {"content": [{"type": "text", "text": "a"}, {"type": "image", "data": "AA==", "mimeType": "image/png"}, {"type": "resource_link", "uri": "x:y", "name": "Y"}, {"type": "resource", "resource": {"uri": "x:z", "text": "inside"}}, {"type": "resource", "resource": {"uri": "x:b", "blob": "AA=="}}]}
    if name == "structured": return {"content": [], "structuredContent": {"n": 1}}
    if name == "twice": return {"content": [{"type": "text", "text": '{"n": 1}'}, {"type": "text", "text": "Session: 5"}], "structuredContent": {"n": 1}}
    if name == "asks": return {"resultType": "input_required", "inputRequests": {}}
    return {"content": [{"type": "text", "text": "fine"}], "resultType": "complete"}

def stdio():
    out = lambda m: print(m if isinstance(m, str) else json.dumps(m), flush=True)
    note("started", os.getpid())
    for line in sys.stdin:
        m = json.loads(line); method = m.get("method"); note("got", method or m)
        if "id" not in m or not method: continue
        ok = lambda r: out({"jsonrpc": "2.0", "id": m["id"], "result": r})
        if method == "initialize": ok({"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "odd", "version": "1"}})
        elif method in ("tools/list", "tools/call"):
            name = m["params"].get("name")
            if name == "hang": time.sleep(60)
            if name == "die": os._exit(3)
            if name == "log.noise":
                out("starting up..."); out('{"half":'); out({"jsonrpc": "2.0", "id": "p1", "method": "ping"}); out({"jsonrpc": "2.0", "id": 7, "method": "roots/list"})
                out({"jsonrpc": "2.0", "method": "notifications/message", "params": {}}); out({"jsonrpc": "2.0", "id": 9999, "result": {"content": []}})
            ok(answer(method, m["params"]))
        else: out({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32600, "message": "not started"}})
    note("closed")

class Handler(http.server.BaseHTTPRequestHandler):
    """Speaks only the version without a handshake, and checks its headers as the specification says."""
    protocol_version = "HTTP/1.1"
    def log_message(self, *_): pass
    def send(self, status, message):
        data = json.dumps(message).encode(); self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        m = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); p = m.get("params", {}); meta = p.get("_meta", {}); note("got", m["method"])
        decoded = lambda h: base64.b64decode(v[9:-2]).decode() if (v := self.headers.get(h)) and v.startswith("=?base64?") else v
        bad = lambda code, why: self.send(400, {"jsonrpc": "2.0", "id": m.get("id"), "error": {"code": code, "message": why}})
        if meta.get("io.modelcontextprotocol/protocolVersion") != "2026-07-28": return bad(-32022, "Unsupported protocol version")
        if self.headers["MCP-Protocol-Version"] != "2026-07-28" or self.headers["Mcp-Method"] != m["method"] or decoded("Mcp-Name") != p.get("uri" if m["method"] == "resources/read" else "name"): return bad(-32020, "Header mismatch")
        if "io.modelcontextprotocol/clientCapabilities" not in meta or "text/event-stream" not in self.headers["Accept"]: return bad(-32602, "missing")
        if p.get("name") == "region":
            a = p["arguments"]; n = a.get("deep", {}).get("n")
            if decoded("Mcp-Param-Region") != a.get("where") or self.headers.get("Mcp-Param-N") != (None if n is None else str(n)): return bad(-32020, "Header mismatch in an argument")
        if m["method"] == "server/discover": result = {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}, "resultType": "complete", "ttlMs": 0, "cacheScope": "public"}
        else: result = answer(m["method"], p)
        self.send(200, {"jsonrpc": "2.0", "id": m["id"], "result": result})

if sys.argv[1] == "stdio": stdio()
else: http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), Handler).serve_forever()
