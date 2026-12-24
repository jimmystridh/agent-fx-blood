# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50"]
# ///
"""Uses the chat page in a real, headless Chrome against the testbed server and a mock model.
Needs the same Postgres settings as server_tests.py. BROWSER=chromium uses Playwright's own Chromium.

    uv run tests/page_tests.py TESTBED_PROGRAM [name ...]
"""
import json, os, struct, sys, time, uuid, zlib
from playwright.sync_api import expect, sync_playwright
os.environ.setdefault("FIRST_PORT", "19800")
from server_tests import FOLDER, MODEL_PORT, Server, mock_model, psql, second_last_event_is

HOSTILE = """# Title <b>not bold</b>

<script>window.hacked = 1</script> <img src=x onerror="window.hacked = 2">

[bad](javascript:window.hacked=3) [data](data:text/html,<script>1</script>) [good](https://example.com/a_(b)) and https://example.com/x_y_z. Then **bold with `code`** and snake_case_name.

| Name | Count |
|:-----|------:|
| a \\| b | 1 |
| <i>c</i> | 2 |

1. one
   - inner `x < y`
2. two

```html
<img src=x onerror="window.hacked = 4">
**not bold**
```

> quoted *softly*
"""

def ask(page, text, agent="trouble"):
    page.select_option("#agent", agent)
    page.fill("#input", text)
    page.keyboard.press("Enter")

def finished(page): expect(page.locator("#send")).to_be_visible(timeout=20000)

def as_seen(page):
    """The conversation without what is only true for a moment."""
    page.wait_for_function("!document.querySelector('.working') && document.querySelector('.run')")
    page.wait_for_timeout(100)
    return page.locator("#log").inner_html()

def same_after_reload(page):
    live = as_seen(page)
    page.reload(); page.wait_for_selector(".run")
    again = as_seen(page)
    assert live == again, f"live:\n{live}\nreloaded:\n{again}"

def model_text_never_becomes_markup(page):
    ask(page, "text " + json.dumps(HOSTILE)); finished(page)
    text = page.locator(".run > .text")
    assert text.locator("script, img, i, b").count() == 0
    assert text.locator("a").evaluate_all("all => all.map(a => a.href)") == ["https://example.com/a_(b)", "https://example.com/x_y_z"], text.locator("a").evaluate_all("all => all.map(a => a.href)")
    assert text.locator("a").first.get_attribute("rel") == "noopener noreferrer"
    assert text.locator("h2").inner_text() == "Title <b>not bold</b>"
    assert text.locator("td").all_inner_texts() == ["a | b", "1", "<i>c</i>", "2"], text.locator("td").all_inner_texts()
    assert text.locator("ol > li").count() == 2 and text.locator("ol > li > ul > li code").inner_text() == "x < y"
    assert text.locator("strong code").inner_text() == "code" and "snake_case_name" in text.inner_text()
    assert "**not bold**" in text.locator("pre code").inner_text() and text.locator("blockquote em").inner_text() == "softly"
    assert page.evaluate("window.hacked") is None
    same_after_reload(page)

MARKDOWN = {
    "1. one\n   - in\n   - two\n2. b": '<ol start="1"><li>one<ul><li>in</li><li>two</li></ul></li><li>b</li></ol>',
    "- a\n  - b\n    - c\n- d": "<ul><li>a<ul><li>b<ul><li>c</li></ul></li></ul></li><li>d</li></ul>",
    "- a\n\n- b": "<ul><li><p>a</p></li><li><p>b</p></li></ul>",
    "3. a\n\n   para\n\n4. b": '<ol start="3"><li><p>a</p><p>para</p></li><li><p>b</p></li></ol>',
    "- a\ncontinued": "<ul><li>a\ncontinued</li></ul>",
    "Text:\n- b": "<p>Text:</p><ul><li>b</li></ul>",
    "It was\n2024. Then": "<p>It was\n2024. Then</p>",
    "* **x**: y\n* z": "<ul><li><strong>x</strong>: y</li><li>z</li></ul>",
    "**a** *b* ***c*** ~~d~~ `e``f`": "<p><strong>a</strong> <em>b</em> <strong><em>c</em></strong> <s>d</s> <code>e``f</code></p>",
    "2 * 3 * 4 and a_b_c": "<p>2 * 3 * 4 and a_b_c</p>",
    "# H\ntext\n---\nmore": "<h2>H</h2><p>text</p><hr><p>more</p>",
    "**bold\nover lines**": "<p><strong>bold\nover lines</strong></p>",
    "a  \nb": "<p>a<br>b</p>",
    "": "",
}

