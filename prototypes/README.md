# Prototypes

Small programs that test the riskiest ideas in `../SPEC.md`. They are evidence, not a starting codebase: the library itself is in `../pkg/agent`.

| Folder | Tests | Run it |
|---|---|---|
| `tools` | `@derive(agent.Tools)` | `blood test` |
| `flow` | Resumable steps | `blood test` |
| `store` | SQLite event log (draft 1 only) | `blood test` |
| `pgstore` | Run ownership and takeover on Postgres | Start Postgres on port 55432 with user `agent` and password `testpw`, then `blood run`. It drops and recreates the tables `runs` and `events`. |
| `iap` | Checking IAP's signed token | `uv run --no-project --with pyjwt --with cryptography python gen.py`, then `blood run` |
| `mcp` | MCP server as a toolbox | `blood run` |
| `isolate` | Crash isolation and worker start time | `blood build -o ./isolate-bin && ./isolate-bin` |
| `chat` | Streaming agent with a tool loop | `python3 ../mock/server.py 18765 &`, then `blood run` |
| `server` | One worker process per run, with SSE and a clean stop on SIGTERM | `blood build -o ./server-bin && ./server-bin &`, then `python3 ../mock/load.py 100` (or `crash`) |

`linux/Dockerfile` builds a Linux image with Blood, Clang 19 and Caddy for running these in a container.
