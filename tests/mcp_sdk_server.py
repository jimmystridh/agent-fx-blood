"""A small server on the official MCP SDK, old (1.x) or new (2.x).

    python mcp_sdk_server.py stdio
    python mcp_sdk_server.py http PORT [json] [stateless]
"""
import os, sys
try: from mcp.server.mcpserver import MCPServer as Server
except ImportError: from mcp.server.fastmcp import FastMCP as Server
from mcp.types import ToolAnnotations

how, options = sys.argv[1], sys.argv[3:]
new = Server.__name__ == "MCPServer"
http = dict(port=int(sys.argv[2]), json_response="json" in options, stateless_http="stateless" in options) if how == "http" else {}
server = Server("sdk", **({} if new else http))

@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def add(a: int, b: int) -> int:
    """Adds two numbers."""
    return a + b

@server.tool()
def echo(text: str) -> str:
    """Says it back."""
    return text

@server.tool()
def broken() -> str:
    """Always fails."""
    raise ValueError("it broke")

@server.tool()
def surroundings() -> str:
    """Names the environment variables it can see."""
    return ",".join(sorted(k for k in os.environ if k not in ("LC_CTYPE", "__CF_USER_TEXT_ENCODING")))

@server.prompt()
def review(code: str, tone: str = "kind") -> str:
    """Reviews code."""
    return f"Review this in a {tone} tone: {code}"

@server.resource("note://first")
def first() -> str:
    """The first note"""
    return "Remember the milk"

@server.resource("note://by-name/{name}")
def by_name(name: str) -> str:
    """Any note"""
    return f"A note about {name}"

@server.resource("note://picture", mime_type="image/png")
def picture() -> bytes: return b"\x89PNG"

server.run("stdio" if how == "stdio" else "streamable-http", **(http if new else {}))
