# `agent`

The core: messages, tools, the agent loop, workflows, graphs, teams and approval. It does no input or output of its own.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.Computer`

A computer that a model may use. Give it one of its own, with nothing on it that it shouldn't see or do:
what is on a screen can talk a model into things.

```blood
pub shareable service Computer {
    fn act(action: Action) fails { ToolError }
    fn look() -> Screen fails { ToolError }
}
```

### `agent.Crew`

Does what a manager asks a colleague to do, in the step it is given, usually with [`ask`](#agentask).

```blood
pub shareable service Crew { fn work(step: str, who: str, task: str) -> str fails { RunError } }
```

### `agent.Events`

Where a run reports its progress, including text while the model is still writing. `step` is the
step of a workflow in which it happened, or empty for the conversation itself. It also passes on
what the user says meanwhile.

```blood
pub shareable service Events {
    fn emit(step: str, event: Event)
    /// Returns once every event so far is saved, wherever that matters. Called before a tool that
    /// must not run twice.
    fn commit()
    /// What the user has added since the run began, or since this was last asked.
    fn heard() -> Vec<Message>
    /// Asks a person about each of `proposals`, and returns once all are decided. What isn't
    /// approved is never done.
    fn decide(step: str, proposals: Vec<Proposal>) -> Vec<Decision>
}
```

### `agent.Model`

One model API. A layer emits `Event.TextDelta` in the request's step while text arrives, and returns the whole reply.

```blood
pub shareable service Model { fn reply(request: Request) -> Reply fails { ModelFailure } }
```

### `agent.Nodes`

Does what the nodes of a graph are for. Each should do its work in the step it is given, usually
with [`ask`](#agentask) or [`step`](#agentstep), so that a resumed run repeats nothing. A node that is visited again gets
a new step: `check/1`, `check/2`.

```blood
pub shareable service Nodes { fn visit(v: Visit) -> Sent fails { RunError } }
```

### `agent.Recorded`

What [`Events.Record`](#agenteventsrecord) has kept: the events of one step, or of the conversation itself if `step` is empty.

```blood
pub shareable service Recorded { fn events(step: str) -> Vec<Event> }
```

### `agent.Script`

What the pretend model was asked, in order. See [`Model.Script`](#agentmodelscript).

```blood
pub shareable service Script { fn requests() -> Vec<Request> }
```

### `agent.Steps`

Knows which steps of this run are done.

```blood
pub shareable service Steps {
    /// Begins a step. Every step in a run needs its own name.
    fn begin(step: str) -> StepProgress fails { RunError }
}
```

### `agent.Toolbox`

The tools that a run can use. Layers put toolboxes on top of each other, and each one offers its own tools
and those below it.

```blood
pub shareable service Toolbox {
    /// The tools as they are now. Asked before every turn, so tools may come and go during a run.
    fn specs() -> Vec<ToolSpec>
    fn call(name: str, args: str) -> str fails { ToolError }
}
```

## Layers

### `agent.Events.ApproveAll`

Approves everything, for programs that nobody watches and whose tools are safe to leave alone.

```blood
pub layer Events.ApproveAll: Events needs { Events }
```

### `agent.Events.Ignore`

Shows nothing and saves nothing, and has nobody to ask, so whatever needs approval is declined.

```blood
pub layer Events.Ignore: Events
```

### `agent.Events.Record`

Keeps every event, for tests.

```blood
pub layer Events.Record: Events, Recorded
```

### `agent.Model.Fallback`

Asks the next of `others` when a model is missing, blocked or overloaded, or refuses, unless the
user has already seen part of its answer. The models must share one API. Later requests start
with the model that answered, so a run doesn't go back and forth.

```blood
pub layer Model.Fallback(others: Vec<str>): Model needs { Model, Events }
```

### `agent.Model.Retry`

Tries again after temporary failures, unless the user has already seen part of the answer.

```blood
pub layer Model.Retry(policy: RetryPolicy): Model needs { Model, std.sys.Clock }
```

### `agent.Model.Script`

Plays back fixed replies in order and records what it was asked.

```blood
pub layer Model.Script(move steps: Vec<ScriptStep>): Model, Script needs { Events }
```

### `agent.Steps.Of`

The steps of a run that got as far as `progress`.

```blood
pub layer Steps.Of(progress: Progress): Steps
```

### `agent.Toolbox.Agent`

Offers another agent as a tool. It works with the toolboxes and the model below this layer, and
sees only the question it is asked. An interrupted call is asked again only if all its tools are
safe to retry. It doesn't get the tools that a person has to approve, since a call can't wait for
that: give those to the agent itself, or let the other one work in a step of a workflow.

```blood
pub layer Toolbox.Agent(name: str, about: str, config: Config): Toolbox needs { Toolbox, Model, Events, std.tasks.Tasks }
```

### `agent.Toolbox.Allow`

Offers only the named tools from the toolboxes below it.

```blood
pub layer Toolbox.Allow(names: Vec<str>): Toolbox needs { Toolbox }
```

### `agent.Toolbox.AskFirst`

Has a person approve each call of the named tools of the toolboxes below it, and of any agent there
that could use one of them by itself. To have those calls shown one by one, put this layer below that agent.

```blood
pub layer Toolbox.AskFirst(names: Vec<str>): Toolbox needs { Toolbox }
```

### `agent.Toolbox.AtMost`

Limits how often one tool of the toolboxes below it may be used to answer a question.

```blood
pub layer Toolbox.AtMost(name: str, calls: u64): Toolbox needs { Toolbox }
```

### `agent.Toolbox.Empty`

No tools. Every pile of toolboxes stands on this one.

```blood
pub layer Toolbox.Empty: Toolbox
```

### `agent.Toolbox.HandOver`

Lets the model hand the conversation over to one of `colleagues`, who then talks to the user. See [`team`](#agentteam).

```blood
pub layer Toolbox.HandOver(colleagues: Vec<Colleague>): Toolbox needs { Toolbox }
```

### `agent.Toolbox.OfCaller`

Adds tools that only the program that asked can use, such as one that changes what its page shows.
When the model calls one, the run ends with `LeftToCaller`. The caller does what was asked for,
and goes on by answering a message with the role `tool` that holds the results. A tool below this
one with the same name comes first.

```blood
pub layer Toolbox.OfCaller(tools: Vec<ToolSpec>): Toolbox needs { Toolbox }
```

### `agent.Toolbox.OfComputer`

Lets the model use a [`Computer`](#agentcomputer). It does what the model asks for in order, and answers with a picture
of the screen after that. With `needs_approval`, a person sees each step before it's taken.

```blood
pub layer Toolbox.OfComputer(needs_approval: bool): Toolbox needs { Toolbox, Computer }
```

### `agent.Toolbox.Trusting`

Says what the named tools of the toolboxes below it are worth, such as those of an MCP server.

```blood
pub layer Toolbox.Trusting(rules: Vec<ToolTrust>): Toolbox needs { Toolbox }
```

### `agent.Toolbox.Without`

Leaves out the named tools of the toolboxes below it.

```blood
pub layer Toolbox.Without(names: Vec<str>): Toolbox needs { Toolbox }
```

### `agent.Toolbox.WithoutAsking`

Lets the model use the named tools of the toolboxes below it without asking anyone.

```blood
pub layer Toolbox.WithoutAsking(names: Vec<str>): Toolbox needs { Toolbox }
```

## Types

### `agent.Action`

One thing to do on a computer. Positions are in the pixels of the pictures of its screen.

```blood
pub enum Action {
    /// `button` is left, right, middle, back or forward. `holding` are keys to hold down meanwhile.
    Click { at: Point, button: str = "left", times: u64 = 1, holding: Vec<str> = [] }
    /// Moves the pointer.
    Point { at: Point }
    Drag { path: Vec<Point> }
    /// Turns the wheel, down and to the right if the numbers are above zero.
    Scroll { at: Point, right: i64, down: i64 }
    Write { text: str }
    /// Presses keys together, such as CTRL and C.
    Press { keys: Vec<str>, hold_ms: u64 = 0 }
    Wait { ms: u64 }
    /// Only looks at the screen.
    Look
}
```

### `agent.Answer`

An answer read as a value.

```blood
pub struct Answer<T> { value: T, outcome: Outcome }
```

### `agent.Approval`

Which of another program's tools a person has to approve, by the names they have there.

```blood
pub enum Approval {
    Never
    Always
    /// Only those that the program doesn't mark as changing nothing.
    UnlessReadOnly
    /// The rest are treated as in `UnlessReadOnly`.
    Listed { always: Vec<str>, never: Vec<str> }
}
```

### `agent.Colleague`

An agent that others can hand the conversation over to. `about` says what for.

```blood
pub struct Colleague { name: str, about: str }
```

### `agent.ComputerUse`

What a model asks for in one call of the tool [`COMPUTER`](#agentcomputer).

```blood
pub struct ComputerUse { actions: Vec<Action>, doubts: Vec<Doubt> = [] }
```

### `agent.Config`

An agent: its model, its instructions, and what it may do. Its tools come from the [`Toolbox`](#agenttoolbox).

```blood
pub struct Config {
    model: str
    /// Named in traces, in the words of OpenTelemetry: `gcp.vertex_ai`, `anthropic`, `openai`.
    provider: str = ""
    system: str = ""
    max_turns: u64 = 20
    /// Reasoning counts too, so a low limit can cut an answer off before it starts.
    max_output_tokens: u64 = 16000
    effort: Option<Effort> = .None
    /// How freely the model picks its words, from 0. Newer Claude and OpenAI models refuse it.
    temperature: Option<f64> = .None
    /// Another way to say how freely, as the share of the likeliest words to pick from. Set only one.
    top_p: Option<f64> = .None
    /// `Always` and `Only` hold until the model has used a tool, so that it can answer after that. Claude can
    /// only be asked to, since its newest models refuse to be made to.
    tool_choice: ToolChoice = .Auto
    /// Lets the provider search the web, where the model's layer supports it.
    web_search: bool = false
    /// Lets the provider run code for the model, away from everything here, for calculations and
    /// charts. So far that is Gemini, OpenAI in the Responses format, and Claude on Anthropic's own API.
    run_code: bool = false
    /// More tools that the provider runs itself.
    remote: Vec<RemoteTool> = []
    /// Has the model say which passages of the files in the conversation it relies on, where its provider
    /// can. So far that is Claude.
    cites_files: bool = false
    /// Shows what the model is thinking, in the provider's own summary.
    show_thoughts: bool = false
    /// The JSON Schema of an object that every answer has to be, if it isn't empty. [[run_for]] and
    /// [[ask_for]] write it for you and read the answer too.
    answer_schema: str = ""
    /// Conversations that have grown beyond about this many tokens are shortened before a new
    /// question is answered. See [[shortened]]. Zero never shortens them.
    shorten_above: u64 = 100000
    /// Sent along with every question that a step of a workflow asks. See [[ask]].
    files: Vec<Part> = []
    /// Told to the model after the user's words in every message with files, where it follows an
    /// instruction best. It isn't kept in the conversation.
    note_after_files: str = ""
    /// Hides what a stranger may have written from the model, and has a person decide when that could
    /// have led to a tool call. Every tool should say what its results are worth. See [[Trust]].
    guard: Option<Guard> = .None
    /// Gives the agent a to-do list. See [[todos_in]].
    keeps_todos: bool = false
    /// Ways of working that the agent can change between. It starts in the first.
    modes: Vec<Mode> = []
    /// Lets the agent ask the user a question in the middle of its work, and wait for the answer.
    asks_user: bool = false
    /// Lets the agent write short programs that call its tools, for work that takes many calls: it only gets
    /// to read what a program prints, and not every result on the way. See [[Programs]].
    programs: Option<Programs> = .None
    /// When the agent has finished.
    until: Until = .Answered
    /// Once it has used this many tokens, it isn't told to go on any more. Zero means no limit.
    most_tokens: u64 = 0
}
```

### `agent.Decision`

The answer to the [`Proposal`](#agentproposal) with the same `id`. `note` is what the person said about it, if anything.
`answer` is the form as they filled it in, as JSON.

```blood
pub struct Decision { id: str, verdict: Verdict, note: str = "", answer: str = "" }
```

### `agent.Doubt`

What a provider wants a person to agree to first, because something on the screen looks like a trick.

```blood
pub struct Doubt { id: str, code: str = "", message: str = "" }
```

### `agent.Edge`

Leads from one node of a [`Graph`](#agentgraph) to another. With `when`, only what was sent with that choice
goes this way.

```blood
pub struct Edge { from: str, to: str, when: str = "" }
```

### `agent.Effort`

How long the model thinks before it answers.

```blood
pub enum Effort { low, medium, high }
```

### `agent.Event`

What happens during a run, in the order in which it happens. See [`Events`](#agentevents).

```blood
pub enum Event {
    TextDelta { text: str }
    /// More of what the model is thinking, if [[Config]] asks for that.
    ThoughtDelta { text: str }
    ToolStarted { id: str, name: str, args: str }
    /// See `Part.ToolResult`.
    ToolFinished { id: str, content: str, is_error: bool, label: Option<Label> = .None, note: str = "" }
    /// The program that asked has to use this tool itself.
    ToolLeft { id: str, name: str, args: str }
    MessageAdded { message: Message }
    /// The model's turn has begun. `provider` and `model` are the names in the run's [[Config]].
    /// `system` holds its instructions and `tools` the names of what it can use.
    ModelAsked { provider: str, model: str, system: str = "", tools: Vec<str> = [] }
    /// The model's turn has ended with an answer.
    TokensUsed { usage: Usage }
    StepStarted { step: str }
    /// `result` is JSON.
    StepFinished { step: str, result: str }
    /// The workflow may go on without it. A resumed run tries it again.
    StepFailed { step: str }
    /// From now on, `summary` stands for all but the last `kept` messages before this run's question.
    /// See [[shortened]].
    HistoryShortened { summary: str, kept: u64 }
}
```

### `agent.FromPerson`

What a person filled in. Without a `value`, `verdict` says why.

```blood
pub struct FromPerson<T> { value: Option<T>, verdict: Verdict, note: str = "" }
```

### `agent.Graph`

A workflow as nodes and the ways between them. It holds only names, so it can be checked, drawn
and tested without running anything. What each node does is up to [`Nodes`](#agentnodes).

```blood
pub struct Graph {
    start: str
    edges: Vec<Edge>
    /// Nodes that wait until every node that leads to them has sent something.
    joins: Vec<str> = []
    /// Graphs may go in circles, until this many nodes have worked.
    most_visits: u64 = 100
    /// Comes before the name of every step, to tell the steps of a graph inside another one apart.
    prefix: str = ""
}
```

### `agent.Guard`

Keeps strangers' instructions from doing harm. See [`Config`](#agentconfig).

```blood
pub struct Guard {
    /// Has a person decide about a call that breaks a rule. Otherwise such calls are never made.
    asks: bool = true
    /// What the files that the user attaches are worth. The model always reads them.
    files: Label = Label { integrity: .untrusted, secrecy: .private }
}
```

### `agent.Integrity`

Whether something can hold instructions from a stranger.

```blood
pub enum Integrity { trusted, untrusted }
```

### `agent.Label`

Who could have written something, and who may get to see it. See [`Guard`](#agentguard).

```blood
pub struct Label { integrity: Integrity = .trusted, secrecy: Secrecy = .public }
```

### `agent.Link`

A page, or a place in a document. `page` counts from 1, and `quote` is the passage in question.

```blood
pub struct Link { title: str, url: str = "", file: str = "", page: u64 = 0, quote: str = "" }
```

### `agent.ManagerLimits`

How long [`manage`](#agentmanage) may go on, and how many colleagues may work at the same time.

```blood
pub struct ManagerLimits {
    most_rounds: u64 = 6
    /// After this many rounds in a row without progress, the manager makes a new plan.
    most_stalls: u64 = 1
    most_plans: u64 = 2
    most_at_once: u64 = 4
}
```

### `agent.Mark`

The message's text up to byte `end` relies on the link number `link`.

```blood
pub struct Mark { end: u64, link: u64 }
```

### `agent.Message`

One turn of a conversation. A list of them is all that has to be kept to go on with it later.

```blood
pub struct Message { role: Role, parts: Vec<Part> }
```

### `agent.Mode`

A way of working that the agent can change to, such as planning before it does anything. The first of
[`Config`](#agentconfig)'s `modes` is the one it starts in.

```blood
pub struct Mode {
    name: str
    /// When to use it, for the model.
    about: str
    /// What to do in it.
    instructions: str
    /// The only tools it can use then. Empty means all.
    tools: Vec<str> = []
    /// Has the user approve the change to it, such as from planning to doing.
    needs_approval: bool = false
}
```

### `agent.ModelError`

Why a model gave no answer, in the same words for every provider.

```blood
pub enum ModelError {
    RateLimited { retry_after_ms: Option<u64> }
    Overloaded
    Timeout
    Transport { why: str }
    ContextTooLong
    Refused { why: str }
    Auth
    /// The provider doesn't have the model, or doesn't offer it to this account.
    UnknownModel
    BadRequest { why: str }
}
```

### `agent.ModelFailure`

`text_sent` is true once any of the answer has been emitted, so a retry would repeat it.

```blood
pub struct ModelFailure { error: ModelError, text_sent: bool = false }
```

### `agent.Outcome`

How a run ended. `added` is everything it added to the conversation, with the question first: keep that to
go on later.

```blood
pub struct Outcome { text: str, stop: Stop, added: Vec<Message>, usage: Usage, turns: u64 }
```

### `agent.Output`

What came out at a node that nothing followed.

```blood
pub struct Output { node: str, text: str }
```

### `agent.Part`

A piece of a message. Which kinds a model gets to see again depends on the kind.

```blood
pub enum Part {
    Text { text: str }
    ToolCall { id: str, name: str, args: str }
    /// `note` is what a person said when they approved the call. `label` is there if a [[Guard]] was.
    ToolResult { id: str, content: str, is_error: bool, label: Option<Label> = .None, note: str = "" }
    /// Provider data that must be sent back unchanged, such as signed reasoning.
    Opaque { provider: str, json: str }
    /// A picture, PDF, recording or text from the user, or a picture that the model made. `data` is
    /// base64, or empty where it is kept elsewhere under `id`. It can also say where the provider finds
    /// it: `https://…`, `gs://…`, or `openai:ID` and `anthropic:ID` for a file that is kept there.
    File { id: str, name: str, media_type: str, data: str }
    /// What the answer is based on: pages that the provider's web search found, and documents. Models
    /// don't get it back.
    ///
    /// `suggestions` is HTML that Google requires to be shown with the answer, exactly as it is. It
    /// isn't safe to put into a page, so give it a frame of its own.
    Sources { links: Vec<Link>, marks: Vec<Mark>, suggestions: str }
    /// A summary of what the model was thinking. Models don't get it back.
    Thought { text: str }
    /// Code that the provider ran for the model, and what it printed. Models don't get it back.
    Code { language: str, code: str, output: str, failed: bool }
    /// A tool that the provider used itself, such as one of an MCP server. Models don't get it back.
    Used { name: str, args: str, output: str, failed: bool }
}
```

### `agent.Point`

A place on a computer's screen, counted in pixels from its top left corner.

```blood
pub struct Point { x: i64, y: i64 }
```

### `agent.Programs`

What the programs that an agent writes can do. They can't call the tools that a person has to approve, nor
those that belong to the program that asked. See [`Config`](#agentconfig).

```blood
pub struct Programs {
    /// The only tools that programs can call. Empty means all that they may.
    tools: Vec<str> = []
    /// What time it is for programs, as microseconds since 1970 in UTC. Give the time at which the run began,
    /// since a program that is interrupted starts over and has to do the same again. Without it, they have
    /// no clock.
    now: Option<i64> = .None
    /// How many calls a program can make.
    most_calls: u64 = 200
    /// How many steps of its own a program can take. A second is enough for some 50 million.
    most_steps: u64 = 200000000
    most_bytes: u64 = 32000000
    /// How much a program can print, in bytes. The agent has to read it.
    most_output: u64 = 30000
}
```

### `agent.Progress`

How far an interrupted run got: its messages so far, what is known about the tool calls in the
last one, including what a person was asked and decided about them, and the steps of its workflow if it is one.
`turns_forgiven` don't count towards `max_turns`, because the user asked to continue after them.

```blood
pub struct Progress { added: Vec<Message>, started: Vec<str> = [], results: Vec<Part> = [], asked: Vec<str> = [], decisions: Vec<Decision> = [], turns_forgiven: u64 = 0, steps: Vec<StepProgress> = [] }
```

### `agent.Proposal`

What a person has to approve before it's done: a tool call, or in a workflow whatever `what` says.
With a tool call, `what` says why this one is asked about although the tool can be used freely
otherwise, so approving the tool once and for all doesn't cover it.

If there is a `form`, it's a question instead, and `what` is the question. The form is the JSON Schema
of the object that they have to fill in.

```blood
pub struct Proposal { id: str, name: str = "", args: str = "", what: str = "", form: str = "" }
```

### `agent.Remark`

What one agent said in a discussion.

```blood
pub struct Remark { speaker: str, text: str }
```

### `agent.RemoteApproval`

Which calls to an MCP server a person has to approve first. Not every provider can wait for that, and
those that can't fail the request unless it's `NoCall`.

```blood
pub enum RemoteApproval {
    EachCall
    AllBut { tools: Vec<str> }
    NoCall
}
```

### `agent.RemoteTool`

A tool that the model's provider runs itself. Each layer for a model says which ones it can offer, and
fails a request that asks for another.

```blood
pub enum RemoteTool {
    /// Looks things up in documents that are kept at the provider. `stores` are its names for collections
    /// of documents. Zero for `most_results` leaves that to the provider.
    FileSearch { stores: Vec<str>, most_results: u64 = 0 }
    /// Draws pictures. An empty `size` leaves it to the model.
    DrawPictures { size: str = "" }
    /// Uses the tools of an MCP server that the provider connects to, so it has to be on the internet. The
    /// provider gets `token`, if there is one, and keeps it from the model.
    ///
    /// With a [[Guard]], a person approves each call. Without a provider that can wait for that, the server is
    /// only offered if its `trust` says that nothing a stranger wrote can do harm with it.
    Mcp { name: str, url: str, token: str = "", only: Vec<str> = [], approval: RemoteApproval = .EachCall, trust: Trust = Trust { takes_up_to: .public } }
}
```

### `agent.Reply`

What a model answered, once all of it has arrived.

```blood
pub struct Reply { parts: Vec<Part>, stop: Stop, usage: Usage = Usage {} }
```

### `agent.Request`

What a model is asked, in the same form for every provider.

```blood
pub struct Request {
    model: str
    /// Named in traces. See [[Config]].
    provider: str = ""
    system: str
    messages: Vec<Message>
    tools: Vec<ToolSpec>
    max_output_tokens: u64
    /// The provider's own default if not set.
    effort: Option<Effort> = .None
    /// How freely the model picks its words, from 0. Newer Claude and OpenAI models refuse it.
    temperature: Option<f64> = .None
    top_p: Option<f64> = .None
    tool_choice: ToolChoice = .Auto
    /// JSON Schema that the final answer must follow, if it isn't meant to be read as text.
    answer: Option<str> = .None
    /// Whether the provider may search the web. A layer that can't offer it fails the request.
    web_search: bool = false
    run_code: bool = false
    remote: Vec<RemoteTool> = []
    cites_files: bool = false
    show_thoughts: bool = false
    /// The step in which text is reported. See [[Events]].
    step: str = ""
}
```

### `agent.RetryPolicy`

How [`Model.Retry`](#agentmodelretry) tries again. The delay doubles each time, up to the longest one, unless the provider
says how long to wait.

```blood
pub struct RetryPolicy { max_retries: u64 = 4, first_delay_ms: u64 = 500, longest_delay_ms: u64 = 30000 }
```

### `agent.Role`

Who a message is from. The results of tools have a role of their own.

```blood
pub enum Role { user, assistant, tool }
```

### `agent.RunError`

Why a run ended without an answer.

```blood
pub enum RunError {
    Model { error: ModelError }
    TooManyTurns { limit: u64 }
    /// The reply hit the output limit inside a tool call, whose arguments may be incomplete.
    CutOff
    DuplicateTool { name: str }
    UnknownAgent { name: str }
    /// For a layer around the agents that doesn't let a run start or end. The user sees `why`.
    NotAllowed { why: str }
    /// A workflow's graph can't be run. See [[Graph.problem]].
    BadGraph { why: str }
    /// Two steps of a workflow have the same name, or one has none.
    RepeatedStep { step: str }
    /// The model's answer, or a saved one, doesn't have the type that the workflow asked for.
    Unusable { step: str, why: str }
}
```

### `agent.Schema`

Describes a type to a model as JSON Schema. `@derive(agent.Schema)` covers structs, whose field
comments become descriptions, and enums without data.

```blood
pub trait Schema { fn json_schema() -> str }
```

### `agent.Screen`

A picture of a computer's screen.

```blood
pub struct Screen { media_type: str, data: Vec<u8> }
```

### `agent.ScriptStep`

What the pretend model does with one request. See [`Model.Script`](#agentmodelscript).

```blood
pub enum ScriptStep { Reply { reply: Reply }, Fail { failure: ModelFailure } }
```

### `agent.Secrecy`

Who may see something, from anyone to nobody but this user.

```blood
pub enum Secrecy { public, private, user_only }
```

### `agent.Sent`

What a node sends on. `choice` decides between ways that have a `when`.

```blood
pub struct Sent { text: str, choice: str = "" }
```

### `agent.StepProgress`

What an interrupted attempt had done in one step: its result as JSON if it finished, and
otherwise how far the agent in it got. `begun` is how often it was begun, and `is_open` whether the last
time was interrupted. `programs` are the steps of the programs that the agent wrote.

```blood
pub struct StepProgress { step: str, result: Option<str> = .None, added: Vec<Message> = [], started: Vec<str> = [], results: Vec<Part> = [], asked: Vec<str> = [], decisions: Vec<Decision> = [], turns_forgiven: u64 = 0, begun: u64 = 0, is_open: bool = false, programs: Vec<StepProgress> = [] }
```

### `agent.Stop`

Why a reply or a run ended.

```blood
pub enum Stop {
    EndTurn
    ToolUse
    MaxTokens
    /// The provider has to be asked again with its unfinished message, to go on with that.
    Paused
    /// The agent passed the conversation on. See [[team]].
    HandedOver
    /// The model wants a tool that only the program that asked can use. See [[Toolbox.OfCaller]].
    LeftToCaller
}
```

### `agent.Todo`

An item on an agent's to-do list. `how` says how it went, once it's done. See [`todos_in`](#agenttodos_in).

```blood
pub struct Todo { id: u64, title: str, is_done: bool = false, how: str = "" }
```

### `agent.tool`

Marks one operation of a `@derive(agent.Tools)` service with `safe_to_retry: true`, `most_calls: 3`
or `needs_approval: true`, or several of them: `@agent.tool(needs_approval: true)`. See [`ToolSpec`](#agenttoolspec).
For a [`Guard`](#agentguard), there are also the fields of [`Trust`](#agenttrust): `results: .trusted`, `secrecy: .private`,
`takes_untrusted: true` and `takes_up_to: .public`.

```blood
pub trait tool {}
```

### `agent.ToolChoice`

Whether the model has to use a tool, or may not.

```blood
pub enum ToolChoice {
    Auto
    Never
    /// At least one. Newer Claude models refuse this and `Only`.
    Always
    Only { tool: str }
}
```

### `agent.ToolError`

What the model is told when a tool fails.

```blood
pub struct ToolError { why: str }
```

### `agent.Tools`

Turns every operation of a service into a tool, as `layer {T}.Tools: agent.Toolbox`.

```blood
pub trait Tools {}
```

### `agent.ToolSpec`

`most_calls` is how often the model may use the tool to answer one question. Zero means no limit.
`is_callers` is for tools of the program that asked. See [`Toolbox.OfCaller`](#agenttoolboxofcaller). With `needs_approval`, a
person has to approve each call before it's made. See `Events.decide`. `uses` are the tools that it
can use by itself, without asking anyone. `trust` is for a [`Guard`](#agentguard). `returns` is the JSON Schema of the
results, for those who write [`Programs`](#agentprograms), if they are JSON and somebody said so.

```blood
pub struct ToolSpec { name: str, description: str, schema: str, safe_to_retry: bool = false, most_calls: u64 = 0, is_callers: bool = false, needs_approval: bool = false, uses: Vec<str> = [], trust: Trust = Trust {}, returns: str = "" }
```

### `agent.ToolTrust`

What the tool with this name is worth. See [`Toolbox.Trusting`](#agenttoolboxtrusting).

```blood
pub struct ToolTrust { tool: str, trust: Trust }
```

### `agent.Trust`

What a tool's results are worth, and what may go into it. This only matters with [`Guard`](#agentguard).

```blood
pub struct Trust {
    /// Whether nobody else could have written the results. If that isn't said, they aren't trusted.
    results: Option<Integrity> = .None
    /// How secret the results are.
    secrecy: Secrecy = .public
    /// Whether it may be used with what a stranger wrote, or by a model that has read such a thing. Only
    /// say so if no use of it can do harm.
    takes_untrusted: bool = false
    /// The most secret that may go into it. For a tool that sends something to others, that is `public`.
    takes_up_to: Secrecy = .user_only
}
```

### `agent.Until`

When an agent has finished. If it stops before that, it is told to go on.

```blood
pub enum Until {
    /// Once it answers without using a tool.
    Answered
    /// Once nothing is left on its to-do list. Needs [[Config]]'s `keeps_todos`.
    TodosDone { most_rounds: u64 = 10 }
    /// Once another look by the same model finds that `aim` is met.
    Judged { aim: str, most_rounds: u64 = 5 }
}
```

### `agent.Usage`

The tokens that a model used, which is what providers charge for.

```blood
pub struct Usage {
    /// Everything the model read, including what came from the provider's cache.
    input_tokens: u64 = 0
    /// Everything it wrote, including reasoning.
    output_tokens: u64 = 0
    cached_input_tokens: u64 = 0
}
```

### `agent.Verdict`

`unanswered` means that the person wrote something else instead of deciding.

```blood
pub enum Verdict { approved, declined, unanswered, nobody_to_ask }
```

### `agent.Visit`

One node's turn. `inputs` holds one message, or for a node that joins, one from each node before
it in the order of the graph's edges.

```blood
pub struct Visit { step: str, node: str, inputs: Vec<str> }
```

## Functions

### `agent.Approval.covers`

Whether a person has to approve the tool `name`. `read_only` is what its maker says of it.

```blood
pub fn Approval.covers(a: Approval, name: str, read_only: bool) -> bool
```

### `agent.approve`

Has a person approve something in a step of its own, such as a plan before the work begins, and
waits for the answer. `what` is all they get to see, so it has to say everything that matters. The
answer is only for that text: if it's another one when the run goes on, they are asked again. So
put it together from the results of saved steps.

```blood
pub fn approve(name: str, what: str) -> Decision needs { Steps, Events } fails { RunError }
```

### `agent.ask`

Lets an agent work on `input` in a step of its own, outside the conversation. If it is
interrupted, it goes on from its last message or tool call, like any other run.

```blood
pub fn ask(step: str, config: Config, input: str) -> str needs { Model, Toolbox, Events, Steps, std.tasks.Tasks } fails { RunError }
```

### `agent.ask_after`

Like [`ask`](#agentask), in a conversation that the workflow keeps itself. `said` is what was said in it before.

```blood
pub fn ask_after(step: str, config: Config, said: [Message], input: str) -> str needs { Model, Toolbox, Events, Steps, std.tasks.Tasks } fails { RunError }
```

### `agent.ask_each`

Asks the same agent about every input, up to eight at a time, in steps named `step/1` and up.
The answers keep the order of the inputs, and one that fails doesn't stop the others.

```blood
pub fn ask_each(step: str, config: Config, inputs: [str]) -> Vec<Result<str, RunError>> needs { Model, Toolbox, Events, Steps, std.tasks.Tasks }
```

### `agent.ask_for`

Like [`ask`](#agentask), but the answer is a value instead of text.
The model gets a second chance if its answer can't be read as a `T`.

```blood
pub fn ask_for<T: std.Json + Schema>(step: str, config: Config, input: str) -> T needs { Model, Toolbox, Events, Steps, std.tasks.Tasks } fails { RunError }
```

### `agent.ask_in_form`

Like [`ask_person`](#agentask_person), with the form as a JSON Schema of an object, for programs that only know at run time
what they need. The answer is JSON that fits it. An empty `form` only asks for a yes or a no.

```blood
pub fn ask_in_form(name: str, what: str, form: str) -> Decision needs { Steps, Events } fails { RunError }
```

### `agent.ask_person`

Has a person answer `question` in a step of its own, and waits for that. They fill in a form with the
fields of `T`, whose comments they see, or just one field if `T` is a text, a number, a yes or no or a
choice. As in [`approve`](#agentapprove), the answer is only for that question.

```blood
pub fn ask_person<T: std.Json + Schema>(name: str, question: str) -> FromPerson<T> needs { Steps, Events } fails { RunError }
```

### `agent.Decision.is_approved`

Whether the person said yes. Anything else counts as a no.

```blood
pub fn Decision.is_approved(d: Decision) -> bool
```

### `agent.derive_schema`

What `@derive(agent.Schema)` runs. See [`Schema`](#agentschema).

```blood
pub fn derive_schema(s: std.meta.Schema) -> std.meta.DerivePlan fails { std.meta.Refused }
```

### `agent.derive_tools`

What `@derive(agent.Tools)` runs. See [`Tools`](#agenttools).

```blood
pub fn derive_tools(s: std.meta.Schema) -> std.meta.DerivePlan fails { std.meta.Refused }
```

### `agent.discuss`

Lets several agents discuss a question. `next` picks who speaks, and ends the discussion with
nobody. `speak` gets a name for its step, who speaks, and what has been said, and usually calls [`ask`](#agentask).

```blood
pub fn discuss(question: str, most_remarks: u64, next: (Vec<Remark>) -> Option<str> fails E, speak: (str, str, str) -> str fails E) -> Vec<Remark> fails E
```

### `agent.estimated_tokens`

A guess that is good enough to tell a long conversation from a short one. Files don't count, since
shortening keeps them.

```blood
pub fn estimated_tokens(messages: [Message]) -> u64
```

### `agent.Graph.chain`

Every node after the one before it.

```blood
pub fn Graph.chain(nodes: Vec<str>) -> Graph
```

### `agent.Graph.mermaid`

The graph as a Mermaid diagram, which GitHub and many editors draw.

```blood
pub fn Graph.mermaid(g: Graph) -> str
```

### `agent.Graph.nodes`

The names of all nodes, with the start first.

```blood
pub fn Graph.nodes(g: Graph) -> Vec<str>
```

### `agent.Graph.problem`

What is wrong with the graph, or nothing.

```blood
pub fn Graph.problem(g: Graph) -> Option<str>
```

### `agent.Graph.side_by_side`

`first`, then all of `side_by_side` at the same time, then `last` with what they all sent.

```blood
pub fn Graph.side_by_side(first: str, side_by_side: Vec<str>, last: str) -> Graph
```

### `agent.holder`

Who has the conversation after `messages`, which began with `first`.

```blood
pub fn holder(first: str, messages: [Message]) -> str
```

### `agent.is_drawn_by_hand`

Whether the message has pictures that the model drew itself, instead of with code. It's shown those again,
so that it can go on with them.

```blood
pub fn is_drawn_by_hand(m: Message) -> bool
```

### `agent.is_for_readers`

Whether an opaque part of this kind tells those who read the conversation something, and not a provider.

```blood
pub fn is_for_readers(provider: str) -> bool
```

### `agent.Label.with`

The label of both together, which is the stricter one.

```blood
pub fn Label.with(a: Label, b: Label) -> Label
```

### `agent.manage`

Lets a manager plan how to answer a question, give work to `colleagues`, and go on until their
reports are enough, or until it has reached its limits. `config` is the manager's own.

Returns the reports. The answer is up to the caller, who usually passes them to [`resume`](#agentresume) as
[`minutes`](#agentminutes).

Its steps are called `plan/1`, `review/1` and by the colleagues' names. `prefix` comes before each,
for runs in which more than one team works.

```blood
pub fn manage(config: Config, question: str, colleagues: Vec<Colleague>, limits: ManagerLimits = ManagerLimits {}, prefix: str = "") -> Vec<Remark>
    needs { Model, Toolbox, Events, Steps, Crew, std.tasks.Tasks } fails { RunError }
