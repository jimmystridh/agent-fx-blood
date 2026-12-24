"""Uses MCP servers through a real worker: the official SDK, old and new, and one that misbehaves.

    python3 tests/mcp_tests.py PATH_TO_TESTBED
"""
import concurrent.futures, http.server, json, os, pathlib, shutil, signal, socket, subprocess, sys, tempfile, threading, time
import mock_model
from worker import work

HERE = pathlib.Path(__file__).parent.resolve()
FOLDER = pathlib.Path(tempfile.mkdtemp(prefix="mcp-tests-"))
MODEL_PORT = 19480
UV = shutil.which("uv")

def sdk(version, *args): return [UV, "run", "--quiet", "--with", f"mcp{version}", "python", "-I", str(HERE / "mcp_sdk_server.py"), *args]
def odd(*args): return [sys.executable, "-I", str(HERE / "mcp_odd_server.py"), *args]
def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]

class Listening:
    def __init__(self, command, port):
        self.port = port
        self.process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        until = time.monotonic() + 40
        while True:
            try: socket.create_connection(("127.0.0.1", port), 1).close(); return
            except OSError:
                if time.monotonic() > until or self.process.poll() is not None: raise
                time.sleep(0.1)
    def __enter__(self): return self
    def __exit__(self, *_):
        os.killpg(self.process.pid, signal.SIGKILL); self.process.wait()
        # uv's child, which has the port, may take a moment longer to go.
        until = time.monotonic() + 5
        while time.monotonic() < until:
            try: socket.create_connection(("127.0.0.1", self.port), 1).close(); time.sleep(0.02)
            except OSError: return

def run(name, calls, **server):
    """The results of the calls, the tools the model was offered, how the run ended, and its error output."""
    server.setdefault("cache_folder", str(FOLDER / name))
    server.setdefault("start_ms", 30000)
    question = f"tools {json.dumps(calls)}"
    marker = f"{name}-{time.monotonic_ns()}"
    job = {"agent": "mcp", "caller": {"id": "1", "email": "a@example.com"}, "history": [{"role": "user", "parts": [{"Text": {"text": marker}}]}, {"role": "assistant", "parts": [{"Text": {"text": "ok"}}]}], "progress": {"added": [{"role": "user", "parts": [{"Text": {"text": question}}]}], "started": [], "results": []}}
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "SECRET": "not for servers", "MODEL_URL": f"http://127.0.0.1:{MODEL_PORT}/", "MCP_SERVER": json.dumps(server)}
    lines, status, errors = work(sys.argv[1], job, env, 80)
    results = [l["Happened"]["event"]["ToolFinished"] for l in lines if isinstance(l, dict) and "ToolFinished" in l.get("Happened", {}).get("event", {})]
    results.sort(key=lambda r: int(r["id"].rpartition("_")[2]))  # Calls that only read run side by side.
    asked = next((r for r in mock_model.requests if any(m["content"] == marker for m in r["messages"])), {})
    return [(r["content"], r["is_error"]) for r in results], {t["function"]["name"]: t["function"] for t in asked.get("tools", [])}, lines[-1] if lines else status, errors

MORE = [["tried_review", {"code": "a = 1\n", "tone": 3}], ["tried_review", {}], ["tried_list_resources", {}], ["tried_list_resources", {"containing": "ANY"}], ["tried_read_resource", {"uri": "note://first"}],
        ["tried_read_resource", {"uri": "note://by-name/bob"}], ["tried_read_resource", {"uri": "note://picture"}], ["tried_read_resource", {"uri": "note://nothing"}], ["tried_add", {"a": 1, "b": 1}]]
def prompts_and_resources_work(name, **server):
    results, tools, end, err = run(name, MORE, with_prompts=True, with_resources=True, **server)
    assert end == "Finished" and set(tools) == {f"tried_{n}" for n in ("add", "echo", "broken", "surroundings", "review", "list_resources", "read_resource")}, (end, err, set(tools))
    assert tools["tried_review"]["parameters"]["required"] == ["code"] and set(tools["tried_review"]["parameters"]["properties"]) == {"code", "tone"} and "Reviews code." in tools["tried_review"]["description"], tools["tried_review"]
    assert results[0] == ("Review this in a 3 tone: a = 1\n", False) and results[1][1], results
    lines = results[2][0].split("\n"); assert len(lines) == 3 and "note://first – first: The first note" in lines and "note://by-name/{name} – by_name: Any note" in lines, lines
    assert results[3][0] == "note://by-name/{name} – by_name: Any note" and results[4] == ("Remember the milk", False) and results[5] == ("A note about bob", False), results
    assert results[6] == ("[file note://picture, not shown]", False) and results[7][1] and results[8] == ("2", False), results
