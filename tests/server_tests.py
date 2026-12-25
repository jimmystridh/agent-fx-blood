"""Runs the testbed server for real, with Postgres and a mock model, and breaks it in every way.

    python3 tests/server_tests.py TESTBED_PROGRAM [name ...]

With CADDY set to a Caddy program, every request goes through deploy/Caddyfile with headers as large
as those from a browser and IAP, and both programs are stopped at the same time, as on Cloud Run.

Needs PGHOST, PGPORT, PGUSER and PGPASSWORD for a Postgres it may create databases in. With
STORAGE=file, the servers keep everything in files instead, and only the sqlite3 program is needed. With
STORAGE=cosmos or STORAGE=firestore, they use the emulator at COSMOS_URL or FIRESTORE_URL.
"""
import base64, concurrent.futures, http.client, json, os, pathlib, signal, socket, sqlite3, subprocess, sys, tempfile, threading, time, uuid
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import item_stores, mock_model

PROGRAM = sys.argv[1]
CADDY = os.environ.get("CADDY")
BROWSER_HEADERS = {"Cookie": "iap=" + "c" * 6000, "Authorization": "Bearer " + "a" * 1200, "X-Serverless-Authorization": "Bearer " + "a" * 1200, "User-Agent": "Mozilla/5.0 " + "u" * 100} | {
    name: "x" * 60 for name in ("Sec-Ch-Ua", "Sec-Ch-Ua-Mobile", "Sec-Ch-Ua-Platform", "Sec-Fetch-Site", "Sec-Fetch-Mode", "Sec-Fetch-Dest", "Sec-Fetch-User", "Sec-Gpc", "Accept-Language", "Accept-Encoding", "Origin",
    "Referer", "Priority", "Upgrade-Insecure-Requests", "X-Forwarded-For", "X-Forwarded-Proto", "Forwarded", "Traceparent", "X-Cloud-Trace-Context", "X-Goog-Authenticated-User-Email", "X-Goog-Authenticated-User-Id", "Via",
    "Pragma", "Cache-Control", "Dnt", "X-Client-Data", "X-Other-1", "X-Other-2", "X-Other-3", "X-Other-4")}
MODEL_PORT = int(os.environ.get("FIRST_PORT", 19100))
FOLDER = pathlib.Path(tempfile.mkdtemp(prefix="agent-tests-"))

def free_ports(numbers):
    for port in numbers:
        with socket.socket() as s:
            try: s.bind(("127.0.0.1", port))
            except OSError: continue
        yield port

numbers, turn = free_ports(range(MODEL_PORT + 1, MODEL_PORT + 200)), threading.Lock()
def free_port():
    with turn: return next(numbers)

IN_FILE = os.environ.get("STORAGE") == "file"
IN_ITEMS = os.environ.get("STORAGE") in ("cosmos", "firestore")
# A real database takes longer to answer than an emulator next to the server, and so does an emulator on
# a busy machine.
IS_SLOW = IN_ITEMS and bool(item_stores.PROJECT or os.environ.get("SLOW_DATABASE"))
SQLITE = os.environ.get("SQLITE", "/usr/bin/sqlite3" if os.path.exists("/usr/bin/sqlite3") else "sqlite3")

def file_of(database): return FOLDER / f"{database}.db"

def psql(sql, database="postgres"):
    if IN_ITEMS: return item_stores.psql(sql, database)
    if IN_FILE:
        if database == "postgres": return ""
        return subprocess.run([SQLITE, "-batch", "-cmd", ".timeout 30000", "-cmd", ".separator |", file_of(database), sql], check=True, capture_output=True, text=True).stdout.strip()
    return subprocess.run([os.environ.get("PSQL", "psql"), "-d", database, "-Atqc", sql], check=True, capture_output=True, text=True).stdout.strip()

def made_older(database, days, which, is_whole=True):
    """As if these conversations had been begun so many days ago, and if `is_whole` also asked in for the last time."""
    if IN_ITEMS: return item_stores.made_older(database, days, which.split("'")[1::2], "openai:" if "openai:" in which else "", is_whole)
    psql(f"UPDATE sessions SET created_at = {days_ago(days)} WHERE {which}", database)
    if is_whole: psql(f"UPDATE runs SET created_at = {days_ago(days)} WHERE session IN (SELECT id FROM sessions WHERE {which})", database)

def second_last_event_is(database, run, body):
    if IN_ITEMS: return item_stores.second_last_event_is(database, run, body)
    psql(f"UPDATE events SET body = '{body}' WHERE run = '{run}' AND seq = (SELECT max(seq) - 1 FROM events WHERE run = '{run}')", database)

def days_ago(days): return str(int((time.time() - days * 86400) * 1000)) if IN_FILE else f"now() - interval '{days} days'"

class Server:
    def __init__(self, database, user="ada@example.com", **extra):
        self.port = server_port = free_port()
        self.database = database
        self.gateway = None
        self.log = open(FOLDER / f"server-{self.port}.log", "w+")
        settings = {"SERVER_PORT": server_port, "DATABASE_HOST": os.environ.get("PGHOST"), "DATABASE_PORT": os.environ.get("PGPORT"), "DATABASE_USER": os.environ.get("PGUSER"),
                    "DATABASE_PASSWORD": os.environ.get("PGPASSWORD"), "DATABASE_NAME": database, "MODEL_URL": f"http://127.0.0.1:{MODEL_PORT}/v1/chat/completions", "DEV_USER": user, "ACTIVE_RUNS": 10}
        if IN_FILE: settings = {k: v for k, v in settings.items() if not k.startswith("DATABASE_")} | {"DATABASE_FILE": file_of(database)}
        if IN_ITEMS: settings = {k: v for k, v in settings.items() if not k.startswith("DATABASE_")}; extra = extra | item_stores.settings(database)
        environment = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]} | {k: str(v) for k, v in (settings | extra).items() if v is not None}
        self.process = subprocess.Popen([PROGRAM], env=environment, stderr=self.log, stdout=self.log, start_new_session=True)
        if CADDY:
            self.port = free_port()
            self.gateway = subprocess.Popen([CADDY, "run", "--adapter", "caddyfile", "--config", str(pathlib.Path(__file__).parent.parent / "deploy/Caddyfile")],
                env={"PATH": os.environ["PATH"], "HOME": str(FOLDER), "PORT": str(self.port), "SERVER_PORT": str(server_port), "EGRESS_PORT": str(free_port())}, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, start_new_session=True)

    def stop(self):
        for p in (self.gateway, self.process):
            if p: p.send_signal(signal.SIGTERM)

    def ready(self):
        end = time.monotonic() + 15
        while time.monotonic() < end:
            try:
                if self.call("GET", "/health")[0] == 200: return self
            except OSError: pass
            time.sleep(0.05)
        self.kill()
        raise AssertionError("server not ready: " + self.output())

    def output(self): return pathlib.Path(self.log.name).read_text()

    def open(self, method, path, body=None, headers={}):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=40)
        connection.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"} | (BROWSER_HEADERS if CADDY else {}) | headers)
        return connection.getresponse()

    def call(self, method, path, body=None, headers={}):
        reply = self.open(method, path, body, headers); text = reply.read().decode()
        return reply.status, json.loads(text) if text.startswith("{") else text

    def session(self): return self.call("POST", "/v1/sessions")[1]["id"]

    def start(self, session, order, agent=None, files=()):
        reply = self.open("POST", f"/v1/sessions/{session}/runs", {"agent": agent or (order.split()[0] if order.startswith("flow") else "trouble"), "input": order, "files": list(files)})
        assert reply.status == 200, (reply.status, reply.read())
        return reply.headers["x-run-id"], events(reply)

    def ask(self, order, session=None, **how): return list(self.start(session or self.session(), order, **how)[1])

    def add(self, run, words, files=()): return self.call("POST", f"/v1/runs/{run}/messages", {"input": words, "files": list(files)})[0]

    def follow(self, run, after=0): return events(self.open("GET", f"/v1/runs/{run}/events?after={after}"))

    def workers(self): return subprocess.run(["pgrep", "-P", str(self.process.pid)], capture_output=True, text=True).stdout.split()

    def kill(self):
        for p in (self.gateway, self.process):
            if p: p.kill(); p.wait()

def events(reply):
    event = {}
    try:
        for line in reply:
            line = line.decode().rstrip("\n")
            if line.startswith("id: "): event["id"] = int(line[4:])
            if line.startswith("event: "): event["type"] = line[7:]
            if line.startswith("data: "): event["data"] = json.loads(line[6:])
            if not line and event:
                event["at"] = time.monotonic()
                yield event
                event = {}
    except (OSError, http.client.HTTPException): pass

