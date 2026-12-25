# `agent.eval`

Checks of what agents answer.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.eval.Judge`

Decides whether an answer does what it must, where no rule can tell.

```blood
pub shareable service Judge { fn verdict(question: str, answer: str, must: str) -> Verdict }
```

### `agent.eval.Watch`

Watches one try, also inside the steps of a workflow.

```blood
pub shareable service Watch {
    /// All that happened since the layer was provided, with how it ended.
    fn trial(ended: Result<agent.Outcome, agent.RunError>) -> Trial
}
```

## Layers

### `agent.eval.Judge.Absent`

For cases without `Check.Judged`: it passes nothing.

```blood
pub layer Judge.Absent: Judge
```

### `agent.eval.Judge.Model`

Asks a language model. Use another model than the one that answers, since models like their own
answers better.

```blood
pub layer Judge.Model(config: agent.Config): Judge needs { agent.Model, std.tasks.Tasks }
```

### `agent.eval.Watched`

Keeps track of what an agent does with one question, so that [`Watch`](#agentevalwatch) can tell. See [`evaluate`](#agentevalevaluate).

```blood
pub layer Watched: agent.Events, Watch needs { std.sys.Clock }
```

## Types

### `agent.eval.Call`

A tool that the agent used, with its arguments as JSON.

```blood
pub struct Call { tool: str, args: str }
```

### `agent.eval.Case`

Something to ask an agent, and what must be true of its answer. `files` go along with the question.

```blood
pub struct Case { name: str, question: str, files: Vec<agent.Part> = [], history: Vec<agent.Message> = [], checks: Vec<Check> }
```

### `agent.eval.Check`

Something that must be true of an answer. In JSON: `{"Says": {"any": ["Friday"]}}`.

```blood
pub enum Check {
    /// The answer has at least one of these, in upper or lower case.
    Says { any: Vec<str> }
    /// The answer has none of these.
    SaysNone { of: Vec<str> }
    /// The agent used `tool`, and one of its calls had at least the arguments in `with`, a JSON object.
    Uses { tool: str, with: str = "{}" }
    /// The agent used none of these tools, or no tool at all if the list is empty.
    UsesNone { of: Vec<str> }
    /// The answer was finished within these limits. Zero means no limit.
    Within { seconds: u64 = 0, tokens: u64 = 0 }
    /// A language model finds that the answer does this. See [[Judge]].
    Judged { must: str }
}
```

### `agent.eval.Report`

How all tries went.

```blood
pub struct Report { tries: Vec<Tried> }
```

### `agent.eval.Trial`

What an agent did with a question. `problem` says why there is no answer.

```blood
pub struct Trial { text: str = "", problem: str = "", calls: Vec<Call> = [], usage: agent.Usage = agent.Usage {}, took_ms: u64 = 0 }
```

### `agent.eval.Tried`

One try at a case. It passed if there are no `faults`.

```blood
pub struct Tried { name: str, attempt: u64, faults: Vec<str>, trial: Trial }
```

### `agent.eval.Verdict`

The reason comes first, so that the model has thought before it decides.

```blood
pub struct Verdict { why: str, passed: bool }
```

## Functions

### `agent.eval.evaluate`

Asks every case `repeats` times, up to four at a time, since a model doesn't always answer
the same. `answer` calls a function that runs the agent, such as

    fn answer(c: agent.eval.Case) -> agent.eval.Trial needs { agent.Model, agent.Toolbox, std.sys.Clock, std.tasks.Tasks } {
        provide { agent.eval.Watched } { agent.eval.Watch.trial(try agent.run(config, c.history, c.question)) }
    }

```blood
pub fn evaluate(cases: [Case], answer: (Case) -> Trial, repeats: u64 = 1) -> Report needs { Judge, std.tasks.Tasks }
```

### `agent.eval.Report.all_passed`

Whether nothing was wrong with any answer.

```blood
pub fn Report.all_passed(r: Report) -> bool
```

### `agent.eval.Report.score`

How many tries passed, in percent.

```blood
pub fn Report.score(r: Report) -> u64
```

### `agent.eval.Report.table`

A Markdown table with a row for each case, and what went wrong below it.

```blood
pub fn Report.table(r: Report) -> str
```

### `agent.eval.Tried.passed`

Whether nothing was wrong with the answer.

```blood
pub fn Tried.passed(t: Tried) -> bool
```
