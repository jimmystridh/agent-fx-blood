"""Checks that the documentation is true.

- The code in the guide and on the library page is code of this repository, and the guide's program does what it says.
- Links lead somewhere.
- docs/server.md has every setting that the server, the assistant and the gateway read, and no others.
- Every file that names a version of Blood names the one that workspace.blood asks for.
- docs/reference/ is what tools/reference.py makes of the source, where everything public has a comment.

    python3 tests/docs_tests.py
"""
import http.server, json, os, pathlib, re, subprocess, sys, tempfile, threading, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("FIRST_PORT", 21950))
DOCS = [ROOT / "README.md", ROOT / "SPEC.md", *sorted((ROOT / "docs").rglob("*.md")), ROOT / "prototypes/README.md", ROOT / "deploy/foundry/README.md"]
SOURCES = [f for folder in ("apps", "pkg") for f in (ROOT / folder).rglob("*.blood") if ".blood/" not in str(f)]

def squeezed(text): return re.sub(r"\s+", " ", text).strip()

def the_code_is_real():
    code = [squeezed(f.read_text()) for f in SOURCES]
    blocks = re.findall(r"```blood\n(.*?)```", (ROOT / "docs/guide.md").read_text() + (ROOT / "docs/library.md").read_text(), re.S)
    assert len(blocks) > 30
    for block in blocks:
        for piece in re.split(r"\n *// …\n", block):
            assert any(squeezed(piece) in c for c in code), f"not in any program:\n{piece}"

