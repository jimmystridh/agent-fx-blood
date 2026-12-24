"""Writes the page in pkg/server/web into pkg/server/page.blood, and pkg/code/prelude.py into
pkg/code/prelude.blood, since Blood can't read files when it builds.

    python3 tools/embed_page.py [--check]
"""
import pathlib, sys
PACKAGES = pathlib.Path(__file__).parent.parent / "pkg"
MADE = {
    "server/page.blood": ("agent.server", "server/web", {"PAGE_HTML": "index.html", "PAGE_ICON": "icon.svg", "PAGE_STYLE": "app.css", "PAGE_SCRIPT": "app.js"}),
    "code/prelude.blood": ("agent.code", "code", {"PRELUDE": "prelude.py"}),
}

for made, (namespace, folder, files) in MADE.items():
    out = f"namespace {namespace}\n\n// Made from pkg/{folder} by tools/embed_page.py. Change the files there instead.\n"
    for name, file in files.items():
        text = (PACKAGES / folder / file).read_text()
        assert '"##' not in text, f'{file} can\'t contain "##'
        out += f'\nconst {name}: str = r##"{text}"##\n'
    target = PACKAGES / made
    if "--check" not in sys.argv: target.write_text(out)
    elif target.read_text() != out: sys.exit(f"{made} is out of date: run python3 tools/embed_page.py")