def prompts_and_resources_of_a_new_program(): prompts_and_resources_work("more_new", command=sdk(">=2", "stdio"))
def prompts_and_resources_of_an_old_program(): prompts_and_resources_work("more_old", command=sdk("<2", "stdio"))
def prompts_and_resources_over_http():
    for name, version in (("more_new_http", ">=2"), ("more_old_http", "<2")):
        port = free_port()
        with Listening(sdk(version, "http", str(port)), port): prompts_and_resources_work(name, url=f"http://127.0.0.1:{port}/mcp")
def a_server_may_lack_prompts_and_resources():
    _, tools, end, err = run("lacks", [], command=[sys.executable, "-I", "-c", """
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    known = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "x", "version": "1"}}, "tools/list": {"tools": [{"name": "one", "inputSchema": {"type": "object"}}]}}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"]} | ({"result": known[m["method"]]} if m["method"] in known else {"error": {"code": -32601, "message": "Method not found"}})), flush=True)
"""], with_prompts=True)
    assert end == "Finished" and set(tools) == {"tried_one"}, (end, err, set(tools))

CALLS = [["tried_add", {"a": 2, "b": 3}], ["tried_echo", {"text": 'Åsa "✓"\n\\'}], ["tried_broken", {}], ["tried_nothing", {}], ["tried_add", {"a": "x", "b": 1}]]
def as_the_sdk_does(name, **server):
    results, tools, end, err = run(name, CALLS, **server)
    assert end == "Finished", (end, err)
    assert set(tools) == {"tried_add", "tried_echo", "tried_broken", "tried_surroundings"} and tools["tried_add"]["description"] == "Adds two numbers.", tools
    assert tools["tried_add"]["parameters"]["required"] == ["a", "b"]
    assert results[0] == ("5", False) and results[1] == ('Åsa "✓"\n\\', False), results
    assert results[2][1] and "broke" in results[2][0] or "broken" in results[2][0], results
    assert results[3] == ("There is no tool named tried_nothing.", True) and results[4][1], results

def new_sdk_as_a_program(): as_the_sdk_does("new_program", command=sdk(">=2", "stdio"))
def old_sdk_as_a_program(): as_the_sdk_does("old_program", command=sdk("<2", "stdio"))

def over_http(name, version, *options):
    port = free_port()
    with Listening(sdk(version, "http", str(port), *options), port): as_the_sdk_does(name, url=f"http://127.0.0.1:{port}/mcp")
def new_sdk_over_http(): over_http("new_http", ">=2")
def new_sdk_over_http_with_json(): over_http("new_http_json", ">=2", "json")
def old_sdk_over_http_with_sessions(): over_http("old_http", "<2")
def old_sdk_over_http_without_sessions(): over_http("old_http_stateless", "<2", "json", "stateless")

def programs_get_only_the_given_environment():
    results, *_ = run("surroundings", [["tried_surroundings", {}]], command=[shutil.which("env"), f"HOME={os.environ['HOME']}", f"PATH={os.environ['PATH']}"] + sdk(">=2", "stdio"))
    seen = set(results[0][0].split(","))
    assert "GIVEN" in seen and "SECRET" not in seen and "MODEL_URL" not in seen, seen

def an_expired_session_is_replaced():
    port, folder = free_port(), str(FOLDER / "expired")
    command, url = sdk("<2", "http", str(port)), f"http://127.0.0.1:{port}/mcp"
    with Listening(command, port): first, *_ = run("expired", CALLS[:1], url=url, cache_folder=folder)
    with Listening(command, port): second, *_ = run("expired", CALLS[:1] * 2, url=url, cache_folder=folder)
    assert first == [("5", False)] and second == first * 2, (first, second)
    asked = [["tried_list_resources", {}], ["tried_add", {"a": 2, "b": 3}]]
    with Listening(command, port): before, *_ = run("expired_more", asked, url=url, cache_folder=folder, with_resources=True)
    with Listening(command, port): after, *_ = run("expired_more", asked, url=url, cache_folder=folder, with_resources=True)
    assert "note://" in before[0][0] and after == before, (before, after)

def noted(path): return [json.loads(l) for l in path.read_text().splitlines()]

