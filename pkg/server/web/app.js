const $ = id => document.getElementById(id);
const pause = ms => new Promise(done => setTimeout(done, ms));

function make(tag, className, ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children);
  return node;
}

function button(label, act) {
  const node = make("button", "small", label);
  node.type = "button";
  node.addEventListener("click", () => act(node));
  return node;
}

function copier(textOf) {
  return button("Copy", async node => {
    try { await navigator.clipboard.writeText(textOf()); node.textContent = "Copied"; } catch { node.textContent = "Couldn't copy"; }
    setTimeout(() => { node.textContent = "Copy"; }, 1500);
  });
}

// ---- Markdown. It only ever makes elements and text nodes, so nothing a model writes can become markup.

// Limits on length and depth keep text that was made to be slow from freezing the page.
const DEEPEST = 12;
const INLINE = /(`+)([\s\S]{0,3000}?[^`])\1(?!`)|\*\*(?=\S)([\s\S]{0,3000}?\S)\*\*(?!\*)|~~(?=\S)([\s\S]{0,3000}?\S)~~|\*(?=[^\s*])([^*]{0,3000}[^\s*])\*|(?<![\w])_(?=[^\s_])([^_]{0,3000}[^\s_])_(?![\w])|\[([^\]]{0,1000})\]\(<?((?:[^\s()<>]|\([^\s()<>]*\))+)>?(?:\s+"[^"]*")?\)|<?(https?:\/\/[^\s<>]+)>?|\\([\\`*_{}[\]()#+\-.!|>~])/;

function link(address, ...children) {
  let url;
  try { url = new URL(address); } catch { return null; }
  if (!["http:", "https:", "mailto:"].includes(url.protocol)) return null;
  const node = make("a", "", ...children);
  node.href = url.href;
  node.target = "_blank";
  node.rel = "noopener noreferrer";
  return node;
}

function inline(text, depth = 0) {
  if (depth > DEEPEST) return [text];
  const out = [];
  while (text) {
    const m = INLINE.exec(text);
    if (!m) { out.push(text); break; }
    if (m.index) out.push(text.slice(0, m.index));
    let rest = text.slice(m.index + m[0].length);
    if (m[1]) out.push(make("code", "", m[2].trim() || m[2]));
    else if (m[3]) out.push(make("strong", "", ...inline(m[3], depth + 1)));
    else if (m[4]) out.push(make("s", "", ...inline(m[4], depth + 1)));
    else if (m[5] ?? m[6]) out.push(make("em", "", ...inline(m[5] ?? m[6], depth + 1)));
    else if (m[8]) out.push(link(m[8], ...inline(m[7], depth + 1)) ?? m[0]);
    else if (m[9]) {
      let address = m[9].replace(/[.,;:!?'"*_]+$/, "");
      while (address.endsWith(")") && address.split(")").length > address.split("(").length) address = address.slice(0, -1);
      if (!m[0].startsWith("<")) rest = m[9].slice(address.length) + rest;
      out.push(link(address, address) ?? address);
    } else out.push(m[10]);
    text = rest;
  }
  return out;
}

const cells = row => row.trim().replace(/^\||(?<!\\)\|$/g, "").split(/(?<!\\)\|/).map(c => c.trim().replaceAll("\\|", "|"));
const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const ENDS_PARAGRAPH = /^\s*(>|#{1,6}\s|`{3}|~{3}|[-*+]\s+\S|1[.)]\s|([-*_])(\s*\2){2,}\s*$)/;
const indentOf = line => line.length - line.trimStart().length;

function codeBlock(text) {
  const block = make("div", "block", make("pre", "", make("code", "", text)));
  block.append(copier(() => text));
  return block;
}

function table(head, rule, rows) {
  const sides = cells(rule).map(c => /^:-+:$/.test(c) ? "center" : c.endsWith(":") ? "right" : "");
  const row = (tag, line) => make("tr", "", ...sides.map((side, i) => make(tag, side, ...inline(cells(line)[i] ?? ""))));
  return make("div", "table", make("table", "", make("thead", "", row("th", head)), make("tbody", "", ...rows.map(r => row("td", r)))));
}

function markdown(text, depth = 0) {
  if (depth > DEEPEST) return [text];
  const lines = text.replaceAll("\r\n", "\n").replaceAll("\t", "    ").split("\n");
  const out = [];
  let i = 0;
  const takeWhile = test => { const from = i; while (i < lines.length && test(lines[i], i)) i++; return lines.slice(from, i); };
  while (i < lines.length) {
    const line = lines[i];
    let m;
    if (!line.trim()) { i++; continue; }
    if ((m = /^(\s*)(`{3,}|~{3,})/.exec(line))) {
      i++;
      const body = takeWhile(l => !(l.trim().startsWith(m[2]) && !l.trim().slice(m[2].length).trim().replaceAll(m[2][0], "")));
      i++;
      out.push(codeBlock(body.map(l => l.slice(Math.min(m[1].length, indentOf(l)))).join("\n")));
    } else if ((m = /^(#{1,6})\s+(.*?)\s*#*$/.exec(line))) {
      i++;
      out.push(make(`h${Math.min(4, Math.max(2, m[1].length + (m[1].length < 3 ? 1 : 0)))}`, "", ...inline(m[2])));
    } else if (RULE.test(line)) {
      i++;
      out.push(make("hr"));
    } else if (/^\s*>/.test(line)) {
      out.push(make("blockquote", "", ...markdown(takeWhile(l => /^\s*>/.test(l)).map(l => l.replace(/^\s*> ?/, "")).join("\n"), depth + 1)));
    } else if (ITEM.test(line)) {
      out.push(list());
    } else if (line.includes("|") && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] ?? "") && cells(line).length === cells(lines[i + 1]).length) {
      i += 2;
      out.push(table(line, lines[i - 1], takeWhile(l => l.includes("|"))));
    } else {
      const first = i;
      const words = takeWhile((l, at) => l.trim() && (at === first || !ENDS_PARAGRAPH.test(l)));
      const paragraph = make("p");
      words.forEach((l, n) => {
        if (n) paragraph.append(/( {2}|\\)$/.test(words[n - 1]) ? make("br") : "\n");
        paragraph.append(l.trim().replace(/\\$/, ""));
      });
      paragraph.replaceChildren(...[...paragraph.childNodes].flatMap(n => n.nodeType === Node.TEXT_NODE ? [n.data] : [n]).reduce((all, n) => (typeof n === "string" && typeof all.at(-1) === "string" ? all.push(all.pop() + n) : all.push(n), all), []).flatMap(n => typeof n === "string" ? inline(n) : [n]));
      out.push(paragraph);
    }
  }
  return out;

  function list() {
    const [, indent, mark] = ITEM.exec(lines[i]);
    const ordered = /\d/.test(mark);
    const node = make(ordered ? "ol" : "ul");
    if (ordered) node.start = parseInt(mark);
    let loose = false;
    while (i < lines.length) {
      const m = ITEM.exec(lines[i]);
      if (!m || m[1].length > indent.length + 1 && node.children.length === 0 || m[1].length < indent.length || /\d/.test(m[2]) !== ordered) break;
      const inner = m[1].length + 2;
      i++;
      const body = [m[3], ...takeWhile((l, at) => l.trim() ? indentOf(l) >= inner || !ITEM.test(l) && lines[at - 1].trim() && !/^\s*(#{1,6}\s|>|`{3})/.test(l) : (lines[at + 1] ?? "").trim() && indentOf(lines[at + 1]) >= inner)
        .map(l => l.slice(Math.min(indentOf(l), m[1].length + m[2].length + 1)))];
      while (i < lines.length && !lines[i].trim() && ITEM.test(lines[i + 1] ?? "") && indentOf(lines[i + 1]) >= indent.length) { i++; loose = true; }
      const parts = markdown(body.join("\n"), depth + 1);
      node.append(make("li", "", ...parts.flatMap(p => p.tagName === "P" && !loose && parts.filter(x => x.tagName === "P").length === 1 ? [...p.childNodes] : [p])));
    }
    return node;
  }
}

// ---- Talking to the server.

async function call(method, path, body) {
  // With X-Requested-With, IAP answers 401 when the sign-in has run out, and not with a redirect.
  const headers = { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" };
  const reply = await fetch(path, { method, headers, body: body && JSON.stringify(body) }).catch(() => { throw new Error("Can't reach the server. Check your connection and try again."); });
  if (reply.ok) return reply;
  if (reply.status === 401) throw Object.assign(new Error("Your sign-in has run out. Reload the page to sign in again."), { status: 401 });
  const problem = await reply.json().catch(() => ({}));
  throw Object.assign(new Error(problem.error?.message ?? problem.message ?? `The server answered ${reply.status}.`), { status: reply.status });
}

async function* eventsOf(reply) {
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    let end;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const event = { type: "message" };
      for (const line of buffer.slice(0, end).split("\n")) {
        if (line.startsWith("id: ")) event.id = Number(line.slice(4));
        if (line.startsWith("event: ")) event.type = line.slice(7);
        if (line.startsWith("data: ")) event.data = JSON.parse(line.slice(6));
      }
      buffer = buffer.slice(end + 2);
      if (event.data) yield event;
    }
  }
}

// ---- One question and its answer, built from the run's events. Old and running answers use the same code.

const textOf = message => message.parts.map(p => p.Text?.text ?? "").join("");
const short = n => n < 1000 ? `${n}` : `${(n / 1000).toFixed(n < 10000 ? 1 : 0)}k`;
const pretty = json => { try { return JSON.stringify(JSON.parse(json), null, 2); } catch { return json; } };
const glance = json => { try { return Object.values(JSON.parse(json)).filter(v => typeof v !== "object").join(", "); } catch { return json; } };

function row(kind, name, what) {
  const node = make("details", `${kind} busy`, make("summary", "", make("span", "name", name), make("span", "what", what), make("span", "state")));
  node.settle = (bad, word) => {
    node.classList.remove("busy");
    node.classList.toggle("bad", bad);
    node.querySelector(".state").textContent = word;
  };
  return node;
}

class Answer {
  constructor(agent) {
    this.agent = agent;
    this.node = make("article", "run");
    this.foot = make("div", "foot");
    this.node.append(this.foot);
    this.calls = new Map();
    this.steps = new Map();
    this.used = { model: "", input: 0, output: 0 };
    this.whole = "";
    this.forget();
  }

  // Text without an ID isn't saved yet. After a lost connection it is sent again, so it is dropped.
  forget() { this.block?.remove(); this.block = null; this.text = this.saved = ""; }
  dropUnsaved() { this.text = this.saved; if (this.block) this.show(); }

  put(node) { this.foot.before(node); return node; }

  ask(text) { if (!this.question) this.question = this.put(make("h2", "question", text)); }

  work() {
    const last = this.foot.previousElementSibling;
    return last?.classList.contains("work") ? last : this.put(make("div", "work"));
  }

  show() {
    this.block ??= this.put(make("div", "text"));
    this.painting ??= requestAnimationFrame(() => {
      this.painting = null;
      if (this.block) keepingBottom(() => this.block.replaceChildren(...markdown(this.text)));
    });
  }

  step(name) {
    let step = this.steps.get(name);
    if (!step) {
      const label = name.replace(/\/\d+$/, "").replaceAll(/[-_]/g, " ");
      const node = row("step", label[0].toUpperCase() + label.slice(1), "");
      const inner = make("div", "work");
      node.append(inner);
      this.work().append(node);
      this.steps.set(name, step = { node, inner });
    }
    return step;
  }

  tool(parent, key, { name, args }) {
    this.calls.get(key)?.remove();
    const node = row("tool", name.replace(/^learn_microsoft_docs_/, "docs ").replaceAll("_", " "), glance(args));
    node.append(make("pre", "", pretty(args)));
    parent.append(node);
    this.calls.set(key, node);
  }

  toolDone(key, { content, is_error }) {
    const node = this.calls.get(key);
    if (!node) return;
    node.settle(is_error, is_error ? "failed" : "");
    node.append(make("pre", "", pretty(content)));
  }

  count({ model, input_tokens, output_tokens }) {
    this.used.model = model || this.used.model;
    this.used.input += input_tokens;
    this.used.output += output_tokens;
  }

  take({ type, data, id }) {
    if (type.startsWith("step.")) return this.takeStep(type.slice(5), data);
    switch (type) {
      case "text.delta": this.text += data.text; if (id) this.saved = this.text; this.show(); break;
      case "text.saved": this.saved = this.text; break;
      case "turn.restarted": this.forget(); break;
      case "tool.started": this.tool(this.work(), `:${data.id}`, data); break;
      case "tool.finished": this.toolDone(`:${data.id}`, data); break;
      case "usage": this.count(data); break;
      case "message":
        if (data.role === "user") this.ask(textOf(data));
        if (data.role === "assistant") {
          const text = textOf(data);
          if (text) { this.text = text; this.whole = text; this.block ??= this.put(make("div", "text")); this.block.replaceChildren(...markdown(text)); this.block = null; }
          this.forget();
        }
        break;
      case "run.finished": this.finish(data); break;
    }
  }

  takeStep(type, { step: name, data, result }) {
    const step = this.step(name);
    switch (type) {
      case "started": step.node.classList.add("busy"); break;
      case "failed": step.node.settle(true, "failed"); break;
      case "finished":
        step.node.settle(false, "");
        if (!step.said && result) step.inner.after(make("pre", "", pretty(result)));
        break;
      case "tool.started": this.tool(step.inner, `${name}:${data.id}`, data); break;
      case "tool.finished": this.toolDone(`${name}:${data.id}`, data); break;
      case "usage": this.count(data); break;
      case "message": {
        const text = textOf(data);
        if (data.role === "user" && !step.asked) { step.asked = text; step.node.querySelector(".what").textContent = text; }
        if (data.role === "assistant" && text && !/^\s*[{[]/.test(text)) { step.said = true; step.inner.after(make("div", "said text", ...markdown(text))); }
      }
    }
  }

  working(yes) { this.node.classList.toggle("working", yes); }

  finish({ status, error }) {
    this.working(false);
    this.node.classList.toggle("failed", status === "failed");
    for (const node of this.node.querySelectorAll(".busy")) node.settle(false, "stopped");
    if (status === "completed") {
      if (this.whole) this.foot.append(copier(() => this.whole));
    } else {
      this.problem = this.put(make("p", "problem", status === "cancelled" ? "Stopped." : error || "Something went wrong."));
    }
    this.foot.append(make("span", "", this.agent));
    if (this.used.output) this.foot.append(make("span", "", `${short(this.used.input)} tokens read, ${short(this.used.output)} written`));
  }

  offerRetry(act) {
    this.foot.prepend(button("Continue", () => {
      this.problem?.remove();
      this.foot.replaceChildren();
      this.node.classList.remove("failed");
      act();
    }));
  }
}

// ---- The page.

let session = location.hash.slice(1), run = null, conversations = [];

const nearBottom = () => $("scroll").scrollHeight - $("scroll").scrollTop - $("scroll").clientHeight < 120;
function keepingBottom(change) {
  const follow = nearBottom();
  change();
  if (follow) $("scroll").scrollTop = $("scroll").scrollHeight;
}
const toBottom = () => { $("scroll").scrollTop = $("scroll").scrollHeight; };

function complain(problem) { keepingBottom(() => $("log").append(make("p", "problem", problem.message))); }

async function follow(answer, reply, last = 0) {
  let failures = 0;
  answer.working(true);
  for (;;) {
    try {
      reply ??= await call("GET", `/v1/runs/${run}/events?after=${last}`);
      for await (const event of eventsOf(reply)) {
        if (event.id) last = event.id;
        failures = 0;
        keepingBottom(() => answer.take(event));
        if (event.type === "run.finished") {
          if (event.data.status !== "completed") answer.offerRetry(() => again(answer, last));
          return;
        }
      }
    } catch (problem) {
      if (problem.status === 401 || problem.status === 404 || ++failures > 20) { answer.finish({ status: "failed", error: problem.status ? problem.message : "The connection was lost. The answer is still being written, so reload the page to see it." }); return; }
    }
    reply = null;
    answer.dropUnsaved();
    await pause(500 + 250 * failures);
  }
}

const stopReady = () => { $("stop").disabled = false; $("stop").textContent = "Stop"; };

async function answering(work) {
  $("send").hidden = true;
  $("stop").hidden = false;
  stopReady();
  try { await work(); } catch (problem) { complain(problem); }
  run = null;
  $("send").hidden = false;
  $("stop").hidden = true;
  showList();
}

function again(answer, last) {
  if (run) return;
  run = answer.id;
  answering(async () => follow(answer, await call("POST", `/v1/runs/${answer.id}/resume`, {}), last));
}

function ask(input) {
  if (!input || run) return;
  run = "starting";
  for (const old of $("log").querySelectorAll(".empty, #log > .problem")) old.remove();
  const agent = $("agent").value, answer = new Answer(agent);
  answer.ask(input);
  answer.working(true);
  $("log").append(answer.node);
  toBottom();
  $("input").value = "";
  answering(async () => {
    try {
      if (!session) {
        session = (await (await call("POST", "/v1/sessions")).json()).id;
        history.pushState(null, "", `#${session}`);
      }
      const reply = await call("POST", `/v1/sessions/${session}/runs`, { agent, input });
      run = answer.id = reply.headers.get("x-run-id");
      showList();
      await follow(answer, reply);
    } catch (problem) {
      answer.node.remove();
      $("input").value ||= input;
      throw problem;
    }
  });
}

function whenOf(ms) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(ms).setHours(0, 0, 0, 0)) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "This week" : days < 31 ? "This month" : "Earlier";
}

function talk({ id, title }) {
  const open = make("a", "", title);
  open.href = `#${id}`;
  open.title = title;
  const remove = button("Delete", async node => {
    if (!node.classList.contains("sure")) {
      node.classList.add("sure");
      node.textContent = "Sure?";
      setTimeout(() => { node.classList.remove("sure"); node.textContent = "Delete"; }, 3000);
      return;
    }
    try { await call("DELETE", `/v1/sessions/${id}`); } catch (problem) { if (problem.status !== 404) return complain(problem); }
    if (id === session) location.hash = ""; else showList();
  });
  remove.className = "";
  remove.setAttribute("aria-label", `Delete ${title}`);
  return make("li", `talk${id === session ? " open" : ""}`, open, remove);
}

async function showList() {
  try { conversations = (await (await call("GET", "/v1/sessions")).json()).sessions; } catch { return; }
  let when = "";
  $("list").replaceChildren(...conversations.flatMap(c => {
    const group = whenOf(c.updated_ms), heading = group === when ? [] : [make("li", "when", group)];
    when = group;
    return [...heading, talk(c)];
  }));
  document.title = conversations.find(c => c.id === session)?.title ?? "Agents";
}

const EXAMPLES = ["How many working days are left this year?", "How do I let a service principal call Azure OpenAI?", "Compare Azure Container Apps and Azure Functions for a small API, as a table"];

function showEmpty() {
  $("log").replaceChildren(make("div", "empty", make("h2", "", "What do you want to know?"), ...EXAMPLES.map(text => {
    const node = make("button", "", text);
    node.type = "button";
    node.addEventListener("click", () => ask(text));
    return node;
  })));
}

function answersOf(runs) {
  return runs.map(r => {
    const answer = Object.assign(new Answer(r.agent), { id: r.id });
    for (const event of r.events) answer.take(event);
    return answer;
  });
}

/** The server sends long conversations a part at a time, the latest first. */
function offerEarlier(conversation, before) {
  const button = make("button", "earlier", "Show earlier questions");
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const { runs, earlier } = await (await call("GET", `/v1/sessions/${conversation}/runs?before=${before}`)).json();
      if (conversation !== session) return;
      const view = $("scroll"), below = view.scrollHeight - view.scrollTop;
      button.replaceWith(...answersOf(runs).map(a => a.node));
      if (earlier) offerEarlier(conversation, runs[0].id);
      view.scrollTop = view.scrollHeight - below;
    } catch (problem) { button.disabled = false; complain(problem); }
  });
  $("log").prepend(button);
}

