# ---- lists
l = [3, 1, 2]
l.append(5); l.extend([4, 4]); l.insert(0, 9); l.insert(100, 8); l.insert(-1, 7)
print(l, len(l), l.index(4), l.count(4), l.pop(), l.pop(0), l)
l.remove(4); l.reverse(); print(l)
l.sort(); print(l); l.sort(reverse=True); print(l)
m = l.copy(); m.clear(); print(l, m, l + [1], l * 2, [0] * 3, [[]] * 2)
l += (1, 2); print(l); l *= 2; print(l)
print(sum([1, 2, 3]), sum([1.5, 2]), sum([], 5), sum([[1], [2]], []), min(l), max(l), min(3, 1, 2), max([1, 5], [2, 0]), min([], default="none"))
print(sorted([3, 1, 2]), sorted("cab", reverse=True), sorted([(2, "b"), (1, "z"), (2, "a")]), list(reversed([1, 2, 3])))
print([1, 2] == [1, 2], [1, 2] == (1, 2), [1, [2, 3]] == [1, [2, 3]], [1] < [1, 0], [] < [0])
# ---- sorting by keys
people = [{"name": "Bo", "age": 30}, {"name": "Al", "age": 25}, {"name": "Cy", "age": 30}]
print(sorted(people, key=lambda p: p["age"]))
print(sorted(people, key=lambda p: (-p["age"], p["name"])))
print([p["name"] for p in sorted(people, key=lambda p: p["age"], reverse=True)])
print(max(people, key=lambda p: p["age"])["name"], min(people, key=lambda p: p["age"])["name"], max("a", "bbb", "cc", key=len))
people.sort(key=lambda p: p["name"], reverse=True); print(people)
words = "the quick brown fox jumps over the lazy dog".split()
print(sorted(set(words), key=lambda w: (len(w), w)), sorted(words, key=len))
# ---- sort refuses mixed
sorted([1, "a"])
# ---- dicts
d = {"a": 1, "b": 2}
d["c"] = 3; d["a"] = 10
print(d, len(d), d["a"], d.get("z"), d.get("z", 0), "a" in d, "z" not in d, list(d), list(d.items()), d.pop("a"), d.pop("zz", None), d)
d.update({"x": 1}, y=2); d.update([("z", 3)]); print(d, d.setdefault("x", 9), d.setdefault("new", []), d.popitem())
print({**d, "b": 0}, d | {"b": 7}, dict(a=1, b=2), dict([("k", "v")]), dict(zip("ab", range(2))), {1: "a", 1.0: "b", True: "c"})
for k in d: print(k, end=" ")
for k, v in d.items(): print(k, v, end=";")
print(sorted(d.items(), key=lambda kv: kv[1]), max(d, key=d.get), sum(d.values()), {v: k for k, v in d.items()})
d |= {"q": 1}; print(d); d.clear(); print(d, not d, dict.fromkeys(["a", "b"], 0), dict.fromkeys("ab"))
print({"a": 1, "b": 2} == {"b": 2, "a": 1}, {"a": 1} == {"a": 2}, {(1, 2): "t", None: "n", 1.5: "f"})
e = {"n": {"m": [1, {"o": 5}]}}; e["n"]["m"][1]["o"] += 1; print(e)
print(d.keys() == set(), {"a": 1}.keys() & {"a", "b"}, {"a": 1}.items() == {("a", 1)}, list({"a": 1, "b": 2}.keys() - {"a"}))
# ---- dict changed while going through it
d = {"a": 1}
for k in d: d[k + "x"] = 1
# ---- unhashable key
{[1]: 2}
# any message
# ---- sets
s = {1, 2, 3}
s.add(4); s.add(1); s.discard(9); s.remove(2)
print(sorted(s), len(s), 1 in s, sorted(s | {7}), sorted(s & {1, 3, 9}), sorted(s - {1}), sorted(s ^ {1, 100}))
print(s >= {1}, s < {1, 3, 4, 5}, s.issubset({1, 3, 4}), s.issuperset([1]), s.isdisjoint([5]), {1, 2} == {2, 1}, set() == set())
s.update([5, 6], [7]); s -= {5}; s |= {8}; s &= {1, 6, 8}; print(sorted(s), sorted(s.union([9], [10])), sorted(s.intersection([1])), sorted(s.difference([1])), sorted(s.symmetric_difference([1, 2])))
print(len(set([1, 1, 2])), set("a"), frozenset([1, 2]) == {1, 2}, {frozenset([1]): "f"}, sorted(set([3, 1]) | set()))
# ---- removing what isn't there
{1}.remove(2)
# ---- tuples
t = (1, 2, 3, 2)
print(t[0], t[-1], t[1:], len(t), t.count(2), t.index(3), t + (4,), t * 2, 2 in t, (1,), (), tuple([1, 2]), t < (1, 3), hash((1, 2)) == hash((1, 2)))
(a, b), c = (1, 2), 3
print(a, b, c, sorted([(1, "b"), (1, "a")]), {(1, 2): 3}[1, 2])
# ---- tuples can't be changed
t = (1, 2)
t[0] = 5
# ---- text can't be changed
s = "abc"
s[0] = "x"
# ---- ranges
print(list(range(5)), list(range(2, 8, 3)), list(range(5, 0, -2)), len(range(0, 100, 7)), 5 in range(10), range(3) == range(3), range(10)[3], list(range(0)), sum(range(101)), max(range(5)), list(reversed(range(4))))
# ---- enumerate, zip, map, filter
print(list(enumerate("ab")), list(enumerate("ab", 1)), list(zip([1, 2], "ab")), list(zip([1, 2, 3], "ab")), list(zip()), list(zip([1])), dict(enumerate("ab")))
print(list(map(lambda x: x * 2, [1, 2])), list(map(lambda a, b: a + b, [1, 2], [3, 4])), list(filter(lambda x: x > 1, [1, 2, 3])), list(filter(None, [0, 1, "", "a"])), list(map(int, "123")), list(map(str, [1, 2])))
print(any([0, 1]), all([1, 0]), any([]), all([]), list(zip(*[(1, "a"), (2, "b")])), [x for x, in [(1,), (2,)]])
for i, (a, b) in enumerate(zip([1, 2], [3, 4]), start=10): print(i, a, b)
it = iter([1, 2, 3]); print(next(it), next(it), next(it), next(it, "end"))
# ---- strict zip
list(zip([1], [1, 2], strict=True))
# ---- next at the end
next(iter([]))
# ---- nested changes
grid = [[0] * 3 for _ in range(2)]
grid[0][1] = 5; grid[1][2] += 1
print(grid, [list(row) for row in zip(*grid)], [sum(row) for row in grid], sum(sum(row) for row in grid))
shared = [[0]] * 2; shared[0].append(1); print(shared)
a = [1, 2, 3]; b = a[:]; b.append(4); print(a, b); a[1:2] = [9, 9, 9]; print(a); a[:0] = [0]; print(a); del a[::2]; print(a)
import copy
x = {"a": [1]}; y = copy.copy(x); z = copy.deepcopy(x); x["a"].append(2); print(x, y, z)
l = [1]; l.append(l) if False else None; print(l)
# ---- grouping by hand
data = [("fruit", "apple", 3), ("veg", "kale", 1), ("fruit", "pear", 2)]
groups = {}
for kind, name, n in data: groups.setdefault(kind, []).append((name, n))
print(groups)
totals = {}
for kind, _, n in data: totals[kind] = totals.get(kind, 0) + n
print(totals, sorted(totals.items(), key=lambda x: -x[1]))
# ---- big loops
n = 0
for i in range(200000): n += i % 7
print(n)
primes = [p for p in range(2, 2000) if all(p % q for q in range(2, int(p ** 0.5) + 1))]
print(len(primes), primes[-1])
seen = {}
for i in range(20000): seen[i * 7 % 10007] = i
print(len(seen), seen[5], sum(seen))
fib = [0, 1]
while len(fib) < 80: fib.append(fib[-1] + fib[-2])
print(fib[-1])
s = ""
for i in range(5000): s += str(i)
print(len(s))
# ---- iterators run out
z = zip([1, 2], [3, 4]); print(list(z), list(z))
m = map(str, [1]); print(list(m), list(m))
r = reversed([1, 2]); print(list(r), list(r))
f = enumerate("a"); print(next(f), list(f))
# ---- index with a float
[1, 2][1.0]
# ---- pop from empty
[].pop()
# ---- remove what isn't there
[1].remove(2)
# ---- index of what isn't there
[1].index(2)
