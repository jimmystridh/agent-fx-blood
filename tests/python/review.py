# ---- 1
def g():
    try:
        yield 1
        yield 2
    finally:
        print("cleanup")
x = g(); print(next(x)); x.close(); print("end")
# ---- 2
def avg():
    total = 0; n = 0; a = None
    while True:
        x = yield a
        total += x; n += 1; a = total / n
c = avg(); next(c)
print(c.send(10), c.send(20), c.send(60))
# ---- 3
fs=[[lambda: i for i in range(n)][0] for n in (1,5)]
print([f() for f in fs])
# ---- 4
def mk():
    out=[]
    for n in (1,5):
        out.append([lambda: i for i in range(n)][0])
    return out
print([f() for f in mk()])
# ---- 5
def f():
    for a in range(2):
        for i in range(3):
            try:
                return 1
            finally:
                break
        print(a)
    return 2
print(f())
# ---- 6
def f():
    for i in range(3):
        try:
            return i
        finally:
            continue
    return 9
print(f())
# ---- 7
def f():
    for i in range(3):
        try:
            1/0
        finally:
            print(i)
            continue
    return 9
print(f())
# ---- 8
try:
    1/0
except ZeroDivisionError as e:
    pass
try: print(e)
except NameError as x: print("gone")
# ---- 9
import asyncio
async def w(n):
    await asyncio.sleep(n/100); print(n)
async def main(): await asyncio.gather(w(3), w(1), w(2))
asyncio.run(main())
# ---- 10
import asyncio
async def w(n):
    print("start", n); await asyncio.sleep(0); print("end", n)
async def main(): await asyncio.gather(w(3), w(1), w(2))
asyncio.run(main())
# ---- 11
print(f"{0xabcdef12:_x}", f"{0xabcdef1234:_x}", f"{255:_b}", f"{1234567:_}", f"{0xface:#010x}")
# ---- 12
import textwrap
print(textwrap.wrap("hello well-known world", 11))
print(textwrap.wrap("ab abcdefghijk", 5))
print(textwrap.fill("The quick-brown fox. Jumped over  the lazy dog", 12))
# ---- 13
import textwrap
print(textwrap.shorten("Hello  world, this is", 12))
# ---- 14
print("%d" % 3.99, "%i" % -3.99)
# ---- 15
x=float("nan"); print(x in [x], [x]==[x], x is x, {x:1}.get(x))
# ---- 16
print(2**53+1 == 2.0**53, 10**18+1 == 1e18, 2**53+1 > 2.0**53, {2**53+1: 1}.get(2.0**53))
# ---- 17
print(9007199254740993/2, 9223372036854775807/3, 1234567890123456789/1000, 10**18/7)
# ---- 18
print(1e16, 1e15, 123456789012345680.0, 1.5e-5, 0.0001, 1e22, 1e100, -0.0, 5e-324, 1.7976931348623157e308)
# ---- 19
from contextlib import nullcontext
with nullcontext(5) as x: print(x)
# ---- 20
print(isinstance(True, int), isinstance(1, bool), type(1) is int, type(1) == int, type([]).__name__, type(None).__name__, type(lambda: 1).__name__)
# ---- 21
a, *b = "hello"; print(a, b); *a, b = (1, 2, 3); print(a, b)
# ---- 22
x = [1,2,3]; x[1:2] = [7,8,9]; print(x); x[::2] = "abc"; print(x); del x[::2]; print(x)
# ---- 23
print("a,b,,c".split(","), "a b  c".split(" "), " a  b ".split(), "a,b,c".rsplit(",",1), "abc".partition("b"), "a.b.c".rpartition("."))
# ---- 24
print("abc".center(6,"*"), "abc".center(7,"*"), "ab".center(5,"*"), "ab".center(6,"*"), "abc".center(8, "-"))
# ---- 25
def f(a, b=[]):
    b.append(a); return b
print(f(1), f(2), f(3, []))
# ---- 26
def f(*args, k=1, **kw): return args, k, kw
print(f(1,2,k=3,z=4), f(*[1,2], **{"k": 9, "q": 1}))
# ---- 27
x = 1
def f():
    print(x)
    x = 2
f()
# ---- 28
def outer():
    x = 1
    def inner():
        nonlocal x
        x += 1
        return x
    return inner, lambda: x
i, g = outer(); i(); i(); print(g())
# ---- 29
def f():
    try:
        return "try"
    finally:
        print("fin")
print(f())
# ---- 30
def f():
    try:
        raise ValueError("a")
    except ValueError as e:
        raise KeyError("b") from e
    finally:
        print("fin")
try: f()
except KeyError as e: print(repr(e), repr(e.__cause__))
# ---- 31
for i in range(5):
    try:
        if i == 1: continue
        if i == 3: break
        print(i)
    finally: print("f", i)
else: print("else")
# ---- 32
def g():
    r = yield from h()
    print("r", r)
def h():
    yield 1
    return 5
print(list(g()))
# ---- 33
def g():
    yield 1
    raise ValueError("x")
it = g(); print(next(it))
try: next(it)
except ValueError as e: print("err", e)
print(next(it, "done"))
# ---- 34
def g():
    yield 1
    return 7