def common_markdown_is_understood(page):
    for source, wanted in MARKDOWN.items():
        made = page.evaluate("text => { const box = document.createElement('div'); box.append(...markdown(text)); return box.innerHTML; }", source)
        assert made == wanted, f"{source!r} became {made!r}"
    # Text arrives in pieces, so every beginning of an answer has to be drawable too, and quickly.
    slowest = page.evaluate("""text => { let slowest = 0; for (let i = 0; i <= text.length; i++) { const began = performance.now(); markdown(text.slice(0, i)); slowest = Math.max(slowest, performance.now() - began); } return slowest; }""", HOSTILE)
    assert slowest < 50, slowest
    for piece in ("**", "**a ", "*a", "_a ", "[", "[a](", "`", "```\n", "|", "| a |\n|---|\n", "> ", "- ", "1. ", "~~a", "<", "https://a.b/(", "\n- a\n  ", "\\"):
        took = page.evaluate("text => { const began = performance.now(); markdown(text); return performance.now() - began; }", piece * 4000)
        assert took < 1500, f"{took:.0f} ms for 4000 times {piece!r}"

def a_tool_call_can_be_opened_and_looks_the_same_after_a_reload(page):
    ask(page, 'tools {"say": "Let me look.", "calls": [["whoami", {}], ["missing", {}]]}'); finished(page)
    assert page.locator(".run > *").evaluate_all("all => all.map(n => n.className)") == ["asked", "text", "work", "text", "waiting", "foot"], page.locator(".run > *").evaluate_all("all => all.map(n => n.className)")
    assert page.locator(".tool .state").all_inner_texts() == ["", "failed"]
    page.locator(".tool summary").first.click()
    assert "ada@example.com" in page.locator(".tool pre").nth(1).inner_text()
    page.locator(".tool summary").first.click()
    page.locator(".tool").first.evaluate("node => node.removeAttribute('open')")
    same_after_reload(page)

def a_program_is_shown_with_what_it_called(page):
    code = "# Ask twice\nnames = [whoami() for _ in range(2)]\nprint(len(names), '<b>names</b>')\ncrash()"
    ask(page, "tools " + json.dumps([["run_program", {"code": code}]]), agent="programmer"); finished(page)
    program = page.locator(".tool:has(> .work)"); expect(program).to_have_count(1)
    expect(program.locator("> summary")).to_have_text("programAsk twicefailed")
    program.locator("> summary").click()
    expect(program.locator("> pre").first).to_have_text(code)
    expect(program.locator("> .work > .tool > summary .name")).to_have_text(["whoami", "whoami", "crash"])
    expect(program.locator("> pre").last).to_contain_text("2 <b>names</b>\nThe program was stopped at crash({})")
    expect(page.locator(".work .step, .restart")).to_have_count(0)
    program.locator("> summary").click()
    ask(page, "tools " + json.dumps([["run_program", {"code": 7}], ["run_program", {"code": ["a"]}]]), agent="programmer"); finished(page)
    expect(page.locator(".tool > summary .name")).to_have_text(["program", "whoami", "whoami", "crash", "run program", "run program"])
    same_after_reload(page)

def steps_of_a_workflow_are_shown_with_their_results(page):
    ask(page, 'flow ' + json.dumps({"questions": ["say apples", "say pears"]}), "flow"); finished(page)
    names = page.locator(".step > summary .name").all_inner_texts()
    assert names[0] == "Plan" and names.count("Look") == 2, names
    assert page.locator(".busy").count() == 0
    same_after_reload(page)

def an_answer_can_start_over_from_a_step(page):
    ask(page, 'flow {"questions": ["say one", "say two"]}', "flow"); finished(page)
    page.locator("summary", has_text="Gather").click()
    again = page.get_by_role("button", name="Start over from here gather")
    page.locator(".run").evaluate("node => { node.dataset.old = 'yes' }")
    again.click(); expect(again).to_have_text("Sure?")
    with page.expect_response(lambda r: r.url.endswith("/resume")) as reply: again.click()
    assert reply.value.status == 200
    expect(page.locator(".run[data-old]")).to_have_count(0); finished(page)
    expect(page.locator(".step > summary .name")).to_have_text(["Plan", "Look", "Look", "Gather"])
    same_after_reload(page)
    ask(page, "say more", "trouble"); finished(page)
    expect(page.locator(".restart:visible")).to_have_count(0)

def noted(line="x"):
    note = FOLDER / f"{uuid.uuid4()}"
    return note, ["send", {"path": str(note), "line": line}]
def card(page, n=0): return page.locator(".approval").nth(n)

