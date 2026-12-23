# /// script
# requires-python = ">=3.12"
# dependencies = ["a2a-sdk>=1.0,<2", "ag-ui-protocol>=1.0", "mcp>=2.0", "httpx", "agent-framework-core", "agent-framework-a2a", "agent-framework-ag-ui", "agent-framework-openai", "openai>=2", "tenacity"]
#
# [tool.uv]
# prerelease = "allow"
# ///
"""Talks to the testbed server with the official clients of A2A, AG-UI, MCP and OpenAI, and with Microsoft
Agent Framework's own. Needs the same Postgres settings as server_tests.py.

    uv run tests/protocol_tests.py TESTBED_PROGRAM [name ...]
"""
import asyncio, base64, json, os, sys, time, traceback, uuid
os.environ.setdefault("FIRST_PORT", "17200")
import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import new_text_message
from a2a.types import a2a_pb2 as a2a
from ag_ui.core import RunAgentInput, UserMessage
from ag_ui.core import events as ag_ui_events
from mcp.client.client import Client as McpClient
import openai
from openai.types.chat import ChatCompletion
from openai.types.responses import Response
from server_tests import MODEL_PORT, PNG, Server, asked, conversation, mock_model, psql, system_of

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

async def ag_ui(s, http, agent, thread, *messages, run="run1", state={}, tools=[], context=[]):
    body = RunAgentInput(thread_id=thread, run_id=run, state=state, messages=list(messages), tools=tools, context=context, forwarded_props={}).model_dump(by_alias=True, exclude_none=True, mode="json")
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

PAINT = {"name": "paint", "description": "Paints the page", "parameters": {"type": "object", "properties": {"color": {"type": "string"}}, "required": ["color"]}}

def words(m): return m["content"] if isinstance(m["content"], str) else " ".join(p.get("text", "") for p in m["content"] or [])
def heard(order): return next(r["messages"] for r in reversed(mock_model.requests) if any(order in words(m) for m in r["messages"] if m["role"] == "user"))
def talk(order): return [m for m in heard(order) if m["role"] != "system"]

async def ag_ui_pages_have_tools_and_a_state(s, http):
    thread, user = str(uuid.uuid4()), lambda text: {"id": str(uuid.uuid4()), "role": "user", "content": text}
    order = user('tools ' + json.dumps([["whoami", {}], ["paint", {"color": "blue"}]]))
    events = await ag_ui(s, http, "trouble", thread, order, tools=[PAINT], context=[{"description": "Today's theme", "value": "the sea"}])
    for e in events: EVENTS[e["type"]].model_validate(e)
    calls = [(e["toolCallName"], e["toolCallId"]) for e in events if e["type"] == "TOOL_CALL_START"]; results = [e["toolCallId"] for e in events if e["type"] == "TOOL_CALL_RESULT"]
    assert [c[0] for c in calls] == ["whoami", "paint"] and results == [calls[0][1]] and events[-1]["type"] == "RUN_FINISHED", events
    assert "the sea" in system_of(heard(order["content"][:60]))
    said = {"id": "a", "role": "assistant", "toolCalls": [{"id": i, "type": "function", "function": {"name": n, "arguments": "{}"}} for n, i in calls]}
    painted = {"id": "t", "role": "tool", "toolCallId": calls[1][1], "content": "It is blue now"}
    events = await ag_ui(s, http, "trouble", thread, order, said, {"id": "r", "role": "tool", "toolCallId": calls[0][1], "content": "dev"}, painted, run="run2", tools=[PAINT])
    assert "".join(e.get("delta", "") for e in events if e["type"] == "TEXT_MESSAGE_CONTENT") == "done", events
    assert [m["content"] for m in talk(order["content"])][-1] == "It is blue now", talk(order["content"])
    order = user('tools ' + json.dumps([["change_state", {"changes": json.dumps({"color": "red", "size": None})}]]))
    events = await ag_ui(s, http, "trouble", str(uuid.uuid4()), order, state={"color": "blue", "size": 3, "name": "x"})
    for e in events: EVENTS[e["type"]].model_validate(e)
    assert [e["snapshot"] for e in events if e["type"] == "STATE_SNAPSHOT"] == [{"name": "x", "color": "red"}], events
    assert '"size":3' in system_of(heard(order["content"][:60]))