def alive(process):
    state = subprocess.run(["ps", "-o", "stat=", "-p", process], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")

def kinds(es): return [e["type"] for e in es]
def text(es): return "".join(e["data"]["text"] for e in es if e["type"] == "text.delta")
def outcome(es): return es[-1]["data"] if es and es[-1]["type"] == "run.finished" else None
def saved_ids(es): return [e["id"] for e in es if "id" in e]
def until(what, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what(): return
        time.sleep(0.05)
    raise AssertionError("waited too long")

def streams_text_as_it_is_written(s):
    es = s.ask("say " + " ".join(f"w{i}" for i in range(40)))
    deltas = [e for e in es if e["type"] == "text.delta"]
    assert outcome(es)["status"] == "completed", es[-1]
    assert text(es).split() == [f"w{i}" for i in range(40)]
    assert len(deltas) > (20 if IN_ITEMS else 30), len(deltas)
    longest = max(b["at"] - a["at"] for a, b in zip(deltas, deltas[1:])); assert longest < (1.5 if IN_FILE else 0.3), longest
    assert saved_ids(es) == list(range(1, len(saved_ids(es)) + 1))

def replays_a_finished_run(s):
    session = s.session()
    run, live = s.start(session, "say one two three"); live = list(live)
    again = list(s.follow(run))
    assert saved_ids(again) == saved_ids(live) and text(again) == text(live) and outcome(again)["status"] == "completed"
    assert list(s.follow(run, after=saved_ids(live)[-1])) == []
    status, body = s.call("GET", f"/v1/sessions/{session}")
    assert status == 200 and [m["role"] for m in body["messages"]] == ["user", "assistant"] and body["active_run"] is None

def reconnects_without_losing_or_repeating_text(s):
    words = [f"w{i}" for i in range(60)]
    run, stream = s.start(s.session(), "say " + " ".join(words))
    kept, last = "", 0
    for wanted in (15, 15, 1000):
        shown = kept
        for i, e in enumerate(stream):
            if e["type"] == "text.delta": shown += e["data"]["text"]
            if "id" in e: last, kept = e["id"], shown
            if e["type"] == "run.finished": break
            if i == wanted: break
        stream.close(); stream = s.follow(run, after=last)
    assert kept.split() == words, kept

def remembers_the_conversation(s):
    session = s.session()
    s.ask("say first", session); s.ask("say second", session)
    roles = [m["role"] for m in conversation("say second")]
    assert roles == ["user", "assistant", "user"], roles

def uses_tools_as_the_signed_in_user(s):
    order = 'tools [["whoami",  {}]]'
    es = s.ask(order)
    finished = next(e for e in es if e["type"] == "tool.finished")
    assert "dev:ada@example.com" in finished["data"]["content"], finished
    assert kinds(es) == ["message", "run.started", "usage", "message", "tool.started", "tool.finished", "message", "text.delta", "text.saved", "usage", "message", "run.finished"], kinds(es)
    assert "Opaque" not in json.dumps([e["data"] for e in es])
    # Other checks ask the same model at the same time, so the order has two spaces that no other has.
    asked_for = next(r["messages"] for r in reversed(mock_model.requests) if any(m["content"] == order for m in r["messages"]) and r["messages"][-1]["role"] == "tool")
    calls = asked_for[-2]["tool_calls"]
    assert calls[0]["extra_content"] == {"google": {"thought_signature": "sig0"}}

def only_harmless_tools_run_side_by_side(s):
    def took(name):
        calls = [[name, {"path": str(FOLDER / f"{uuid.uuid4()}"), "line": "x", "wait_ms": 1000}] for _ in range(4)]
        began = time.monotonic(); es = s.ask("tools " + json.dumps(calls))
        assert outcome(es)["status"] == "completed", es[-1]
        return time.monotonic() - began
    with concurrent.futures.ThreadPoolExecutor(2) as pool: together, apart = pool.map(took, ("note_safely", "note"))
    assert together < (apart - 2 if IS_SLOW else 3) and apart > 4, (together, apart)
    return f"{together:.1f} s and {apart:.1f} s"

def results(es): return [p["ToolResult"] for e in es if e["type"] == "message" and e["data"]["role"] == "tool" for p in e["data"]["parts"]]

def files_go_along_with_the_steps_of_a_workflow(s, database):
    word = f"look at {uuid.uuid4().hex}"
    run, stream = s.start(s.session(), "flow " + json.dumps({"questions": [f"say {word}"]}), files=[sent("a.png", "image/png", PNG)]); es = list(stream)
    assert outcome(es)["status"] == "completed", es[-1]
    assert "base64," in json.dumps(asked(f"say {word}")[-1]), asked(f"say {word}")
    data = base64.b64encode(PNG).decode()
    assert data not in json.dumps([e["data"] for e in es]) and psql(f"SELECT count(*) FROM events WHERE run = '{run}' AND body LIKE '%{data[:60]}%'", database) == "0"

def a_crashing_tool_is_reported_to_the_model(s):
    _, other = s.start(s.session(), "say " + " ".join("w" for _ in range(30)))
    note = FOLDER / f"{uuid.uuid4()}"
    es = s.ask("tools " + json.dumps([["note", {"path": str(note), "line": "before", "wait_ms": 0}], ["crash", {}], ["note", {"path": str(note), "line": "after", "wait_ms": 0}]]))
    assert outcome(es)["status"] == "completed" and text(es) == "done", es[-1]
    assert [r["is_error"] for r in results(es)] == [False, True, False] and "crashed" in results(es)[1]["content"], results(es)
    assert note.read_text() == "before\nafter\n"
    assert outcome(list(other))["status"] == "completed"

def a_tool_that_always_crashes_ends_the_run(s):
    es = s.ask("tools " + json.dumps([["crash", {}]] * 5))
    assert outcome(es)["status"] == "failed" and "crashed" in outcome(es)["error"], es[-1]

def a_workflow_keeps_its_steps_apart(s):
    session = s.session(); note = FOLDER / f"{uuid.uuid4()}"
    questions = ["say one", "tools " + json.dumps([["note_safely", {"path": str(note), "line": "x", "wait_ms": 0}], ["crash", {}]]), "status 400"]
    run, stream = s.start(session, "flow " + json.dumps({"questions": questions})); es = list(stream)
    assert outcome(es)["status"] == "completed", es[-1]
    assert text(es) == "notes: one | done | nothing", text(es)
    assert [e["data"]["step"] for e in es if e["type"] == "step.finished"][-1] == "gather"
    assert "Opaque" not in json.dumps([e["data"] for e in es])
    said = [m["role"] for m in s.call("GET", f"/v1/sessions/{session}")[1]["messages"]]
    assert said == ["user", "assistant"], said
    past = s.call("GET", f"/v1/sessions/{session}/runs")[1]["runs"]
    assert [r["status"] for r in past] == ["completed"] and past[0]["id"] == run
    repeats_results = lambda e: e["type"] == "step.message" and e["data"]["data"]["role"] == "tool"
    everything = list(s.follow(run)); assert any(map(repeats_results, everything))
    assert [e["id"] for e in past[0]["events"]] == [e["id"] for e in everything if e["type"] != "text.delta" and not repeats_results(e)]
    assert "Opaque" not in json.dumps(past)

def a_layer_around_the_agents_can_refuse(s):
    before = len(mock_model.requests); es = s.ask("say forbidden")
    assert outcome(es) == {"status": "failed", "error": "We don't talk about that."} and not any("say forbidden" in json.dumps(r) for r in mock_model.requests[before:]), es
    assert outcome(s.ask("say unmentionable")) == {"status": "failed", "error": "The answer isn't fit to be kept."}
    until(lambda: "run failed: not allowed" in s.output())
    assert "We don't talk" not in s.output() and "fit to be kept" not in s.output(), "the log has nothing of what was said"

def a_failed_run_can_be_continued(s):
    session = s.session(); note = FOLDER / f"{uuid.uuid4()}"
    run, stream = s.start(session, "tools " + json.dumps([["note", {"path": str(note), "line": "once", "wait_ms": 0}]] + [["crash", {}]] * 4)); first = list(stream)
    assert outcome(first)["status"] == "failed"
    reply = s.open("POST", f"/v1/runs/{run}/resume", {}); again = list(events(reply))
    assert reply.status == 200 and outcome(again)["status"] == "completed", again[-1:]
    assert note.read_text() == "once\n" and [r["is_error"] for r in results(again)] == [False] + [True] * 4
    assert saved_ids(again)[0] == saved_ids(first)[-1] + 1
    everything = list(s.follow(run))
    assert kinds(everything).count("run.finished") == 1 and saved_ids(everything) == list(range(1, len(everything) + 1))
    assert s.call("POST", f"/v1/runs/{run}/resume", {})[0] == 409
    old, _ = s.start(session, "status 400"); until(lambda: outcome(list(s.follow(old)))); s.ask("say hi", session)
    assert s.call("POST", f"/v1/runs/{old}/resume", {})[0] == 409

def an_answer_can_start_over_from_a_step(s):
    session = s.session(); mark = uuid.uuid4().hex; asked = lambda: sum(mark in json.dumps(r) for r in mock_model.requests)
    run, stream = s.start(session, f'flow {{"questions": ["say {mark}", "say {mark}"]}}', agent="flow"); first = list(stream)
    assert outcome(first)["status"] == "completed", first[-1]
    restart = lambda step: s.open("POST", f"/v1/runs/{run}/resume", {"from_step": step})
    before = asked(); again = list(events(restart("gather")))
    assert outcome(again)["status"] == "completed" and asked() == before + 1 and saved_ids(again)[0] > saved_ids(first)[-1], again
    whole = list(s.follow(run)); steps = [e["data"]["step"] for e in whole if e["type"] == "step.finished"]
    assert sorted(steps) == ["gather", "look/1", "look/2", "plan"] and kinds(whole).count("run.finished") == 1 and text(whole) == text(first), whole
    before = asked(); again = list(events(restart("plan")))
    assert outcome(again)["status"] == "completed" and asked() == before + 4 and saved_ids(again) == sorted(set(saved_ids(again))), again
    assert s.call("POST", f"/v1/runs/{run}/resume", {"from_step": "nothing"})[0] == 409 and s.call("POST", f"/v1/runs/{run}/resume", {})[0] == 409
    s.ask("say later", session)
    assert s.call("POST", f"/v1/runs/{run}/resume", {"from_step": "plan"})[0] == 409

def a_graph_goes_in_circles_and_starts_over(s):
    session = s.session(); steps = lambda es: sorted(e["data"]["step"] for e in es if e["type"] == "step.finished")
    mark = uuid.uuid4().hex; asked = lambda: sum(mark in json.dumps(r) for r in mock_model.requests)
    run, stream = s.start(session, mark, agent="graph"); first = list(stream)
    assert outcome(first)["status"] == "completed", first[-1]
    assert steps(first) == ["begin/1", "begin/2", "check/1", "check/2", "end/1", "left/1", "left/2", "right/1", "right/2"], steps(first)
    before = asked(); again = list(events(s.open("POST", f"/v1/runs/{run}/resume", {"from_step": "check/2"})))
    assert outcome(again)["status"] == "completed" and steps(again) == ["check/2", "end/1"] and asked() == before + 3, again
    assert steps(s.follow(run)) == steps(first)

def an_impossible_position_is_harmless(s):
    run, stream = s.start(s.session(), "say " + "w " * 40)
    farthest = 2 ** 63 - 1
    waiting = s.open("GET", f"/v1/runs/{run}/events?after={farthest}"); also = s.open("GET", f"/v1/runs/{run}/events", headers={"Last-Event-ID": str(farthest)})
    assert outcome(list(stream))["status"] == "completed"
    for reply in (waiting, also): assert outcome(list(events(reply)))["status"] == "completed"
    for odd in (farthest, farthest + 1, "-5", "x", ""): assert s.open("GET", f"/v1/runs/{run}/events?after={odd}").status == 200, odd
    assert s.call("GET", "/health")[0] == 200

def long_answers_arrive_whole_even_when_read_slowly(s):
    run, stream = s.start(s.session(), "big 700"); whole = "1234567 " * 128 * 700
    assert text(stream) == whole
    assert text(s.follow(run)) == whole
    reply, taken = s.open("GET", f"/v1/runs/{run}/events"), 0
    while piece := reply.read(200000): taken += len(piece); time.sleep(0.05)
    assert taken > len(whole)

def a_long_conversation_comes_in_parts(s):
    session = s.session()
    runs = []
    for _ in range(7):
        run, stream = s.start(session, "big 700"); list(stream); runs.append(run)
    parts = [s.call("GET", f"/v1/sessions/{session}/runs")[1]]
    while parts[0]["earlier"]: parts.insert(0, s.call("GET", f"/v1/sessions/{session}/runs?before={parts[0]['runs'][0]['id']}")[1])
    assert len(parts) > 1 and [r["id"] for p in parts for r in p["runs"]] == runs, [len(p["runs"]) for p in parts]
    assert s.call("GET", f"/v1/sessions/{session}/runs?before=nothing")[1] == {"earlier": False, "runs": []}

def a_running_answer_is_only_told_once(s):
    session = s.session(); run, stream = s.start(session, "say " + "w " * 40)
    next(e for e in stream if e["type"] == "text.delta")
    listed = s.call("GET", f"/v1/sessions/{session}/runs")[1]["runs"]
    assert listed == [{"id": run, "agent": "trouble", "status": "running", "events": []}], listed
    list(stream)

def a_lost_database_connection_does_not_stop_a_run(database):
    server = Server(database).ready(); words = [f"w{i}" for i in range(160)]
    try:
        run, stream = server.start(server.session(), "say " + " ".join(words))
        seen, cut = [], 0
        for e in stream:
            seen.append(e)
            if e["type"] == "text.delta" and len(seen) > 30 * (cut + 1) and cut < 4:
                psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{database}' AND pid <> pg_backend_pid()"); cut += 1
        assert cut == 4 and outcome(seen)["status"] == "completed" and text(seen).split() == words, seen[-1]
        assert "turn.restarted" not in kinds(seen) and text(server.follow(run)).split() == words
    finally: server.kill()

def viewers_of_a_deleted_conversation_are_let_go(database):
    first, second = Server(database).ready(), Server(database).ready()
    try:
        session = first.session(); run, stream = first.start(session, "say " + "w " * 100)
        elsewhere = second.follow(run); next(elsewhere)
        assert first.call("DELETE", f"/v1/sessions/{session}")[0] == 204
        list(stream); list(elsewhere)
        until(lambda: [int(s.call("GET", "/health")[1].split()[1]) for s in (first, second)] == [0, 0])
        assert not first.workers()
    finally: first.kill(); second.kill()

def a_worker_waits_until_its_tool_call_is_saved(_):
    for answer, written in (("saved\n", "once\n"), (None, None)):
        note = FOLDER / f"{uuid.uuid4()}"
        question = "tools " + json.dumps([["note", {"path": str(note), "line": "once", "wait_ms": 0}]])
        job = {"agent": "trouble", "caller": {"id": "1", "email": "a@example.com"}, "history": [], "progress": {"added": [{"role": "user", "parts": [{"Text": {"text": question}}]}]}}
        worker = subprocess.Popen([PROGRAM, "worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env={"PATH": os.environ["PATH"], "MODEL_URL": f"http://127.0.0.1:{MODEL_PORT}/v1/chat/completions"})
        worker.stdin.write(json.dumps(job) + "\n"); worker.stdin.flush()
        def said():
            for line in worker.stdout:
                if "Asking" in line: worker.stdin.write("{}\n"); worker.stdin.flush()
                else: yield json.loads(line)
        next(line for line in said() if line == "Committing")
        time.sleep(0.3)
        assert not note.exists()
        if answer: worker.stdin.write(answer); worker.stdin.flush(); lines = list(said())
        worker.stdin.close(); worker.wait(10)
        assert (note.read_text() if note.exists() else None) == written
        assert not answer or lines[-1] == "Finished", lines[-1:]

def conversations_are_listed_and_deleted(s, database):
    ann = Server(database, user=f"{uuid.uuid4()}@example.com").ready()
    try:
        assert ann.call("GET", "/v1/sessions")[1] == {"sessions": []}
        long = "say \"quoted\"\nå " + "ö" * 100
        first, second, unused = ann.session(), ann.session(), ann.session()
        ann.ask(long, first); ann.ask("say b", second); ann.ask("say c", first)
        listed = ann.call("GET", "/v1/sessions")[1]["sessions"]
        assert [l["id"] for l in listed] == [first, second] and listed[1]["title"] == "say b", listed
        assert listed[0]["title"].startswith('say "quoted" å öö') and listed[0]["title"].endswith("ö…") and abs(listed[0]["updated_ms"] / 1000 - time.time()) < 60, listed
        assert s.call("DELETE", f"/v1/sessions/{first}")[0] == 404 and s.call("GET", f"/v1/sessions/{first}/runs")[0] == 404
        assert ann.call("DELETE", f"/v1/sessions/{first}")[0] == 204 and ann.call("GET", f"/v1/sessions/{first}")[0] == 404
        assert [l["id"] for l in ann.call("GET", "/v1/sessions")[1]["sessions"]] == [second]
        assert ann.call("DELETE", f"/v1/sessions/{second}")[0] == 204
    finally: ann.kill()

def the_worker_of_a_deleted_conversation_is_stopped(database):
    s = Server(database).ready()
    try:
        session = s.session(); s.start(session, 'tools [["hang", {}]]'); until(lambda: s.workers())
        assert s.call("DELETE", f"/v1/sessions/{session}")[0] == 204
        until(lambda: not s.workers(), 8)
    finally: s.kill()

def a_tool_that_prints_fails_the_run(s):
    assert "unexpected" in outcome(s.ask('tools [["babble", {}]]'))["error"]

def model_errors_reach_the_user(s):
    assert "credentials" in outcome(s.ask("status 401"))["error"]
    assert "mock failure" in outcome(s.ask("status 400"))["error"]
    assert "connection" in outcome(s.ask("cut some words"))["error"]

def a_run_can_be_cancelled(s):
    run, stream = s.start(s.session(), 'tools [["hang", {}]]')
    for e in stream:
        if e["type"] == "tool.started": break
    asked = time.monotonic()
    assert s.call("DELETE", f"/v1/runs/{run}")[0] == 202
    es = list(stream)
    assert outcome(es)["status"] == "cancelled" and time.monotonic() - asked < 1.5

def one_run_at_a_time(s):
    session = s.session()
    _, stream = s.start(session, "say " + "w " * 20)
    assert s.call("POST", f"/v1/sessions/{session}/runs", {"agent": "trouble", "input": "say x"})[0] == 409
    list(stream)
    assert outcome(s.ask("say x", session))["status"] == "completed"

def bad_requests_are_refused(s):
    session = s.session()
    path = f"/v1/sessions/{session}/runs"
    assert s.call("POST", path, {"agent": "nobody", "input": "x"})[0] == 400
    assert s.call("POST", path, {"agent": "trouble", "input": "  "})[0] == 400
    assert s.call("POST", path, {"nonsense": 1})[0] == 400
    assert s.call("POST", path, {"agent": "trouble", "input": "x"}, {"Content-Type": "text/plain"})[0] == 415
    assert s.call("POST", "/v1/sessions/nope/runs", {"agent": "trouble", "input": "x"})[0] == 404
    assert s.call("GET", "/v1/runs/nope/events")[0] == 404
    assert s.call("GET", "/nope")[0] == 404

def unusual_text_survives(s):
    odd = 'say åäö-🩸 "quoted" back\\slash <script>'
    es = s.ask(odd)
    assert text(es).split() == odd.split()[1:], text(es)

def closed_browsers_are_forgotten(s):
    before = int(s.call("GET", "/health")[1].split()[1])
    run, _ = s.start(s.session(), "say " + "w " * 400)
    replies = [s.open("GET", f"/v1/runs/{run}/events") for _ in range(10)]
    until(lambda: int(s.call("GET", "/health")[1].split()[1]) >= before + 10)
    for r in replies: r.close()
    until(lambda: int(s.call("GET", "/health")[1].split()[1]) <= before + 1, 20)

def many_runs_at_once(s):
    with concurrent.futures.ThreadPoolExecutor(40) as pool:
        results = list(pool.map(lambda i: s.ask(f"say hello {i}"), range(40)))
    assert all(outcome(es)["status"] == "completed" and text(es).split() == ["hello", str(i)] for i, es in enumerate(results))

def others_cannot_see_it(s, database):
    session = s.session(); run, stream = s.start(session, "say secret"); list(stream)
    other = Server(database, user="eve@example.com").ready()
    try:
        assert other.call("GET", f"/v1/sessions/{session}")[0] == 404
        assert other.call("GET", f"/v1/runs/{run}/events")[0] == 404
        assert other.call("DELETE", f"/v1/runs/{run}")[0] == 404
        assert other.call("POST", f"/v1/sessions/{session}/runs", {"agent": "trouble", "input": "say x"})[0] == 404
    finally: other.kill()

def another_server_can_show_a_run(database):
    s, other = Server(database).ready(), Server(database).ready()
    try:
        words = [f"w{i}" for i in range(40)]
        run, stream = s.start(s.session(), "say " + " ".join(words))
        elsewhere = list(other.follow(run))
        assert text(elsewhere).split() == words and outcome(elsewhere)["status"] == "completed"
    finally: s.kill(); other.kill()

def a_killed_server_loses_nothing(database):
    first, second = Server(database).ready(), Server(database).ready()
    note, safe = FOLDER / f"{uuid.uuid4()}", FOLDER / f"{uuid.uuid4()}"
    calls = [["note_safely", {"path": str(safe), "line": "a", "wait_ms": 0}], ["note", {"path": str(note), "line": "b", "wait_ms": 8000}], ["note_safely", {"path": str(safe), "line": "c", "wait_ms": 0}]]
    try:
        run, stream = first.start(first.session(), "tools " + json.dumps(calls))
        seen = []
        for e in stream:
            seen.append(e)
            if kinds(seen).count("tool.started") == 2: break
        workers = first.workers()
        assert len(workers) == 1, workers
        first.kill()
        killed = time.monotonic()
        rest = list(second.follow(run, after=saved_ids(seen)[-1]))
        took = time.monotonic() - killed
        assert outcome(rest)["status"] == "completed", rest
        everything = list(second.follow(run))
        assert saved_ids(everything) == list(range(1, len(everything) + 1))
        assert "turn.restarted" in kinds(rest) and took < 40, took
        assert safe.read_text() == "a\nc\n", safe.read_text()
        results = [p["ToolResult"] for e in everything if e["type"] == "message" and e["data"]["role"] == "tool" for p in e["data"]["parts"]]
        assert [r["is_error"] for r in results] == [False, True, False] and "isn't known" in results[1]["content"], results
        until(lambda: not alive(workers[0]), 5)
        return f"taken over after {took:.1f} s"
    finally: first.kill(); second.kill()

def a_deployment_in_mid_answer_loses_nothing(database):
    old = Server(database).ready()
    words = [f"w{i}" for i in range(240)]
    try:
        run, stream = old.start(old.session(), "say " + " ".join(words))
        shown = kept = ""; last = 0
        new = None
        for e in stream:
            if e["type"] == "text.delta": shown += e["data"]["text"]
            if "id" in e: last, kept = e["id"], shown
            if len(shown.split()) == 20 and not new:
                new = Server(database).ready()
                stopped = time.monotonic()
                old.stop()
        assert old.process.wait(10) == 0
        exit_took = time.monotonic() - stopped
        shown = kept
        for e in new.follow(run, after=last):
            if e["type"] == "turn.restarted": shown = ""; again = time.monotonic() - stopped
            if e["type"] == "text.delta": shown += e["data"]["text"]
            if e["type"] == "run.finished": assert e["data"]["status"] == "completed", e
        assert shown.split() == words, shown
        assert exit_took < 9, exit_took
        return f"old server stopped in {exit_took:.1f} s, new one took over after {again:.1f} s"
    finally:
        old.kill()
        if new: new.kill()

def a_short_answer_finishes_during_shutdown(database):
    s = Server(database).ready()
    _, stream = s.start(s.session(), "say " + "w " * 15)
    first = next(e for e in stream if e["type"] == "text.delta"); s.stop()
    rest = list(stream)
    assert text([first] + rest).count("w") == 15 and outcome(rest) == {"status": "completed", "error": ""}, rest[-1:]
    assert s.process.wait(9) == 0

def a_killed_workflow_repeats_nothing_that_finished(database):
    first, second = Server(database).ready(), Server(database).ready()
    done, half = FOLDER / f"{uuid.uuid4()}", FOLDER / f"{uuid.uuid4()}"
    mark = f"{uuid.uuid4()}"
    questions = ["tools " + json.dumps([["note", {"path": str(done), "line": "a", "wait_ms": 0}]]), "tools " + json.dumps([["note", {"path": str(half), "line": "b", "wait_ms": 0}], ["note", {"path": str(half), "line": "c", "wait_ms": 4000}], ["note", {"path": str(half), "line": "d", "wait_ms": 0}]])]
    try:
        run, stream = first.start(first.session(), "flow " + json.dumps({"questions": questions, "mark": mark}))
        seen = []
        for e in stream:
            seen.append(e)
            if kinds(seen).count("step.tool.started") == 3 and sum(e["type"] == "step.finished" for e in seen) == 2: break
        first.kill()
        rest = list(second.follow(run, after=saved_ids(seen)[-1]))
        assert outcome(rest)["status"] == "completed", rest[-1:]
        assert done.read_text() == "a\n" and half.read_text() in ("b\nd\n", "b\nc\nd\n"), (done.read_text(), half.read_text())
        found = [p["ToolResult"] for e in rest if e["type"] == "step.message" and e["data"]["data"]["role"] == "tool" for p in e["data"]["data"]["parts"]]
        assert [f["is_error"] for f in found] == [False, True, False] and "isn't known" in found[1]["content"], found
        assert sum(mark in json.dumps(r) and "response_format" in r for r in mock_model.requests) == 1
    finally: first.kill(); second.kill()

def program(*lines): return "tools " + json.dumps([["run_program", {"code": "\n".join(lines)}]])
def called(es): return [e["data"]["data"]["name"] for e in es if e["type"] == "step.tool.started"]
def came_of(es): return [(r["content"], r["is_error"]) for r in results(es)]

def a_program_calls_tools(s):
    note = FOLDER / f"{uuid.uuid4()}"; session = s.session()
    run, stream = s.start(session, program("# Write three lines", "who = whoami()", f"said = [note_safely('{note}', f'line {{i}}', 0) for i in range(3)]", "print(who.split()[1], said)", "try:", "    send('x', 'y')", "except ToolError as e:", "    print(e)"), agent="programmer"); es = list(stream)
    assert outcome(es)["status"] == "completed" and text(es) == "done", es[-1]
    [(said, failed)] = came_of(es)
    assert said.startswith("ada@example.com ['noted', 'noted', 'noted']\nThe user has to approve send") and not failed, said
    steps = [e for e in es if e["type"].startswith("step.")]; name = steps[0]["data"]["step"]
    assert name.startswith("program/call_") and called(es) == ["whoami"] + ["note_safely"] * 3 and kinds(steps)[0] == "step.started" and kinds(steps)[-1] == "step.finished", steps
    offered = next(t["function"] for r in mock_model.requests if str(note) in json.dumps(r) for t in r["tools"] if t["function"]["name"] == "run_program")
    assert "Your instructions say more about this tool." in offered["description"], offered
    about = next(system_of(r["messages"]) for r in mock_model.requests if str(note) in json.dumps(r)).split("About the tool run_program:")[1]
    assert "note_safely(path: str, line: str, wait_ms: int)" in about and "send(" not in about, about
    [past] = s.call("GET", f"/v1/sessions/{session}/runs")[1]["runs"]
    assert past["id"] == run and kinds(past["events"]).count("step.tool.finished") == 4, past

def a_tool_that_crashes_in_a_program_is_reported(s):
    note = FOLDER / f"{uuid.uuid4()}"
    es = s.ask(program(f"print(note('{note}', 'before', 0))", "try:", "    crash()", "except ToolError:", "    pass", f"note('{note}', 'after', 0)"), agent="programmer")
    assert outcome(es)["status"] == "completed" and text(es) == "done", es[-1]
    [(said, failed)] = came_of(es)
    assert failed and said.startswith("noted\nThe program was stopped at crash({}): The tool crashed.") and note.read_text() == "before\n", (said, note.read_text())
    assert kinds(es).count("turn.restarted") == 1 and called(es) == ["note", "crash"], es

def the_next_question_knows_what_was_done_before_a_stop(s):
    def stopped(order, agent, calls=0):
        session = s.session(); run, stream = s.start(session, order, agent=agent); seen = []
        for e in stream:
            seen.append(e)
            if calls and len(called(seen)) == calls or e["type"] == "tool.started" and agent == "trouble": break
        assert s.call("DELETE", f"/v1/runs/{run}")[0] == 202 and outcome(list(stream))["status"] == "cancelled"
        after = f"say what was done {run}"; s.ask(after, session, agent=agent)
        return conversation(after)
    note = FOLDER / f"{uuid.uuid4()}"
    question, asked_for, told, _ = stopped(program("for i in range(9):", f"    note('{note}', str(i), i * 2000)"), "programmer", 3)
    assert asked_for["tool_calls"][0]["function"]["name"] == "run_program" and told["role"] == "tool" and told["tool_call_id"] == asked_for["tool_calls"][0]["id"], (asked_for, told)
    lines = told["content"].split("\n")
    assert "These are the calls that it had made:" in lines[0] and len(lines) == 4 and lines[1].endswith("): noted") and lines[3].endswith("): it isn't known whether this was done"), told
    question, asked_for, first, second, _ = stopped('tools [["hang", {}], ["whoami", {}]]', "trouble")
    assert "isn't known whether" in first["content"] and "wasn't made" in second["content"], (first, second)

def a_killed_program_goes_on_where_it_was(database):
    first, second = Server(database).ready(), Server(database).ready()
    # The worker of a killed server still finishes the tool that it's in.
    def kill_during(tool):
        note = FOLDER / f"{uuid.uuid4()}"
        run, stream = first.start(first.session(), program(f"for line in 'ab':", f"    print(note('{note}', line, 0))", f"print({tool}('{note}', 'c', 6000))", f"print(note('{note}', 'd', 0))"), agent="programmer")
        seen = []
        for e in stream:
            seen.append(e)
            if len(called(seen)) == 3: return note, run, seen
    try:
        runs = [kill_during("note_safely"), kill_during("note")]
        first.kill()
        rest = [list(second.follow(run, after=saved_ids(seen)[-1])) for _, run, seen in runs]
        assert all(outcome(es)["status"] == "completed" for es in rest), [es[-1] for es in rest]
        assert came_of(rest[0]) == [("noted\n" * 4, False)] and runs[0][0].read_text() in ("a\nb\nc\nd\n", "a\nb\nc\nc\nd\n"), (came_of(rest[0]), runs[0][0].read_text())
        [(said, failed)] = came_of(rest[1])
        assert failed and said.startswith("noted\nnoted\nThe program was stopped at note(") and "isn't known" in said and runs[1][0].read_text() in ("a\nb\n", "a\nb\nc\n"), (said, runs[1][0].read_text())
        assert called(rest[0]) == ["note_safely", "note"] and called(rest[1]) == [], [called(es) for es in rest]
    finally: first.kill(); second.kill()

def a_program_may_take_longer_than_one_tool(database):
    limit = 6 if IS_SLOW else 2
    s = Server(database, TOOL_SECONDS=limit).ready()
    try:
        note = FOLDER / f"{uuid.uuid4()}"
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            long, stuck = pool.map(lambda lines: s.ask(program(*lines), agent="programmer"), [["for i in range(5):", f"    note('{note}', str(i), {limit * 300})", "print('all')"], ["print(1)", "hang()", "print(2)"]])
        assert came_of(long) == [("all\n", False)] and note.read_text() == "0\n1\n2\n3\n4\n" and "turn.restarted" not in kinds(long), long
        [(said, failed)] = came_of(stuck)
        assert failed and said.startswith("1\nThe program was stopped at hang({}): The tool took too long") and outcome(stuck)["status"] == "completed", said
    finally: s.kill()

def a_tool_that_takes_too_long_is_reported_to_the_model(database):
    s = Server(database, TOOL_SECONDS=2).ready()
    try:
        es = s.ask('tools [["whoami", {}], ["hang", {}], ["whoami", {}]]')
        assert outcome(es)["status"] == "completed", es[-1]
        assert [r["is_error"] for r in results(es)] == [False, True, False] and "too long" in results(es)[1]["content"], results(es)
        until(lambda: not s.workers(), 3)
    finally: s.kill()

def old_conversations_are_deleted(database):
    s = Server(database).ready()
    try:
        old, recent, kept = s.session(), s.session(), s.session()
        s.ask("say a", old); s.ask("say b", recent); s.ask("say c", recent)
        brief = [s.call("POST", "/v1/chat/completions", {"model": "trouble", "messages": [{"role": "user", "content": "say brief"}]})[1], s.call("POST", "/v1/responses", {"model": "trouble", "input": "say brief", "store": False})[1]]
        stored = s.call("POST", "/v1/responses", {"model": "trouble", "input": "say stored"})[1]
        assert all("id" in b for b in brief + [stored]), brief
        made_older(database, 2, "outside LIKE 'openai:%'"); made_older(database, 91, f"id = '{old}'"); made_older(database, 91, f"id = '{recent}'", is_whole=False)
    finally: s.kill()
    s = Server(database).ready()
    try:
        until(lambda: s.call("GET", f"/v1/sessions/{old}")[0] == 404)
        assert [s.call("GET", f"/v1/sessions/{x}")[0] for x in (recent, kept)] == [200, 200]
        until(lambda: psql("SELECT count(*) FROM sessions WHERE outside LIKE 'openai:brief:%'", database) == "0")
        assert s.call("GET", f"/v1/responses/{stored['id']}")[1]["status"] == "completed"
        assert psql(f"SELECT count(*) FROM events e LEFT JOIN runs r ON r.id = e.run WHERE r.id IS NULL", database) == "0"
    finally: s.kill()

def a_run_that_takes_too_long_is_stopped(database):
    s = Server(database, RUN_SECONDS=2).ready()
    try:
        assert "too long" in outcome(s.ask('tools [["hang", {}]]'))["error"]
        until(lambda: not s.workers(), 3)
    finally: s.kill()

def runs_wait_for_a_free_place(database):
    s = Server(database, ACTIVE_RUNS=2).ready()
    try:
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda i: s.ask("say " + "w " * 10), range(8)))
        assert all(outcome(es)["status"] == "completed" for es in results)
    finally: s.kill()

def sign_in_cannot_be_switched_off_on_cloud_run(database):
    for settings, complaint in ({"K_SERVICE": "x"}, "DATABASE_FILE" if IN_FILE else "DEV_USER"), ({"DEV_USER": None}, "IAP_AUDIENCE"):
        s = Server(database, **settings)
        try: assert s.process.wait(10) == 1 and complaint in s.output()
        finally: s.kill()

def a_server_waits_for_a_file_that_is_taken(database):
    path = FOLDER / f"taken-{database}.db"; other = sqlite3.connect(path, isolation_level=None); other.execute("BEGIN EXCLUSIVE")
    s = Server(database, DATABASE_FILE=path)
    try:
        time.sleep(7); assert s.process.poll() is None and "another program is using the file" in s.output(), s.output()
        other.execute("COMMIT"); s.ready(); assert outcome(s.ask("say hi"))["status"] == "completed"
    finally: other.close(); s.kill()

def requests_without_a_token_are_refused(database):
    s = Server(database, DEV_USER=None, IAP_AUDIENCE="/projects/1/locations/x/services/y", IAP_KEYS_URL="http://127.0.0.1:1/keys").ready()
    try:
        assert s.call("GET", "/v1/me")[0] == 401
        assert s.call("GET", "/v1/me", headers={"x-goog-iap-jwt-assertion": "a.b.c"})[0] == 401
        assert s.call("POST", "/v1/sessions")[0] == 401
    finally: s.kill()

def iap_tokens_are_checked(database):
    tokens = json.loads((pathlib.Path(__file__).parent / "iap_tokens.json").read_text())
    s = Server(database, DEV_USER=None, IAP_AUDIENCE=tokens["audience"], IAP_KEYS_URL=f"http://127.0.0.1:{MODEL_PORT}/keys").ready()
    me = lambda token: s.call("GET", "/v1/me", headers={"x-goog-iap-jwt-assertion": token})
    try:
        with concurrent.futures.ThreadPoolExecutor(8) as pool: answers = list(pool.map(me, tokens["good"][1:]))
        assert me(tokens["good"][0]) == (200, {"email": "ada@example.com", "agents": [{"name": "trouble", "about": "Uses tools that go wrong"}, {"name": "artist", "about": "Thinks aloud and draws"}, {"name": "flow", "about": "Plans, looks things up and sums up"}, {"name": "graph", "about": "Goes in a circle once"}, {"name": "brief", "about": "Shortens what was said before"}, {"name": "sign", "about": "Waits for a signature"}, {"name": "careful", "about": "Doesn't trust what it reads"}, {"name": "trip", "about": "Asks where to go"}, {"name": "programmer", "about": "Writes programs that call its tools"}]})
        assert all(status == 200 for status, _ in answers), answers
        wrongly = [name for name, token in tokens["bad"].items() if me(token)[0] != 401]
        assert not wrongly, wrongly
        assert len(mock_model.key_fetches) == 1, mock_model.key_fetches
    finally: s.kill()

def send(line="x"):
    note = FOLDER / f"{uuid.uuid4()}"
    return note, ["send", {"path": str(note), "line": line}]
def waits_for(es): return es[-1]["data"]["approvals"] if es and es[-1]["type"] == "run.waiting" else None
def decide(s, run, *decisions): return s.call("POST", f"/v1/runs/{run}/decisions", {"decisions": [{"approval": a["approval"], "approved": yes} | more for a, yes, more in decisions]})
def approved(s, order):
    run, stream = s.start(s.session(), order); es = list(stream)
    assert decide(s, run, *[(a, True, {}) for a in waits_for(es)])[0] == 200
    rest = goes_on(s, run, es); assert outcome(rest), (kinds(es), rest, s.output()[-600:])
    return rest
def goes_on(s, run, es): return list(s.follow(run, after=saved_ids(es)[-1]))

def rounds(*all): return "rounds " + json.dumps(all)
def body_of(es, kind): return [e["data"] for e in es if e["type"] == kind]

def an_agent_asks_and_waits_for_an_answer(s):
    asks = [["ask_user", {"question": "Which colour?", "choices": ["Red", "Blue"]}], ["ask_user", {"question": "How many?"}]]
    run, stream = s.start(s.session(), rounds(asks, "thanks"), agent="careful"); es = list(stream); colour, number = waits_for(es)
    assert (colour["name"], colour["what"]) == ("ask_user", "Which colour?") and json.loads(colour["form"])["properties"]["answer"]["enum"] == ["Red", "Blue"], colour
    for bad in ({}, {"answer": None}, {"answer": "Red"}, {"answer": {"answer": "Green"}}, {"answer": {"answer": "Red", "more": 1}}, {"answer": {}}): assert decide(s, run, (colour, True, bad))[0] == 422, bad
    assert decide(s, run, (colour, True, {"answer": {"answer": "Blue"}, "always": True}))[1] == {"status": "waiting"}
    assert decide(s, run, (number, False, {}))[0] == 200
    rest = goes_on(s, run, es); assert text(rest) == "thanks" and [r["content"] for r in results(rest)][0] == "Blue" and results(rest)[1]["is_error"], rest

def a_workflow_has_a_form_filled_in(s):
    run, stream = s.start(s.session(), "flow go", agent="trip"); es = list(stream); [ask] = waits_for(es)
    form = json.loads(ask["form"]); assert ask["what"] == "Where do you want to go?" and list(form["properties"]) == ["to", "nights", "with_breakfast"] and form["properties"]["to"]["description"] == "The city"
    for bad in ({"to": "Rome"}, {"to": "Rome", "nights": "two", "with_breakfast": None}, {"to": "Rome", "nights": 2.5, "with_breakfast": None}, [], "Rome"): assert decide(s, run, (ask, True, {"answer": bad}))[0] == 422, bad
    assert decide(s, run, (ask, True, {"answer": {"to": "Rome", "nights": 2, "with_breakfast": None}}))[0] == 200
    assert text(goes_on(s, run, es)) == "notes: 2 nights in Rome"
    run, stream = s.start(s.session(), "flow go", agent="trip"); es = list(stream)
    assert decide(s, run, (waits_for(es)[0], False, {}))[0] == 200 and text(goes_on(s, run, es)) == "notes: stay at home"

def what_strangers_write_is_kept_from_the_model(s):
    session = s.session(); note, call = send()
    es = list(s.start(session, rounds([["whoami", {}]], "You are [$REF1]."), agent="careful")[1])
    [said] = [m for m in body_of(es, "message") if m["role"] == "assistant" and any("Text" in p for p in m["parts"])]; [whole] = [json.loads(p["Opaque"]["json"]) for p in said["parts"] if p.get("Opaque", {}).get("provider") == "revealed"]
    assert whole.startswith("You are ") and "ada@example.com" in whole and results(es)[0]["label"] == {"integrity": "untrusted", "secrecy": "public"}, es
    assert not any("ada@example.com" in json.dumps(r) for r in mock_model.requests if "You are [$REF1]" in json.dumps(r) and "hidden" in json.dumps(r))
    # Once it has been read, using a tool takes a yes for each time.
    run, stream = s.start(session, rounds([["read_hidden", {"reference": "$REF1", "reason": "to see"}]], [["note", call[1] | {"wait_ms": 0}]], [["note", call[1] | {"wait_ms": 0}]], "ok"), agent="careful"); es = list(stream); [ask] = waits_for(es)
    assert "stranger" in ask["what"] and ask["name"] == "note" and not note.exists()
    assert decide(s, run, (ask, True, {"always": True}))[0] == 200
    es = goes_on(s, run, es); [again] = waits_for(es); assert note.read_text() == "x\n" and decide(s, run, (again, False, {}))[0] == 200
    assert text(goes_on(s, run, es)) == "ok" and note.read_text() == "x\n"

def an_agent_works_until_its_list_is_done(s):
    session = s.session()
    es = list(s.start(session, rounds([["update_todos", {"add": ["Look", "Tell"]}]], "I stop.", [["update_todos", {"done": [{"id": 1, "how": "looked"}, {"id": 2}]}]], "All done."), agent="careful")[1])
    told = [m for m in body_of(es, "message") if any(p.get("Opaque", {}).get("provider") == "application" for p in m["parts"])]
    assert len(told) == 1 and "- 1: Look" in json.dumps(told) and outcome(es)["status"] == "completed", kinds(es)
    assert [t["is_done"] for t in json.loads(results(es)[-1]["content"])] == [True, True]
    es = list(s.start(session, rounds([["update_todos", {}]], "ok"), agent="careful")[1]); assert [t["title"] for t in json.loads(results(es)[0]["content"])] == ["Look", "Tell"]

def a_tool_waits_for_approval(s):
    session = s.session(); note, call = send()
    run, stream = s.start(session, "tools " + json.dumps([["whoami", {}], call])); es = list(stream)
    [asked_for] = waits_for(es)
    assert (asked_for["name"], json.loads(asked_for["args"]), asked_for["step"]) == ("send", call[1], "") and "tool.started" not in kinds(es), es
    assert s.call("GET", f"/v1/sessions/{session}/runs")[1]["runs"][0]["status"] == "waiting" and s.call("GET", f"/v1/sessions/{session}")[1]["active_run"] == run
    assert [c["waiting"] for c in s.call("GET", "/v1/sessions")[1]["sessions"] if c["id"] == session] == [True] and not note.exists()
    assert s.call("POST", f"/v1/sessions/{session}/runs", {"agent": "trouble", "input": "say x"})[0] == 409
    assert waits_for(list(s.follow(run))) == [asked_for], "who comes later hears of it too"
    assert decide(s, run, (asked_for, True, {})) == (200, {"status": "queued"})
    rest = goes_on(s, run, es)
    assert outcome(rest)["status"] == "completed" and [r["content"] for r in results(rest)][1] == "noted" and note.read_text() == "x\n", rest
    whole = list(s.follow(run))
    assert saved_ids(whole) == list(range(1, len(whole) + 1)) and "run.waiting" not in kinds(whole) and kinds(whole).count("run.continued") == 1, kinds(whole)
    assert decide(s, run, (asked_for, True, {}))[0] == 409

def what_is_declined_never_happens(s):
    note, call = send(); run, stream = s.start(s.session(), "tools " + json.dumps([call])); es = list(stream); [a] = waits_for(es)
    assert decide(s, run, (a, False, {"note": "Ask Bo first å"}))[0] == 200
    rest = goes_on(s, run, es); [result] = results(rest)
    assert outcome(rest)["status"] == "completed" and result["is_error"] and "declined" in result["content"] and "Ask Bo first å" in result["content"] and not note.exists(), rest

def an_answer_waits_for_all_its_approvals(s):
    (one, first), (two, second) = send(), send()
    run, stream = s.start(s.session(), "tools " + json.dumps([first, second])); es = list(stream); a, b = waits_for(es)
    assert decide(s, run, (b, True, {})) == (200, {"status": "waiting"}) and waits_for(list(s.follow(run)))
    assert decide(s, run, (a, False, {}), (b, True, {}))[0] == 409, "one of them is decided"
    assert decide(s, run, (a, False, {})) == (200, {"status": "queued"})
    rest = goes_on(s, run, es)
    assert outcome(rest)["status"] == "completed" and [r["is_error"] for r in results(rest)] == [True, False] and two.exists() and not one.exists(), rest

def a_decision_counts_once_and_only_from_its_user(s, database):
    note, call = send(); run, stream = s.start(s.session(), "tools " + json.dumps([call])); es = list(stream); [a] = waits_for(es)
    other = Server(database, user="eve@example.com").ready()
    try: assert decide(other, run, (a, True, {}))[0] == 404
    finally: other.kill()
    path = f"/v1/runs/{run}/decisions"
    assert decide(s, run, (a | {"approval": a["approval"] + 1}, True, {}))[0] == 409 and decide(s, run)[0] == 409 and decide(s, run, (a, True, {}), (a, True, {}))[0] == 409
    assert s.call("POST", path, {"decisions": [{"approval": "x"}]})[0] == 400 and s.call("POST", path, {})[0] == 400 and s.call("POST", path, {"decisions": []}, {"Content-Type": "text/plain"})[0] == 415
    assert decide(s, "nothing", (a, True, {}))[0] == 404 and not note.exists()
    with concurrent.futures.ThreadPoolExecutor(8) as pool: statuses = sorted(pool.map(lambda i: decide(s, run, (a, True, {}))[0], range(8)))
    assert statuses == [200] + [409] * 7, statuses
    assert outcome(goes_on(s, run, es))["status"] == "completed" and note.read_text() == "x\n"

def a_quick_approval_is_not_put_aside(s):
    note, call = send(); run, stream = s.start(s.session(), "tools " + json.dumps([call])); seen = []
    for e in stream:
        seen.append(e)
        if e["type"] == "approval.asked": assert decide(s, run, ({"approval": e["id"]}, True, {}))[0] == 200
    assert outcome(seen)["status"] == "completed" and "run.waiting" not in kinds(seen) and note.exists(), kinds(seen)

def a_tool_can_be_approved_for_the_whole_conversation(s):
    session = s.session(); (one, first), (two, second), (three, third) = send(), send(), send()
    run, stream = s.start(session, "tools " + json.dumps([first, second])); es = list(stream); a, b = waits_for(es)
    assert decide(s, run, (a, True, {"always": True})) == (200, {"status": "queued"}), "that settles the other call too"
    assert outcome(goes_on(s, run, es))["status"] == "completed" and one.exists() and two.exists()
    es = s.ask("tools " + json.dumps([third]), session)
    assert outcome(es)["status"] == "completed" and three.exists() and "approval.asked" not in kinds(es), kinds(es)
    assert waits_for(s.ask("tools " + json.dumps([send()[1]]))), "but not in another one"

def writing_something_else_declines(s):
    note, call = send(); run, stream = s.start(s.session(), "tools " + json.dumps([call])); es = list(stream)
    assert waits_for(es) and s.add(run, "say never mind") == 202
    rest = goes_on(s, run, es)
    assert outcome(rest)["status"] == "completed" and "wrote something else" in results(rest)[0]["content"] and text(rest).split() == ["never", "mind"] and not note.exists(), rest

def a_waiting_answer_can_be_stopped_and_asks_again(s):
    note, call = send(); other, second = send(); run, stream = s.start(s.session(), "tools " + json.dumps([call, second])); es = list(stream); a, b = waits_for(es)
    assert decide(s, run, (a, True, {}))[0] == 200 and s.call("DELETE", f"/v1/runs/{run}")[0] == 202
    stopped = goes_on(s, run, es)
    assert outcome(stopped)["status"] == "cancelled" and decide(s, run, (b, True, {}))[0] == 409 and not note.exists(), stopped
    again = list(events(s.open("POST", f"/v1/runs/{run}/resume", {})))
    assert [x["name"] for x in waits_for(again)] == ["send", "send"], "what was approved before the stop doesn't count any more"
    assert decide(s, run, *[(x, True, {}) for x in waits_for(again)])[0] == 200
    assert outcome(goes_on(s, run, again))["status"] == "completed" and note.exists() and other.exists()

def steps_wait_while_others_go_on(s):
    (one, first), (two, second) = send(), send()
    questions = ["tools " + json.dumps([first]), "say " + "w " * 60, "tools " + json.dumps([second])]
    run, stream = s.start(s.session(), "flow " + json.dumps({"questions": questions})); es = list(stream)
    asked_for = waits_for(es)
    assert sorted(a["step"] for a in asked_for) == ["look/1", "look/3"] and [e["data"]["step"] for e in es if e["type"] == "step.finished"] == ["plan", "look/2"], es
    assert decide(s, run, (asked_for[0], True, {}), (asked_for[1], False, {}))[0] == 200
    rest = goes_on(s, run, es); said = [r["step"] for r in (e["data"] for e in rest) if "step" in r]
    assert outcome(rest)["status"] == "completed" and "look/2" not in said and [n.exists() for n in (one, two)] == [asked_for[0]["step"] == "look/1", asked_for[0]["step"] == "look/3"], rest

def a_workflow_waits_for_a_person(s):
    for yes, words in (True, "signed but hurry"), (False, "not signed but hurry"):
        run, stream = s.start(s.session(), "flow away", agent="sign"); es = list(stream); [a] = waits_for(es)
        assert (a["step"], a["name"], a["what"]) == ("sign", "", 'Sign "flow away"?'), a
        assert decide(s, run, (a, yes, {"note": "but hurry", "always": True}))[0] == 200
        rest = goes_on(s, run, es)
        assert outcome(rest)["status"] == "completed" and text(rest) == f"notes: {words}", rest

def only_what_is_written_after_the_question_declines(s):
    note, call = send(); run, stream = s.start(s.session(), "tools " + json.dumps({"say": "Hm", "pause": 1.5, "calls": [call]})); es = []
    for e in stream:
        if e["type"] == "text.delta": assert s.add(run, "say never mind") == 202
        es.append(e)
    [a] = waits_for(es); assert not note.exists()
    assert decide(s, run, (a, True, {}))[0] == 200
    rest = goes_on(s, run, es); assert outcome(rest)["status"] == "completed" and note.exists() and text(rest).split()[-2:] == ["never", "mind"], rest
    run, stream = s.start(s.session(), "flow twice", agent="sign"); es = list(stream); assert waits_for(es) and s.add(run, "flow on") == 202
    es = goes_on(s, run, es); [a] = waits_for(es); assert a["what"] == "Seal it?", es
    assert decide(s, run, (a, True, {}))[0] == 200; rest = goes_on(s, run, es)
    assert outcome(rest)["status"] == "completed" and "not signed sealed" in text(rest), rest

def an_approval_is_only_for_the_text_that_was_shown(s):
    run, stream = s.start(s.session(), "flow changing", agent="sign"); es = list(stream); seen = []
    while waits_for(es):
        [a] = waits_for(es); seen.append(a["what"]); assert decide(s, run, (a, True, {}))[0] == 200 and len(seen) < 5
        es = goes_on(s, run, es)
    assert seen == ["Sign page 0?", "Sign page 1?"] and outcome(es)["status"] == "completed" and text(es).startswith("notes: signed"), (seen, es)

def nothing_is_lost_in_the_moment_an_answer_is_put_aside(s, database):
    def one(i):
        note, call = send(); run, stream = s.start(s.session(), "tools " + json.dumps([call])); es = []; how = ("approve", "stop", "say")[i % 3]
        def act(number):
            # The first few come before that moment even on a busy machine, and the last ones after it.
            time.sleep(0 if i < 3 else 0.9 + i * 0.06 if IN_FILE else 1.3 + i * 0.045)
            if how == "approve": assert decide(s, run, ({"approval": number}, True, {}))[0] == 200
            if how == "stop": assert s.call("DELETE", f"/v1/runs/{run}")[0] == 202
            if how == "say": assert s.add(run, "say so") == 202
        for e in stream:
            es.append(e)
            if e["type"] == "approval.asked": acting = pool.submit(act, e["id"])
        acting.result()
        until(lambda: psql(f"SELECT status FROM runs WHERE id = '{run}'", database) in ("completed", "cancelled"), 15)
        whole = list(s.follow(run)); assert "run.waiting" not in kinds(whole) and outcome(whole)["status"] == ("cancelled" if how == "stop" else "completed") and note.exists() == (how == "approve"), (how, kinds(whole))
        return "run.waiting" in kinds(es)
    with concurrent.futures.ThreadPoolExecutor(24) as pool, concurrent.futures.ThreadPoolExecutor(12) as asking: aside = list(asking.map(one, range(24)))
    assert True in aside and False in aside, aside

def an_answer_that_waits_holds_nothing_and_outlives_its_server(database):
    first = Server(database, ACTIVE_RUNS=1).ready(); second = None; note, call = send()
    try:
        run, stream = first.start(first.session(), "tools " + json.dumps([call])); es = list(stream); [a] = waits_for(es)
        until(lambda: not first.workers(), 3)
        assert outcome(first.ask("say hi"))["status"] == "completed", "its place is free"
        until(lambda: "run waits for approval" in first.output()); assert "failed" not in first.output(), first.output()
        first.kill(); second = Server(database, ACTIVE_RUNS=1).ready()
        time.sleep(1); assert not second.workers() and not note.exists()
        began = time.monotonic(); assert decide(second, run, (a, True, {}))[0] == 200
        rest = goes_on(second, run, es)
        assert outcome(rest)["status"] == "completed" and note.read_text() == "x\n" and time.monotonic() - began < 5, rest
    finally:
        first.kill()
        if second: second.kill()

def an_approval_can_be_given_to_another_server(database):
    first, second = Server(database).ready(), Server(database).ready(); note, call = send()
    try:
        run, stream = first.start(first.session(), "tools " + json.dumps([call])); seen = []
        for e in stream:
            seen.append(e)
            if e["type"] == "approval.asked": assert decide(second, run, ({"approval": e["id"]}, True, {}))[0] == 200
        assert outcome(seen)["status"] == "completed" and note.read_text() == "x\n", seen
        first.kill()
    finally: first.kill(); second.kill()

def a_killed_server_keeps_what_was_approved(database):
    first, second = Server(database).ready(), Server(database).ready(); note, call = send(); slow = FOLDER / f"{uuid.uuid4()}"
    try:
        run, stream = first.start(first.session(), "tools " + json.dumps([["note_safely", {"path": str(slow), "line": "a", "wait_ms": 6000}], call])); seen = []
        for e in stream:
            seen.append(e)
            if e["type"] == "approval.asked": assert decide(first, run, ({"approval": e["id"]}, True, {}))[0] == 200
            if e["type"] == "tool.started": break
        first.kill()
        rest = goes_on(second, run, seen)
        assert outcome(rest)["status"] == "completed" and "approval.asked" not in kinds(rest) and note.read_text() == "x\n", kinds(rest)
    finally: first.kill(); second.kill()

def a_failed_run_does_not_break_the_conversation(s):
    session = s.session()
    assert outcome(s.ask("tools " + json.dumps([["crash", {}]] * 5), session))["status"] == "failed"
    assert outcome(s.ask("say still here", session))["status"] == "completed"
    sent = next(r["messages"] for r in reversed(mock_model.requests) if r["messages"][-1]["content"] == "say still here")
    [asked_for] = [m for m in sent if "tool_calls" in m]; told = [m for m in sent if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in told] == [c["id"] for c in asked_for["tool_calls"]] and "crashed" in told[0]["content"] and "wasn't made" in told[-1]["content"], sent

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
def sent(name, kind, data): return {"name": name, "media_type": kind, "data": base64.b64encode(data).decode()}
def asked(order): return next(r["messages"] for r in reversed(mock_model.requests) if any(order in json.dumps(m["content"], ensure_ascii=False) for m in r["messages"][-1:] + [m for m in r["messages"] if m["role"] == "user"][-1:]))
def conversation(order): return [m for m in asked(order) if m["role"] != "system"]
def system_of(messages): return next((m["content"] for m in messages if m["role"] == "system"), "")

def files_reach_the_model_and_nobody_else(s, database):
    session, name = s.session(), "å \n b.png"
    es = s.ask("say pictures", session, files=[sent(name, "image/jpeg", PNG), sent("c.csv", "text/csv", "å,b".encode())])
    assert outcome(es)["status"] == "completed", es[-1]
    parts = asked("say pictures")[-1]["content"]
    assert parts[0] == {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(PNG).decode()}} and "å,b" in parts[1]["text"], parts
    file = es[0]["data"]["parts"][0]["File"]
    assert (file["name"], file["media_type"], file["data"]) == ("å  b.png", "image/png", ""), file
    reply = s.open("GET", f"/v1/files/{file['id']}")
    assert "max-age" in reply.headers["Cache-Control"] and s.open("GET", "/v1/files/nothing").headers["Cache-Control"] == "no-store"
    assert reply.status == 200 and reply.read() == PNG and reply.headers["Content-Type"] == "image/png" and reply.headers["X-Content-Type-Options"] == "nosniff"
    s.ask("say again", session)
    assert conversation("say again")[0]["content"][0]["image_url"]["url"].endswith(base64.b64encode(PNG).decode())
    other = Server(database, user="eve@example.com").ready()
    try: assert other.call("GET", f"/v1/files/{file['id']}")[0] == 404
    finally: other.kill()
    only_a_file = s.ask("", session, files=[sent("d.png", "image/png", PNG)])
    assert text(only_a_file) == "1 files", text(only_a_file)

def thoughts_code_and_pictures_are_shown_and_saved(s, database):
    session = s.session()
    es = s.ask("draw", session, agent="artist")
    thought = "".join(e["data"]["text"] for e in es if e["type"] == "thought.delta")
    # Whoever joins late doesn't see those before, since they aren't kept.
    assert (thought == "**Planning**\n\nA red dot." or IS_SLOW) and not any("id" in e for e in es if e["type"] == "thought.delta"), es
    parts = {k: v for e in es if e["type"] == "message" and e["data"]["role"] == "assistant" for p in e["data"]["parts"] for k, v in p.items()}
    assert parts["Thought"]["text"].endswith("A red dot.") and parts["Code"]["code"].endswith("plt.show()"), parts
    picture = parts["File"]
    assert picture["id"] and picture["data"] == "", picture
    reply = s.open("GET", f"/v1/files/{picture['id']}")
    assert reply.headers["Content-Type"] == "image/png" and reply.read().startswith(b"\x89PNG")
    seen = [e["data"]["parts"] for e in s.ask("repeat", session, agent="artist") if e["type"] == "message"][-1][0]["Text"]["text"]
    assert "the user was shown a picture" in seen and "plt.show()" in seen and seen.endswith("repeat"), seen
    huge = [p for e in s.ask("huge", session, agent="artist") if e["type"] == "message" for p in e["data"]["parts"]]
    assert any("Code" in p for p in huge) and not any("File" in p for p in huge), str(huge)[:600]
    after = [e["data"]["parts"] for e in s.ask("say after the chart", session) if e["type"] == "message"]
    assert after and "drawn with this code" in json.dumps(conversation("say after the chart")), conversation("say after the chart")
    assert s.call("DELETE", f"/v1/sessions/{session}")[0] == 204 and psql(f"SELECT count(*) FROM files WHERE id = '{picture['id']}'", database) == "0"

def recordings_reach_the_model(s):
    wave = b"RIFF\x24\0\0\0WAVEfmt " + b"\0" * 24
    es = s.ask("say listen", files=[sent("call.wav", "audio/x-wav", wave)])
    assert es[0]["data"]["parts"][0]["File"]["media_type"] == "audio/wav", es[0]
    assert asked("say listen")[-1]["content"][0] == {"type": "input_audio", "input_audio": {"data": base64.b64encode(wave).decode(), "format": "wav"}}

def unusable_files_are_refused(s):
    session = s.session()
    post = lambda *files: s.call("POST", f"/v1/sessions/{session}/runs", {"agent": "trouble", "input": "say x", "files": list(files)})
    for files in ([sent("a.png", "image/png", b"\0\1\2")], [{"name": "a", "media_type": "text/plain", "data": "not base64!"}], [sent("a.txt", "text/plain", b"x")] * 6, [sent("a.txt", "text/plain", b"")]):
        status, body = post(*files)
        assert status == 400 and body["message"], (status, body)
    big = sent("big.pdf", "application/pdf", b"%PDF-1.7" + b"x" * 9_000_000)
    es = s.ask("say big", session, files=[big])
    assert outcome(es)["status"] == "completed", json.dumps(es[1:])[:600]
    assert post(big)[0] == 400
    try: assert post({"name": "huge", "media_type": "text/plain", "data": "A" * 14_700_000})[0] == 413
    except OSError: pass  # refused before all of it was sent

def a_file_that_got_no_answer_is_left_out_later(s):
    session = s.session()
    assert outcome(s.ask("status 400", session, files=[sent("bad.png", "image/png", PNG)]))["status"] == "failed"
    s.ask("say without it", session)
    assert "never got an answer" in json.dumps(conversation("say without it")[0]) and "image_url" not in json.dumps(asked("say without it"))

def pdf(megabytes): return sent("big.pdf", "application/pdf", b"%PDF-1.7\n" + os.urandom(int(megabytes * 1e6)))

def files_without_an_answer_take_no_room(s, database):
    session = s.session()
    assert outcome(s.ask("status 400", session, files=[pdf(9)]))["status"] == "failed"
    # The answer has to go on for as long as it takes to keep the file, which is long in an emulator.
    run, stream = s.start(session, "say " + "w " * (900 if IN_ITEMS else 60))
    next(e for e in stream if e["type"] == "text.delta")
    assert s.add(run, "say never", files=[pdf(9)]) == 202
    s.call("DELETE", f"/v1/runs/{run}"); list(stream)
    assert outcome(s.ask("say seen", session, files=[pdf(9)]))["status"] == "completed"
    assert psql(f"SELECT count(*) FROM files WHERE session = '{session}'", database) == "2"

def large_files_go_along_with_steps_and_during_a_run(s):
    es = s.ask("flow " + json.dumps({"questions": ["say one"]}), files=[pdf(1.5)])
    assert outcome(es)["status"] == "completed", es[-1]
    run, stream = s.start(s.session(), "say " + "w " * 20)
    assert s.add(run, "say two", files=[pdf(1.5)]) == 202
    es = list(stream)
    assert outcome(es)["status"] == "completed" and text(es).endswith("two "), es[-1]

def heavy_runs_take_turns(database):
    s = Server(database).ready()
    try:
        big = pdf(9)
        heavy = lambda words: s.start(s.session(), "say " + "w " * words, files=[big])
        long, short = (700, 200) if IS_SLOW else (400, 50) if os.environ.get("STORAGE") == "cosmos" else (160, 50)
        first, second = heavy(long), heavy(long)
        for _, stream in (first, second): next(e for e in stream if e["type"] == "text.delta")
        light, light_stream = s.start(s.session(), "say " + "w " * short)
        assert s.add(light, "say seen", files=[big]) == 202
        third, third_stream = heavy(5)
        until(lambda: psql("SELECT status FROM runs ORDER BY created_at", database).split() == ["running", "running", "queued", "queued"], 40 if IS_SLOW else 10)
        asked = time.monotonic()
        assert s.call("DELETE", f"/v1/runs/{third}")[0] == 202
        assert outcome(list(third_stream))["status"] == "cancelled" and time.monotonic() - asked < 1.5
        _, fourth_stream = heavy(5)
        list(light_stream); es = list(s.follow(light))
        assert outcome(es)["status"] == "completed" and text(es).split() == ["w"] * short + ["seen"], es[-1]
        for stream in (first[1], second[1], fourth_stream): assert outcome(list(stream))["status"] == "completed"
    finally: s.kill()

def oversized_requests_are_refused(s, database):
    session = s.session()
    post = lambda body: s.call("POST", f"/v1/sessions/{session}/runs", {"agent": "trouble"} | body)
    status, body = post({"input": "say " + "x" * 300_000})
    assert status == 400 and "text file" in body["message"], (status, body)
    assert s.call("POST", "/a2a/trouble", {"method": "SendMessage", "id": 1, "params": [0] * 200_000})[0] == 413
    said = {"threadId": uuid.uuid4().hex, "messages": [{"role": r, "content": "x" * 250_000} for r in ("user", "assistant") * 3] + [{"role": "user", "content": "say x"}]}
    assert s.call("POST", "/ag-ui/trouble", said)[0] == 413
    s.ask("say x", session)
    many = "hex(zeroblob(500000))" if IN_FILE else "repeat('x', 1000000)"
    if IN_ITEMS: item_stores.made_longer(database, session, 17_000_000)
    else:
        for n in range(17): psql(f"INSERT INTO events SELECT id, {1000 + n}, 'message', {many} FROM runs WHERE session = '{session}'", database)
    status, body = post({"input": "say y"})
    assert status == 400 and "too long" in body["message"], (status, body)

def a_program_hears_that_its_conversation_was_deleted(s, database):
    words = uuid.uuid4().hex
    reply = s.open("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ask_trouble", "arguments": {"question": f"say {words} " + "w " * 200}}})
    session = psql(f"SELECT session FROM runs JOIN events ON run = id WHERE body LIKE '%{words}%' LIMIT 1", database)
    assert s.call("DELETE", f"/v1/sessions/{session}")[0] == 204
    asked = time.monotonic(); said = reply.read().decode()
    assert "The conversation was deleted." in said and time.monotonic() - asked < 3, said[-300:]

