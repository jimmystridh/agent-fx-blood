# `agent.mcp`

Tools, prompts and resources of MCP servers.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Layers

### `agent.mcp.Tools`

Offers the tools of an MCP server next to those of the toolbox below it. If the server can't be
reached, the run goes on without its tools and the reason is written to standard error.

```blood
pub layer Tools(server: Server): agent.Toolbox
    needs { agent.Toolbox, std.sys.Process, std.sys.Fs, std.sys.Stdio, std.sys.Clock, std.sys.Net, std.sys.Poll, http.HostLookup }
```

## Types

### `agent.mcp.Reach`

Where an MCP server is.

```blood
pub enum Reach {
    /// Started when first needed, with only the environment given here, and stopped with the run.
    Program { command: str, args: Vec<str> = [], env: Vec<(str, str)> = [] }
    /// Plain HTTP to a local proxy that handles TLS and adds the server's key. An empty address
    /// switches the server off.
    Address { url: str }
}
```

### `agent.mcp.Server`

An MCP server, and what to use of it.

```blood
pub struct Server {
    /// Comes before the name of each of its tools: `search` on `docs` becomes `docs_search`.
    name: str
    reach: Reach
    /// Sent with every request to an address.
    headers: Vec<(str, str)> = []
    /// The tools and prompts to offer, by the server's own names. Offers all of them if empty.
    only: Vec<str> = []
    /// Which of its tools a person has to approve, by the server's own names. What only reads is what
    /// the server says only reads, so choose `Always` for one that you don't trust.
    approval: agent.Approval = .UnlessReadOnly
    /// Offers each of the server's prompts as a tool that returns its text.
    with_prompts: bool = false
    /// Offers a tool that lists the server's resources and one that reads them.
    with_resources: bool = false
    start_ms: u64 = 15000
    call_ms: u64 = 60000
    /// Longer results are cut, and the model is told so.
    max_result_bytes: u64 = 50000
    /// Where the list of tools is kept between runs, so that a run can start without the server.
    cache_folder: str = "/tmp/agent-mcp"
    cache_ms: u64 = 3600000
}
```

## Functions

### `agent.mcp.call_once`

Connects to a server for a single call of one of its tools, by the server's own name for it.

```blood
pub fn call_once(server: Server, tool: str, args: str) -> str
    needs { std.sys.Process, std.sys.Fs, std.sys.Stdio, std.sys.Clock, std.sys.Net, std.sys.Poll, http.HostLookup } fails { agent.ToolError }
```
