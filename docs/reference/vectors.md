# `agent.vectors`

Vector stores, and agents' tools for them.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.vectors.Vectors`

Collections of records. A collection is there as soon as it has a record.

```blood
pub shareable service Vectors {
    /// Adds records, or replaces those with the same IDs.
    fn put(collection: str, records: Vec<Record>) fails { VectorError }
    /// The records with these IDs that are there, in the same order.
    fn get(collection: str, ids: Vec<str>) -> Vec<Record> fails { VectorError }
    fn list(collection: str, filter: Option<Filter>, order: Vec<Order>, top: u64, skip: u64) -> Vec<Record> fails { VectorError }
    /// How many there were.
    fn remove(collection: str, ids: Vec<str>) -> u64 fails { VectorError }
    /// The best first.
    fn search(collection: str, query: Query) -> Vec<Found> fails { VectorError }
    fn collections() -> Vec<str> fails { VectorError }
    fn drop(collection: str) fails { VectorError }
}
```

## Layers

### `agent.vectors.Records`

Lets the model search the shelf's records and read them, and change them if the shelf allows that.

```blood
pub layer Records(shelf: Shelf): agent.Toolbox needs { agent.Toolbox, Vectors, agent.models.Embeddings }
```

### `agent.vectors.Vectors.InCosmos`

