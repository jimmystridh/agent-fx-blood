# agent-fx-blood

Run AI agents on a server, in [Blood](https://github.com/anomalyco/blood).

- **Tools are ordinary services.** A derive turns a Blood service into tools, with their JSON Schema.
- **Many models, one interface.** Gemini, Claude, OpenAI, Azure, and anything that speaks Chat Completions, such as Ollama. A conversation can change model halfway, and another model can step in when one fails.
- **Files and web search.** Images, PDFs and text go to the model, and Gemini's answers link to the pages they came from.
- **MCP servers** over HTTP or as child processes.
- **Workflows that survive restarts.** They are plain code with saved steps. Agents can also hand over to each other or discuss a question.
- **A server** with sign-in, a chat page, saved conversations, memory, search in your own documents, traces and metrics. Each run has its own process, so a tool that crashes or hangs hurts nobody else, and a deployment in the middle of an answer loses nothing.
- **Open protocols.** Other programs reach the same agents over A2A, AG-UI or MCP, Microsoft Agent Framework among them.
- **Evaluation.** Ask an agent a list of questions several times, and check the answers with rules or with another model.

It is an experiment. Blood is pre-alpha, its TLS and cryptography are unaudited, and this library changes without notice.

The idea came from Microsoft Agent Framework, which does far more: [what it has and this doesn't](docs/agent-framework.md). The two projects have no connection.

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
| `pkg/models` | The model providers |
| `pkg/mcp` | The MCP client |
| `pkg/server` | The server and its chat page |
| `pkg/eval` | Evaluation |
| `evals` | What the assistant is evaluated on |
| `apps/hello` | The smallest agent |
| `apps/assistant` | The assistant that runs on Cloud Run |
| `apps/testbed` | Badly behaved agents for the tests |
| `deploy` | Container images, the Caddy gateway and the Cloud Run service |
| `prototypes` | Experiments from before the design was settled |

[SPEC.md](SPEC.md) explains the design, the HTTP API, the limits, what has been tested, and how to deploy and give people access.

## Working on it

You need Blood 0.0.19, [uv](https://docs.astral.sh/uv/), Caddy, Chrome and Postgres.

```sh
blood test                                   # the libraries, without a network
blood check && blood lint
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=agent PGPASSWORD=... CADDY=$(command -v caddy)
tools/test.sh                                # everything, about 5 minutes
PROJECT=my-google-project tools/dev.sh       # the assistant on http://localhost:8080
PROJECT=my-google-project tools/dev.sh evaluate evals/assistant.json Auto 3   # how well it answers
```

After changing the page in `pkg/server/web`, run `python3 tools/embed_page.py`.

## Licence

[MIT](LICENSE)
