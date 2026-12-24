# /// script
# requires-python = ">=3.12"
# dependencies = ["openai>=3.70", "a2a-sdk>=1.0", "httpx"]
# ///
"""Runs the testbed server as Microsoft Foundry runs a hosted agent, and plays the platform's part.

    uv run tests/foundry_tests.py TESTBED_PROGRAM [name ...]

Needs only the sqlite3 program: a hosted agent keeps its conversations in a file in its home folder. With
CADDY set to a Caddy program, the container's own start script runs, with its proxy in front.
"""
import asyncio, http.server, json, os, pathlib, re, signal, subprocess, sys, threading, time, traceback, uuid
os.environ["STORAGE"] = "file"
os.environ.setdefault("FIRST_PORT", "18900")
import httpx, openai
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import new_text_message
from a2a.types import a2a_pb2 as a2a
from server_tests import CADDY, FOLDER, MODEL_PORT, PROGRAM, Server, free_port, mock_model

class Project(http.server.BaseHTTPRequestHandler):
    """Says what it was asked for."""
    def log_message(self, *_): pass
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(f"{self.path} {self.headers['Authorization']} {self.headers['Host']}".encode())
project = http.server.ThreadingHTTPServer(("127.0.0.1", free_port()), Project)
threading.Thread(target=project.serve_forever, daemon=True).start()

PROJECT = f"http://127.0.0.1:{project.server_port}/api/projects/tests"
PROGRAMS, DEPLOY = FOLDER / "bin", pathlib.Path(__file__).parent.parent / "deploy/foundry"
if CADDY:
    PROGRAMS.mkdir()
    for name, program in (("server", PROGRAM), ("caddy", CADDY)): (PROGRAMS / name).symlink_to(pathlib.Path(program).resolve())
# About as much as platforms and their proxies add.
MORE_HEADERS = {"x-ms-client-request-id": "1" * 900, "x-envoy-external-address": "1", "x-forwarded-for": "1" * 400, "authorization": "Bearer " + "a" * 5000, "traceparent": "00-" + "1" * 32 + "-" + "2" * 16 + "-01", "baggage": "b" * 3000} | {f"x-client-{i}": "x" * 60 for i in range(20)} if CADDY else {}

class Hosted(Server):
    def __init__(self, home, session):
        self.port, self.egress, self.gateway = free_port(), free_port(), None
        self.log = open(FOLDER / f"hosted-{self.port}.log", "w+")
        given = {"PATH": f"{PROGRAMS}:{os.environ['PATH']}", "HOME": home, "MODEL_URL": f"http://127.0.0.1:{MODEL_PORT}/v1/chat/completions", "ACTIVE_RUNS": 10, "FOUNDRY_HOSTING_ENVIRONMENT": "production",
            "FOUNDRY_PROJECT_ENDPOINT": PROJECT, "FOUNDRY_AGENT_NAME": "helper", "FOUNDRY_AGENT_SESSION_ID": session, "EGRESS_PORT": self.egress} | ({"PORT": self.port, "SERVER_PORT": free_port(), "CADDYFILE": DEPLOY / "Caddyfile"} if CADDY else {"SERVER_PORT": self.port})
        self.process = subprocess.Popen([DEPLOY / "start.sh"] if CADDY else [PROGRAM], env={k: str(v) for k, v in given.items()}, stderr=self.log, stdout=self.log, start_new_session=True)
    def kill(self):
        try: os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        self.process.wait()
CALLED = re.compile(r"caresp_[0-9a-f]{16}00[0-9A-Za-z]{32}")

class Container:
    """One session of the platform: a container with a home folder of its own."""
    def __init__(self):
        self.session, self.home = uuid.uuid4().hex, FOLDER / uuid.uuid4().hex
        self.home.mkdir(); self.wake()
    def wake(self): self.server = Hosted(self.home, self.session).ready(); self.url = f"http://127.0.0.1:{self.server.port}"
    def http(self, user="ada", **headers): return httpx.AsyncClient(base_url=self.url, timeout=40, headers=MORE_HEADERS | ({"x-agent-user-id": user} if user else {}) | {"x-agent-foundry-call-id": "call-1"} | headers)
    def openai(self, **how): return openai.AsyncOpenAI(base_url=self.url, api_key="unused", http_client=self.http(**how), max_retries=0)

def sse(text):
    """The events of a stream, without its comments."""
    out = []
    for block in text.split("\n\n"):
        lines = dict(l.split(": ", 1) for l in block.splitlines() if l and not l.startswith(":"))
        if lines: out.append((lines["event"], json.loads(lines["data"])))
    return out

def change():
    """An order for something that needs approval, and the file that it makes."""
    note = FOLDER / f"note-{uuid.uuid4().hex}"
    return note, "tools " + json.dumps([["send", {"path": str(note), "line": "x"}]])

