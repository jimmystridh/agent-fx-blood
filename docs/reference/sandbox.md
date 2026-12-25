# `agent.sandbox`

Commands and code in a closed-off place.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Layers

### `agent.sandbox.RunCode`

Lets the model run code in the cell. `runner` is the command that reads the code from its input, such as
`["python3", "-"]`, and `language` is what the model is told to write.

```blood
pub layer RunCode(cell: Cell, language: str, runner: Vec<str>, needs_approval: bool): agent.Toolbox needs { agent.Toolbox, std.sys.Process, std.sys.Clock, std.sys.Fs }
```

### `agent.sandbox.Shell`

Lets the model run shell commands in the cell. Walls or not, `needs_approval` is the safe choice where the
folder holds something that matters.

```blood
pub layer Shell(cell: Cell, needs_approval: bool): agent.Toolbox needs { agent.Toolbox, std.sys.Process, std.sys.Clock, std.sys.Fs }
```

### `agent.sandbox.SkillScripts`

Lets the model run the scripts of skills in the cell. A script can read the files of its own skill, and
finds the cell's folder as the current one. Goes with [`agent.files.Skills`](files.md#agentfilesskills).

```blood
pub layer SkillScripts(skills: Vec<agent.files.Skill>, cell: Cell, needs_approval: bool): agent.Toolbox needs { agent.Toolbox, std.sys.Process, std.sys.Clock, std.sys.Fs }
```

## Types

### `agent.sandbox.Cell`

Where a program runs. It gets no variables of the environment but the few that it needs, so no keys either.

```blood
pub struct Cell {
    walls: Walls
    /// The only folder that it can change, and where it starts. What it leaves there stays.
    folder: str
    /// Folders that it can read besides those of the system.
    readable: Vec<str> = []
    limit_ms: u64 = 30000
    /// Longer output loses its middle.
    most_output: u64 = 65536
    memory_mb: u64 = 512
    most_processes: u64 = 256
    path: str = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
}
```

### `agent.sandbox.Ran`

How a program ended. `output` is what it wrote, errors included, in the order in which it did.

```blood
pub struct Ran { exit: std.sys.Exit, output: str, timed_out: bool = false }
```

### `agent.sandbox.Walls`

What keeps a program in. All of them stop it from reaching any network, from changing anything outside of
its folder and from reading other people's or programs' files.

```blood
pub enum Walls {
    /// The sandbox of macOS, for a developer's machine. It doesn't limit memory or the number of processes. A
    /// program that is set on it can leave something running past its time, still inside of the same walls.
    Seatbelt
    /// Linux's namespaces, through the program `bwrap`. A program sees none of the others.
    Bubblewrap { program: str = "bwrap" }
    /// A container for each command, which is removed after it. `user` has to be able to write to the folder.
    Container { image: str, engine: str = "docker", user: str = "65534:65534" }
}
```

## Functions

### `agent.sandbox.Cell.run`

Runs a program in the cell, with `input` to read, and ends all that it started once it's done or its time is up.

```blood
pub fn Cell.run(c: Cell, command: Vec<str>, input: str = "") -> Ran needs { std.sys.Process, std.sys.Clock, std.sys.Fs } fails { agent.ToolError }
```

### `agent.sandbox.Walls.here`

The walls that this machine has, if any.

```blood
pub fn Walls.here() -> Option<Walls> needs { std.sys.Fs }
```
