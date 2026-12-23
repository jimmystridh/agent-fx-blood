# /// script
# requires-python = ">=3.12"
# dependencies = ["a2a-sdk>=1.0,<2", "ag-ui-protocol>=1.0", "mcp>=2.0", "httpx", "agent-framework-core", "agent-framework-a2a", "agent-framework-ag-ui", "tenacity"]
#
# [tool.uv]
# prerelease = "allow"
# ///
"""Talks to the testbed server with the official clients of A2A, AG-UI and MCP, and with Microsoft
Agent Framework's own. Needs the same Postgres settings as server_tests.py.

    uv run tests/protocol_tests.py TESTBED_PROGRAM [name ...]
"""
import asyncio, base64, json, os, sys, time, traceback, uuid
os.environ.setdefault("FIRST_PORT", "17200")
import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import new_text_message
from a2a.types import a2a_pb2 as a2a
from ag_ui.core import EventType, RunAgentInput, UserMessage
from ag_ui.core import events as ag_ui_events
from mcp.client.client import Client as McpClient
from server_tests import MODEL_PORT, PNG, Server, asked, conversation, mock_model, psql

url = lambda s: f"http://127.0.0.1:{s.port}"

async def a2a_client(s, http, agent="trouble", streaming=True):
    card = await A2ACardResolver(http, f"{url(s)}/a2a/{agent}").get_agent_card()
    return card, ClientFactory(ClientConfig(httpx_client=http, streaming=streaming)).create(card)

def message(text, **more): return a2a.SendMessageRequest(message=a2a.Message(message_id=str(uuid.uuid4()), role=a2a.ROLE_USER, parts=[a2a.Part(text=text)], **more))
def text_of(task): return ["".join(p.text for p in x.parts) for x in task.artifacts]

async def a2a_streams_an_answer(s, http):
    card, client = await a2a_client(s, http)
    assert (card.name, card.supported_interfaces[0].url) == ("trouble", f"{url(s)}/a2a/trouble") and card.capabilities.streaming
    first, pieces, last = None, [], None
    async for r in client.send_message(message("say " + " ".join(f"w{i}" for i in range(20)))):
        kind = r.WhichOneof("payload")
        if kind == "task": first = r.task
        if kind == "artifact_update": pieces.append(r.artifact_update)
        if kind == "status_update": last = r.status_update.status.state
    assert first.status.state == a2a.TASK_STATE_WORKING and last == a2a.TASK_STATE_COMPLETED
    assert "".join(p.artifact.parts[0].text for p in pieces).split() == [f"w{i}" for i in range(20)]
    assert [p.append for p in pieces] == [False] + [True] * (len(pieces) - 1) and len(pieces) > 10
    task = await client.get_task(a2a.GetTaskRequest(id=first.id))
    assert task.status.state == a2a.TASK_STATE_COMPLETED and text_of(task)[0].split()[-1] == "w19"

async def a2a_goes_on_with_a_conversation(s, http):
    _, client = await a2a_client(s, http, streaming=False)
    async def ask(text, **more): return [r async for r in client.send_message(message(text, **more))][-1].task
    context = f"mine-{uuid.uuid4()}"
    one = await ask("say first a2a", context_id=context); await ask("say second a2a", context_id=context)
    assert one.context_id == context and text_of(one) == ["first a2a "], one
    assert [m["content"] for m in conversation("say second a2a")] == ["say first a2a", "first a2a ", "say second a2a"]
    fresh = await ask("say third a2a"); await ask("say fourth a2a", context_id=fresh.context_id)
    assert [m["content"] for m in conversation("say fourth a2a")][0] == "say third a2a"

async def a2a_adds_to_cancels_and_follows_a_task(s, http):
    _, client = await a2a_client(s, http)
    words = "say " + "w " * 40
    stream = client.send_message(message(words)); task = (await anext(stream)).task
    follower = asyncio.create_task(collect(client.subscribe(a2a.SubscribeToTaskRequest(id=task.id))))
    added = asyncio.create_task(collect(client.send_message(message("say and more", task_id=task.id))))
    rest = await collect(stream)
    for heard in (rest, await follower, await added): assert heard[-1].status_update.status.state == a2a.TASK_STATE_COMPLETED, heard[-1]
    assert [t.split()[-1] for t in text_of(await client.get_task(a2a.GetTaskRequest(id=task.id)))] == ["w", "more"]
    stream = client.send_message(message(words)); task = (await anext(stream)).task
    stopped = await client.cancel_task(a2a.CancelTaskRequest(id=task.id))
    assert stopped.status.state == a2a.TASK_STATE_CANCELED, stopped
    for call in (client.cancel_task(a2a.CancelTaskRequest(id=task.id)), client.get_task(a2a.GetTaskRequest(id="nothing")), collect(client.send_message(message("say x", task_id=task.id)))):
        try: await call; raise SystemError("no error")
        except SystemError: raise
        except Exception as problem: assert "Error" in type(problem).__name__, problem