def anchor(heading):
    heading = re.sub(r"[`*]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)).lower()
    return re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")

def links_lead_somewhere():
    wrong = []
    for doc in DOCS:
        text = re.sub(r"```.*?```", "", doc.read_text(), flags=re.S)
        for target in re.findall(r"\]\(([^)\s]+)\)|(?:src|srcset|href)=\"([^\"]+)\"", text):
            target = target[0] or target[1]
            if re.match(r"[a-z]+:", target): continue
            path, _, part = target.partition("#")
            file = (doc.parent / path).resolve() if path else doc
            if not file.exists(): wrong.append(f"{doc.name}: {target}")
            elif part and part not in [anchor(h) for h in re.findall(r"^#+ (.*)$", file.read_text(), re.M)]: wrong.append(f"{doc.name}: no heading {target}")
    assert not wrong, "\n".join(wrong)

# Set by the platforms that the server runs on, and not by people.
GIVEN = {"K_SERVICE", "HOME", "IDENTITY_ENDPOINT", "IDENTITY_HEADER", "MSI_ENDPOINT", "MSI_SECRET", "AZURE_FEDERATED_TOKEN_FILE", "AZURE_TENANT_ID", "AZURE_CLIENT_ID"}

def every_setting_is_described():
    read = set()
    for f in SOURCES:
        if f.name.endswith("_tests.blood") or not str(f.relative_to(ROOT)).startswith(("pkg/server", "apps/assistant")): continue
        read |= set(re.findall(r'(?:setting|Env\.var)\("([A-Z][A-Z0-9_]+)"', f.read_text()))
    read = {name for name in read - GIVEN if not name.startswith("FOUNDRY_")} - {"HOSTED_AGENT", "A2A_URL"}
    read |= set(re.findall(r"\{\$([A-Z_]+)", (ROOT / "deploy/Caddyfile").read_text()))
    chapter = (ROOT / "docs/server.md").read_text().split("\n## Settings\n")[1].split("\n## ")[0]
    described = set(re.findall(r"`([A-Z][A-Z0-9_]+)`", "\n".join(line.split("|")[1] for line in chapter.splitlines() if line.startswith("| `"))))
    assert read == described, f"not described: {sorted(read - described)}, not read: {sorted(described - read)}"

def the_reference_is_up_to_date():
    done = subprocess.run([sys.executable, str(ROOT / "tools/reference.py"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr

def one_version_of_blood_is_named():
    pinned = re.search(r'toolchain: "(.+)"', (ROOT / "workspace.blood").read_text())[1]
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines()
    others = []
    for file in files:
        if not (ROOT / file).is_file() or file.endswith((".png", ".jpg", ".webp")): continue
        named = re.findall(r'(?:[Bb]lood(?:\]\([^)]*\))?(?: is pinned to |[ =-])|(?:tags|download)/v|toolchain: ")(0\.\d+\.\d+)', (ROOT / file).read_text(errors="replace"))
        others += [f"{file}: {v}" for v in sorted(set(named)) if v != pinned]
    assert not others, f"workspace.blood says {pinned}\n" + "\n".join(others)

replies, asked = [], []

class Model(http.server.BaseHTTPRequestHandler):
    """Gives the replies in order: a text, or a tool's name and arguments."""
    def log_message(self, *_): pass
    def do_POST(self):
        asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        reply = replies.pop(0)
        call = lambda name, args: {"tool_calls": [{"index": 0, "id": f"call_{len(asked)}", "function": {"name": name, "arguments": json.dumps(args)}}]}
        delta, finish = ({"content": reply}, "stop") if isinstance(reply, str) else (call(*reply), "tool_calls")
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        for d, f in ((delta, None), ({}, finish)): self.wfile.write(f"data: {json.dumps({'choices': [{'index': 0, 'delta': d, 'finish_reason': f}]})}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")

class Shop:
    def __init__(self, folder):
        self.folder, self.program = folder, str(folder / "shop")
        self.env = os.environ | {"MODEL_URL": f"http://127.0.0.1:{PORT}/v1/chat/completions", "MODEL": "scripted"}
        subprocess.run(["blood", "build", "guide.main", "--dev", "-o", self.program], cwd=ROOT, check=True, stdin=subprocess.DEVNULL, capture_output=True)
    def __call__(self, *args, typed="", script):
        replies[:] = script; asked.clear()
        done = subprocess.run([self.program, *args], cwd=self.folder, env=self.env, input=typed, capture_output=True, text=True, timeout=90)
        assert done.returncode == 0 and not replies, (done, replies)
        return done.stdout, done.stderr

def results(): return [m["content"] for m in asked[-1]["messages"] if m["role"] == "tool"]

def the_guides_agent_uses_its_tool_and_remembers(shop):
    said, seen = shop("Where is order B04?", script=[("find_order", {"number": "B04"}), "It's on its way."])
    assert said == "It's on its way.\n" and '[find_order {"number": "B04"}]' in seen and "office chair" in results()[0], (said, seen)
    shop("What did it cost?", script=["180 euros."])
    assert [m["content"] for m in asked[0]["messages"] if m["role"] == "user"] == ["Where is order B04?", "What did it cost?"]

def the_guides_agent_asks_before_a_refund(shop):
    refund = ("refund", {"number": "A17", "reason": "No plug"})
    _, seen = shop("I want my money back for A17.", typed="n\n", script=[refund, "All right, I won't."])
    assert 'refund {"number": "A17", "reason": "No plug"}\nIs that all right? [y/N]' in seen and "Paid back" not in results()[-1], (seen, results())
    shop("Please do.", typed="y\n", script=[refund, "Done."])
    assert results()[-1] == "Paid back 49 euros for the desk lamp: No plug", results()

def the_guides_letter_goes_through_its_steps(shop):
    script = ['{"number": "A17", "problem": "The plug is missing."}', "Dear Ada, a plug is on its way."]
    said, seen = shop("letter", typed="y\n", script=script)
    assert said == "\nDear Ada, a plug is on its way.\n" and "[read]\n[look up]\n[write]\n" in seen and "Send this?\n\nDear Ada" in seen and "desk lamp" in json.dumps(asked[1]), (said, seen)
    said, _ = shop("letter", "Where is it? Bo", typed="n\n", script=['{"number": "", "problem": "Something is missing."}', "Which order is it?"])
    assert "Not sent." in said and "There is no order" in json.dumps(asked[1]), said

def the_guides_agent_uses_an_mcp_server(shop):
    said, seen = shop("clock", script=[("clock_get_current_time", {"timezone": "Asia/Tokyo"}), "It's late."])
    assert said == "It's late.\n" and "Asia/Tokyo" in results()[0] and "datetime" in results()[0], (said, seen, results())

def the_guides_agent_runs_on_a_server(shop):
    url = f"http://127.0.0.1:{PORT + 1}"
    def call(path, body=None):
        request = urllib.request.Request(url + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as r: return r.read().decode()
    env = shop.env | {"DEV_USER": "you@example.com", "DATABASE_FILE": "agents.db", "SERVER_PORT": str(PORT + 1)}
    server = subprocess.Popen([shop.program, "serve"], cwd=shop.folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        for _ in range(150):
            try: call("/health"); break
            except OSError: time.sleep(0.2)
        assert "<title>" in call("/") and json.loads(call("/v1/me"))["agents"][0]["name"] == "Order desk"
        session = json.loads(call("/v1/sessions", {}))["id"]
        replies[:] = [("find_order", {"number": "A17"}), "It came on Monday."]
        events = call(f"/v1/sessions/{session}/runs", {"agent": "Order desk", "input": "Where is A17?"})
        assert "tool.finished" in events and "desk lamp" in events and "It came on Monday." in events, events
    finally: server.terminate(); server.wait(20)

if __name__ == "__main__":
    failed = 0
    def tried(check, *args):
        global failed
        name = check.__name__.replace("_", " ")
        try: check(*args); print("ok  ", name, flush=True)
        except Exception as e: failed += 1; print("FAIL", name, f"{type(e).__name__}: {e}"[:3000], flush=True)
    for check in (the_code_is_real, links_lead_somewhere, every_setting_is_described, one_version_of_blood_is_named, the_reference_is_up_to_date): tried(check)
    http.server.ThreadingHTTPServer.daemon_threads = True
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Model).serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as folder:
        shop = Shop(pathlib.Path(folder))
        for check in (the_guides_agent_uses_its_tool_and_remembers, the_guides_agent_asks_before_a_refund, the_guides_letter_goes_through_its_steps, the_guides_agent_uses_an_mcp_server, the_guides_agent_runs_on_a_server): tried(check, shop)
    sys.exit(failed != 0)
