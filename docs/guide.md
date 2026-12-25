# Build an agent, step by step

This guide builds an agent for the order desk of a small shop. It looks up orders, pays customers back once you have said yes, remembers what was said, answers letters, and ends up on a server with a chat page. Every step adds one thing.

The finished program is in [apps/guide](../apps/guide), and [a test](../tests/docs_tests.py) runs it. The code below is taken from it. It shows what matters in each step, so keep the files open next to this page: [main.blood](../apps/guide/main.blood), [orders.blood](../apps/guide/orders.blood), [letter.blood](../apps/guide/letter.blood), [clock.blood](../apps/guide/clock.blood) and [server.blood](../apps/guide/server.blood).

**You need** [Blood](https://github.com/anomalyco/blood) 0.0.19, a copy of this repository, and a model. On Linux, use Clang 19: older ones can fail on what Blood generates. The guide uses [Ollama](https://ollama.com), which runs one on your own computer:

```sh
git clone https://github.com/jimmystridh/agent-fx-blood && cd agent-fx-blood
ollama pull qwen3
blood run guide.main -- "Where is my office chair? The order is B04."
```

`MODEL_URL` and `MODEL` choose another server that speaks Chat Completions, and another model.

1. [An agent](#1-an-agent)
2. [A tool](#2-a-tool)
3. [Show what happens](#3-show-what-happens)
4. [Ask before a change](#4-ask-before-a-change)
5. [Remember the conversation](#5-remember-the-conversation)
6. [A workflow](#6-a-workflow)
7. [Tools from an MCP server](#7-tools-from-an-mcp-server)
8. [Test it without a model](#8-test-it-without-a-model)
9. [Put it on a server](#9-put-it-on-a-server)
10. [Use another model](#10-use-another-model)

## 1. An agent

An agent is a model with instructions:

```blood
agent.Config {
    model: std.sys.Env.var("MODEL") ?? "qwen3"
    system: "You work at the order desk of a small shop. Look an order up before you say anything about it. Answer in one or two sentences."
}
```

`agent.run` sends it a question, along with what was said before, and returns when it has answered:

```blood
let outcome = agent.run(desk(), history, question) catch { e => return failed(e) }
```

What the agent works with isn't in the config. `agent.run` *needs* a model, a toolbox and somewhere to report to, and `provide` puts them in place:

```blood
provide { Terminal, agent.models.OpenAiChat(model_url()), agent.Model.Retry(agent.RetryPolicy {}), Orders.Samples, agent.Toolbox.Empty, Orders.Tools } {
```

Each of these is a *layer*, and later ones build on earlier ones. `Terminal` shows what happens (step 3). `OpenAiChat` is the model, and `Model.Retry` goes around it and tries again when the provider is busy. The other three are the tools, which come next. To change something about an agent, you add or swap a layer, and the rest of the program stays as it is.

The program itself begins with what everything else stands on:

```blood
pub fn main() -> u8 {
    provide { std.sys.Host, std.tasks.PoolTasks } {
        provide { http.DnsLookup, agent.models.Credentials.AddedByProxy } {
            match std.sys.Env.arg(0) ?? "Where is order B04?" {
```

`Host` is the computer: files, the network, the clock. `PoolTasks` runs things side by side, `DnsLookup` finds servers, and `AddedByProxy` says that this program has no key for the model. Ollama needs none, and [step 10](#10-use-another-model) is about the others.

[All fields of `Config`](reference/agent.md#agentconfig) · [More about the loop](library.md#the-loop)

## 2. A tool

The model knows nothing about your orders, so it needs a tool. Tools are the operations of a service, and `@derive(agent.Tools)` makes them available to the model:

```blood
@derive(agent.Tools)
pub shareable service Orders {
    /// Looks up an order by its number, "A17" for example.
    @agent.tool(safe_to_retry: true)
    fn find_order(number: str) -> Order fails { agent.ToolError }
```

The comment is what the model gets to read, so say there when to use the tool and what the parameters look like. A tool without one doesn't compile. `safe_to_retry` means that running it twice does no harm.

What a tool returns is any type that can be written as JSON:

```blood
@derive(std.Json)
pub struct Order { number: str, item: str, euros: u64, state: str }
```

A service only says what there is. A layer does the work. A real one would ask a database, and this one has two orders to try things out with:

```blood
layer Orders.Samples: Orders {
    fn find_order(number: str) -> Order fails { agent.ToolError } { sample(number)? }
    // …
}
```

```blood
fn sample(number: str) -> Order fails { agent.ToolError } {
    match number {
        "A17" => Order { number: "A17", item: "desk lamp", euros: 49, state: "delivered on Monday" }
        "B04" => Order { number: "B04", item: "office chair", euros: 180, state: "on its way" }
        _ => fail agent.ToolError { why: "There is no order $number. Ask the customer for the number on the receipt." }
    }
}
```

When a tool fails, the model reads `why` and the conversation goes on. A good one says what to do next.

`Orders.Samples` in the `provide` above does the work, and `Orders.Tools`, which the derive has made, offers it to the model. `Toolbox.Empty` is what the pile of toolboxes stands on.

[More about tools](library.md#tools)

## 3. Show what happens

An agent can take a while, so show what it's doing. Everything that happens is reported to `agent.Events`, and a layer decides what to do with it:

```blood
layer Terminal: agent.Events needs { std.sys.Stdio } {
    fn emit(step: str, event: agent.Event) {
        match event {
            .TextDelta { text } => if step.is_empty() { std.sys.Stdio.write_out(text) ?? () }
            .ToolStarted { name, args, .. } => std.sys.Stdio.eprintln("[$name $args]")
            .StepStarted { step: name } => std.sys.Stdio.eprintln("[$name]")
            _ => {}
        }
    }
    // …
}
```

A layer has to do everything that its service has. `decide` comes in the next step. The other two, `commit` and `heard`, are for servers, and do nothing here.

Now the answer appears as it's written, after the tools that were used for it. The model chooses its own words, so yours will differ:

```
$ blood run guide.main -- "Where is my office chair? The order is B04."
[find_order {"number": "B04"}]
Your office chair is on its way.
```

[All events](reference/agent.md#agentevent)

## 4. Ask before a change

Looking something up is harmless, but paying money back isn't. `needs_approval` makes the agent wait for a person:

```blood
/// Pays the customer back what an order cost.
@agent.tool(needs_approval: true)
fn refund(number: str, reason: str) -> str fails { agent.ToolError }
```

The question goes to `Events.decide`. In the terminal, it's asked with a `y` or an `n`:

```blood
fn decide(step: str, proposals: Vec<agent.Proposal>) -> Vec<agent.Decision> {
    for p in proposals { std.sys.Stdio.eprintln("${p.what}${p.name} ${p.args}") }
    std.sys.Stdio.eprintln("Is that all right? [y/N]")
    let typed = std.bytes.Bytes.new()
    let _ = std.sys.Stdio.read_in(mut typed) ?? 0
    let verdict: agent.Verdict = if (typed.to_str() ?? "").starts_with("y") { .approved } else { .declined }
    let decisions: Vec<agent.Decision> = []
    for p in proposals { decisions.push(agent.Decision { id: p.id.clone(), verdict }) }
    decisions
}
```

```
$ blood run guide.main -- "The lamp from A17 has no plug. I want my money back."
[find_order {"number": "A17"}]
refund {"number": "A17", "reason": "No plug"}
Is that all right? [y/N] n
[refund {"number": "A17", "reason": "No plug"}]
All right, I won't pay it back.
```

After a no, the tool doesn't run. The line in brackets only shows that the model asked for it, and the model is told that you declined. It can't get around this, because the question comes from the library and not from the model.

[More about approval](library.md#approval-by-a-person)

## 5. Remember the conversation

`agent.run` keeps nothing itself. `outcome.added` holds everything that a run added to the conversation, and the next run gets it as `history`. The guide's program keeps it in a file:

```blood
let history = read_history()
let outcome = agent.run(desk(), history, question) catch { e => return failed(e) }
for m in outcome.added { history.push(m.clone()) }
std.sys.write_text(SAID, std.json.encode(history)) ?? std.sys.Stdio.eprintln("The conversation couldn't be saved.")
```

Now you can ask "And what did it cost?", and the agent knows that you mean the chair. Delete `conversation.json` to begin anew.

Messages are the same for every model, so a conversation can go on with another one.

[Long conversations](library.md#long-conversations)

## 6. A workflow

An agent decides for itself what to do next. When you know the steps, write them down as a program instead. This one answers a customer's letter:

```blood
fn answer_letter(clerk: agent.Config, letter: str) -> str needs { agent.Model, agent.Toolbox, agent.Events, agent.Steps, Orders, std.tasks.Tasks } fails { agent.RunError } {
    let complaint: Complaint = agent.ask_for("read", clerk, "What is this letter about?\n\n$letter")?
    let order: str = agent.step("look up") { found(complaint.number) }?
    let reply = agent.ask("write", clerk, "Write a short, friendly reply. The problem: ${complaint.problem} The order: $order")?
    let decision = agent.approve("check", "Send this?\n\n$reply")?
    if decision.is_approved() { reply } else { "Not sent. ${decision.note}" }
}
```

- `ask_for` gets a value instead of text, here a `Complaint`. The comments on its fields tell the model what belongs in them:

  ```blood
  @derive(std.Json, agent.Schema)
  struct Complaint {
      /// The order number, or "" if the letter has none.
      number: str
      /// What is wrong, in one sentence.
      problem: str
  }
  ```

- `step` runs code of your own, `ask` asks the model, and `approve` asks a person.
- Every step has a name, and its result is saved under that name. A workflow that was interrupted goes on after the last finished step.

Which steps are done already is known to `agent.Steps`, one more layer to provide. Here every workflow starts from the beginning, with `agent.Steps.Of(agent.Progress { added: [] })`. On a server it's `agent.Steps.Of(progress)`, with the `progress` that you get in [step 9](#9-put-it-on-a-server), and nothing is done twice.

```
$ blood run guide.main -- letter "The lamp from order A17 came without a plug. Ada"
[read]
[look up]
[write]
[check]
Send this?

Dear Ada, we're sorry about that. A plug is on its way to you.
Is that all right? [y/N]
```

[More about workflows](library.md#workflows), with work side by side, graphs, and teams of agents

## 7. Tools from an MCP server

Many tools exist already, as servers that speak the Model Context Protocol. This one tells the time. It's a Python program that [uv](https://docs.astral.sh/uv/) downloads and starts:

```blood
fn clock() -> agent.mcp.Server needs { std.sys.Env } {
    let env: Vec<(str, str)> = [("PATH", std.sys.Env.var("PATH") ?? ""), ("HOME", std.sys.Env.var("HOME") ?? "")]
    agent.mcp.Server { name: "clock", reach: .Program { command: "uvx", args: ["mcp-server-time"], env } }
}
```

It gets only the environment variables that you name, so your keys stay with you. Its tools are one more layer:

```blood
provide { Terminal, agent.models.OpenAiChat(model_url()), agent.Toolbox.Empty, agent.mcp.Tools(clock()) } {
```

```
$ blood run guide.main -- clock "What time is it in Tokyo?"
[clock_get_current_time {"timezone": "Asia/Tokyo"}]
It's 17:42 in Tokyo.
```

Tools that the server doesn't mark as read-only need your approval, unless you say otherwise.

[More about MCP servers](library.md#mcp-servers)

## 8. Test it without a model

`Model.Script` pretends to be a model and gives the replies that you have written down. The rest is the real thing, so a test can show that no money is paid back without a yes:

```blood
test "nothing is paid back without a yes" {
    provide { std.tasks.PoolTasks, agent.Events.Record, guide.Orders.Samples, agent.Toolbox.Empty, guide.Orders.Tools, agent.Model.Script([
        .use_tool("1", "refund", r#"{"number":"A17","reason":"No plug"}"#),
        .say("I need someone to approve that first.")
    ]) } {
        let outcome = agent.run(config(), [], "I want my money back for A17.")?
        assert outcome.text == "I need someone to approve that first."
        assert !std.json.encode(outcome.added).contains("Paid back")
    }
}
```

```sh
blood test apps/guide
```

To find out how well a real model does with your instructions and tools, use [evaluation](library.md#evaluation).

## 9. Put it on a server

A server needs to know which agents there are and how to run them:

```blood
layer Shop(clerk: agent.Config): agent.server.Agents needs { agent.Model, agent.Events, std.tasks.Tasks } {
    fn list() -> Vec<agent.server.AgentInfo> { [agent.server.AgentInfo { name: "Order desk", about: "Finds orders and pays customers back" }] }
    fn run(name: str, caller: agent.server.Caller, history: Vec<agent.Message>, progress: agent.Progress) -> agent.Outcome fails { agent.RunError } {
        if name != "Order desk" { fail .UnknownAgent { name: name.clone() } }
        provide { Orders.Samples, agent.Toolbox.Empty, Orders.Tools } { agent.resume(clerk, history, progress)? }
    }
}
```

`resume` is `run` for work that may have begun already: `progress` holds the question and whatever an interrupted run had got done. `caller` is who is asking, for tools that should only show people their own things.

On a server, `Terminal` makes way for `ToServer`, and `run_app` does the rest:

```blood
provide { agent.server.ToServer, agent.models.OpenAiChat(model_url()), agent.Model.Retry(agent.RetryPolicy {}), Shop(desk()) } { agent.server.run_app() }
```

The server starts this same program again for each run, with the argument `worker`, so that a crash in one doesn't hurt the others. `main` therefore has to call `run_app` for that too:

```blood
"serve" | "worker" => serve()
```

```sh
DEV_USER=you@example.com DATABASE_FILE=agents.db blood run guide.main -- serve
```

Open <http://localhost:8090>. You get a chat page with saved conversations, and a refund now asks with buttons. The question can wait for days, also when the server is restarted meanwhile. `DEV_USER` signs everybody in as that person, so use it only on your own computer.

[Settings, storage and the HTTP API](server.md) · [Deploy it to Cloud Run](deploy.md)

## 10. Use another model

Swap the model's layer, and nothing else changes:

| Instead of `OpenAiChat(url)` | for |
|---|---|
| `Gemini(url)` | Gemini on Google Cloud |
| `Claude(url)` or `ClaudeOnGoogle(url)` | Claude, from Anthropic or on Google Cloud |
| `OpenAiResponses(url)` | OpenAI's newer format, also on Azure |
| `Bedrock`, `Mistral`, `Foundry` | models on Amazon Bedrock, from Mistral, and in Microsoft Foundry |

Requests go to a small proxy on the same computer, such as Caddy. It does the encryption, since Blood's own is unaudited, and can add the key, so that the key is never inside your program. [Models](models.md#the-proxy) shows how to set that up.

`agent.Model.Fallback(["another-model"])` after the model's layer asks another model when the first one is overloaded or refuses.

## Where next

- [The library](library.md): everything an agent can do, such as writing programs that call its tools, working in teams, and using files and sandboxes
- [The reference](reference/README.md): every public name
- [The assistant](../apps/assistant): a complete server with several agents, and [the smaller examples](../apps)