```

### `agent.Message.is_from_application`

Whether the user didn't write `m`, though it has their role.

```blood
pub fn Message.is_from_application(m: Message) -> bool
```

### `agent.Message.shown_text`

The message's text as its user should see it: with the content that was hidden from the model where it
referred to that. See [`Guard`](#agentguard).

```blood
pub fn Message.shown_text(m: Message) -> str
```

### `agent.Message.text`

All text parts, joined.

```blood
pub fn Message.text(m: Message) -> str
```

### `agent.Message.user`

What a user wrote.

```blood
pub fn Message.user(text: str) -> Message
```

### `agent.Message.user_with`

What a user wrote about `files`, which come first. See `Part.File`.

```blood
pub fn Message.user_with(files: Vec<Part>, text: str) -> Message
```

### `agent.minutes`

A discussion as the agents in it read it.

```blood
pub fn minutes(question: str, remarks: [Remark]) -> str
```

### `agent.mode_in`

The mode that an agent is in after `messages`.

```blood
pub fn mode_in(modes: Vec<Mode>, messages: [Message]) -> Option<Mode>
```

### `agent.mode_message`

Tells the agent that the user has chosen another mode, as a message for the end of its history.

```blood
pub fn mode_message(mode: Mode) -> Message
```

### `agent.ModelError.is_temporary`

Whether the same request may well succeed a little later.

```blood
pub fn ModelError.is_temporary(e: ModelError) -> bool
```

### `agent.nobody_approves`

The answer to each of `proposals` where there is nobody who could approve them.

```blood
pub fn nobody_approves(proposals: [Proposal]) -> Vec<Decision>
```

### `agent.picture_in`

The media type and the base64 data of a result that is a picture.

```blood
pub fn picture_in(content: str) -> Option<(str, str)>
```

### `agent.picture_result`

A tool's result that is a picture. Models that can see it get it as one.

```blood
pub fn picture_result(media_type: str, data: Vec<u8>) -> str
```

### `agent.program_in`

The step whose agent wrote a program, if `step` is where that program's calls are reported.

```blood
pub fn program_in(step: str) -> Option<str>
```

### `agent.program_step`

Where the calls are reported that a program makes, which the agent wrote with the call `call`.

```blood
pub fn program_step(step: str, call: str) -> str
```

### `agent.Progress.files`

The files that came with the question.

```blood
pub fn Progress.files(p: Progress) -> Vec<Part>
```

### `agent.Progress.question`

What the user asked in this run.

```blood
pub fn Progress.question(p: Progress) -> str
```

### `agent.Progress.results_so_far`

What came of the calls in a message whose run ended before all were done, so that the conversation can go on from there. `asked` are the
IDs of the calls that programs made, with what they called.

```blood
pub fn Progress.results_so_far(p: Progress, m: Message, asked: Vec<(str, str)>) -> Message
```

### `agent.remote_name`

The name of a call that the provider makes itself once it's approved.

```blood
pub fn remote_name(server: str, tool: str) -> str
```

### `agent.resume`

Continues a run from `progress`, and takes in what the user adds while it goes on. Finished tool calls are not repeated, and calls that may have
taken effect run again only if they are marked as safe to.

```blood
pub fn resume(config: Config, history: [Message], progress: Progress) -> Outcome needs { Model, Toolbox, Events, std.tasks.Tasks } fails { RunError }
```

### `agent.revealed`

`text` with the content of each result that it refers to, like `[var_0123456789abcdef]`. What isn't in
`messages` stays as it is.

```blood
pub fn revealed(text: str, messages: [Message]) -> str
```

### `agent.run`

Answers `input`, calling tools until the model has nothing more to ask for.

```blood
pub fn run(config: Config, history: [Message], input: str) -> Outcome needs { Model, Toolbox, Events, std.tasks.Tasks } fails { RunError }
```

### `agent.run_for`

Like [`run`](#agentrun), but the answer is a value instead of text. The model gets a second chance if its
answer can't be read as a `T`.

```blood
pub fn run_for<T: std.Json + Schema>(config: Config, history: [Message], input: str) -> Answer<T> needs { Model, Toolbox, Events, std.tasks.Tasks } fails { RunError }
```

### `agent.run_graph`

Runs a graph, and returns what came out where it ended. In each round, every node with a message
works at the same time as the others, and what they send arrives in the next round. It fails if a
node is left waiting for a message that nobody can send any more.

```blood
pub fn run_graph(g: Graph, input: str) -> Vec<Output> needs { Nodes, std.tasks.Tasks } fails { RunError }
```

### `agent.ScriptStep.say`

A reply that ends the turn with `text`.

```blood
pub fn ScriptStep.say(text: str) -> ScriptStep
```

### `agent.ScriptStep.use_tool`

A reply that asks for one tool call.

```blood
pub fn ScriptStep.use_tool(id: str, name: str, args: str) -> ScriptStep
```

### `agent.shortened`

The history, or a summary with the latest messages if it has grown beyond `config.shorten_above`
tokens. The model writes the summary in a step named `summary`. If it can't, nothing is shortened.

[`resume`](#agentresume) does this by itself. Workflows that use the history before that call it first.

```blood
pub fn shortened(config: Config, history: [Message]) -> Vec<Message> needs { Model, Events }
```

### `agent.step`

Does `work` once per run, and saves the result. A resumed run reads the saved result instead.

The name stands for what the step does: after changing that, give it a new name, or runs that
are resumed by a new version will use the old result. Work that was interrupted starts over, so
it must be safe to repeat.

```blood
pub fn step<T: std.Json>(name: str, work: () -> T fails E) -> T needs { Steps, Events } fails { RunError, E }
```

### `agent.step_once`

Like [`step`](#agentstep), but for work that mustn't be done twice, such as a payment. If it was interrupted, nobody
knows whether it was done, so a person decides whether to do it now. None if they don't want that, or
can't be asked. `what` says what the work is.

```blood
pub fn step_once<T: std.Json>(name: str, what: str, work: () -> T fails E) -> Option<T> needs { Steps, Events } fails { RunError, E }
```

### `agent.summary_messages`

How a summary stands in for the messages it replaces. Their files are kept, since the user may ask
about them again, and so is who has the conversation. See [`holder`](#agentholder).

```blood
pub fn summary_messages(summary: str, replaced: [Message]) -> Vec<Message>
```

### `agent.team`

Answers with several agents that pass the conversation between them, using [`Toolbox.HandOver`](#agenttoolboxhandover).
`turn` lets the agent of that name go on from where the run is, usually with [`resume`](#agentresume). The
agent that answered last also gets the user's next question.

```blood
pub fn team(first: str, history: [Message], progress: Progress, turn: (str, Progress) -> Outcome fails E) -> Outcome fails { RunError, E }
```

### `agent.todos_in`

An agent's to-do list, as it is after `messages`. See [`Config`](#agentconfig).

```blood
pub fn todos_in(messages: [Message]) -> Vec<Todo>
```

### `agent.transcript`

A conversation as plain text, without what only matters to a provider.

```blood
pub fn transcript(messages: [Message]) -> str
```

### `agent.turns_in`

How many turns the model has had in `messages`.

```blood
pub fn turns_in(messages: [Message]) -> u64
```

### `agent.Usage.add`

Adds `more` to `total`.

```blood
pub fn Usage.add(mut total: Usage, more: Usage)
```

### `agent.with_summary`

Applies an `Event.HistoryShortened` to the messages it was about.

```blood
pub fn with_summary(history: [Message], summary: str, kept: u64) -> Vec<Message>
```

## Constants

### `agent.COMPUTER`

The tool that shows a model a computer. Its layer in [`Toolbox.OfComputer`](#agenttoolboxofcomputer) is offered in the form that
the provider trained its models on, where it has one.

```blood
pub const COMPUTER: str = "computer"
```

### `agent.FROM_APPLICATION`

Marks a message that this library wrote, and not the user.

```blood
pub const FROM_APPLICATION: str = "application"
```