def odd_program():
    path = FOLDER / "odd.notes"
    results, tools, end, err = run("odd", [["tried_log_noise", {}], ["tried_huge", {}], ["tried_mixed", {}], ["tried_structured", {}], ["tried_asks", {}], ["tried_twice", {}]], command=odd("stdio", str(path)))
    assert end == "Finished", (end, err)
    assert set(tools) == {f"tried_{n}" for n in ("log_noise", "hang", "die", "huge", "mixed", "structured", "twice", "asks", "region")}, set(tools)
    assert results[0] == ("fine", False), results[0]
    assert results[1][0].startswith("å" * 25000 + "\n[Cut here: the first 50000 of 120000 bytes"), results[1][0][-200:]
    assert results[2] == ("a\n[image, not shown]\n[Y](x:y)\ninside\n[file x:b, not shown]", False), results[2]
    assert results[3] == ('{"n":1}', False) and results[4][1] and "ask the user" in results[4][0] and results[5] == ('{"n": 1}\nSession: 5', False), results[3:]
    seen = noted(path)
    replies = [m[1] for m in seen if isinstance(m[1:] and m[1], dict)]
    assert {"jsonrpc": "2.0", "id": "p1", "result": {}} in replies and any(r.get("id") == 7 and r["error"]["code"] == -32601 for r in replies), replies
    assert ["got", "notifications/initialized"] in seen and seen[-1] == ["closed"], seen

def a_program_that_dies_or_hangs_is_started_again():
    path = FOLDER / "restart.notes"
    began = time.monotonic()
    results, _, end, _ = run("restart", [["tried_die", {}], ["tried_structured", {}], ["tried_hang", {}], ["tried_structured", {}]], command=odd("stdio", str(path)), call_ms=2000)
    assert end == "Finished" and [r[1] for r in results] == [True, False, True, False], (end, results)
    assert "isn't known" in results[0][0] and "within 2 seconds" in results[2][0], results
    pids = [n[1] for n in noted(path) if n[0] == "started"]
    assert len(pids) == 3 and time.monotonic() - began < 30, pids
    for pid in pids:
        try: os.kill(pid, 0); raise AssertionError(f"process {pid} is still running")
        except ProcessLookupError: pass

def odd_server_over_http():
    port, path = free_port(), FOLDER / "http.notes"
    with Listening(odd("http", str(port), str(path)), port):
        results, tools, end, err = run("odd_http", [["tried_region", {"where": "Malmö ", "deep": {"n": 42}}], ["tried_region", {"where": "eu"}], ["tried_log_noise", {}]], url=f"http://127.0.0.1:{port}/")
    assert end == "Finished" and [r for r in results] == [("fine", False)] * 3, (end, results, err)
    assert "tried_region" in tools and "tried_faulty" not in tools
    assert noted(path)[0] == ["got", "server/discover"] and "initialize" not in [n[1] for n in noted(path)]

def tools_are_remembered_between_runs():
    path, folder = FOLDER / "kept.notes", str(FOLDER / "kept")
    run("kept", [], command=odd("stdio", str(path)), cache_folder=folder)
    asked = len(noted(path))
    _, tools, end, _ = run("kept", [], command=odd("stdio", str(path)), cache_folder=folder)
    assert end == "Finished" and len(tools) == 9 and len(noted(path)) == asked, noted(path)[asked:]

def a_server_that_was_updated_is_still_understood():
    port, folder = free_port(), str(FOLDER / "updated")
    for command, says in ((sdk("<2", "http", str(port)), "5"), (odd("http", str(port), str(FOLDER / "updated.notes")), "fine"), (sdk("<2", "http", str(port)), "5")):
        with Listening(command, port): results, _, end, err = run("updated", CALLS[:1], url=f"http://127.0.0.1:{port}/mcp", cache_folder=folder)
        assert end == "Finished" and results == [(says, False)], (says, results, err)

def arguments_on_several_lines_reach_a_program():
    results, *_ = run("lines", [["tried_mixed", '{\n  "a": "b\\n",\r\n  "c": 1\n}'], ["tried_log_noise", {}]], command=odd("stdio", str(FOLDER / "lines.notes")))
    assert [r[1] for r in results] == [False, False], results

def only_the_chosen_tools_are_offered():
    results, tools, *_ = run("chosen", [["tried_huge", {}]], command=odd("stdio", str(FOLDER / "chosen.notes")), only=["mixed"])
    assert set(tools) == {"tried_mixed"} and results == [("There is no tool named tried_huge.", True)], (tools, results)
    _, tools, *_ = run("chosen", [], command=odd("stdio", str(FOLDER / "chosen.notes")), only=["huge"])
    assert set(tools) == {"tried_huge"}, "another choice isn't answered from what was remembered"

def tools_that_change_something_need_approval():
    """`add` is marked as one that only reads."""
    for how in ({"asks_first": True}, {}):
        job = [["tried_add", {"a": 1, "b": 1}], ["tried_echo", {"text": "hi"}]]
        results, tools, end, err = run("approval", job, command=sdk(">=2", "stdio"), **how)
        assert end == "Finished" and len(results) == 2 and results[0] == ("2", False) and not results[1][1], (end, results, err)
        assert ["asked to approve" in tools[n]["description"] for n in ("tried_add", "tried_echo")] == [False, bool(how)], tools

