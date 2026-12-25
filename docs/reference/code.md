# `agent.code`

The interpreter for the programs that agents write.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Types

### `agent.code.Asked`

A call that the program made. `args` is a JSON object.

```blood
pub struct Asked { call: u64, tool: str, args: str }
```

### `agent.code.BadCode`

What is wrong with a program that can't be read.

```blood
pub struct BadCode { why: str, line: u64 }
```

### `agent.code.Limits`

How much a program may do. `steps` count instructions, and more for those that take long.

```blood
pub struct Limits { steps: u64 = 400000000, bytes: u64 = 64000000, output: u64 = 50000, calls: u64 = 200, call_bytes: u64 = 256000 }
```

### `agent.code.Machine`

A program that is running, or waiting for its tools. It can't do anything but calculate: what it
wants from outside, it has to ask for.

```blood
pub struct Machine {
    priv codes: Vec<Code> = []
    priv literals: Vec<Value> = []
    priv names: Vec<str> = []
    priv named: Vec<Vec<str>> = []
    // Where the names are in the two above.
    priv name_places: Map<str, u64>
    priv named_places: Map<str, u64>
    /// How much memory is used by what is never freed.
    priv kept: u64 = 0
    priv globals: Vec<Value> = []
    priv global_names: Vec<str> = []
    /// Functions of the library that are written in Python themselves.
    priv ours: Map<str, Value>
    priv natives: Map<str, u64>
    /// What has to be known about each of them for every call.
    priv traits: Vec<Trait> = []
    priv heap: Vec<Object> = []
    priv free: Vec<u64> = []
    // The thread that runs now. Its own fields are in `threads` while it doesn't.
    priv stack: Vec<Value> = []
    priv frames: Vec<Frame> = []
    priv frame: Frame = Frame { code: 0 }
    priv threads: Vec<Thread> = []
    /// Those that can be used again.
    priv spare: Vec<u64> = []
    priv current: u64 = 0
    priv delivered: Option<Delivered> = .None
    /// Whether the program knows `await`, and with that when to wait for what it calls.
    priv is_async: bool = false
    /// Whether there may be values that have to be waited for, or generators.
    priv is_lazy: bool = false
    /// How long the program has slept, in microseconds.
    priv slept: i64 = 0
    priv limits: Limits
    priv steps: u64 = 0
    priv bytes: u64 = 0
    priv next_sweep: u64 = SMALLEST_SWEEP
    priv tools: Vec<Tool>
    /// What the program calls the tools.
    priv tool_names: Vec<str>
    priv asked: Vec<Asked> = []
    priv waiting_calls: Vec<u64> = []
    /// Calls whose result nobody has got yet.
    priv unseen: Vec<u64> = []
    priv unseen_coroutines: u64 = 0
    priv has_answers: bool = false
    /// An error that is raised once the calls that were made before it are answered.
    priv held_back: Option<Value> = .None
    priv calls: u64 = 0
    priv output: str = ""
    priv is_cut: bool = false
    priv result: Value = .Nothing
    priv trace: Vec<(u64, str)> = []
    priv source: str
    priv patterns: Vec<Expression> = []
    /// Microseconds since 1970, which is the time for the whole run.
    priv now: Option<i64>
    priv seed: u64
}
```

### `agent.code.Pause`

Why a program stopped, for now or for good.

```blood
pub enum Pause {
    /// It can't go on before all of these calls are answered. See [[Machine.answer]].
    Asks { calls: Vec<Asked> }
    /// `problem` is empty if it got to its end. `result` is the value of its last line, if that has one.
    Ended { output: str, result: str, problem: str }
}
```

### `agent.code.Tool`

A function that the program can call, with the names of its parameters in order. If there is a
`refusal`, a call fails with that.

```blood
pub struct Tool { name: str, params: Vec<str> = [], refusal: str = "" }
```

## Functions

### `agent.code.Machine.answer`

The answer to a call that the program made: what the tool returned, or why it failed.

```blood
pub fn Machine.answer(mut m: Machine, call: u64, content: str, is_error: bool)
```

### `agent.code.Machine.go_on`

Goes on until the program ends or needs an answer. After `Pause.Asks`, every call has to be answered first.

```blood
pub fn Machine.go_on(mut m: Machine) -> Pause
```

### `agent.code.Machine.printed`

What the program has printed so far.

```blood
pub fn Machine.printed(m: Machine) -> str
```

### `agent.code.Machine.start`

Reads a program and gets it ready. `now` is what it is told is the time, in microseconds since 1970, if it has a clock,
and `seed` is where its random numbers come from. With the same of all of these, a program always
makes the same calls.

```blood
pub fn Machine.start(source: str, move tools: Vec<Tool>, limits: Limits, now: Option<i64>, seed: u64) -> Machine fails { BadCode }
```

### `agent.code.Machine.steps_taken`

How much of its steps the program has used.

```blood
pub fn Machine.steps_taken(m: Machine) -> u64
```

### `agent.code.names_for`

The names of tools, or of the parameters of one, as a program can write them. No two are the same, and
no tool takes the name of something that Python has.

```blood
pub fn names_for(names: Vec<str>, are_tools: bool) -> Vec<str>
```
