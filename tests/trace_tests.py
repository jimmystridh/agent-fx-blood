# /// script
# requires-python = ">=3.12"
# dependencies = ["opentelemetry-proto>=1.30"]
# ///
"""Runs the testbed server with a stand-in for a trace receiver, which checks everything it gets
against OpenTelemetry's own types. Needs the same Postgres settings as server_tests.py.

    uv run tests/trace_tests.py TESTBED_PROGRAM
"""
import base64, collections, concurrent.futures, datetime, http.server, json, os, threading, time
from google.protobuf.json_format import ParseDict
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
os.environ.setdefault("FIRST_PORT", "19600")
from server_tests import MODEL_PORT, Server, free_port, mock_model, outcome, psql, until

class Receiver(http.server.ThreadingHTTPServer):
    """`mood` is "well", "refusing", "busy" or "hanging"."""
    daemon_threads = True

    def __init__(self, mood="well"):
        self.mood, self.bodies, self.spans, self.metrics, self.logs, self.headers, self.problems = mood, [], [], [], [], [], []
        super().__init__(("127.0.0.1", free_port()), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self): return f"http://127.0.0.1:{self.server_address[1]}/v1/traces"

    @property
    def metrics_url(self): return self.url.replace("traces", "metrics")

    @property
    def logs_url(self): return self.url.replace("traces", "logs")

    def of(self, run): return [s for s in self.spans if s["traceId"] == run]

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def do_POST(self):
        content = self.rfile.read(int(self.headers["Content-Length"])); body = content.decode(errors="replace")
        if self.server.mood == "hanging": time.sleep(60); return
        if self.server.mood in ("refusing", "busy"): self.send_response(403 if self.server.mood == "refusing" else 503); self.end_headers(); return
        try:
            if self.path == "/v1/logs":
                assert self.headers["Content-Type"] == "application/x-protobuf"
                self.server.bodies.append(body); self.server.headers.append(dict(self.headers)); parsed = ExportLogsServiceRequest.FromString(content)
                original = parsed.SerializeToString()
                parsed.DiscardUnknownFields()
                assert parsed.SerializeToString() == original, "unknown fields in OTLP logs"
                self.server.logs += [(l.body.string_value, l) for r in parsed.resource_logs for scope in r.scope_logs for l in scope.log_records]
                self.server.named = {a.key: a.value.string_value for r in parsed.resource_logs for a in r.resource.attributes}
                self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers(); return
            request = json.loads(body)
            if self.path == "/v1/metrics":
                parsed = ParseDict(request, ExportMetricsServiceRequest())
                self.server.metrics += [(m.name, m.unit, p) for r in parsed.resource_metrics for scope in r.scope_metrics for m in scope.metrics for p in m.histogram.data_points]
                self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers(); return
            spans = [s for r in request["resourceSpans"] for scope in r["scopeSpans"] for s in scope["spans"]]
            self.server.bodies.append(body); self.server.headers.append(dict(self.headers)); self.server.spans += json.loads(json.dumps(spans))
            for s in spans:
                for key in ("traceId", "spanId", "parentSpanId"):
                    if s.get(key): s[key] = base64.b64encode(bytes.fromhex(s[key])).decode()
            ParseDict(request, ExportTraceServiceRequest())
        except Exception as problem: self.server.problems.append(f"{type(problem).__name__}: {problem}")
        self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers()

def attributes(span): return {a["key"]: next(iter(a["value"].values())) for a in span["attributes"]}
def named(spans): return collections.Counter(s["name"] for s in spans)

def asked(server, order):
    run, stream = server.start(server.session(), order)
    return run, list(stream)

