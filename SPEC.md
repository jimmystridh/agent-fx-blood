# agent-fx-blood: a Blood-native agent library

Status: draft 14, 2026-12-25. M0 to M10 are built. GitHub, BigQuery, tracing, metrics, log export and several providers wait for keys, accounts and decisions (section 9). The packages are called `agent`. Checked against Blood 0.0.19 on macOS arm64 and Linux.

**New since draft 11:** Cosmos DB and Firestore, for conversations (5.8) and as vector stores (4.20), logs over OpenTelemetry (5.9), and push notifications for A2A (5.11).

## 1. Goal

A Blood library for running AI agents on a server, used by colleagues as an internal tool. The first program built on it is one Cloud Run service that:

- accepts a message over HTTP and streams the answer back as it is written
- calls tools written in Blood and tools from MCP servers
- remembers conversations
- runs multi-step workflows that resume after a failure or a deployment
- survives a crash in any single tool or agent
- can be used by other programs over A2A, AG-UI, MCP and OpenAI's API
- asks its user before it changes something

**Not goals:** compatibility with Microsoft Agent Framework's Python or .NET API ([what it has and this doesn't](docs/agent-framework.md)), customer-facing production use, or loading plugins at runtime.

## 2. Decisions

| # | Decision | Why |
|---|---|---|
| D1 | Each run gets its own worker process | A Blood trap (such as an out-of-bounds index) ends the whole process, even from a forked task. A process is the only boundary that contains it. |
| D2 | Tools are Blood services, turned into tools by `@derive(agent.Tools)` | Blood has no trait objects and can't store closures. Services can do I/O, hold state and be replaced in tests. |
| D3 | Workflows are ordinary code with saved steps. Graphs are built on top of that, and their messages are text. | Typed messages in a graph would need one fixed enum for all of them. Saved steps need only `std.Json` on each result, and give resume for free. |
| D4 | All network traffic, in and out, goes through a Caddy container next to the server (the gateway) | Out: Blood's TLS is unaudited and labelled not for production. In: Blood's HTTP server accepts 32 headers of 8 KB in total, and Cloud Run answered 431 to signed-in browsers. The gateway drops headers the server doesn't need. |
| D5 | Identity-Aware Proxy (IAP) signs users in with their Google accounts and an allowlist, and the server checks IAP's signed token on every request | Nothing to build for sign-in. Google says apps must verify the token, in case IAP is switched off or bypassed. |
| D6 | On Cloud Run, all state is in Postgres (Cloud SQL). It can also be in Firestore or Cosmos DB, and a server that runs alone can use one SQLite file. | Cloud Run's disk is memory that disappears with the instance, and requests can reach any instance. |
| D7 | A run belongs to one instance at a time, through a lease with a counter | An instance can vanish at any moment. The counter stops one that lost a run from writing to it later. |
| D8 | The set of agents and tools is fixed at compile time | Follows from D2. MCP tools are the exception: they are found at runtime and called by name. |
| D9 | A tool that is marked `needs_approval` runs only after its user has approved that call. A run that waits for this has no process, and holds nothing but its rows in the database. | What a model reads can mislead it, so a person has to see what it's about to change. People may take days to answer, and deployments come in between. |
| D10 | Blood is pinned to 0.0.19, with Clang 19 on Linux | There is no compatibility promise before 1.0. Clang 16 is documented as enough, but failed on generated code. |

## 3. Architecture

```text
 colleagues --HTTPS--> IAP (Google sign-in, allowlist)
                        |
 +--- Cloud Run instance (1 to 3) -------------------------------+
 |  [ gateway ] Caddy: drops surplus headers                     |
 |     |                                                         |
 |  [ server ]  Blood: HTTP + SSE, leases, traces                |
 |     |  JSON lines over stdin/stdout, one worker per run       |
 |  [ worker ] ...  agent loop, tools, MCP servers as children   |
 |     |                                                         |
 |  [ gateway ] Caddy: audited TLS, fixed list of sites  --> model APIs, IAP's keys
 |  [ cloud-sql-proxy ]                                  --> Postgres
 +---------------------------------------------------------------+
```

Containers in an instance reach each other on `localhost`. The server listens only on `localhost`, so nothing reaches it except through the gateway. Server and worker are the same binary, started again with a `worker` argument.

### Packages

| Package | Contents | Depends on |
|---|---|---|
| `agent` | messages, `Model`, `Toolbox`, the tools derive, the loop, labels, workflow steps, programs that agents write, test doubles | `agent.code` |
| `agent.code` | Runs programs in a part of Python, which can only calculate, print and call the tools they're given | `decimal`, `regex` |
| `agent.models` | The model providers, embeddings and files kept at a provider; tokens from Google, Entra, Azure or AWS, or keys added by the gateway | `agent`, `http` |
| `agent.mcp` | MCP client over HTTP and stdio | `agent`, `http` |
| `agent.files` | Agents, workflows and skills in files, and tools for the files of one folder | `agent`, `yaml` |
| `agent.reach` | What workflows in files may reach outside of the program | `agent.files`, `agent.mcp`, `http` |
| `agent.sandbox` | Commands, code and scripts behind walls | `agent`, `agent.files` |
| `agent.claude_code` | Claude Code as an agent | `agent` |
| `agent.items` | Texts that are kept under names in Cosmos DB or Firestore, and changed together or not at all | `agent.models`, `http` |
| `agent.vectors` | Records that are found by meaning, words and fields | `agent`, `agent.models`, `agent.items`, `sql` |
| `agent.eval` | Evaluation | `agent` |
| `agent.server` | HTTP API, chat page, sign-in, workers, leases, tracing, Telegram | `agent`, `agent.models`, `agent.items`, `agent.reach`, `sql.pg`, `sql.sqlite`, `tls` (signature check only), `otel` |

`agent` has no network access, so the core can be tested without any host services. It does need `.Scheduler`, to call tools side by side.

Every public name is in the namespace of its own package: a layer for `agent.Model` is called `agent.models.Gemini`, not `agent.Model.Gemini`. Other projects can only fetch packages from Git that keep to this and declare all the access they need. This workspace doesn't enforce either rule, so a test does (`tests/package_tests.py`).

## 4. Library API

Items marked **built** are in `pkg/` with tests. Items marked **proven** passed a test in `prototypes/`. Other sketches show intent.

### 4.1 Messages (**built**)

```blood
pub enum Part {
    Text { text: str }
    ToolCall { id: str, name: str, args: str }
    ToolResult { id: str, content: str, is_error: bool }
    /// Provider data that must be sent back unchanged, such as signed reasoning.
    Opaque { provider: str, json: str }
    File { id: str, name: str, media_type: str, data: str }
    Sources { links: Vec<Link>, marks: Vec<Mark>, suggestions: str }
    /// A summary of what the model was thinking.
    Thought { text: str }
    /// Code that the provider ran for the model, and what it printed.
    Code { language: str, code: str, output: str, failed: bool }
    /// A tool that the provider used itself, such as one of an MCP server.
    Used { name: str, args: str, output: str, failed: bool }
}
pub enum Role { user, assistant, tool }
pub struct Message { role: Role, parts: Vec<Part> }
```

A test pins the stored JSON form, because old conversations must stay readable. `Opaque` is dropped, with a trace event, when a conversation moves to another provider.

### 4.2 Model (**built**)

```blood
pub shareable service Model { fn reply(request: Request) -> Reply fails { ModelFailure } }
pub struct ModelFailure { error: ModelError, text_sent: bool = false }
pub enum ModelError {
    RateLimited { retry_after_ms: Option<u64> }, Overloaded, Timeout, Transport { why: str },
    ContextTooLong, Refused { why: str }, Auth, UnknownModel, BadRequest { why: str }
}
```

A provider layer emits `Event.TextDelta` while text arrives, then returns the whole reply. A callback parameter didn't work: in a shared service, Blood refuses closures that capture anything, so middleware couldn't wrap one. `text_sent` tells the retry layer whether the user has already seen part of the answer.

`agent.models.Embeddings` turns texts into vectors, with Google's models or any server in OpenAI's format.

### 4.3 Tools (**built**)

```blood
@derive(std.Json, agent.Schema)
pub struct Place {
    /// City name, "Oslo" for example.
    city: str
    country: Option<str> = .None
}

@derive(agent.Tools)
pub shareable service Weather {
    /// Current temperature in a place.
    @agent.tool(safe_to_retry: true)
    fn current(place: Place, unit: Option<Unit>) -> str fails { agent.ToolError }
}
```

The derive generates `layer Weather.Tools: agent.Toolbox`, with a name, description (from the doc comment), JSON Schema and argument decoding for each operation. Toolboxes stack: `provide { Weather.Live, agent.Toolbox.Empty, Weather.Tools, Math.Tools }`.

- Parameters can be text, numbers, booleans, `Vec`, `Option`, plain enums and structs. Field comments become descriptions the model can read.
- The service must be `shareable`, because parallel agents share one toolbox. Its layers can't hold a `sql.Db`, which Blood doesn't allow to be shared.
- Tools may fail only with `agent.ToolError`, so the author chooses what the model sees. The failure goes back as an error result and doesn't end the run.
- These mistakes are compile errors: a tool without a doc comment, any other failure type, a parameter type without a schema, an enum that carries data, and a type that contains itself.
- Duplicate tool names are refused before the model is asked.
- `@agent.tool(needs_approval: true)` marks tools that a person has to approve (section 4.15).
- `@agent.tool(safe_to_retry: true)` marks tools that may run again after an interruption. The default is not safe (section 6).
- Tools learn who the user is from the `Caller` that the application passes to their layer (section 4.6).

