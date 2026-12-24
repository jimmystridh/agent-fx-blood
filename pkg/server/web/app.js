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
  node.addEventListener("click", click => act(node, click));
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
const INLINE = /\uE000(\d+)\uE001|(`+)([\s\S]{0,3000}?[^`])\2(?!`)|\*\*(?=\S)([\s\S]{0,3000}?\S)\*\*(?!\*)|~~(?=\S)([\s\S]{0,3000}?\S)~~|\*(?=[^\s*])([^*]{0,3000}[^\s*])\*|(?<![\w])_(?=[^\s_])([^_]{0,3000}[^\s_])_(?![\w])|\[([^\]]{0,1000})\]\(<?((?:[^\s()<>]|\([^\s()<>]*\))+)>?(?:\s+"[^"]*")?\)|<?(https?:\/\/[^\s<>\uE000]+)>?|\\([\\`*_{}[\]()#+\-.!|>~])/;

// Places that a web page backs up are marked with its number between two characters that mean nothing in text.
const unmarked = text => text.replace(/\uE000\d+\uE001/g, "");

/** Puts the numbers of `sources` into `text`. Their places are counted in UTF-8 bytes. */
function withMarks(text, sources) {
  text = text.replace(/[\uE000\uE001]/g, "");
  if (!sources?.marks.length) return text;
  const bytes = new TextEncoder().encode(text), decoder = new TextDecoder();
  let out = "", from = 0;
  for (const { end, link } of [...sources.marks].sort((a, b) => a.end - b.end || a.link - b.link)) {
    if (end > bytes.length) break;
    out += decoder.decode(bytes.slice(from, end)) + `\uE000${link + 1}\uE001`;
    from = end;
  }
  return out + decoder.decode(bytes.slice(from));
}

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
    if (m[1]) out.push(make("sup", "mark", m[1]));
    else if (m[2]) out.push(make("code", "", unmarked(m[3]).trim() || m[3]));
    else if (m[4]) out.push(make("strong", "", ...inline(m[4], depth + 1)));
    else if (m[5]) out.push(make("s", "", ...inline(m[5], depth + 1)));
    else if (m[6] ?? m[7]) out.push(make("em", "", ...inline(m[6] ?? m[7], depth + 1)));
    else if (m[9]) out.push(link(unmarked(m[9]), ...inline(m[8], depth + 1)) ?? m[0]);
    else if (m[10]) {
      let address = m[10].replace(/[.,;:!?'"*_]+$/, "");
      while (address.endsWith(")") && address.split(")").length > address.split("(").length) address = address.slice(0, -1);
      if (!m[0].startsWith("<")) rest = m[10].slice(address.length) + rest;
      out.push(link(address, address) ?? address);
    } else out.push(m[11]);
    text = rest;
  }
  return out;
}

const cells = row => row.trim().replace(/^\||(?<!\\)\|$/g, "").split(/(?<!\\)\|/).map(c => c.trim().replaceAll("\\|", "|"));
const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const ENDS_PARAGRAPH = /^\s*(>|#{1,6}\s|`{3}|~{3}|[-*+]\s+\S|1[.)]\s|([-*_])(\s*\2){2,}\s*$)/;
const indentOf = line => line.length - line.trimStart().length;

function codeBlock(marked) {
  const text = unmarked(marked);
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

// ---- Files.

const MOST_FILES = 5, MOST_BYTES = 10_000_000, WIDEST = 2048;

const base64 = blob => new Promise((done, failed) => {
  const reader = new FileReader();
  reader.onload = () => done(reader.result.slice(reader.result.indexOf(",") + 1));
  reader.onerror = () => failed(new Error("The file can't be read."));
  reader.readAsDataURL(blob);
});

/** Models see no more in larger pictures, so those are made smaller before they are sent. */
async function smaller(file) {
  if (!/^image\/(png|jpeg|webp)$/.test(file.type)) return file;
  const picture = await createImageBitmap(file).catch(() => null);
  const scale = picture && Math.min(1, WIDEST / Math.max(picture.width, picture.height));
  if (!picture || scale === 1 && file.size < 1_500_000) return file;
  const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(picture.width * scale), height: Math.round(picture.height * scale) });
  canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
  const kind = file.type === "image/png" ? "image/webp" : file.type;
  const blob = await new Promise(done => canvas.toBlob(done, kind, 0.88));
  return blob && blob.size < file.size ? new File([blob], file.name, { type: blob.type }) : file;
}

const sendable = async file => ({ name: file.name || "file", media_type: file.type || "text/plain", data: await base64(file) });

function shownFile({ name, media_type, address }) {
  if (media_type.startsWith("audio/")) return make("div", "file", name, Object.assign(make("audio"), { src: address, controls: true, preload: "metadata" }));
  const node = make("a", "file", media_type.startsWith("image/") ? Object.assign(make("img"), { src: address, alt: name }) : name);
  node.href = address;
  node.target = "_blank";
  node.rel = "noopener";
  node.title = name;
  return node;
}

function shownQuestion(text, files) {
  const node = make("div", "asked");
  if (files.length) node.append(make("div", "files", ...files.map(shownFile)));
  if (text) node.append(make("h2", "question", text));
  return node;
}

// ---- One question and its answer, built from the run's events. Old and running answers use the same code.

const partsOf = (message, kind) => message.parts.flatMap(p => p[kind] ? [p[kind]] : []);
const saidIn = message => message.parts.map(p => p.Text?.text ?? "").join("");
const noteOf = (message, kind) => message.parts.find(p => p.Opaque?.provider === kind)?.Opaque.json;
/** What the model said, with the content that it referred to without having read it. */
const textOf = message => { const whole = noteOf(message, "revealed"); return whole ? JSON.parse(whole) : saidIn(message); };
const short = n => n < 1000 ? `${n}` : `${(n / 1000).toFixed(n < 10000 ? 1 : 0)}k`;
/** Numbers that JavaScript would change are turned into texts, so that nobody sees another one than is used. */
const exact = json => json.replace(/("(?:[^"\\]|\\.)*")|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?/g, (found, text) => text || String(Number(found)) === found ? found : `"${found}"`);
const pretty = json => { try { return JSON.stringify(JSON.parse(exact(json)), null, 2); } catch { return json; } };
const namesIn = value => value && typeof value === "object" ? Object.values(value).reduce((n, v) => n + namesIn(v), Array.isArray(value) ? 0 : Object.keys(value).length) : 0;
const namesWritten = json => [...json.matchAll(/"(?:[^"\\]|\\.)*"(\s*:)?/g)].filter(found => found[1]).length;
/** Marks that turn the direction of what follows could make a value look like another one. */
const unturned = text => text.replace(/[\u202a-\u202e\u2066-\u2069]/g, mark => `[U+${mark.codePointAt(0).toString(16).toUpperCase()}]`);
/** What a tool is given, as names and values to read. */
function argumentsOf(json) {
  let given;
  try { given = JSON.parse(exact(json)); } catch { return json ? [["", unturned(json)]] : []; }
  // With the same name twice, it's up to the tool which value counts, so both have to be seen.
  if (typeof given !== "object" || given === null || Array.isArray(given) || namesIn(given) !== namesWritten(json)) return [["", unturned(json)]];
  return Object.entries(given).map(([key, value]) => [unturned(key.replaceAll("_", " ")), unturned(typeof value === "string" ? value : JSON.stringify(value, null, 2))]);
}
const LONG = 700;
const sizeOf = text => text.length > LONG ? [make("span", "size", `${text.length.toLocaleString("en")} characters`)] : [];
const VERDICTS = { approved: "approved", declined: "declined", unanswered: "not approved", nobody_to_ask: "not approved" };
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

/** The program in the arguments of a call. */
const codeIn = args => { try { const { code } = JSON.parse(args); return typeof code === "string" ? code : ""; } catch { return ""; } };

/** What the model was thinking last: its summaries put a title in bold above each part. */
const lastThought = text => ([...text.matchAll(/^\s*(?:\*\*|#+ )(.+?)(?:\*\*)?\s*$/gm)].at(-1)?.[1] ?? text.trim().split("\n").at(-1)).slice(0, 160);

function thoughtRow(text) {
  const node = row("note", "Thought", lastThought(text));
  node.append(make("div", "said text", ...markdown(withMarks(text))));
  node.settle(false, "");
  return node;
}

/** What a program is for: the first comment in it, or else its first line. */
const purposeOf = code => /^\s*# *(.+)$/m.exec(code)?.[1] ?? code.trim().split("\n")[0];

function codeRow({ code, output, failed }) {
  const lines = output.trim().split("\n");
  const node = row("tool", "ran code", failed ? lines.at(-1) : lines[0] || purposeOf(code));
  node.append(make("pre", "", code.trim()));
  if (output.trim()) node.append(make("pre", "", output.trim()));
  node.settle(failed, failed ? "failed" : "");
  return node;
}

/** A tool that the provider of the model used by itself. */
function usedRow({ name, args, output, failed }) {
  const node = row("tool", unturned(name).replaceAll("_", " "), glance(args));
  for (const text of [args, output]) if (text.trim()) node.append(make("pre", "", unturned(text.trim())));
  node.settle(failed, failed ? "failed" : "");
  return node;
}

const behindOf = message => message.parts.flatMap(p => p.Thought ? [thoughtRow(p.Thought.text)] : p.Code ? [codeRow(p.Code)] : p.Used ? [usedRow(p.Used)] : []);
const drawnIn = message => make("div", "drawn", ...partsOf(message, "File").map(f => shownFile({ ...f, address: `/v1/files/${f.id}` })));

/** Steps that the library itself adds to an agent's work. */
const STEPS = { summary: "Summary", aside: "Reading hidden content", check: "Checking the work" };

/** The controls for a form, given as JSON Schema, and a function that reads what they say. */
function formFields(schema) {
  const required = schema.required ?? [], only = Object.keys(schema.properties ?? {}).length === 1, readers = [], nodes = [];
  for (const [key, whole] of Object.entries(schema.properties ?? {})) {
    const inner = whole.anyOf?.find(s => s.type !== "null") ?? whole, needed = required.includes(key) && !whole.anyOf;
    const label = unturned(only && key === "answer" ? "" : key.replaceAll("_", " ").replace(/^./, c => c.toUpperCase()));
    const { control, read } = formControl(inner, label || "Your answer", `f${Math.random().toString(36).slice(2)}`);
    nodes.push(make("div", "field", ...(label ? [make("span", "name", needed ? label : `${label} (optional)`)] : []), ...(whole.description ? [make("span", "about", unturned(whole.description))] : []), control));
    readers.push(() => {
      const value = read();
      if (value === undefined) {
        if (needed) throw new Error(label ? `Fill in ${label.toLowerCase()} first.` : "Write or choose an answer first.");
        return whole.anyOf ? [[key, null]] : [];
      }
      return [[key, value]];
    });
  }
  return { nodes, read: () => Object.fromEntries(readers.flatMap(read => read())) };
}

function formControl(schema, label, group) {
  const named = (control, read) => { control.setAttribute("aria-label", label); return { control, read }; };
  const choices = (type, values, titles) => {
    const inputs = values.map((value, i) => Object.assign(make("input"), { type, name: group, value: i }));
    const control = make("div", "options", ...inputs.map((input, i) => make("label", "", input, make("span", "", unturned(titles[i])))));
    control.setAttribute("role", type === "radio" ? "radiogroup" : "group");
    return named(control, () => {
      const picked = values.filter((_, i) => inputs[i].checked);
      return type === "radio" ? picked[0] : picked.length ? picked : undefined;
    });
  };
  if (schema.enum) return choices("radio", schema.enum, schema.enum.map(String));
  if (schema.type === "boolean") return choices("radio", [true, false], ["Yes", "No"]);
  if (schema.type === "array" && schema.items?.enum) return choices("checkbox", schema.items.enum, schema.items.enum.map(String));
  if (schema.type === "number" || schema.type === "integer") {
    const input = Object.assign(make("input"), { type: "number", step: schema.type === "integer" ? 1 : "any" });
    return named(input, () => {
      if (input.validity.badInput || input.validity.stepMismatch) throw new Error(`${label} has to be a ${schema.type === "integer" ? "whole " : ""}number.`);
      return input.value === "" ? undefined : Number(input.value);
    });
  }
  const area = Object.assign(make("textarea"), { rows: schema.type === "string" ? 2 : 4, maxLength: 20000 });
  if (schema.type === "string") return named(area, () => area.value.trim() || undefined);
  if (schema.type === "array" && schema.items?.type === "string") {
    area.placeholder = "One on each line";
    return named(area, () => { const lines = area.value.split("\n").map(l => l.trim()).filter(Boolean); return lines.length ? lines : undefined; });
  }
  area.placeholder = "As JSON";
  return named(area, () => { if (!area.value.trim()) return undefined; try { return JSON.parse(area.value); } catch { throw new Error(`${label} isn't valid JSON.`); } });
}

class Answer {
  constructor(agent) {
    this.agent = agent;
    this.node = make("article", "run");
    this.foot = make("div", "foot");
    // What the user has said but the agent hasn't seen yet.
    this.waiting = make("div", "waiting");
    this.node.append(this.waiting, this.foot);
    this.todos = new Map();
    this.listing = new Map();
    this.calls = new Map();
    this.steps = new Map();
    this.asks = new Map();
    this.questions = new Map();
    this.verdicts = new Map();
    this.isWaiting = false;
    this.used = { model: "", input: 0, output: 0 };
    this.whole = "";
    this.forget();
  }

  // Text without an ID isn't saved yet. After a lost connection it is sent again, so it is dropped.
  forget() { this.block?.remove(); this.block = null; this.text = this.saved = ""; this.stopThinking(); }
  dropUnsaved() { this.stopThinking(); this.text = this.saved; if (this.block) this.show(); }

  put(node) { this.waiting.before(node); return node; }

  say(text, files) {
    const node = shownQuestion(text, files.map(f => ({ name: f.name, media_type: f.type, address: URL.createObjectURL(f) })));
    node.unsent = { text, files };
    this.waiting.append(node);
    return node;
  }

  /** Messages with large files can arrive after ones that were sent later. */
  heard(message) {
    if (noteOf(message, "application")) {
      const node = row("note", "Told to go on", ""), text = textOf(message);
      node.append(make("p", "said", text.replace(/^\[Note from the application: ([^]*)\]$/, "$1")));
      node.settle(false, "");
      return this.work().append(node);
    }
    const files = partsOf(message, "File"), text = textOf(message), names = list => list.map(f => f.name).join("\n");
    const waiting = [...this.waiting.children];
    (waiting.find(({ unsent }) => unsent.text === text && names(unsent.files) === names(files)) ?? waiting[0])?.remove();
    this.put(shownQuestion(text, files.map(f => ({ ...f, address: `/v1/files/${f.id}` }))));
  }

  /** What was never seen, for the user to send again. */
  takeUnheard() {
    const unheard = [...this.waiting.children].map(node => node.unsent);
    this.waiting.replaceChildren();
    return unheard;
  }

  cite(sources, block) {
    const quote = make("blockquote", "quoted"), openers = new Map();
    const place = ({ title, file, page }) => (title || file || "document") + (page ? `, page ${page}` : "");
    const opener = (n, source, ...children) => {
      const node = make("button", "", ...children);
      node.type = "button";
      node.title = place(source);
      node.setAttribute("aria-expanded", "false");
      openers.set(node, n);
      node.onclick = () => {
        const shown = quote.isConnected && quote.dataset.of === String(n);
        for (const [other, m] of openers) other.setAttribute("aria-expanded", String(!shown && m === n));
        if (shown) return quote.remove();
        quote.dataset.of = n;
        quote.replaceChildren(source.quote);
        line.after(quote);
        if (node.closest("sup")) quote.scrollIntoView({ block: "nearest" });
      };
      return node;
    };
    const named = (source, i) => link(source.url, source.title || source.url) ?? (source.quote ? opener(i, source, place(source)) : place(source));
    const line = make("p", "sources", "Sources: ", ...sources.links.flatMap((source, i) => [i ? " · " : "", `${i + 1} `, named(source, i)]));
    for (const mark of block.querySelectorAll("sup.mark")) {
      const i = mark.textContent - 1, source = sources.links[i];
      const to = source && (link(source.url, mark.textContent) ?? (source.quote ? opener(i, source, mark.textContent) : null));
      if (to) { to.title = place(source); mark.replaceChildren(to); } else if (!source?.file && !source?.page) mark.remove();
    }
    if (sources.links.length) this.put(line);
    if (sources.suggestions) this.suggestions = (this.suggestions ?? 0) + 1;
  }

  /** Where tools and steps go: below what was said before, but above what is being written now. */
  work() {
    const next = this.block ?? this.waiting, last = next.previousElementSibling;
    if (last?.classList.contains("work")) return last;
    const node = make("div", "work");
    next.before(node);
    return node;
  }

  think(text) {
    this.thinking ??= { text: "", node: this.work().appendChild(row("note", "Thinking", "")), said: make("div", "said text") };
    const { node, said } = this.thinking;
    this.thinking.text += text;
    node.querySelector(".what").textContent = lastThought(this.thinking.text);
    said.replaceChildren(...markdown(withMarks(this.thinking.text)));
    node.append(said);
  }

  stopThinking() {
    const node = this.thinking?.node, was = { open: Boolean(node?.open) };
    if (node && !node.nextSibling && !node.previousSibling) node.parentNode.remove(); else node?.remove();
    this.thinking = null;
    return was;
  }

  show() {
    this.block ??= this.put(make("div", "text"));
    this.painting ??= requestAnimationFrame(() => {
      this.painting = null;
      if (this.block) keepingBottom(() => this.block.replaceChildren(...markdown(withMarks(this.text))));
    });
  }

  /** The call of a program that the agent wrote, if this step holds what the program calls. */
  programOf(name) {
    const [, parent = "", id] = /^(?:(.*)\/)?program\/([^/]+)$/.exec(name) ?? [];
    return id && this.calls.get(`${parent}:${id}`);
  }

  step(name) {
    let step = this.steps.get(name);
    const program = this.programOf(name);
    if (program) {
      if (!step) this.steps.set(name, step = { inner: make("div", "work") });
      if (step.node !== program) program.append(step.inner), step.node = program, step.isProgram = true;
      return step;
    }
    if (!step) {
      const label = STEPS[name.split("/").at(-1)] ?? name.replace(/\/\d+$/, "").replaceAll(/[-_]/g, " ");
      const node = row("step", label[0].toUpperCase() + label.slice(1), "");
      const inner = make("div", "work");
      node.append(inner, sureButton("Start over from here", name, () => startOver(this.id, name)));
      node.lastChild.classList.add("small", "restart");
      this.work().append(node);
      this.steps.set(name, step = { node, inner });
    }
    return step;
  }

  /** An agent's list of what is left to do, in one place for the whole answer. */
  todo(key, parent, content) {
    let todos;
    try { todos = JSON.parse(content); } catch { return; }
    const done = todos.filter(t => t.is_done).length;
    const step = key.slice(0, key.lastIndexOf(":"));
    let list = this.todos.get(step);
    if (!list) this.todos.set(step, list = row("todos", "To do", "")), list.open = true, parent.append(list);
    list.querySelector("ul")?.remove();
    list.append(make("ul", "", ...todos.map(t => make("li", t.is_done ? "done" : "", make("span", "", t.title), ...(t.how ? [make("small", "", t.how)] : [])))));
    list.querySelector("li.done") && list.querySelectorAll("li").forEach(li => li.setAttribute("aria-label", `${li.classList.contains("done") ? "Done" : "Not done"}: ${li.textContent}`));
    list.settle(false, `${done} of ${todos.length}`);
  }

  tool(parent, key, { name, args }) {
    this.calls.get(key)?.remove();
    if (name === "update_todos") { this.listing.set(key, parent); return; }
    const code = name === "run_program" && codeIn(args);
    const node = code ? row("tool", "program", purposeOf(code)) : row("tool", name.replace(/^learn_microsoft_docs_/, "docs ").replaceAll("_", " "), glance(args));
    node.append(make("pre", "", code ? unturned(code.trim()) : pretty(args)));
    parent.append(node);
    this.calls.set(key, node);
  }

  toolDone(key, { content, is_error }) {
    const node = this.calls.get(key), verdict = this.verdicts.get(key);
    if (this.listing.has(key) && !is_error) this.todo(key, this.listing.get(key), content);
    if (!node) return;
    node.settle(is_error, verdict && verdict !== "approved" ? VERDICTS[verdict] : is_error ? "failed" : verdict ? VERDICTS[verdict] : "");
    node.append(make("pre", "", pretty(content)));
  }

  /** Asks the user something that takes more than a yes or no. */
  question(number, step, asked) {
    const { what, form } = asked, fields = formFields(JSON.parse(form));
    const node = make("section", "approval", make("h3", "", unturned(what)), ...fields.nodes), choices = make("div", "choices");
    node.firstChild.tabIndex = -1;
    const answer = async (click, approved) => {
      if (click.detail > 1) return;
      let filled = null;
      if (approved) {
        try { filled = fields.read(); } catch (problem) { return complain(problem); }
      }
      const controls = node.querySelectorAll("button, input, textarea, select");
      for (const c of controls) c.disabled = true;
      try {
        await call("POST", `/v1/runs/${this.id}/decisions`, { decisions: [{ approval: number, approved, answer: filled }] });
      } catch (problem) {
        if (problem.status !== 409) { for (const c of controls) c.disabled = false; return complain(problem); }
      }
      this.settleAsk(number);
      if (click.detail === 0) (this.asks.values().next().value?.node.firstChild ?? $("input")).focus();
      showButtons();
      this.nudge();
    };
    const send = button("Answer", (_, click) => answer(click, true));
    send.classList.add("yes");
    choices.append(send, button("Skip", (_, click) => answer(click, false)));
    node.append(choices);
    node.setAttribute("aria-label", "Question from the agent");
    this.put(node);
    this.asks.set(number, { node, step, asked });
    this.questions.set(number, what);
  }

  /** Asks the user whether the agent may do something. `number` is what the server knows the question by. */
  approval(number, step, asked) {
    const { name, args, what, form } = asked;
    if (form) {
      if (!name) this.settleAsks(other => other === step);
      return this.question(number, step, asked);
    }
    // A step that asks about another text than before doesn't wait for the old one any more.
    if (!name) this.settleAsks(other => other === step);
    const node = make("section", "approval", make("h3", "", name ? "May I use " : "May I go on?", ...(name ? [make("code", "", name), "?"] : [])));
    node.firstChild.tabIndex = -1;
    if (what) node.append(make("p", "", unturned(what)));
    const given = argumentsOf(args);
    if (given.length) node.append(make("dl", "", ...given.flatMap(([key, value]) => [make("dt", "", key, ...sizeOf(value)), make("dd", "", value)])));
    const note = Object.assign(make("input"), { placeholder: name ? "If not, say why or what instead" : "Add a note (optional)", maxLength: 1000 });
    note.setAttribute("aria-label", "Note for the agent");
    const answer = async (click, approved, always = false) => {
      // The second click of a double click may hit a card that has just moved there.
      if (click.detail > 1) return;
      let taken = true;
      const choices = node.querySelectorAll("button, input");
      for (const c of choices) c.disabled = true;
      try {
        await call("POST", `/v1/runs/${this.id}/decisions`, { decisions: [{ approval: number, approved, note: note.value.trim(), always }] });
      } catch (problem) {
        // Someone else was faster, or it was stopped: what comes next says how it ended.
        if (problem.status !== 409) { for (const c of choices) c.disabled = false; return complain(problem); }
        taken = false;
      }
      this.settleAsk(number);
      if (always && taken) for (const [other, ask] of this.asks) if (ask.asked.name === name && !ask.asked.what) this.settleAsk(other);
      const byKeyboard = click.detail === 0;
      if (byKeyboard) (this.asks.values().next().value?.node.firstChild ?? $("input")).focus();
      showButtons();
      this.nudge();
    };
    const yes = button("Approve", (_, click) => answer(click, true));
    yes.classList.add("yes");
    node.append(make("div", "choices", yes, ...(name && !what ? [button("Approve in this whole conversation", (_, click) => answer(click, true, true))] : []), button("Decline", (_, click) => answer(click, false)), note));
    node.setAttribute("aria-label", `Approval of ${name || "the next step"}`);
    this.put(node);
    this.asks.set(number, { node, step, asked });
    this.questions.set(number, what);
  }

  settleAsk(number) { this.asks.get(number)?.node.remove(); this.asks.delete(number); }

  settleAsks(isOver) { for (const [number, { step }] of this.asks) if (isOver(step, number)) this.settleAsk(number); }

  approvalGiven(step, { about, id, name, verdict, note, answer }) {
    this.settleAsk(about);
    this.verdicts.set(`${step}:${id}`, verdict);
    if (name) return;
    const what = this.questions.get(about), node = row("note", answer ? "Answered" : verdict === "approved" ? "Approved" : "Not approved", note || what);
    node.append(make("p", "said", what));
    if (answer) node.append(make("pre", "", pretty(answer)));
    node.settle(false, "");
    this.step(step).inner.append(node);
    this.step(step).isDecision = true;
  }

  /** The server put the answer aside until the user has decided. */
  waits({ approvals }) {
    this.isWaiting = true;
    this.settleAsks((step, number) => !approvals.some(a => a.approval === number));
    this.working(false);
  }

  nudge() { this.isNudged = true; this.wake?.(); }
  async nudged() {
    if (!this.isNudged) await new Promise(done => { this.wake = done; });
    this.isNudged = false;
  }

  count({ model, input_tokens, output_tokens }) {
    this.used.model = model || this.used.model;
    this.used.input += input_tokens;
    this.used.output += output_tokens;
  }

  take({ type, data, id }) {
    this.isWaiting = false;
    if (type.startsWith("step.")) return this.takeStep(type.slice(5), data, id);
    switch (type) {
      case "thought.delta": this.think(data.text); break;
      case "text.delta": this.text += data.text; if (id) this.saved = this.text; this.show(); break;
      case "text.saved": this.saved = this.text; break;
      case "turn.restarted": this.forget(); break;
      case "tool.started": this.tool(this.work(), `:${data.id}`, data); break;
      case "tool.finished": this.toolDone(`:${data.id}`, data); break;
      case "tool.left": this.tool(this.work(), `:${data.id}`, data); this.calls.get(`:${data.id}`).settle(false, "left to the program that asked"); break;
      case "usage": this.count(data); break;
      case "approval.asked": this.approval(id, "", data); break;
      case "approval.given": this.approvalGiven("", data); break;
      case "run.waiting": this.waits(data); break;
      case "run.stopped": this.settleAsks(() => true); break;
      case "message":
        this.settleAsks(step => !step);
        if (data.role === "user") this.heard(data);
        if (data.role === "assistant") {
          const text = textOf(data), [sources] = partsOf(data, "Sources"), { open } = this.stopThinking(), behind = behindOf(data);
          if (behind.length) { if (open) behind[0].open = true; this.work().append(...behind); }
          if (text) {
            this.whole = text;
            const block = this.block ?? this.put(make("div", "text"));
            block.replaceChildren(...markdown(withMarks(text, noteOf(data, "revealed") ? undefined : sources)));
            this.block = null;
            if (sources) this.cite(sources, block);
          }
          if (partsOf(data, "File").length) this.put(drawnIn(data));
          this.forget();
        }
        break;
      case "history.shortened": {
        const node = row("note", "Earlier messages were summed up", "");
        node.settle(false, "");
        node.append(make("div", "said text", ...markdown(withMarks(data.summary))));
        this.work().append(node);
        break;
      }
      case "run.finished": this.finish(data); break;
    }
  }

  takeStep(type, { step: name, data, result }, id) {
    const step = this.step(name);
    // The end of its call says how a program ended.
    if (step.isProgram && ["started", "failed", "finished"].includes(type)) return;
    switch (type) {
      case "started": step.node.classList.add("busy"); break;
      case "failed": step.node.settle(true, "failed"); break;
      case "finished":
        step.node.settle(false, "");
        if (!step.said && !step.isDecision && result && result !== '""') step.inner.after(make("pre", "", pretty(result)));
        break;
      case "tool.started": this.tool(step.inner, `${name}:${data.id}`, data); break;
      case "tool.finished": this.toolDone(`${name}:${data.id}`, data); break;
      case "usage": this.count(data); break;
      case "approval.asked": this.approval(id, name, data); break;
      case "approval.given": this.approvalGiven(name, data); break;
      case "message": {
        this.settleAsks(step => step === name);
        const text = textOf(data);
        if (data.role === "user" && !step.asked) { step.asked = text; step.node.querySelector(".what").textContent = text; }
        if (data.role === "assistant") step.inner.append(...behindOf(data));
        if (data.role === "assistant" && partsOf(data, "File").length) step.inner.after(drawnIn(data));
        if (data.role === "assistant" && text && !/^\s*[{[]/.test(text)) { step.said = true; step.inner.after(make("div", "said text", ...markdown(withMarks(text)))); }
      }
    }
  }

  working(yes) { this.node.classList.toggle("working", yes); }

  finish({ status, error }) {
    this.working(false);
    this.settleAsks(() => true);
    this.node.classList.toggle("failed", status === "failed");
    for (const node of this.node.querySelectorAll(".busy")) node.settle(false, "stopped");
    if (status === "completed") {
      if (this.whole) this.foot.append(copier(() => this.whole));
    } else {
      this.problem = this.put(make("p", "problem", status === "cancelled" ? "Stopped." : error || "Something went wrong."));
    }
    if (this.suggestions) {
      const frame = Object.assign(make("iframe", "suggestions"), { src: `/v1/runs/${this.id}/suggestions`, title: "Google Search suggestions" });
      frame.setAttribute("sandbox", "allow-popups allow-popups-to-escape-sandbox");
      frame.style.height = `${this.suggestions * 4}rem`;
      this.put(frame);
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

let session = location.hash.slice(1), run = null, current = null, attached = [], conversations = [];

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
        if (/approval|message/.test(event.type)) showButtons();
        if (event.type === "run.finished") {
          giveBack(answer.takeUnheard());
          if (event.data.status !== "completed") answer.offerRetry(() => again(answer, last));
          return;
        }
      }
    } catch (problem) {
      if (problem.status === 401 || problem.status === 404 || ++failures > 20) { answer.finish({ status: "failed", error: problem.status ? problem.message : "The connection was lost. The answer is still being written, so reload the page to see it." }); return; }
    }
    reply = null;
    answer.dropUnsaved();
    if (answer.isWaiting) {
      answer.working(false);
      showButtons();
      showList();
      await answer.nudged();
      failures = 0;
      answer.working(true);
      showButtons();
    } else await pause(500 + 250 * failures);
  }
}

const stopReady = () => { $("stop").disabled = false; $("stop").textContent = "Stop"; };

/** While an answer is written, there is something to stop, and only something to send once it's written. */
function showButtons() {
  $("stop").hidden = !run;
  $("send").hidden = Boolean(run) && !$("input").value.trim() && !attached.length;
  $("input").placeholder = !run ? "Ask something" : current?.asks.size ? "Approve or decline above, or write something else" : "Add something while it works";
}

async function answering(answer, work) {
  current = answer;
  stopReady();
  showButtons();
  try { await work(); } catch (problem) { complain(problem); }
  run = current = null;
  showButtons();
  showList();
}

/** Puts what wasn't read back where it was written. */
function giveBack(unheard) {
  if (!unheard.length) return;
  $("input").value = [...unheard.map(u => u.text), $("input").value].filter(Boolean).join("\n\n");
  attached = [...unheard.flatMap(u => u.files), ...attached].slice(0, MOST_FILES);
  showAttached();
}

function showAttached() {
  $("files").hidden = !attached.length;
  $("files").replaceChildren(...attached.map(file => {
    const remove = button("Remove", () => { attached = attached.filter(f => f !== file); showAttached(); $("input").focus(); });
    remove.setAttribute("aria-label", `Remove ${file.name}`);
    return make("li", "", shownFile({ name: file.name, media_type: file.type, address: URL.createObjectURL(file) }), remove);
  }));
  showButtons();
}

async function attach(files) {
  for (const file of files) {
    const ready = await smaller(file);
    if (attached.length >= MOST_FILES) { complain(new Error(`You can send ${MOST_FILES} files at a time.`)); break; }
    if (attached.reduce((sum, f) => sum + f.size, ready.size) > MOST_BYTES) { complain(new Error(`${file.name} is too large. The files of one question can be 10 MB together.`)); continue; }
    if (!ready.size) { complain(new Error(`${file.name} is empty.`)); continue; }
    attached.push(ready);
  }
  showAttached();
  $("input").focus();
}

function again(answer, last) {
  if (run) return;
  run = answer.id;
  answering(answer, async () => follow(answer, await call("POST", `/v1/runs/${answer.id}/resume`, {}), last));
}

/** Drops a step of the latest answer and everything after it, and does that part again. */
async function startOver(id, step) {
  if (run) return;
  try {
    const reply = await call("POST", `/v1/runs/${id}/resume`, { from_step: step });
    await reply.body.cancel();
    await open();
  } catch (problem) { complain(problem); }
}

/** Takes what is written and attached out of the form. */
function takeInput() {
  const files = attached, input = $("input").value.trim();
  $("input").value = "";
  attached = [];
  showAttached();
  return { input, files };
}

/** Tells the running agent something more. */
async function add() {
  if (run === "starting") return;
  const answer = current, id = run, { input, files } = takeInput(), node = answer.say(input, files);
  toBottom();
  try {
    await call("POST", `/v1/runs/${id}/messages`, { input, files: await Promise.all(files.map(sendable)) });
    answer.nudge();
  } catch (problem) {
    if (node.isConnected) { node.remove(); giveBack([node.unsent]); }
    // The answer was finished in the meantime, so this becomes the next question.
    if (problem.status !== 409) return complain(problem);
    answer.nudge();
    while (run) await pause(50);
    ask();
  }
}

function ask() {
  if (!$("input").value.trim() && !attached.length) return;
  if (run) return add();
  run = "starting";
  for (const old of $("log").querySelectorAll(".empty, #log > .problem")) old.remove();
  const agent = $("agent").value, answer = new Answer(agent), { input, files } = takeInput();
  answer.say(input, files);
  answer.working(true);
  $("log").append(answer.node);
  toBottom();
  answering(answer, async () => {
    try {
      if (!session) {
        session = (await (await call("POST", "/v1/sessions")).json()).id;
        history.pushState(null, "", `#${session}`);
      }
      const reply = await call("POST", `/v1/sessions/${session}/runs`, { agent, input, files: await Promise.all(files.map(sendable)) });
      run = answer.id = reply.headers.get("x-run-id");
      showList();
      await follow(answer, reply);
    } catch (problem) {
      answer.node.remove();
      giveBack(answer.takeUnheard());
      throw problem;
    }
  });
}

function whenOf(ms) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(ms).setHours(0, 0, 0, 0)) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "This week" : days < 31 ? "This month" : "Earlier";
}

function talk({ id, title, waiting }) {
  const open = make("a", "", ...(waiting ? [Object.assign(make("span", "needed"), { title: "Waits for your approval" })] : []), title);
  if (waiting) open.setAttribute("aria-label", `${title}, waits for your approval`);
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

const EXAMPLES = ["How many working days are left this year?", "What happened in the news today?", "Compare Azure Container Apps and Azure Functions for a small API, as a table"];

function showEmpty() {
  $("log").replaceChildren(make("div", "empty", make("h2", "", "What do you want to know?"), ...EXAMPLES.map(text => {
    const node = make("button", "", text);
    node.type = "button";
    node.addEventListener("click", () => { $("input").value = text; ask(); });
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
    if (["queued", "running"].includes(latest.status)) { run = latest.id; answering(answer, () => follow(answer, null)); }
    else if (latest.status === "waiting") { run = latest.id; answering(answer, () => follow(answer, null, latest.events.at(-1).id)); }
    else if (latest.status !== "completed") answer.offerRetry(() => again(answer, latest.events.at(-1).id));
  } catch (problem) { $("log").replaceChildren(); complain(problem); }
  showList();
}

function choose(name) {
  $("agent").value = name;
  $("about").textContent = $("agent").selectedOptions[0]?.dataset.about ?? "";
}

// ---- Documents and remembered facts.

/** A button that has to be pressed twice. */
function sureButton(label, name, act) {
  const node = button(label, async () => {
    if (!node.classList.contains("sure")) {
      node.classList.add("sure");
      node.textContent = "Sure?";
      setTimeout(() => { node.classList.remove("sure"); node.textContent = label; }, 3000);
    } else await act();
  });
  node.setAttribute("aria-label", `${label} ${name}`);
  return node;
}

const STATES = { reading: "Being read…", partly: "Only the first part could be read", failed: "Couldn't be read" };
const complainAbout = problem => { $("documents-problem").textContent = problem ?? ""; $("documents-problem").hidden = !problem; };

function showDocuments(documents) {
  $("documents").replaceChildren(...documents.map(({ id, name, status }) => make("li", status, make("span", "name", name), make("span", "state", STATES[status] ?? ""),
    sureButton("Delete", name, async () => { await call("DELETE", `/v1/documents/${id}`).catch(problem => { if (problem.status !== 404) complainAbout(problem.message); }); showShelves(); }))));
  return documents.some(d => d.status === "reading");
}

async function showShelves() {
  clearTimeout(showShelves.next);
  try {
    const [{ documents }, { facts }] = await Promise.all(["/v1/documents", "/v1/facts"].map(async path => (await call("GET", path)).json()));
    $("facts").replaceChildren(...facts.map(({ id, text }) => make("li", "", make("span", "name", text), sureButton("Forget", text, async () => { await call("DELETE", `/v1/facts/${id}`).catch(() => {}); showShelves(); }))));
    if (showDocuments(documents) && $("shelves").open) showShelves.next = setTimeout(showShelves, 2000);
  } catch (problem) { complainAbout(problem.message); }
}

async function addDocuments(files) {
  $("add-documents").disabled = true;
  const problems = [];
  for (const file of files) {
    if (file.size > MOST_BYTES) { problems.push(`${file.name} is larger than 10 MB.`); continue; }
    try { await call("POST", "/v1/documents", await sendable(file)); } catch (problem) { problems.push(`${file.name}: ${problem.message}`); }
    await showShelves();
  }
  $("add-documents").disabled = false;
  complainAbout(problems.join(" "));
}

const picked = (picker, act) => picker.addEventListener("change", () => { const files = [...picker.files]; picker.value = ""; act(files); });
$("shelf").addEventListener("click", () => { complainAbout(); $("shelves").showModal(); showShelves(); });
$("shelves-close").addEventListener("click", () => $("shelves").close());
$("shelves").addEventListener("click", event => { if (event.target === $("shelves")) $("shelves").close(); });
$("add-documents").addEventListener("click", () => $("document-picker").click());
picked($("document-picker"), addDocuments);

$("attach").addEventListener("click", () => $("picker").click());
picked($("picker"), attach);
$("input").addEventListener("input", showButtons);
$("input").addEventListener("paste", event => {
  if (event.clipboardData.files.length && !event.clipboardData.getData("text/plain")) { event.preventDefault(); attach([...event.clipboardData.files]); }
});
const carriesFiles = event => event.dataTransfer?.types.includes("Files") && !$("shelves").open;
addEventListener("dragover", event => { if (carriesFiles(event)) { event.preventDefault(); document.body.classList.add("dropping"); } });
addEventListener("dragleave", event => { if (!event.relatedTarget) document.body.classList.remove("dropping"); });
addEventListener("drop", event => {
  document.body.classList.remove("dropping");
  if (carriesFiles(event)) { event.preventDefault(); attach([...event.dataTransfer.files]); }
});

$("ask").addEventListener("submit", event => { event.preventDefault(); ask(); });
$("input").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("ask").requestSubmit(); }
});
$("agent").addEventListener("change", () => { choose($("agent").value); localStorage.setItem("agent", $("agent").value); });
$("stop").addEventListener("click", () => {
  if (!run || run === "starting") return;
  $("stop").disabled = true;
  $("stop").textContent = "Stopping…";
  call("DELETE", `/v1/runs/${run}`).then(() => current?.nudge(), problem => { stopReady(); complain(problem); });
});
$("new").addEventListener("click", () => { if (location.hash) location.hash = ""; else open(); });
$("menu").addEventListener("click", () => $("menu").setAttribute("aria-expanded", String(document.body.classList.toggle("side-open"))));
$("shade").addEventListener("click", () => $("menu").click());
addEventListener("keydown", event => { if (event.key === "Escape" && document.body.classList.contains("side-open")) $("menu").click(); });
// The user may have decided in another window.
document.addEventListener("visibilitychange", () => { if (!document.hidden) current?.nudge(); });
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
