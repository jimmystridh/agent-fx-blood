# `agent.files`

Agents, workflows and skills that are read from files, a folder to work in, and HTTP requests.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.files.FlowAgents`

The agents that a workflow can call by name. A `step` names each call within the run.

```blood
pub service FlowAgents {
    /// `said` is the conversation so far, seen from that agent, and `given` what the workflow tells it
    /// besides that.
    fn answer(step: str, name: str, said: Vec<agent.Message>, given: Vec<(str, str)>) -> str fails { agent.RunError }
}
```

### `agent.files.Outside`

What a workflow reaches outside of the program. Formulas put addresses together from what a user wrote,
so a layer has to check where a request goes.

```blood
pub shareable service Outside {
    fn fetch(request: WebRequest) -> WebAnswer fails { agent.ToolError }
    fn call_mcp(server_url: str, tool: str, args: str, headers: Vec<Header>) -> str fails { agent.ToolError }
}
```

### `agent.files.Workspace`

Tools for the files in one folder. Paths are always relative to it, and links are never followed, so an
agent can't get out of it.

```blood
pub shareable service Workspace {
    /// Lists the files and folders in a folder. Folders end with a slash.
    /// - folder: relative to the workspace, or empty for all of it
    @agent.tool(safe_to_retry: true)
    fn list_files(folder: str) -> str fails { agent.ToolError }
    /// Reads a text file, with a number before each line.
    /// - from_line: the first line to read, from 1
    /// - lines: how many lines to read, at most 2000
    @agent.tool(safe_to_retry: true)
    fn read_file(path: str, from_line: Option<u64>, lines: Option<u64>) -> str fails { agent.ToolError }
    /// Finds the lines that contain a text, in all files of a folder and those below it. Upper and lower case are the same.
    /// - folder: relative to the workspace, or empty for all of it
    /// - ending: only in files whose names end like this, such as .md
    @agent.tool(safe_to_retry: true)
    fn search_files(text: str, folder: str, ending: Option<str>) -> str fails { agent.ToolError }
    /// Writes a text file, with the folders it needs. A file that exists is replaced.
    @agent.tool(needs_approval: true)
    fn write_file(path: str, text: str) -> str fails { agent.ToolError }
    /// Changes part of a text file.
    /// - old: the text to replace, exactly as it is in the file and without line numbers. It has to be there once, unless `all` is true.
    /// - new: what takes its place
    @agent.tool(needs_approval: true)
    fn replace_in_file(path: str, old: str, new: str, all: Option<bool>) -> str fails { agent.ToolError }
    /// Deletes a file.
    @agent.tool(needs_approval: true)
    fn delete_file(path: str) -> str fails { agent.ToolError }
}
```

## Layers

### `agent.files.FlowAgents.Of`

Runs agents that are described in files, with the program's model and tools. In an agent's instructions,
`{{Name}}` stands for what the workflow gives it under that name. What isn't mentioned there comes after them.

```blood
pub layer FlowAgents.Of(agents: Vec<AgentFile>): FlowAgents needs { agent.Model, agent.Toolbox, agent.Events, agent.Steps, std.tasks.Tasks }
```

### `agent.files.Outside.Nothing`

For workflows that only use agents and the program's own tools.

```blood
pub layer Outside.Nothing: Outside
```

### `agent.files.Skills`

Lets the model look up how to do a kind of task when it gets one. Until then it only sees what
each skill is for, so there can be many. Scripts in a skill can be read but aren't run.

```blood
pub layer Skills(skills: Vec<Skill>): agent.Toolbox needs { agent.Toolbox, std.sys.Fs }
```

### `agent.files.Workspace.At`

Works in the folder `root` and never outside it, not through links either.

```blood
pub layer Workspace.At(root: str): Workspace needs { std.sys.Fs }
```

## Types

### `agent.files.AgentFile`

An agent as its file describes it. The program decides which model layer `provider` and `api`
stand for, and which MCP servers may be reached. It gives the agent the `tools`, which are names
of tools in the program's own toolbox.

```blood
pub struct AgentFile {
    name: str
    about: str = ""
    config: agent.Config
    provider: str = ""
    api: str = ""
    tools: Vec<str> = []
    servers: Vec<McpServer> = []
}
```

### `agent.files.BadFile`

A file that can't be used, and what is wrong with it.

```blood
pub struct BadFile { path: str, why: str }
```

### `agent.files.Flow`

A workflow as its file describes it, in the format of Agent Framework's declarative workflows. It runs
with [`run_flow`](#agentfilesrun_flow).

```blood
pub struct Flow { name: str, about: str = "", priv acts: Vec<Act>, priv inputs: Vec<FlowInput> = [], priv most_acts: u64 = 1000, priv env: std.json.Value = .Null }
```

### `agent.files.Header`

A header of a [`WebRequest`](#agentfileswebrequest) or a [`WebAnswer`](#agentfileswebanswer).

```blood
pub struct Header { name: str, value: str }
```

### `agent.files.McpServer`

An MCP server that an agent's file asks for. `only` are the tools it may use, or all if empty.

```blood
pub struct McpServer { name: str, url: str, only: Vec<str> = [], approval: agent.Approval = .UnlessReadOnly }
```

### `agent.files.Skill`

How to do one kind of task: a folder with instructions in `SKILL.md` and perhaps more files that
those refer to. See https://agentskills.io.

```blood
pub struct Skill { name: str, about: str, folder: str, files: Vec<str> = [] }
```

### `agent.files.WebAnswer`

What came back from a [`WebRequest`](#agentfileswebrequest).

```blood
pub struct WebAnswer { status: u64, headers: Vec<Header> = [], body: str }
```

### `agent.files.WebRequest`

A request that a workflow makes to a web address.

```blood
pub struct WebRequest { method: str, url: str, headers: Vec<Header> = [], body: str = "", content_type: str = "", timeout_ms: u64 = 0 }
```

## Functions

### `agent.files.AgentFile.check_tools`

Makes sure that the toolbox has every tool that the file names, since a missing one would only
show in worse answers.

```blood
pub fn AgentFile.check_tools(file: AgentFile) needs { agent.Toolbox } fails { BadFile }
```

### `agent.files.agents_in`

Every agent in a folder's `.yaml` files, by file name.

```blood
pub fn agents_in(folder: str) -> Vec<AgentFile> needs { std.sys.Env, std.sys.Fs } fails { BadFile }
```

### `agent.files.Flow.agents`

The names of all agents that the workflow calls by a fixed name, so that a program can check that it has them.

```blood
pub fn Flow.agents(f: Flow) -> Vec<str>
```

### `agent.files.Flow.tools`

The names of all tools that the workflow uses by a fixed name.

```blood
pub fn Flow.tools(f: Flow) -> Vec<str>
```

### `agent.files.flows_in`

Every workflow in a folder's `.yaml` files, by file name.

```blood
pub fn flows_in(folder: str) -> Vec<Flow> needs { std.sys.Env, std.sys.Fs } fails { BadFile }
```

### `agent.files.parse_agent`

Reads an agent in the format of Agent Framework's declarative agents (`kind: Prompt`).

```yaml
kind: Prompt
name: Proofreader
instructions: Correct the text you are given.
model: {id: gemini-3.8-flash, provider: Google, options: {temperature: 0.2}}
tools: [{kind: function, name: search_documents}, {kind: web_search}]
```

```blood
pub fn parse_agent(text: str, path: str) -> AgentFile needs { std.sys.Env } fails { BadFile }
```

### `agent.files.parse_flow`

Reads a workflow. A file with settings, actions or formulas that this library doesn't know is refused.

```blood
pub fn parse_flow(text: str, path: str) -> Flow needs { std.sys.Env } fails { BadFile }
```

### `agent.files.run_flow`

Runs a workflow on the user's question. Agents, tools and questions are steps, so a run that was
interrupted goes through the file again with their saved results. `Workflow.Inputs` has the fields of the
question if that is JSON, or else its text as `input` and as the only input that the file declares.
Whatever the workflow says is a message of its own. If it says nothing, its outputs are the answer.

```blood
pub fn run_flow(flow: Flow, history: Vec<agent.Message>, progress: agent.Progress) -> agent.Outcome
    needs { FlowAgents, Outside, agent.Toolbox, agent.Events, agent.Steps } fails { agent.RunError }
```

### `agent.files.skills_in`

Every skill in a folder, by name. A folder in it without a `SKILL.md` isn't a skill.

```blood
pub fn skills_in(folder: str) -> Vec<Skill> needs { std.sys.Env, std.sys.Fs } fails { BadFile }
```

### `agent.files.with_given`

An agent's instructions with what a workflow gives it.

```blood
pub fn with_given(system: str, given: Vec<(str, str)>) -> str
```

### `agent.files.without_query`

An address as people may see it. What comes after the question mark can hold a key.

```blood
pub fn without_query(url: str) -> str
```

## Constants

### `agent.files.WORKSPACE_CHANGES`

The tools of a [`Workspace`](#agentfilesworkspace) that change files. Leave them out with [`agent.Toolbox.Without`](agent.md#agenttoolboxwithout) for an agent that
only reads, or let it use them freely with [`agent.Toolbox.WithoutAsking`](agent.md#agenttoolboxwithoutasking).

```blood
pub const WORKSPACE_CHANGES: Vec<str> = ["write_file", "replace_in_file", "delete_file"]
```