it=g(); next(it)
try: next(it)
except StopIteration as e: print(e.value)
# ---- 35
it = iter([1,2,3]); print(list(zip(it, it))); it=iter([1,2,3]); print(next(it), list(it), list(it))
# ---- 36
a=[1,2,3]
for x in a:
    if x < 3: a.append(x+10)
    if len(a) > 8: break
print(a)
# ---- 37
print([1,2]<[1,2,3], (1,"a")<(1,"b"), "a"<"B", [1,[2,3]]==[1,[2,3]], (1,2)==[1,2], {1:2}=={1:2.0}, 1==1.0==True)
# ---- 38
import re
print(re.fullmatch(r"abc # comment", "abc", re.X))
# ---- 39
import re
print(re.findall(r"|a", "a"), re.findall(r"\b|\w+", "hello you"), re.sub("x*", "-", "abxd"), re.split(r"\b", "a b"), re.split("(,)", "a,b,c"))
# ---- 40
import re
m=re.match(r"(?P<a>\d+)-(?P<b>\w+)?", "12-"); print(m.groupdict(), m.groups(), m.span("b"), m.lastindex, m[0], m["a"], m.start(1), m.end())
# ---- 41
import re
print(re.sub(r"(\w)(\w)", r"\2\1", "abcd"), re.sub("a", lambda m: m.group().upper(), "banana", count=2), re.subn("a","b","aaa"))
# ---- 42
import re
print(re.findall(r"^\w+$", "ab\ncd\n", re.M), re.search(r"b$", "ab\n"), re.findall(r"a.c", "a\nc abc", re.S), re.split(r"\s*,\s*", "a , b,c"), re.findall(r"(a)|(b)", "ab"))
# ---- 43
print(list(zip(*[iter(range(6))]*2)), list(zip(*[iter("abcdef")]*3)))
# ---- 44
it=iter([1,2,3,4]); print(list(zip(it, [10,20])), list(it))
# ---- 45
it=iter(range(5)); 
for i, x in enumerate(it):
    if i == 1: break
print(list(it))
# ---- 46
it=iter(range(6)); print(any(x > 1 for x in it), list(it)); it=iter(range(6)); print(any(it), list(it)); it=iter(range(6)); print(2 in it, list(it))
# ---- 47
it=iter("a b c".split()); d=dict(zip(it, it)); print(d)
# ---- 48
lines=iter(["h","1","2"]); print(next(lines)); print([int(x) for x in lines])
# ---- 49
print("%s and %s" % (echo(1), echo("b")))
# ---- 50
print("%s" % (echo(1),))
# ---- 51
print(set(reversed([echo(1), echo(1)])))
# ---- 52
print(sorted(zip([echo(3), echo(1)], "ab")))
# ---- 53
print(dict(zip([echo("a"), echo("b")], [1,2]))["a"])
# ---- 54
print({k: v for k, v in zip([echo("a"), echo("b")], [1,2])}["a"])
# ---- 55
print(set(zip([echo(1), echo(1)], [2, 2])))
# ---- 56
print(max(enumerate([echo(1), echo(5)]), key=lambda p: p[1]))
# ---- 57
try:
    r = [broken()]
    print("in")
except ToolError as e: print("caught", e)
print("out")
# ---- 58
def f():
    return broken()
try: f()
except ToolError as e: print("caught")
# ---- 59
def f():
    try: return broken()
    except ToolError: return "caught"
print(f())
# ---- 60
def f():
    try: return echo(1)
    finally: print("fin")
print(f())
# ---- 61
def g():
    for i in range(3): yield echo(i)
print(list(g()), sum(g()), [x + 1 for x in g()])
# ---- 62
xs = [echo(i) for i in range(3)]
print(xs[1] is None, xs[1] == 1, type(xs[1]).__name__, isinstance(xs[0], int), xs.index(2), 2 in xs)
# ---- 63
xs = [echo(i) for i in range(3)]
d = {x: 1 for x in xs}
print(d, 1 in d)
# ---- 64
xs = [echo(i) for i in (1,1,2)]
seen = set()
for x in xs: seen.add(x)
print(seen, len(seen))
# ---- 65
xs = [echo(i) for i in (1,1,2)]
seen = {}
for x in xs: seen[x] = seen.get(x, 0) + 1
print(seen)
# ---- 66
xs = [echo(i) for i in (1,1,2)]
t = tuple(xs)
print({t: 1}, t in {(1,1,2): 5}, hash(t) == hash((1,1,2)))
# ---- 67
xs = [(echo(i), 0) for i in (1,1,2)]
seen = set()
for x in xs: seen.add(x)
print(len(seen))
# ---- 68
from collections import Counter, defaultdict
g = defaultdict(list)
for i in range(4): g[echo(i % 2)].append(i)
print(dict(g), Counter(echo(i%2) for i in range(4)))
# ---- 69
import copy
xs=[[echo(1)], [echo(1)]]
ys=copy.copy(xs); print(ys == [[1],[1]], xs[0] == xs[1])
# ---- 70
import statistics, math
print(statistics.mean([echo(1), echo(2)]), math.fsum([echo(1), echo(2)]), max([echo(1), echo(2)]), sorted([echo(3), echo(2)]))
# ---- 71
a = echo([3,1,2]); a.sort(); print(a); b = echo({"x": [1]}); b["x"].append(2); print(b)
# ---- 72
x = echo(5)
def f(v): return v if v else 0
print(f(echo(0)), f(echo(3)), [f(echo(i)) for i in range(3)])
# ---- 73
def f(n, x=None):
    if x is None: x = echo(n)
    return {"n": n, "x": x}
