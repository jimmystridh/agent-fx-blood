# An agent as a hosted agent in Microsoft Foundry

This container runs [apps/hosted](../../apps/hosted/main.blood), a small agent that plays dice with one of the project's models. Foundry gives each session a container of its own, checks who the user is, and calls the agent through its `responses` or `invocations` protocol.

It has been built for x86-64 Linux and run against a stand-in for a Foundry project. **It hasn't been tried in Foundry itself.**

## Deploying it

You need the [Azure Developer CLI](https://aka.ms/azd) and an Azure subscription in which you may create a Foundry project. This creates resources that cost money.

```sh
cd deploy/foundry
azd auth login
azd provision   # creates the project and a model
azd deploy      # builds the container and deploys the agent
azd ai agent invoke "Roll two dice with 20 sides."
azd down        # removes all of it
```

`azure.yaml` chooses the model, the container's size and the protocols. For an agent of your own, copy `apps/hosted`, change it, and build with `--build-arg APP=NAME`.

## How it works

- `start.sh` starts the agent server, and Caddy in front of it on port 8088. Caddy also carries the requests to the project's models and to Microsoft's sign-in, because Blood's own TLS hasn't been audited. Nothing else can be reached through it.
- The server notices `FOUNDRY_HOSTING_ENVIRONMENT`, takes the user from the header `x-agent-user-id` that Foundry sets, and keeps the conversations in a SQLite file in the home folder, which Foundry saves between a session's requests.
- The agent signs in to the models with the identity that Azure gives the container. There is no key.
- When Foundry stops the container, answers in progress get six seconds to finish. The rest go on when the session comes back.

A program must trust `x-agent-user-id` only where nobody but Foundry can reach it. So never set `FOUNDRY_HOSTING_ENVIRONMENT` elsewhere.

## Testing it without Foundry

[tests/foundry_tests.py](../../tests/foundry_tests.py) plays Foundry's part, with the same start script and proxy but the tests' own agents:

```sh
CADDY=$(command -v caddy) uv run tests/foundry_tests.py PATH/TO/testbed
```

## What it can't do

- Only the latest answer of a conversation can be followed up. Going back to an earlier one gives the status 409.
- `x-agent-foundry-call-id` isn't passed on, so Foundry's own toolbox can't be used from here.
- Traces and metrics aren't sent to Application Insights.
