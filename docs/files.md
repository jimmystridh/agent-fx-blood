# Agents and skills in files

An agent that needs no code of its own can be a YAML file, and knowledge about how to do a task can be a folder. The assistant reads both when it starts, from the folders in `AGENTS_DIR` and `SKILLS_DIR`. A mistake in a file stops the start with the file's name and what is wrong, so a new version with a broken file never takes over.

## Agents

The format is that of Agent Framework's declarative agents (`kind: Prompt`):

```yaml
kind: Prompt
name: Support
description: Answers questions about our products
instructions: |
  Answer from the documentation. Say so if it doesn't hold the answer.
model:
  provider: Google
  id: gemini-3.8-flash
  options: {temperature: 0.2, maxOutputTokens: 4000}
tools:
  - {kind: function, name: search_documents}
  - {kind: web_search}
  - {kind: mcp, name: learn, url: "=Env.DOCS_MCP_URL", allowedTools: [microsoft_docs_search]}
```

| Setting | What it does |
|---|---|
| `name`, `description` | What people see when they choose an agent |
| `instructions`, `additionalInstructions` | Its system prompt |
| `model.provider`, `model.apiType` | Which of the program's model layers it uses. The assistant knows `Google` (also if it is left out) and `Anthropic`, both through Google Cloud, and no `apiType`. |
| `model.id` | The model. The program's own choice if it is left out. |
| `model.options` | `temperature`, `topP`, `maxOutputTokens`, and `chatToolMode` (`auto`, `none` or `required`) |
| `tools` | `function` names one of the program's own tools. `mcp` adds the tools of a server over HTTP, or only its `allowedTools`. Its `approvalMode` says which of them a person has to approve: `always`, `never`, or `specify` with `alwaysRequireApprovalTools` and `neverRequireApprovalTools`. Without it, and for tools that `specify` doesn't name, that is every tool that the server doesn't mark as read-only. `web_search` and `code_interpreter` are run by the model's provider, in the assistant only with Google's models. |
| `outputSchema` | The answer is JSON of this shape: objects, arrays, texts, numbers and booleans, with a `description` and for texts an `enum`. A property that isn't `required` may be `null`. |

A text that begins with `=Env.` is read from that environment variable, so that addresses can differ between places. The assistant allows at most three MCP servers per agent.

Anything else in the file is refused, and so are settings that this library can't follow: `allowMultipleToolCalls: false`, and the kinds `Workflow` and `Hosted`. Otherwise an agent could quietly do something else than its file says.

## Skills

A skill is a folder with a `SKILL.md`, in the format of [Agent Skills](https://agentskills.io):

```markdown
---
name: meeting-minutes
description: Turns notes or a transcript into minutes. Use it when someone asks for minutes or a summary of a meeting.
---
Write the minutes in the language of the meeting. …
```

The model only sees each skill's name and description, and reads the rest with the tool `load_skill` when it needs it. Other text files in the folder can be read with `read_skill_file`, at most three folders deep. The description decides whether a skill is used, so say when it should be.

Scripts in a skill can be read but are never run. A model that can run code at its provider can still use them as examples.

In your own program, `agent.files.agents_in(folder)` and `agent.files.skills_in(folder)` read the folders, and the layer `agent.Toolbox.Skills(skills)` offers the skills to an agent.
