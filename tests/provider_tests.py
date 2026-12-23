# /// script
# requires-python = ">=3.12"
# dependencies = ["openai>=2", "anthropic>=0.80", "pydantic>=2"]
# ///
"""Runs the same tool-using agent on every model provider, against stand-ins for them.

The stand-ins check each request against the providers' own published Python types, and answer with
events made from those types.

    uv run tests/provider_tests.py PATH_TO_TESTBED
"""
import http.server, json, os, sys, threading, typing, urllib.parse
import anthropic.types as claude, openai.types.responses as openai
from anthropic.types.message_create_params import MessageCreateParamsStreaming
from openai.types.responses.response_create_params import ResponseCreateParamsStreaming
from pydantic import TypeAdapter
from worker import work

CHECK_CLAUDE = TypeAdapter(MessageCreateParamsStreaming)
CHECK_OPENAI = TypeAdapter(ResponseCreateParamsStreaming)
requests = []

def claude_events(second, text=("You are ", "Åsa ✓")):
    usage = {"input_tokens": 5, "output_tokens": 1, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 0}
    yield {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}}
    yield {"type": "ping"}
    blocks = [({"type": "text", "text": ""}, [{"type": "text_delta", "text": t} for t in text])] if second else [
        ({"type": "thinking", "thinking": "", "signature": ""}, [{"type": "thinking_delta", "thinking": "hm"}, {"type": "signature_delta", "signature": "c2ln+/=="}]),
        ({"type": "tool_use", "id": "toolu_1", "name": "whoami", "input": {}}, [{"type": "input_json_delta", "partial_json": ""}, {"type": "input_json_delta", "partial_json": "{}"}])]
    for i, (start, deltas) in enumerate(blocks):
        yield {"type": "content_block_start", "index": i, "content_block": start}
        for d in deltas: yield {"type": "content_block_delta", "index": i, "delta": d}
        yield {"type": "content_block_stop", "index": i}
    yield {"type": "message_delta", "delta": {"stop_reason": "end_turn" if second else "tool_use", "stop_sequence": None}, "usage": {"output_tokens": 20}}
    yield {"type": "message_stop"}

ITEMS = [{"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "ZW5j+/=="}, {"id": "fc_1", "type": "function_call", "status": "completed", "call_id": "call_1", "name": "whoami", "arguments": "{}"}]
def openai_events(second, text=("You are ", "Åsa ✓")):
    base = {"id": "resp_1", "object": "response", "created_at": 1, "model": "x", "output": [], "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], "error": None, "incomplete_details": None, "instructions": None, "metadata": {}, "temperature": 1, "top_p": 1}
    yield {"type": "response.created", "response": base | {"status": "in_progress"}}
    if second:
        for d in text: yield {"type": "response.output_text.delta", "item_id": "msg_1", "output_index": 0, "content_index": 0, "delta": d, "logprobs": []}
        yield {"type": "response.output_item.done", "output_index": 0, "item": {"id": "msg_1", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "".join(text), "annotations": []}]}}
    else:
        for i, item in enumerate(ITEMS): yield {"type": "response.output_item.done", "output_index": i, "item": item}
    usage = {"input_tokens": 105, "input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 0}, "output_tokens": 20, "output_tokens_details": {"reasoning_tokens": 3}, "total_tokens": 125}
    yield {"type": "response.completed", "response": base | {"status": "completed", "usage": usage}}

COUNT = ('{"count"', ":3}")

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *_): pass
    def answer(self, status, body, kind="application/json"):
        self.send_response(status); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        requests.append((self.path, dict(self.headers), None))
        self.answer(200, b"google-identity.jwt+/=\n", "text/plain")
    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path.startswith("/entra"):
            requests.append((self.path, dict(self.headers), dict(urllib.parse.parse_qsl(raw))))
            return self.answer(200, json.dumps({"token_type": "Bearer", "expires_in": 3599, "access_token": "entra-token"}).encode())
        body = json.loads(raw); requests.append((self.path, dict(self.headers), body))
        try:
            if "responses" in self.path:
                CHECK_OPENAI.validate_python(body, strict=False)
                events = [TypeAdapter(openai.ResponseStreamEvent).validate_python(e | {"sequence_number": i}).to_dict(mode="json") for i, e in enumerate(openai_events(True, COUNT) if "text" in body else openai_events(any(x.get("type") == "function_call_output" for x in body["input"])))]
            else:
                CHECK_CLAUDE.validate_python({"model": "in the URL"} | body)
                events = list(claude_events(True, COUNT) if "format" in body.get("output_config", {}) else claude_events(len(body["messages"]) > 1))
                for e in events:
                    if e["type"] != "ping": TypeAdapter(claude.RawMessageStreamEvent).validate_python(e)
        except Exception as e:
            return self.answer(400, json.dumps({"error": {"type": "invalid_request_error", "message": str(e)[:280]}}).encode())
        self.answer(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events).encode(), "text/event-stream")

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

