"""Talks to the testbed server through a stand-in for Telegram. Needs the same settings as server_tests.py.

    python3 tests/telegram_tests.py TESTBED_PROGRAM [name ...]
"""
import concurrent.futures, email, html, html.parser, http.server, json, os, sys, threading, time, traceback, uuid
os.environ.setdefault("FIRST_PORT", "18400")
from server_tests import FOLDER, MODEL_PORT, PNG, Server, conversation, free_port, mock_model, psql, rounds

ADA, BO, STRANGER, GROUP = 11, 12, 99, -500
units = lambda text: len(text.encode("utf-16-le")) // 2

class Shown(html.parser.HTMLParser):
    """The text that Telegram would show, if it can read the HTML."""
    def __init__(self, text): super().__init__(convert_charrefs=True); self.open, self.text, self.bold, self.links = [], "", [], []; self.feed(text); self.close(); assert not self.open, "unclosed tag"
    def handle_starttag(self, tag, attrs): assert tag in ("b", "i", "code", "pre", "a"), tag; self.open.append(tag); self.links += [v for k, v in attrs if k == "href"]
    def handle_endtag(self, tag): assert self.open and self.open.pop() == tag, "crossed tags"
    def handle_data(self, data): self.text += data; self.bold += [data] if "b" in self.open else []

class Telegram:
    def __init__(self):
        self.lock, self.news = threading.RLock(), threading.Condition()
        self.updates, self.messages, self.calls, self.files, self.polling, self.conflicts, self.slow_down, self.blocked, self.disliked = [], {}, [], {}, 0, 0, 0, set(), set()
        self.port = free_port(); telegram = self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *_): pass
            def answer(self, status, body, kind="application/json"):
                self.send_response(status); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def do_GET(self): self.answer(200, telegram.files[self.path.removeprefix("/file/")], "application/octet-stream")
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])); method = self.path.removeprefix("/api/")
                if self.headers["Content-Type"].startswith("multipart/"):
                    parts = email.message_from_bytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body).get_payload()
                    asked = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True) for p in parts}
                else: asked = json.loads(body)
                try: result = {"ok": True, "result": telegram.answer(method, asked)}
                except Trouble as t: result = {"ok": False, "error_code": t.args[0], "description": t.args[1]} | ({"parameters": {"retry_after": t.args[2]}} if len(t.args) > 2 else {})
                try: self.answer(result.get("error_code", 200), json.dumps(result).encode())
                except OSError: pass
        class Listening(http.server.ThreadingHTTPServer): daemon_threads = True
        threading.Thread(target=Listening(("127.0.0.1", self.port), Handler).serve_forever, daemon=True).start()

    def answer(self, method, asked):
        if method == "getUpdates": return self.wait_for_updates(asked)
        with self.lock:
            self.calls.append((time.monotonic(), method, asked))
            if method in ("sendMessage", "editMessageText", "sendPhoto") and int(asked["chat_id"]) in self.blocked: raise Trouble(403, "Forbidden: bot was blocked by the user")
            if method in ("sendMessage", "editMessageText") and self.slow_down: self.slow_down -= 1; raise Trouble(429, "Too Many Requests: retry after 1", 1)
            if method == "getFile": return {"file_id": asked["file_id"], "file_path": asked["file_id"], "file_size": len(self.files[asked["file_id"]])}
            if method in ("sendMessage", "editMessageText"):
                text = asked["text"]; bold, links = [], []
                if asked.get("parse_mode") == "HTML":
                    try: shown = Shown(text); text, bold, links = shown.text, shown.bold, shown.links
                    except AssertionError as e: raise Trouble(400, f"Bad Request: can't parse entities: {e}")
                if not text.strip() or units(text) > 4096: raise Trouble(400, "Bad Request: message is too long or empty")
                buttons = [b for row in asked.get("reply_markup", {}).get("inline_keyboard", []) for b in row]
                assert all(len(b["callback_data"].encode()) <= 64 for b in buttons), buttons
                new = {"id": asked.get("message_id") or 1000 + len(self.messages), "chat": asked["chat_id"], "text": text, "bold": bold, "links": links, "buttons": {b["text"]: b["callback_data"] for b in buttons}, "edits": 0}
                old = self.messages.get(new["id"])
                if method == "editMessageText":
                    if old is None: raise Trouble(400, "Bad Request: message to edit not found")
                    if (old["text"], old["buttons"]) == (text, new["buttons"]): raise Trouble(400, "Bad Request: message is not modified: it's the same")
                    new["edits"] = old["edits"] + 1
                self.messages[new["id"]] = new
                return {"message_id": new["id"], "text": text}
            if method == "sendPhoto":
                if int(asked["chat_id"]) in self.disliked: raise Trouble(400, "Bad Request: PHOTO_INVALID_DIMENSIONS")
                new = {"id": 1000 + len(self.messages), "chat": int(asked["chat_id"]), "photo": asked["photo"], "text": "", "buttons": {}}; self.messages[new["id"]] = new
                return {"message_id": new["id"]}
            if method == "deleteMessage": self.messages[asked["message_id"]]["chat"] = 0
            return True

    def wait_for_updates(self, asked):
        with self.news:
            self.conflicts += self.polling > 0; self.polling += 1
            try:
                new = lambda: [u for u in self.updates if u["update_id"] >= asked["offset"]]
                self.news.wait_for(new, asked["timeout"]); return new()[:100]
            finally: self.polling -= 1

    def add(self, what):
        with self.news: self.updates.append({"update_id": 5000 + len(self.updates)} | what); self.news.notify_all()

    def says(self, chat, text="", by=None, **more):
        self.add({"message": {"message_id": 1, "from": {"id": by or chat}, "chat": {"id": chat, "type": "private" if chat > 0 else "supergroup"}} | ({"text": text} if text else {}) | more})

    def presses(self, message, button, by=None):
        self.add({"callback_query": {"id": "q1", "from": {"id": by or message["chat"]}, "data": message["buttons"][button], "message": {"message_id": message["id"], "text": message["text"], "chat": {"id": message["chat"], "type": "private" if message["chat"] > 0 else "supergroup"}}}})

    def gives(self, chat, **more): self.files[more.get("name", "f")] = more["data"]
    def shown(self, chat):
        with self.lock: return [m for m in self.messages.values() if m["chat"] == chat]

