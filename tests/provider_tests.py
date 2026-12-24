# /// script
# requires-python = ">=3.12"
# dependencies = ["openai>=3.70", "anthropic>=2.20", "pydantic>=2", "mistralai>=1", "botocore>=1.45"]
# ///
"""Runs the same tool-using agent on every model provider, against stand-ins for them.

The stand-ins check each request against the providers' own published Python types, and answer with
events made from those types.

    uv run tests/provider_tests.py PATH_TO_TESTBED
"""
import base64, binascii, email.parser, http.server, json, os, struct, sys, tempfile, threading, typing, urllib.parse
import anthropic.types.beta as claude, botocore.session, botocore.validate, openai.types.responses as openai
from anthropic.types.beta.message_create_params import MessageCreateParamsStreaming
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials
from mistralai.client.models import ChatCompletionStreamRequest, CompletionChunk
from openai.types.responses.response_create_params import ResponseCreateParamsStreaming
from pydantic import TypeAdapter
from worker import work

CHECK_CLAUDE = TypeAdapter(MessageCreateParamsStreaming)
CHECK_OPENAI = TypeAdapter(ResponseCreateParamsStreaming)
CONVERSE = botocore.session.get_session().get_service_model("bedrock-runtime").operation_model("ConverseStream")
RED_DOT = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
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

def bedrock_events(second, text=("You are ", "Åsa ✓")):
    yield "messageStart", {"role": "assistant"}
    if second:
        for t in text: yield "contentBlockDelta", {"contentBlockIndex": 0, "delta": {"text": t}}
        yield "contentBlockStop", {"contentBlockIndex": 0}
    else:
        for d in ({"text": "hm"}, {"signature": "c2ln+/=="}): yield "contentBlockDelta", {"contentBlockIndex": 0, "delta": {"reasoningContent": d}}
        yield "contentBlockStop", {"contentBlockIndex": 0}
        yield "contentBlockStart", {"contentBlockIndex": 1, "start": {"toolUse": {"toolUseId": "tooluse_1", "name": "whoami"}}}
        for piece in ("", "{}"): yield "contentBlockDelta", {"contentBlockIndex": 1, "delta": {"toolUse": {"input": piece}}}
        yield "contentBlockStop", {"contentBlockIndex": 1}
    yield "messageStop", {"stopReason": "end_turn" if second else "tool_use"}
    yield "metadata", {"usage": {"inputTokens": 5, "outputTokens": 20, "totalTokens": 125, "cacheReadInputTokens": 100, "cacheWriteInputTokens": 0}, "metrics": {"latencyMs": 1}}

def frame(headers, body):
    """One message of an Amazon event stream."""
    head = b"".join(bytes([len(k)]) + k.encode() + b"\x07" + struct.pack(">H", len(v)) + v.encode() for k, v in headers.items())
    start = struct.pack(">II", 16 + len(head) + len(body), len(head))
    start += struct.pack(">I", binascii.crc32(start))
    whole = start + head + body
    return whole + struct.pack(">I", binascii.crc32(whole))

def check_bedrock(path, headers, raw, body):
    model, _ = path.removeprefix("/aws/model/").split("/")
    problems = botocore.validate.ParamValidator().validate({"modelId": urllib.parse.unquote(model)} | with_bytes(body), CONVERSE.input_shape)
    assert not problems.has_errors(), problems.generate_report()
    given = {k.lower(): v for k, v in headers.items()}
    same = AWSRequest("POST", "https://bedrock-runtime.eu-north-1.amazonaws.com" + path.removeprefix("/aws"), data=raw, headers={"X-Amz-Content-Sha256": given["x-amz-content-sha256"]})
    same.context["timestamp"] = given["x-amz-date"]
    signer = SigV4Auth(Credentials("AKIDEXAMPLE", "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", "session/token+=="), "bedrock", "eu-north-1")
    same.headers["X-Amz-Date"] = given["x-amz-date"]; same.headers["X-Amz-Security-Token"] = "session/token+=="
    signature = signer.signature(signer.string_to_sign(same, signer.canonical_request(same)), same)
    assert given["authorization"].endswith("Signature=" + signature), "wrong signature: " + given["authorization"]