def openai_client(s, http): return openai.AsyncOpenAI(base_url=f"{url(s)}/v1", api_key="unused", http_client=http, max_retries=0)

async def refused(call, kind):
    try: await call
    except kind as problem: return problem
    raise AssertionError(f"no {kind.__name__}")

async def openai_chat_completions_work(s, http):
    client = openai_client(s, http); chat = client.chat.completions.create; user = lambda text: {"role": "user", "content": text}
    assert [m.id async for m in client.models.list()][:3] == ["trouble", "artist", "flow"] and (await client.models.retrieve("trouble")).id == "trouble"
    one = await chat(model="trouble", messages=[user("say hello chat")], temperature=0.3)
    ChatCompletion.model_validate(one.model_dump()); assert (one.choices[0].message.content.strip(), one.choices[0].finish_reason, one.usage.total_tokens) == ("hello chat", "stop", 15), one
    chunks = [c async for c in await chat(model="trouble", stream=True, stream_options={"include_usage": True}, messages=[
        {"role": "system", "content": "Mind the gap"}, user("I like tea"), {"role": "assistant", "content": "Noted"}, user([{"type": "text", "text": "say streamed chat"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(PNG).decode()}}])])]
    assert "".join(c.choices[0].delta.content or "" for c in chunks if c.choices).split() == ["streamed", "chat"] and chunks[-1].usage.prompt_tokens == 10 and chunks[-2].choices[0].finish_reason == "stop"
    seen = talk("say streamed chat"); assert [m["content"] for m in seen[:2]] == ["I like tea", "Noted"] and seen[2]["content"][0]["type"] == "image_url", seen
    assert "Mind the gap" in system_of(heard("say streamed chat"))
    tools = [{"type": "function", "function": PAINT}]
    for stream in (False, True):
        order = user('tools ' + json.dumps([["whoami", {}], ["paint", {"color": f"blue{stream}"}]]))
        if stream:
            async with client.chat.completions.stream(model="trouble", messages=[order], tools=tools) as answer: first = await answer.get_final_completion()
        else: first = await chat(model="trouble", messages=[order], tools=tools)
        [call] = first.choices[0].message.tool_calls
        assert first.choices[0].finish_reason == "tool_calls" and json.loads(call.function.arguments) == {"color": f"blue{stream}"}, first
        said = first.choices[0].message.model_dump(include={"role", "content", "tool_calls"}, exclude_none=True)
        second = await chat(model="trouble", messages=[order, said, {"role": "tool", "tool_call_id": call.id, "content": f"painted {stream}"}], tools=tools)
        assert second.choices[0].message.content == "done", second
        results = [m for m in talk(order["content"]) if m["role"] == "tool"]
        assert len(results) == 2 and results[1]["content"] == f"painted {stream}" and results[1]["tool_call_id"] in call.id, results
    elsewhere = await chat(model="trouble", tools=tools, messages=[user("tools elsewhere"), {"role": "assistant", "tool_calls": [{"id": "x1", "type": "function", "function": {"name": "paint", "arguments": "{}"}}]}, {"role": "tool", "tool_call_id": "x1", "content": "ok"}])
    assert elsewhere.choices[0].message.content == "done"
    shape = {"type": "json_schema", "json_schema": {"name": "a", "schema": {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"], "additionalProperties": False}}}
    shaped = await chat(model="trouble", messages=[user('text ' + json.dumps('{"a": 1}'))], response_format=shape); assert json.loads(shaped.choices[0].message.content) == {"a": 1}
    shapes = [r["response_format"]["json_schema"]["schema"]["required"] for r in mock_model.requests if "response_format" in r and r["messages"][-1]["content"].startswith("text ")]
    assert shapes == [["a"]], shapes
    assert "no agent" in (await refused(chat(model="nobody", messages=[user("x")]), openai.NotFoundError)).message
    for bad in (dict(n=2), dict(tool_choice="required", tools=tools), dict(response_format={"type": "json_object"})): await refused(chat(model="trouble", messages=[user("say x")], **bad), openai.BadRequestError)
    await refused(chat(model="trouble", messages=[user([{"type": "image_url", "image_url": {"url": "https://example.com/a.png"}}])]), openai.BadRequestError)
    assert (await chat(model="trouble", messages=[user("status 400")])).error["message"]
    await refused(collect(await chat(model="trouble", messages=[user("status 400")], stream=True)), openai.APIError)

async def openai_responses_work(s, http):
    client = openai_client(s, http); respond = client.responses.create
    one = await respond(model="trouble", input="say first response", instructions="Mind the step", metadata={"k": "v"})
    Response.model_validate(one.model_dump()); assert (one.output_text.strip(), one.status, one.metadata, one.usage.input_tokens) == ("first response", "completed", {"k": "v"}, 10), one
    assert "Mind the step" in system_of(heard("say first response"))
    events = [e async for e in await respond(model="trouble", input=[{"role": "user", "content": [{"type": "input_text", "text": "say second response"}]}], previous_response_id=one.id, stream=True)]
    kinds = [e.type for e in events]; two = events[-1].response
    assert kinds[:4] == ["response.created", "response.in_progress", "response.output_item.added", "response.content_part.added"] and kinds[-4:] == ["response.output_text.done", "response.content_part.done", "response.output_item.done", "response.completed"], kinds
    assert [e.sequence_number for e in events] == list(range(len(events))) and "".join(e.delta for e in events if e.type.endswith("text.delta")) == two.output_text == "second response " and two.previous_response_id == one.id
    assert [m["content"] for m in talk("say second response")][0] == "say first response"
    assert "gone on" in (await refused(respond(model="trouble", input="say x", previous_response_id=one.id), openai.ConflictError)).message
    assert (await client.responses.retrieve(two.id)).output_text == two.output_text
    tools = [{"type": "function", **PAINT, "strict": True}]; order = 'tools ' + json.dumps([["paint", {"color": "green"}]])
    async with client.responses.stream(model="trouble", input=order, tools=tools) as answer: first = await answer.get_final_response()
    [call] = first.output; assert call.type == "function_call" and json.loads(call.arguments) == {"color": "green"}, first
    answered = {"type": "function_call_output", "call_id": call.call_id, "output": "It is green"}
    assert (await respond(model="trouble", input=[answered], previous_response_id=first.id, tools=tools)).output_text == "done"
    assert [m["content"] for m in talk(order) if m["role"] == "tool"] == ["It is green"]
    one = await respond(model="trouble", input="say in a thread", conversation="thread-1"); await respond(model="trouble", input="say more thread", conversation="thread-1")
    assert len(talk("say more thread")) == 3
    later = await respond(model="trouble", input="say " + "w " * 60, background=True); assert later.status == "queued"
    assert (await client.responses.retrieve(later.id)).status in ("queued", "in_progress")
    await client.responses.cancel(later.id)
    for _ in range(100):
        if (await client.responses.retrieve(later.id)).status == "cancelled": break
        await asyncio.sleep(0.1)
    else: raise AssertionError("not cancelled")
    failed = await respond(model="trouble", input="status 400"); assert failed.status == "failed" and failed.error.message, failed
    for store in (True, False): assert (await http.post(f"{url(s)}/v1/responses", json={"model": "trouble", "input": "say x", "store": store})).json()["store"] is store
    await refused(client.responses.retrieve("resp_nothing"), openai.NotFoundError)

async def results_and_questions_can_come_together(s, http):
    client = openai_client(s, http); respond = client.responses.create; user = lambda text: {"role": "user", "content": text}
    tools = [{"type": "function", **PAINT}]; picture = "data:image/png;base64," + base64.b64encode(PNG).decode()
    order = "tools " + json.dumps([["paint", {"color": "both"}]])
    first = await respond(model="trouble", input=order, tools=tools); [call] = first.output
    result = {"type": "function_call_output", "call_id": call.call_id, "output": "It is both"}
    failed = await respond(model="trouble", input=[result, user("status 400")], previous_response_id=first.id, tools=tools); assert failed.status == "failed", failed
    again = await respond(model="trouble", input=[result, user("say both now")], previous_response_id=first.id, tools=tools); assert again.output_text.strip() == "both now", again
    asked_with = [r for r in mock_model.requests if words(r["messages"][-1]) == "say both now"]; assert len(asked_with) == 1, "it was asked once, with all of it"
    seen = talk("say both now"); assert [m["content"] for m in seen if m["role"] == "tool"] == ["It is both"] and words(seen[0]) == order, seen
    assert "waiting" in (await refused(respond(model="trouble", input=[result], previous_response_id=again.id), openai.ConflictError)).message
    more = await respond(model="trouble", input="say after both", previous_response_id=again.id); assert more.output_text.strip() == "after both", more
    await client.chat.completions.create(model="trouble", messages=[user("tools shown elsewhere"), {"role": "assistant", "tool_calls": [{"id": "x2", "type": "function", "function": {"name": "paint", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "x2", "content": "ok"}, user([{"type": "image_url", "image_url": {"url": picture}}])])
    seen = talk("tools shown elsewhere"); assert seen[-2]["role"] == "tool" and any(p["type"] == "image_url" for p in seen[-1]["content"]), seen

async def a_thread_that_was_refused_can_be_sent_again(s, http):
    user = lambda content: {"id": str(uuid.uuid4()), "role": "user", "content": content}; noted = {"id": "a", "role": "assistant", "content": "Noted"}
    async def send(thread, *messages): return await http.post(f"{url(s)}/ag-ui/trouble", json={"threadId": thread, "runId": "r", "messages": list(messages), "tools": [], "context": [], "state": {}, "forwardedProps": {}})
    for thread in (str(uuid.uuid4()), "ends with a colon:"):
        bad = [{"type": "text", "text": "I like coffee"}, {"type": "binary", "mimeType": "image/png", "data": base64.b64encode(b"\x00\xff\xfe").decode()}]
        assert (await send(thread, user(bad), noted, user("say never"))).status_code == 400
        order = f"say sent again {len(thread)}"; reply = await send(thread, user("I like tea"), noted, user(order))
        assert reply.status_code == 200 and [m["content"] for m in talk(order)] == ["I like tea", "Noted", order], (reply.text[:300], talk(order))
        order += " and on"; assert (await send(thread, user("I like tea"), noted, user("x"), noted, user(order))).status_code == 200
        assert len(talk(order)) == 5, "it went on in the same conversation"
    thread = str(uuid.uuid4()); replies = await asyncio.gather(*(send(thread, user("I like tea"), noted, user(f"say at once {i}")) for i in range(4)))
    codes = sorted(r.status_code for r in replies); assert codes[0] == 200 and set(codes) <= {200, 409}, codes
    ids = psql(f"SELECT count(*), count(DISTINCT s.id) FROM sessions s JOIN runs r ON r.session = s.id JOIN events e ON e.run = r.id AND e.seq = 1 WHERE s.outside = 'ag-ui:{thread}' AND e.body LIKE '%I like tea%'", s.database)
    assert ids == "1|1", f"the past is saved once: {ids}"

async def other_programs_are_kept_within_limits(s, http):
    long = "x" * 501; user = {"role": "user", "content": "say x"}
    post = lambda path, body: http.post(f"{url(s)}{path}", json=body)
    for more in ({"instructions": "i" * 300_000}, {"metadata": {"k": "v" * 300_000}}, {"conversation": long}):
        assert (await post("/v1/responses", {"model": "trouble", "input": "say x"} | more)).status_code == 400, list(more)
    for thread, run in ((long, "r"), ("t", long)): assert (await post("/ag-ui/trouble", {"threadId": thread, "runId": run, "messages": [{"id": "1"} | user], "tools": [], "context": [], "state": {}, "forwardedProps": {}})).status_code == 400
    say = lambda id, **more: {"jsonrpc": "2.0", "id": id, "method": "SendMessage", "params": {"message": {"messageId": "1", "role": "ROLE_USER", "parts": [{"text": "say x"}]} | more}}
    for path, body in (("/a2a/trouble", say(1, contextId=long)), ("/a2a/trouble", say(long)), ("/mcp", {"jsonrpc": "2.0", "id": long, "method": "ping"})):
        reply = await post(path, body); assert "at most 500" in reply.text and len(reply.text) < 1000, reply.text[:300]
    chat = lambda turns: post("/v1/chat/completions", {"model": "trouble", "messages": [m for i in range(turns // 2) for m in ({"role": "user", "content": f"q{i}"}, {"role": "assistant", "content": f"a{i}"})] + [{"role": "user", "content": "say long past"}]})
    began = time.monotonic(); reply = await chat(1900); took = time.monotonic() - began
    assert reply.status_code == 200 and len(talk("say long past")) == 1901 and took < 5, (reply.text[:200], took)
    assert (await chat(2100)).status_code == 413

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
    from agent_framework import tool
    painted = []
    @tool
    def paint(color: str) -> str:
        """Paints the page."""
        painted.append(color); return "painted by the framework"
    client = AGUIChatClient(endpoint=f"{url(s)}/ag-ui/trouble"); painter = Agent(client=client, tools=[paint]); order = "tools " + json.dumps([["paint", {"color": "teal"}]])
    assert (await painter.run(order, session=painter.create_session())).text == "done" and painted == ["teal"]
    assert [m["content"] for m in talk(order) if m["role"] == "tool"] == ["painted by the framework"], talk(order)
    assert talk(order)[1].get("tool_calls"), "it went on in the same conversation"
    session = painter.create_session(); order = "tools " + json.dumps([["paint", {"color": "gold"}]]); await painter.run(order, session=session)
    assert (await painter.run("say after gold", session=session)).text.strip() == "after gold"
    assert [m["role"] for m in talk("say after gold")] == ["user", "assistant", "tool", "assistant", "user"], talk("say after gold")

async def agent_framework_can_use_it_over_mcp(s, http):
    from agent_framework import MCPStreamableHTTPTool
    async with MCPStreamableHTTPTool(name="agents", url=f"{url(s)}/mcp") as tool:
        ask = next(f for f in tool.functions if f.name.endswith("ask_trouble"))
        assert "hello tool" in str((await ask.invoke(arguments={"question": "say hello tool"}))[0].text)

async def agent_framework_can_use_it_as_openai(s, http):
    from agent_framework import Agent, tool
    from agent_framework.openai import OpenAIChatClient, OpenAIChatCompletionClient
    for Client in (OpenAIChatClient, OpenAIChatCompletionClient):
        painted = []
        @tool
        def paint(color: str) -> str:
            """Paints the page."""
            painted.append(color); return "painted"
        agent = Agent(client=Client(model="trouble", async_client=openai_client(s, http)), instructions="Mind the framework", tools=[paint]); session = agent.create_session()
        assert (await agent.run(f"say hello {Client.__name__}", session=session)).text.strip() == f"hello {Client.__name__}"
        order = "tools " + json.dumps([["paint", {"color": Client.__name__}]])
        assert (await agent.run(order, session=session)).text == "done" and painted == [Client.__name__]
        stream = agent.run(f"say streamed {Client.__name__}", session=session, stream=True); pieces = [u.text async for u in stream if u.text]
        assert len(pieces) > 1 and (await stream.get_final_response()).text.strip() == f"streamed {Client.__name__}", (Client, pieces)
        assert talk(f"say streamed {Client.__name__}")[0]["content"] == f"say hello {Client.__name__}"

TESTS = [ag_ui_pages_have_tools_and_a_state, openai_chat_completions_work, openai_responses_work, results_and_questions_can_come_together, a_thread_that_was_refused_can_be_sent_again, other_programs_are_kept_within_limits, agent_framework_can_use_it_as_openai, a2a_streams_an_answer, a2a_goes_on_with_a_conversation, a2a_adds_to_cancels_and_follows_a_task, a2a_files_and_failures_get_through, ag_ui_events_are_valid, mcp_offers_the_agents_as_tools,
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