def a_program_hears_that_its_queued_conversation_was_deleted(database):
    s = Server(database, ACTIVE_RUNS=1).ready()
    try:
        busy, stream = s.start(s.session(), "say " + "w " * 400); next(e for e in stream if e["type"] == "text.delta")
        a_program_hears_that_its_conversation_was_deleted(s, database)
        assert s.call("DELETE", f"/v1/runs/{busy}")[0] == 202
    finally: s.kill()

def words_during_a_run_are_answered_in_it(s):
    session = s.session()
    run, stream = s.start(session, "say " + "w " * 30)
    assert s.add(run, "say and more") == 202
    es = list(stream)
    assert outcome(es)["status"] == "completed" and text(es).split() == ["w"] * 30 + ["and", "more"], text(es)
    assert [e["data"]["role"] for e in es if e["type"] == "message"] == ["user", "assistant", "user", "assistant"]
    assert s.add(run, "say too late") == 409 and s.add("nothing", "say x") == 404 and s.add(run, " ") == 400
    s.ask("say next", session)
    assert [m["role"] for m in conversation("say next")] == ["user", "assistant", "user", "assistant", "user"]

def words_nobody_read_are_dropped_with_the_run(s):
    session = s.session()
    run, stream = s.start(session, "say " + "w " * 60)
    next(e for e in stream if e["type"] == "text.delta")
    assert s.add(run, "say never read") == 202
    assert s.call("DELETE", f"/v1/runs/{run}")[0] == 202
    es = list(stream)
    assert outcome(es)["status"] == "cancelled" and "never read" not in json.dumps([e["data"] for e in es]), es[-3:]
    es = list(events(s.open("POST", f"/v1/runs/{run}/resume", {})))
    assert outcome(es)["status"] == "completed" and "never read" not in json.dumps([e["data"] for e in es]), es[-1]

