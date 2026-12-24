"""Runs Claude Code as an agent, against a stand-in for the model.

It's the real program if `claude` is installed, and otherwise a small one that says the same lines.

    python3 tests/claude_code_tests.py PATH_TO_TESTBED
"""
import http.server, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, uuid

HERE = pathlib.Path(__file__).resolve().parent
asked = []

def stream(blocks, stop):
    usage = {"input_tokens": 10, "output_tokens": 1, "cache_read_input_tokens": 5, "cache_creation_input_tokens": 0}
    yield {"type": "message_start", "message": {"id": f"msg_{uuid.uuid4().hex}", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}}
    for i, b in enumerate(blocks):
        start, delta = ({"type": "text", "text": ""}, {"type": "text_delta", "text": b}) if isinstance(b, str) else ({"type": "tool_use", "id": b[0], "name": b[1], "input": {}}, {"type": "input_json_delta", "partial_json": json.dumps(b[2])})
        yield {"type": "content_block_start", "index": i, "content_block": start}
        yield {"type": "content_block_delta", "index": i, "delta": delta}
        yield {"type": "content_block_stop", "index": i}
    yield {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 7}}
    yield {"type": "message_stop"}

def reply_to(messages):
    """What the model says. `messages` are as in the API."""
    text = json.dumps(messages[-1:] if "tool_result" in json.dumps(messages[-1]) else messages[-2:])
    n = len(asked)
    if "tool_result" in text: return ["All done."], "end_turn"
    if "use both" in text or "Make it again" in text:
        return ["Let me look.", (f"toolu_{n}a", "mcp__own__whoami", {}), (f"toolu_{n}b", "Bash", {"command": "echo made >> made.txt; echo hello $DATABASE_PASSWORD", "description": "Make a file"})], "tool_use"
    if "send it" in text: return [(f"toolu_{n}", "mcp__own__send", {"path": "sent.txt", "line": "sent"})], "tool_use"
    if "which colour" in text: return [(f"toolu_{n}", "AskUserQuestion", {"questions": [{"question": "Which colour?", "header": "Colour", "multiSelect": False, "options": [{"label": "Red", "description": "Warm"}, {"label": "Blue", "description": "Cool"}]}]})], "tool_use"
    seen = json.dumps(messages, ensure_ascii=False)
    return [f"I know {seen.count('remember Åsa')} of them."], "end_turn"

