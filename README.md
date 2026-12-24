# agent-fx-blood

Run AI agents on a server, in [Blood](https://github.com/anomalyco/blood).

- **Tools are ordinary services.** A derive turns a Blood service into tools, with their JSON Schema.
- **Many models, one interface.** Gemini, Claude, OpenAI, Azure, Microsoft Foundry, Amazon Bedrock, Mistral, and anything that speaks Chat Completions, such as Ollama. A conversation can change model halfway, and another model can step in when one fails.
- **Files, web search and code.** Images, PDFs, recordings and text go to the model. Gemini's answers link to the pages they came from, and it can calculate and draw charts with Python.
- **Programs instead of many calls.** An agent can write a short Python program that calls its tools and reads only what that prints. In [four tasks with many steps](SPEC.md#421-programs-that-agents-write-built), that halved the tokens. The programs run in an interpreter of our own that can do nothing else.
- **MCP servers** over HTTP or as child processes, with their tools, prompts and resources.
- **Approval by a person.** An agent asks before it uses a tool that changes something, and a workflow can ask before it goes on, also with a form to fill in. The answer can come days later.
- **Protection against hidden instructions.** Results that a stranger may have written can be kept from the model, and a person decides once it has read them.
- **Workflows that survive restarts.** They are plain code with saved steps, or graphs. Agents can hand over to each other, discuss a question, or work for a manager that plans.
- **Agents, workflows and skills in files.** An agent or a workflow without code of its own is [a YAML file](docs/files.md), in Agent Framework's format.
- **Sandboxes.** Shell commands, code and the scripts of skills can run where they change one folder and reach no network.
- **A server** with sign-in, a chat page, a Telegram bot, saved conversations in Postgres, Firestore, Cosmos DB or one file, memory, search in your own documents by words and by meaning, traces, metrics and logs. Each run has its own process, so a tool that crashes or hangs hurts nobody else, and a deployment in the middle of an answer loses nothing.
- **Open protocols.** Other programs reach the same agents over A2A, AG-UI, MCP or OpenAI's API, Microsoft Agent Framework among them. They can bring tools of their own.
- **Evaluation.** Ask an agent a list of questions several times, and check the answers with rules or with another model.

It is an experiment. Blood is pre-alpha, its TLS and cryptography are unaudited, and this library changes without notice.

The idea came from Microsoft Agent Framework, which is far larger and older: [a comparison](docs/agent-framework.md), which also says what has only been tested against stand-ins. The two projects have no connection.

## A first agent

```blood
@derive(agent.Tools)
pub shareable service Dice {
    /// Rolls one die and tells what it shows.
    @agent.tool(safe_to_retry: true)
    fn roll(sides: u64) -> str fails { agent.ToolError }
}

provide { agent.Model.OpenAiChat(url), Dice.Live, agent.Toolbox.Empty, Dice.Tools } {
    agent.run(config, [], "Roll two dice with 20 sides.")?
}
```

The whole program is [apps/hello/main.blood](apps/hello/main.blood). With [Ollama](https://ollama.com) running:

```sh
ollama pull qwen3
blood run hello.main
```

`MODEL_URL` and `MODEL` choose another server and model.

## A workflow

```blood
let plan: Plan = agent.ask_for("plan", planner, question)?
let found = agent.ask_each("look-up", researcher, plan.questions)
agent.resume(writer_with(notes(plan.questions, found)), history, progress)?
```

If the server stops in the middle, another one goes on from the last finished step. [apps/assistant/research.blood](apps/assistant/research.blood) is a complete one.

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
| `apps/assistant` | The assistant that runs on Cloud Run |
| `apps/hosted` | A small agent for Microsoft Foundry |
| `apps/testbed` | Badly behaved agents for the tests |
| `deploy` | Container images, the Caddy gateway and the Cloud Run service |
| `prototypes` | Experiments from before the design was settled |

[SPEC.md](SPEC.md) explains the design, the HTTP API, the limits, what has been tested, and how to deploy and give people access.

## Working on it

You need Blood 0.0.19, [uv](https://docs.astral.sh/uv/), Caddy, Chrome, Postgres and `sqlite3`, and on Linux [bubblewrap](https://github.com/containers/bubblewrap).

```sh
NO_POSTGRES=1 NO_SANDBOX=1 blood test        # the libraries, on any machine
blood check && blood lint
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=agent PGPASSWORD=... CADDY=$(command -v caddy)
tools/test.sh                                # everything, about 10 minutes
PROJECT=my-google-project tools/dev.sh       # the assistant on http://localhost:8080
PROJECT=my-google-project tools/dev.sh evaluate evals/assistant.json Auto 3   # how well it answers
```

After changing the page in `pkg/server/web`, run `python3 tools/embed_page.py`.

## Licence

[MIT](LICENSE)