def the_user_approves_or_declines_what_an_agent_wants_to_do(page):
    (one, first), (two, second) = noted("<b>Hello</b>\nthere"), noted()
    ask(page, "tools " + json.dumps([first, second]))
    expect(page.locator(".approval")).to_have_count(2)
    assert card(page).locator("h3").inner_text() == "May I use send?" and card(page).locator("dt").all_inner_texts() == ["path", "line"], card(page).inner_text()
    assert card(page).locator("dd").nth(1).inner_text() == "<b>Hello</b>\nthere" and not one.exists()
    expect(page.locator(".working")).to_have_count(0); expect(page.locator("#input")).to_have_attribute("placeholder", "Approve or decline above, or write something else")
    expect(page.locator("#list .open .needed")).to_have_count(1)
    card(page, 1).get_by_label("Note for the agent").fill("Not today")
    card(page, 1).get_by_role("button", name="Decline").click()
    expect(page.locator(".approval")).to_have_count(1)
    page.reload(); expect(page.locator(".approval")).to_have_count(1); expect(page.locator(".working")).to_have_count(0)
    expect(page.locator("#stop")).to_be_visible(); expect(page.locator("#send")).to_be_hidden()
    card(page).get_by_role("button", name="Approve", exact=True).click(); finished(page)
    expect(page.locator(".approval")).to_have_count(0); expect(page.locator("#list .needed")).to_have_count(0)
    assert page.locator(".tool .state").all_inner_texts() == ["approved", "declined"] and one.read_text() == "<b>Hello</b>\nthere\n" and not two.exists()
    assert "Not today" in page.locator(".tool pre").last.text_content()
    same_after_reload(page)

def rounds(*all): return "rounds " + json.dumps(all)

def questions_are_answered_in_a_form(page):
    ask(page, "flow go", "trip"); expect(page.locator(".approval")).to_have_count(1); one = card(page)
    assert one.locator("h3").inner_text() == "Where do you want to go?" and one.locator(".name").all_inner_texts() == ["To", "Nights", "With breakfast (optional)"] and "The city" in one.inner_text(), one.inner_text()
    one.get_by_role("button", name="Answer").click(); expect(page.locator(".problem")).to_have_text("Fill in to first.")
    one.get_by_label("To", exact=True).fill("Rome"); one.get_by_label("Nights").fill("2"); one.get_by_label("Yes").check(); one.get_by_role("button", name="Answer").click(); finished(page)
    expect(page.locator(".run > .text")).to_have_text(["notes: 2 nights in Rome"]); expect(page.locator(".approval")).to_have_count(0)
    page.reload(); finished(page); expect(page.locator(".run > .text")).to_have_text(["notes: 2 nights in Rome"])
    ask(page, rounds([["ask_user", {"question": "Which colours?", "choices": ["Red", "Blue", "Green"], "several": True}]], "thanks"), "careful"); expect(page.locator(".approval")).to_have_count(1)
    card(page).get_by_label("Red").check(); card(page).get_by_label("Green").check(); card(page).get_by_role("button", name="Answer").click(); finished(page)
    assert page.locator(".tool pre").last.text_content() == "Red\nGreen"

def lists_and_hidden_content_are_shown(page):
    ask(page, rounds([["update_todos", {"add": ["Look", "Tell"]}], ["whoami", {}]], "You are [$REF1].", [["update_todos", {"done": [{"id": 1, "how": "looked"}, {"id": 2}]}]], "All of it: [$REF1]"), "careful"); finished(page)
    for _ in range(2):
        expect(page.locator(".todos li")).to_have_count(2); assert page.locator(".todos li.done").count() == 2 and page.locator(".todos .state").inner_text() == "2 of 2"
        assert "ada@example.com" in page.locator(".run > .text").last.inner_text() and "var_" not in page.locator(".run").inner_text().split("All of it")[1]
        assert "- 1: Look" in page.locator(".note .said").first.text_content()
        page.reload(); finished(page)

def an_approval_shows_exactly_what_will_be_used(page):
    note = FOLDER / f"{uuid.uuid4()}"; long = "word " * 400; path = json.dumps(str(note))
    raw = [f'{{"path": {path}, "line": 9007199254740993}}', f'{{"path": {path}, "line": "a", "line": "b"}}', json.dumps({"path": str(note), "line": "to \u202eab"}), json.dumps({"line": long, "path": str(note)})]
    ask(page, "tools " + json.dumps([["send", r] for r in raw])); expect(page.locator(".approval")).to_have_count(4)
    values = lambda n: card(page, n).locator("dd").all_inner_texts()
    assert values(0)[1] == "9007199254740993" and values(1) == [raw[1]] and values(2)[1] == "to [U+202E]ab", (values(0), values(1), values(2))
    assert card(page, 3).locator("dt").all_inner_texts() == ["line\n2,000 characters", "path"] and card(page, 3).locator("dd").nth(1).is_visible()
    page.click("#stop"); finished(page)