def no_words_are_lost_at_the_end_of_a_run(s):
    def one(i, pause):
        run, stream = s.start(s.session(), "say a b")
        time.sleep(i * pause)
        accepted = s.add(run, f"say extra{i}")
        es = list(stream)
        assert outcome(es)["status"] == "completed", es[-1]
        assert accepted in (202, 409) and (f"extra{i}" in text(es)) == (accepted == 202), (accepted, text(es))
        assert kinds(es).count("run.finished") == 1
        return accepted
    # A slow database makes the runs longer.
    for pause in (0.012, 0.06, 0.2):
        with concurrent.futures.ThreadPoolExecutor(8) as pool: answers = list(pool.map(lambda i: one(i, pause), range(40)))
        if len(set(answers)) == 2: break
    assert len(set(answers)) == 2, answers
    return f"{answers.count(202)} in time, {answers.count(409)} too late"

def facts_are_remembered_until_forgotten(s, database):
    s.ask('tools [["remember", {"fact": "Likes tea"}], ["remember", {"fact": "Likes tea"}]]')
    facts = [f for f in s.call("GET", "/v1/facts")[1]["facts"] if f["text"] == "Likes tea"]
    assert len(facts) == 1, facts
    s.ask("say hello facts")
    assert f"[{facts[0]['id']}] Likes tea" in system_of(asked("say hello facts"))
    other = Server(database, user="eve@example.com").ready()
    try:
        assert other.call("GET", "/v1/facts")[1]["facts"] == [] and other.call("DELETE", f"/v1/facts/{facts[0]['id']}")[0] == 404
        assert results(approved(other, 'tools [["forget", {"number": %d, "fact": "%s"}]]' % (facts[0]["id"], facts[0]["text"])))[0]["is_error"], "nobody forgets what someone else said"
    finally: other.kill()
    es = approved(s, 'tools [["forget", {"number": %d, "fact": "Likes cats"}], ["forget", {"number": %d, "fact": "likes tea "}], ["remember", {"fact": "%s"}]]' % (facts[0]["id"], facts[0]["id"], "x" * 501))
    assert [r["is_error"] for r in results(es)] == [True, False, True], results(es)
    assert not any(f["text"] == "Likes tea" for f in s.call("GET", "/v1/facts")[1]["facts"])