def run(agent, question="Who am I?"):
    requests.clear()
    job = {"agent": agent, "caller": {"id": "1", "email": "asa@example.com"}, "history": [], "progress": {"added": [{"role": "user", "parts": [{"Text": {"text": question}}]}], "started": [], "results": []}}
    lines, *_ = work(sys.argv[1], job, {"PATH": os.environ["PATH"], "PROVIDERS_URL": f"http://127.0.0.1:{server.server_port}"})
    return [l for l in lines if l != "Committing"], [r for r in requests if r[0].endswith(("messages", "Predict", "responses"))]

failed = 0
for agent in ("claude", "claude-direct", "responses", "azure"):
    try:
        lines, calls = run(agent)
        assert lines[-1] == "Finished", lines[-1]
        text = "".join(l["Happened"]["event"]["TextDelta"]["text"] for l in lines[:-1] if "TextDelta" in l["Happened"]["event"])
        assert text == "You are Åsa ✓", text
        usage = [l["Happened"]["event"]["TokensUsed"]["usage"] for l in lines[:-1] if "TokensUsed" in l["Happened"]["event"]]
        assert usage == [{"input_tokens": 105, "output_tokens": 20, "cached_input_tokens": 100}] * 2, usage
        assert len(calls) == 2, [c[0] for c in calls]
        path, headers, second = calls[1]
        if agent.startswith("claude"):
            assert headers["anthropic-beta"] == "thinking-binding-controls-2026-08-01" and "anthropic_beta" not in second
            assert second["messages"][1]["content"][0] == {"type": "thinking", "thinking": "hm", "signature": "c2ln+/=="}
            assert second["messages"][2]["content"][0]["content"] == "1 asa@example.com"
        else:
            assert second["input"][1:3] == ITEMS and second["input"][3]["output"] == "1 asa@example.com" and second["store"] is False
        if agent == "claude": assert path == "/google/publishers/anthropic/models/test-model:streamRawPredict" and headers["Authorization"] == "Bearer google-token" and "model" not in second
        if agent == "claude-direct": assert "Authorization" not in headers and headers["anthropic-version"] == "2026-10-21"
        if agent == "azure":
            assert headers["Authorization"] == "Bearer entra-token"
            identity, trade = [r for r in requests if "metadata" in r[0]], [r for r in requests if "entra" in r[0]]
            assert len(identity) == len(trade) == 1 and identity[0][0] == "/metadata/identity?audience=api%3A%2F%2FAzureADTokenExchange" and identity[0][1]["Metadata-Flavor"] == "Google"
            assert trade[0][0] == "/entra/tenant-1/oauth2/v2.0/token" and trade[0][2] == {"grant_type": "client_credentials", "client_id": "client-1", "scope": "https://ai.azure.com/.default", "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": "google-identity.jwt+/="}
        lines, calls = run(agent, "How many?")
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"], "additionalProperties": False}
        assert lines[-1] == "Finished", lines[-1]
        assert [l["Happened"]["event"]["StepFinished"]["result"] for l in lines[:-1] if "StepFinished" in l["Happened"]["event"]] == ['{"count":3}'], lines
        assert calls[0][2].get("output_config", {}).get("format", {}).get("schema") == schema or calls[0][2].get("text", {}).get("format", {}).get("schema") == schema, calls[0][2]
        assert all(l["Happened"]["step"] == "count" for l in lines[:-1] if "TextDelta" in l["Happened"]["event"])
        print("ok  ", agent)
    except Exception as e:
        failed += 1; print("FAIL", agent, type(e).__name__, str(e)[:900])
sys.exit(bool(failed))
