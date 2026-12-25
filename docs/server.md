# The server

It keeps conversations, runs agents side by side, and gives them a chat page, an HTTP API and four other protocols. [The design](../SPEC.md) explains why it works the way it does.

[Running it](#running-it) · [Settings](#settings) · [Storage](#storage) · [HTTP API](#http-api) · [Events](#events) · [The chat page](#the-chat-page) · [Other protocols](#other-protocols) · [Telegram](#telegram) · [Traces, metrics and logs](#traces-metrics-and-logs) · [All limits](#all-limits)

## Running it

A server is a program that lists its agents and calls `agent.server.run_app()`. [The guide](guide.md#9-put-it-on-a-server) shows how, and [Agents on a server](library.md#agents-on-a-server) has the details.

On your own computer, two settings are enough:

```sh
DEV_USER=you@example.com DATABASE_FILE=agents.db blood run guide.main -- serve     # http://localhost:8090
```

- **One process per run.** The server starts the same program again with the argument `worker` for each run, so a tool that crashes takes nobody else with it.
- **Something has to be in front.** The server only listens on this computer, and accepts headers of 8 KB in total. A proxy brings requests in and takes the server's own requests out; for Cloud Run that's Caddy, with [deploy/Caddyfile](../deploy/Caddyfile).
- **The assistant** in [apps/assistant](../apps/assistant) runs with `tools/dev.sh`, which starts both.

## Settings

All settings are environment variables. Only the ones in bold have to be set: either `DEV_USER`, or both of the others.

### Sign-in

| Setting | Default | What it does |
|---|---|---|
| `DEV_USER` | | **On your own computer:** everybody is signed in as this email address. Refused on Cloud Run. |
| `IAP_AUDIENCE` | | **On Google Cloud:** what the sign-in token has to be for, `/projects/NUMBER/locations/REGION/services/NAME` |
| `IAP_KEYS_URL` | | **On Google Cloud:** where the proxy finds Google's public keys |

### Storage

Set one of `DATABASE_FILE`, `COSMOS_URL` and `FIRESTORE_URL`, or none for Postgres. See [Storage](#storage).

| Setting | Default | What it does |
|---|---|---|
| `DATABASE_FILE` | | Keeps everything in this SQLite file. For one server only. |
| `DATABASE_HOST` | `127.0.0.1` | Postgres |
| `DATABASE_PORT` | `5432` | |
| `DATABASE_USER` | `agent` | |
| `DATABASE_PASSWORD` | | |
| `DATABASE_NAME` | `agents` | |
| `DATABASE_CONNECTIONS` | `5` | How many connections an instance opens to Postgres |
| `FIRESTORE_URL` | | Keeps everything in Firestore, through this route of the proxy |
| `FIRESTORE_PROJECT` | `GOOGLE_CLOUD_PROJECT` | |
| `FIRESTORE_DATABASE` | `(default)` | |
| `FIRESTORE_COLLECTION` | `agent_items` | |
| `COSMOS_URL` | | Keeps everything in Cosmos DB, through this route of the proxy |
| `COSMOS_DATABASE` | `agents` | |
| `COSMOS_CONTAINER` | `items` | |
| `COSMOS_KEY` | | The account's key. Without it, the server signs in with Entra or a managed identity. |
| `COSMOS_THROUGHPUT` | `0` | Request units a second for a container that the server makes. Zero leaves it to the account. |
| `KEEP_DAYS` | `90` | When conversations are deleted, in days after they were last used. Zero keeps them. |

### Limits

| Setting | Default | What it does |
|---|---|---|
| `SERVER_PORT` | `8090` | Where the server listens, on this computer only |
| `ACTIVE_RUNS` | `50` | How many runs an instance works on at once. More wait. |
| `RUN_SECONDS` | `900` | The longest that a run may take |
| `TOOL_SECONDS` | `90` | The longest that one tool call may take |

### Google and Entra

| Setting | Default | What it does |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | | The project that has the traces, for links from the log. Also the default for Firestore. |
| `GOOGLE_TOKEN` | | On your own computer, the output of `gcloud auth print-access-token`. On Google Cloud, the service account is used. |
| `ENTRA_TENANT` | | The tenant of an Entra app that trusts the service account, for Azure and Cosmos DB |
| `ENTRA_CLIENT` | | The ID of that app |
| `ENTRA_LOGIN_URL` | | The proxy's route to `https://login.microsoftonline.com` |

### Logs, metrics and traces

See [Traces, metrics and logs](#traces-metrics-and-logs).

| Setting | Default | What it does |
|---|---|---|
| `LOG_FORMAT` | `text` | `json` writes a JSON object a line |
| `LOGS_URL` | | Also sends the log there, over OpenTelemetry |
| `METRICS_URL` | | Where metrics are sent |
| `TRACES_URL` | | Where traces are sent |
| `TRACES_SIGN_IN` | | `google` signs these requests in with the service account's token |
| `TRACES_CONTENT` | `no` | `yes` puts what was said into the traces |

### Search by meaning

| Setting | Default | What it does |
|---|---|---|
| `EMBEDDINGS_URL` | | The model that finds documents by what they mean. Without it, search goes by words. |
| `EMBEDDINGS_MODEL` | | Its name, if it's a server in OpenAI's format. Without a name, it's one of Google's. |

### Telegram and push notifications

| Setting | Default | What it does |
|---|---|---|
| `TELEGRAM_URL` | | Turns the bot on. The proxy's route to Telegram. |
| `TELEGRAM_USERS` | | Who may use it: `123456=ada@example.com, 234567=bo@example.com` |
| `TELEGRAM_AGENT` | the first agent | Who answers at first |
| `PUSH_ALLOWED` | | Where [push notifications](#other-protocols) may go: `https://hooks.example.com=http://127.0.0.1:8081/push/example` |

### The gateway

[deploy/Caddyfile](../deploy/Caddyfile) reads these, and not the server. Its routes are what the settings that end in `URL` lead to.

| Setting | Default | What it does |
|---|---|---|
| `PORT` | `8080` | Where requests come in |
| `EGRESS_PORT` | `8081` | Where the server's own requests go out, on this computer only |
| `OPENAI_API_KEY` | | Added to what goes to `/openai` |
| `AZURE_HOST` | | Where `/azure` leads, such as `my-resource.openai.azure.com` |
| `COSMOS_HOST` | | Where `/cosmos` leads, such as `my-account.documents.azure.com` |
| `GITHUB_TOKEN` | | Added to what goes to `/mcp/github` |
| `TELEGRAM_TOKEN` | | The bot's token |
| `DD_API_KEY` | | Datadog's key |

| Set | to `http://127.0.0.1:8081` and |
|---|---|
| IAP_KEYS_URL | `/iap/iap/verify/public_key-jwk` |
| GOOGLE_MODELS_URL | `/model/v1/projects/PROJECT/locations/eu` |
| EMBEDDINGS_URL | `/model/v1/projects/PROJECT/locations/eu/publishers/google/models/gemini-embedding-2:batchEmbedContents` |
| OPENAI_URL | `/openai/v1/responses` |
| AZURE_URL, with ENTRA_LOGIN_URL | `/azure/openai/v1/responses`, and `/entra` |
| FIRESTORE_URL, COSMOS_URL | `/firestore`, `/cosmos` |
| DOCS_MCP_URL, GITHUB_MCP_URL | `/mcp/learn`, `/mcp/github` |
| TELEGRAM_URL | `/telegram` |
| TRACES_URL | `/traces/google` or `/traces/datadog` |
| METRICS_URL, LOGS_URL | `/metrics/datadog`, `/logs/datadog` |

### The assistant

These are read by [apps/assistant](../apps/assistant), not by the library.

| Setting | Default | What it does |
|---|---|---|
| `GOOGLE_MODELS_URL` | | Gemini and Claude on Google Cloud, up to and with the location |
| `GEMINI_MODEL` | `gemini-3.8-flash` | |
| `CLAUDE_MODELS` | `claude-opus-5-6,claude-opus-5-5` | The first one answers, and the others stand in for it |
| `SONNET_MODELS` | `claude-sonnet-5-6,claude-sonnet-5-5` | |
| `OPENAI_URL` | | Adds the agent `GPT` |
| `OPENAI_MODEL` | | |
| `AZURE_URL` | | Adds the agent `GPT on Azure` |
| `AZURE_MODEL` | | |
| `DOCS_MCP_URL` | | Microsoft's documentation, as an MCP server |
| `GITHUB_MCP_URL` | | GitHub's MCP server |
| `DATA_MCP_URL` | | An MCP server for company data |
| `AGENTS_DIR` | | [Agents in files](files.md) |
| `SKILLS_DIR` | | Skills |
| `WORKFLOWS_DIR` | | Workflows in files |
| `WORKFLOWS_REACH` | | Which addresses those may reach, written as in `PUSH_ALLOWED` |

Azure and Foundry set a few more by themselves, such as `IDENTITY_ENDPOINT` and `FOUNDRY_PROJECT_ENDPOINT`, where the server runs there.

## Storage

The server keeps conversations, files, facts and documents in one of four places. All features work with each.

| | For | Servers at once |
|---|---|---|
| Postgres | A deployed server. The assistant on Cloud Run uses it. | Many |
| Firestore | The same on Google Cloud, without a database server to look after | Many |
| Cosmos DB | The same on Azure, also without one. Tested only with Microsoft's emulator. | Many |
| A file | Your own computer, or a single server | One |

### Postgres

The server makes its tables itself, and [in_sql.blood](../pkg/server/in_sql.blood) has all of them. The most important are `sessions` (conversations), `runs`, and `events`, which holds everything that was said and done. An event's `body` is text and not `JSONB`, so that events are stored exactly as they were sent.

- On Cloud Run, Google's proxy for the database handles encryption and signs in as the service account, so there is no password.
- Conversations are deleted 90 days after they were last used, or after `KEEP_DAYS`.
- An instance that starts changes the tables only if they aren't what it needs, since even `ADD COLUMN IF NOT EXISTS` locks a whole table and could stop runs of the instance before it.

Facts and documents are kept until the user deletes them.

### A file

`DATABASE_FILE=agents.db` keeps everything in one SQLite file instead. It passes the same tests, but only one server can use the file. If something else has it when the server starts, it tries again for half a minute. Search in documents looks at words by their beginning, without Postgres's knowledge of Swedish and English. On Cloud Run the server refuses to start like this, since the file would be lost.

### Firestore and Cosmos DB

`FIRESTORE_URL` or `COSMOS_URL` takes the place of the Postgres settings. The gateway has a route to each. The same tests pass against Google's and Microsoft's own emulators, and against a real Firestore database. **A real Cosmos DB account hasn't been tried.**

| | Firestore | Cosmos DB for NoSQL |
|---|---|---|
| Sign-in | The service account, which needs `roles/datastore.user` | `COSMOS_KEY`, or Entra: a managed identity, or `ENTRA_TENANT` and `ENTRA_CLIENT`. The identity needs the role Cosmos DB Built-in Data Contributor. |
| Has to be there before | The database, in native mode | With Entra also the database and the container, with `/part` as the partition key. With a key, the server makes both. |
| Set it up so | Leave the field `body` out of the indexes, with the command below: nothing looks for it, and it costs with every change | `COSMOS_THROUGHPUT` request units a second, if the account isn't serverless. Without it, Azure gives 400, which is enough for a few runs at once. Strong consistency, or bounded staleness in an account with one region. The server refuses to start with less. |

```sh
gcloud firestore databases create --database=agents --location=europe-north2 --type=firestore-native
gcloud firestore indexes fields update body --collection-group=agent_items --disable-indexes --database=agents
```

Then set `FIRESTORE_DATABASE=agents`.

- A simple answer makes about 35 calls to the database, most of them one after the other. Keep the database in the server's region: from a laptop 50 ms away, the first words came 1.4 s after the question, and with the emulator next to the server after about 0.2 s.
- Everything of one user is in one part, so that it can be changed together. A run's events are written only if their numbers are free, which keeps an instance that lost the run from adding to it.
- Leases use the clocks of the instances, and not the database's. They may differ by a few seconds.
- An idle server asks twice every five seconds.
- Search in documents looks at words by their beginning, as in a file. A question reads the lists of its words and the 768 bits of each passage in all of the user's documents, but only the passages that fit best.
- Bodies of more than 250,000 bytes are cut into pieces.
- In Cosmos DB, everything of one user can take at most 20 GB, since it's one logical partition.
- Microsoft says that Cosmos DB doesn't sort for programs that don't use its SDK. It isn't clear whether that also holds within one part, as here. If it refuses, the server and the vector store sort themselves, which costs one more request each time.
- After an error that doesn't say whether a change was made, a user's request fails, as with Postgres. A run looks whether it was made.

### Search in documents

This uses Postgres's own text search, on passages of up to 1,400 bytes that carry their heading. Words are matched by their stem in Swedish and English, and long words also by their beginning. PDFs are read once, by Gemini, when they are added.

If `EMBEDDINGS_URL` is set, passages are also found by what they mean, in any language. A background task turns each passage into 768 bits, one for the sign of each number of its embedding, and a question finds those that differ in the fewest bits. That needs no extension and 96 bytes a passage. The results of both searches are merged by rank. With 430,000 passages, the most that one user can have, a search takes 0.2 s on a laptop. If the embedding model is away, the search goes on by words alone.

## HTTP API

| Request | Result |
|---|---|
| `GET /` | [The chat page](#the-chat-page) |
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
| `POST /a2a/{agent}`, `GET /a2a/{agent}/.well-known/agent-card.json` | A2A, one of the [other protocols](#other-protocols) |
| `POST /ag-ui/{agent}` | AG-UI |
| `POST /mcp` | MCP |
| `GET /v1/models`, `POST /v1/chat/completions` | OpenAI's Chat Completions |
| `POST /v1/responses`, `GET /v1/responses/{id}`, `POST /v1/responses/{id}/cancel` | OpenAI's Responses |
| `GET /health` | Liveness |

- A session belongs to one user. Other users get 404.
- A session has one active run at a time. A second one gets 409, enforced by a unique index.
- Closing the browser does not cancel a run.
- `POST` requests must be `application/json`, which stops other sites from sending them with the user's sign-in.

## Events

A run is a stream of server-sent events: `message`, `run.started`, `turn.restarted`, `text.delta`, `text.saved`, `tool.started`, `tool.finished`, `usage`, `history.shortened`, `run.finished`, and `run.stopped` for an ending that was undone by continuing. Steps send `step.started`, `step.finished` and `step.failed`, and what happens inside one is sent as `step.message`, `step.tool.started` and so on, with the step's name. Workers send the same events to the server as JSON lines.

`approval.asked` and `approval.given` are a question to the user and its answer. `run.waiting` ends the stream of a run that was put aside, with all that is open in `approvals`. Once the run goes on, that event is renamed to `run.continued`, so whoever asks for `events?after=` its number gets the rest.

`thought.delta` is a piece of the model's reasoning, `tool.left` a call that the program that asked has to do, and `state` what an AG-UI page shows after the agent has changed it.

- Every event is saved before it is forwarded, except text. Text is forwarded at once without an ID, and saved in batches every 500 ms.
- `text.saved` carries the ID of a saved batch. After a lost connection, the client drops text that never got an ID and asks for everything after the last ID.
- A viewer who is behind gets at most 64 KiB at a time. One that nothing is read for during a minute is dropped, and so are viewers of a deleted conversation.
- The instance that runs an agent streams it live. Any other instance reads Postgres every 500 ms.
- `turn.restarted` tells the client to drop unfinished text, because a resumed run asks the model again.
- `Opaque` parts are never sent to clients.

## The chat page

Plain HTML, CSS and JavaScript in `pkg/server/web`, without a build step or anything from other sites. `tools/embed_page.py` puts it into the program.

- It lists conversations, shows steps and tool calls as they happen, and lets users open them to see what went in and came out.
- Stopped and failed answers can be continued.
- What an agent wants to do is shown on a card with all the arguments, to approve or decline. Numbers and repeated names that JavaScript would change are shown as they were sent, and characters that turn the direction of text are made visible.
- It follows an answer to its end, unless the reader has scrolled up. Long conversations open at their latest part, with a button for what came before.
- An old conversation is drawn from its events by the same code as a live one, so both look the same.
- Answers are Markdown. The page builds elements and text nodes from it and never parses HTML, so nothing a model writes can become markup. Links must be `http`, `https` or `mailto`.

## Other protocols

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

## Telegram

People on a list can write to the agents through a bot. The server fetches what they wrote (long polling), so nothing has to reach it from outside, and only one instance does that at a time.

- They can send texts, pictures, PDFs, recordings and text files. The answer grows while it's written. A question for approval has buttons, and a form is filled in with buttons or lines of text.
- `/new` begins a new conversation, `/stop` stops an answer, and `/agents` changes who answers. The chat page shows these conversations too.
- Everybody else is told their number and nothing more. In a group, the bot ignores them, and the people on the list share one conversation that all of the group can read.
- What is said passes through Telegram's servers, which bots can't encrypt.

To turn it on, make a bot with [@BotFather](https://t.me/BotFather), keep its token as the secret `blood-agents-telegram` in Secret Manager, let the service account read that, and set `TELEGRAM_USERS` in `deploy/settings.env`. The gateway gets the token as `TELEGRAM_TOKEN`, and the server gets the [settings](#telegram-and-push-notifications) above. The bot tells people their number.

## Traces, metrics and logs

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

## All limits

Some of these are [settings](#limits). The rest are fixed.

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
| Database connections per instance | 5, and 3 on Cloud Run | Tasks wait |
| Unread events per viewer | 4 MiB | Viewer disconnected; it can reconnect |
| Request with files | 14 MB | 413 |
| Request over A2A, AG-UI or MCP | 100,000 JSON values, since each takes about 60 bytes of memory | 413 |
| Conversation that another program brings along | 1 MiB of text, and 2,000 messages. All of it is checked before any of it is saved. | 413 |
| Tools, state, instructions and metadata that another program brings along | 256 KiB together | 400 |
| Other programs' IDs for conversations, runs and requests | 500 bytes | 400 |
| Other messages from a user | 256 KiB | 413 |