def heard(order): return next(str(r["messages"]) for r in reversed(mock_model.requests) if order in str(r["messages"][-1]["content"]))

async def the_platform_sees_that_it_is_ready(c):
    async with c.http(user=None) as http:
        assert (await http.get("/readiness")).status_code == 200
        refused = await http.post("/responses", json={"model": "x", "input": "say hi"})
        assert refused.status_code in (401, 403), refused.status_code
        assert "x-agent-user-id" not in refused.text and (await http.get("/v1/me")).status_code in (401, 403, 404)

async def responses_have_the_platforms_ids(c):
    client = c.openai()
    first = await client.responses.create(model="gpt-deployment", input="say one two")
    assert first.output_text.strip() == "one two" and CALLED.fullmatch(first.id), first
    assert first.model_extra["agent_session_id"] == c.session, first.model_extra
    second = await client.responses.create(input="say three", previous_response_id=first.id)
    assert second.id[7:25] == first.id[7:25] and second.id != first.id, (first.id, second.id)
    assert "one two" in heard("say three")
    given = "caresp_" + "ab" * 8 + "00" + "Z" * 32
    events = [e async for e in await c.openai(**{"x-agent-response-id": given}).responses.create(input="say four", previous_response_id=second.id, stream=True)]
    assert {e.response.id for e in events if hasattr(e, "response")} == {given} and events[-1].type == "response.completed", events
    assert [e.sequence_number for e in events] == list(range(len(events)))
    assert (await client.responses.retrieve(given)).output_text.strip() == "four"
    named = await client.responses.create(input="say five", conversation="conv_" + "cd" * 8 + "00" + "Q" * 32)
    assert named.id[7:25] == "cd" * 8 + "00" and named.conversation.id.startswith("conv_cd"), named

async def responses_can_be_stopped(c):
    client = c.openai()
    begun = await client.responses.create(input="say " + "word " * 300, background=True)
    assert begun.status in ("queued", "in_progress") and CALLED.fullmatch(begun.id), begun
    await client.responses.cancel(begun.id)
    for _ in range(100):
        now = await client.responses.retrieve(begun.id)
        if now.status == "cancelled": return
        await asyncio.sleep(0.1)
    raise AssertionError(now.status)

async def nobody_sees_the_responses_of_others(c):
    first = await c.openai().responses.create(input="say private")
    try: await c.openai(user="bo").responses.retrieve(first.id)
    except openai.NotFoundError: pass
    else: raise AssertionError("Bo could read Ada's")
    try: await c.openai(user="bo").responses.create(input="say x", previous_response_id=first.id)
    except openai.APIStatusError as e: assert e.status_code in (400, 404), e
    else: raise AssertionError("Bo could go on with Ada's")

async def approvals_go_through_the_platform(c):
    client = c.openai()
    note, order = change()
    asked = await client.responses.create(input=order)
    [wants] = [o for o in asked.output if o.type == "mcp_approval_request"]
    assert CALLED.fullmatch(asked.id), asked.id
    done = await client.responses.create(input=[{"type": "mcp_approval_response", "approval_request_id": wants.id, "approve": True}], previous_response_id=asked.id)
    assert note.exists() and done.status == "completed" and done.id != asked.id and CALLED.fullmatch(done.id), done
    assert (await client.responses.retrieve(done.id)).output_text == done.output_text
    assert (await client.responses.retrieve(asked.id)).id == asked.id

async def invocations_are_answered(c):
    async with c.http() as http:
        whole = await http.post("/invocations", json={"messages": "say invoked one"})
        assert whole.status_code == 200 and whole.json()["response"].strip() == "invoked one" and "requests" not in whole.json() and whole.headers["x-agent-session-id"] == c.session, (whole.text, whole.headers)
        message = {"type": "message", "role": "user", "contents": [{"type": "text", "text": "say invoked three"}]}
        for sent in (message, [message], [{"type": "text", "text": "say invoked three"}]):
            streamed = await http.post("/invocations", json={"messages": sent, "stream": True}, params={"agent_session_id": c.session})
            assert streamed.headers["content-type"].startswith("text/event-stream"), streamed.headers
            events = sse(streamed.text)
            assert "".join(d["text"] for k, d in events if k == "delta").strip() == "invoked three" and events[-1] == ("done", {"session_id": c.session}) and "[DONE]" not in streamed.text, streamed.text
        assert "invoked one" in heard("say invoked three"), "the turns are one conversation"
        for wrong in ({"messages": "x", "background": True}, {}, {"messages": [{"role": "assistant", "contents": []}]}, {"responses": {"apr_1": True}}):
            refused = await http.post("/invocations", json=wrong)
            assert 400 <= refused.status_code < 500 and refused.json()["error"]["message"], (wrong, refused.text)
        other = await http.post("/invocations", json={"messages": "x"}, params={"agent_session_id": "another"})
        assert other.status_code == 400 and other.json()["error"]["code"] == "wrong_session", other.text
        failed = await http.post("/invocations", json={"messages": "say forbidden", "stream": True})
        assert sse(failed.text)[-1][0] == "error" and sse(failed.text)[-1][1]["status"] == 500, failed.text