print([f(i) for i in range(3)])
# ---- 74
import json
print(json.dumps({"a": [echo(1), {"b": echo("x")}]}), json.dumps(echo({"a": 1})))
# ---- 75
print(", ".join(f"{k}={v}" for k, v in {"a": echo(1), "b": echo(2)}.items()))
# ---- 76
rows=[{"n": echo(i), "m": i} for i in range(3)]
print(sorted(rows, key=lambda r: -r["n"])[0], [r for r in rows if r["n"] > 0], sum(r["n"] for r in rows))
# ---- 77
import asyncio
async def one(i):
    try:
        r = await echo(i)
        if i == 2: raise ValueError("two")
        return r
    finally: print("done", i)
async def main():
    rs = await asyncio.gather(*[one(i) for i in range(4)], return_exceptions=True)
    print(rs)
await main()
# ---- 78
import asyncio
async def main():
    t = asyncio.create_task(broken())
    try: await t
    except ToolError as e: print("E", e)
    a, b = await asyncio.gather(echo(1), echo(2)); print(a, b)
    async with asyncio.TaskGroup() as tg:
        x = tg.create_task(echo(5)); y = tg.create_task(echo(6))
    print(x.result(), y.result())
asyncio.run(main())
# ---- 79
import asyncio
async def worker(q, out):
    while q:
        i = q.pop(0); out.append(await echo(i))
async def main():
    q = list(range(6)); out = []
    await asyncio.gather(*[worker(q, out) for _ in range(2)]); print(sorted(out))
await main()
# ---- 80
import asyncio
sem = asyncio.Semaphore(2)
async def f(i):
    async with sem:
        return await echo(i)
print(await asyncio.gather(*(f(i) for i in range(5))))
# ---- 81
from functools import partial, reduce, lru_cache
print(partial(add, 1)(2), list(map(partial(add, b=1), [1,2,3])), reduce(add, [1,2,3]))
# ---- 82
if echo(0): print("yes")
else: print("no")
while echo(0): pass
print(not echo(0), echo(0) or 5, echo(1) and 6, 7 if echo(1) else 8)
# ---- 83
x = [echo(1), 2]; y = x + [3]; y[0] += 1; print(x, y)
# ---- 84
x = [echo(1)]; x[0] = echo(2); print(x)
# ---- 85
s = {echo(1), echo(1), 2}; print(s, frozenset([echo(1), 1]))
# ---- 86
print([1,2,3][echo(1)], [1,2,3][echo(1):], "abc"[echo(0)], {1: 2}[echo(1)])
# ---- 87
a = [echo(2), echo(1)]; a.sort(); print(a); a = [echo(2), echo(1)]; a.reverse(); print(a, min(a), a.count(2)); a.remove(2); print(a)
# ---- 88
import heapq
h=[]
for i in (3,1,2): heapq.heappush(h, (echo(i), i))
print([heapq.heappop(h) for _ in range(3)])
# ---- 89
import heapq
h=[]
for i in (3,1,2): heapq.heappush(h, echo(i))
print([heapq.heappop(h) for _ in range(3)])
# ---- 90
xs=[(echo(3),'a'),(echo(1),'b')]
print(xs[0] > xs[1], min(xs), sorted(xs), xs[0] == (3,'a'))
# ---- 91
def g():
    try:
        x = yield 1
        print("got", x)
        yield 2
    finally: print("fin")
def f():
    a = g(); next(a)
    s = a.send
    return s
s = f(); print(s(5))
# ---- 92
def g(n):
    d = [0]*50
    for i in range(n): d[i%50] += i; yield d[i%50]
gens=[g(i) for i in range(1,30)]
tot=0
while gens:
    gens=[x for x in gens if (v:=next(x, None)) is not None]
    tot+=len(gens)
print(tot)
# ---- 93
import asyncio, json
from collections import defaultdict, Counter, deque
async def w(i, d):
    r = await echo({"i": i, "l": list(range(i))})
    d[r["i"] % 3].append(sum(r["l"]))
    return [r["i"], json.dumps(r)]
async def main():
    d = defaultdict(list)
    rs = await asyncio.gather(*(w(i, d) for i in range(12)))
    print(sorted(d.items()), rs[3], len(rs))
