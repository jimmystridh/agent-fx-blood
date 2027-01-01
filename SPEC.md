# The design

Why the library and the server are built the way they are. To use them, start with [the documentation](README.md#documentation).

Checked against Blood 0.0.30 on macOS arm64 and Linux. [Milestones](#milestones) says what is built and what waits for keys, accounts and decisions.

## Goal

A Blood library for running AI agents on a server, used by colleagues as an internal tool. The first program built on it is one Cloud Run service that:

- accepts a message over HTTP and streams the answer back as it is written
- calls tools written in Blood and tools from MCP servers
- remembers conversations
- runs multi-step workflows that resume after a failure or a deployment
- survives a crash in any single tool or agent
- can be used by other programs over A2A, AG-UI, MCP and OpenAI's API
- asks its user before it changes something

**Not goals:** compatibility with Microsoft Agent Framework's Python or .NET API ([what it has and this doesn't](docs/agent-framework.md)), customer-facing production use, or loading plugins at runtime.

## Decisions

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
| D10 | Blood is pinned to 0.0.30, with Clang 19 on Linux | There is no compatibility promise before 1.0. Clang 16 is documented as enough on x86-64, but failed on generated code. |

Some smaller ones:

- `Model.reply` takes no callback for text that arrives. In a shared service, Blood refuses closures that capture anything, so middleware couldn't wrap one. Text is an event instead.
- The nodes of a graph are one service, `Nodes`, because Blood can't store functions in a graph.
- Middleware is a layer over the service that it wraps, and not something of its own.

## Architecture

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

## Who owns a run

```sql
-- claim: succeeds for one instance only
UPDATE runs SET status = 'running', epoch = epoch + 1, lease_until = now() + $1
 WHERE id = $2 AND (status = 'queued' OR (status = 'running' AND lease_until < now()))
RETURNING epoch;

-- append: writes nothing if another instance has taken over
INSERT INTO events(run, seq, kind, body)
SELECT id, $1, $2, $3 FROM runs WHERE id = $4 AND epoch = $5 AND status = 'running' FOR SHARE
ON CONFLICT (run, seq) DO NOTHING;
```

- Leases last 20 seconds and are renewed every 5. Renewal also picks up cancel requests.
- If the run has moved to another instance, this one kills its worker at once.
- If the database doesn't answer, the instance repeats the statement until 2 seconds before its lease ends. Until then no other instance can have the run, and repeating an append changes nothing.
- Each instance looks for queued runs and expired leases every 5 seconds, when it has capacity.

## Shutdown

On SIGTERM, Cloud Run allows 10 seconds. The server stops taking requests and lets runs finish for 4 seconds. It then stops the remaining workers, returns their runs to `queued`, disconnects their viewers, and exits. Another instance resumes them. The gateway and the database proxy get the same signal at the same moment, so both wait 6 seconds before they stop.

## Failures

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

## Security

- Workers contain **crashes, not attacks**. A tool has the worker's full operating system access.
- All containers share one service account, so hostile code in a worker could use all its rights. It has three: call models on Vertex AI, connect to Cloud SQL, and log in to its database.
- Tools that change data must check the rights of the user in `Caller`. Approval doesn't replace that: it shows that the user wants something, not that they may do it.
- Mark every tool that changes something outside the conversation with `needs_approval`. A run waits and goes on in the database, so what counts is what was saved: which call was shown, and who decided. A tool approved for the whole conversation isn't shown any more, so what an agent reads later can mislead it into using that tool.
- Tools that fetch a URL chosen by the model must not reach `localhost` or the metadata server. Blood's HTTP client blocks private addresses by default; only the library's own calls turn that off.
- Programs that agents write run in the worker, in an interpreter without functions for files, the network or processes. What they could reach through a fault in it is what any tool in the worker can.
- Keys for OpenAI, GitHub, Telegram and Datadog are given only to the gateway. Workers use them through it and never see them. Hostile code in a worker could still fetch them as the service account.
- Facts and documents belong to one user, and only the server reads them, with that user's ID. A worker can ask for its own user's only.
- What files, MCP tools and web pages say can contain instructions meant for the model. Agents are told to ignore them, but that isn't a guarantee. Don't give an agent that reads outside text a tool that changes data without approval. `Config.guard` ([Labels against prompt injection](docs/library.md#labels-against-prompt-injection)) enforces that.
- Google tokens and Entra tokens do enter the Blood process. They last about an hour, and are never logged, saved or put in traces.
- Large maps with keys from users or models use `std.SecureMap`, because the default map can be slowed down with chosen keys.

## Risks

1. **Blood changes or stalls.** It has been public since 2026-12-12 and has 258 open bugs. Outside pull requests aren't accepted, so a blocking bug means a workaround or a fork.
2. **The ownership checker has known gaps.** A memory bug could corrupt data instead of trapping. Workers limit this to one run, but the server process is exposed, so it should stay small.
3. **The sign-in check uses unaudited code.** IAP is still in front, so an error there matters only if IAP is off or bypassed.
4. **Few people know Blood.** Colleagues who add tools have to learn it. MCP servers are the way around that: they can be written in any language.

## Milestones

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

## Sources

- Cloud Run: [container contract](https://docs.cloud.google.com/run/docs/container-contract), [request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout), [billing](https://docs.cloud.google.com/run/docs/configuring/billing-settings), [prices](https://cloud.google.com/run/pricing), [Cloud SQL prices](https://cloud.google.com/sql/pricing), [multiple containers](https://docs.cloud.google.com/run/docs/deploying), [known issues](https://cloud.google.com/run/docs/issues), [release notes](https://docs.cloud.google.com/run/docs/release-notes), [Cloud SQL](https://docs.cloud.google.com/sql/docs/postgres/connect-run)
- Sign-in: [IAP on Cloud Run](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run), [verifying IAP's token](https://docs.cloud.google.com/iap/docs/signed-headers-howto)
- Entra: [trusting Google Cloud](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-google-cloud), [token request](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow)
- Datadog: [OTLP traces](https://docs.datadoghq.com/opentelemetry/setup/otlp_ingest/traces/)