async def invocations_wait_for_a_yes(c):
    async with c.http(user="cy") as http:
        for approved, stream in ((True, False), (False, True)):
            note, order = change()
            asked = await http.post("/invocations", json={"messages": order, "stream": stream})
            if stream: wants = [d for k, d in sse(asked.text) if k == "request_info"]
            else: wants = asked.json()["requests"]
            [want] = wants
            assert want["type"] == "request_info" and want["request_id"].startswith("apr_") and want["data"]["type"] == "function_approval_request" and want["data"]["function_call"]["name"] == "send", want
            both = await http.post("/invocations", json={"messages": "x", "responses": {want["request_id"]: {"approved": True}}})
            assert both.status_code == 400, both.text
            said = await http.post("/invocations", json={"responses": {want["request_id"]: {"approved": approved}}})
            assert said.status_code == 200 and said.json()["response"] and "requests" not in said.json() and note.exists() == approved, said.text
            again = await http.post("/invocations", json={"responses": {want["request_id"]: {"approved": True}}})
            assert again.status_code in (404, 409), again.text

async def other_agents_can_call_it(c):
    async with c.http() as http:
        card = await A2ACardResolver(http, f"{c.url}/a2a").get_agent_card()
        assert [i.url for i in card.supported_interfaces] == [f"{PROJECT}/agents/helper/endpoint/protocols/a2a"] * len(card.supported_interfaces) and card.supported_interfaces, card
        for i in card.supported_interfaces: i.url = f"{c.url}/a2a"
        client = ClientFactory(ClientConfig(httpx_client=http, streaming=True)).create(card)
        last = [r async for r in client.send_message(a2a.SendMessageRequest(message=new_text_message("say one two", role=a2a.ROLE_USER)))][-1]
    async with c.http(user=None) as http: assert (await http.get("/a2a/.well-known/agent-card.json")).status_code == 200
    assert last.HasField("status_update") or last.HasField("task"), last

async def a_session_goes_on_after_its_container_slept(c):
    c = Container()
    try:
        first = await c.openai().responses.create(input="say remembered")
        async with c.http() as http: await http.post("/invocations", json={"messages": "say before the nap"})
        running = asyncio.create_task(c.openai().responses.create(input="say " + "word " * 40, previous_response_id=first.id))
        await asyncio.sleep(0.7)
        c.server.stop()
        last = await running
        assert last.status == "completed", "the platform lets answers finish"
        c.server.process.wait(20)
        assert (c.home / "agents.db").exists()
        c.wake()
        assert (await c.openai().responses.retrieve(first.id)).output_text.strip() == "remembered"
        await c.openai().responses.create(input="say back", previous_response_id=last.id)
        assert "remembered" in heard("say back")
        async with c.http() as http: await http.post("/invocations", json={"messages": "say again"})
        assert "before the nap" in heard("say again")
    finally: c.server.kill()

async def its_proxy_leads_to_the_project_only(c):
    if not CADDY: return
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{c.server.egress}", headers={"Authorization": "Bearer t"}) as http:
        heard = (await http.get("/project/openai/v1/responses?a=b%20c")).text
        assert heard == f"/api/projects/tests/openai/v1/responses?a=b%20c Bearer t 127.0.0.1:{project.server_port}", heard
        assert (await http.get("/other")).status_code == 404

async def attempt(test, c):
    start = time.monotonic()
    try: await asyncio.wait_for(test(c), 60); print(f"ok   {test.__name__.replace('_', ' ')} ({time.monotonic() - start:.1f} s)"); return True
    except Exception: print("FAIL", test.__name__.replace("_", " ")); traceback.print_exc(limit=-3, file=sys.stdout); return False

TESTS = [the_platform_sees_that_it_is_ready, responses_have_the_platforms_ids, responses_can_be_stopped, nobody_sees_the_responses_of_others, approvals_go_through_the_platform, invocations_are_answered,
    invocations_wait_for_a_yes, other_agents_can_call_it, a_session_goes_on_after_its_container_slept, its_proxy_leads_to_the_project_only]

async def main():
    mock_model.start(MODEL_PORT)
    wanted = [t for t in TESTS if not sys.argv[2:] or any(w in t.__name__ for w in sys.argv[2:])]
    c = Container()
    try: passed = await asyncio.gather(*(attempt(t, c) for t in wanted))
    finally: c.server.kill()
    if not all(passed): print(c.server.output()[-2500:])
    print(f"{sum(passed)} passed, {len(passed) - sum(passed)} failed")
    return not all(passed)

if __name__ == "__main__": sys.exit(asyncio.run(main()))