async def collect(stream): return [x async for x in stream]

async def a2a_files_and_failures_get_through(s, http):
    _, client = await a2a_client(s, http, streaming=False)
    request = message("say a2a file"); request.message.parts.append(a2a.Part(raw=PNG, media_type="image/png", filename="a.png"))
    await collect(client.send_message(request))
    assert asked("say a2a file")[-1]["content"][0]["image_url"]["url"].endswith(base64.b64encode(PNG).decode())
    failed = (await collect(client.send_message(message("status 400"))))[-1].task
    assert failed.status.state == a2a.TASK_STATE_FAILED and failed.status.message.parts[0].text, failed
    reply = await http.post(f"{url(s)}/a2a/trouble", json={"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": {"messageId": "1", "role": "ROLE_USER", "parts": [{"text": "say later"}]}, "configuration": {"returnImmediately": True}}})
    assert reply.json()["result"]["task"]["status"]["state"] == "TASK_STATE_SUBMITTED", reply.text
    assert (await http.get(f"{url(s)}/.well-known/agent-card.json")).json()["name"] == "trouble"
    assert (await http.get(f"{url(s)}/a2a/nobody/.well-known/agent-card.json")).status_code == 404

async def ag_ui(s, http, agent, thread, *messages, run="run1"):
    body = RunAgentInput(thread_id=thread, run_id=run, state={}, messages=list(messages), tools=[], context=[], forwarded_props={}).model_dump(by_alias=True, exclude_none=True, mode="json")
    async with http.stream("POST", f"{url(s)}/ag-ui/{agent}", json=body, headers={"Accept": "text/event-stream"}) as reply:
        assert reply.status_code == 200, await reply.aread()
        return [json.loads(line[6:]) async for line in reply.aiter_lines() if line.startswith("data: ")]

EVENTS = {t.model_fields["type"].default.value: t for t in vars(ag_ui_events).values() if isinstance(t, type) and "type" in getattr(t, "model_fields", {}) and getattr(t.model_fields["type"].default, "value", None)}

async def ag_ui_events_are_valid(s, http):
    thread, user = str(uuid.uuid4()), lambda text: UserMessage(id=str(uuid.uuid4()), content=text)
    events = await ag_ui(s, http, "flow", thread, user("flow " + json.dumps({"questions": ["say one", 'tools [["whoami", {}]]']})))
    for e in events: EVENTS[e["type"]].model_validate(e)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "RUN_STARTED" and kinds[-1] == "RUN_FINISHED" and events[-1]["runId"] == "run1" and events[0]["threadId"] == thread
    assert kinds.count("STEP_STARTED") == kinds.count("STEP_FINISHED") >= 3
    events = await ag_ui(s, http, "trouble", thread, user("x"), {"id": "2", "role": "assistant", "content": "y"}, user('tools {"say": "Look.", "calls": [["whoami", {}]]}'))
    for e in events: EVENTS[e["type"]].model_validate(e)
    text = lambda: "".join(e["delta"] for e in events if e["type"] == "TEXT_MESSAGE_CONTENT")
    assert text() == "Look.done" and [e["type"] for e in events if e["type"].startswith("TOOL")] == ["TOOL_CALL_START", "TOOL_CALL_ARGS", "TOOL_CALL_END", "TOOL_CALL_RESULT"], events
    assert [e for e in await ag_ui(s, http, "trouble", str(uuid.uuid4()), user("status 400"))][-1]["type"] == "RUN_ERROR"
    await ag_ui(s, http, "trouble", str(uuid.uuid4()), user("I like tea"), {"id": "2", "role": "assistant", "content": "Noted"}, user("say elsewhere"))
    assert [m["content"] for m in conversation("say elsewhere")] == ["I like tea", "Noted", "say elsewhere"]