Keeps the records in Cosmos DB for NoSQL, in a container that [`set_up_cosmos`](#agentvectorsset_up_cosmos) made for vectors of `length`
numbers. Up to a hundred records at a time are kept together, or none of them. Cosmos DB keeps whole numbers in
`fields` exactly up to 2 to the power of 53. Unless the account's consistency is Strong, or BoundedStaleness in one
region, a search right after a change may not show it yet.

```blood
pub layer Vectors.InCosmos(at: agent.items.Cosmos, length: u64): Vectors needs { agent.models.Credentials, agent.items.Wire, std.sys.Clock }
```

### `agent.vectors.Vectors.InFile`

Keeps the records in a SQLite file, which this process may share with others on the same machine. A search
reads the whole collection, so it's for thousands of records and not for millions.

```blood
pub layer Vectors.InFile(path: str): Vectors needs { std.sys.Clock, std.sys.Fs, std.sys.Random }
```

### `agent.vectors.Vectors.InFirestore`

Keeps the records in Firestore. Vectors have at most 2048 numbers, and to find the nearest it needs a composite
index of `part` and the vector in the collection that `at` names, which docs/library.md shows. Up to a
hundred records at a time are kept together, or none of them. A search with a filter that few of the nearest
records fit reads the whole collection, and a search for words reads the words of each record that has one.

```blood
pub layer Vectors.InFirestore(at: agent.items.Firestore): Vectors needs { agent.models.Credentials, agent.items.Wire, std.sys.Clock }
```

### `agent.vectors.Vectors.InMemory`

Keeps the records in this process, so they are gone when it ends.

```blood
pub layer Vectors.InMemory: Vectors
```

### `agent.vectors.Vectors.InPostgres`

Keeps the records in Postgres, without any extension. A search compares one bit for each number first,
and the numbers themselves only for the nearest records.

```blood
pub layer Vectors.InPostgres(config: pg.Config): Vectors needs { std.sys.Net, std.sys.Dns, std.sys.Poll, std.sys.Clock, std.sys.Random, crypto.Crypto, tls.Tls }
```

## Types

### `agent.vectors.Filter`

Which records to look at, by their fields. Values are JSON. A field of another kind than the value never
fits, and neither does one that is missing.

```blood
pub enum Filter {
    Is { field: str, value: std.json.Value }
    OneOf { field: str, values: Vec<std.json.Value> }
    Above { field: str, value: std.json.Value }
    AtLeast { field: str, value: std.json.Value }
    Below { field: str, value: std.json.Value }
    AtMost { field: str, value: std.json.Value }
    /// A text with this in it, or a list with it as an item.
    Contains { field: str, text: str }
    StartsWith { field: str, text: str }
    /// Not there, or null.
    Missing { field: str }
    All { of: Vec<Filter> }
    Any { of: Vec<Filter> }
    None { of: Vec<Filter> }
}
```

### `agent.vectors.Found`

`score` is how close the record's meaning is to the question's, from -1 to 1, or without a vector how
well its words fit. If both are asked for, it only says which record comes first.

```blood
pub struct Found { record: Record, score: f64 }
```

### `agent.vectors.Order`

Numbers come first, then texts, and last the records without the field.

```blood
pub struct Order { field: str, descending: bool = false }
```

### `agent.vectors.Query`

What to look for: records that mean the same as `vector`, records with the words in `words`, or both.

```blood
pub struct Query { vector: Vec<f64> = [], words: str = "", filter: Option<Filter> = .None, top: u64 = 8, skip: u64 = 0, least_score: f64 = -1.0 }
```

### `agent.vectors.Record`

Something to find again. `fields` is a JSON object with whatever else is known about it, and `vector` is
what the text means, as numbers from an embedding model. See [`keep`](#agentvectorskeep).

```blood
pub struct Record { id: str, text: str, fields: str = "{}", vector: Vec<f64> = [] }
```

### `agent.vectors.Shelf`

A collection as an agent uses it. Its tools are called after `name`, and `about` tells the model what the
records are.

```blood
pub struct Shelf {
    collection: str
    name: str = "records"
    about: str = ""
    /// The fields that the model can narrow a search by.
    fields: Vec<str> = []
    /// Lets the model add, change and delete records, each time with a person's approval.
    can_change: bool = false
    top: u64 = 8
    /// How long the vectors are.
    dimensions: u64 = 768
}
```

### `agent.vectors.VectorError`

Why a vector store didn't do what it was asked to.

```blood
pub enum VectorError {
    /// The vectors of a collection are all of the same length.
    WrongLength { expected: u64, got: u64 }
    Invalid { why: str }
    Store { why: str }
    /// The embedding model didn't answer.
    Model { error: agent.ModelError }
}
```

## Functions

### `agent.vectors.closeness`

The cosine of the angle between two vectors.

```blood
pub fn closeness(a: [f64], b: [f64]) -> f64
```

### `agent.vectors.Filter.fits`

Whether a record with these `fields` passes the filter.

```blood
pub fn Filter.fits(f: Filter, fields: std.json.Value) -> bool
```

### `agent.vectors.find`

The records that answer a question best, by meaning and by words. `words` are those of the question if empty.

```blood
pub fn find(shelf: Shelf, question: str, words: str, filter: Option<Filter>) -> Vec<Found> needs { Vectors, agent.models.Embeddings } fails { VectorError }
```

### `agent.vectors.keep`

Adds records, or replaces those with the same IDs. Those without a vector get one from the embedding model.
Without a model, they are found by their words only.

```blood
pub fn keep(shelf: Shelf, records: Vec<Record>) needs { Vectors, agent.models.Embeddings } fails { VectorError }
```

### `agent.vectors.set_up_cosmos`

Makes the container for [`Vectors.InCosmos`](#agentvectorsvectorsincosmos). All its vectors have `length` numbers. `index` is `diskANN`, `quantizedFlat` or `flat`. Without a key, it only looks
whether the container is there. Set `at.throughput` for more than a few hundred records: an account that isn't
serverless gives 400 request units a second by default.

```blood
pub fn set_up_cosmos(at: agent.items.Cosmos, length: u64, index: str) needs { agent.models.Credentials, agent.items.Wire, std.sys.Clock } fails { VectorError }
```

### `agent.vectors.Shelf.context`

What an agent should know to answer `question`, to add to its instructions, or nothing. For agents that
shouldn't have to search by themselves.

```blood
pub fn Shelf.context(shelf: Shelf, question: str) -> str needs { Vectors, agent.models.Embeddings } fails { VectorError }
```
