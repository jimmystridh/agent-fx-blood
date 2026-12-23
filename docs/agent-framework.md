# What Microsoft Agent Framework has, and what this library has

[Microsoft Agent Framework](https://github.com/microsoft/agent-framework) is a large framework for Python and .NET. This is a small library for one job: running agents on a server. It isn't a port, and some of the framework's features are missing.

✅ yes 🟡 partly ❌ no

The Agent Framework columns give the stage of each feature, read from its source at commit `7e23e3f1c` (2026-12-21) and not tested. "Preview" means alpha, beta or release candidate, "MEAI" means that .NET gets it from Microsoft.Extensions.AI, and "–" that I found nothing. The last column says how far ours has been tested where that isn't obvious.

## Agents and runs

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Agent with a model, instructions and tools | released | released | ✅ | |
| Your own kind of agent | released | released | ✅ | Any function that returns an `Outcome` |
| Streaming | released | released | ✅ | |
| Stopping a run | released | released | ✅ | |
| Continuing a stopped or failed run | released, by sending the request again | – | ✅ | With one request. Finished tool calls aren't repeated. |
| Reconnecting to an answer that is being written | provider-side runs | provider-side runs, experimental | ✅ | Any run, on any instance of the server |
| Retrying failed model calls | sample | – | ✅ | `Model.Retry`. In Agent Framework, middleware or the provider's SDK can do this. |
| Other models when one fails | – | routing, experimental | ✅ | `Model.Fallback`. No routing by content. |
| Run options | released | released | ✅ | Temperature, tool choice, effort, output limit and turn limit. Newer Claude models don't take a temperature. |
| Agent as a tool of another | released | released | ✅ | `Toolbox.Agent`. Its answer is saved, but not its steps. |
| Adding messages during a run | released | released | ✅ | The model reads them before its next turn |
| Harness: to-do lists, modes, file tools, sub-agents, loops | mixed | mixed | 🟡 | Sub-agents, skills, and a manager that keeps a plan. No to-do lists, modes or file tools. |
| Agents defined in YAML | experimental | preview | ✅ | [The same format](files.md), without what this library can't follow. That is refused, not ignored. |

## Models

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Chat Completions | released | released | ✅ | Tested with gpt-oss on Google Cloud, and Gemini before it got its own layer |
| OpenAI Responses | released | released | 🟡 | Tested only against a stand-in that checks OpenAI's types |
| Azure OpenAI | released | released | 🟡 | The same, with sign-in through Entra |
| Claude on Google Cloud | preview | – | ✅ | |
| Claude on Anthropic's API | preview | released | 🟡 | Tested only against a stand-in that checks Anthropic's types |
| Gemini | preview | sample | ✅ | Through Google Cloud |
| Ollama | preview | sample | ✅ | Through Chat Completions |
| Microsoft Foundry | released | preview | ❌ | |
| Amazon Bedrock, Mistral | preview | sample for Bedrock | ❌ | |
| Your own model client | released | released | ✅ | A layer over `Model` |
| Embeddings | released | MEAI | ✅ | Google's, and OpenAI's format against a stand-in |

## Messages

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Text | released | released | ✅ | |
| Images, audio and PDF | released | MEAI | ✅ | Also text files. Audio only with Gemini and Chat Completions. |
| Files stored at the provider | released | MEAI | ❌ | |
| Reasoning | released | MEAI | ✅ | Summaries are shown and saved. |
| Citations | released | MEAI | 🟡 | From web search |
| Token counts | released | MEAI | ✅ | With cached tokens |
| Structured output | released | released | ✅ | For whole answers and for workflow steps |

## Tools

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Tools from ordinary code, with a schema | released | MEAI | ✅ | Mistakes are compile errors |
| Errors go back to the model | released | MEAI | ✅ | |
| Several calls at once | on by default | off by default | ✅ | Only tools marked as safe to repeat. Others run in order. |
| Limits on turns and time | released | MEAI | ✅ | 20 turns, 90 seconds a call, 15 minutes a run |
| A tool that crashes or hangs its process | – | – | ✅ | Each run has its own process. The model is told, and the run goes on. |
| Human approval | released | released | ✅ | Before a tool is used. The answer can wait for days without holding anything, and be given on the chat page, over A2A, AG-UI, MCP or OpenAI's Responses. |
| Limits per tool | released | – | ✅ | `Toolbox.AtMost` |
| Tools that the client runs | released | released | ✅ | Over AG-UI and OpenAI's API. The run ends there, and goes on once the result comes. |
| Changing tools during a run | experimental | sample | ✅ | A toolbox is asked again before every turn |
| Tools run by the provider: web search, code interpreter, file search, images, computer use | mostly released | preview | 🟡 | Web search and code. Code only with Gemini. |

## MCP

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Servers as child processes | released | MCP SDK | ✅ | |
| Servers over HTTP | released | MCP SDK | ✅ | |
| Prompts | released | MCP SDK | ✅ | Each becomes a tool, if you ask for it. Tested with the official library, 1.x and 2.x. |
| Resources | in tool results | MCP SDK | ✅ | A tool lists them and another reads them, if you ask for it. No subscriptions. |
| Sampling | released | MCP SDK | ❌ | Left out: MCP itself deprecated it in July 2026 |
| Servers that the provider calls | released | preview | ❌ | |
| Offering an agent as an MCP server | released | sample | ✅ | Every agent is a tool. Tested with the official client and Agent Framework's. |

## Middleware

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Around model calls | released | MEAI | ✅ | A layer over `Model` |
| Around tool calls | released | released | ✅ | A layer over `Toolbox` |
| Around whole runs | released | released | ✅ | A layer over `Agents`. It can refuse a question or an answer. |

## Conversations and memory

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Saved conversations | released | released | ✅ | In Postgres, by the server. A conversation can change model halfway. |
| Choice of storage | preview packages | preview packages | ❌ | Postgres only |
| Adding context before a run | released | released | ✅ | What the user asked it to remember, and which documents they have |
| Long-term memory | released | released | ✅ | Facts that the user can see and delete |
| Search in your own documents (RAG) | preview | released | ✅ | By words and by meaning, together. PDFs are read by Gemini. |
| Vector stores | experimental | separate library | 🟡 | Only Postgres, and only for the documents. Needs no extension. |
| Shortening long conversations | released | experimental | ✅ | A summary replaces the older part for the model. The user still sees everything. |
| Agent Skills | released | released | 🟡 | Instructions and files. Scripts are never run. |

## Workflows

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| Plain code with saved steps | experimental | – | ✅ |  |
| Graphs of steps and edges | released | released | ✅ | Conditions, circles, side-by-side branches and joins. Messages are text. |
| Going on after a crash | released | released | ✅ | An agent goes on from its last message or tool call, even inside a step |
| Another server takes over by itself | separate extension | separate extension | ✅ | Within about 25 seconds. Tested locally, not on Cloud Run. |
| Steps side by side | released | released | ✅ | Up to 8 |
| Live progress | released | released | ✅ | |
| Workflow offered as an agent | released | released | ✅ | |
| Workflows inside workflows | released | released | ✅ | Graphs inside graphs, and functions that call functions |
| Waiting for a person | released | released | 🟡 | For a yes or no with a note. No forms with other questions. |
| Restarting from any earlier point | released | released | ✅ | From any finished step, also in the chat page |
| Diagrams | released | released | ✅ | Mermaid text, not a picture |
| Workflows in YAML | released | released | ❌ | |
| Sequential and concurrent patterns | released | released | ✅ | `Graph.chain` and `Graph.side_by_side`, or `ask` and `ask_each` in code |
| Handoff, group chat and Magentic | released | released | ✅ | `team`, `discuss` and `manage` |

## Servers and protocols

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| HTTP API with streaming | released, as AG-UI | preview | ✅ | Its own format |
| Chat page | DevUI, preview, for testing | DevUI, preview, for testing | ✅ | |
| Sign-in | left to your app | left to your app | ✅ | Google's Identity-Aware Proxy |
| Deployment files for Google Cloud Run | – | – | ✅ | |
| OpenAI-compatible endpoints | preview | preview | ✅ | Chat Completions and Responses. Tested with OpenAI's own Python library and Agent Framework's. |
| A2A | preview | preview | ✅ | Version 1.0. No push notifications. Tested with the official client and Agent Framework's. |
| AG-UI | released | preview | ✅ | With tools and state of the page's own. Tested with the official types, and Agent Framework's client for messages, tools and approvals. |
| Hosting in Foundry | preview | preview | ❌ | |
| Azure Functions | separate extension | separate extension | ❌ | |
| Telegram and ChatKit | preview | – | ❌ | |

## Watching, testing and safety

| Feature | Python | .NET | Here | |
|---|---|---|---|---|
| OpenTelemetry traces | released | released | ✅ | Checked against OpenTelemetry's types, not yet with Datadog |
| Prompts and answers in traces | optional | optional | 🟡 | If you ask for it: questions, answers, tool arguments and results. Not the agent's instructions. |
| Metrics | released | MEAI | ✅ | Under the same names. Checked against OpenTelemetry's types, not yet with Datadog. |
| Logs | released | released | ✅ | JSON lines with the run and its trace, on standard error. Not over OpenTelemetry. |
| Evaluation | experimental | released | ✅ | Fixed checks, tool calls and a model as judge, repeated as often as you like |
| Refusals and content filters | released | MEAI | ✅ | The reason is shown, and another model can be asked |
| Purview policies | preview | preview | ❌ | |
| Labels against prompt injection (FIDES) | experimental | – | ❌ | |
| Sandboxed code and shell tools | preview | preview | ❌ | |
| Claude Code, GitHub Copilot and Copilot Studio as agents | mixed | preview, without Claude Code | ❌ | |

## Languages and systems

| | Agent Framework | Here |
|---|---|---|
| Languages | Python 3.11 or later, .NET, and Go in its own repository | Blood 0.0.19 |
| Systems | Linux, macOS and Windows | macOS on Apple silicon and Linux. Windows is untested. |
| Maturity | Version 1, supported by Microsoft | An experiment, in a pre-alpha language |

This project has no connection with Microsoft.
