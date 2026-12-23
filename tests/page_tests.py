# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50"]
# ///
"""Uses the chat page in a real, headless Chrome against the testbed server and a mock model.
Needs the same Postgres settings as server_tests.py. BROWSER=chromium uses Playwright's own Chromium.

    uv run tests/page_tests.py TESTBED_PROGRAM [name ...]
"""
import json, os, sys, time, uuid
from playwright.sync_api import expect, sync_playwright
os.environ.setdefault("FIRST_PORT", "19800")
from server_tests import MODEL_PORT, Server, mock_model, psql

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
    assert page.locator(".run > *").evaluate_all("all => all.map(n => n.className)") == ["question", "text", "work", "text", "foot"], page.locator(".run > *").evaluate_all("all => all.map(n => n.className)")
    assert page.locator(".tool .state").all_inner_texts() == ["", "failed"]
    page.locator(".tool summary").first.click()
    assert "ada@example.com" in page.locator(".tool pre").nth(1).inner_text()
    page.locator(".tool summary").first.click()
    page.locator(".tool").first.evaluate("node => node.removeAttribute('open')")
    same_after_reload(page)

def steps_of_a_workflow_are_shown_with_their_results(page):
    ask(page, 'flow ' + json.dumps({"questions": ["say apples", "say pears"]}), "flow"); finished(page)
    names = page.locator(".step > summary .name").all_inner_texts()
    assert names[0] == "Plan" and names.count("Look") == 2, names
    assert page.locator(".busy").count() == 0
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

def everything_fits_on_a_phone(page):
    page.set_viewport_size({"width": 360, "height": 640})
    ask(page, "text " + json.dumps(HOSTILE + "\n" + "long" * 60 + "\n\n| a | b | c | d | e | f |\n|--|--|--|--|--|--|\n| 1 | 2 | 3 | 4 | 5 | 6 |\n")); finished(page)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('#scroll').scrollWidth <= innerWidth")
    expect(page.locator("#side")).to_be_hidden()
    page.click("#menu"); expect(page.locator("#side")).to_be_visible()
    page.keyboard.press("Escape"); expect(page.locator("#side")).to_be_hidden()

TESTS = [model_text_never_becomes_markup, common_markdown_is_understood, a_tool_call_can_be_opened_and_looks_the_same_after_a_reload, steps_of_a_workflow_are_shown_with_their_results, a_stopped_answer_can_be_continued,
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