def with_bytes(v):
    if isinstance(v, dict): return {k: base64.b64decode(x) if k == "bytes" else with_bytes(x) for k, x in v.items()}
    return [with_bytes(x) for x in v] if isinstance(v, list) else v

def mistral_events(second, text=("You are ", "Åsa ✓")):
    chunk = lambda delta, **more: {"id": "c", "object": "chat.completion.chunk", "created": 1, "model": "x", "choices": [{"index": 0, "delta": delta, "finish_reason": None} | more]}
    if second:
        yield chunk({"role": "assistant", "content": [{"type": "thinking", "thinking": [{"type": "text", "text": "hm"}]}, {"type": "text", "text": text[0]}]})
        last = chunk({"content": text[1]}, finish_reason="stop")
    else: last = chunk({"role": "assistant", "content": "", "tool_calls": [{"index": 0, "id": "Ab3dEf6hI", "type": "function", "function": {"name": "whoami", "arguments": "{}"}}]}, finish_reason="tool_calls")
    yield last | {"usage": {"prompt_tokens": 105, "completion_tokens": 20, "total_tokens": 125, "prompt_tokens_details": {"cached_tokens": 100}}}

# ---- Tools that the provider runs, and computers

OWN_ITEMS = [
    {"id": "fs_1", "type": "file_search_call", "status": "completed", "queries": ["opening hours"], "results": [{"file_id": "file-1", "filename": "hours.pdf", "score": 0.9, "text": "Open 9 to 5", "attributes": {}}]},
    {"id": "msg_0", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "Åbent 9 to 5.", "annotations": [{"type": "file_citation", "file_id": "file-1", "filename": "hours.pdf", "index": 13}], "logprobs": []}]},
    {"id": "ci_1", "type": "code_interpreter_call", "status": "completed", "code": "print(1)", "container_id": "c", "outputs": [{"type": "logs", "logs": "1\n"}]},
    {"id": "ig_1", "type": "image_generation_call", "status": "completed", "result": RED_DOT},
    {"id": "mcpl_1", "type": "mcp_list_tools", "server_label": "wiki", "tools": [{"name": "search", "input_schema": {"type": "object"}, "description": "", "annotations": None}]},
    {"id": "mcpr_1", "type": "mcp_approval_request", "server_label": "wiki", "name": "search", "arguments": '{"q":"x"}'},
    {"id": "cu_1", "type": "computer_call", "call_id": "call_c", "status": "completed", "pending_safety_checks": [{"id": "cu_sc_1", "code": "malicious_instructions", "message": "Looks like a trick."}], "actions": [{"type": "click", "button": "left", "x": 3, "y": 4}, {"type": "keypress", "keys": ["CTRL", "A"]}, {"type": "screenshot"}]}]
ITEMS_DONE = {"id": "msg_9", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "Done.", "annotations": [], "logprobs": []}]}
LATER_ITEMS = [{"id": "mcp_1", "type": "mcp_call", "server_label": "wiki", "name": "search", "arguments": '{"q":"x"}', "output": "found x", "error": None, "approval_request_id": "mcpr_1", "status": "completed"}]

def openai_items(items):
    base = next(openai_events(True))["response"]
    for i, item in enumerate(items):
        if item["type"] == "message":
            for part in item["content"]: yield {"type": "response.output_text.delta", "item_id": item["id"], "output_index": i, "content_index": 0, "delta": part["text"], "logprobs": []}
        yield {"type": "response.output_item.done", "output_index": i, "item": item}
    yield {"type": "response.completed", "response": base | {"status": "completed", "usage": {"input_tokens": 1, "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0}, "output_tokens": 1, "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 2}}}

