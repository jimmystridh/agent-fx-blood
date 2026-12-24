"""Runs the programs in tests/python with agent.code, and shows where they do something else than in Python.

    blood build apps/python -o PROGRAM
    python3 tools/compare_python.py PROGRAM           compares with what Python 3.14 made of them
    python3.14 tools/compare_python.py --save         runs them with this Python and saves that

A file has several programs, with a line of "# ----" and a name before each. The messages of some errors
change with Python's version, so a program with "# any message" only has to end with the same kind of error.
"""
import asyncio, contextlib, io, json, pathlib, subprocess, sys, traceback

FOLDER = pathlib.Path(__file__).parent.parent / "tests/python"
SAVED = FOLDER / "expected.json"
TOP_LEVEL_AWAIT = 0x2000


class ToolError(RuntimeError): pass


def echo(x=None): return x
def add(a=0, b=0): return a + b
def broken(): raise ToolError("this tool is broken")
def call_tool(name, given=None, **named): return {"echo": echo, "add": add, "broken": broken}[name](**(given or {}), **named)


def programs(files):
    for file in files:
        name, lines = None, []
        for line in [*file.read_text().split("\n"), "# ---- end"]:
            if not line.startswith("# ----"): lines.append(line); continue
            if name: yield f"{file.stem}: {name}", "\n".join(lines).strip("\n") + "\n"
            name, lines = line[6:].strip(), []


def awaited(f):
    async def run(*args, **named):
        await asyncio.sleep(0)
        return f(*args, **named)
    return run


def with_python(source):
    out, problem = io.StringIO(), ""
    tools = {"echo": echo, "add": add, "broken": broken, "call_tool": call_tool}
    if "await" in source: tools = {name: awaited(f) for name, f in tools.items()}
    known = {**tools, "ToolError": ToolError, "__name__": "__main__"}
    with contextlib.redirect_stdout(out):
        try:
            code = compile(source, "<program>", "exec", flags=TOP_LEVEL_AWAIT)
            made = eval(code, known)
            if made is not None: asyncio.run(made)
        except SystemExit: pass
        except BaseException as e: problem = "".join(traceback.format_exception_only(e)).strip().split("\n")[-1]
    return out.getvalue(), problem


def is_same(source, mine, theirs):
    if mine["output"] != theirs["output"]: return False
    own, problem = mine["problem"].split("\n")[-1], theirs["problem"]
    if own == problem: return True
    return "# any message" in source and own.split(":")[0].split(".")[-1] == problem.split(":")[0].split(".")[-1]


def main():
    jobs = list(programs(sorted(FOLDER.glob("*.py"))))
    if sys.argv[1:] == ["--save"]:
        saved = {}
        for name, source in jobs:
            output, problem = with_python(source)
            saved[name] = {"output": output, "problem": problem}
        SAVED.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
        return print(f"saved what {len(saved)} programs do")
    saved = json.loads(SAVED.read_text())
    done = subprocess.run(sys.argv[1:2], input=json.dumps([{"source": source} for _, source in jobs]), capture_output=True, text=True, timeout=100)
    ours = [json.loads(line) for line in done.stdout.split("\n") if line]
    if len(ours) != len(jobs): sys.exit(f"it stopped in {jobs[len(ours)][0]}: {done.stderr[-2000:]}")
    different = 0
    for (name, source), mine in zip(jobs, ours):
        theirs = saved.get(name) or sys.exit(f"{name} is new. Run this with --save first")
        if is_same(source, mine, theirs): continue
        different += 1
        print(f"==== {name}")
        a, b = theirs["output"].split("\n"), mine["output"].split("\n")
        for i in range(max(len(a), len(b))):
            x, y = (a[i] if i < len(a) else "(nothing)"), (b[i] if i < len(b) else "(nothing)")
            if x != y: print(f"  line {i + 1}\n    Python: {x}\n    ours:   {y}")
        if mine["problem"].split("\n")[-1] != theirs["problem"]: print(f"  problem\n    Python: {theirs['problem']}\n    ours:   {mine['problem']}")
    print(f"{len(jobs) - different} of {len(jobs)} programs do the same as in Python")
    sys.exit(different > 0)


if __name__ == "__main__": main()
