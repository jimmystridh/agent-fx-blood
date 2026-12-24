# ---- expenses
import json, re
from collections import defaultdict
docs = json.loads(json.dumps([{"id": i, "title": f"Report {i}", "text": f"Travel costs: {i * 1250} SEK for {'train' if i % 2 else 'flight'}. Hotel: {i * 100:.2f} SEK"} for i in range(1, 8)]))
total = 0; by_kind = defaultdict(int); rows = []
for doc in docs:
    m = re.search(r"Travel costs?:\s*([\d.,]+)\s*SEK for (\w+)", doc["text"])
    if not m: continue
    amount = int(m.group(1).replace(",", ""))
    total += amount; by_kind[m.group(2)] += amount
    rows.append((doc["title"], amount))
print(f"Total: {total:,} SEK")
for kind, amount in sorted(by_kind.items(), key=lambda kv: kv[1], reverse=True): print(f"- {kind:<8}{amount:>10,} ({amount / total:.1%})")
print(max(rows, key=lambda r: r[1]), json.dumps(dict(by_kind), indent=2))
# ---- markdown table
rows = [{"name": "Ann", "score": 91.256, "ok": True}, {"name": "Björn", "score": 78, "ok": False}]
headers = list(rows[0].keys())
print("| " + " | ".join(headers) + " |")
print("|" + "|".join("---" for _ in headers) + "|")
for r in rows: print("| " + " | ".join(f"{v:.1f}" if isinstance(v, float) else str(v) for v in r.values()) + " |")
widths = [max(len(str(r[h])) for r in rows + [dict(zip(headers, headers))]) for h in headers]
for r in rows: print("  ".join(str(r[h]).ljust(w) for h, w in zip(headers, widths)))
# ---- dates and deadlines
from datetime import datetime, timedelta, date
today = date(2026, 12, 24)
events = [("Release", "2027-01-15"), ("Review", "2026-12-28"), ("Retro", "2026-12-20")]
for name, d in sorted(events, key=lambda e: datetime.strptime(e[1], "%Y-%m-%d")):
    when = datetime.strptime(d, "%Y-%m-%d").date(); left = (when - today).days
    print(f"{name:10} {when:%a %d %b %Y} {'in ' + str(left) + ' days' if left >= 0 else str(-left) + ' days ago'}")
def working_days(a, b):
    n = 0
    while a < b:
        if a.weekday() < 5: n += 1
        a += timedelta(days=1)
    return n
print(working_days(date(2026, 12, 1), date(2027, 1, 1)), [str(date(2026, m, 1) - timedelta(days=1)) for m in range(1, 5)])
# ---- word counts
import re
from collections import Counter
text = """Det var en gång en katt. Katten hette Måns, och katten Måns var en glad katt!"""
words = re.findall(r"[a-zåäö]+", text.lower())
c = Counter(words); print(c.most_common(3), len(words), len(c), round(sum(len(w) for w in words) / len(words), 2))
print({w: n for w, n in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:4]})
# ---- csv by hand
csv_text = "name,qty,price\nPen,10,1.5\nBook,3,12.25\n\"Bag\",1,40\n"
lines = [l for l in csv_text.strip().split("\n") if l.strip()]
header = lines[0].split(",")
items = [dict(zip(header, (v.strip().strip('"') for v in l.split(",")))) for l in lines[1:]]
for i in items: i["total"] = int(i["qty"]) * float(i["price"])
print(items); print(sum(i["total"] for i in items), round(sum(i["total"] for i in items) / len(items), 2))
# ---- binary search and recursion
def search(xs, x):
    lo, hi = 0, len(xs) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if xs[mid] == x: return mid
        if xs[mid] < x: lo = mid + 1
        else: hi = mid - 1
    return -1
print(search(list(range(0, 100, 3)), 42), search([1], 5))
def hanoi(n, a="A", b="B", c="C"): return [] if n == 0 else hanoi(n - 1, a, c, b) + [(a, c)] + hanoi(n - 1, b, a, c)
print(len(hanoi(6)), hanoi(2))
def quicksort(xs):
    if len(xs) <= 1: return xs
    p, *rest = xs
    return quicksort([x for x in rest if x < p]) + [p] + quicksort([x for x in rest if x >= p])
print(quicksort([3, 6, 1, 8, 2, 9, 2]))
def flatten(x):
    for i in x:
        if isinstance(i, (list, tuple)): yield from flatten(i)
        else: yield i
print(list(flatten([1, [2, (3, [4])], 5])))
memo = {}
def ways(n, coins):
    if n == 0: return 1
    if n < 0 or not coins: return 0
    if (n, coins) in memo: return memo[n, coins]
    memo[n, coins] = ways(n - coins[0], coins) + ways(n, coins[1:])
    return memo[n, coins]