async def mcp_offers_the_agents_as_tools(s, http):
    for mode in ("auto", "legacy"):
        async with McpClient(f"{url(s)}/mcp", mode=mode) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert list(tools) == ["ask_trouble", "ask_artist", "ask_flow", "ask_graph", "ask_brief"] and tools["ask_trouble"].input_schema["required"] == ["question"]
            heard = []
            async def progress(done, total, what): heard.append(what)
            one = await client.call_tool("ask_trouble", {"question": 'tools [["whoami", {}]]'}, progress_callback=progress)
            assert one.structured_content["answer"] == "done" and one.content[0].text == "done" and not one.is_error
            assert heard == ["Using whoami"], heard
            await client.call_tool("ask_trouble", {"question": f"say {mode} again", "conversation": one.structured_content["conversation"]})
            assert len(conversation(f"say {mode} again")) == 5
            for bad in ({"question": "status 400"}, {"question": "say x", "conversation": "nothing"}): assert (await client.call_tool("ask_trouble", bad)).is_error
    assert (await http.get(f"{url(s)}/mcp")).status_code == 405
    odd = await http.post(f"{url(s)}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"MCP-Protocol-Version": "1999-01-01"})
    assert odd.status_code == 400 and "2026-07-28" in odd.json()["error"]["data"]["supported"]

async def agent_framework_can_use_it_over_a2a(s, http):
    from agent_framework.a2a import A2AAgent
    async with A2AAgent(url=f"{url(s)}/a2a/trouble", agent_card=await A2ACardResolver(http, f"{url(s)}/a2a/trouble").get_agent_card(), http_client=http) as agent:
        session = agent.create_session()
        assert (await agent.run("say hello framework", session=session)).text.strip() == "hello framework"
        pieces = [u.text async for u in agent.run("say second framework", session=session, stream=True) if u.text]
        assert "".join(pieces).strip() == "second framework", pieces
        assert conversation("say second framework")[0]["content"] == "say hello framework"

async def agent_framework_can_use_it_over_ag_ui(s, http):
    from agent_framework import Agent
    from agent_framework.ag_ui import AGUIChatClient
    async with AGUIChatClient(endpoint=f"{url(s)}/ag-ui/trouble", http_client=http) as client:
        agent = Agent(client=client); session = agent.create_session()
        assert (await agent.run("say hello agui", session=session)).text.strip() == "hello agui"
        pieces = [u.text async for u in agent.run("say second agui", session=session, stream=True) if u.text]
        assert "".join(pieces).strip() == "second agui", pieces
        assert conversation("say second agui")[0]["content"] == "say hello agui", conversation("say second agui")

async def agent_framework_can_use_it_over_mcp(s, http):
    from agent_framework import MCPStreamableHTTPTool
    async with MCPStreamableHTTPTool(name="agents", url=f"{url(s)}/mcp") as tool:
        ask = next(f for f in tool.functions if f.name.endswith("ask_trouble"))
        assert "hello tool" in str((await ask.invoke(arguments={"question": "say hello tool"}))[0].text)

TESTS = [a2a_streams_an_answer, a2a_goes_on_with_a_conversation, a2a_adds_to_cancels_and_follows_a_task, a2a_files_and_failures_get_through, ag_ui_events_are_valid, mcp_offers_the_agents_as_tools,
         agent_framework_can_use_it_over_a2a, agent_framework_can_use_it_over_ag_ui, agent_framework_can_use_it_over_mcp]

async def attempt(test, s):
    began = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=30) as http: await asyncio.wait_for(test(s, http), 40)
        print(f"ok   {test.__name__.replace('_', ' ')} ({time.monotonic() - began:.1f} s)", flush=True); return True
    except BaseException as problem:
        print(f"FAIL {test.__name__.replace('_', ' ')}: {type(problem).__name__}: {str(problem)[:700]}\n{''.join(traceback.format_exception(problem)[-4:])[:2500]}", flush=True); return False

async def main():
    chosen = [t for t in TESTS if not sys.argv[2:] or t.__name__ in sys.argv[2:]]
    mock_model.start(MODEL_PORT)
    database = f"protocols_{uuid.uuid4().hex[:8]}"; psql(f"CREATE DATABASE {database}")
    server = await asyncio.to_thread(lambda: Server(database).ready())
    try: passed = await asyncio.gather(*(attempt(t, server) for t in chosen))
    finally: server.kill(); psql(f"DROP DATABASE {database} WITH (FORCE)")
    print(f"{sum(passed)} passed, {len(passed) - sum(passed)} failed"); return not all(passed)

if __name__ == "__main__": sys.exit(asyncio.run(main()))