### 4.4 The loop (**built**)

```blood
pub fn run(config: Config, history: [Message], input: str) -> Outcome
    needs { Model, Toolbox, Events } fails { RunError }
```

It calls the model, runs the requested tools, and repeats until there are no tool calls or a limit is reached. A tool call that the output limit cut off is never run. Tool calls marked `safe_to_retry` that follow each other in one turn run at the same time. Any other call runs alone and in the model's order, and starts only after the server has confirmed that it saved the call (`Events.commit`). A tool that must not run twice therefore never runs without a record of it.

When a user continues a run, it gets a new budget of turns. If they ask something else instead, the model is told what came of the calls that the run had begun, and of those that its program had made.

The toolbox is asked for its tools before every turn, so a layer can add or remove some while the run goes on.

**Tools of the program that asks:** `Toolbox.OfCaller(tools)` offers tools that only the caller can run. When the model calls one, the other calls of that turn are run, and the run ends with `Stop.LeftToCaller` and an event `ToolLeft` for each call that is left. The conversation goes on when a message with the results is added. If the user says something else instead, the model is told that the call was never done.

`ask_for<T>` (section 4.7) asks for an answer that follows the JSON Schema of `T`, in the format of whichever provider is in use.

### 4.5 Middleware (**built**)

Middleware is a forwarding layer over `Model`, `Toolbox` or the server's `Agents`, with no separate API. A layer over `Agents` surrounds whole runs and can refuse one with `NotAllowed`; `apps/testbed` has an example. These come with the library:

- `Model.Retry(policy)` asks again after temporary failures.
- `Model.Fallback(models)` asks the next model when one is missing, blocked or overloaded, or refuses. The rest of the run stays with the model that answered. All must share one API.
- `Toolbox.Allow(names)` and `Toolbox.Without(names)` offer only some of the tools.
- `Toolbox.AtMost(name, calls)` limits how often a tool can be used in a run. The tool stays in the list, and further calls get an error that tells the model to do without it. Tools of the program that asks aren't counted.

Neither of the first two asks again once text has reached the user, so nobody sees an answer twice.

### 4.6 Agents (**built**)

The application lists its agents in one layer, in the same way an `http.App` lists its routes:

```blood
pub shareable service Agents {
    fn list() -> Vec<AgentInfo>
    fn run(name: str, caller: Caller, history: Vec<agent.Message>, progress: agent.Progress) -> agent.Outcome fails { agent.RunError }
}
```

- `run` picks a toolbox by name and calls `agent.resume(config, history, progress)`. An unknown name fails with `UnknownAgent`.
- `caller` is the signed-in user. `apps/testbed` shows a tool that uses it.
- `progress` says what an interrupted run had already done. It is empty for a new run.
- `list` gives each agent a name and a line about what it is for, which the chat page shows.

`apps/assistant` is the deployed example. Choosing a toolbox at runtime, and parallel agents that each see only their own tools, are both **proven**.

### 4.7 Workflows (**built**)

This is the `Research` agent in `apps/assistant`, slightly shortened:

```blood
provide { agent.Steps.Of(progress), agent.Toolbox.Empty, agent.models.ClaudeOnGoogle(claude) } {
    let plan: Plan = agent.ask_for("plan", planner, question)?
    let found = provide { agent.models.OpenAiChat(gemini), agent.mcp.Tools(docs) } {
        agent.ask_each("look-up", researcher, plan.questions)
    }
    agent.resume(writer_with(notes(plan.questions, found)), history, progress)?
}
```

| Function | Does |
|---|---|
| `step(name, work)` | Runs any code once per run and saves its result as JSON |
| `ask(name, config, input)` | Lets an agent work on something outside the conversation |
| `ask_for<T>(name, config, input)` | The same, but the answer is a value of type `T`. The model is asked once more if its answer can't be read as one. |
| `ask_each(name, config, inputs)` | Asks about every input, up to 8 at a time. One that fails doesn't stop the others. |

- A resumed run reads saved results and continues from the first missing one. An agent that was interrupted **inside** a step goes on from its last message or tool call.
- `agent.step_once(name, what, work)` is for work that mustn't be done twice, such as a payment. If it was interrupted, nobody knows whether it was done, so a person decides whether to do it now.
- Names must be unique within a run. A repeated name fails the run.
- After changing what a step does, change its name, or resumed runs will reuse the old result. This matters on every deployment, because runs can resume on the new version.
- The last part, `agent.resume`, is the answer in the conversation, and is streamed to the user. What happens in steps is sent as `step.*` events.
- Each part can use its own model and tools. In `Research`, Claude plans and writes, and Gemini looks things up.

**Graphs** are for workflows that are easier to draw than to write:

```blood
let review = agent.Graph { start: "write", edges: [
    agent.Edge { from: "write", to: "check" },
    agent.Edge { from: "check", to: "write", when: "again" },
    agent.Edge { from: "check", to: "publish", when: "good" },
] }
provide { MyNodes.Live } { agent.run_graph(review, question)? }
```

- `Nodes.visit` does the work of a node and returns a text, and a choice that decides which edges to follow. It is one service, since Blood can't store functions in a graph.
- Nodes on separate branches run side by side. A node in `joins` waits for all that lead to it. If one of them never sends it anything, the run fails and says which node waited.
- Every visit is a saved step, also when the graph goes in circles. `most_visits` stops one that never ends.
- `Graph.chain` and `Graph.side_by_side` build the common ones. A node can run another graph with a `prefix`.
- `problem` finds mistakes, such as a node that nothing leads to, and `mermaid` draws the graph as text. A misspelt name in `to` is a node of its own, so it's up to `visit` to refuse names it doesn't know.

**Starting over:** a run can be continued from any of its finished steps instead of from where it ended. That step and everything that began or was said after it are deleted.

### 4.8 MCP client (**built**)

`agent.mcp.Tools(server)` puts the tools of an MCP server next to those of the toolbox below it.

- **Reach:** `.Address` for a server over HTTP, or `.Program` for one started as a child process. HTTP is plain, to the gateway, which handles TLS and adds the key. The worker never sees it.
- **Versions:** `2026-07-28`, which has no handshake, and the older ones back to `2024-11-05`. The client finds out which one a server speaks, and notices when an update changes it.
- Tool names get the server's name as a prefix. `only` limits which tools are offered: GitHub's 23 read-only tools would add 64 KB to every model request.
- Tools that the server marks as read-only count as `safe_to_retry`. The others need the user's approval, unless `approval` says otherwise. The mark is only what the server says about itself, so use `Always` for one you don't trust.
- The list of tools is kept for an hour in a file, so most runs start without asking the server.
- If a server can't be reached, the run goes on without its tools.
- With `with_prompts`, each of the server's prompts becomes a tool that returns its text. With `with_resources`, one tool lists the resources and another reads them. Both are off by default, because they take up room in every request.
- Sampling is left out: MCP deprecated it in version `2026-07-28`.
- Results over 50,000 bytes are cut, and the model is told. The model reads every result again in each later turn, so this limit decides most of what a question costs. `Research` uses 12,000.
- The model reads a result's text. The structured content takes its place where that says more: if there is no text, or if Python's SDK has wrapped a list or a number for a server.
- A child process gets only the environment it is given, and is stopped with the run.

**Servers in `apps/assistant`:**