await main()
# ---- 94
rows=[{"k": f"k{i%7}", "v": i} for i in range(200)]
out={}
for r in rows: out.setdefault(r["k"], []).append(r["v"])
print({k: sum(v) for k, v in sorted(out.items(), key=lambda kv: -sum(kv[1]))})
# ---- 95
import re, itertools, functools
print(re.sub(r"(\w)(\d)", lambda m: m[2]+m[1], "a1b2c3"), [list(g) for k, g in itertools.groupby([1,1,2,3,3])], functools.reduce(lambda a,b: a+[b*2], range(5), []))
print(sorted(["b","A","c"], key=str.lower, reverse=True), list(map(lambda *a: a, [1,2],[3,4])), {**{"a":1}, "b":[2]})
print(list(itertools.chain.from_iterable([[1],[2,3]])), list(itertools.combinations("abc",2)), list(itertools.product([1,2],"ab")), list(itertools.accumulate([1,2,3])))
# ---- 96
def deco(f):
    seen=[]
    def w(*a, **k):
        seen.append((a, tuple(k.items()))); return f(*a, **k), len(seen)
    return w
@deco
def add2(a, b=2, *c, **d): return [a, b, c, d]
for i in range(3): print(add2(i, *[i+1, i+2], z=str(i)*3))
# ---- 97
class_ = None
from datetime import date, timedelta
from decimal import Decimal
print([str(date(2024,1,31)+timedelta(days=i)) for i in range(3)], sum((Decimal("0.1") for _ in range(10)), Decimal(0)), max([Decimal("1.5"), Decimal("2")]))
# ---- 98
try:
    try: raise ValueError({"a": [1,2]})
    finally: x=[str(i) for i in range(5)]
except ValueError as e: print(e.args, x)
# ---- 99
import copy
a={"x":[1,[2,3]],"y":(4,[5])}; b=copy.deepcopy(a); a["x"][1].append(9); print(a, b, a==b)
# ---- 100
s="".join(chr(97+i%26) for i in range(100)); print(s[::-3], s.split("z"), "-".join(sorted(set(s)))[:9], s.replace("abc","X"))
# ---- 101
counts = {}
for u in ["a","b","a"]:
    key = (echo(u), "x")
    counts[key] = counts.get(key, 0) + 1
print(counts)
# ---- 102
counts = {}
for u in ["a","b","a"]:
    city = echo(u)
    counts[(city, "x")] = counts.get((city, "x"), 0) + 1
print(counts)
# ---- 103
from collections import defaultdict
g = defaultdict(list)
for u in ["a","b","a"]: g[(echo(u), 1)].append(u)
print(dict(g))
# ---- 104
from collections import Counter
print(Counter((echo(u), 1) for u in ["a","b","a"]))
# ---- 105
seen=set()
for u in ["a","b","a"]:
    seen.add((echo(u), 1))
print(len(seen), sorted(seen))
# ---- 106
rows=[(echo(u), i) for i, u in enumerate("aba")]
print({k: v for k, v in rows}, dict(rows), rows.index(("a", 2)), ("b", 1) in rows)
# ---- 107
list = [3,1,2]
print(sorted(list, key=lambda x: -x), max(list, key=lambda x: -x))
# ---- 108
sum = 0
for x in [1,2,3]: sum += x
print(sum)
import statistics
print(statistics.mean([1,2,3]), statistics.stdev([1,2,3]))
# ---- 109
max = max([1,2,3])
print(max, sorted([3,1], key=lambda v: v))
# ---- 110
def list_of(x): return 1
def _list_of(x): return "mine"
print(sum(i for i in [1,2,3]), list(i for i in [1]))
# ---- 111
_list_of = 5
print(sum(i for i in [1,2,3]))
# ---- 112
import json as statistics
print(statistics.dumps([1]))
# ---- 113
def f(d):
    d = dict(d); d["b"] = 2; return d
x={"a":1}; print(f(x), x, x | {"c":3}, list(x.items())[0], x.pop("z", None), sorted({"b":1,"a":2}))
# ---- 114
data=[("a",3),("b",1),("c",3),("d",1)]
print(sorted(data, key=lambda t: t[1]), sorted(data, key=lambda t: t[1], reverse=True), sorted(data, key=lambda t: (-t[1], t[0])), max(data, key=lambda t: t[1]), min(data, key=lambda t: t[1]))
# ---- 115
fs=[]
for i in range(3): fs.append(lambda i=i: i)
gs=[lambda: i for i in range(3)]
print([f() for f in fs], [g() for g in gs])
# ---- 116
def f():
    fs=[]
    for i in range(3):
        def g(): return i
        fs.append(g)
    i = 10
    return [h() for h in fs]
print(f())
# ---- 117
def make():
    out=[]
    for n in range(3):
        def g(k):
            def h(): return n*k
            return h
        out.append(g(n))
    return [h() for h in out]
print(make())
# ---- 118
def f(k):
    x = k
    def g(): return x
    return g
a, b = f(1), f(2); print(a(), b())
# ---- 119
def rec(n):
    def inner(): return n
    if n == 0: return [inner]
    return [inner] + rec(n-1)
print([h() for h in rec(3)])
# ---- 120
out=[]
for i in range(3):
    def g(i=i): return i
    out.append(g)
print([g() for g in out], [(x,y) for x in range(3) for y in range(x) if (x+y)%2], {x%2: x for x in range(5)}, {x%3 for x in range(9)})
# ---- 121
def g():
    while True:
        try: yield 1
        except ValueError: print("caught"); yield 2