def starting_leaves_the_tables_alone(database):
    version = lambda: psql("SELECT count(*), min(version) FROM schema_is", database)
    first = Server(database).ready(); before = version()
    reader = subprocess.Popen([os.environ.get("PSQL", "psql"), "-qAt", "-d", database, "-c", "BEGIN; SELECT count(*) FROM runs, sessions; SELECT pg_sleep(5); COMMIT"], stdout=subprocess.DEVNULL)
    time.sleep(0.5); began = time.monotonic(); second = Server(database).ready(); took = time.monotonic() - began
    waited = reader.poll() is not None; reader.wait(); first.kill(); second.kill()
    assert not waited and version() == before and before.startswith("1|"), (took, before)

def documents_can_be_searched(s, database):
    def found(s, words):
        es = s.ask("tools " + json.dumps([["search_documents", {"question": "", "words": words}]]))
        assert results(es), json.dumps(es)[-900:]
        return results(es)[0]
    add = lambda name, kind, data: s.call("POST", "/v1/documents", sent(name, kind, data))
    guide = "# Resor\n\nResor bokas av den som reser. Hotell får kosta 1500 kronor.\n\n# Food\n\nMeals are reimbursed, but it's not the case for O'Brien & co."
    status, body = add("Guide.md", "text/markdown", guide.encode())
    assert status == 201 and [(d["name"], d["status"]) for d in body["documents"]] == [("Guide.md", "ready")], body
    assert "1500 kronor" in found(s, "hotellet kostnad")["content"] and "[Guide.md, passage 1 of 2]" in found(s, "boka resa")["content"]
    assert "Meals" in found(s, "reimbursing a meal' | & !")["content"] and found(s, "the and")["is_error"] and found(s, "")["is_error"] and found(s, "zebra")["is_error"]
    es = s.ask('tools [["read_document", {"name": "Guide.md", "from_passage": 2}], ["read_document", {"name": "Guide.md", "from_passage": 3}]]')
    assert [r["is_error"] for r in results(es)] == [False, True] and "Hotell" not in results(es)[0]["content"]
    assert "- Guide.md" in system_of(asked("read_document"))
    assert add("Report.pdf", "application/pdf", b"%PDF-1.7\nThe quarterly walrus report.")[0] == 201
    until(lambda: {d["name"]: d["status"] for d in s.call("GET", "/v1/documents")[1]["documents"]}["Report.pdf"] == "ready")
    assert "quarterly walrus" in found(s, "walruses")["content"]
    called = lambda name: sorted(d["status"] for d in s.call("GET", "/v1/documents")[1]["documents"] if d["name"] == name)
    for _ in range(2):
        add("Report.pdf", "application/pdf", b"%PDF-1.7\n")
        until(lambda: called("Report.pdf") == ["failed", "ready"])
        assert "quarterly walrus" in found(s, "walruses")["content"]
    add("Report.pdf", "application/pdf", b"%PDF-1.7\nThe yearly walrus report.")
    until(lambda: called("Report.pdf") == ["ready"])
    assert "yearly walrus" in found(s, "walruses")["content"]
    assert not any("walrus report" in c["title"] or c["title"] == "Report.pdf" for c in s.call("GET", "/v1/sessions")[1]["sessions"])
    assert psql("SELECT count(*) FROM files WHERE name = 'Report.pdf'", database) == "0"
    assert add("empty.pdf", "application/pdf", b"%PDF-1.7\n")[0] == 201
    until(lambda: {d["name"]: d["status"] for d in s.call("GET", "/v1/documents")[1]["documents"]}["empty.pdf"] == "failed")
    assert add("a.png", "image/png", PNG)[0] == 400
    long = " ".join(f"word{i}" for i in range(40_000))
    assert add("Long.txt", "text/plain", long.encode())[0] == 201 and "word39999" in found(s, "word39999")["content"]
    pages = int(psql("SELECT count(*) FROM passages JOIN documents ON id = document WHERE name = 'Long.txt'", database))
    assert pages > 200 and f"passage {pages} of {pages}" in found(s, "word39999")["content"]
    status, refused = add("Longest.txt", "text/plain", b"word " * 700_000)
    assert status == 400 and "3 MB" in refused["message"], (status, refused)
    other = Server(database, user="eve@example.com").ready()
    try:
        assert found(other, "walruses")["is_error"] and other.call("GET", "/v1/documents")[1]["documents"] == []
        assert other.call("DELETE", f"/v1/documents/{body['documents'][0]['id']}")[0] == 404
    finally: other.kill()
    add("Guide.md", "text/markdown", b"Nothing here now")
    assert found(s, "hotell")["is_error"] and len(s.call("GET", "/v1/documents")[1]["documents"]) == 4
    for d in s.call("GET", "/v1/documents")[1]["documents"]: assert s.call("DELETE", f"/v1/documents/{d['id']}")[0] == 204
    assert found(s, "walruses")["is_error"]