print(ways(100, (50, 25, 10, 5, 1)))
# ---- matrix and graph
from collections import deque
import heapq
graph = {"A": {"B": 1, "C": 4}, "B": {"C": 2, "D": 5}, "C": {"D": 1}, "D": {}}
def dijkstra(start):
    dist, heap = {start: 0}, [(0, start)]
    while heap:
        d, node = heapq.heappop(heap)
        if d > dist.get(node, float("inf")): continue
        for n, w in graph[node].items():
            if d + w < dist.get(n, float("inf")): dist[n] = d + w; heapq.heappush(heap, (d + w, n))
    return dist
print(dijkstra("A"))
def bfs(start):
    seen, q, order = {start}, deque([start]), []
    while q:
        n = q.popleft(); order.append(n)
        for m in sorted(graph[n]):
            if m not in seen: seen.add(m); q.append(m)
    return order
print(bfs("A"))
A = [[1, 2], [3, 4]]; B = [[5, 6], [7, 8]]
print([[sum(a * b for a, b in zip(r, c)) for c in zip(*B)] for r in A])
grid = ["#..", ".#.", "..#"]; print("\n".join("".join(row) for row in zip(*grid[::-1])), sum(r.count("#") for r in grid))
# ---- money and rounding
price, rate, years = 1000, 0.05, 10
print(f"{price * (1 + rate) ** years:.2f}", round(19.99 * 3, 2), round(0.1 + 0.2, 10), f"{1234.5:,.2f} kr".replace(",", " "), 7 // 2 * 2, round(-1.5), round(0.5), int(1e9))
loan, r, n = 2_500_000, 0.035 / 12, 360
print(round(loan * r / (1 - (1 + r) ** -n), 2))
vals = [12.5, 7.25, 9.0]; avg = sum(vals) / len(vals); var = sum((v - avg) ** 2 for v in vals) / (len(vals) - 1)
print(avg, var, var ** 0.5, f"{avg:.3f} ± {var ** 0.5:.3f}")
# ---- validation with classes of errors
def parse_age(s):
    try: n = int(s)
    except (TypeError, ValueError): return None, f"not a number: {s!r}"
    if not 0 <= n <= 150: return None, f"out of range: {n}"
    return n, None
for s in ["42", "x", None, "200", " 7 "]:
    value, err = parse_age(s); print(value if err is None else err)
# ---- pagination
def page(n, size=3): return {"items": list(range(n * size, min((n + 1) * size, 8))), "next": n + 1 if (n + 1) * size < 8 else None}
items, cursor = [], 0
while cursor is not None:
    p = page(cursor); items.extend(p["items"]); cursor = p.get("next")
print(items)
# ---- nested data
data = {"users": [{"name": "A", "tags": ["x", "y"], "address": {"city": "Växjö"}}, {"name": "B", "tags": [], "address": None}]}
for u in data["users"]: print(u["name"], ", ".join(u["tags"]) or "-", (u.get("address") or {}).get("city", "unknown"))
print({t for u in data["users"] for t in u["tags"]} == {"x", "y"}, [u["name"] for u in data["users"] if "x" in u["tags"]], any(u["address"] is None for u in data["users"]))
def walk(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items(): yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list):
        for i, v in enumerate(x): yield from walk(v, f"{path}[{i}]")
    else: yield path, x
print(dict(walk(data)))
# ---- last expression
xs = [3, 1, 2]
sorted(xs)
# ---- time zones and stamps
from datetime import datetime, timezone, timedelta
stamps = ["2026-12-24T08:00:00Z", "2026-12-24T10:30:00+01:00", "2026-12-23T23:59:59-05:00"]
ts = sorted(datetime.fromisoformat(s.replace("Z", "+00:00")) for s in stamps)
print([t.astimezone(timezone.utc).strftime("%H:%M") for t in ts], (ts[-1] - ts[0]).total_seconds() / 3600, max(ts).isoformat(), ts[0].astimezone(timezone(timedelta(hours=1))).isoformat())
hours, rest = divmod(int((ts[-1] - ts[0]).total_seconds()), 3600); print(f"{hours}h {rest // 60:02d}m")
# ---- simulation with counts
state = [0] * 10; state[5] = 1
for step in range(4):
    state = [(state[i - 1] if i else 0) ^ (state[i + 1] if i < 9 else 0) for i in range(10)]
    print("".join("#" if c else "." for c in state))
# ---- string building
def table(rows, sep="  "):
    cols = [max(map(len, map(str, c))) for c in zip(*rows)]
    return "\n".join(sep.join(f"{str(v):<{w}}" for v, w in zip(r, cols)).rstrip() for r in rows)
print(table([("id", "name"), (1, "first"), (22, "second")]))
print("-" * 20, "=" * 5 + ">", "\t|", "a\\b", sep="\n")
word = "Räksmörgås"; print(word[::-1], word.upper(), len(word), "".join(sorted(set(word.lower()))), word.encode if False else "", sum(c in "aeiouyåäö" for c in word.lower()))
print("racecar" == "racecar"[::-1], "".join(chr((ord(c) - 97 + 13) % 26 + 97) if c.isalpha() else c for c in "hello, world"))