def a_run_becomes_one_trace(database):
    receiver = Receiver()
    s = Server(database, TRACES_URL=receiver.url, OTEL_SERVICE_NAME="tested", OTEL_RESOURCE_ATTRIBUTES="deployment.environment.name=test", TRACES_SIGN_IN="google", GOOGLE_TOKEN="t0k3n").ready()
    try:
        run, _ = asked(s, 'tools [["note_safely", {"path": "/tmp/s3cret-path", "line": "s3cret", "wait_ms": 300}], ["whoami", {}]]')
        until(lambda: any(not x.get("parentSpanId") for x in receiver.of(run)), 15)
        spans = receiver.of(run)
        [root] = [x for x in spans if not x.get("parentSpanId")]
        model = attributes(next(x for x in spans if x["name"].startswith("chat ")))["gen_ai.request.model"]
        assert named(spans) == {"invoke_agent trouble": 1, f"chat {model}": 2, "execute_tool note_safely": 1, "execute_tool whoami": 1}, named(spans)
        assert all(x["parentSpanId"] == root["spanId"] for x in spans if x is not root)
        assert all(int(root["startTimeUnixNano"]) <= int(x["startTimeUnixNano"]) <= int(x["endTimeUnixNano"]) <= int(root["endTimeUnixNano"]) for x in spans)
        note = next(x for x in spans if "note" in x["name"])
        assert 0.3 <= (int(note["endTimeUnixNano"]) - int(note["startTimeUnixNano"])) / 1e9 < 3
        assert int(attributes(root)["gen_ai.usage.input_tokens"]) == 20 and int(attributes(root)["gen_ai.usage.output_tokens"]) == 10, attributes(root)
        assert all(int(a["endTimeUnixNano"]) > int(a["startTimeUnixNano"]) + 50000 for a in spans if a["name"].startswith("chat"))
        assert sum("gen_ai.response.time_to_first_chunk" in attributes(x) for x in spans) == 1
        for secret in ("s3cret", "ada@example.com", "done", "t0k3n"): assert not any(secret in b for b in receiver.bodies), secret
        assert all('"tested"' in b and "deployment.environment.name" in b for b in receiver.bodies)
        assert all(h.get("authorization", h.get("Authorization")) == "Bearer t0k3n" for h in receiver.headers), receiver.headers
        assert not receiver.problems, receiver.problems
    finally: s.kill()

def runs_are_measured(database):
    receiver = Receiver()
    s = Server(database, METRICS_URL=receiver.metrics_url).ready()
    try:
        for order in ('tools [["whoami", {}]]', "say x"): asked(s, order)
        said = lambda p: {a.key: a.value.string_value for a in p.attributes}
        count = lambda: sum(p.count for n, _, p in receiver.metrics if n == "gen_ai.client.operation.duration")
        until(lambda: count() >= 6, 15)
        assert not receiver.problems, receiver.problems
        duration = "gen_ai.client.operation.duration"
        whole = lambda key, value: sum(p.count for n, _, p in receiver.metrics if n == duration and said(p).get(key) == value)
        assert (whole("gen_ai.request.model", "mock"), whole("gen_ai.tool.name", "whoami"), whole("gen_ai.agent.name", "trouble")) == (3, 1, 2), receiver.metrics
        points = [(n, u, p) for n, u, p in receiver.metrics]
        assert {(n, u) for n, u, _ in points} == {(duration, "s"), ("gen_ai.client.token.usage", "{token}")}
        for _, _, p in points: assert sum(p.bucket_counts) == p.count and len(p.bucket_counts) == len(p.explicit_bounds) + 1 and p.start_time_unix_nano < p.time_unix_nano
        seen = len(receiver.metrics); time.sleep(6); assert len(receiver.metrics) == seen, "told twice"
    finally: s.kill()

