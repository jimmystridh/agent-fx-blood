import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        tool = [m for m in body["messages"] if m["role"] == "tool"]
        if tool: deltas = [{"content": w} for w in ("It is ", tool[-1]["content"], ".")]
        else: deltas = [{"content": "Checking. "}, {"tool_calls": [{"id": "c1", "name": "get_weather", "arguments": "{\"city\":\"Oslo\"}"}]}]
        self.send_response(200); self.send_header("content-type", "text/event-stream")
        self.send_header("transfer-encoding", "chunked"); self.end_headers()
        def w(s):
            b = s.encode(); self.wfile.write(b"%x\r\n%s\r\n" % (len(b), b)); self.wfile.flush()
        for d in deltas: w("data: " + json.dumps(d) + "\n\n"); time.sleep(0.15)
        w("data: [DONE]\n\n"); self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
s = HTTPServer(("127.0.0.1", int(sys.argv[1])), H); s.timeout = 1
end = time.time() + 900
while time.time() < end: s.handle_request()
