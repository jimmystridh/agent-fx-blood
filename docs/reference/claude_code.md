# `agent.claude_code`

Claude Code as an agent.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Types

### `agent.claude_code.Code`

How to run Claude Code.

```blood
pub struct Code {
    /// The folder that it works in.
    folder: str
    program: str = "claude"
    /// Its own default if empty.
    model: str = ""
    /// Takes the place of its own instructions, unless empty.
    system: str = ""
    /// Added to its own instructions.
    more_system: str = ""
    /// Which of its own tools it has, such as `Read`. All if not set, and none if empty.
    tools: Option<Vec<str>> = .None
    /// What it may do without asking, in the words of its settings, such as `Edit` or `Bash(git log *)`.
    /// It never asks before it reads in its folder.
    free: Vec<str> = []
    /// What it may never do.
    never: Vec<str> = []
    /// `acceptEdits` lets it change files in its folder without asking, and `plan` lets it only plan.
    mode: str = "default"
    max_turns: u64 = 0
    max_cost_usd: f64 = 0.0
    /// Which settings of the machine and the folder it takes in: `user`, `project` and `local`. With
    /// `project`, it also reads the folder's CLAUDE.md.
    settings: Vec<str> = []
    /// The only variables that it gets, and with it the commands that it runs. See [[usual_env]].
    env: Vec<(str, str)> = []
    limit_ms: u64 = 3600000
}
```

## Functions

### `agent.claude_code.resume`

Like [`agent.resume`](agent.md#agentresume). What a person has approved meanwhile is asked for again, and then done.

```blood
pub fn resume(code: Code, history: [agent.Message], progress: agent.Progress) -> agent.Outcome needs { agent.Toolbox, agent.Events, std.sys.Process, std.sys.Clock } fails { agent.RunError }
```

### `agent.claude_code.run`

Lets Claude Code answer `input`. It remembers the conversation itself, and is told what it missed.

```blood
pub fn run(code: Code, history: [agent.Message], input: str) -> agent.Outcome needs { agent.Toolbox, agent.Events, std.sys.Process, std.sys.Clock } fails { agent.RunError }
```

### `agent.claude_code.usual_env`

What Claude Code needs from this program's own variables to start and to sign in, and those in `more`.

```blood
pub fn usual_env(more: Vec<str>) -> Vec<(str, str)> needs { std.sys.Env }
```
