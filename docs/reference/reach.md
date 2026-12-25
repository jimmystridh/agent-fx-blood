# `agent.reach`

Requests to the outside, only to where they are allowed to go.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Layers

### `agent.reach.Outside`

Lets workflows in files send requests and use MCP servers, but only at the addresses in `allowed`. The
answer is never followed elsewhere, so a redirect counts as an error.

```blood
pub layer Outside(allowed: Vec<Allowed>): agent.files.Outside
    needs { std.sys.Process, std.sys.Fs, std.sys.Stdio, std.sys.Clock, std.sys.Net, std.sys.Poll, http.HostLookup }
```

## Types

### `agent.reach.Allowed`

Somewhere that workflows may send requests to. `address` is how their files write it, such as
`https://api.example.com/v1`, and everything below that is allowed too. `through` takes its place: plain
HTTP to a local proxy that handles TLS and may add a key.

```blood
pub struct Allowed { address: str, through: str }
```

## Functions

### `agent.reach.allowed_in`

Reads a list such as `https://api.example.com=http://127.0.0.1:9000, https://learn.example.com/mcp=http://127.0.0.1:9001/mcp`.
None if it can't be read.

```blood
pub fn allowed_in(list: str) -> Option<Vec<Allowed>>
```

### `agent.reach.way_to`

Where a request to `url` goes instead, if that is allowed.

```blood
pub fn way_to(allowed: Vec<Allowed>, url: str) -> str fails { agent.ToolError }
```