class Model(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append(body)
        if "refuse me" in json.dumps(body["messages"][-2:]):
            return self.answer(401, "application/json", b'{"type":"error","error":{"type":"authentication_error","message":"no"}}')
        self.answer(200, "text/event-stream", "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in stream(*reply_to(body["messages"]))).encode())

    def do_GET(self): self.answer(404, "text/plain", b"")
    do_HEAD = do_GET

    def answer(self, status, kind, data):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_): pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
threading.Thread(target=server.serve_forever, daemon=True).start()

class Place:
    """A folder to work in, with a memory of its own."""
    def __init__(self):
        self.folder = tempfile.TemporaryDirectory(prefix="claude-code-", ignore_cleanup_errors=True)
        self.root = pathlib.Path(self.folder.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.root), "CLAUDE_CONFIG_DIR": str(self.root / "config"), "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}", "ANTHROPIC_API_KEY": "sk-ant-not-a-real-key",
                    "CLAUDE_FOLDER": str(self.work), "CLAUDE_PROGRAM": PROGRAM, "DATABASE_PASSWORD": "hidden"}

    def run(self, *added, history=(), decide=None, **progress):
        """The events of one run. `decide` gives the answer to a proposal, or None to stop the worker there."""
        added = [said(a) if isinstance(a, str) else a for a in added]
        job = {"agent": "coder", "caller": {"id": "1", "email": "ada@example.com"}, "history": list(history), "progress": {"added": added} | progress}
        worker = subprocess.Popen([sys.argv[1], "worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env, start_new_session=True)
        too_long = threading.Timer(40, lambda: os.killpg(worker.pid, 9))
        too_long.start()
        events, proposals = [], []
        try:
            def tell(m): worker.stdin.write(m + "\n"); worker.stdin.flush()
            tell(json.dumps(job))
            for line in worker.stdout:
                line = json.loads(line)
                if line == "Committing": tell("saved")
                elif isinstance(line, dict) and "Asking" in line:
                    ask = line["Asking"]["ask"]
                    if ask == "Heard": tell("{}"); continue
                    [p] = ask["Decide"]["proposals"]
                    proposals.append(p)
                    d = decide(p) if decide else {"verdict": "approved"}
                    if d is None: break
                    tell(json.dumps({"decisions": [{"id": p["id"]} | d]}))
                else: events.append(line["Happened"]["event"] if isinstance(line, dict) and "Happened" in line else line)
        finally:
            too_long.cancel()
            try: os.killpg(worker.pid, 9)
            except (ProcessLookupError, PermissionError): pass  # It has ended.
            worker.communicate()
        return events, proposals

def said(text): return {"role": "user", "parts": [{"Text": {"text": text}}]}
def added_in(events): return [e["MessageAdded"]["message"] for e in events if isinstance(e, dict) and "MessageAdded" in e]
def parts_in(messages, kind): return [p[kind] for m in messages for p in m["parts"] if kind in p]
def text_of(message): return "".join(p["Text"]["text"] for p in message["parts"] if "Text" in p)
def names(events): return [e if isinstance(e, str) else next(iter(e)) for e in events]

def it_uses_its_own_tools_and_ours():
    place = Place()
    events, proposals = place.run("use both", decide=lambda p: {"verdict": "approved", "note": "Fine"})
    assert events[-1] == "Finished", events[-1]
    [p] = proposals
    assert p["name"] == "Bash" and json.loads(p["args"])["command"].startswith("echo made"), p
    first, results, last = added_in(events)
    assert [c["name"] for c in parts_in([first], "ToolCall")] == ["whoami", "Bash"] and text_of(first) == "Let me look."
    got = parts_in([results], "ToolResult")
    assert [(r["content"].strip(), r["is_error"], r["note"]) for r in got] == [("1 ada@example.com", False, ""), ("hello", False, "Fine")], got
    assert text_of(last) == "All done." and (place.work / "made.txt").read_text() == "made\n"
    order = names(events)
    assert order.index("MessageAdded") < order.index("ToolStarted") and order.count("ToolStarted") == order.count("ToolFinished") == 2, order
    assert order.count("ModelAsked") == order.count("TokensUsed") == 2, order
    usage = [e["TokensUsed"]["usage"] for e in events if isinstance(e, dict) and "TokensUsed" in e]
    assert usage == [{"input_tokens": 15, "output_tokens": 7, "cached_input_tokens": 5}] * 2, usage
    assert "".join(e["TextDelta"]["text"] for e in events if isinstance(e, dict) and "TextDelta" in e) == "Let me look.All done."

def it_remembers_the_conversation():
    place = Place()
    events, _ = place.run("remember Åsa")
    history = [said("remember Åsa"), *added_in(events)]
    assert len(parts_in(history, "Opaque")) == 1, history
    events, _ = place.run("and now?", history=history)
    assert text_of(added_in(events)[-1]) == "I know 1 of them.", events
    assert "The conversation so far" not in json.dumps(asked[-1]["messages"])
    meanwhile = [*history, said("someone else"), {"role": "assistant", "parts": [{"Text": {"text": "I am another agent."}}]}]
    place.run("and now?", history=meanwhile)
    assert "Meanwhile in this conversation" in json.dumps(asked[-1]["messages"]) and "I am another agent." in json.dumps(asked[-1]["messages"])

def it_reads_up_if_its_memory_is_gone():
    events, _ = Place().run("remember Åsa")
    events, _ = Place().run("and now?", history=[said("remember Åsa"), *added_in(events)])
    assert events[-1] == "Finished" and text_of(added_in(events)[-1]) == "I know 1 of them.", events
    assert "The conversation so far" in json.dumps(asked[-1]["messages"])

def nothing_is_done_against_a_no():
    place = Place()
    events, _ = place.run("use both", decide=lambda p: {"verdict": "declined", "note": "Not today"})
    _, bash = parts_in(added_in(events), "ToolResult")
    assert bash["is_error"] and "Not today" in bash["content"] and not (place.work / "made.txt").exists(), bash
    events, proposals = place.run("send it", decide=lambda p: {"verdict": "nobody_to_ask"})
    assert proposals[0]["name"] == "send" and parts_in(added_in(events), "ToolResult")[0]["is_error"] and not (place.work / "sent.txt").exists()

def a_yes_counts_after_a_restart():
    place = Place()
    question = said("use both")
    events, [p] = place.run(question, decide=lambda p: None)
    so_far = [question, *added_in(events)]
    assert len(so_far) == 2 and not (place.work / "made.txt").exists(), so_far
    whoami = next(e["ToolFinished"] for e in events if isinstance(e, dict) and "ToolFinished" in e)
    done = [{"ToolResult": whoami}]
    events, proposals = place.run(*so_far, decisions=[{"id": p["id"], "verdict": "approved"}], results=done, started=[whoami["id"]])
    assert events[-1] == "Finished" and proposals == [], (events[-1], proposals)
    assert (place.work / "made.txt").read_text() == "made\n"
    settled = added_in(events)[0]
    assert settled["role"] == "tool" and [r["is_error"] for r in parts_in([settled], "ToolResult")] == [False, False], settled

def an_interrupted_command_is_not_run_again():
    place = Place()
    question = said("use both")
    events, [p] = place.run(question)
    first = added_in(events)[0]
    whoami = next(e["ToolFinished"] for e in events if isinstance(e, dict) and "ToolFinished" in e)
    started = [e["ToolStarted"]["id"] for e in events if isinstance(e, dict) and "ToolStarted" in e]
    events, proposals = place.run(question, first, decisions=[{"id": p["id"], "verdict": "approved"}], results=[{"ToolResult": whoami}], started=started)
    assert events[-1] == "Finished" and proposals == [] and (place.work / "made.txt").read_text() == "made\n", (events[-1], proposals)
    unknown = parts_in(added_in(events), "ToolResult")[-1]
    assert unknown["id"] == p["id"] and unknown["is_error"], unknown

def our_tools_ask_even_if_the_folder_allows_them():
    place = Place()
    (place.work / ".claude").mkdir()
    (place.work / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": ["mcp__own__send", "mcp__own"]}}))
    _, [p] = place.run("send it", decide=lambda p: {"verdict": "declined"})
    assert p["name"] == "send" and not (place.work / "sent.txt").exists(), p

def its_questions_become_forms():
    events, [p] = Place().run("which colour", decide=lambda p: {"verdict": "approved", "answer": json.dumps({"question_1": "Blue"})})
    form = json.loads(p["form"])
    assert form["properties"]["question_1"]["enum"] == ["Red", "Blue"] and form["required"] == ["question_1"], form
    assert events[-1] == "Finished" and "Blue" in parts_in(added_in(events), "ToolResult")[0]["content"], events

def it_gets_no_other_secrets_and_says_what_went_wrong():
    place = Place()
    events, _ = place.run("refuse me")
    assert "Failed" in names(events) and events[-1]["Failed"]["kind"] == "the provider didn't accept the credentials", events
    place.env["CLAUDE_PROGRAM"] = "/nowhere/claude"
    events, _ = place.run("hello")
    assert "Failed" in names(events) and events[-1]["Failed"]["why"].startswith("The connection to the model"), events

CHECKS = [it_uses_its_own_tools_and_ours, it_remembers_the_conversation, it_reads_up_if_its_memory_is_gone, nothing_is_done_against_a_no, a_yes_counts_after_a_restart, an_interrupted_command_is_not_run_again, our_tools_ask_even_if_the_folder_allows_them, its_questions_become_forms, it_gets_no_other_secrets_and_says_what_went_wrong]

if __name__ == "__main__":
    PROGRAM = os.environ.get("CLAUDE") or shutil.which("claude") or str(HERE / "claude_stand_in.py")
    print("with", PROGRAM)
    failed = 0
    for check in [c for c in CHECKS if len(sys.argv) < 3 or sys.argv[2] in c.__name__]:
        try: check(); print("ok  ", check.__name__.replace("_", " "))
        except Exception as e: failed += 1; print("FAIL", check.__name__.replace("_", " "), f"line {e.__traceback__.tb_next.tb_lineno if e.__traceback__.tb_next else '?'}", type(e).__name__, str(e)[:1500])
    sys.exit(bool(failed))