def documents_are_found_by_what_they_mean(database):
    def found(s, question, words=""): return results(s.ask("tools " + json.dumps([["search_documents", {"question": question, "words": words}]])))[0]
    unlearned = lambda: psql("SELECT count(*) FROM passages WHERE meaning IS NULL", database)
    guide = "# Hotell\n\nHögst 1500 kronor.\n\n# Mat\n\nLunch ingår.\n\n# Kod\n\nThis is indigestible."
    before = Server(database).ready()
    assert before.call("POST", "/v1/documents", sent("Guide.md", "text/markdown", guide.encode()))[0] == 201
    assert found(before, "What may accommodation cost?", "accommodation")["is_error"] and unlearned() == "3"
    before.kill()
    s = Server(database, EMBEDDINGS_URL=f"http://127.0.0.1:{MODEL_PORT}/m:batchEmbedContents", GOOGLE_TOKEN="t").ready()
    try:
        until(lambda: unlearned() == "0")
        assert any(t.startswith("title: Guide.md | text: # Hotell") for texts in mock_model.embedded for t in texts), mock_model.embedded
        assert found(s, "What may accommodation cost?")["content"].count("[Guide.md") == 1 and "1500" in found(s, "What may accommodation cost?")["content"]
        assert found(s, "Who won in 1994?")["is_error"] and "indigestible" in found(s, "", "indigestible")["content"]
        both = found(s, "May I bring a puppy? When do we eat?", "kronor")["content"]
        assert "1500" in both, both
        mock_model.embedding_status = 503
        assert "1500" in found(s, "What may accommodation cost?", "kronor")["content"] and "meaning wasn't found" in s.output()
    finally: mock_model.embedding_status = 200; s.kill()
    other = Server(database, EMBEDDINGS_URL=f"http://127.0.0.1:{MODEL_PORT}/v1/embeddings", EMBEDDINGS_MODEL="m").ready()
    try: assert "Lunch" in found(other, "When do we eat?")["content"]
    finally: other.kill()