def a_double_click_decides_only_once(page):
    (one, first), (two, second) = noted(), noted("a longer line")
    ask(page, "tools " + json.dumps([first, second])); expect(page.locator(".approval")).to_have_count(2); expect(page.locator(".working")).to_have_count(0)
    page.evaluate("scrollTo(0, 0)"); button = lambda n: card(page, n).get_by_role("button", name="Approve", exact=True)
    at = button(0).bounding_box(); x, y = at["x"] + at["width"] / 2, at["y"] + at["height"] / 2
    page.mouse.move(x, y); page.mouse.down(click_count=1); page.mouse.up(click_count=1); expect(page.locator(".approval")).to_have_count(1)
    now = button(0).bounding_box(); page.mouse.move(now["x"] + 5, now["y"] + 5); page.mouse.down(click_count=2); page.mouse.up(click_count=2); page.wait_for_timeout(300)
    assert page.locator(".approval").count() == 1 and button(0).is_enabled()
    button(0).focus(); page.keyboard.press("Enter"); finished(page); assert one.exists() and two.exists() and page.evaluate("document.activeElement.id") == "input"

def a_tool_is_approved_for_the_whole_conversation(page):
    notes, calls = zip(*[noted() for _ in range(3)])
    ask(page, "tools " + json.dumps(calls[:2])); expect(page.locator(".approval")).to_have_count(2)
    card(page).get_by_role("button", name="Approve in this whole conversation").click(); finished(page)
    ask(page, "tools " + json.dumps(calls[2:])); finished(page)
    assert all(n.exists() for n in notes) and page.locator(".approval").count() == 0

def the_user_writes_something_else_or_stops_what_waits(page):
    note, call = noted(); ask(page, "tools " + json.dumps([call])); expect(page.locator(".approval")).to_have_count(1); expect(page.locator(".working")).to_have_count(0)
    page.fill("#input", "say never mind"); page.keyboard.press("Enter"); finished(page)
    expect(page.locator(".run > .text")).to_have_text(["never mind"]); assert page.locator(".tool .state").all_inner_texts() == ["not approved"]
    same_after_reload(page)
    ask(page, "tools " + json.dumps([call])); expect(page.locator(".approval")).to_have_count(1); expect(page.locator(".working")).to_have_count(0)
    page.click("#stop"); finished(page); expect(page.locator(".approval")).to_have_count(0); expect(page.locator(".run").last.locator(".problem")).to_have_text("Stopped.")
    page.get_by_role("button", name="Continue").click(); expect(page.locator(".approval")).to_have_count(1)
    card(page).get_by_role("button", name="Approve", exact=True).click(); finished(page)
    assert note.read_text() == "x\n"

def a_workflow_waits_for_the_user(page):
    ask(page, "flow it", "sign"); expect(card(page).locator("h3")).to_have_text("May I go on?"); expect(card(page).locator("p")).to_have_text('Sign "flow it"?')
    assert card(page).get_by_role("button").all_inner_texts() == ["Approve", "Decline"]
    expect(page.locator(".working")).to_have_count(0)
    other = page.context.new_page(); other.goto(page.url); expect(other.locator(".approval")).to_have_count(1)
    card(other).get_by_label("Note for the agent").fill("go"); card(other).get_by_role("button", name="Approve").click(); finished(other); other.close()
    card(page).get_by_role("button", name="Decline").click(); finished(page)
    expect(page.locator(".run > .text")).to_have_text(["notes: signed go"])
    same_after_reload(page)

def a_stopped_answer_can_be_continued(page):
    ask(page, "say " + " ".join(f"w{i}" for i in range(40)))
    expect(page.locator(".run > .text")).to_contain_text("w5", timeout=10000)
    page.click("#stop"); finished(page)
    expect(page.locator(".problem")).to_have_text("Stopped.")
    page.reload()
    page.get_by_role("button", name="Continue").click()
    expect(page.locator(".run > .text")).to_contain_text("w39", timeout=10000); finished(page)
    assert page.locator(".problem").count() == 0 and page.locator(".run > .text").inner_text().split() == [f"w{i}" for i in range(40)]

def a_failure_is_explained(page):
    ask(page, "status 400"); finished(page)
    assert page.locator(".run.failed .problem").inner_text().strip()
    same_after_reload(page)

