#!/usr/bin/env python3
"""Writes docs/reference/ from the comments in the source: one page per package, with all that is public.

    tools/reference.py            writes the pages
    tools/reference.py --check    says whether they are up to date, and which public names have no comment
"""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = ROOT / "docs/reference"
ABOUT = {
    "agent": "The core: messages, tools, the agent loop, workflows, graphs, teams and approval. It does no input or output of its own.",
    "models": "Layers for the providers' APIs, and how to sign in to them.",
    "mcp": "Tools, prompts and resources of MCP servers.",
    "files": "Agents, workflows and skills that are read from files, a folder to work in, and HTTP requests.",
    "sandbox": "Commands and code in a closed-off place.",
    "code": "The interpreter for the programs that agents write.",
    "claude_code": "Claude Code as an agent.",
    "vectors": "Vector stores, and agents' tools for them.",
    "eval": "Checks of what agents answer.",
    "server": "The server for agents: storage, HTTP API, chat page and other protocols.",
    "items": "Named texts in Cosmos DB and Firestore, which the server and the vector stores are built on.",
    "reach": "Requests to the outside, only to where they are allowed to go.",
}
DECLARATION = re.compile(r"pub (?:shareable |linear )?(fn|struct|enum|service|layer|trait|const|type) ([\w.#]+)")
KINDS = [("service", "Services"), ("layer", "Layers"), ("struct", "Types"), ("enum", "Types"), ("trait", "Types"), ("type", "Types"), ("fn", "Functions"), ("const", "Constants")]

def anchor(name): return re.sub(r"[^\w\- ]", "", name.lower()).replace(" ", "-")

def bare(text):
    """Without texts and characters, so that brackets can be counted."""
    return re.sub(r"r#\".*?\"#|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])'|//.*", "", text)

def declared(lines, at, kind):
    """The declaration that begins in line `at`, without the bodies of functions and layers."""
    text, depth = [], 0
    for line in lines[at:]:
        code = bare(line)
        if kind in ("fn", "layer") and depth == 0 and code.rstrip().endswith("{") and not re.search(r"(needs|fails) \{$", code.rstrip()):
            text.append(line.rstrip()[:-1].rstrip()); break
        if kind in ("fn", "layer") and code.count("{") == code.count("}") and depth == 0 and code.rstrip().endswith("}"):
            text.append(without_body(line)); break
        text.append(line)
        depth += code.count("{") + code.count("(") - code.count("}") - code.count(")")
        if kind in ("fn", "layer") and depth == 1 and code.rstrip() == "{": text.pop(); break
        if depth == 0 and kind != "layer" and (kind != "fn" or not lines[at + len(text)].startswith("    ")): break
    if kind == "const": text = [re.sub(r" = .{80,}$", " = …", text[0])]
    return "\n".join(t for t in text if t.strip())

def without_body(line):
    """A function on one line ends with its body: the last pair of braces that isn't a list of services or errors."""
    depth = 0
    for i in range(len(line) - 1, -1, -1):
        if line[i] == "}": depth += 1
        if line[i] == "{":
            depth -= 1
            if depth == 0: return line if re.search(r"(needs|fails) $", line[:i]) else line[:i].rstrip()
    return line

def public(package):
    """Everything public in a package: name, kind, comment and declaration."""
    found = []
    for file in sorted((ROOT / "pkg" / package).glob("*.blood")):
        if file.name == "package.blood" or file.name.endswith("_tests.blood"): continue
        lines = file.read_text().split("\n")
        space = re.search(r"^namespace (\S+)", lines[0])[1]
        for at, line in enumerate(lines):
            match = DECLARATION.match(line)
            if not match or "internal" in match[2] or "internal" in space: continue
            above = at - 1
            if lines[above].startswith(")"): above = max(i for i in range(above) if lines[i].startswith("@deriver(")) - 1
            while lines[above].startswith("@"): above -= 1
            comment = []
            while above >= 0 and lines[above].startswith("///"): comment.insert(0, lines[above][3:].removeprefix(" ")); above -= 1
            found.append((space + "." + match[2], match[1], "\n".join(comment), declared(lines, at, match[1])))
    return found

assert set(ABOUT) == {p.name for p in (ROOT / "pkg").iterdir() if p.is_dir()}, "a package without a description, or the other way round"
everything = {package: public(package) for package in ABOUT}
places = {name: package for package, all in everything.items() for name, *_ in all}

def linked(comment, name, package):
    """[[Names]] become links: they are looked for next to `name`, and then further out."""
    def link(match):
        around = name.split(".")
        for i in range(len(around), -1, -1):
            full = ".".join(around[:i] + [match[1]])
            if full in places: return f"[`{match[1]}`]({'' if places[full] == package else places[full] + '.md'}#{anchor(full)})"
        return f"`{match[1]}`"
    text, example = [], False
    for line in comment.split("\n"):
        text.append(line if line.startswith("    ") else re.sub(r"\[\[([\w.]+)\]\]", link, line))
    return "\n".join(text)

def page(package):
    all, out = everything[package], [f"# `{'agent' if package == 'agent' else 'agent.' + package}`\n", ABOUT[package] + "\n", "<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>\n"]
    for title in dict.fromkeys(t for _, t in KINDS):
        some = sorted((e for e in all if dict(KINDS)[e[1]] == title), key=lambda e: e[0].lower())
        if not some: continue
        out.append(f"## {title}\n")
        for name, _, comment, code in some: out.append(f"### `{name}`\n\n{linked(comment, name, package)}\n\n```blood\n{code}\n```\n")
    return "\n".join(out)

def pages():
    rows = "\n".join(f"| [`{'agent' if p == 'agent' else 'agent.' + p}`]({p}.md) | {ABOUT[p]} | {len(everything[p])} |" for p in ABOUT)
    front = f"# Reference\n\nEverything public in the library, with the comments from the source. To look something up in the terminal, use `blood show --docs agent.run`.\n\n| Package | What it has | Names |\n|---|---|---|\n{rows}\n"
    return {"README.md": front} | {f"{p}.md": page(p) for p in ABOUT}

if __name__ == "__main__":
    missing = [name for all in everything.values() for name, _, comment, _ in all if not comment]
    if missing: sys.exit("no comment: " + ", ".join(missing))
    if "--check" in sys.argv:
        old = [name for name, text in pages().items() if not (PAGES / name).exists() or (PAGES / name).read_text() != text]
        if old: sys.exit("run tools/reference.py, these are out of date: " + ", ".join(old))
    else:
        PAGES.mkdir(exist_ok=True)
        for name, text in pages().items(): (PAGES / name).write_text(text)
