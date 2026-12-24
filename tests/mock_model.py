"""A Chat Completions server that does what the user's message tells it to.

It also serves the public keys for the test sign-in tokens.

"say WORDS" streams the words, 20 a second. "text JSON" streams a JSON string as it is, a few
letters at a time. "big N" streams N KiB of text. "tools JSON" asks for the listed tool calls, then says "done"; as an object with
"say" and "calls" it says something before the calls. "flow JSON" answers with the JSON if the answer has to follow a schema, and otherwise repeats
its instructions. "rounds JSON" goes through a list, one item for each reply: a text to say, or a list of tool calls.
`$REF1` in it is the first reference to hidden content in the request. "status N" fails with that HTTP status. "cut" ends the stream early.

It is an embedding model too, in Google's format and in OpenAI's: texts mean the same if they are about
the same of `SUBJECTS`. It can't read a text with "indigestible", and is out of order while `embedding_status` says so.
"""
import base64, http.server, json, pathlib, random, re, sys, threading, time

SUBJECTS = {"stay": ["hotell", "accommodation"], "food": ["mat", "eat"], "dogs": ["hund", "puppy"]}
embedded = []
embedding_status = 200

def embedding(text, size):
    numbers = lambda seed: [random.Random(f"{seed} {i}").uniform(-1, 1) for i in range(size)]
    about = [name for name, words in SUBJECTS.items() if any(w in text.lower() for w in words)] or [text]
    return [sum(ns) for ns in zip(*[numbers(a) for a in about], [n / 4 for n in numbers(text)])]

requests = []
key_fetches = []
iap_keys = json.loads((pathlib.Path(__file__).parent / "iap_tokens.json").read_text())["keys"]

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_): pass

    def do_GET(self):
        key_fetches.append(self.path)
        body = json.dumps(iap_keys).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def chunk(self, delta, finish=None, usage=None):
        event = {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]} | ({"usage": usage} if usage else {})
        data = f"data: {json.dumps(event)}\n\n".encode()
        self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data)); self.wfile.flush()

    def embed(self, request):
        google = "requests" in request
        texts = [r["content"]["parts"][0]["text"] for r in request["requests"]] if google else request["input"]
        embedded.append(texts)
        status = 400 if any("indigestible" in t for t in texts) else embedding_status
        all = [embedding(t.rpartition(": ")[2] if google else t, request["requests"][i]["outputDimensionality"] if google else request["dimensions"]) for i, t in enumerate(texts)]
        answer = {"error": {"message": "mock failure"}} if status != 200 else {"embeddings": [{"values": v} for v in all]} if google else {"data": [{"index": i, "embedding": v} for i, v in reversed(list(enumerate(all)))]}
        body = json.dumps(answer).encode()
        self.send_response(status); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "embed" in self.path.lower(): return self.embed(request)
        requests.append(request)
        messages = request["messages"]
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user" and not str(m["content"]).startswith("[Note from the application"))
        said = messages[last_user]["content"]
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        if isinstance(said, list):
            files = [p for p in said if p["type"] != "text"]
            said = " ".join(p["text"] for p in said if p["type"] == "text") or "text " + json.dumps(f"{len(files)} files")
            if system == "read": said = "text " + json.dumps(base64.b64decode(files[0]["file"]["file_data"].partition("base64,")[2]).decode().partition("\n")[2])
        if system.startswith("Below is the beginning"): said = "text " + json.dumps(f"summary of {said.count('User: ')} questions")
        order, _, rest = said.partition(" ")
        if order == "rounds":
            for i, ref in enumerate(re.findall(r'\\"hidden\\":\\"(var_[0-9a-f]{16})', json.dumps([m for m in messages if m["role"] == "tool"]))): rest = rest.replace(f"$REF{i + 1}", ref)
            now = json.loads(rest)[sum(1 for m in messages[last_user:] if m["role"] == "assistant")]
            order, rest = ("text", json.dumps(now)) if isinstance(now, str) else ("calls", json.dumps(now))
        if order == "status":
            body = json.dumps({"error": {"message": "mock failure"}}).encode()
            self.send_response(int(rest)); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            return
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
        usage = {"prompt_tokens": 10, "completion_tokens": 5}
        try:
            if order == "calls" or order == "tools" and last_user == len(messages) - 1:
                asked = json.loads(rest)
                if isinstance(asked, dict): self.chunk({"content": asked["say"]}); time.sleep(asked.get("pause", 0)); asked = asked["calls"]
                for i, (name, args) in enumerate(asked):
                    self.chunk({"tool_calls": [{"index": i, "id": f"call_{len(requests)}_{i}", "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)}, "extra_content": {"google": {"thought_signature": f"sig{i}"}}}]})
                self.chunk({}, "tool_calls", usage)
            elif order == "tools":
                self.chunk({"content": "done"}); self.chunk({}, "stop", usage)
            elif order == "text":
                whole = json.loads(rest)
                for i in range(0, len(whole), 7): self.chunk({"content": whole[i:i + 7]}); time.sleep(0.005)
                self.chunk({}, "stop", usage)
            elif order == "big":
                for _ in range(int(rest)): self.chunk({"content": "1234567 " * 128})
                self.chunk({}, "stop", usage)
            elif order == "flow":
                self.chunk({"content": rest if "response_format" in request else f"notes: {system}"}); self.chunk({}, "stop", usage)
            else:
                for word in rest.split():
                    self.chunk({"content": word + " "}); time.sleep(0.05)
                if order != "cut": self.chunk({}, "stop", usage)
            self.wfile.write(b"0\r\n\r\n")
        except OSError: pass
        self.close_connection = True

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256

def start(port):
    server = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

if __name__ == "__main__":
    start(int(sys.argv[1])); threading.Event().wait()