def a_lost_connection_loses_and_repeats_nothing(page):
    ask(page, "say " + " ".join(f"w{i}" for i in range(60)))
    expect(page.locator(".run > .text")).to_contain_text("w8", timeout=10000)
    page.context.set_offline(True); page.wait_for_timeout(700); page.context.set_offline(False)
    finished(page)
    assert page.locator(".run > .text").inner_text().split() == [f"w{i}" for i in range(60)], page.locator(".run > .text").inner_text()

def problems_are_said_in_plain_words(page):
    page.route("**/v1/sessions", lambda route: route.fulfill(status=401, body="Unauthorized") if route.request.method == "POST" else route.fallback())
    ask(page, "say hello"); finished(page)
    expect(page.locator(".problem")).to_have_text("Your sign-in has run out. Reload the page to sign in again.")
    assert page.input_value("#input") == "say hello" and page.locator(".run").count() == 0
    page.unroute("**/v1/sessions"); page.context.set_offline(True)
    page.keyboard.press("Enter"); finished(page)
    expect(page.locator(".problem").last).to_have_text("Can't reach the server. Check your connection and try again.")
    page.context.set_offline(False)
    page.keyboard.press("Enter"); finished(page)
    expect(page.locator(".run > .text")).to_have_text("hello ")
    assert page.locator(".problem").count() == 0

def another_conversation_can_be_opened_while_one_answers(page):
    ask(page, "say first answer"); finished(page)
    page.click("#new"); page.wait_for_selector(".empty")
    ask(page, "say " + " ".join(f"w{i}" for i in range(50)))
    expect(page.locator(".run > .text")).to_contain_text("w3", timeout=10000)
    page.locator("#list a", has_text="say first answer").first.click()
    expect(page.locator(".run > .text")).to_have_text("first answer ", timeout=10000)
    page.go_back()
    expect(page.locator(".run > .text")).to_contain_text("w49", timeout=10000)
    assert page.locator(".run > .text").inner_text().split() == [f"w{i}" for i in range(50)]

def a_long_answer_is_followed_to_its_end(page):
    ask(page, "say " + " ".join(f"line{i}" for i in range(30))); finished(page)
    ask(page, "text " + json.dumps("".join(f"{i}. point\n" for i in range(120)) + "\nThe very end.")); finished(page)
    in_view = "e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight }"
    end = page.locator(".run > .text").last.get_by_text("The very end.")
    assert end.evaluate(in_view) and page.locator("#input").evaluate(in_view)
    page.reload(); page.wait_for_selector(".run"); page.wait_for_timeout(200)
    assert end.evaluate(in_view) and page.locator("#input").evaluate(in_view)
    page.evaluate("() => { document.getElementById('scroll').scrollTop = 0 }")
    assert not end.evaluate(in_view) and page.locator("#input").evaluate(in_view)

def a_long_conversation_can_be_read_from_the_start(page):
    ask(page, "say the first"); finished(page)
    for _ in range(6): ask(page, "big 700"); finished(page)
    page.reload(); page.wait_for_selector(".earlier")
    assert page.locator(".run", has_text="say the first").count() == 0
    shown = page.locator(".run").count()
    page.evaluate("() => { document.getElementById('scroll').scrollTop = 0 }")
    before = page.locator(".run").first.bounding_box()["y"]
    page.click(".earlier"); expect(page.locator(".run")).not_to_have_count(shown)
    moved = page.locator(".run").nth(page.locator(".run").count() - shown).bounding_box()["y"] - before
    assert abs(moved) < 5, f"what was being read moved {moved} pixels"
    while page.locator(".earlier").count():
        shown = page.locator(".run").count()
        page.click(".earlier"); expect(page.locator(".run")).not_to_have_count(shown)
    assert page.locator(".run").count() == 7
    expect(page.locator(".run").first).to_contain_text("say the first")

def deleting_a_conversation_takes_two_clicks(page):
    ask(page, "say delete me"); finished(page)
    talk = page.locator("#list .talk.open")
    talk.hover(); talk.locator("button").click()
    expect(talk.locator("button")).to_have_text("Sure?")
    talk.locator("button").click()
    page.wait_for_selector(".empty")
    expect(page.locator("#list a", has_text="say delete me")).to_have_count(0)

def shift_enter_makes_a_new_line(page):
    page.fill("#input", "say one"); page.keyboard.press("Shift+Enter"); page.keyboard.type("two")
    assert page.input_value("#input") == "say one\ntwo" and page.locator(".run").count() == 0
    page.keyboard.press("Enter"); finished(page)
    assert page.locator(".question").inner_text() == "say one\ntwo"

def picture(width, height):
    """A PNG of noise, so that it doesn't compress."""
    rows = b"".join(b"\0" + os.urandom(width * 3) for _ in range(height))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")