SEARCHED = [{"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "hours"}},
    {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [{"type": "web_search_result", "title": "Hours", "url": "https://example.com/hours", "encrypted_content": "abc", "page_age": None}]},
    {"type": "mcp_tool_use", "id": "mcptoolu_1", "name": "search", "server_name": "wiki", "input": {"q": "x"}},
    {"type": "mcp_tool_result", "tool_use_id": "mcptoolu_1", "is_error": False, "content": [{"type": "text", "text": "found x", "citations": None}]},
    {"type": "server_tool_use", "id": "srvtoolu_2", "name": "bash_code_execution", "input": {"command": "ls"}},
    {"type": "bash_code_execution_tool_result", "tool_use_id": "srvtoolu_2", "content": {"type": "bash_code_execution_result", "stdout": "a.txt\n", "stderr": "", "return_code": 0, "content": []}}]
CLICKED = [{"type": "tool_use", "id": "toolu_c1", "name": "left_click", "toolset_name": "computer", "input": {"coordinate": [3, 4], "text": "ctrl"}},
    {"type": "tool_use", "id": "toolu_c2", "name": "type", "toolset_name": "computer", "input": {"text": "break"}},
    {"type": "tool_use", "id": "toolu_c3", "name": "screenshot", "toolset_name": "computer", "input": {}}]
CITED = [{"type": "text", "text": "Åben 9 to 5", "citations": [
    {"type": "page_location", "cited_text": "Open 9 to 5", "document_index": 0, "document_title": "hours.pdf", "file_id": None, "start_page_number": 2, "end_page_number": 3},
    {"type": "web_search_result_location", "cited_text": "9-5", "encrypted_index": "e", "title": "Hours", "url": "https://example.com/hours"}]}, {"type": "text", "text": "."}]

def claude_blocks(blocks, stop):
    yield {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}
    for i, b in enumerate(blocks):
        streamed = "input" in b
        yield {"type": "content_block_start", "index": i, "content_block": b | {"input": {}} if streamed else {"type": "text", "text": ""} if b["type"] == "text" else b}
        if streamed: yield {"type": "content_block_delta", "index": i, "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}}
        if b["type"] == "text":
            yield {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": b["text"]}}
            for c in b.get("citations", []): yield {"type": "content_block_delta", "index": i, "delta": {"type": "citations_delta", "citation": c}}
        yield {"type": "content_block_stop", "index": i}
    yield {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 2}}
    yield {"type": "message_stop"}

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *_): pass
    def answer(self, status, body, kind="application/json"):
        self.send_response(status); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        requests.append((self.path, dict(self.headers), None))
        if self.path.startswith("/identity"):
            # The two services write the time differently.
            return self.answer(200, json.dumps({"access_token": "entra-token", "resource": "https://ai.azure.com", "token_type": "Bearer"} | ({"expires_on": "4102444800"} if "X-IDENTITY-HEADER" in self.headers else {"expires_in": "3599"})).encode())
        self.answer(200, b"google-identity.jwt+/=\n", "text/plain")
    def do_POST(self):
        sent = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path.endswith("/files"):
            form = email.parser.BytesParser().parsebytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + sent)
            requests.append((self.path, dict(self.headers), {p.get_param("name", header="content-disposition"): (p.get_filename(), p.get_content_type(), p.get_payload(decode=True)) for p in form.get_payload()}))
            return self.answer(200, b'{"id":"file-9","object":"file"}')
        raw = sent.decode()
        if self.path.startswith("/sts"):
            requests.append((self.path, dict(self.headers), dict(urllib.parse.parse_qsl(raw))))
            return self.answer(200, json.dumps({"AssumeRoleWithWebIdentityResponse": {"AssumeRoleWithWebIdentityResult": {"Credentials": {"AccessKeyId": "AKIDEXAMPLE", "SecretAccessKey": "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", "SessionToken": "session/token+==", "Expiration": 4.102e9}}}}).encode())
        if self.path.startswith("/entra"):
            requests.append((self.path, dict(self.headers), dict(urllib.parse.parse_qsl(raw))))
            return self.answer(200, json.dumps({"token_type": "Bearer", "expires_in": 3599, "access_token": "entra-token"}).encode())
        body = json.loads(raw); requests.append((self.path, dict(self.headers), body))
        try:
            if self.path.startswith("/aws"):
                check_bedrock(self.path, self.headers, sent, body)
                if "since changed" in raw and "reasoningContent" in raw: return self.answer(400, json.dumps({"message": "messages.1.content.0: Invalid `signature` in `thinking` block. The block is bound to a different conversation."}).encode())
                events = bedrock_events(True, COUNT) if "outputConfig" in body else bedrock_events(len(body["messages"]) > 1)
                return self.answer(200, b"".join(frame({":event-type": kind, ":content-type": "application/json", ":message-type": "event"}, json.dumps(e | {"p": "abcdef"}).encode()) for kind, e in events), "application/vnd.amazon.eventstream")
            if self.path.startswith("/mistral"):
                ChatCompletionStreamRequest.model_validate(body)
                events = list(mistral_events(True, COUNT) if "response_format" in body else mistral_events(any(m["role"] == "tool" for m in body["messages"])))
                for e in events: CompletionChunk.model_validate(e)
                return self.answer(200, ("".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n").encode(), "text/event-stream")
            own = json.dumps(body)
            if any(t.get("type") == "file_search" for t in body.get("tools", [])):
                CHECK_OPENAI.validate_python(body, strict=False)
                events = [TypeAdapter(openai.ResponseStreamEvent).validate_python(e | {"sequence_number": i}).to_dict(mode="json") for i, e in enumerate(openai_items(LATER_ITEMS + [ITEMS_DONE]) if "mcp_approval_response" in own else openai_items(OWN_ITEMS))]
            elif "mcp_servers" in body:
                CHECK_CLAUDE.validate_python(body)
                events = list(claude_blocks(CITED, "end_turn") if "toolu_c1" in own else claude_blocks(CLICKED, "tool_use") if "srvtoolu_1" in own else claude_blocks(SEARCHED, "pause_turn"))
                for e in events: TypeAdapter(claude.BetaRawMessageStreamEvent).validate_python(e)
            elif "responses" in self.path:
                CHECK_OPENAI.validate_python(body, strict=False)
                events = [TypeAdapter(openai.ResponseStreamEvent).validate_python(e | {"sequence_number": i}).to_dict(mode="json") for i, e in enumerate(openai_events(True, COUNT) if "text" in body else openai_events(any(x.get("type") == "function_call_output" for x in body["input"])))]
            else:
                CHECK_CLAUDE.validate_python({"model": "in the URL"} | body)
                events = list(claude_events(True, COUNT) if "format" in body.get("output_config", {}) else claude_events(len(body["messages"]) > 1))
                for e in events:
                    if e["type"] != "ping": TypeAdapter(claude.BetaRawMessageStreamEvent).validate_python(e)
        except Exception as e:
            return self.answer(400, json.dumps({"error": {"type": "invalid_request_error", "message": str(e)[:280]}}).encode())
        self.answer(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events).encode(), "text/event-stream")

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

token_file = tempfile.NamedTemporaryFile("w", suffix=".jwt"); token_file.write("cluster-identity.jwt\n"); token_file.flush()

def run(agent, question="Who am I?", files=()):
    requests.clear()
    job = {"agent": agent, "caller": {"id": "1", "email": "asa@example.com"}, "history": [], "progress": {"added": [{"role": "user", "parts": [*files, {"Text": {"text": question}}]}], "started": [], "results": []}}
    lines, *_ = work(sys.argv[1], job, {"PATH": os.environ["PATH"], "PROVIDERS_URL": f"http://127.0.0.1:{server.server_port}", "TOKEN_FILE": token_file.name})
    return [l for l in lines if l != "Committing"], [r for r in requests if r[0].split("?")[0].endswith(("messages", "Predict", "responses", "converse-stream", "completions"))]

failed = 0
for agent in ("claude", "claude-direct", "responses", "azure", "bedrock", "mistral", "foundry", "foundry-agent", "foundry-hosted", "azure-service", "azure-machine", "azure-cluster"):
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
        elif agent == "bedrock":
            assert path == "/aws/model/eu.anthropic.claude-sonnet-5-6/converse-stream", path
            assert second["messages"][1]["content"] == [{"reasoningContent": {"reasoningText": {"text": "hm", "signature": "c2ln+/=="}}}, {"toolUse": {"toolUseId": "tooluse_1", "name": "whoami", "input": {}}}], second["messages"][1]
            assert second["messages"][2]["content"][0]["toolResult"]["content"] == [{"text": "1 asa@example.com"}]
            assert second["additionalModelRequestFields"] == {"thinking": {"type": "adaptive"}, "output_config": {"effort": "low"}}, second["additionalModelRequestFields"]
            [[_, _, trade]] = [r for r in requests if r[0] == "/sts/"]
            assert trade == {"Action": "AssumeRoleWithWebIdentity", "Version": "2011-06-15", "RoleSessionName": "agents", "RoleArn": "arn:aws:iam::1:role/agents", "WebIdentityToken": "google-identity.jwt+/="}, trade
        elif agent == "mistral":
            assert second["messages"][2]["tool_calls"][0]["id"] == second["messages"][3]["tool_call_id"] == "Ab3dEf6hI" and second["messages"][3]["name"] == "whoami" and second["reasoning_effort"] == "low"
        else:
            assert second["input"][1:3] == ITEMS and second["input"][3]["output"] == "1 asa@example.com" and second["store"] is False
        if agent == "claude": assert path == "/google/publishers/anthropic/models/test-model:streamRawPredict" and headers["Authorization"] == "Bearer google-token" and "model" not in second
        if agent == "claude-direct": assert "Authorization" not in headers and headers["anthropic-version"] == "2026-10-21"
        if agent == "foundry": assert path == "/project/openai/v1/responses" and headers["Authorization"] == "Bearer entra-token" and second["model"] == "test-model"
        if agent == "foundry-agent": assert path == "/project/openai/v1/responses" and second["agent_reference"] == {"type": "agent_reference", "name": "helper", "version": "2"} and not {"model", "tools", "instructions"} & second.keys()
        if agent == "foundry-hosted": assert path == "/project/agents/helper/endpoint/protocols/openai/responses?api-version=v1" and "model" not in second
        if agent.startswith("azure-"):
            assert path == "/project/openai/v1/responses" and headers["Authorization"] == "Bearer entra-token"
            [(path, headers, sent)] = [r for r in requests if r[0].startswith(("/identity", "/entra", "/metadata"))]
            if agent == "azure-service": assert path == "/identity?api-version=2019-08-01&resource=https%3A%2F%2Fai.azure.com" and headers["X-IDENTITY-HEADER"] == "only-here" and "Metadata" not in headers
            if agent == "azure-machine": assert path == "/identity?api-version=2018-02-01&resource=https%3A%2F%2Fai.azure.com&client_id=client-2" and headers["Metadata"] == "true"
            if agent == "azure-cluster": assert path == "/entra/tenant-1/oauth2/v2.0/token" and sent["client_assertion"] == "cluster-identity.jwt" and sent["client_id"] == "client-1"
            print("ok  ", agent); continue
        if agent == "azure":
            assert headers["Authorization"] == "Bearer entra-token"
            identity, trade = [r for r in requests if "metadata" in r[0]], [r for r in requests if "entra" in r[0]]
            assert len(identity) == len(trade) == 1 and identity[0][0] == "/metadata/identity?audience=api%3A%2F%2FAzureADTokenExchange" and identity[0][1]["Metadata-Flavor"] == "Google"
            assert trade[0][0] == "/entra/tenant-1/oauth2/v2.0/token" and trade[0][2] == {"grant_type": "client_credentials", "client_id": "client-1", "scope": "https://ai.azure.com/.default", "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": "google-identity.jwt+/="}
        if agent in ("foundry-agent", "foundry-hosted"): print("ok  ", agent); continue
        lines, calls = run(agent, "How many?")
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"], "additionalProperties": False}
        assert lines[-1] == "Finished", lines[-1]
        assert [l["Happened"]["event"]["StepFinished"]["result"] for l in lines[:-1] if "StepFinished" in l["Happened"]["event"]] == ['{"count":3}'], lines
        if agent in ("bedrock", "mistral"):
            shown = json.loads(calls[0][2]["outputConfig"]["textFormat"]["structure"]["jsonSchema"]["schema"]) if agent == "bedrock" else calls[0][2]["response_format"]["json_schema"]["schema"]
            assert shown == schema, shown
            print("ok  ", agent); continue
        assert calls[0][2].get("output_config", {}).get("format", {}).get("schema") == schema or calls[0][2].get("text", {}).get("format", {}).get("schema") == schema, calls[0][2]
        assert all(l["Happened"]["step"] == "count" for l in lines[:-1] if "TextDelta" in l["Happened"]["event"])
        print("ok  ", agent)
    except Exception as e:
        failed += 1; print("FAIL", agent, type(e).__name__, str(e)[:900])

def parts_of(lines): return [p for l in lines[:-1] if "MessageAdded" in l.get("Happened", {}).get("event", {}) and l["Happened"]["event"]["MessageAdded"]["message"]["role"] == "assistant" for p in l["Happened"]["event"]["MessageAdded"]["message"]["parts"] if "Opaque" not in p]

def openai_runs_its_own_tools():
    lines, calls = run("openai-tools")
    assert lines[-1] == "Finished", lines[-1]
    first, second = calls[0][2], calls[1][2]
    kinds = {t["type"]: t for t in first["tools"]}
    assert kinds["mcp"] == {"type": "mcp", "server_label": "wiki", "server_url": "https://example.com/mcp", "authorization": "secret", "allowed_tools": ["search"], "require_approval": "always"}, kinds["mcp"]
    assert kinds["computer"] == {"type": "computer"} and kinds["file_search"]["max_num_results"] == 3 and kinds["image_generation"]["size"] == "1024x1024" and "code_interpreter" in kinds
    assert set(first["include"]) == {"reasoning.encrypted_content", "code_interpreter_call.outputs", "file_search_call.results"}, first["include"]
    sent = second["input"]
    assert [i for i in sent if i.get("type") in ("file_search_call", "mcp_approval_request", "computer_call", "mcp_list_tools")] == [i for i in OWN_ITEMS if i["type"] in ("file_search_call", "mcp_approval_request", "computer_call", "mcp_list_tools")]
    assert not any(i.get("type") == "image_generation_call" for i in sent) and [i["role"] for i in sent if "you drew a picture here" in str(i.get("content"))] == ["developer"]
    assert {"type": "mcp_approval_response", "approval_request_id": "mcpr_1", "approve": True} in sent, sent[-3:]
    [screen] = [i for i in sent if i.get("type") == "computer_call_output"]
    assert screen["call_id"] == "call_c" and screen["output"] == {"type": "computer_screenshot", "image_url": "data:image/png;base64," + RED_DOT} and screen["acknowledged_safety_checks"] == [{"id": "cu_sc_1", "code": "malicious_instructions", "message": "Looks like a trick."}], screen
    parts = parts_of(lines)
    [sources] = [p["Sources"] for p in parts if "Sources" in p]
    assert sources["links"] == [{"title": "hours.pdf", "url": "", "file": "hours.pdf", "page": 0, "quote": "Open 9 to 5"}] and sources["marks"][0]["end"] == len("Åbent 9 to 5.".encode()), sources
    assert [p["Used"] for p in parts if "Used" in p] == [{"name": "file_search", "args": '["opening hours"]', "output": "hours.pdf: Open 9 to 5", "failed": False}, {"name": "wiki/search", "args": '{"q":"x"}', "output": "found x", "failed": False}], parts
    asked = [w for l in lines[:-1] if isinstance(l, dict) and "Asking" in l for w in l["Asking"]["ask"]["Decide"]["proposals"]]
    assert {w["name"]: w["what"] for w in asked} == {"wiki/search": "", "computer": "Looks like a trick."}, asked

def claude_runs_its_own_tools():
    pdf = {"File": {"id": "1", "name": "hours.pdf", "media_type": "application/pdf", "data": "JVBERi0="}}
    note = {"File": {"id": "2", "name": "note.txt", "media_type": "text/plain", "data": base64.b64encode("Öppet".encode()).decode()}}
    lines, calls = run("claude-tools", files=[pdf, note])
    assert lines[-1] == "Finished", lines[-1]
    first, second, third = (c[2] for c in calls)
    assert calls[0][1]["anthropic-beta"] == "thinking-binding-controls-2026-08-01,mcp-client-2025-11-20"
    assert first["mcp_servers"] == [{"type": "url", "name": "wiki", "url": "https://example.com/mcp", "authorization_token": "secret"}]
    assert {"type": "mcp_toolset", "mcp_server_name": "wiki", "default_config": {"enabled": False}, "configs": {"search": {"enabled": True}}} in first["tools"]
    assert first["messages"][0]["content"][0]["citations"] == {"enabled": True} and first["messages"][0]["content"][1]["source"] == {"type": "text", "media_type": "text/plain", "data": "Öppet"}, first["messages"][0]
    assert second["messages"][1]["content"] == SEARCHED, second["messages"][1]
    assert third["messages"][-2]["content"][-3:] == CLICKED, third["messages"][-2]
    results = third["messages"][-1]["content"]
    assert [(r["tool_use_id"], r["toolset_name"], r["is_error"]) for r in results] == [("toolu_c1", "computer", False), ("toolu_c2", "computer", True), ("toolu_c3", "computer", False)], results
    assert results[0]["content"] == "OK" and results[2]["content"][0]["source"]["data"] == RED_DOT
    parts = parts_of(lines)
    [sources] = [p["Sources"] for p in parts if "Sources" in p]
    assert sources["links"] == [{"title": "hours.pdf", "url": "", "file": "hours.pdf", "page": 2, "quote": "Open 9 to 5"}, {"title": "Hours", "url": "https://example.com/hours", "file": "", "page": 0, "quote": ""}], sources
    assert {m["end"] for m in sources["marks"]} == {len("Åben 9 to 5".encode())}, sources
    assert [(p["Used"]["name"], p["Used"]["output"]) for p in parts if "Used" in p] == [("wiki/search", "found x"), ("web_search", "")] and [p["Code"] for p in parts if "Code" in p] == [{"language": "bash", "code": "ls", "output": "a.txt\n", "failed": False}]

def bedrock_goes_on_without_outdated_reasoning():
    lines, calls = run("bedrock", "Who am I? Your instructions have since changed.")
    assert lines[-1] == "Finished", lines[-1]
    assert ["reasoningContent" in json.dumps(c[2]) for c in calls] == [False, True, False], calls
    assert calls[2][2]["messages"][1]["content"] == [{"toolUse": {"toolUseId": "tooluse_1", "name": "whoami", "input": {}}}], calls[2][2]["messages"]

def large_files_are_sent_once():
    pdf = {"File": {"id": "1", "name": 'år "1".pdf', "media_type": "application/pdf", "data": base64.b64encode(b"%PDF-1.7\r\n--x\x00" * 4).decode()}}
    lines, calls = run("kept", files=[pdf])
    assert lines[-1] == "Finished", lines[-1]
    [[_, _, form]] = [r for r in requests if r[0].endswith("/files")]
    assert form["purpose"][2] == b"user_data" and form["expires_after[seconds]"][2] == b"86400" and form["file"][1:] == ("application/pdf", b"%PDF-1.7\r\n--x\x00" * 4), form
    assert all(c[2]["input"][0]["content"][0] == {"type": "input_file", "file_id": "file-9"} for c in calls) and len(calls) == 2, calls[0][2]["input"][0]

for check in (openai_runs_its_own_tools, claude_runs_its_own_tools, bedrock_goes_on_without_outdated_reasoning, large_files_are_sent_once):
    try: check(); print("ok  ", check.__name__.replace("_", " "))
    except Exception as e: failed += 1; print("FAIL", check.__name__.replace("_", " "), f"line {e.__traceback__.tb_next.tb_lineno}", type(e).__name__, str(e)[:1500])
sys.exit(bool(failed))
