# `agent.items`

Named texts in Cosmos DB and Firestore, which the server and the vector stores are built on.

<sub>Written by `tools/reference.py` from the comments in the source. [All packages](README.md)</sub>

## Services

### `agent.items.Items`

A database of items. Whoever reads after a change sees the change.

```blood
pub shareable service Items {
    fn get(part: str, id: str) -> Option<Item> fails { Error }
    /// In the order of their names.
    fn list(of: Range) -> Vec<Item> fails { Error }
    fn find(by: Tagged) -> Vec<Item> fails { Error }
    /// Makes all these changes, or none of them. At most a hundred, all to items of `part`.
    fn commit(part: str, writes: Vec<Write>) fails { Error }
}
```

### `agent.items.Wire`

Takes calls to a database that is reached by HTTP.

```blood
pub shareable service Wire { fn send(call: Call) -> Reply fails { Error } }
```

## Layers

### `agent.items.Items.InCosmos`

Keeps items in Cosmos DB for NoSQL. The account's default consistency has to be Strong, or
BoundedStaleness if it has only one region. See [`Cosmos.set_up_items`](#agentitemscosmosset_up_items).

```blood
pub layer Items.InCosmos(c: Cosmos): Items needs { agent.models.Credentials, Wire, std.sys.Clock, std.sys.Random }
```

### `agent.items.Items.InFirestore`

Keeps items in Firestore. It needs no other index than those that Firestore makes by itself. Leave the
field `body` out of these, because nothing looks for it and it would cost with every change.

```blood
pub layer Items.InFirestore(f: Firestore): Items needs { agent.models.Credentials, Wire, std.sys.Clock, std.sys.Random }
```

### `agent.items.Items.InMemory`

Keeps items as long as the program runs, for tests and for trying things out.

```blood
pub layer Items.InMemory: Items
```

### `agent.items.Wire.Http`

Makes the calls with `http.Client.Reactor(CONNECTIONS)`, which keeps its connections open for the next ones. A
call that `is_question` is made again if the connection turns out to have been closed in the meantime.

```blood
pub layer Wire.Http: Wire needs { http.Client }
```

## Types

### `agent.items.Call`

A question to a database, or a change to it.

```blood
pub struct Call { method: http.Method = .Post, url: str, headers: Vec<(str, str)>, body: str = "", is_question: bool = false }
```

### `agent.items.Cosmos`

A container of Cosmos DB for NoSQL. `url` is plain HTTP to a local proxy for the account's address. Without a
`key`, requests are signed in with [`agent.models.Credentials`](models.md#agentmodelscredentials) for `https://cosmos.azure.com`, and the
container has to be there already. `throughput` is how many request units a second to order when it is made; 0
leaves that to the account. `patience_ms` is how long to go on when the database has too much to do.

```blood
pub struct Cosmos { url: str, database: str = "agents", container: str = "items", key: str = "", throughput: u64 = 0, patience_ms: u64 = 5000 }
```

### `agent.items.Error`

Why the database didn't do what it was asked to.

```blood
pub enum Error {
    /// Something that was to be created is there, or something that was to be changed isn't what it was.
    /// After an error of another kind, that can be because the change was made after all.
    Clash
    /// The database has too much to do.
    Busy
    TooLarge { why: str }
    /// It isn't known whether the database did what it was asked to.
    Unreachable { why: str }
    Refused { why: str }
}
```

### `agent.items.Firestore`

A collection of a Firestore database in native mode. `url` is plain HTTP to a local proxy for
`https://firestore.googleapis.com`. Requests are signed in with [`agent.models.Credentials`](models.md#agentmodelscredentials).

```blood
pub struct Firestore { url: str, project: str, database: str = "(default)", collection: str = "agent_items" }
```

### `agent.items.Item`

A text with a name. `part` says what it belongs to: only items of one part can be changed together. Both
names are of letters, digits and `:_-.=`, and `size` is the length of the body.

`etag` says which version of the item this is. Databases make a new one with every change.

```blood
pub struct Item { part: str = "", id: str, kind: str = "", tags: Vec<Tag> = [], body: str = "", size: u64 = 0, etag: str = "", pieces: str = "" }
```

### `agent.items.Range`

The items of a part with names from `from` up to `to`, which isn't one of them. With `kinds`, only those of
these kinds. If it `is_light`, they come without their bodies.

```blood
pub struct Range { part: str, from: str, to: str, kinds: Vec<str> = [], limit: u64 = std.u64.MAX, is_light: bool = false, with_pieces: bool = false }
```

### `agent.items.Reply`

What the database answered. `more` says where to go on with a long list, and `wait_ms` how long to wait
before trying again.

```blood
pub struct Reply { status: u16, text: str, more: str = "", reason: str = "", wait_ms: u64 = 0 }
```

### `agent.items.Tag`

Something to find an item by without knowing its part, like `open: "queued"`.

```blood
pub struct Tag { name: str, value: str }
```

### `agent.items.Tagged`

Items of any part whose tag has a value from `from` to `to`, in no particular order.

```blood
pub struct Tagged { tag: str, from: str, to: str, limit: u64 = std.u64.MAX, is_light: bool = false }
```

### `agent.items.Write`

A change to one item. See [`Items`](#agentitemsitems).

```blood
pub enum Write {
    /// Only if there is no such item.
    Create { item: Item }
    /// Only if the item is still the one with this `etag`.
    Replace { item: Item }
    /// Whatever is there.
    Put { item: Item }
    /// Only if the item is there, and is the one with this `etag` if it has one.
    Remove { item: Item }
}
```

## Functions

### `agent.items.after`

What to ask for after `last`, to go on with a list.

```blood
pub fn after(last: str) -> str
```

### `agent.items.compare`

A condition for a query, such as `compare("size", "LESS_THAN", value)`. `value` is a value in Firestore's
own JSON.

```blood
pub fn compare(name: str, op: str, value: str) -> str
```

### `agent.items.Cosmos.call`

Asks for something of the kind `kind` (`dbs`, `colls` or `docs`). `link` is what the request is about, as
`dbs/NAME/colls/NAME`, and `path` where to send it. The method is `Get` or `Post`.

```blood
pub fn Cosmos.call(c: Cosmos, method: http.Method, kind: str, link: str, path: str, body: str, headers: Vec<(str, str)>) -> Reply
    needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Cosmos.change`

Makes at most a hundred changes to one part, or none of them. They are operations of a transactional batch,
as JSON that begins with the `operationType`.

```blood
pub fn Cosmos.change(c: Cosmos, part: str, operations: Vec<str>) needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Cosmos.consistency`

How sure a reader of the account is to see what was written before: `Strong`, `BoundedStaleness`,
`Session`, `ConsistentPrefix` or `Eventual`.

```blood
pub fn Cosmos.consistency(c: Cosmos) -> str needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Cosmos.query`

The documents that a query finds: in one part, or in all if `part` is empty. `values` are JSON, for the
names in the query like `@from`.

```blood
pub fn Cosmos.query(c: Cosmos, part: str, sql: str, values: Vec<(str, str)>, limit: u64) -> Vec<std.json.Value>
    needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Cosmos.set_up`

Makes the database and the container if they aren't there. `policy` is what else to say of the container,
like `,"indexingPolicy":{…}`. Only an account's key may do this, so without one it only looks.

```blood
pub fn Cosmos.set_up(c: Cosmos, policy: str) needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Cosmos.set_up_items`

Makes what [`Items.InCosmos`](#agentitemsitemsincosmos) needs, and checks that readers see what was written before.

```blood
pub fn Cosmos.set_up_items(c: Cosmos) needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Firestore.ask`

Asks for something of all documents, like `runQuery` or `commit`.

```blood
pub fn Firestore.ask(f: Firestore, method: str, body: str) -> Reply needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Firestore.ask_all`

The answers of a method that has several, without the errors that can be among them.

```blood
pub fn Firestore.ask_all(f: Firestore, method: str, body: str) -> Vec<std.json.Value> needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Firestore.change`

Makes all of these changes or none of them. They are writes as JSON.

```blood
pub fn Firestore.change(f: Firestore, all: Vec<str>) needs { agent.models.Credentials, Wire, std.sys.Clock } fails { Error }
```

### `agent.items.Firestore.name`

The full name of a document. What belongs together has the same `part`.

```blood
pub fn Firestore.name(f: Firestore, part: str, id: str) -> str
```

### `agent.items.Firestore.root`

What the names of all its documents begin with.

```blood
pub fn Firestore.root(f: Firestore) -> str
```

### `agent.items.Item.tag`

The value of the tag `name`, or an empty text.

```blood
pub fn Item.tag(i: Item, name: str) -> str
```

### `agent.items.sweep`

Removes all items in the range, with what is left of bodies that were too long for one item. If
something is added meanwhile, it may stay.

```blood
pub fn sweep(of: Range) needs { Items } fails { Error }
```

### `agent.items.tagged`

All items whose tag has just this value.

```blood
pub fn tagged(tag: str, value: str) -> Tagged
```

### `agent.items.under`

All items of a part whose names begin with `prefix`.

```blood
pub fn under(part: str, prefix: str) -> Range
```

## Constants

### `agent.items.CONNECTIONS`

How to connect to a database for `Wire.Http`: through a proxy on this machine, or an emulator. Connections are
kept for less time than those wait for the next request.

```blood
pub const CONNECTIONS: http.ClientReactorConfig = …
```