def file(name, kind, data): return {"name": name, "mimeType": kind, "buffer": data}

def files_are_sent_and_shown(page):
    page.set_input_files("#picker", [file("small.png", "image/png", picture(20, 10)), file("notes <b>.txt", "text/plain", b"hello"), file("extra.txt", "text/plain", b"x")])
    page.locator("#files li").nth(2).get_by_role("button", name="Remove").click()
    expect(page.locator("#files li")).to_have_count(2)
    ask(page, "say seen"); finished(page)
    expect(page.locator("#files")).to_be_hidden()
    shown = page.locator(".asked .file")
    assert shown.nth(1).inner_text() == "notes <b>.txt" and shown.count() == 2
    page.wait_for_function("(i => i.complete && i.naturalWidth === 20 && i.src.includes('/v1/files/'))(document.querySelector('.asked img'))")
    same_after_reload(page)

def thoughts_code_and_pictures_are_shown(page):
    ask(page, "draw", "artist"); finished(page)
    rows = page.locator(".work > details > summary")
    assert [r.replace("\n", " ").split() for r in rows.all_inner_texts()] == [["Thought", "Planning"], ["ran", "code", "Draw", "a", "dot"]], rows.all_inner_texts()
    rows.first.click(); expect(page.locator(".work .said")).to_contain_text("A red dot."); rows.first.click()
    page.wait_for_function("(i => i.complete && i.naturalWidth === 1 && i.src.includes('/v1/files/'))(document.querySelector('.drawn img'))")
    order = page.evaluate("[...document.querySelector('.run').children].map(n => n.className.split(' ')[0])")
    assert order == ["asked", "work", "text", "drawn", "waiting", "foot"], order
    same_after_reload(page)

def a_recording_can_be_played(page):
    page.set_input_files("#picker", [file("call.wav", "audio/wav", b"RIFF" + struct.pack("<I", 8036) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8) + b"data" + struct.pack("<I", 8000) + b"\x80" * 8000)])
    page.wait_for_function("() => document.querySelector('#files audio')?.duration === 1")
    ask(page, "say heard"); finished(page)
    page.wait_for_function("() => (a => a?.duration === 1 && a.src.includes('/v1/files/'))(document.querySelector('.asked audio'))")
    same_after_reload(page)

def a_large_picture_is_made_smaller(page):
    page.set_input_files("#picker", [file("large.png", "image/png", picture(3000, 1500))])
    expect(page.locator("#files li")).to_have_count(1)
    ask(page, ""); finished(page)
    page.wait_for_function("document.querySelector('.asked img')?.naturalWidth === 2048")

def files_can_be_dropped_and_pasted(page):
    send = """(kind) => { const data = new DataTransfer(); data.items.add(new File(["a,b"], kind + ".csv", { type: "text/csv" }));
      const event = kind === "paste" ? new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }) : new DragEvent("drop", { dataTransfer: data, bubbles: true, cancelable: true });
      document.querySelector("#input").dispatchEvent(event); }"""
    page.evaluate(send, "paste"); expect(page.locator("#files li")).to_have_count(1)
    page.evaluate(send, "drop"); expect(page.locator("#files li")).to_have_count(2)

def unusable_files_come_back_with_the_reason(page):
    page.set_input_files("#picker", [file("odd.bin", "application/octet-stream", b"\0\1\2")])
    ask(page, "say x"); expect(page.locator(".problem")).to_contain_text("odd.bin isn't a picture, PDF, recording or text file")
    assert page.input_value("#input") == "say x" and page.locator("#files li").count() == 1 and page.locator(".run").count() == 0

def something_can_be_added_while_it_answers(page):
    ask(page, "say " + "one " * 40); page.wait_for_selector(".text")
    expect(page.locator("#send")).to_be_hidden()
    page.fill("#input", "say two"); expect(page.locator("#send")).to_be_visible(); page.keyboard.press("Enter")
    expect(page.locator(".waiting .question")).to_have_text("say two")
    expect(page.locator(".run > .text")).to_have_count(2, timeout=15000); finished(page)
    assert page.locator(".run").count() == 1 and page.locator(".waiting > *").count() == 0
    same_after_reload(page)

def a_slow_message_is_not_mistaken_for_a_quick_one(page):
    ask(page, "say " + "one " * 60); page.wait_for_selector(".text")
    held = []
    page.route("**/messages", lambda route: route.continue_() if held else held.append(route))
    page.fill("#input", "say slow"); page.keyboard.press("Enter"); expect(page.locator(".waiting .question")).to_have_count(1)
    while not held: page.wait_for_timeout(50)
    page.fill("#input", "say " + "quick " * 40); page.keyboard.press("Enter")
    expect(page.locator(".waiting .question")).to_have_count(2)
    expect(page.locator(".waiting .question")).to_have_text(["say slow"], timeout=15000)
    held[0].continue_()
    expect(page.locator(".waiting .question")).to_have_count(0, timeout=15000); finished(page)
    assert page.locator(".run").count() == 1 and page.input_value("#input") == ""

