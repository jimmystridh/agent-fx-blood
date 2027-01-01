# agent-fx-blood

[![Tests](https://github.com/jimmystridh/agent-fx-blood/actions/workflows/test.yml/badge.svg)](https://github.com/jimmystridh/agent-fx-blood/actions/workflows/test.yml)

A library and a server for AI agents, written in [Blood](https://github.com/anomalyco/blood). Agents use tools, ask before they change something, and carry on where they were when a server stops.

> [!WARNING]
> This is an experiment. Blood is pre-alpha, its TLS and cryptography are unaudited, and this library changes without notice.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/chat-dark.png">
  <img alt="The chat page. Asked which months of 2027 have the most and the fewest working days, Claude Sonnet wrote a program of six lines that called a tool twelve times, and answered in one sentence." src="docs/pictures/chat-light.png">
</picture>

## What it does

**Models.** Gemini, Claude, OpenAI, Azure, Microsoft Foundry, Amazon Bedrock, Mistral, and anything that speaks Chat Completions, such as Ollama. A conversation can change model halfway, and another model can step in when one fails. They get text, images, PDFs and recordings, and Gemini can search the web.

**Tools**
- A Blood service becomes tools with one derive. MCP servers work too, over HTTP or as child processes.
- Instead of making many calls, an agent can write a short Python program that makes them, as in the picture. In [four tasks with many steps](docs/library.md#programs-that-agents-write), that took half the tokens or less. They run in an interpreter of our own, and reach nothing but the tools.
- An agent asks a person before it uses a tool that changes something. The answer can come days later.
- What a stranger may have written can be kept from the model, against hidden instructions.
- Shell commands and code can run in a sandbox that changes one folder and reaches no network.

**Workflows.** Plain code with saved steps, graphs, or [YAML files](docs/files.md) in Agent Framework's format. After a crash, they go on from the last finished step. Agents can hand over to each other, discuss a question, or work for a manager that plans.

**A server**
- It has a chat page, sign-in, a Telegram bot, memory, and search in your own documents.
- Conversations are kept in Postgres, Firestore, Cosmos DB or one file.
- Each run has its own process, so a tool that crashes hurts nobody else, and a deployment in the middle of an answer loses nothing.
- Other programs reach the same agents over A2A, AG-UI, MCP or OpenAI's API.
- It writes traces, metrics and logs, and [an evaluation](evals/assistant.json) shows how well an agent answers.

Several providers have only been tested against stand-ins. [The comparison with Microsoft Agent Framework](docs/agent-framework.md) says which, and what is missing. That project gave the idea and is far larger; the two have no connection.

## Documentation

| | |
|---|---|
| [**Build an agent, step by step**](docs/guide.md) | Start here. From a first answer to a server with a chat page, in ten small steps. |
| [The library](docs/library.md) | Everything an agent can do: tools, approval, workflows, teams, programs, MCP, sandboxes, evaluation |
| [Models](docs/models.md) | Which providers there are, and how to sign in to them |
| [Agents, workflows and skills in files](docs/files.md) | The YAML and Markdown formats |
| [The server](docs/server.md) | Settings, storage, the HTTP API, other protocols, Telegram, traces |
| [Deploy to Cloud Run](docs/deploy.md) | And give people access |
| [Reference](docs/reference/README.md) | Every public name |
| [Testing](docs/testing.md) | How all of this is tested, and what came out |
| [The design](SPEC.md) | Why it is built this way, and the risks |
| [Compared with Microsoft Agent Framework](docs/agent-framework.md) | What is the same and what is missing |

## A first agent

```blood
@derive(agent.Tools)
pub shareable service Dice {
    /// Rolls one die and tells what it shows.
    @agent.tool(safe_to_retry: true)
    fn roll(sides: u64) -> str fails { agent.ToolError }
}

provide { agent.models.OpenAiChat(url), Dice.Live, agent.Toolbox.Empty, Dice.Tools } {
    agent.run(config, [], "Roll two dice with 20 sides.")?
}
```

The whole program is [apps/hello/main.blood](apps/hello/main.blood). With Blood 0.0.30, on Linux also Clang 19, and [Ollama](https://ollama.com) running:

```sh
ollama pull qwen3
blood run hello.main
```

`MODEL_URL` and `MODEL` choose another server and model. [The guide](docs/guide.md) goes on from here.

## A workflow

```blood
let plan: Plan = agent.ask_for("plan", planner, question)?
let found = agent.ask_each("look-up", researcher, plan.questions)
agent.resume(writer_with(notes(plan.questions, found)), history, progress)?
```

If the server stops in the middle, another one goes on from the last finished step. [apps/assistant/research.blood](apps/assistant/research.blood) is a complete one.

## In your own project

```sh
blood new mine && cd mine
```

Put this in `package.blood`:

```blood
Package {
    name: "mine"
    entry: "mine.main"
    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio, .Tty]
    deps: [
        Dep { name: "agent", source: .Git { url: "https://github.com/jimmystridh/agent-fx-blood", branch: "main", path: "pkg/agent" }, caps: [.Clock, .Scheduler] }
        Dep { name: "agent.models", source: .Git { url: "https://github.com/jimmystridh/agent-fx-blood", branch: "main", path: "pkg/models" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
    grants: [
        Grant { source: .Blood, via: ["http", "schedule"], caps: [.Clock] }
        Grant { source: .Blood, via: ["http", "tls"], caps: [.Fs] }
        Grant { source: .Blood, via: ["http", "tls.io"], caps: [.Fs, .Net] }
    ]
}
```

Copy [the first agent](apps/hello/main.blood) over `main.blood`, change `namespace hello` to `namespace mine`, and run it:

```sh
blood pkg lock
blood run mine.main
```

`package.lock` keeps you on the version you started with, until you run `blood pkg update`. Other packages are added in the same way, with the `caps` that their own `package.blood` names. If one needs more `grants`, Blood says which:

```sh
blood pkg add https://github.com/jimmystridh/agent-fx-blood --branch main --path pkg/eval --name agent.eval --caps Clock,Scheduler
```

## The server on your computer

The assistant in the picture needs Caddy, and a Google Cloud project where you may use Vertex AI:

```sh
gcloud auth login
DATABASE_FILE=agents.db PROJECT=my-google-project tools/dev.sh     # http://localhost:8080
```

[The server](docs/server.md) has all settings, and [Deploy to Cloud Run](docs/deploy.md) puts it on the internet, behind a sign-in.

## What is where

| | |
|---|---|
| `pkg/agent` | Messages, tools, the loop and workflows. No network access. |
| `pkg/code` | An interpreter for a part of Python, for the programs that agents write |
| `pkg/models` | The model providers |
| `pkg/mcp` | The MCP client |
| `pkg/server` | The server and its chat page |
| `pkg/eval` | Evaluation |
| `pkg/files` | Agents, workflows and skills in files, and tools for files |
| `pkg/reach` | What workflows in files may reach |
| `pkg/sandbox` | Commands and code behind walls |
| `pkg/claude_code` | Claude Code as an agent |
| `pkg/items` | Texts kept in Cosmos DB or Firestore |
| `pkg/vectors` | Vector stores |
| `evals` | What the assistant is evaluated on |
| `apps/hello` | The smallest agent |
| `apps/guide` | The agent that the guide builds |
| `apps/assistant` | The assistant that runs on Cloud Run |
| `apps/hosted` | A small agent for Microsoft Foundry |
| `apps/python` | Runs one program, to compare the interpreter with Python |
| `apps/testbed` | Badly behaved agents for the tests |
| `deploy` | Container images, the Caddy gateway and the Cloud Run service |
| `prototypes` | Experiments from before the design was settled |

## Working on it

You need Blood 0.0.30, which `workspace.blood` asks for, [uv](https://docs.astral.sh/uv/), Caddy, Chrome, Postgres and `sqlite3`, and on Linux [bubblewrap](https://github.com/containers/bubblewrap).

```sh
NO_POSTGRES=1 NO_SANDBOX=1 blood test        # the libraries, on any machine; slow the first time
blood check && blood lint
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=agent PGPASSWORD=... CADDY=$(command -v caddy)
tools/test.sh                                # everything, 10 to 15 minutes
PROJECT=my-google-project tools/dev.sh evaluate evals/assistant.json Auto 3   # how well it answers
```

After changing the page in `pkg/server/web`, run `python3 tools/embed_page.py`.

## Licence

[MIT](LICENSE)