it=g(); next(it); print(it.throw(ValueError))
# ---- 122
class_=1
def f():
    for i in range(3):
        try:
            try: raise ValueError(i)
            finally: print("inner", i)
        except ValueError as e:
            if i == 1: return e.args
            continue
        else: print("no")
        finally: print("outer", i)
print(f())
# ---- 123
def f():
    while True:
        try: 1/0
        except ZeroDivisionError:
            try: break
            finally: print("x")
    return "done"
print(f())
# ---- 124
print("{:>10}|{:<5}|{:^7}|{:,}|{:.2%}|{:e}".format("a", 1, "mid", 1234567.891, 0.1234, 12345.678), "{0[a]} {1.real} {0}".format({"a": 1}, 5), "{:{w}.{p}f}".format(3.14159, w=8, p=2))
# ---- 125
x=3.14159; w=10; print(f"{x:{w}.2f}|{x!r:>{w}}|{'a':-^{w}}|{x=:.2f}|{w = }|{{}}|{'%d' % 3}")
# ---- 126
print(str(1.0), str(100000000000000000000.0), 1/3, 2/3*100, 0.1+0.2, 1e-7, 123456789.123456789, float("inf"), -float("inf"), 3.0//2, -7//2, -7%3, 7%-3, -7.5%2, divmod(-7,2), 2**-1, 2**0.5)
# ---- 127
print("a\tb".expandtabs(4), "x".join(["a"]), "abcabc".rfind("bc"), "abc".zfill(5), "-5".zfill(4), "+a".zfill(4), "abc".index("c"), "a,b;c".replace(",", ";").split(";"), "Abc".istitle(), "ABC1".isupper(), "".isalpha(), " ".isspace(), "a\r\nb\x0bc\x1cd\u2028e".splitlines(), "a\n".splitlines(True))
# ---- 128
a=[3,1,2]; b=a; b.sort(); print(a, a is b, a.index(2), a.pop(0), a, a.insert(-1, 9), a, a.insert(100, 7), a, a.extend("xy"), a)
# ---- 129
a=[1,2,3,4,5]; a[1:4]=[]; print(a); a+= (7,); print(a); a*=2; print(a, a[::-2]); a[::2]=[0]*len(a[::2]); print(a)
# ---- 130
d={}; d[1]="a"; d[1.0]="b"; d[True]="c"; print(d, len(d)); d2=dict(a=1, **{"b":2}); print(d2, dict([("x",1)]), dict.fromkeys("ab", 0), {**d2, "a": 9}); del d2["a"]; d2["a"]=1; print(list(d2), list(reversed(d2)))
# ---- 131
import datetime as dt
a=dt.datetime(2024,3,31,1,30); print(a+dt.timedelta(hours=1), a.isoweekday(), a.strftime("%d %B %Y, %H:%M"), (dt.date(2024,12,25)-dt.date(2024,2,29)).days, dt.timedelta(days=1.5), -dt.timedelta(hours=1), dt.datetime.strptime("2024-01-05T10:20:30+0200","%Y-%m-%dT%H:%M:%S%z"), dt.datetime.fromisoformat("2024-01-05T10:20:30Z"), dt.datetime.fromisoformat("2024-01-05T10:20:30.123456+02:00").astimezone(dt.timezone.utc))
# ---- 132
import json
print(json.dumps({"å":1,"b":[1.0,None,True,"\n\u2028\"<"],1:2,None:3,2.5:4,True:5}), json.dumps({"b":1,"a":[]}, indent=2, sort_keys=True), json.dumps("å", ensure_ascii=False), json.dumps([1,2], separators=(",",":")), json.dumps(float("nan")), json.dumps((1,2)), json.dumps({}, indent=2), json.dumps([[]], indent=1), json.dumps(1e16), json.dumps("😀"))
# ---- 133
import itertools as it
print(list(it.groupby("aabb"))[0][0], [(k,len(list(g))) for k,g in it.groupby(sorted("banana"))], list(it.islice("abcdef",1,None,2)), list(it.dropwhile(str.isdigit,"12a3")), list(it.compress("abc",[1,0,1])), list(it.starmap(pow,[(2,3)])), list(it.zip_longest("ab","c",fillvalue="-")), list(it.repeat(1,2)), list(it.combinations_with_replacement("ab",2)), list(it.filterfalse(None,[0,1])))
# ---- 134
import itertools as it
c=it.cycle("ab"); print([next(c) for _ in range(5)]); a,b=it.tee([1,2,3]); print(next(a), list(b), list(a)); n=it.count(5,2); print(next(n),next(n)); print(list(zip(it.count(), "ab")))
# ---- 135
import bisect, heapq
a=[1,3,3,5]; print(bisect.bisect(a,3), bisect.bisect_left(a,3)); bisect.insort(a,4); print(a, heapq.nlargest(2,a), heapq.nsmallest(2,a,key=lambda x:-x)); h=[5,1,4]; heapq.heapify(h); print(h, heapq.heappop(h), heapq.heappushpop(h,0), heapq.heapreplace(h, 9), h)
# ---- 136
print([1,2,3]==[1,2,3.0], (1,)<(1,0), [1]!=[1], not [], [] or "x", 0 and 1, None is None, 1 < 2 < 3, 1 < 3 > 2, "a" in "abc", "" in "abc", 3 not in [1], 5 if 0 else 6, ~5, 5 ^ 3, 5 & 3 | 8, 1 << 10, -5 >> 1, not 1 == 2)
# ---- 137
x=5
def f():
    global x; x+=1
    return [x for x in range(3)], x
print(f(), x); del x
try: print(x)
except NameError as e: print(e)
# ---- 138
if (n:=10)>5: print(n)
print([y:=1, y**2], [z for w in range(3) if (z:=w*2)], z)
# ---- 139
import textwrap
print(textwrap.dedent("  a\n    b\n  c"), textwrap.indent("a\n\nb","> "), textwrap.shorten("hello big world",10), textwrap.wrap("aaa bbb ccc", width=7))
# ---- 140
import collections
c=collections.Counter("abracadabra"); print(c, c.most_common(2), c["zz"], sum(c.values()), c-collections.Counter("aab"), c+c, c & collections.Counter("abz"), c | collections.Counter("zz")); c.subtract("aaa"); print(c); c.update({"a":5}); print(c, c.total(), collections.Counter(a=1)==collections.Counter(a=1,b=0))
# ---- 141
print(sum([0.1]*10), sum([1,2.5]), sum([1e16,1.0,-1e16]), sum([[1],[2]],[]), min("b","a"), min([],default=3), max([1,2.0,2]), max(1,True), pow(2,10,1000), hex(-255), bin(5), oct(8), chr(8364), ord("€"), round(-0.5), round(0.5), round(1234.567,-2), round(1.15,1), round(1.25,1), round(-1.5))
# ---- 142
import math
print(math.gcd(12,18), math.lcm(4,6), math.comb(5,2), math.perm(5,2), math.factorial(20), math.isqrt(17), math.dist([0,0],[3,4]), math.inf, math.isnan(math.nan), math.log(8,2), math.log(100,10), math.log(1000,10), math.log10(1000), math.isclose(0.1+0.2,0.3), math.hypot(3,4), math.ceil(-0.5), math.floor(-0.5), math.trunc(-1.7), math.gcd(), math.gcd(0,5), math.fsum([.1]*10))
# ---- 143
it=iter([1,2,3,4,5,6])
print([next(it) for _ in range(2)], sum(it), list(it))
# ---- 144
it=iter([1,2,3,4,5,6]); a=next(x for x in it if x>2); print(a, list(it))
# ---- 145
it=iter([1,2,3,4,5,6]); print(list(map(lambda a,b: (a,b), it, it)))
# ---- 146
import itertools
it=iter(range(10)); print(list(itertools.islice(it,3)), list(itertools.islice(it,3)), list(itertools.takewhile(lambda x: x<8,it)), list(it))
# ---- 147
import itertools
def chunks(seq,n):
    it=iter(seq)
    while batch := list(itertools.islice(it,n)): yield batch
print(list(chunks(range(7),3)))
# ---- 148
def g():
    for i in range(6): print("make",i); yield i
z=zip(g(), [1,2]); print(list(z))
# ---- 149
def g():
    for i in range(4): print("make",i); yield i
for x in map(lambda v: v*2, g()):
    print("use",x)
    if x==2: break
# ---- 150
def g():
    for i in range(4): print("make",i); yield i
print(any(x==1 for x in g()), all(x<1 for x in g()), 1 in g())
# ---- 151
def g():
    n=0
    while True: yield n; n+=1
for a,b in zip("ab", g()): print(a,b)
print([x for x,_ in zip(g(), range(3))], next(filter(lambda v: v>3, g())), 5 in g())
for i,x in enumerate(g()):
    if i>1: break
print(i)
# ---- 152
def g():
    n=0
    while True: yield n; n+=1
print(any(x>3 for x in g())); m=map(str,g()); print(next(m),next(m))
# ---- 153
f=filter(None,[0,1,2]); print(next(f), list(f), list(f)); m=map(str,[1,2]); print(list(m), list(m)); z=zip([1],[2]); print(list(z), list(z)); e=enumerate("ab"); print(next(e), list(e)); r=reversed([1,2]); print(next(r), list(r))
# ---- 154
lines="a\nb\n\nc".split("\n"); it=iter(lines)
for l in it:
    if not l: break
print(next(it))
# ---- 155
x=[1,2,3]; it=iter(x); next(it); x.append(4); print(list(it)); d={"a":1}
try:
    for k in d: d["b"]=2
except RuntimeError as e: print(e)
# ---- 156
def look(x):
    try:
        return broken()
    except ToolError:
        return "n/a"
print([look(i) for i in range(2)])
# ---- 157
def look(x):
    try:
        return {"x": x, "v": broken()}
    except ToolError:
        return "n/a"
print(look(1))
# ---- 158
def look(x):
    try:
        v = broken()
    except ToolError:
        return "n/a"
    return v
print(look(1))
# ---- 159
res = {}
for k in ["a", "b"]:
    try:
        res[k] = broken()
    except ToolError as e:
        res[k] = None
print(res)
# ---- 160
res = []
for k in ["a", "b"]:
    try:
        res.append({"k": k, "v": broken()})
    except ToolError as e:
        res.append(None)
print(res)
# ---- 161
res = []
for k in ["a", "b"]:
    try:
        res.append((k, echo(k)))
        broken()
    except ToolError as e:
        res.append(None)
print(res)
# ---- 162
def total(ids):
    s = 0
    for i in ids: s += echo(i)
    return s
print(total([1,2,3]), "sum: " + str(echo(4)), "x" + echo("y"), len(echo([1,2])), echo([1,2])[0], echo({"a": {"b": 1}})["a"]["b"])
# ---- 163
a = echo({"items": [{"id": 1}, {"id": 2}]})
for it in a["items"]: it["d"] = echo(it["id"] * 10)
print(a, [it["d"] + 1 for it in a["items"]])
# ---- 164
print("%d items, %s" % (echo(3), echo("x")), "%s" % echo(1), "{} {}".format(echo(1), echo(2)))
# ---- 165
pairs = list(zip([1,2], [echo(1), echo(2)]))
print(pairs, [a == b for a, b in pairs], pairs == [(1,1),(2,2)])
best = max(pairs, key=lambda p: p[1]); print(best)
best = max(pairs); print(best)
# ---- 166
pairs = [(echo(i), i) for i in (3,1,2)]
pairs.sort(); print(pairs)
# ---- 167
pairs = [(echo(i), i) for i in (3,1,2)]
print(max(pairs), min(pairs), sorted(pairs, reverse=True), dict(pairs)[3])
# ---- 168
m = {echo(i): i for i in range(3)}; print(m, m[1]); s = {echo(1), 1}; print(s)
# ---- 169
x = echo(3); y = x; x = x + 1; print(x, y, isinstance(y, int), type(echo("a")) == str, y is None)
# ---- 170
r = echo(None)
if r is None: print("none")
print(echo(None) is None, echo(None) == None, r or "def")
# ---- 171
r = [echo(None), echo(1)]
print([x for x in r if x is not None], [x is None for x in r], r.count(None))
# ---- 172
rs = {i: echo(None if i else 5) for i in range(2)}
print({k: v for k, v in rs.items() if v is not None}, rs.get(1) is None, [k for k, v in rs.items() if v])
# ---- 173
import json
r = [echo('{"a":1}')]; print(json.loads(r[0])["a"], json.dumps({"r": r}), " ".join(r), ", ".join(str(x) for x in r))
# ---- 174
from collections import Counter
print(Counter([echo("a"), echo("a")]), Counter(echo(["a","a"])), set([echo(1), echo(1)]), list({echo(1): 2}))
# ---- 175
from collections import Counter, defaultdict
c = Counter(); c[echo("a")] += 1; c[echo("a")] += 2; print(c); c.update([echo("a")]); print(c)
d = defaultdict(int)
for i in range(4): d[echo("k")] += echo(i)
print(dict(d))
# ---- 176
s = set()
for i in (1,1,2):
    r = echo(i)
    if r in s: print("dup", r)
    s.add(r)
print(s)
# ---- 177
import re
print(re.findall("a", echo("banana")), echo("x y").split(), echo("a").upper(), echo("abc")[1:], "b" in echo("abc"), [*echo([1,2])], (*echo("ab"),))
# ---- 178
def f(a, b=2): return a + b
print(f(echo(1)), f(echo(1), b=echo(5)), f(*echo([1, 2])), f(**echo({"a": 1, "b": 3})))
# ---- 179
(a, b), c = echo([1, 2]), echo(3); print(a, b, c); x, *y = echo([1,2,3]); print(x, y)
# ---- 180
import datetime, decimal, math, statistics
print(datetime.date.fromisoformat(echo("2024-01-05")), decimal.Decimal(echo("1.5")) + 1, math.sqrt(echo(4)), statistics.median([echo(1), echo(3)]), datetime.date(echo(2024), 1, echo(5)), datetime.timedelta(days=echo(2)), decimal.Decimal(str(echo(1.25))))
# ---- 181
r = [echo({"n": i}) for i in range(3)]
r.sort(key=lambda d: -d["n"]); print(r); print(sorted(r, key=lambda d: d["n"])[0], sum(d["n"] for d in r), [d["n"] for d in r if d["n"]])
# ---- 182
import copy
r=[echo([1])]; c=copy.deepcopy(r); c[0].append(2); print(r, c); q=r.copy(); q[0].append(3); print(r)
# ---- 183
x = echo([1]); y = echo([1]); print(x == y, x is y, [x] == [y], (x, 1) == (y, 1), x != y)
# ---- 184
z = [[echo(i) for i in range(2)] for _ in range(2)]
print([sum(r) for r in z], list(map(list, zip(*z))), [list(c) for c in zip(*z)] == [[0,0],[1,1]])
# ---- 185
while (x := echo(0)): pass
print("ok", x); assert echo(1); print(echo(0) if echo(0) else "zero", any([echo(0), echo(1)]), all([echo(1), echo(0)]), any(echo(i) for i in range(2)), not [echo(0)][0])
# ---- 186
for i in range(echo(3)): print(i, end=" ")
print([1,2,3][:echo(2)], "a" * echo(3), list(enumerate("ab", echo(5))), round(echo(2.567), echo(1)), str(echo(1.5)), int(echo("5")), f"{echo(2.5):.2f} {echo('a'):>4} {echo(1)!r}")
# ---- 187
d = {"a": 1}; d.update(b=echo(2)); d.update(echo({"c": 3})); print(d, {**echo({"x": 1})}, d | echo({"y": 1}), d.get(echo("a")), d.pop(echo("b")), d.setdefault(echo("q"), echo(9)), d)
# ---- 188
def g():
    for i in range(3):
        r = echo(i)
        if r == 1: continue
        yield r
print(list(g()), {r for r in g()})
# ---- 189
from functools import lru_cache
@lru_cache
def get(i): print("call", i); return echo(i)
print(get(1) + get(1), get(2))
# ---- 190
print(issubclass(bool,int), isinstance(1.0,(int,float)), callable(len), type(1)==type(True))
# ---- 191
import asyncio
async def slow():
    await asyncio.sleep(5); return 1
async def main():
    try: print(await asyncio.wait_for(slow(), timeout=0.01))
    except asyncio.TimeoutError: print("timeout")
asyncio.run(main())
# ---- 192
import asyncio
async def f(): print("ran"); return 1
async def main():
    t=asyncio.create_task(f()); t.cancel()
    try: await t
    except asyncio.CancelledError: print("cancelled")
asyncio.run(main())
# ---- 193
import asyncio
async def f(): print("x")
async def main():
    asyncio.create_task(f()); print("main"); await asyncio.sleep(0); print("end")
asyncio.run(main())
# ---- 194
g = (x for x in range(3))
print(next(g), g.send(None), list(g))
def totals():
    total = 0
    while True:
        try: x = yield total
        except ValueError as e: x = 100; print("caught", e)
        total += x
a = totals(); next(a); print(a.send(5), a.send(6), a.throw(ValueError("no")), a.close(), next(a, "over"))
def outer():
    r = yield from inner()
    print("r", r)
def inner():
    x = yield 1
    print("x", x)
    return x
b = outer(); print(next(b))
try: b.send(7)
except StopIteration as e: print("stop", e.value)
# ---- 195
import re
print(re.findall("|a", "a"), re.fullmatch("abc # c", "abc", re.X), re.sub("x*", "-", "abxd"), re.split("(,)", "a,b"), re.findall(r"(?<=\$)(\d+)(?:\.\d+)?", "$5.20 $17"), re.search(r"(?P<a>\w)(?P=a)", "hello").span())
print(re.findall(r'"((?:[^"\\]|\\.)*)"', r'"a\"b" "c"'), re.sub(r"(\w+) (\w+)", r"\2 \1", "hello world foo bar"), re.match(r"^(\d{4})-(\d{2})$", "2024-05\n").groups())
print(re.findall(r"(a*?){1,2}", "_b a"), re.findall("(?ai)é|É|k", "éÉK"), re.findall(r"(?>a+)b|(?i:B)", "aab B"), re.findall(r"(a)?(?(1)b|c)", "ab c ac"))
p = re.compile(r"\w+"); print(p.match("ab cd", 1).span(), p.findall("ab cd", 1, 4), p.search("ab cd", 2).group())
for bad in ["(", ")", "[a", "a**", "*a", "(?P<1>a)", r"\2(a)", "(?<=a+)b", "a{3,1}", "(?q)", r"\y", "[b-a]"]:
    try: re.compile(bad); print("fine")
    except re.error: print("error", end=" ")
# ---- 196
import textwrap
print(textwrap.wrap("Hello there -- you goof-ball, use the -b option!", 10), textwrap.fill("a verylongwordindeed b", 8), textwrap.wrap("  two  spaces\tand a tab", 9), textwrap.wrap("one-two-three four--five", 6))
# ---- 197
from decimal import Decimal
print(f"{Decimal('13.03'):.17}", f"{Decimal('1234.5'):e}", f"{Decimal('0.256'):.1%}", f"{Decimal('1234567.891'):,.2f}", f"{Decimal('9.995'):.3g}", f"{Decimal('0.00001'):g}", f"{Decimal(0):.2e}")
print(f"{0xabcdef12:_x}", f"{1:010,}", f"{255:#_b}", isinstance(True, int), issubclass(bool, int), 2**53+1 == 2.0**53)
# ---- 198
res = []
for k in ["a", "b"]:
    try: res.append({"k": k, "v": broken()})
    except ToolError: res.append(None)
print(res)
# ---- 199
import asyncio
async def one(i):
    r = await echo(i)
    if i == 2: raise ValueError("two")
    return r
async def main():
    print(await asyncio.gather(*[one(i) for i in range(4)], return_exceptions=True))
    try: await asyncio.gather(*[one(i) for i in range(4)])
    except ValueError as e: print("failed", e)
await main()
# ---- 200
max = max([1, 2])
del max
print(max("ab"))
try: 1 / 0
except ZeroDivisionError as sum: print(sum)
print(sum([1, 2]))