class Trouble(Exception): pass

def eventually(look, seconds=30, why=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = look()
        if found: return found
        time.sleep(0.05)
    raise AssertionError(f"never happened: {why() if why else ''}")

def says(chat, text): return eventually(lambda: next((m for m in T.shown(chat) if m["text"].strip() == text), None), why=lambda: ([m["text"][-200:] for m in T.shown(chat)], S.output()[-500:]))
def contains(chat, text): return eventually(lambda: next((m for m in T.shown(chat) if text in m["text"]), None), why=lambda: ([m["text"][-200:] for m in T.shown(chat)], S.output()[-500:]))

T = S = None
people = iter(range(100, 200))

def answers_grow_while_they_are_written():
    me = next(people); words = " ".join(f"w{i}" for i in range(90))
    T.says(me, f"say {words}")
    answer = says(me, words)
    assert answer["edits"] >= 2 and len(T.shown(me)) == 1, (answer["edits"], T.shown(me))
    assert any(c[1] == "sendChatAction" and c[2]["chat_id"] == me for c in T.calls)
    times = [t for t, m, a in T.calls if m in ("sendMessage", "editMessageText") and a["chat_id"] == me]
    assert min(b - a for a, b in zip(times, times[1:])) > 0.9, times

def a_conversation_goes_on_until_a_new_one():
    me = next(people)
    T.says(me, "say first tg"); says(me, "first tg")
    T.says(me, "say second tg"); says(me, "second tg")
    assert [m["content"].strip() for m in conversation("say second tg")] == ["say first tg", "first tg", "say second tg"], conversation("say second tg")
    T.says(me, "/new"); contains(me, "new conversation")
    T.says(me, "say third tg"); says(me, "third tg")
    assert [m["content"] for m in conversation("say third tg")] == ["say third tg"]

def answers_in_quick_succession_are_all_told():
    me = next(people)
    for i in range(4):
        T.says(me, f"text {json.dumps(f'answer {i} ' + 'x' * 300)}"); eventually(lambda: any(f"answer {i}" in json.dumps(r) and me for r in mock_model.requests)); time.sleep(0.4)
    for i in range(4): contains(me, f"answer {i} " + "x" * 300)
    order = [m["text"][:8] for m in sorted(T.shown(me), key=lambda m: m["id"])]; assert order == [f"answer {i}" for i in range(4)], order

def strangers_get_nothing():
    T.says(STRANGER, "say secret"); contains(STRANGER, f"added: {STRANGER}")
    T.says(GROUP - 1, "say secret", by=STRANGER); T.says(ADA, "say marker"); says(ADA, "marker")
    assert not T.shown(GROUP - 1) and not any("say secret" in json.dumps(r) for r in mock_model.requests)

def groups_share_a_conversation():
    T.says(GROUP, "say from ada", by=ADA); says(GROUP, "from ada")
    T.says(GROUP, "say from bo", by=BO); says(GROUP, "from bo")
    assert len(conversation("say from bo")) == 3
    T.says(GROUP, "/new@the_bot", by=BO); contains(GROUP, "new conversation")

def markdown_is_shown_as_it_is_meant():
    me = next(people)
    T.says(me, "text " + json.dumps("# Plan <1>\n\n- **bold** & `a<b`\n- [Docs](https://example.com/?a=1&b=\"2\")\n\n```py\nif a < b: **x**\n```\nan **open one, a [link](javascript:x)"))
    m = contains(me, "open one")
    assert m["bold"] == ["Plan <1>", "bold"] and m["links"] == ['https://example.com/?a=1&b=%222%22'], m
    assert m["text"] == "Plan <1>\n\n• bold & a<b\n• Docs\n\nif a < b: **x**\nan **open one, a [link](javascript:x)", m["text"]

def long_answers_take_more_messages():
    me = next(people); lines = [f"{i}: " + "å𝄞 " * 60 for i in range(60)]
    T.says(me, "text " + json.dumps("```\n" + "\n".join(lines) + "\n```"))
    # The last line may still be growing when it's first seen.
    last_line = lines[-1].strip(); eventually(lambda: any(m["text"].replace("`", "").strip().endswith(last_line) for m in T.shown(me)))
    last = contains(me, "59: "); shown = sorted(T.shown(me), key=lambda m: m["id"])
    assert len(shown) >= 3 and shown[-1] == last and all(units(m["text"]) <= 4096 for m in shown)
    assert [l.strip() for m in shown for l in m["text"].split("\n") if l.strip()] == [l.strip() for l in lines]

def a_button_approves_or_declines():
    me = next(people); path = FOLDER / f"sent-{me}"
    send = lambda line: "tools " + json.dumps([["send", {"path": str(path), "line": line}]])
    T.says(me, send("one")); ask = contains(me, "May the agent use send")
    assert '"line":"one"' in ask["text"].replace(" ", "") and not path.exists()
    T.presses(ask, "Decline"); contains(me, "→ Declined"); eventually(lambda: any(m["text"] == "done" for m in T.shown(me))); assert not path.exists()
    T.says(me, send("two")); ask = eventually(lambda: next((m for m in T.shown(me) if '"two"' in m["text"] and m["buttons"]), None))
    T.presses(ask, "Approve"); eventually(path.exists); assert path.read_text() == "two\n"
    T.presses(ask, "Approve"); contains(me, "isn't waiting")
    T.says(me, "say settled"); says(me, "settled")
    T.says(me, send("three")); ask = eventually(lambda: next((m for m in T.shown(me) if '"three"' in m["text"] and m["buttons"]), None))
    if "Approve for this conversation" in ask["buttons"]: T.presses(ask, "Approve for this conversation"); eventually(lambda: "three" in path.read_text()); T.says(me, send("four")); eventually(lambda: "four" in path.read_text())

def nobody_else_can_press_a_button():
    me, other = next(people), next(people); path = FOLDER / f"sent-{me}"
    T.says(me, "tools " + json.dumps([["send", {"path": str(path), "line": "x"}]])); ask = contains(me, "May the agent use send")
    T.presses(ask | {"chat": other}, "Approve"); eventually(lambda: any(m == "answerCallbackQuery" and "isn't waiting" in a["text"] for _, m, a in T.calls))
    assert not path.exists()

def a_form_is_filled_in_with_lines():
    me = next(people)
    T.says(me, "/agent trip"); contains(me, "trip answers from now on")
    T.says(me, "flow {}"); ask = contains(me, "Where do you want to go?")
    assert "to: The city" in ask["text"] and "with_breakfast: yes / no" in ask["text"], ask["text"]
    T.says(me, "To: Åre\nnights: 3\nwith_breakfast: yes")
    eventually(lambda: any("3 nights in Åre" in json.dumps(r, ensure_ascii=False) for r in mock_model.requests), why=lambda: [m["text"] for m in T.shown(me)])
    T.says(me, "/agent nobody"); contains(me, 'no agent called "nobody"')

def files_come_and_go():
    me = next(people)
    T.files["photos/1.png"] = PNG; T.files["docs/n.txt"] = "Öppet".encode()
    T.says(me, photo=[{"file_id": "small"}, {"file_id": "photos/1.png"}], caption="say a picture"); says(me, "a picture")
    [message] = [m for m in conversation("say a picture") if m["role"] == "user"]
    assert any(p["type"] == "image_url" and p["image_url"]["url"].startswith("data:image/png") for p in message["content"]), message
    T.says(me, document={"file_id": "docs/n.txt", "file_name": "note.txt", "mime_type": "text/plain"}); contains(me, "Öppet")
    T.says(me, sticker={"file_id": "x"}); contains(me, "I can only read")
    T.says(me, "/agent artist"); contains(me, "artist answers"); T.says(me, "draw")
    assert eventually(lambda: [m for m in T.shown(me) if m.get("photo")], why=lambda: [m["text"] for m in T.shown(me)])[0]["photo"][:4] == b"\x89PNG"

def answers_can_be_stopped_and_added_to():
    me = next(people)
    T.says(me, "say " + "w " * 200); eventually(lambda: T.shown(me)); T.says(me, "/stop"); contains(me, "(Stopped.)")
    T.says(me, "/stop"); contains(me, "nothing to stop")
    T.says(me, "say " + "v " * 40); eventually(lambda: any(m["text"].startswith("v") for m in T.shown(me))); T.says(me, "say and more")
    contains(me, "and more"); assert len([m for m in T.shown(me) if m["text"].startswith("v")]) == 1

def it_waits_when_telegram_says_so():
    me = next(people); T.slow_down = 2
    T.says(me, "say patience"); says(me, "patience"); assert T.slow_down == 0

def a_question_that_was_refused_is_asked_again():
    me = next(people); T.slow_down = 1
    T.says(me, "tools " + json.dumps([["send", {"path": f"/tmp/never-{me}", "line": "one"}]]))
    asked = eventually(lambda: next((m for m in T.shown(me) if "Approve" in m["buttons"]), None)); assert T.slow_down == 0
    T.presses(asked, "Decline"); contains(me, "Declined")

def a_message_that_was_deleted_is_written_again():
    me = next(people); words = " ".join(f"d{i}" for i in range(90))
    T.says(me, f"say {words}"); first = eventually(lambda: next(iter(T.shown(me)), None))
    with T.lock: first["chat"] = 0; T.messages[f"gone {first['id']}"] = T.messages.pop(first["id"])
    eventually(lambda: any(words in " ".join(m["text"].split()) for m in T.shown(me))); T.says(me, "say later"); says(me, "later")
    assert len(T.shown(me)) == 2, T.shown(me)

def a_picture_that_is_refused_holds_nothing_up():
    me = next(people); T.disliked.add(me)
    T.says(me, "/agent artist"); contains(me, "artist answers"); T.says(me, "draw"); contains(me, "a picture here that Telegram doesn't show"); T.says(me, "/new"); contains(me, "new conversation"); T.says(me, "/agent trouble"); contains(me, "trouble answers"); T.says(me, "say later"); says(me, "later")

def failures_are_told():
    me = next(people); T.says(me, "status 400"); contains(me, "The")

def another_instance_takes_over():
    global S
    me = next(people); words = " ".join(f"t{i}" for i in range(120))
    T.says(me, f"say {words}"); eventually(lambda: T.shown(me)); time.sleep(1)
    old, S = S, Server(S.database, **SETTINGS).ready(); old.kill()
    eventually(lambda: next((m for m in T.shown(me) if words in " ".join(m["text"].split())), None), 75, lambda: [m["text"] for m in T.shown(me)])
    T.says(me, "say later"); contains(me, "later")
    assert sum(words in " ".join(m["text"].split()) for m in T.shown(me)) == 1, T.shown(me)

TESTS = [answers_grow_while_they_are_written, answers_in_quick_succession_are_all_told, a_conversation_goes_on_until_a_new_one, strangers_get_nothing, groups_share_a_conversation, markdown_is_shown_as_it_is_meant, long_answers_take_more_messages, a_button_approves_or_declines,
         nobody_else_can_press_a_button, a_form_is_filled_in_with_lines, files_come_and_go, answers_can_be_stopped_and_added_to, failures_are_told,
         a_message_that_was_deleted_is_written_again, a_picture_that_is_refused_holds_nothing_up]
ALONE = [it_waits_when_telegram_says_so, a_question_that_was_refused_is_asked_again, another_instance_takes_over]

def attempt(test):
    began = time.monotonic()
    try: test(); print(f"ok   {test.__name__.replace('_', ' ')} ({time.monotonic() - began:.1f} s)", flush=True); return True
    except Exception as problem: print(f"FAIL {test.__name__.replace('_', ' ')}: {type(problem).__name__}: {str(problem)[:900]}\n{''.join(traceback.format_exception(problem)[-3:])[:900]}", flush=True); return False

if __name__ == "__main__":
    chosen = lambda tests: [t for t in tests if not sys.argv[2:] or t.__name__ in sys.argv[2:]]
    mock_model.start(MODEL_PORT); T = Telegram()
    database = f"telegram_{uuid.uuid4().hex[:8]}"; psql(f"CREATE DATABASE {database}")
    users = [(ADA, "ada"), (BO, "bo")] + [(n, f"p{n}") for n in range(100, 200)]
    SETTINGS = {"TELEGRAM_URL": f"http://127.0.0.1:{T.port}", "TELEGRAM_USERS": ", ".join(f"{n}={name}@example.com" for n, name in users)}
    S = Server(database, **SETTINGS).ready()
    try:
        with concurrent.futures.ThreadPoolExecutor(6) as pool: passed = list(pool.map(attempt, chosen(TESTS)))
        passed += [attempt(t) for t in chosen(ALONE)]
    finally: S.kill(); psql(f"DROP DATABASE {database} WITH (FORCE)")
    print(f"{sum(passed)} passed, {len(passed) - sum(passed)} failed; {T.conflicts} times two asked at once"); sys.exit(not all(passed))