def long_conversations_are_shortened_once(s):
    session = s.session()
    for i in range(3): s.ask(f"say answer{i} " + "word " * 25, session, agent="brief")
    es = s.ask("say final", session, agent="brief")
    assert "history.shortened" in kinds(es) and text(es) == "final ", kinds(es)
    sent = conversation("say final")
    assert "summary of " in sent[0]["content"] and [m["role"] for m in sent] == ["user", "assistant", "user"], sent
    es = s.ask("say after all that", session, agent="trouble")
    sent = conversation("say after all that")
    assert "summary of " in sent[0]["content"] and [m["content"] for m in sent[-3:]] == ["say final", "final ", "say after all that"], sent
    shown = s.call("GET", f"/v1/sessions/{session}/runs")[1]["runs"]
    assert len(shown) == 5 and "answer0" in json.dumps(shown[0])

def search_suggestions_get_a_page_of_their_own(s, database):
    run, stream = s.start(s.session(), "say x"); list(stream)
    source = {"Sources": {"links": [{"title": "A", "url": "https://a.example"}], "marks": [], "suggestions": "<style>.chip{}</style><script>alert(1)</script>"}}
    second_last_event_is(database, run, json.dumps({"role": "assistant", "parts": [source]}, separators=(",", ":")))
    reply = s.open("GET", f"/v1/runs/{run}/suggestions"); page = reply.read().decode()
    assert reply.status == 200 and ".chip" in page and "sandbox" in reply.headers["Content-Security-Policy"] and "script-src" not in reply.headers["Content-Security-Policy"]
    assert "chip" not in json.dumps([e["data"] for e in s.follow(run)])