def what_was_not_read_can_be_sent_again(page):
    ask(page, "say " + "one " * 80); page.wait_for_selector(".text")
    page.fill("#input", "say two"); page.keyboard.press("Enter"); expect(page.locator(".waiting .question")).to_have_count(1)
    page.click("#stop"); expect(page.locator(".problem")).to_have_text("Stopped.")
    assert page.input_value("#input") == "say two" and page.locator(".waiting > *").count() == 0

def answer_is(page, parts):
    message = json.dumps({"role": "assistant", "parts": parts}, separators=(",", ":")).replace("'", "''")
    run = psql("SELECT id FROM runs ORDER BY created_at DESC LIMIT 1", page.database)
    second_last_event_is(page.database, run, message)
    page.reload(); page.wait_for_selector(".run .text")

def sources_are_linked_where_they_belong(page):
    text = "Öl kostar **5 kr**. `x`\n\n- Ja\n"
    ask(page, "text " + json.dumps(text)); finished(page)
    at = lambda words: len(text[:text.index(words) + len(words)].encode())
    links = [{"title": "A <b>", "url": "https://a.example/1"}, {"title": "bad", "url": "javascript:alert(1)"}]
    source = {"Sources": {"links": links, "marks": [{"end": at("kr**."), "link": 0}, {"end": at("Ja"), "link": 1}, {"end": 9999, "link": 0}], "suggestions": "<style>a{color:red}</style><a href='https://google.example'>chip</a>"}}
    answer_is(page, [{"Text": {"text": text}}, source])
    assert page.locator(".run > .text p").first.inner_text() == "Öl kostar 5 kr.1 x" and page.locator(".run > .text li").inner_text() == "Ja"
    assert page.locator(".mark a").get_attribute("href") == "https://a.example/1" and page.locator(".sources a").count() == 1
    assert page.locator(".sources").inner_text() == "Sources: 1 A <b> · 2 bad"
    expect(page.frame_locator(".suggestions").locator("a")).to_have_text("chip")

def places_in_documents_can_be_read(page):
    ask(page, 'text "Open now."'); finished(page)
    links = [{"title": "Hours.pdf", "url": "", "file": "f1", "page": 3, "quote": "Open <b>nine</b> to five"}, {"title": "Notes.md", "url": "", "file": "f2", "page": 0, "quote": "Closed on Sundays"}, {"title": "Old.txt", "url": "", "file": "f3", "page": 0, "quote": ""}]
    answer_is(page, [{"Used": {"name": "file_search", "args": '["hours"]', "output": "Hours.pdf: Open <i>nine</i>", "failed": False}}, {"Text": {"text": "Open now."}}, {"Sources": {"links": links, "marks": [{"end": 8, "link": 0}, {"end": 8, "link": 1}, {"end": 8, "link": 2}], "suggestions": ""}}])
    assert page.locator(".sources").inner_text() == "Sources: 1 Hours.pdf, page 3 · 2 Notes.md · 3 Old.txt"
    page.locator(".mark button").first.click(); expect(page.locator(".quoted")).to_have_text("Open <b>nine</b> to five")
    page.locator(".sources button").nth(1).click(); expect(page.locator(".quoted")).to_have_text("Closed on Sundays")
    assert page.locator("[aria-expanded=true]").count() == 2
    page.locator(".sources button").nth(1).click(); expect(page.locator(".quoted")).to_have_count(0)
    used = page.locator(".tool"); expect(used.locator(".name")).to_have_text("file search"); used.locator("summary").click()
    expect(used.locator("pre").last).to_have_text("Hours.pdf: Open <i>nine</i>")

def a_shortened_conversation_says_so(page):
    for i in range(3): ask(page, f"say {i} " + "word " * 25, "brief"); finished(page)
    ask(page, "say end", "brief"); finished(page)
    note = page.locator(".note").last
    expect(note).to_contain_text("Earlier messages were summed up"); note.locator("summary").click()
    expect(note.locator(".said")).to_contain_text("summary of"); note.evaluate("node => node.removeAttribute('open')")
    same_after_reload(page)

