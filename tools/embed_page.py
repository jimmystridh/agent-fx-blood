"""Writes the page in pkg/server/web into pkg/server/page.blood, since Blood can't read files when it builds.

    python3 tools/embed_page.py [--check]
"""
import pathlib, sys
SERVER = pathlib.Path(__file__).parent.parent / "pkg/server"
FILES = {"PAGE_HTML": "index.html", "PAGE_ICON": "icon.svg", "PAGE_STYLE": "app.css", "PAGE_SCRIPT": "app.js"}

out = "namespace agent.server\n\n// Made from pkg/server/web by tools/embed_page.py. Change the files there instead.\n"
for name, file in FILES.items():
    text = (SERVER / "web" / file).read_text()
    assert '"##' not in text, f'{file} can\'t contain "##'
    out += f'\nconst {name}: str = r##"{text}"##\n'
page = SERVER / "page.blood"
if "--check" in sys.argv: sys.exit(page.read_text() != out and "page.blood is out of date: run python3 tools/embed_page.py")
page.write_text(out)