SHARED = [an_agent_asks_and_waits_for_an_answer, a_workflow_has_a_form_filled_in, what_strangers_write_is_kept_from_the_model, an_agent_works_until_its_list_is_done, a_tool_waits_for_approval, what_is_declined_never_happens, an_answer_waits_for_all_its_approvals, a_decision_counts_once_and_only_from_its_user, a_quick_approval_is_not_put_aside, a_tool_can_be_approved_for_the_whole_conversation,
          writing_something_else_declines, a_waiting_answer_can_be_stopped_and_asks_again, steps_wait_while_others_go_on, a_workflow_waits_for_a_person,
          only_what_is_written_after_the_question_declines, an_approval_is_only_for_the_text_that_was_shown, nothing_is_lost_in_the_moment_an_answer_is_put_aside,
          a_layer_around_the_agents_can_refuse, an_answer_can_start_over_from_a_step, a_graph_goes_in_circles_and_starts_over, thoughts_code_and_pictures_are_shown_and_saved, recordings_reach_the_model, files_go_along_with_the_steps_of_a_workflow, files_without_an_answer_take_no_room, large_files_go_along_with_steps_and_during_a_run, oversized_requests_are_refused, a_program_hears_that_its_conversation_was_deleted, files_reach_the_model_and_nobody_else, unusable_files_are_refused, a_file_that_got_no_answer_is_left_out_later, words_during_a_run_are_answered_in_it, words_nobody_read_are_dropped_with_the_run, no_words_are_lost_at_the_end_of_a_run, facts_are_remembered_until_forgotten,
          documents_can_be_searched, long_conversations_are_shortened_once, search_suggestions_get_a_page_of_their_own,
          streams_text_as_it_is_written, replays_a_finished_run, reconnects_without_losing_or_repeating_text, remembers_the_conversation, uses_tools_as_the_signed_in_user, only_harmless_tools_run_side_by_side,
          a_crashing_tool_is_reported_to_the_model, a_tool_that_always_crashes_ends_the_run, a_program_calls_tools, a_tool_that_crashes_in_a_program_is_reported, the_next_question_knows_what_was_done_before_a_stop, a_workflow_keeps_its_steps_apart, a_failed_run_can_be_continued, an_impossible_position_is_harmless, long_answers_arrive_whole_even_when_read_slowly, a_long_conversation_comes_in_parts,
          a_running_answer_is_only_told_once, a_worker_waits_until_its_tool_call_is_saved, conversations_are_listed_and_deleted, a_tool_that_prints_fails_the_run, model_errors_reach_the_user, a_run_can_be_cancelled, one_run_at_a_time, bad_requests_are_refused,
          unusual_text_survives, closed_browsers_are_forgotten, many_runs_at_once, a_failed_run_does_not_break_the_conversation, others_cannot_see_it]
OWN = [an_answer_that_waits_holds_nothing_and_outlives_its_server, an_approval_can_be_given_to_another_server, a_killed_server_keeps_what_was_approved,
       documents_are_found_by_what_they_mean, another_server_can_show_a_run, heavy_runs_take_turns, starting_leaves_the_tables_alone, a_killed_server_loses_nothing, a_lost_database_connection_does_not_stop_a_run, viewers_of_a_deleted_conversation_are_let_go, the_worker_of_a_deleted_conversation_is_stopped, a_program_hears_that_its_queued_conversation_was_deleted, a_deployment_in_mid_answer_loses_nothing, a_short_answer_finishes_during_shutdown, a_run_that_takes_too_long_is_stopped, a_killed_workflow_repeats_nothing_that_finished,
       a_tool_that_takes_too_long_is_reported_to_the_model, a_killed_program_goes_on_where_it_was, a_program_may_take_longer_than_one_tool, old_conversations_are_deleted,
       runs_wait_for_a_free_place, a_server_waits_for_a_file_that_is_taken, sign_in_cannot_be_switched_off_on_cloud_run, requests_without_a_token_are_refused, iap_tokens_are_checked]

NEEDS_POSTGRES = [a_lost_database_connection_does_not_stop_a_run, starting_leaves_the_tables_alone]
NEEDS_NO_ITEMS = [a_server_waits_for_a_file_that_is_taken]

def main():
    wanted = sys.argv[2:] or os.environ.get("CHECKS", "").split()
    unknown = set(wanted) - {t.__name__ for t in OWN + SHARED}
    if unknown: sys.exit(f"no such test: {', '.join(sorted(unknown))}")
    # SHARD=2/3 is the second third of the checks.
    shard, shards = map(int, os.environ.get("SHARD", "1/1").split("/"))
    mine = {t.__name__ for i, t in enumerate(OWN + SHARED) if i % shards == shard - 1}
    chosen = lambda tests: [t for t in tests if (t.__name__ in wanted if wanted else t.__name__ in mine) and not ((IN_FILE or IN_ITEMS) and t in NEEDS_POSTGRES) and not (IN_ITEMS and t in NEEDS_NO_ITEMS)]
    mock_model.start(MODEL_PORT)
    prefix = f"agent_test_{os.getpid()}"
    databases = {t.__name__: f"{prefix}_{i}" for i, t in enumerate(OWN)} | {"shared": f"{prefix}_shared"}
    needed = [databases[t.__name__] for t in chosen(OWN)] + ([databases["shared"]] if chosen(SHARED) else [])
    for d in needed: psql(f"CREATE DATABASE {d}")
    shared = Server(databases["shared"], ACTIVE_RUNS=40).ready() if chosen(SHARED) else None

    def attempt(test):
        began = time.monotonic()
        try:
            if test in OWN: note = test(databases[test.__name__])
            elif test.__code__.co_argcount == 2: note = test(shared, databases["shared"])
            else: note = test(shared)
            return test.__name__, None, note or "", time.monotonic() - began
        except Exception as problem:
            return test.__name__, f"{type(problem).__name__}: {problem}"[:900] + f" (line {problem.__traceback__.tb_next.tb_lineno if problem.__traceback__.tb_next else '?'})", "", time.monotonic() - began

    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("AT_ONCE", "8"))) as pool:
        results = list(pool.map(attempt, chosen(OWN) + chosen(SHARED)))
    if shared:
        shared.stop()
        try: clean = shared.process.wait(10) == 0
        except subprocess.TimeoutExpired: clean = False; shared.kill()
        results.append(("the_shared_server_stops_cleanly", None if clean else "exit " + str(shared.process.returncode), "", 0))
        if any(r[1] for r in results): print("--- shared server log\n" + shared.output()[-2500:])
    for d in needed: psql(f"DROP DATABASE {d} WITH (FORCE)")
    for name, problem, note, seconds in results:
        print(f"{'FAIL' if problem else 'ok  '} {name.replace('_', ' ')} ({seconds:.1f} s){': ' + (problem or note) if problem or note else ''}")
    failed = sum(1 for r in results if r[1])
    print(f"{len(results) - failed} passed, {failed} failed")
    sys.exit(bool(failed))

if __name__ == "__main__": main()