def logs_are_sent_too(database):
    receiver = Receiver()
    s = Server(database, LOGS_URL=receiver.logs_url, LOG_FORMAT="json", OTEL_SERVICE_NAME="tested", TRACES_SIGN_IN="google", GOOGLE_TOKEN="t0k3n").ready()
    try:
        run, _ = asked(s, "say s3cret"); crash, _ = asked(s, 'tools [["crash", {}]]')
        of = lambda run: [l for _, l in receiver.logs if l.trace_id.hex() == run]
        until(lambda: of(run) and any(l.severity_text == "WARN" and l.body.string_value == "a tool crashed" for l in of(crash)), 15)
        [done] = [l for l in of(run) if l.severity_text == "INFO"]; about = {a.key: a.value for a in done.attributes}
        assert about["run"].string_value == run and any(v.int_value > 0 for v in about.values()) and done.severity_number == 9 and abs(done.time_unix_nano / 1e9 - time.time()) < 60, done
        receiver.mood = "busy"; late, _ = asked(s, "say later")
        until(lambda: "logs can't be sent, and wait" in s.output(), 15); time.sleep(6); assert not of(late) and s.output().count("logs can't be sent") == 1
        receiver.mood = "well"; until(lambda: of(late), 15); assert len(of(late)) == 1 and "logs are sent again" in s.output()
        receiver.mood = "refusing"; refused, _ = asked(s, "say refused"); until(lambda: "logs can't be sent, and are dropped: status 403" in s.output(), 15)
        receiver.mood = "well"; after, _ = asked(s, "say after"); until(lambda: of(after), 15); assert not of(refused) and s.output().count("logs are sent again") == 2
        s.stop(); s.process.wait(15); assert receiver.logs[-1][0] == "stopped", receiver.logs[-1]
        lines = [m for m, _ in receiver.logs]; assert lines[0].startswith("listening") or any(m.startswith("listening on port") for m in lines), lines
        written = [json.loads(l)["message"] for l in s.output().splitlines() if l.startswith("{")]; about_logs = ("logs can't be sent", "logs are sent again")
        written = [m for m in written if not m.startswith(about_logs)]; assert set(lines) <= set(written) and len(lines) < len(written), (written, lines)
        for secret in ("s3cret", "ada@example.com", "t0k3n"): assert not any(secret in b for b in receiver.bodies), secret
        assert receiver.named["service.name"] == "tested" and all(h.get("authorization", h.get("Authorization")) == "Bearer t0k3n" for h in receiver.headers)
        assert not receiver.problems, receiver.problems
        broken = Server(database, LOGS_URL=receiver.logs_url, PUSH_ALLOWED="nonsense"); assert broken.process.wait(15) == 1
        assert receiver.logs[-1][0].startswith("can't start: PUSH_ALLOWED") and broken.output().count("can't start") == 1, (receiver.logs[-1], broken.output())
        if broken.gateway: broken.gateway.kill()
    finally: s.kill()

def failures_show_what_failed(database):
    receiver = Receiver()
    s = Server(database, TRACES_URL=receiver.url).ready()
    try:
        crash, _ = asked(s, 'tools [["crash", {}]]'); refused, _ = asked(s, "status 400")
        until(lambda: all(any(not x.get("parentSpanId") for x in receiver.of(r)) for r in (crash, refused)), 15)
        problem = lambda run, name: next(attributes(x).get("error.type") for x in receiver.of(run) if x["name"].startswith(name))
        assert problem(crash, "execute_tool crash") == "crashed" and problem(crash, "invoke_agent") is None and len(receiver.of(crash)) == 4
        assert problem(refused, "invoke_agent") == problem(refused, "chat ") == "failed"
        assert all(x.get("status", {}).get("code") in (2, "STATUS_CODE_ERROR") for x in receiver.of(refused)), receiver.of(refused)
        assert not receiver.problems, receiver.problems
    finally: s.kill()

