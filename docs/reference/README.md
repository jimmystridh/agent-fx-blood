# Reference

Everything public in the library, with the comments from the source. To look something up in the terminal, use `blood show --docs agent.run`.

| Package | What it has | Names |
|---|---|---|
| [`agent`](agent.md) | The core: messages, tools, the agent loop, workflows, graphs, teams and approval. It does no input or output of its own. | 144 |
| [`agent.models`](models.md) | Layers for the providers' APIs, and how to sign in to them. | 36 |
| [`agent.mcp`](mcp.md) | Tools, prompts and resources of MCP servers. | 4 |
| [`agent.files`](files.md) | Agents, workflows and skills that are read from files, a folder to work in, and HTTP requests. | 27 |
| [`agent.sandbox`](sandbox.md) | Commands and code in a closed-off place. | 8 |
| [`agent.code`](code.md) | The interpreter for the programs that agents write. | 12 |
| [`agent.claude_code`](claude_code.md) | Claude Code as an agent. | 4 |
| [`agent.vectors`](vectors.md) | Vector stores, and agents' tools for them. | 20 |
| [`agent.eval`](eval.md) | Checks of what agents answer. | 17 |
| [`agent.server`](server.md) | The server for agents: storage, HTTP API, chat page and other protocols. | 47 |
| [`agent.items`](items.md) | Named texts in Cosmos DB and Firestore, which the server and the vector stores are built on. | 33 |
| [`agent.reach`](reach.md) | Requests to the outside, only to where they are allowed to go. | 4 |