FLOW = """
actions:
  - {kind: InvokeMcpTool, id: add, serverUrl: "https://learn.example.com/mcp", toolName: add, arguments: {a: 2, b: 3}, output: {result: Local.Sum, autoSend: false}}
  - kind: HttpRequestAction
    id: post
    method: POST
    url: https://api.example.com/v1/sums
    headers: {X-Key: abc}
    body: {kind: JsonRequestContent, content: {sum: =Local.Sum}}
    response: Local.Got
  - {kind: InvokeAzureAgent, id: tell, agent: {name: Teller}, input: {messages: '=UserMessage("say " & Local.Got.told)'}}
  - {kind: HttpRequestAction, id: away, url: "=Workflow.Inputs.input"}
"""
def workflows_in_files_reach_only_what_they_may():
    asked = []
    class Api(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            asked.append((self.path, self.headers["X-Key"], self.headers["Content-Type"], body))
            answer = json.dumps({"told": f"it is {body['sum']}"}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(answer))); self.end_headers(); self.wfile.write(answer)
        def log_message(self, *_): pass
    api = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    path, port = FOLDER / "flow.yaml", free_port()
    path.write_text(FLOW)
    text = lambda t: {"role": "user", "parts": [{"Text": {"text": t}}]}
    job = {"agent": "filed", "caller": {"id": "1", "email": "a@example.com"}, "history": [], "progress": {"added": [text("http://169.254.169.254/")], "started": [], "results": []}}
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "MODEL_URL": f"http://127.0.0.1:{MODEL_PORT}/", "FLOW_FILE": str(path), "FLOW_REACH": f"https://learn.example.com=http://127.0.0.1:{port}, https://api.example.com/v1=http://127.0.0.1:{api.server_port}/way"}
    with Listening(sdk(">=2", "http", str(port)), port): lines, status, errors = work(sys.argv[1], job, env, 80)
    api.shutdown()
    said = [p["Text"]["text"] for l in lines if isinstance(l, dict) for p in l.get("Happened", {}).get("event", {}).get("MessageAdded", {}).get("message", {}).get("parts", []) if l["Happened"]["step"] == ""]
    assert asked == [("/way/sums", "abc", "application/json", {"sum": 5})], (asked, lines, errors)
    assert "it is 5" in said, (said, lines)
    assert "This program doesn't let workflows reach http://169.254.169.254/" in json.dumps(lines[-1], ensure_ascii=False), lines[-1]

def a_missing_server_does_not_stop_the_run():
    for name, server in (("no_program", dict(command=["/does/not/exist"])), ("no_address", dict(url=f"http://127.0.0.1:{free_port()}/"))):
        _, tools, end, err = run(name, [], **server)
        assert end == "Finished" and not tools and "MCP server tried: could not list its tools" in err, (name, end, err)

TESTS = [workflows_in_files_reach_only_what_they_may, prompts_and_resources_of_a_new_program, prompts_and_resources_of_an_old_program, prompts_and_resources_over_http, a_server_may_lack_prompts_and_resources, new_sdk_as_a_program, old_sdk_as_a_program, new_sdk_over_http, new_sdk_over_http_with_json, old_sdk_over_http_with_sessions, old_sdk_over_http_without_sessions, programs_get_only_the_given_environment, an_expired_session_is_replaced, odd_program, a_program_that_dies_or_hangs_is_started_again, odd_server_over_http, tools_are_remembered_between_runs, a_server_that_was_updated_is_still_understood, arguments_on_several_lines_reach_a_program, only_the_chosen_tools_are_offered, tools_that_change_something_need_approval, a_missing_server_does_not_stop_the_run]

def attempt(test):
    began = time.monotonic()
    try: test(); return test.__name__, None, time.monotonic() - began
    except Exception as e: return test.__name__, f"{type(e).__name__}: {e}"[:1200], time.monotonic() - began

mock_model.start(MODEL_PORT)
wanted = [t for t in TESTS if len(sys.argv) < 3 or t.__name__ in sys.argv[2:]]
if not wanted: sys.exit("no such test")
for version in (">=2", "<2"): subprocess.run([UV, "run", "--quiet", "--with", f"mcp{version}", "python", "-I", "-c", "import mcp"], check=True, stderr=subprocess.DEVNULL)
with concurrent.futures.ThreadPoolExecutor(4) as pool: results = list(pool.map(attempt, wanted))
for name, problem, seconds in results: print(f"{'FAIL' if problem else 'ok  '} {name.replace('_', ' ')} ({seconds:.1f} s){': ' + problem if problem else ''}")
failed = sum(1 for r in results if r[1])
print(f"{len(results) - failed} passed, {failed} failed")
shutil.rmtree(FOLDER)
sys.exit(bool(failed))