def what_was_said_is_shown_if_wanted(database):
    receiver = Receiver()
    s = Server(database, TRACES_URL=receiver.url, TRACES_CONTENT="yes").ready()
    try:
        order = 'tools [["note_safely", {"path": "/tmp/shown-path", "line": "%s"}]]' % ("å" * 15000)
        asked(s, 'tools [["remember", {"fact": "Tea at four"}]]')
        run, _ = asked(s, order); flow, _ = asked(s, 'flow {"questions": ["say salt", "say deep"]}')
        until(lambda: all(any(not x.get("parentSpanId") for x in receiver.of(r)) for r in (run, flow)), 15)
        spans = receiver.of(run); said = lambda span, key: json.loads(attributes(span)[key])
        [root] = [x for x in spans if not x.get("parentSpanId")]; tool = next(x for x in spans if x["name"].startswith("execute_tool"))
        [question] = said(root, "gen_ai.input.messages"); [answer] = said(root, "gen_ai.output.messages")
        assert question["role"] == "user" and question["parts"][0]["type"] == "text" and question["parts"][0]["content"].startswith(order[:60]) and question["parts"][0]["content"].endswith("å […]"), question
        assert answer == {"role": "assistant", "parts": [{"type": "text", "content": "done"}]}, answer
        chats = sorted((x for x in spans if x["name"].startswith("chat ")), key=lambda x: int(x["startTimeUnixNano"]))
        [[call]] = [m["parts"] for m in said(chats[0], "gen_ai.output.messages")]; assert (call["type"], call["name"]) == ("tool_call", "note_safely") and said(chats[1], "gen_ai.output.messages") == [answer]
        told = [said(x, "gen_ai.system_instructions") for x in [root, *chats]]
        assert all(t == told[0] and t[0]["type"] == "text" and "Tea at four" in t[0]["content"] for t in told), told
        assert all({"type": "function", "name": "whoami"} in said(x, "gen_ai.tool.definitions") for x in [root, *chats])
        steps = [x for x in receiver.of(flow) if x["name"].startswith("invoke_agent ") and x.get("parentSpanId")]
        assert steps and all(said(x, "gen_ai.input.messages")[0]["role"] == "user" and said(x, "gen_ai.output.messages")[0]["role"] == "assistant" for x in steps), steps
        assert all(said(x, "gen_ai.system_instructions")[0]["content"] for x in receiver.of(flow) if not x.get("parentSpanId")), "the workflow's own agent"
        assert "/tmp/shown-path" in attributes(tool)["gen_ai.tool.call.arguments"] and attributes(tool)["gen_ai.tool.call.result"], attributes(tool)
        assert sum("gen_ai.output.messages" in attributes(x) for x in receiver.of(flow) if x["name"].startswith("chat ")) == sum(x["name"].startswith("chat ") for x in receiver.of(flow)) > 1
        assert not receiver.problems, receiver.problems
    finally: s.kill()

def the_log_is_for_machines_if_wanted(database):
    s = Server(database, LOG_FORMAT="json", GOOGLE_CLOUD_PROJECT="somewhere", TRACES_URL="http://127.0.0.1:1/").ready()
    try:
        done, _ = asked(s, 'tools [["whoami", {}]]'); crash, _ = asked(s, 'tools [["crash", {}]]'); refused, _ = asked(s, "status 400")
        read = lambda: [json.loads(l) for l in s.output().splitlines() if l.startswith("{")]
        until(lambda: sum("duration_ms" in l for l in read()) == 3 and any("dropped" in l["message"] for l in read()), 15)
    finally: s.kill()
    of = lambda run: [l for l in read() if l.get("run") == run]
    [one] = of(done); assert (one["severity"], one["message"], one["agent"], one["attempt"], one["input_tokens"]) == ("INFO", "run completed", "trouble", 1, 20) and one["logging.googleapis.com/trace"] == f"projects/somewhere/traces/{done}", one
    assert [(l["severity"], l["message"]) for l in of(crash)] == [("WARNING", "a tool crashed"), ("INFO", "run completed")] and of(crash)[0]["tool"] == "crash", of(crash)
    [bad] = of(refused); assert bad["severity"] == "ERROR" and bad["message"].startswith("run failed: ") and bad["problem"] == "failed", bad
    assert all(datetime.datetime.fromisoformat(l["time"]).tzinfo for l in read()) and "whoami" not in "".join(l["message"] for l in read())