async function open() {
  document.body.classList.remove("side-open");
  $("menu").setAttribute("aria-expanded", "false");
  if (!session) { showEmpty(); showList(); $("input").focus(); return; }
  const wanted = session;
  try {
    const { runs: past, earlier } = await (await call("GET", `/v1/sessions/${wanted}/runs`)).json();
    if (wanted !== session) return;
    const answers = answersOf(past);
    $("log").replaceChildren(...answers.map(a => a.node));
    if (earlier) offerEarlier(wanted, past[0].id);
    requestAnimationFrame(toBottom);
    if (!past.length) return showEmpty();
    const latest = past.at(-1), answer = answers.at(-1);
    if ([...$("agent").options].some(o => o.value === latest.agent)) choose(latest.agent);
    if (["queued", "running"].includes(latest.status)) { run = latest.id; answering(() => follow(answer, null)); }
    else if (latest.status !== "completed") answer.offerRetry(() => again(answer, latest.events.at(-1).id));
  } catch (problem) { $("log").replaceChildren(); complain(problem); }
  showList();
}

function choose(name) {
  $("agent").value = name;
  $("about").textContent = $("agent").selectedOptions[0]?.dataset.about ?? "";
}

$("ask").addEventListener("submit", event => { event.preventDefault(); ask($("input").value.trim()); });
$("input").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("ask").requestSubmit(); }
});
$("agent").addEventListener("change", () => { choose($("agent").value); localStorage.setItem("agent", $("agent").value); });
$("stop").addEventListener("click", () => {
  if (!run || run === "starting") return;
  $("stop").disabled = true;
  $("stop").textContent = "Stopping…";
  call("DELETE", `/v1/runs/${run}`).catch(problem => { stopReady(); complain(problem); });
});
$("new").addEventListener("click", () => { if (location.hash) location.hash = ""; else open(); });
$("menu").addEventListener("click", () => $("menu").setAttribute("aria-expanded", String(document.body.classList.toggle("side-open"))));
$("shade").addEventListener("click", () => $("menu").click());
addEventListener("keydown", event => { if (event.key === "Escape" && document.body.classList.contains("side-open")) $("menu").click(); });
// The running answer stays with the server, so leaving a conversation loses nothing.
addEventListener("hashchange", () => { if (run) location.reload(); else { session = location.hash.slice(1); open(); } });

(async () => {
  try {
    const me = await (await call("GET", "/v1/me")).json();
    $("who").textContent = me.email;
    for (const { name, about } of me.agents) $("agent").add(Object.assign(new Option(name), { title: about }));
    [...$("agent").options].forEach((o, i) => { o.dataset.about = me.agents[i].about; });
    const last = localStorage.getItem("agent");
    choose(me.agents.some(a => a.name === last) ? last : me.agents[0]?.name);
    await open();
  } catch (problem) { complain(problem); }
})();
