"""What the servers keep in the emulators of Cosmos DB or Firestore, shown as the tables that Postgres would have.

So the suites can ask the same questions in SQL whatever the servers use. Needs COSMOS_URL or FIRESTORE_URL.
With FIRESTORE_PROJECT, FIRESTORE_DATABASE and GOOGLE_TOKEN, it's a real Firestore database behind a proxy.
"""
import base64, datetime, hashlib, hmac, json, os, sqlite3, time, urllib.error, urllib.parse, urllib.request

STORAGE = os.environ.get("STORAGE", "")
PROJECT, FIRESTORE_DATABASE, TOKEN = os.environ.get("FIRESTORE_PROJECT"), os.environ.get("FIRESTORE_DATABASE", "(default)"), os.environ.get("GOOGLE_TOKEN", "owner")
COSMOS_URL, FIRESTORE_URL = os.environ.get("COSMOS_URL"), os.environ.get("FIRESTORE_URL")
# Everybody who has the emulator has this key.
KEY = "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw=="

def settings(database):
    if STORAGE == "cosmos": return {"COSMOS_URL": COSMOS_URL, "COSMOS_KEY": KEY, "COSMOS_DATABASE": database}
    return {"FIRESTORE_URL": FIRESTORE_URL, "FIRESTORE_PROJECT": project(database), "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "FIRESTORE_COLLECTION": collection(database), "GOOGLE_TOKEN": TOKEN}

# The emulator has as many projects as one likes. In a real one, each server gets a collection instead.
def project(database): return PROJECT or database.replace("_", "-")
def collection(database): return database if PROJECT else "agent_items"
def documents(database): return f"projects/{project(database)}/databases/{FIRESTORE_DATABASE}/documents"

def firestore(method, path, body=None): return ask(method, f"{FIRESTORE_URL}/v1/{path}", body, {"Authorization": f"Bearer {TOKEN}"})[0]

def ask(method, url, body=None, headers={}):
    request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"} | headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as reply: return json.loads(reply.read() or b"null"), reply.headers
    except urllib.error.HTTPError as e:
        if e.code == 404: return None, e.headers
        raise AssertionError(f"{method} {url}: {e.code} {e.read()[:500]}")

def cosmos(method, kind, link, path, body=None, **headers):
    date = datetime.datetime.now(datetime.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    signed = hmac.new(base64.b64decode(KEY), f"{method.lower()}\n{kind}\n{link}\n{date.lower()}\n\n".encode(), hashlib.sha256).digest()
    token = urllib.parse.quote(f"type=master&ver=1.0&sig={base64.b64encode(signed).decode()}", safe="")
    return ask(method, f"{COSMOS_URL}/{path}", body, {"authorization": token, "x-ms-date": date, "x-ms-version": "2020-07-15", "Content-Type": "application/json"} | {k.replace("_", "-"): v for k, v in headers.items()})

def drop(database):
    if STORAGE == "cosmos": cosmos("DELETE", "dbs", f"dbs/{database}", f"dbs/{database}")
    elif not PROJECT: ask("DELETE", f"{FIRESTORE_URL}/emulator/v1/{documents(database)}")
    else:
        while names := [d["name"] for d in (firestore("GET", f"{documents(database)}/{collection(database)}?pageSize=300&mask.fieldPaths=kind") or {}).get("documents", [])]:
            firestore("POST", f"{documents(database)}:commit", {"writes": [{"delete": n} for n in names]})

def items(database, whole=True):
    """Every item. If `whole`, those that were cut into pieces are put together again."""
    found = []
    if STORAGE == "cosmos":
        here, more = f"dbs/{database}/colls/items", {}
        while True:
            asked = {"query": "SELECT * FROM c" + ("" if whole else " WHERE c.kind != 'piece'")}
            page, headers = cosmos("POST", "docs", here, f"{here}/docs", asked, Content_Type="application/query+json", x_ms_documentdb_isquery="True", x_ms_documentdb_query_enablecrosspartition="True", x_ms_max_item_count="1000", **more)
            found += [{k: d.get(k) for k in ("part", "id", "kind", "tags", "pieces", "body")} for d in (page or {}).get("Documents", [])]
            if not headers.get("x-ms-continuation"): break
            more = {"x_ms_continuation": headers["x-ms-continuation"]}
    else:
        here, page = f"{documents(database)}/{collection(database)}", ""
        while True:
            if whole: reply = firestore("GET", f"{here}?pageSize=300&pageToken={urllib.parse.quote(page)}")
            else:
                no_pieces = {"fieldFilter": {"field": {"fieldPath": "kind"}, "op": "NOT_EQUAL", "value": {"stringValue": "piece"}}}
                found_now = firestore("POST", f"{documents(database)}:runQuery", {"structuredQuery": {"from": [{"collectionId": collection(database)}], "where": no_pieces}})
                reply = {"documents": [r["document"] for r in found_now or [] if "document" in r]}
            for d in (reply or {}).get("documents", []):
                part, id = d["name"].rsplit("/", 1)[1].split("~", 1); fields = d.get("fields", {})
                text = lambda name: fields.get(name, {}).get("stringValue", "")
                tags = {k: v["stringValue"] for k, v in fields.get("tags", {}).get("mapValue", {}).get("fields", {}).items()}
                found.append({"part": part, "id": id, "kind": text("kind"), "tags": tags, "pieces": text("pieces"), "body": text("body")})
            page = (reply or {}).get("nextPageToken", "")
            if not page: break
    pieces = {(i["part"], i["id"]): i["body"] for i in found if i["kind"] == "piece"}
    found = [i for i in found if i["kind"] != "piece"]
    for i in found:
        if i["pieces"]: i["body"] = "".join(b for (part, id), b in sorted(pieces.items()) if part == i["part"] and id.startswith(f"{i['id']}!{i['pieces']}:"))
    return found

def put(database, item):
    if STORAGE == "cosmos":
        here = f"dbs/{database}/colls/items"
        cosmos("POST", "docs", here, f"{here}/docs", item | {"pieces": "", "size": len(item["body"].encode())}, x_ms_documentdb_is_upsert="True", x_ms_documentdb_partitionkey=json.dumps([item["part"]]))
        return
    text = lambda v: {"stringValue": v}
    fields = {"part": text(item["part"]), "kind": text(item["kind"]), "body": text(item["body"]), "size": {"integerValue": str(len(item["body"].encode()))}, "tags": {"mapValue": {"fields": {k: text(v) for k, v in item["tags"].items()}}}}
    firestore("POST", f"{documents(database)}:commit", {"writes": [{"update": {"name": f"{documents(database)}/{collection(database)}/{item['part']}~{item['id']}", "fields": fields}}]})

def tables(database, whole):
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE sessions(id, owner, outside, created_at); CREATE TABLE runs(id, session, agent, status, created_at); CREATE TABLE events(run, seq, kind, body);
        CREATE TABLE files(id, session, name); CREATE TABLE said(run, n, body); CREATE TABLE documents(id, owner, name, status); CREATE TABLE passages(document, n, body, meaning)""")
    all = items(database, whole); runs, learned = {}, {}
    row = lambda table, *values: db.execute(f"INSERT INTO {table} VALUES({','.join('?' * len(values))})", values)
    for i in all:
        if i["kind"] == "session": s = json.loads(i["body"]); row("sessions", s["id"], s["owner"], s.get("outside", ""), s["created"])
        if i["kind"] == "run": r = json.loads(i["body"]); runs[r["session"], r["no"]] = r["id"]; row("runs", r["id"], r["session"], r["agent"], r["status"], r["created"] + r["no"] / 1e6)
        if i["kind"] == "document": d = json.loads(i["body"]); learned[d["id"]] = d["learned"]; row("documents", d["id"], d["owner"], d["name"], d["status"])
    for i in all:
        names = i["id"].split(":")
        if len(names) == 5 and names[2] == "e": row("events", runs.get((names[1], int(names[3]))), int(names[4]), "message" if i["kind"] == "answer" else i["kind"], i["body"])
        if len(names) == 5 and names[2] == "u": row("said", runs.get((names[1], int(names[3]))), int(names[4]), i["body"])
        if i["kind"] == "file": row("files", names[3], names[1], json.loads(i["body"].split("\n", 1)[0])["name"] if i["body"] else "")
        if i["kind"] == "passage": row("passages", names[1], int(names[3]), i["body"], "known" if int(names[3]) <= learned.get(names[1], 0) else None)
    return db

def psql(sql, database):
    if database == "postgres":
        if sql.startswith("DROP DATABASE"): drop(sql.split()[2])
        return ""
    return "\n".join("|".join("" if v is None else str(v) for v in row) for row in tables(database, any(t in sql for t in ("files", "events", "said", "passages"))).execute(sql))

def made_older(database, days, sessions=(), outside="", is_whole=True):
    """As if these conversations had been begun so many days ago, and if `is_whole` also asked in for the last time."""
    if not is_whole: return
    for i in items(database):
        s = json.loads(i["body"]) if i["kind"] == "session" else None
        if s and (s["id"] in sessions or (outside and s.get("outside", "").startswith(outside))):
            i["tags"]["day"] = f"{i['tags']['day'].split(':')[0]}:{int((time.time() - days * 86400) * 1000):013}"
            put(database, i)

def second_last_event_is(database, run, body):
    all = items(database); r = next(json.loads(i["body"]) for i in all if i["kind"] == "run" and json.loads(i["body"])["id"] == run)
    events = sorted((i for i in all if i["id"].startswith(f"s:{r['session']}:e:{r['no']:06}:")), key=lambda i: i["id"])
    put(database, events[-2] | {"body": body, "kind": "answer"})

def made_longer(database, session, bytes):
    """As if so much had been said."""
    for i in items(database):
        r = json.loads(i["body"]) if i["kind"] == "run" else None
        if r and r["session"] == session: r["tally"]["messages"] += bytes; put(database, i | {"body": json.dumps(r)})
