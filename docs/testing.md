# Testing

How the library and the server are tested, and what came out. To test an agent of your own, see [the guide](guide.md#8-test-it-without-a-model) and [Evaluation](library.md#evaluation).

[Run the tests](#run-the-tests) · [How it is tested](#how-it-is-tested) · [What was found](#what-was-found)

## Run the tests

```sh
blood test apps/guide       # the tests of one package, without a network
tools/test.sh               # everything
tools/test.sh units         # the types and all unit tests
tools/test.sh page mcp      # some of the suites
```

The suites need a Postgres where they may create databases, given by `PGHOST`, `PGPORT`, `PGUSER` and `PGPASSWORD`. They also need [uv](https://docs.astral.sh/uv/), `sqlite3`, Caddy at `CADDY`, and Chrome for the page. [The CI workflow](../.github/workflows/test.yml) shows how to set all of it up on Linux.

CI builds the server for the suites once per run and keeps its compiled parts for the next one. To have it built from nothing, delete the caches called `testbed-parts-…` first.

## How it is tested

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
- Tests of the documentation (`tests/docs_tests.py`) run the program that [the guide](guide.md) builds, look for every example in the source, follow the links, and compare [the settings](server.md#settings) and [the reference](reference/README.md) with the code.

## What was found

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
| [The guide](guide.md), with Gemini in OpenAI's format | Orders, memory, the letter, the clock and the server all work. A refund was declined and then approved. On the server, its question was still there after two restarts, and was then approved. |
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
| All suites | 300 unit tests, and 92 server, 37 page, 25 protocol, 22 MCP, 18 Telegram, 16 provider, 10 Foundry, 9 Claude Code, 9 trace, 9 documentation and 2 package tests pass on macOS arm64. The server tests also pass with the conversations in one file, in Firestore's emulator and in Cosmos DB's, and the protocol and Telegram tests in Firestore's. CI runs them on Linux x86-64, but only 16 of the server tests with Cosmos DB, whose emulator is too slow there. The type check is clean. Lint only has advice, such as about failures that are ignored on purpose. |
| Hostile and very large requests on Linux, in 1 GiB | All refused or answered, and the server never stopped. Memory peaked at 543 MB, with eight answers about 9 MB of files each at once. |
| Two versions on one database | Conversations move between them both ways, and the old one's runs go on in the new one. One that waits for approval can't go back to a version from before there was approval ([Going back](deploy.md#going-back)). |
| The model APIs | Gemini and Claude on Google Cloud with real models. OpenAI, Claude's own API, Azure, Foundry, Bedrock and Mistral only against stand-ins, which check each request with the providers' published types, or Amazon's own signing code. |
| Telegram and Foundry hosting | Only against stand-ins for both services |
| Claude Code | With the real program and a pretended model, and again with a stand-in for the program |
| Sandboxes | Programs try to get out, on macOS, with bubblewrap on Linux and in containers |
| A message sent just as an answer ends | 24 of 24 answered. Before that was fixed, Telegram lost 3 of 24. |
| Two code reviews of providers, Telegram, Foundry and sandboxes | 26 findings, all fixed but one that is described in [Sandboxes](library.md#sandboxes) |
| A real Firestore database, 50 ms away | The server, protocol, Telegram, item and vector tests pass, some with longer time limits. No index is needed but the one for vectors. |
| Two code reviews of Firestore, Cosmos DB, push notifications and logs | 28 findings. The worst: with Google's sign-in for traces, the gateway would have sent a Google token to Datadog, and one address that doesn't answer held up everybody's push notifications. All are fixed but three small ones: pieces and files of messages that were taken back stay until the conversation is deleted, a run's lease isn't renewed while its conversation is loaded, and push notifications stay in the database if `PUSH_ALLOWED` is taken away. |
| Two code reviews of programs that agents write | No program could call a tool that it may not. The worst: an interrupted program whose tool was gone or needed approval afterwards told the agent that nothing was done, though it was. Some twenty short programs stopped the worker, and others hung or took over 3 GB. All of these are fixed and have tests. Some small differences from Python are left ([Programs that agents write](library.md#programs-that-agents-write)). |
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
