"""Uses the library as another project does, which fetches it from Git.

There, Blood is stricter than in this workspace: a package can't add names to another one, and gets no
access that it doesn't declare. The first project is the one in the README, word for word. The second
one is the assistant, with the packages it doesn't use as well.

    python3 tests/package_tests.py
"""
import json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import mock_model

PORT = int(os.environ.get("FIRST_PORT", 21900))
URL = "https://github.com/jimmystridh/agent-fx-blood"
BLOOD = re.search(r'toolchain: "(.+)"', (ROOT / "workspace.blood").read_text())[1]

def run(*command, cwd, **env):
    done = subprocess.run(command, cwd=cwd, env=os.environ | {"BLOOD_PKG_ALLOW_LOCAL": "1", "BLOOD_TOOLCHAIN": BLOOD} | env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode:
        said = (done.stdout + done.stderr).splitlines()
        raise SystemExit("\n".join([" ".join(command), *([l for l in said if " rejected " in l] or said[-40:])]))
    return done.stdout

def as_repository(folder):
    """The files as they are now, committed or not."""
    files = run("git", "ls-files", "-co", "--exclude-standard", "pkg", "apps", "workspace.blood", "package.lock", cwd=ROOT).splitlines()
    for file in files:
        if (ROOT / file).exists():
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / file, folder / file)
    git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
    for command in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "now"]): run(*git, *command, cwd=folder)
    return f"file://{folder}"

def field(name, manifest): return re.search(rf"^    {name}: (.+)$", manifest, re.M)[1]

def the_project_in_the_readme(folder, repository):
    readme = (ROOT / "README.md").read_text()
    [manifest] = re.findall(r"```blood\n(Package \{.*?\n\})\n```", readme, re.S)
    assert URL in manifest
    (folder / "package.blood").write_text(manifest.replace(URL, repository))
    program = (ROOT / "apps/hello/main.blood").read_text()
    (folder / "main.blood").write_text(program.replace("namespace hello", "namespace mine"))
    run("blood", "pkg", "lock", cwd=folder)
    rolls = json.dumps([["roll", {"sides": 20}]] * 2)
    said = run("blood", "run", "mine.main", "--", f"tools {rolls}", cwd=folder, MODEL_URL=f"http://127.0.0.1:{PORT}/v1/chat/completions")
    rolled = [int(m["content"]) for m in mock_model.requests[-1]["messages"] if m["role"] == "tool"]
    assert said == "done\n" and len(rolled) == 2 and all(1 <= n <= 20 for n in rolled), (said, rolled)

GRANTS = """
        Grant { source: .Blood, via: ["http", "schedule"], caps: [.Clock] }
        Grant { source: .Blood, via: ["http", "tls.io"], caps: [.Fs, .Net] }
        Grant { source: .Blood, via: ["agent.items", "tls"], caps: [.Fs] }
        Grant { source: .Blood, via: ["agent.server", "otel"], caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
        Grant { source: .Blood, via: ["agent.vectors", "pg"], caps: [.Clock, .Fs, .Net, .Random] }
        Grant { source: .Blood, via: ["agent.vectors", "sql"], caps: [.Clock] }
        Grant { source: .Blood, via: ["agent.vectors", "sql.pg"], caps: [.Clock, .Fs, .Net, .Random] }
        Grant { source: .Blood, via: ["agent.vectors", "sql.sqlite"], caps: [.Clock, .Fs, .Random, .Stdio] }
        Grant { source: .Blood, via: ["agent.vectors", "sql.sqlite", "bsqlite"], caps: [.Clock, .Fs, .Random, .Stdio] }
"""

def the_assistant_with_every_package(folder, repository):
    shutil.copytree(ROOT / "apps/assistant", folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*_tests.blood"))
    manifest = (folder / "package.blood").read_text()
    head, own, tail = re.match(r"(.*    deps: \[\n)(.*?)(    \]\n.*)", manifest, re.S).groups()
    deps = [line for line in own.splitlines() if '"agent' not in line]
    for file in sorted((ROOT / "pkg").glob("*/package.blood")):
        package = file.read_text()
        source = f'.Git {{ url: "{repository}", branch: "main", path: "pkg/{file.parent.name}" }}'
        deps.append(f'        Dep {{ name: {field("name", package)}, source: {source}, caps: {field("caps", package)} }}')
    (folder / "package.blood").write_text(head + "\n".join(deps) + "\n" + tail.replace("}", f"    grants: [{GRANTS}    ]\n}}", 1))
    run("blood", "pkg", "lock", cwd=folder)
    run("blood", "check", "--all-errors", cwd=folder)

if __name__ == "__main__":
    mock_model.start(PORT)
    failed = 0
    with tempfile.TemporaryDirectory() as work:
        work = pathlib.Path(work)
        for name in ("repository", "mine", "every"): (work / name).mkdir()
        repository = as_repository(work / "repository")
        def tried(check, folder):
            global failed
            try: check(work / folder, repository); print("ok  ", check.__name__.replace("_", " "), flush=True)
            except BaseException as e: failed += 1; print("FAIL", check.__name__.replace("_", " "), e, flush=True)
        both = [threading.Thread(target=tried, args=a) for a in ((the_project_in_the_readme, "mine"), (the_assistant_with_every_package, "every"))]
        for t in both: t.start()
        for t in both: t.join()
    sys.exit(failed != 0)
