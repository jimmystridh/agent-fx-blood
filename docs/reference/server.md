# `agent.server`

The server for agents: storage, HTTP API, chat page and other protocols.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.server.Agents`

The application's agents.

```blood
pub shareable service Agents {
    fn list() -> Vec<AgentInfo>
    fn run(name: str, caller: Caller, history: Vec<agent.Message>, progress: agent.Progress) -> agent.Outcome fails { agent.RunError }
}
```

### `agent.server.Documents`

The documents that the user has added.

```blood
pub shareable service Documents {
    /// Searches the user's own documents and returns the passages that match best, by meaning and by
    /// words. `question` is what you want to know, as a whole question. `words` are several single
    /// words that a passage about it would contain, in the documents' language.
    @agent.tool(safe_to_retry: true)
    fn search_documents(question: str, words: str) -> str fails { agent.ToolError }
    /// Reads one of the user's documents, some passages at a time, from the one with this number.
    @agent.tool(safe_to_retry: true)
    fn read_document(name: str, from_passage: i64) -> str fails { agent.ToolError }
}
```

### `agent.server.Hub`

Passes run events to the browsers connected to this instance.

```blood
pub shareable service Hub {
    /// `first` is sent before anything else.
    fn join(id: u64, run: str, cursor: i64, listener: Listener, first: str)
    fn leave(id: u64)
    fn end(id: u64)
    /// Passes on text that isn't saved yet, or won't be.
    fn live(run: str, kind: str, body: str)
    fn saved(run: str, event: Saved, from_owner: bool)
    /// Disconnects the run's viewers, because this instance no longer has it. Pages reconnect. Clients
    /// of other protocols may not, so they are kept and hear what is saved.
    fn moved(run: str)
    /// Disconnects all of the run's viewers, because its conversation was deleted.
    fn gone(run: str)
    fn lagging() -> Vec<Lagging>
    /// Keeps quiet connections open, and forgets viewers that are gone.
    fn ping()
    fn drain(id: u64, mut out: std.bytes.Bytes) -> http.PullStep
    fn viewers() -> u64
    /// Someone asked for the run to be stopped, so its supervisor shouldn't wait to look.
    fn hurry(run: str)
    /// Whether `hurry` was called for the run since the last time this was asked.
    fn hurried(run: str) -> bool
}
```

### `agent.server.Log`

Where the server writes what it has to say about itself.

```blood
pub shareable service Log {
    fn write(entry: LogEntry)
    /// Sends what waits to be sent, in at most so many milliseconds. Called now and then, and once more before
    /// the server stops.
    fn send(longest_ms: u64)
}
```

### `agent.server.Memory`

What the user wants remembered from one conversation to the next.

```blood
pub shareable service Memory {
    /// Remembers one short fact about the user or their work in all their later conversations. Use
    /// it when the user asks you to remember something, or states a lasting preference. Never use it
    /// for passwords or other secrets, or for what only matters now.
    @agent.tool(safe_to_retry: true)
    fn remember(fact: str) -> str fails { agent.ToolError }
    /// Forgets a remembered fact. Give the number that it has in your instructions, and the fact itself,
    /// word for word, for the user to see.
    @agent.tool(safe_to_retry: true, needs_approval: true)
    fn forget(number: i64, fact: str) -> str fails { agent.ToolError }
}
```

### `agent.server.Server`

The server, as a worker reaches it.

```blood
pub shareable service Server { fn ask(ask: Ask) -> Told }
```

### `agent.server.SignIn`

Decides who is calling from the header that `SignIn.host` names.

```blood
pub shareable service SignIn {
    fn caller(token: Option<str>) -> Caller fails { Denied }
    fn host() -> Host
}
```

### `agent.server.Traces`

Finished parts of traces that wait to be sent.

```blood
pub shareable service Traces {
    fn keep(spans: Vec<otel.SpanData>)
    /// Sends what has been kept. Called now and then, and once more before the server stops.
    fn send()
}
```

## Layers

### `agent.server.BroughtTools`

Adds the tools of the program that asked, and one that changes what its page shows, if it said
what that is.

```blood
pub layer BroughtTools(caller: Caller): agent.Toolbox needs { agent.Toolbox, Server }
```

### `agent.server.Documents.OnServer`

Searches the documents that the user has uploaded, in the server's database.

```blood
pub layer Documents.OnServer: Documents needs { Server }
```

### `agent.server.Hub.Memory`

Keeps the viewers of this instance in its memory. The events themselves are in the database, so other
instances can show them too.

```blood
pub layer Hub.Memory: Hub
```

### `agent.server.Log.Lines`

Lines to read in a terminal, or a JSON object a line. Google Cloud and Datadog find the severity,
the time and the run's trace in those by themselves. `project` is the Google Cloud project that has
the traces, or empty.

```blood
pub layer Log.Lines(is_json: bool, project: str): Log needs { std.sys.Stdio, std.sys.Clock }
```

### `agent.server.Log.Otlp`

Sends what is logged as OTLP to `url`, as well as to the layer below. `url` is plain HTTP to a local proxy
that handles TLS and may add a key. While it can't be reached or has too much to do, the last few thousand lines
wait here. What it refuses is dropped. The layer below hears of either once.

```blood
pub layer Log.Otlp(url: str, resource: otel.Resource): Log
    needs { Log, agent.models.Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.server.Memory.OnServer`

Keeps what an agent remembers about a user in the server's database, apart from everybody else's.

```blood
pub layer Memory.OnServer: Memory needs { Server }
```

### `agent.server.Server.Absent`

For agents that run outside the server. Nothing can be remembered or searched.

```blood
pub layer Server.Absent: Server
```

### `agent.server.SignIn.Dev`

Treats every request as `email`, for local development.

```blood
pub layer SignIn.Dev(email: str): SignIn
```

### `agent.server.SignIn.Foundry`

Believes what the platform says about who is calling. Nobody but the platform can reach the container.

```blood
pub layer SignIn.Foundry(at: Foundry): SignIn
```

### `agent.server.SignIn.Iap`

Accepts tokens that Identity-Aware Proxy signed for `audience`. `keys_url` serves Google's
public keys over plain HTTP, through a local proxy that handles TLS.

```blood
pub layer SignIn.Iap(audience: str, keys_url: str): SignIn needs { std.sys.Net, std.sys.Poll, std.sys.Clock, http.HostLookup }
```

### `agent.server.ToServer`

Reports a worker's events to the server that started it, one whole line at a time.

```blood
pub layer ToServer: agent.Events, Server needs { std.sys.Clock, std.sys.Stdio }
```

### `agent.server.Traces.Measured`

Measures how long models, tools and whole runs take and how many tokens they use, from the traces
on their way to the layer below. Sent as OTLP JSON to `url`, like [`Traces.Otlp`](#agentservertracesotlp).

```blood
pub layer Traces.Measured(url: str, resource: otel.Resource): Traces
    needs { Traces, agent.models.Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, Log, http.HostLookup }
```

### `agent.server.Traces.Off`

Traces go nowhere.

```blood
pub layer Traces.Off: Traces
```

### `agent.server.Traces.Otlp`

Sends traces as OTLP JSON. `url` is plain HTTP to a local proxy that handles TLS and may add a
key. Spans that can't be sent are dropped: a trace is never worth holding up a run.

```blood
pub layer Traces.Otlp(url: str, resource: otel.Resource): Traces
    needs { agent.models.Credentials, std.sys.Net, std.sys.Poll, std.sys.Clock, Log, http.HostLookup }
```

## Types

### `agent.server.AgentInfo`

An agent as people choose it.

```blood
pub struct AgentInfo { name: str, about: str = "" }
```

### `agent.server.Brought`

What a program that asks for its user sends along with the question.

```blood
pub struct Brought {
    /// Tools that only the program itself can use.
    tools: Vec<agent.ToolSpec> = []
    /// What it tells the agent besides the question.
    notes: str = ""
    /// What the program's page shows, as a JSON object, or empty. The agent can change it too.
    state: str = ""
    /// The JSON Schema of an object that the answer has to be, or empty. See [[Caller.fit]].
    answer_schema: str = ""
    /// The program has no way to ask its user for approval, so what needs that is never done.
    nobody_to_ask: bool = false
}
```

### `agent.server.Caller`

The signed-in user. `id` never changes; `email` is for display.

```blood
pub struct Caller {
    id: str
    email: str
    /// See [[Caller.introduction]].
    facts: Vec<Fact> = []
    documents: Vec<str> = []
    /// See [[Brought.introduction]].
    brought: Brought = Brought {}
}
```

### `agent.server.Config`

How to run a server. [`Config.from_env`](#agentserverconfigfrom_env) reads it from the environment.

```blood
pub struct Config {
    /// On this computer only: a proxy goes in front, since browsers and IAP send larger headers than
    /// Blood's HTTP server accepts.
    port: u16 = 8090
    database: Database
    limits: Limits = Limits {}
}
```

### `agent.server.Database`

Where conversations are kept. With a file, there can be only one instance of the server. Cosmos DB and
Firestore are reached by plain HTTP, through a local proxy that does TLS.

```blood
pub enum Database {
    Postgres { config: pg.Config, connections: u64 = 5 }
    File { path: str }
    /// See [[agent.items.Items.InCosmos]] for what the account has to be like. With a `key`, there is nobody to sign in.
    Cosmos { at: agent.items.Cosmos, as_whom: DatabaseUser = .Nobody }
    Firestore { at: agent.items.Firestore, as_whom: DatabaseUser = .Nobody }
}
```

### `agent.server.DatabaseUser`

Who the server is for its database.

```blood
pub enum DatabaseUser {
    /// The proxy adds what is needed, or the database has a key.
    Nobody
    /// The service account it runs as on Google Cloud, or whoever `local_token` is of.
    Google { local_token: str = "" }
    /// The managed identity it has in Azure.
    Azure { who: agent.models.AzureIdentity }
    /// An Entra app that trusts its Google service account.
    Entra { app: agent.models.EntraApp }
}
```

### `agent.server.Denied`

Why a request isn't let in.

```blood
pub struct Denied { why: str }
```

### `agent.server.Fact`

Something the user asked to have remembered.

```blood
pub struct Fact { id: i64, text: str }
```

### `agent.server.Foundry`

`session` is the platform's name for what this container serves. All requests go to the agent `agent`, and
`a2a_url` is the address that others reach it at.

```blood
pub struct Foundry { session: str = "", agent: str = "", a2a_url: str = "" }
```

### `agent.server.Host`

Where the server runs: the header that says who is calling, and what Foundry told if it runs there.

```blood
pub struct Host { header: str = "x-goog-iap-jwt-assertion", foundry: Option<Foundry> = .None }
```

### `agent.server.Limits`

How much the server does at once, and how long it lets things take. `takeovers` says how often another
instance goes on with a run whose own instance has died, and `repairs` how often a run goes on after a
tool has crashed or blocked its worker.

```blood
pub struct Limits { active_runs: u64 = 50, run_ms: u64 = 900000, tool_ms: u64 = 90000, takeovers: i64 = 3, repairs: u64 = 3, line_bytes: u64 = 1048576, grace_ms: u64 = 4000, keep_days: u64 = 90 }
```

### `agent.server.LogEntry`

What the server says about itself while it runs, for those who look after it. Never what was said
in a conversation.

```blood
pub struct LogEntry { severity: Severity = .Info, message: str, run: str = "", about: Vec<(str, str)> = [], counts: Vec<(str, u64)> = [] }
```

### `agent.server.Misconfigured`

Why the server can't start: a setting that is missing or wrong, or a database that can't be used.

```blood
pub struct Misconfigured { why: str }
```

### `agent.server.Severity`

How bad it is. Only an `Error` needs somebody to do something.

```blood
pub enum Severity { Info, Warning, Error }
```

## Functions

### `agent.server.azure_identity_from_env`

Who a program is that runs in Azure. Azure sets one pair of these variables for it, or none.

```blood
pub fn azure_identity_from_env() -> agent.models.AzureIdentity needs { std.sys.Env }
```

### `agent.server.Caller.fit`

The settings for an answer in the form that the program wants, if it wants one. Gemini can't search
the web or run code for such an answer.

```blood
pub fn Caller.fit(c: Caller, config: agent.Config) -> agent.Config
```

### `agent.server.Caller.introduction`

Like [`Caller.preferences`](#agentservercallerpreferences), with the names of the user's documents, for an agent with the tools
of [`Documents`](#agentserverdocuments).

```blood
pub fn Caller.introduction(c: Caller) -> str
```

### `agent.server.Caller.preferences`

What the user wants remembered, to add to an agent's instructions, or nothing.

```blood
pub fn Caller.preferences(c: Caller) -> str
```

### `agent.server.Config.from_env`

Reads the settings that docs/server.md lists from the environment.

```blood
pub fn Config.from_env() -> Config needs { std.sys.Env } fails { Misconfigured }
```

### `agent.server.run_app`

Serves the application's agents, configured by the environment. The same program is started
again with the argument `worker` for each run.

```blood
pub fn run_app() -> u8 needs { Agents, std.sys.Host, std.tasks.Tasks, http.HostLookup }
```

### `agent.server.serve`

Runs the server until it's told to stop. [`run_app`](#agentserverrun_app) is easier: it reads the settings and provides all
that this needs.

```blood
pub fn serve(move config: Config) needs { Agents, Log, SignIn, Traces, agent.models.Embeddings, std.sys.Host, std.tasks.Tasks, http.HostLookup } fails { Misconfigured }
```

## Constants

### `agent.server.BYTES_IN_RUNS`

A worker needs about seven times the size of its files and messages, and the server almost as much
while it passes them on. This keeps both within the memory of `deploy/service.yaml`.

```blood
pub const BYTES_IN_RUNS: u64 = 32000000
```

### `agent.server.DOCUMENT_TOOLS`

The names of [`Documents`](#agentserverdocuments)' tools, to leave them out for users without documents.

```blood
pub const DOCUMENT_TOOLS: Vec<str> = ["search_documents", "read_document"]
```

### `agent.server.READER`

The agent that turns documents into text, if the application has one. It gets the document as a
file, and what it answers is made searchable.

```blood
pub const READER: str = "document reader"
```

### `agent.server.READER_TURNS`

How often the [`READER`](#agentserverreader) may answer before a document counts as too long.

```blood
pub const READER_TURNS: u64 = 6
```