def a_workflow_shows_its_steps(database):
    receiver = Receiver()
    s = Server(database, TRACES_URL=receiver.url).ready()
    try:
        run, _ = asked(s, "flow " + json.dumps({"questions": ["say a", 'tools [["whoami", {}]]', "status 400"]}))
        until(lambda: any(not x.get("parentSpanId") for x in receiver.of(run)), 15)
        spans = receiver.of(run); names = {x["spanId"]: x["name"] for x in spans}
        inside = lambda parent: sorted(x["name"] for x in spans if names.get(x.get("parentSpanId")) == parent)
        assert inside("invoke_agent flow") == ["chat mock", "invoke_agent look/1", "invoke_agent look/2", "invoke_agent look/3", "invoke_agent plan", "step gather"], inside("invoke_agent flow")
        assert inside("invoke_agent look/2") == ["chat mock", "chat mock", "execute_tool whoami"], inside("invoke_agent look/2")
        assert attributes(next(x for x in spans if x["name"] == "invoke_agent look/3")).get("error.type") == "failed", spans
        assert int(attributes(next(x for x in spans if x["name"] == "invoke_agent flow"))["gen_ai.usage.input_tokens"]) == 50
        assert not receiver.problems, receiver.problems
    finally: s.kill()

def stopping_sends_the_last_traces(database):
    receiver = Receiver()
    s = Server(database, TRACES_URL=receiver.url).ready()
    run, _ = asked(s, "say hello"); s.stop()
    assert s.process.wait(9) == 0
    assert len(receiver.of(run)) == 2, receiver.spans

def a_bad_receiver_harms_nothing(database):
    refusing, hanging = Receiver("refusing"), Receiver("hanging")
    servers = [Server(database, TRACES_URL=url, METRICS_URL=url.replace("traces", "metrics")).ready() for url in (refusing.url, hanging.url, f"http://127.0.0.1:{free_port()}/v1/traces")]
    try:
        for _ in range(3):
            for s in servers: assert outcome(asked(s, "say a b c")[1])["status"] == "completed"
            time.sleep(2)
        assert "status 403" in servers[0].output(), servers[0].output()
        assert "can't be reached" in servers[2].output(), servers[2].output()
        began = time.monotonic()
        for s in servers: s.stop()
        assert [s.process.wait(10) for s in servers] == [0, 0, 0]
        return f"stopped in {time.monotonic() - began:.1f} s"
    finally:
        for s in servers: s.kill()

def main():
    mock_model.start(MODEL_PORT)
    tests = [what_was_said_is_shown_if_wanted, the_log_is_for_machines_if_wanted, logs_are_sent_too, runs_are_measured, a_run_becomes_one_trace, failures_show_what_failed, a_workflow_shows_its_steps, stopping_sends_the_last_traces, a_bad_receiver_harms_nothing]
    def attempt(i):
        database = f"agent_traces_{os.getpid()}_{i}"; psql(f"CREATE DATABASE {database}")
        try: return None, tests[i](database)
        except Exception as problem: return f"{type(problem).__name__}: {problem} (line {problem.__traceback__.tb_next.tb_lineno})"[:900], None
        finally: psql(f"DROP DATABASE {database} WITH (FORCE)")
    with concurrent.futures.ThreadPoolExecutor(5) as pool: results = list(pool.map(attempt, range(len(tests))))
    for test, (problem, note) in zip(tests, results): print("FAIL" if problem else "ok  ", test.__name__.replace("_", " ") + (f": {problem or note}" if problem or note else ""))
    print(f"{sum(not p for p, _ in results)} passed, {sum(bool(p) for p, _ in results)} failed"); raise SystemExit(any(p for p, _ in results))

if __name__ == "__main__": main()