def documents_and_facts_can_be_managed(page):
    ask(page, 'tools [["remember", {"fact": "Likes <i>tea</i>"}]]'); finished(page)
    page.click("#shelf"); expect(page.locator("#facts li .name")).to_have_text("Likes <i>tea</i>")
    page.set_input_files("#document-picker", [file("Guide.md", "text/markdown", b"# Guide"), file("Report.pdf", "application/pdf", b"%PDF-1.7\nwords"), file("a.png", "image/png", picture(2, 2))])
    expect(page.locator("#documents li")).to_have_count(2); expect(page.locator("#documents-problem")).to_contain_text("Pictures can be sent with a question")
    expect(page.locator("#documents li.ready")).to_have_count(2, timeout=10000)
    for row in ("#facts li", "#documents li", "#documents li"):
        before = page.locator(row).count(); remove = page.locator(row).first.locator("button"); remove.click(); remove.click()
        expect(page.locator(row)).to_have_count(before - 1)
    page.keyboard.press("Escape"); expect(page.locator("#shelves")).to_be_hidden()

def everything_fits_on_a_phone(page):
    page.set_viewport_size({"width": 360, "height": 640})
    ask(page, "text " + json.dumps(HOSTILE + "\n" + "long" * 60 + "\n\n| a | b | c | d | e | f |\n|--|--|--|--|--|--|\n| 1 | 2 | 3 | 4 | 5 | 6 |\n")); finished(page)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('#scroll').scrollWidth <= innerWidth")
    expect(page.locator("#side")).to_be_hidden()
    page.click("#menu"); expect(page.locator("#side")).to_be_visible()
    page.keyboard.press("Escape"); expect(page.locator("#side")).to_be_hidden()

TESTS = [questions_are_answered_in_a_form, lists_and_hidden_content_are_shown, the_user_approves_or_declines_what_an_agent_wants_to_do, an_approval_shows_exactly_what_will_be_used, a_double_click_decides_only_once, a_tool_is_approved_for_the_whole_conversation, the_user_writes_something_else_or_stops_what_waits, a_workflow_waits_for_the_user, an_answer_can_start_over_from_a_step, thoughts_code_and_pictures_are_shown, a_recording_can_be_played, files_are_sent_and_shown, a_large_picture_is_made_smaller, files_can_be_dropped_and_pasted, unusable_files_come_back_with_the_reason, something_can_be_added_while_it_answers, a_slow_message_is_not_mistaken_for_a_quick_one, what_was_not_read_can_be_sent_again,
         sources_are_linked_where_they_belong, places_in_documents_can_be_read, a_shortened_conversation_says_so, documents_and_facts_can_be_managed, model_text_never_becomes_markup, common_markdown_is_understood, a_tool_call_can_be_opened_and_looks_the_same_after_a_reload, a_program_is_shown_with_what_it_called, steps_of_a_workflow_are_shown_with_their_results, a_stopped_answer_can_be_continued,
         a_failure_is_explained, a_lost_connection_loses_and_repeats_nothing, problems_are_said_in_plain_words, another_conversation_can_be_opened_while_one_answers, a_long_answer_is_followed_to_its_end, a_long_conversation_can_be_read_from_the_start, deleting_a_conversation_takes_two_clicks,
         shift_enter_makes_a_new_line, everything_fits_on_a_phone]

def main():
    chosen = [t for t in TESTS if not sys.argv[2:] or t.__name__ in sys.argv[2:]]
    mock_model.start(MODEL_PORT)
    database, failed = f"page_{uuid.uuid4().hex[:8]}", 0
    psql(f"CREATE DATABASE {database}")
    server = Server(database).ready()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.environ.get("BROWSER", "chrome"))
            for test in chosen:
                began, complaints = time.monotonic(), []
                page = browser.new_context().new_page()
                page.database = database
                page.on("pageerror", lambda problem: complaints.append(str(problem)))
                page.on("console", lambda m: complaints.append(m.text) if "Content Security Policy" in m.text else None)
                page.goto(f"http://127.0.0.1:{server.port}/"); page.wait_for_selector("#agent option", state="attached")
                try:
                    test(page)
                    assert not complaints, complaints
                    print(f"ok   {test.__name__.replace('_', ' ')} ({time.monotonic() - began:.1f} s)", flush=True)
                except Exception as problem:
                    failed += 1
                    print(f"FAIL {test.__name__.replace('_', ' ')}: {type(problem).__name__}: {str(problem)[:1500]} {complaints}", flush=True)
                page.context.close()
            browser.close()
    finally:
        server.kill(); psql(f"DROP DATABASE {database} WITH (FORCE)")
    print(f"{len(chosen) - failed} passed, {failed} failed")
    sys.exit(bool(failed))

if __name__ == "__main__": main()