| Server | Gives agents | Key | State |
|---|---|---|---|
| [Microsoft Learn](https://learn.microsoft.com/en-us/training/support/mcp) | Microsoft's documentation | none | **On.** The search phrases that a model writes go to Microsoft's public server. |
| [GitHub](https://github.com/github/github-mcp-server), hosted by GitHub | Code, issues and pull requests, read-only | A token, added by the gateway | Built in, off until there is a token |
| [MCP Toolbox](https://github.com/googleapis/mcp-toolbox) for BigQuery | Fixed, parameterised queries | The service account | Built in, off until someone decides which data to offer |

Don't use MCP Toolbox's ready-made (`--prebuilt`) SQL tools: they let the model write any SQL, and Google warns that they aren't secure enough for agents that serve users.

Each server acts as itself, not as the user. Everyone on the allowlist can therefore see all the repositories and datasets it can reach, so give it only what they may all see.

### 4.9 Model APIs

| Layer | Notes |
|---|---|
| `agent.models.Gemini(url)` | Gemini's own API, for web search, running code and recordings. |
| `agent.models.OpenAiChat(url)` | Chat Completions, for Ollama, vLLM and others. |
| `agent.models.OpenAiResponses(url)` | OpenAI or Azure. We keep the history, so storage at the provider is off, and every output item goes back exactly as it came. |
| `agent.models.ClaudeOnGoogle(models_url)` | Claude through Google Cloud, with the same Google token as Gemini. |
| `agent.models.Claude(url)` | Claude on Anthropic's own API. The gateway adds the key. |
| `agent.models.Bedrock(url, region)` | Any model on Amazon Bedrock, through its Converse API. Requests are signed (SigV4) with a fixed key, or with one that AWS gives in exchange for the service account's Google identity (`AwsKeys.FromGoogle`). |
| `agent.models.Mistral(url)` | Mistral's own API. |
| `agent.models.Foundry(project)` | The models that are deployed in a Microsoft Foundry project. `FoundryAgent` and `FoundryHostedAgent` ask an agent that was made there, or runs there. |

What a provider needs back but nobody else can read, such as signed reasoning, is kept as `Opaque` with the provider's name. Other providers' parts are left out of a request, so a conversation can change model halfway.

[Azure takes at most 1,024 characters](https://learn.microsoft.com/azure/foundry/openai/how-to/function-calling) about a tool. In both of OpenAI's formats, a longer description is therefore cut, and the instructions have all of it.

How each was tested:

| | Stand-in checked against the provider's published types | Real model |
|---|---|---|
| Gemini on Google Cloud | recorded streams | yes |
| Claude on Google Cloud | yes, and recorded streams | yes, `claude-opus-5-5` and `claude-sonnet-5-5` |
| Gemini to Claude and back in one conversation | | yes |
| Claude on Anthropic's API | yes | no key |
| OpenAI Responses | yes | no key |
| Azure with Entra, including the token exchange and managed identities | yes | no app registration |
| Bedrock | yes, with frames and signatures from AWS's own library | no account |
| Mistral | yes | no key |
| Foundry | yes | no project |

**Gemini** is used through its own API (`streamGenerateContent`) on Google Cloud's endpoint in the EU (`aiplatform.eu.rep.googleapis.com`, location `eu`), as `gemini-3.8-flash`:

- It signs in with the service account's own token from Google's metadata server, so there is no API key.
- Tool calls carry a signature in `thoughtSignature`. It is kept as `Opaque` and sent back. Without it, the next request fails with 400. Calls that another model made are sent with the value that Google has for calls without one.

**Claude** is used through the same EU endpoint. The assistant asks for `claude-opus-5-6` and `claude-sonnet-5-6`, and falls back to `claude-opus-5-5` and `claude-sonnet-5-5`:

- Each model has to be enabled once per project on its page in Google's Model Garden, where someone accepts the terms. Until then Google answers 404.
- `claude-opus-5-6` also needs data sharing with Anthropic: `dataSharingEnabledProvider` in the model's `PublisherModelConfig`, for each location. Until then Google answers 403.
- When a model refuses a question, its stand-in is asked.
- Claude ties its reasoning to the conversation, and may refuse a request if a deployment has changed the agent's instructions or tools since. Requests therefore ask for old reasoning to be dropped in that case. Google Cloud accepts this setting only if the beta name is sent as a header.
- The instructions and earlier messages are cached by the provider. `cached_input_tokens` in the usage shows how much.

**Entra tokens for Azure models** need no stored secret:

1. The server asks Google's metadata server for an ID token with audience `api://AzureADTokenExchange`.
2. It sends that as `client_assertion` to `login.microsoftonline.com/{tenant}/oauth2/v2.0/token`, and gets an Entra access token.
3. The Entra app has a federated credential with issuer `https://accounts.google.com` and the service account's numeric ID as subject.

Each worker fetches its own token when it first needs one, and renews it two minutes before it expires.

### 4.10 Files and web search (**built**)

- `Part.File` holds an image, a PDF or a text in base64. Every model layer sends images and PDFs in its provider's format, and texts as text. Events are saved without the contents, which are stored once for each conversation.
- `Config.web_search` lets the provider search the web while it answers. It works with Gemini and, tested only against a stand-in, with OpenAI's Responses. Gemini uses Web Grounding for Enterprise, which Google says doesn't log customer data. Claude's search on Google Cloud needs the organisation's permission, so it isn't used.
- The pages come back as `Part.Sources`, with the places in the text that they support. Google requires its search suggestions to be shown as they are. They are HTML from outside, so they get a page of their own in a sandboxed frame.
- `Config.cites_files` asks for the places in the user's files that an answer relies on. They come back as `Sources` too, with the page and the passage, which the chat page shows. Claude and OpenAI do this.
- `Config.remote` offers tools that the provider runs: search in documents that are kept there (`FileSearch`), drawing (`DrawPictures`) and MCP servers that the provider calls (`Mcp`). OpenAI has all three and Anthropic the last. At OpenAI, a person can approve each call to such a server. A model layer fails a request for something that its provider doesn't have.
- `Toolbox.OfComputer` offers a computer to a model, in the form that OpenAI's models know. The program supplies the computer, as a service that takes pictures of the screen and does what the model asks for.
- `agent.models.KeepingFiles(above_bytes)` sends large files to the provider once and refers to them after that. OpenAI deletes them after a time that you choose, and a file is sent again before that, or if it turns out to be gone. Anthropic keeps them until the program deletes them.

### 4.11 Long conversations (**built**)

When the text of a conversation has grown beyond `Config.shorten_above` (100,000 tokens, by a rough count of four bytes each), the model summarises all but its latest part, and the summary is saved as an event. The model sees the summary from then on; the user still sees everything. Files stay with the summary and don't count, since the user may ask about them again. So does who has the conversation (section 4.12).

### 4.12 Several agents (**built**)

- `agent.team` runs one agent that may hand the conversation over to a colleague, through a tool that `Toolbox.HandOver` adds. The one who took over answers the next question too.
- `agent.discuss` lets agents take turns, in saved steps, with a function that decides who speaks next.
- `agent.manage` gives a question to a manager. It makes a plan, hands out tasks to colleagues, up to four at a time, looks at the results after each round, and makes a new plan if it gets stuck. With a `prefix`, one run can have several managers. `Project team` in `apps/assistant` uses it.
- `Toolbox.Agent(name, about, config)` offers an agent as a tool to another. Its answer is the result of the call. What it does on the way isn't saved or shown, only which models it asked and how much they used. An interrupted call starts again if all its tools are safe to retry.

### 4.13 Evaluation (**built**)

`agent.eval.evaluate` asks an agent a list of questions, with files or earlier messages if a case has them, each several times, and checks every answer: words it must or mustn't have, tools it must or mustn't use and with what arguments, time and tokens, and anything else through another model as the judge. The judge gives its reason before its decision. The assistant's own cases are in `evals/assistant.json`.

### 4.14 Agents, workflows and skills in files (**built**)

`agent.files` reads agents and workflows in Agent Framework's YAML formats, and skills in the format of [Agent Skills](https://agentskills.io). [docs/files.md](docs/files.md) describes all three. What can't be followed is refused, never ignored. Workflows run as saved steps, like those in code, and reach only the addresses that the program allows.

### 4.15 Approval by a person (**built**)

```blood
/// Sends a letter.
@agent.tool(needs_approval: true)
fn send(to: str, text: str) -> str fails { agent.ToolError }
```

- The user sees the tool's name and exactly the arguments it will get, and approves or declines, with a note if they like. They can also approve the tool for the rest of the conversation. If they write something else instead, that counts as no.
- The loop asks about all such calls of a turn at once, before it runs any of them. A call that isn't approved gets an error result that says why, and the model goes on. A note that came with an approval is added to the result.
- An approval is for one call: its ID, in one message of one run. It is saved before the tool starts. After an interruption the run asks again only about what is still open, and keeps to what was decided even if the tool has stopped needing approval by then.
- `Toolbox.AskFirst(names)` marks tools of the toolboxes below it. An agent there that could use one of them by itself then needs approval too.
- In a workflow, `agent.approve(name, what)` is a step that waits for a yes or no. The answer is for that exact text. If a resumed run puts together another one, the user is asked again, so build it from the results of saved steps.
- `agent.ask_person<T>(name, question)` waits for more than a yes: the user fills in a form with the fields of `T`. With `Config.asks_user`, a model can ask such questions itself. The chat page, A2A, AG-UI, MCP and Telegram can show the form. OpenAI's API can't, so those questions are declined there.
- An agent that is a tool of another doesn't get tools that need approval, since its call can't be put aside. In a step of a workflow it does.
- `Events.decide` is where a program asks its user. `Events.Ignore` and `Events.Record` decline everything, and `Events.ApproveAll` is for programs whose tools are safe to leave alone.

**On the server:** a run that has nothing left to do but wait is put aside after 1.5 seconds. Its status becomes `waiting`, its worker is stopped, and its place and memory are free. If other steps of a workflow are still open without a sign of life, that takes 30 seconds. An answer puts the run back in the queue, and any instance can take it. Nothing reminds the user, but the list of conversations marks those that wait. They are deleted like all others after 90 days without a new question.

Calls through Chat Completions, and MCP clients that can't show a question, have nobody to ask. Their agents are told so and do without.

**In `apps/assistant`** only `forget`, which deletes a remembered fact, asks. All other tools only read, or save a fact that the user can see and delete.

### 4.16 Labels against prompt injection (**built**)

Whoever writes a web page or a document can hide instructions in it, and a model that reads them may follow them. With `Config.guard`, that can't do harm, whatever the model believes. The idea is Microsoft's [FIDES](https://arxiv.org/abs/2505.23643).

- Every tool result has a label: whether a stranger may have written it, and who may see it. A tool says so with `results`, `secrecy`, `takes_untrusted` and `takes_up_to` in `@agent.tool(…)`, and `Toolbox.Trusting` says it for the tools of an MCP server. What isn't said counts as written by a stranger.
- The model doesn't get to read such a result, only a reference to it. It can pass the reference on to a tool that takes it, have another model without tools read it (`ask_about_hidden`), or read it itself (`read_hidden`). The user sees everything.
- Once the model has read what a stranger may have written, or something secret, calls that could do harm with it need a person's yes. With `asks: false` they are never made.
- Labels are saved with the messages, so they survive restarts and summaries.

This is off by default, since it takes more turns and more questions to the user.

### 4.17 To-do lists, modes and loops (**built**)

- `Config.keeps_todos` gives an agent a to-do list, and reminds it of what is left.
- `Config.modes` are ways of working that it can change between, such as planning before it does anything. Each has its own instructions and tools.
- `Config.until` has it go on when it stops too early: until its to-do list is done, or until another model finds that a condition is met.
- `agent.files.Workspace` offers the files of one folder: listing, reading, searching, writing, replacing and deleting. Links are never followed and paths can't lead out of it. Whatever changes a file needs approval.

### 4.18 Sandboxes (**built**)

`agent.sandbox.Cell` runs a program that can change only one folder and reach no network, with limits on time, memory and output, and without the server's environment variables.

| Walls | Where | How |
|---|---|---|
| `Seatbelt` | macOS | `sandbox-exec` |
| `Bubblewrap` | Linux that lets users make namespaces | `bwrap`, with an empty file system besides the system's folders |
| `Container` | Anywhere with Docker or the like | A new container for each command, without rights and as nobody |

When its time is up, a program is ended with all that it started. **On macOS there is a gap:** a program that is set on it can leave something running, which stays inside of the walls and gets no more processor time than the limit. Seatbelt also doesn't limit memory or the number of processes, so it's for a developer's machine.

`agent.sandbox.Shell`, `agent.sandbox.RunCode` and `agent.sandbox.SkillScripts` turn a cell into tools. **They aren't used on Cloud Run**, where neither bubblewrap nor containers have been tried.

### 4.19 Claude Code as an agent (**built**)

`agent.claude_code.run` starts the `claude` program in a folder and turns what it reports into the same events as any other run. It asks for approval through `Events.decide`, gets the program's own toolbox next to its own tools, and goes on with its own memory of a conversation. It gets only the environment variables that it's given. It needs Claude Code on the machine and an account for it.

### 4.20 Vector stores (**built**)

`agent.vectors.Vectors` keeps records with a text, fields and a vector. `InMemory`, `InFile(path)`, `InPostgres(config)`, `InCosmos(at, length)` and `InFirestore(at)` find the same things in the same order: the tests compare them.

- `Filter` compares fields and combines conditions. `Query` looks for the nearest vectors, for words, or for both, which are then merged by rank.
- `keep` and `find` get the vectors from `Embeddings`. `agent.vectors.Records(shelf)` lets a model search, and change records if it may, with approval. `Shelf.context` adds what fits a question to an agent's instructions instead.
- Postgres needs no extension. It compares one bit for each number first, and the numbers themselves for the nearest 200 or more. A file or memory is searched from end to end, so they are for thousands of records and not for millions.
- In Cosmos DB, `set_up_cosmos` makes the container, and all its vectors have the same length. It gets `at.throughput` request units a second, which should be more than the default of 400 for more than a few hundred records. Up to a hundred records at a time are kept together or not at all, and so in Firestore.
- Firestore finds the 200 nearest itself, or as many as are asked for, up to 1,000, and the filter is applied to those. If too few are left, it reads the whole collection, so a filter that fits little costs time and money. A search for words reads the words of every record that has one of them. Vectors have at most 2,048 numbers. It needs one index, here for 768 numbers:

```sh
gcloud firestore indexes composite create --collection-group=vectors --query-scope=COLLECTION \
  --field-config=order=ASCENDING,field-path=part \
  --field-config=field-path=vector,vector-config='{"dimension":"768","flat":"{}"}'
```

### 4.21 Programs that agents write (**built**)

An agent that has to look at thirty documents would ask for them one by one and read all of each. With `Config.programs`, it can write a Python program that goes through them, and reads only what that prints. Agent Framework calls this CodeAct.

```blood
config.programs = .Some(agent.Programs {})
```

This adds the tool `run_program`. Its description lists the agent's other tools as Python functions, with the types of their arguments and, if an MCP server tells, of their results.

- **No computer beneath.** `agent.code` is an interpreter of our own, written in Blood, inside the worker. A program can't reach files, the network, the clock or the process, because there are no functions for that. It can only calculate, print and call tools.
- **What programs can't call:** tools that a person has to approve or that may be used only a number of times, those of the program that asked, handing over, and the agent's own such as to-do lists. The agent calls those itself. `Programs.tools` narrows it further.
- **Calls are steps.** Each call of a program is an ordinary tool call in the step `program/CALL`, so it's saved, traced and shown on the page like any other. Calls that don't wait for each other are made side by side.
- **When a call is waited for.** All calls in one statement are made together, so `[bill(n) for n in names]` asks for every bill at once. At the end of the statement each has its answer, or the statement fails with the error of the first that failed. A program that uses `await` decides for itself when to wait, as in Python.
- **Interruptions.** A program that is interrupted starts over, but gets the saved results of the calls that it had made. It has no clock unless it's given the time at which the run began, and its random numbers are always the same, so it does the same again. If it would make other calls than before, or fewer, it's stopped, and so it is after a call that may or may not have been made. The agent is told.
- **Labels.** With a `Guard`, what a program prints has the labels of everything it has read, also when it fails, and its calls follow the same rules as the agent's own. A program can't ask the user, so what would need that is refused.
- **Remarks.** A tool may write a line after its JSON, such as how to get the rest. The program gets the JSON, and the agent gets the line.
- **Limits:** 200 calls, 200 million steps, 32 MB and 30,000 bytes of output, unless `Programs` says otherwise. The assistant allows 16 MB, since many programs may run at once in one container. Each call has the time limit of any other tool.

**What there is of Python:** functions, closures, generators, comprehensions, exceptions, `with`, f-strings, `async`, and most of `math`, `statistics`, `decimal`, `json`, `re`, `datetime`, `collections`, `itertools`, `functools`, `string`, `random`, `textwrap`, `calendar`, `heapq` and `bisect`. **What there isn't:** classes, `match`, bytes, whole numbers over 64 bits, and packages. A program that needs one of those fails with a message that says so. `tests/python` holds 364 programs that have to do the same as in Python 3.14.

**What differs from Python:** a large whole number in JSON becomes a `Decimal`, sets keep their order, `sleep` passes no time but moves the program's own clock, and a generator that isn't read to its end doesn't run its `finally`. A program can be 200,000 bytes long.

**Nothing in it is free.** Every step, every piece of text that is copied and every try of a regular expression counts towards the 200 million steps, and all that a program holds counts towards its memory. That's why regular expressions, decimals and dates are the interpreter's own: a program can't make one of them run for long or overflow.

**When it helps** (four tasks with many steps, asked twice each, on Google Cloud, all answered right with and without programs):

| | Without | With |
|---|---|---|
| Tokens, Gemini | 74,600 | 36,800 |
| Tokens, Claude Sonnet | 93,900 | 35,900 |

Answers often come sooner, but not always: searches in a loop run one after the other. An ordinary question costs 300 to 500 tokens more for each time the model is asked, because of the longer description. The assistant's chat agents have programs. Those in files have them if they name the function `run_program`.

## 5. Server

### 5.1 Cloud Run settings

These are in `deploy/service.yaml`. `deploy/deploy.sh` builds, pushes and deploys.

| Setting | Value | Why |
|---|---|---|
| Project and region | From `deploy/settings.env`; `europe-north2` in the tests below | Stockholm, next to the database |
| Image | `linux/amd64` | Required by Cloud Run |
| Billing | Instance-based | Runs continue after a browser disconnects, so the CPU must stay on |
| Instances | 1 to 3 | At least one must be running to pick up interrupted runs. The small database allows 25 connections. |
| Server container | 1 CPU, 1 GiB | Eight people sending 9 MB files at once need 453 MB. The image sets three limits for the C library's allocator, without which the same test ran out of memory. Raise it if an MCP server is ever started as a child process. |
| Gateway and database proxy | 0.2 CPU, 256 MiB each | |
| Concurrency | 80 requests | More than the 50 active runs, to leave room for reconnects |
| Request timeout | 20 min | Must be longer than the 15-minute run limit. The default is 5. |
| Access | IAP on the service, no load balancer | Generally available since March 2026 |
| Health path | `/health` | Cloud Run reserves some paths ending in `z` |
| Database | Cloud SQL Postgres 17, `db-f1-micro` | Google gives no uptime promise for this size. Change it before colleagues depend on the service. |

### 5.2 Sign-in

Access is a list of people or a Google group with the role "IAP-secured Web App User". The server reads `x-goog-iap-jwt-assertion` and checks the ES256 signature, issuer, expiry and audience (`/projects/{number}/locations/{region}/services/{name}`). This is **proven** in Blood. The user's ID is the `sub` claim; email is only for display.

- Google's public keys are cached, and fetched again when an unknown key ID appears, at most once a minute.
- The unsigned `X-Goog-Authenticated-User-*` headers are ignored.
- For local development, `DEV_USER` replaces the check. The server refuses to start with it on Cloud Run (when `K_SERVICE` is set).
- The gateway removes cookies and `Authorization` before the server sees a request.

### 5.3 HTTP API

| Request | Result |
|---|---|
| `GET /` | The chat page (section 5.10) |
| `GET /v1/me` | The signed-in user and the agents |
| `GET /v1/sessions` | The user's conversations, latest first |
| `POST /v1/sessions` | New session ID |
| `GET /v1/sessions/{id}` | Session with its messages |
| `GET /v1/sessions/{id}/runs?before=RUN` | Its latest runs with their events, about 4 MB at a time, to show them again. `earlier` says whether there are more, and `before` asks for those before a run. |
| `DELETE /v1/sessions/{id}` | Delete the conversation and its files at once |
| `POST /v1/sessions/{id}/runs` with `{agent, input, files}` | SSE stream of the run |
| `GET /v1/files/{id}` | A file that was sent |
| `POST /v1/runs/{id}/messages` | Say something more while the run goes on. The model reads it before its next turn. 409 if the run is over. |
| `GET /v1/runs/{id}/suggestions` | Google's search suggestions, as a page for a sandboxed frame |
| `GET /v1/runs/{id}/events?after=N` | Reconnect to a run, on any instance |
| `POST /v1/runs/{id}/resume` | Continue a failed or cancelled run, if it is the latest one. With `{"from_step": NAME}`, start any finished run over from that step. SSE stream. |
| `POST /v1/runs/{id}/decisions` with `{"decisions": [{approval, approved, note, always}]}` | Approve or decline what the run asked. `approval` is the number of the `approval.asked` event. All of the decisions count, or none: 409 if one of them isn't open any more. |
| `DELETE /v1/runs/{id}` | Cancel: at once on the instance that has the run, and within 5 seconds through another |
| `GET /v1/facts`, `DELETE /v1/facts/{id}` | What the user asked it to remember |
| `GET /v1/documents`, `POST /v1/documents`, `DELETE /v1/documents/{id}` | The user's documents |
| `POST /a2a/{agent}`, `GET /a2a/{agent}/.well-known/agent-card.json` | A2A (section 5.11) |
| `POST /ag-ui/{agent}` | AG-UI |
| `POST /mcp` | MCP |
| `GET /v1/models`, `POST /v1/chat/completions` | OpenAI's Chat Completions |
| `POST /v1/responses`, `GET /v1/responses/{id}`, `POST /v1/responses/{id}/cancel` | OpenAI's Responses |
| `GET /health` | Liveness |

- A session belongs to one user. Other users get 404.
- A session has one active run at a time. A second one gets 409, enforced by a unique index.
- Closing the browser does not cancel a run.
- `POST` requests must be `application/json`, which stops other sites from sending them with the user's sign-in.

### 5.4 Events

`message`, `run.started`, `turn.restarted`, `text.delta`, `text.saved`, `tool.started`, `tool.finished`, `usage`, `run.finished`, and `run.stopped` for an ending that was undone by continuing. Steps send `step.started`, `step.finished` and `step.failed`, and what happens inside one is sent as `step.message`, `step.tool.started` and so on, with the step's name. Workers send the same events to the server as JSON lines.

`approval.asked` and `approval.given` are a question to the user and its answer. `run.waiting` ends the stream of a run that was put aside, with all that is open in `approvals`. Once the run goes on, that event is renamed to `run.continued`, so whoever asks for `events?after=` its number gets the rest.

`thought.delta` is a piece of the model's reasoning, `tool.left` a call that the program that asked has to do, and `state` what an AG-UI page shows after the agent has changed it.

- Every event is saved before it is forwarded, except text. Text is forwarded at once without an ID, and saved in batches every 500 ms.
- `text.saved` carries the ID of a saved batch. After a lost connection, the client drops text that never got an ID and asks for everything after the last ID.
- A viewer who is behind gets at most 64 KiB at a time. One that nothing is read for during a minute is dropped, and so are viewers of a deleted conversation.
- The instance that runs an agent streams it live. Any other instance reads Postgres every 500 ms.
- `turn.restarted` tells the client to drop unfinished text, because a resumed run asks the model again.
- `Opaque` parts are never sent to clients.

### 5.5 Run ownership (**built**)

```sql
-- claim: succeeds for one instance only
UPDATE runs SET status = 'running', epoch = epoch + 1, lease_until = now() + $1
 WHERE id = $2 AND (status = 'queued' OR (status = 'running' AND lease_until < now()))
RETURNING epoch;

-- append: writes nothing if another instance has taken over
INSERT INTO events(run, seq, body)
SELECT id, $1, $2 FROM runs WHERE id = $3 AND epoch = $4 AND status = 'running' FOR SHARE
ON CONFLICT (run, seq) DO NOTHING;
```

- Leases last 20 seconds and are renewed every 5. Renewal also picks up cancel requests.
- If the run has moved to another instance, this one kills its worker at once.
- If the database doesn't answer, the instance repeats the statement until 2 seconds before its lease ends. Until then no other instance can have the run, and repeating an append changes nothing.
- Each instance looks for queued runs and expired leases every 5 seconds, when it has capacity.

### 5.6 Shutdown

On SIGTERM, Cloud Run allows 10 seconds. The server stops taking requests and lets runs finish for 4 seconds. It then stops the remaining workers, returns their runs to `queued`, disconnects their viewers, and exits. Another instance resumes them. The gateway and the database proxy get the same signal at the same moment, so both wait 6 seconds before they stop.

### 5.7 Limits (defaults, all configurable)

| Limit | Value | When reached |
|---|---|---|
| Active runs per instance | 50 | Run waits as `queued` |
| Queued runs in total | 1,000 | 503 with `Retry-After` |
| Run time | 15 min | Worker killed, run `failed` |
| One tool call | 90 s | Worker killed, error result to the model, new worker |
| A program that an agent wrote | 200 calls, 200 million steps, 16 MB in the assistant and else 32 MB, 30,000 bytes of output | The program fails, and the agent is told |
| New workers after a crash or hang | 3 per run | Run `failed` |
| Model turns per run | 20 | Run `failed` |
| Takeovers per run | 3 | Run `failed` |
| One event line | 1 MiB | Run `failed` |
| Files and messages of runs in progress, per instance | 32 MB | Run waits as `queued`. A run that gets a file it has no room for goes back to the queue. |
| Files in a message, and in a conversation | 5, and 18 MB in base64. Files that never got an answer don't count. | 400 |
| Text in a message, and in a conversation | 256 KiB, and 16 MB | 400 |
| Facts and documents per user | 100 of 500 bytes, and 200 | Refused |
| Text file added as a document | 3 MB, over 1,000 pages. Postgres indexes about 1 MB a second. | 400 |
| Database connections per instance | 3 | Tasks wait |
| Unread events per viewer | 4 MiB | Viewer disconnected; it can reconnect |
| Request with files | 14 MB | 413 |
| Request over A2A, AG-UI or MCP | 100,000 JSON values, since each takes about 60 bytes of memory | 413 |
| Conversation that another program brings along | 1 MiB of text, and 2,000 messages. All of it is checked before any of it is saved. | 413 |
| Tools, state, instructions and metadata that another program brings along | 256 KiB together | 400 |
| Other programs' IDs for conversations, runs and requests | 500 bytes | 400 |
| Other messages from a user | 256 KiB | 413 |

### 5.8 Storage

```sql
CREATE TABLE sessions(id TEXT PRIMARY KEY, owner TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE runs(id TEXT PRIMARY KEY, session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, agent TEXT NOT NULL, owner_email TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued', epoch BIGINT NOT NULL DEFAULT 0, lease_until TIMESTAMPTZ NOT NULL DEFAULT now(), takeovers BIGINT NOT NULL DEFAULT 0,
  cancel BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE UNIQUE INDEX one_unfinished_run ON runs(session) WHERE status IN ('queued', 'running', 'waiting');
CREATE INDEX runs_of_session ON runs(session, created_at);
CREATE INDEX waiting_runs ON runs(lease_until) WHERE status IN ('queued', 'running');
CREATE TABLE events(run TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, seq BIGINT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(run, seq));
```

The Cloud SQL proxy container handles encryption and signs in as the service account, so there is no database password. `body` is text, not `JSONB`, so that events are stored exactly as they were sent. Conversations are deleted 90 days after they were last used (`KEEP_DAYS`; 0 keeps them).

There are also `said` (messages during a run), `decisions` (the user's answers), `allowed` (tools approved for a whole conversation), `files`, `facts`, `documents`, `passages` and `schema_is`. The last holds a hash of the schema: an instance that starts changes the tables only if the hash differs, since even `ADD COLUMN IF NOT EXISTS` locks a whole table and could stop runs of the instance before it.

Facts and documents are kept until the user deletes them.

**Without Postgres:** `DATABASE_FILE=agents.db` keeps everything in one SQLite file instead. All features work, and it passes the same tests, but only one server can use the file. If something else has it when the server starts, it tries again for half a minute. Search in documents looks at words by their beginning, without Postgres's knowledge of Swedish and English. On Cloud Run the server refuses to start like this, since the file would be lost.

**In Firestore or Cosmos DB:** `FIRESTORE_URL` or `COSMOS_URL` takes the place of the Postgres settings. The gateway has a route to each. Everything works, several servers can share the database, and the same tests pass against Google's and Microsoft's own emulators, and against a real Firestore database. **A real Cosmos DB account hasn't been tried.**

| | Firestore | Cosmos DB for NoSQL |
|---|---|---|
| Where | `FIRESTORE_URL`, `FIRESTORE_PROJECT` (or `GOOGLE_CLOUD_PROJECT`), `FIRESTORE_DATABASE` (`(default)`), `FIRESTORE_COLLECTION` (`agent_items`) | `COSMOS_URL`, `COSMOS_DATABASE` (`agents`), `COSMOS_CONTAINER` (`items`) |
| Sign-in | The service account, which needs `roles/datastore.user` | `COSMOS_KEY`, or Entra: a managed identity, or `ENTRA_TENANT` and `ENTRA_CLIENT`. The identity needs the role Cosmos DB Built-in Data Contributor. |
| Has to be there before | The database, in native mode | With Entra also the database and the container, with `/part` as the partition key. With a key, the server makes both. |
| Set it up so | Leave the field `body` out of the indexes, with the command below: nothing looks for it, and it costs with every change | `COSMOS_THROUGHPUT` request units a second, if the account isn't serverless. The default of 400 is for a few runs at once. Strong consistency, or bounded staleness in an account with one region. The server refuses to start with less. |

```sh
gcloud firestore databases create --database=agents --location=europe-north2 --type=firestore-native
gcloud firestore indexes fields update body --collection-group=agent_items --disable-indexes --database=agents
```

- A simple answer makes about 35 calls to the database, most of them one after the other. Keep the database in the server's region: from a laptop 50 ms away, the first words came 1.4 s after the question, and with the emulator next to the server after about 0.2 s.
- Everything of one user is in one part, so that it can be changed together. A run's events are written only if their numbers are free, which keeps an instance that lost the run from adding to it.
- Leases use the clocks of the instances, and not the database's. They may differ by a few seconds.
- An idle server asks twice every five seconds.
- Search in documents looks at words by their beginning, as in a file. A question reads the lists of its words and the 768 bits of each passage in all of the user's documents, but only the passages that fit best.
- Bodies of more than 250,000 bytes are cut into pieces.
- In Cosmos DB, everything of one user can take at most 20 GB, since it's one logical partition.
- Microsoft says that Cosmos DB doesn't sort for programs that don't use its SDK. It isn't clear whether that also holds within one part, as here. If it refuses, the server and the vector store sort themselves, which costs one more request each time.
- After an error that doesn't say whether a change was made, a user's request fails, as with Postgres. A run looks whether it was made.

**Going back to a version from before M7:** it doesn't know the status `waiting`, so conversations that wait would stay locked. End those first, with `UPDATE runs SET status = 'cancelled' WHERE status = 'waiting'`.

**Search in documents** uses Postgres's own text search, on passages of up to 1,400 bytes that carry their heading. Words are matched by their stem in Swedish and English, and long words also by their beginning. PDFs are read once, by Gemini, when they are added.

If `EMBEDDINGS_URL` is set, passages are also found by what they mean, in any language. A background task turns each passage into 768 bits, one for the sign of each number of its embedding, and a question finds those that differ in the fewest bits. That needs no extension and 96 bytes a passage. The results of both searches are merged by rank. With 430,000 passages, the most that one user can have, a search takes 0.2 s on a laptop. If the embedding model is away, the search goes on by words alone.

### 5.9 Traces, metrics and logs (**built**; traces, metrics and log export are off)

One trace per run, with the run's ID as the trace ID. It has spans for the run, each step, each model call and each tool call, named after OpenTelemetry's conventions for generative AI. The server makes them from the workers' events, so a crashed worker still leaves a complete trace. Token counts and the time to the first words are included. Questions, answers, the agent's instructions, the names of its tools, and what went in and out of tools and steps are included only with `TRACES_CONTENT=yes`, each cut at 20,000 bytes, and without files. Leave it off where colleagues expect their conversations to be private.

They are sent as OTLP over HTTP to `TRACES_URL` through the gateway, which has a route for each of:

| Receiver | Needs |
|---|---|
| Datadog EU (`otlp.datadoghq.eu`) | An API key for the gateway |
| Google Cloud Trace | The role `roles/telemetry.tracesWriter`, and a default storage location for the project. Set it before the first trace is sent: otherwise Google may store them in the US, and they can be moved only once, by deleting them. |

A receiver that is slow or down never delays a run: traces that can't be delivered are dropped.

**Metrics** are made from the finished traces and sent to `METRICS_URL`: `gen_ai.client.operation.duration` for models, tools and whole runs, and `gen_ai.client.token.usage`, with the buckets that OpenTelemetry advises. Agent Framework uses the same names. Each request holds only what is new (delta temporality), because Datadog drops running totals without an error. The gateway has a route to Datadog EU.

**Logs** go to standard error, as text or, with `LOG_FORMAT=json`, as one JSON object a line with the severity, the time, the run and its trace. Every run leaves a line with its agent, result, duration and tokens, and a tool that crashed or hung is named. If a run failed, the kind of failure is in it. The reason that the user sees isn't, since it can repeat what was said.

With `LOGS_URL`, the same lines are also sent over OpenTelemetry, as Protobuf, with the run's ID as the trace ID. While the receiver is away or busy, the last 4,096 lines wait. Lines that it refuses are dropped. Standard error says either once. A receiver that needs more than 2.5 s to answer can get lines twice. When a worker crashes, its backtrace is only on standard error. The gateway has a route to Datadog EU, which hasn't been tried. Logs and metrics are signed in like traces (`TRACES_SIGN_IN`), and the gateway keeps that sign-in from Datadog. Google Cloud needs none of this, since Cloud Run's standard error ends up in Cloud Logging by itself.

### 5.10 Chat page (**built**)

Plain HTML, CSS and JavaScript in `pkg/server/web`, without a build step or anything from other sites. `tools/embed_page.py` puts it into the program.

- It lists conversations, shows steps and tool calls as they happen, and lets users open them to see what went in and came out.
- Stopped and failed answers can be continued.
- What an agent wants to do is shown on a card with all the arguments, to approve or decline. Numbers and repeated names that JavaScript would change are shown as they were sent, and characters that turn the direction of text are made visible.
- It follows an answer to its end, unless the reader has scrolled up. Long conversations open at their latest part, with a button for what came before.
- An old conversation is drawn from its events by the same code as a live one, so both look the same.
- Answers are Markdown. The page builds elements and text nodes from it and never parses HTML, so nothing a model writes can become markup. Links must be `http`, `https` or `mailto`.

### 5.11 Other protocols (**built**)

Four translators turn a run's events into another protocol's, so all runs share the same workers, storage and sign-in.

| Protocol | What it reaches | Left out |
|---|---|---|
| A2A 1.0 (JSON-RPC and SSE) | A run is a task, and a `contextId` is a conversation. A message to a running task is added to it. | Listing tasks, files by address |
| AG-UI 1.0 | A thread is a conversation. The first request may bring what was said before. The page may bring tools, which it runs itself, and a state, which the agent changes with the tool `change_state`. | Changes to the state in pieces (`STATE_DELTA`) |
| MCP, with and without a handshake | Each agent is a tool that takes a question and, to go on, a conversation. Steps and tool calls are reported as progress. | Everything but tools |
| OpenAI's Chat Completions and Responses | Each agent is a model. Instructions, tools of the type `function` and a `json_schema` for the answer are passed on to the agent. | Settings of a bare model, such as the temperature, are ignored. More than one answer, a forced tool and files by address are refused. |

Clients of Chat Completions, and some of AG-UI, send the whole conversation each time. The ID of a call that is left to them names the run that waits for the result, so the run's own conversation goes on, with everything the model needs back. Results and a new question can come in one request. After an answer that failed, the same request can be sent again. Conversations from Chat Completions, or from Responses with `store: false`, are deleted after a day.

**Push notifications** tell an A2A client about a task at an address of its own, so that it doesn't have to stay connected. It gives the address with a message or later, and each task can have ten.

- They are off unless `PUSH_ALLOWED` lists the addresses that may be used, each with its route through the gateway: `https://hooks.example.com=http://127.0.0.1:8081/push/example`. Everything below an address is allowed too. Without such a list, a client could make the server send requests anywhere in its network.
- The client gets the whole task as it is now, as `{"task": …}`, when it starts, when it waits for an answer, when it goes on and when it ends. States that come right after each other can be told as one.
- Its token is in `X-A2A-Notification-Token`, and its credentials are in `Authorization`. The database keeps both, and the credentials are never given out again.
- If the address doesn't answer with 2xx within four seconds, it's tried ten times in about a quarter of an hour, or never again after 410. One instance sends for all, to at most eight addresses at one host at a time, and those that failed come last. If an address answers too late, or that instance is killed at the wrong moment, a notification can come twice, or half a minute late.
- If the conversation is deleted, the client isn't told.

**Approval** works in each protocol's own way. The program's user has to answer everything that is open at once:

| Protocol | How it asks | How it is answered |
|---|---|---|
| A2A | The task's state is `INPUT_REQUIRED`, with the question as text and as data | `approve` or `decline` in the same task, or data with `decisions`. From the second question on, with its number: `approve 12`. |
| AG-UI | The run finishes with an `interrupt` for each call | The next run has `resume`, with `{"approved": true}` for each |
| OpenAI's Responses | `mcp_approval_request` items. The answer continues in a new response, `resp_RUN.NUMBER`. | `mcp_approval_response` items |
| MCP 2026-07-28 | The result is `input_required`, with a form for each call | The same call again with `inputResponses` |

In all of them, another message instead of an answer declines.

A client is let in by the same sign-in as a person. On Cloud Run, a program needs an identity on IAP's allowlist, such as a service account. That hasn't been tried.

### 5.12 Telegram (**built**, off)

People on a list can write to the agents through a bot. The server fetches what they wrote (long polling), so nothing has to reach it from outside, and only one instance does that at a time.

- They can send texts, pictures, PDFs, recordings and text files. The answer grows while it's written. A question for approval has buttons, and a form is filled in with buttons or lines of text.
- `/new` begins a new conversation, `/stop` stops an answer, and `/agents` changes who answers. The chat page shows these conversations too.
- Everybody else is told their number and nothing more. In a group, the bot ignores them, and the people on the list share one conversation that all of the group can read.
- What is said passes through Telegram's servers, which bots can't encrypt.

To turn it on, make a bot with [@BotFather](https://t.me/BotFather), keep its token as the secret `blood-agents-telegram` in Secret Manager, let the service account read that, and set `TELEGRAM_USERS` in `deploy/settings.env`. The gateway gets the token as `TELEGRAM_TOKEN`, and the server these:

| Setting | Value |
|---|---|
| `TELEGRAM_URL` | `http://127.0.0.1:8081/telegram` |
| `TELEGRAM_USERS` | Who may use it: `123456=ada@example.com, 234567=bo@example.com`. The bot tells people their number. |
| `TELEGRAM_AGENT` | Who answers at first; the first agent if it's left out |

### 5.13 Hosting in Microsoft Foundry (**built**, not tried there)

`apps/hosted` is a small agent that Foundry can run as a hosted agent. [deploy/foundry](deploy/foundry/README.md) has its container and explains how to deploy it, and what it can't do.

## 6. Failures

| Event | Result |
|---|---|
| A tool returns an error | The model sees it and continues |
| A tool crashes or hangs | The model gets an error for that call, and a new worker goes on from what was saved. After 3 times, the run is `failed`. Other runs are unaffected. |
| A worker crashes outside a tool | Run `failed` with the exit code. The user can continue it. |
| A step of `ask_each` fails | The others go on. The workflow decides what to do with the gap. |
| An instance stops or disappears | Another one resumes its runs, within about 25 seconds |
| Resume finds a tool that started but never finished | Runs again only if marked `safe_to_retry`. A tool that had finished is never repeated. Otherwise the model is told the outcome is unknown. |
| The browser loses its connection | It reconnects with `after=N` and misses nothing that was saved |
| The model is rate limited or overloaded | Retry with backoff, at most 4 times, honouring `Retry-After` |
| Postgres is unavailable | New runs get 503. Active runs wait for it for up to 18 seconds. After that they stop, and are taken up again once it is back. |

## 7. Security

- Workers contain **crashes, not attacks**. A tool has the worker's full operating system access.
- All containers share one service account, so hostile code in a worker could use all its rights. It has three: call models on Vertex AI, connect to Cloud SQL, and log in to its database.
- Tools that change data must check the rights of the user in `Caller`. Approval doesn't replace that: it shows that the user wants something, not that they may do it.
- Mark every tool that changes something outside the conversation with `needs_approval`. A run waits and goes on in the database, so what counts is what was saved: which call was shown, and who decided. A tool approved for the whole conversation isn't shown any more, so what an agent reads later can mislead it into using that tool.
- Tools that fetch a URL chosen by the model must not reach `localhost` or the metadata server. Blood's HTTP client blocks private addresses by default; only the library's own calls turn that off.
- Programs that agents write run in the worker, in an interpreter without functions for files, the network or processes. What they could reach through a fault in it is what any tool in the worker can.
- Keys for GitHub, Datadog, OpenAI and Anthropic are given only to the gateway. Workers use them through it and never see them. Hostile code in a worker could still fetch them as the service account.
- Facts and documents belong to one user, and only the server reads them, with that user's ID. A worker can ask for its own user's only.
- What files, MCP tools and web pages say can contain instructions meant for the model. Agents are told to ignore them, but that isn't a guarantee. Don't give an agent that reads outside text a tool that changes data without approval. `Config.guard` (section 4.16) enforces that.
- Google tokens and Entra tokens do enter the Blood process. They last about an hour, and are never logged, saved or put in traces.
- Large maps with keys from users or models use `std.SecureMap`, because the default map can be slowed down with chosen keys.

## 8. Testing

- `Model.Script` replays fixed replies, so loop, tool and workflow tests need no network.
- Every provider layer has recorded-stream tests.
- Server tests (`tests/server_tests.py`) start real servers, workers and Postgres. They include a tool that traps, one that hangs and one that writes garbage. With `CADDY` set, every request goes through the real gateway configuration with headers as large as those from IAP.
- Two servers share one Postgres in a test that kills the first in mid-run. The second must finish the run without duplicate events.
- A load test runs 100 concurrent runs in a container with 2 CPUs. It fails if any run is lost, or if the 99th-percentile relay delay passes 100 ms.
- Browser tests (`tests/page_tests.py`) use the chat page in a real Chrome: hostile Markdown, lost connections, stopping, continuing, reloading and small screens.
- MCP tests run against servers built with the old and the new official Python SDK, and against one that misbehaves.
- Trace tests check every trace and metric against OpenTelemetry's own types.
- Protocol tests (`tests/protocol_tests.py`) use the official A2A, AG-UI, MCP and OpenAI clients, and Agent Framework's own for each.
- The server tests also run with a SQLite file instead of Postgres. The server, protocol and Telegram tests also run with Firestore, and the server tests with Cosmos DB, in the emulators: `tools/test.sh server-on-firestore`.
- One test takes two stores through the same long story, one with tables and one with items, and compares what they say.
- Telegram tests play Telegram's part, and Foundry tests play the platform's, with the container's own start script and proxy.
- Claude Code tests use the real program with a stand-in for its model, or a stand-in for both where it isn't installed.
- Sandbox tests try to get out, and run with whichever walls the machine has. `SANDBOX_IMAGE=python:3-slim` runs them in containers.
- The programs in `tests/python` run in `agent.code` and in Python 3.14, and have to do the same. The answers of Python are saved, so the tests don't need it. Its unit tests hold the programs that once stopped the process, hung or took gigabytes.
- One test uses the library as another project does: it fetches the packages from Git, runs the project in the README word for word, and type-checks the assistant together with every package.
- `tools/test.sh` runs everything. The CI workflow runs it on Linux x86-64.

## 9. Milestones

| | Delivers | Done when |
|---|---|---|
| M0 **done** | `agent`: messages, loop, tools derive, middleware, `Model.Script` | A scripted agent uses two toolboxes in a test |
| M1 **done** | Server, workers, leases, sign-in, chat page, `agent.models.OpenAiChat` with Gemini | A colleague on the allowlist signs in and chats **on Cloud Run**, and a deployment in the middle of an answer doesn't lose it |
| M2 **done** | Anthropic, OpenAI Responses, Azure with Entra | The same agent gives a tool-using answer on all four APIs |
| M3 built, waiting for keys | MCP client and tracing | The GitHub and BigQuery servers work unchanged, and one Datadog trace shows the whole run |
| M4 **done** | Workflows | A workflow killed halfway resumes without repeating finished steps |
| M5 **done** | The biggest gaps to Agent Framework | Its own clients can use the agents, and the assistant passes its evaluation |
| M6 **done** | Most of what was still missing | All but 25 of the 93 features in the comparison with Agent Framework are there in full |
| M7 **done** | Approval by a person | A tool that needs approval never runs without it, whatever stops or restarts in between, and other programs can pass the question on to their users |
| M8 built, waiting for accounts | What was still missing, except what needs Microsoft's own products | Each provider gives a tool-using answer with a real account |
| M9 built, waiting for accounts | Cosmos DB and Firestore, push notifications for A2A, logs over OpenTelemetry | The server suite passes against real databases too |
| M10 **done** | Programs that agents write | An agent does a task with many calls in one program, and a program that is killed halfway goes on without repeating a call |

M1 comes before the other providers because it tests the riskiest assumptions: IAP, Cloud Run and moving runs between instances.

## 10. What was tested

**On Cloud Run**, signed in through IAP in a normal Chrome:

| Claim | Result |
|---|---|
| Sign-in | The user on the allowlist gets in. Requests without a sign-in, or with a forged token, are sent to Google's sign-in page. |
| Fallback to Claude 5.5 while 5.6 isn't enabled | Works for Opus and Sonnet, with a tool call |
| Chat with Gemini | Tool calls, follow-up questions and reloading the page all work |
| Streaming | Text arrives in pieces through IAP and the gateway |
| Deployments while people read long answers | All 19, 32, 39, 85, 80, 103, 79, 69, 81 and 68 answers complete, in ten deployments, with no text lost or repeated. Cloud Run lets the old instance finish the open ones, then stops it. |
| 30 questions at once, each with a tool call | All complete. Half were answered within 6.6 s, the slowest took 8.4 s. A single one took 4.7 s. |
| Thoughts, a chart from Python, a recording, a skill, `Proofreader` and web search | All work, in 3 to 10 s |
| `Project team`, and starting it over from its first review | 46 s, and 24 s from there. Finished steps before it weren't repeated. |
| A program with Gemini, Claude Sonnet and Claude | Each wrote one that counts the working days of every month of 2027, and all were right, in 5 to 15 s |
| News of this week, with Gemini | Agents are told today's date. Before that, Gemini searched for news from 2024 and gave some of it as new. In local tests, 12 of 12 answers were then from the past week. |
| Search in documents by meaning | "Puppy" finds a Swedish passage about dogs, 12 s after the handbook was added |
| Chat Completions and Responses | Both answer, called from the signed-in browser. No other program has signed in yet. |
| Approval, with Gemini | `forget` asks first. The question was still there after reloading the page. A no with a note kept the fact, and a later yes deleted it. |
| `Announcement`, a workflow from a file | Asks two questions, then Claude writes the text and Gemini proofreads it |
| Stop and continue | Stopped in 0.35 s, then continued to a complete answer |
| `Research` with real models | The same question took 51, 80 and 84 s, with 23 to 27 tool calls. It read 566,000 tokens before results were shortened, and 457,000 and 428,000 after. |
| Deployment after the browser dropped its connection | The old instance finished the answer while the browser read it through the new one |
| Shutdown | The server stops in under 0.3 s when idle; the gateway and database proxy outlast it |
| Server time for simple requests | About 2 ms |
| Usage with one answer at a time | About 8% of memory and at most 1% of CPU; database about 110 MB of memory and 6% CPU |

**In local tests:**

| Claim | Result |
|---|---|
| All suites | 290 unit tests, and 92 server, 37 page, 25 protocol, 22 MCP, 18 Telegram, 16 provider, 10 Foundry, 9 Claude Code, 9 trace and 2 package tests pass on macOS arm64. The server tests also pass with the conversations in one file, in Firestore's emulator and in Cosmos DB's, and the protocol and Telegram tests in Firestore's. CI runs them on Linux x86-64, but only 16 of the server tests with Cosmos DB, whose emulator is too slow there. The type check is clean. Lint only has advice, such as about failures that are ignored on purpose. |
| Hostile and very large requests on Linux, in 1 GiB | All refused or answered, and the server never stopped. Memory peaked at 543 MB, with eight answers about 9 MB of files each at once. |
| Two versions on one database | Conversations move between them both ways, and the old one's runs go on in the new one. From M7 on, one that waits for approval can't go back (section 5.8). |
| The model APIs | Gemini and Claude on Google Cloud with real models. OpenAI, Claude's own API, Azure, Foundry, Bedrock and Mistral only against stand-ins, which check each request with the providers' published types, or Amazon's own signing code. |
| Telegram and Foundry hosting | Only against stand-ins for both services |
| Claude Code | With the real program and a pretended model, and again with a stand-in for the program |
| Sandboxes | Programs try to get out, on macOS, with bubblewrap on Linux and in containers |
| A message sent just as an answer ends | 24 of 24 answered. Before that was fixed, Telegram lost 3 of 24. |
| Two code reviews of M8 | 26 findings, all fixed but one that is described in section 4.18 |
| A real Firestore database, 50 ms away | The server, protocol, Telegram, item and vector tests pass, some with longer time limits. No index is needed but the one for vectors. |
| Two code reviews of M9 | 28 findings. The worst: with Google's sign-in for traces, the gateway would have sent a Google token to Datadog, and one address that doesn't answer held up everybody's push notifications. All are fixed but three small ones: pieces and files of messages that were taken back stay until the conversation is deleted, a run's lease isn't renewed while its conversation is loaded, and push notifications stay in the database if `PUSH_ALLOWED` is taken away. |
| Two code reviews of M10 | No program could call a tool that it may not. The worst: an interrupted program whose tool was gone or needed approval afterwards told the agent that nothing was done, though it was. Some twenty short programs stopped the worker, and others hung or took over 3 GB. All of these are fixed and have tests. Some small differences from Python are left (section 4.21). |
| Random programs | 197,000 changed copies of the test programs and 2,900 made to be hostile: none stops the process, runs for long or takes much more memory than it may. 90,000 random regular expressions find the same as in Python 3.14. |
| Programs with real models | All 16 answers to tasks with many steps are right, and all 28 of the ordinary evaluation |
| `Research` killed halfway, with real models | Server and workers killed with `kill -9`. Taken over after 18 s, and no finished step was repeated. |
| Database away for 6 s | The answer pauses and completes. Nothing restarts. |
| Database away for 30 s | The run is taken up again once it is back, and the text is exact |
| Server killed in mid-answer | Another takes over after 20 to 25 s, nothing lost |
| Server told to stop in mid-answer | Stops in about 4 s, another takes over after about 5 s, nothing lost |
| IAP token check | 40 of 40 genuine test tokens accepted, 10 of 10 bad ones refused |
| 100 concurrent runs, one process each, in 2 CPUs and 1 GiB | All complete. Relay delay: median 0.5 ms, 99th percentile 11 ms. Workers sent fixed text, not real answers. |
| GitHub's MCP server | Starts and lists 23 read-only tools in 0.6 s, using 44 MB. Dummy token, so no tool was called. |
| Google's MCP Toolbox | Starts and lists tools over stdio, tried with SQLite. BigQuery not tried. |
| Resumable parallel steps, MCP list and call | Prototypes pass on macOS and Linux arm64 |

**Not tested:** a takeover on Cloud Run itself, because Cloud Run waited for open answers each time. Also several instances at once, long-running memory use, the Entra token exchange, export to Datadog, a real Cosmos DB account, and Firestore from Cloud Run, with the service account's sign-in.

## 11. Risks

1. **Blood changes or stalls.** It has been public since 2026-12-12 and has 258 open bugs. Outside pull requests aren't accepted, so a blocking bug means a workaround or a fork.
2. **The ownership checker has known gaps.** A memory bug could corrupt data instead of trapping. Workers limit this to one run, but the server process is exposed, so it should stay small.
3. **The sign-in check uses unaudited code.** IAP is still in front, so an error there matters only if IAP is off or bypassed.
4. **Few people know Blood.** Colleagues who add tools have to learn it. MCP servers are the way around that: they can be written in any language.

## 12. Running it

- **Deploy:** copy `deploy/settings.example.env` to `deploy/settings.env`, fill it in, and run `deploy/deploy.sh`. It needs Docker, with about 15 GB of memory for the build, and a `gcloud` login.
- **Going back:** a new version only adds to the tables, and works next to the one before it during a deployment. But conversations with thoughts or code in them, which draft 9 brought, can't be continued by versions before it. If something is wrong, deploy a correction rather than the old version.
- **Needed in the project first:** a Cloud SQL Postgres instance, an image repository and a service account, all named `blood-agents`, and IAP. There are no secrets.
- **Give someone access:** add them, or a Google group, with this command. Use `group:` for a group.

  ```sh
  gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service=blood-agents \
    --project=PROJECT_ID --region=REGION \
    --role=roles/iap.httpsResourceAccessor --member=user:NAME@DOMAIN
  ```

- **Cost:** about 85 to 90 USD a month at list price, before model usage and any discounts. About 74 of that is Cloud Run (1.4 CPUs and 1.5 GiB, always on). The rest is the database, an estimate because its price in Stockholm isn't confirmed.

**Before colleagues depend on it:** choose a larger database and decide who is on the allowlist.

## Sources

- Cloud Run: [container contract](https://docs.cloud.google.com/run/docs/container-contract), [request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout), [billing](https://docs.cloud.google.com/run/docs/configuring/billing-settings), [prices](https://cloud.google.com/run/pricing), [Cloud SQL prices](https://cloud.google.com/sql/pricing), [multiple containers](https://docs.cloud.google.com/run/docs/deploying), [known issues](https://cloud.google.com/run/docs/issues), [release notes](https://docs.cloud.google.com/run/docs/release-notes), [Cloud SQL](https://docs.cloud.google.com/sql/docs/postgres/connect-run)
- Sign-in: [IAP on Cloud Run](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run), [verifying IAP's token](https://docs.cloud.google.com/iap/docs/signed-headers-howto)
- Entra: [trusting Google Cloud](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-google-cloud), [token request](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow)
- Datadog: [OTLP traces](https://docs.datadoghq.com/opentelemetry/setup/otlp_ingest/traces/)
