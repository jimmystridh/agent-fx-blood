# Agents, workflows and skills in files

An agent that needs no code of its own can be a YAML file, and so can a workflow. Knowledge about how to do a task can be a folder. The assistant reads them when it starts, from the folders in `AGENTS_DIR`, `WORKFLOWS_DIR` and `SKILLS_DIR`. A mistake in a file stops the start with the file's name and what is wrong, so a new version with a broken file never takes over.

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
| `tools` | `function` names one of the program's own tools. `mcp` adds the tools of a server over HTTP, or only its `allowedTools`. Its `approvalMode` says which of them a person has to approve: `always`, `never`, or `specify` with `alwaysRequireApprovalTools` and `neverRequireApprovalTools`. Without it, and for tools that `specify` doesn't name, that is every tool that the server doesn't mark as read-only. `web_search` and `code_interpreter` are run by the model's provider, in the assistant only with Google's models. A `function` with the name `run_program` lets the agent [write programs](../SPEC.md#421-programs-that-agents-write-built) that call its other tools. |
| `outputSchema` | The answer is JSON of this shape: objects, arrays, texts, numbers and booleans, with a `description` and for texts an `enum`. A property that isn't `required` may be `null`. |

A text that begins with `=Env.` is read from that environment variable, so that addresses can differ between places. The assistant allows at most three MCP servers per agent.

Anything else in the file is refused, and so are settings that this library can't follow: `allowMultipleToolCalls: false`, and the kind `Hosted`. Otherwise an agent could quietly do something else than its file says.

## Workflows

The format is that of Agent Framework's declarative workflows, as its Python and its .NET version write them. All 77 workflow files among its samples and tests can be read. A workflow is chosen in the chat page like an agent:

```yaml
kind: Workflow
name: Announcement
description: Asks who it's for, then writes and proofreads an announcement
trigger:
  kind: OnConversationStart
  id: announcement
  actions:
    - kind: Question
      id: ask_readers
      variable: Local.Readers
      prompt: Who is the announcement for?
      choices: [The whole company, My team, Customers]
    - kind: InvokeAzureAgent
      id: write
      agent: {name: Writer}
      conversationId: =System.ConversationId
      input:
        messages: =UserMessage("Write an announcement. Its readers are " & Local.Readers & ".")
      output: {response: Local.Draft, autoSend: false}
    - kind: InvokeAzureAgent
      id: proofread
      agent: {name: Proofreader}
      input: {messages: =UserMessage(Local.Draft)}
```

Every action with an effect is a saved step. A workflow that is interrupted, or that waits days for an answer, goes on where it was. If the interruption came in the middle of a tool that isn't marked `safe_to_retry`, a call to an MCP server or a web request that may change something, a person is asked whether to do it again.

A tool that fails or is declined doesn't end the workflow. As in Agent Framework, its result then says so: `{"error": …}`, or `{"approved": false, "rejected": true, "reason": …}`.

| Actions | What they do |
|---|---|
| `SetVariable`, `SetTextVariable`, `SetMultipleVariables`, `ResetVariable`, `ClearAllVariables`, `ParseValue`, `EditTable`, `EditTableV2` | Work with variables |
| `SendActivity`, `SendMessage` | Say something to the user |
| `If`, `ConditionGroup`, `Foreach`, `BreakLoop`, `ContinueLoop`, `GotoAction`, `EndWorkflow`, `EndConversation` and their older names | Decide what comes next |
| `InvokeAzureAgent` | Asks one of the program's agents, by its name |
| `InvokeFunctionTool`, `InvokeMcpTool`, `HttpRequestAction` | Use one of the program's tools, a tool of an MCP server, or a web address. With `requireApproval`, a person decides first. |
| `Question`, `RequestExternalInput` | Ask the user, with choices if there are any |
| `CreateConversation`, `AddConversationMessage`, `CopyConversationMessages`, `RetrieveConversationMessage`, `RetrieveConversationMessages` | Work with conversations of the workflow's own |

A value that begins with `=` is a formula in the language of Power Fx. These functions are there: `Abs`, `And`, `Average`, `Blank`, `Boolean`, `Char`, `Coalesce`, `Concat`, `Concatenate`, `Count`, `CountIf`, `CountRows`, `Distinct`, `EndsWith`, `Filter`, `Find`, `First`, `FirstN`, `ForAll`, `If`, `Index`, `Int`, `IsBlank`, `IsEmpty`, `JSON`, `Last`, `LastN`, `Left`, `Len`, `LookUp`, `Lower`, `Max`, `MessageText`, `Mid`, `Min`, `Mod`, `Not`, `Or`, `ParseJSON`, `Right`, `Round`, `Search`, `Split`, `StartsWith`, `Substitute`, `Sum`, `Switch`, `SystemMessage`, `Table`, `Text`, `Trim`, `Upper`, `UserMessage` and `Value`.

A workflow reaches no web address or MCP server unless it's on the list in `WORKFLOWS_REACH`, such as `https://api.example.com/v1=http://127.0.0.1:9000`: the address as the file has it, and where requests for it and everything below it really go. That is meant to be a local proxy, which handles TLS and can add a key that the file never sees.

A file is refused if it has an action, setting or formula that this library doesn't know, or names an agent or tool that the program doesn't have.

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

The assistant never runs a skill's scripts. A program that wants to can add the layer `agent.Toolbox.SkillScripts(skills, cell, asks)` from `pkg/sandbox`: scripts then run in a sandbox without a network, where they can change only one folder.

In your own program, `agent.files.agents_in(folder)`, `agent.files.flows_in(folder)` and `agent.files.skills_in(folder)` read the folders. The layer `agent.Toolbox.Skills(skills)` offers the skills to an agent, and `agent.files.run_flow` runs a workflow.
