# ---- without await
print(echo(x=5), add(a=1, b=2), add(1, 2), echo("a"), echo([1, {"b": None}]), echo(x={"k": [1.5, True]})["k"][0])
total = 0
for i in range(5): total = add(a=total, b=i)
print(total)
print([add(a=i, b=i) for i in range(4)], sum(add(a=i, b=1) for i in range(3)), {i: echo(x=i) for i in range(2)})
if echo(x=True): print("yes")
print(f"{add(a=1, b=1)} is {echo(x='two')}", len(echo(x=[1, 2])), echo(x=3) + 1, echo(x="a") * 2, sorted(echo(x=[2, 1])))
# ---- errors of tools
try: broken()
except ToolError as e: print("failed:", e)
try: broken()
except Exception as e: print(type(e).__name__, str(e))
try: broken()
except RuntimeError as e: print("runtime")
finally: print("done")
# ---- uncaught error of a tool
print("before")
broken()
print("after")
# ---- in functions
def fetch(n):
    r = echo(x={"n": n, "items": list(range(n))})
    return r["items"]
def total(n): return sum(fetch(n))
print(total(4), [total(n) for n in range(4)], max(range(4), key=lambda n: total(n)), sorted([3, 1, 2], key=lambda n: -echo(x=n)))
def gen():
    for i in range(3): yield echo(x=i)
print(list(gen()), next(gen()), sum(gen()))
print(list(map(lambda x: add(a=x, b=1), [1, 2])), list(filter(lambda x: echo(x=x > 1), [1, 2, 3])))
from functools import reduce
print(reduce(lambda a, b: add(a=a, b=b), [1, 2, 3, 4]), any(echo(x=x) for x in [0, 1]), {k: v for k, v in [(echo(x="a"), echo(x=1))]})
# ---- by name
print(call_tool("add", {"a": 1, "b": 2}), call_tool("echo", x=5))
# ---- await
import asyncio
print(await echo(x=5), (await add(a=1, b=2)) + 1)
r = await asyncio.gather(echo(x=1), add(a=2, b=3), echo(x="c"))
print(r)
print(await asyncio.gather(*[echo(x=i) for i in range(5)]))
r = await asyncio.gather(echo(x=1), broken(), return_exceptions=True)
print(r[0], type(r[1]).__name__, r[1])
async def double(x):
    y = await echo(x=x)
    return y * 2
print(await double(4), await asyncio.gather(double(1), double(2)), [await double(i) for i in range(3)])
a, b = await asyncio.gather(double(1), echo(x=9))
print(a, b)
t = asyncio.create_task(double(5))
print(await t, t.done(), t.result())
try: await broken()
except ToolError as e: print("failed", e)
results = {}
async def store(k): results[k] = await echo(x=k * 10)
await asyncio.gather(*(store(k) for k in range(3)))
print(results, await asyncio.wait_for(echo(x=1), timeout=5))
# ---- gather fails with the first
import asyncio
await asyncio.gather(echo(x=1), broken())
# ---- async main
import asyncio
async def main():
    a = await echo(x=1)
    sem = asyncio.Semaphore(2)
    async def limited(i):
        async with sem: return await add(a=i, b=a)
    print(await asyncio.gather(*[limited(i) for i in range(4)]))
    async with asyncio.TaskGroup() as tg:
        ts = [tg.create_task(limited(i)) for i in range(3)]
    print([t.result() for t in ts])
    for c in asyncio.as_completed([limited(1)]): print(await c)
    done = []
    async def worker(q):
        while q: done.append(await echo(x=q.pop()))
    q = [1, 2, 3]
    await asyncio.gather(worker(q), worker(q))
    print(sorted(done))
    return "x"
print(await main())
# ---- coroutine errors
import asyncio
async def fails(): raise ValueError("in a coroutine")
try: await fails()
except ValueError as e: print(e)
r = await asyncio.gather(fails(), echo(x=1), return_exceptions=True)
print(repr(r[0]), r[1])
await fails()
