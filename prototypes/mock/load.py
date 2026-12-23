import asyncio, sys, time
async def one(prompt, res):
    r, w = await asyncio.open_connection("127.0.0.1", 18777)
    b = prompt.encode()
    w.write(b"POST /runs HTTP/1.1\r\nHost: localhost\r\nContent-Length: %d\r\n\r\n%s" % (len(b), b)); await w.drain()
    t0 = time.monotonic(); lats = []; n = 0; first = None; err = ""
    while True:
        line = await asyncio.wait_for(r.readline(), 25)
        if not line: break
        if line.startswith(b"data: "):
            now = time.clock_gettime_ns(getattr(time, "CLOCK_UPTIME_RAW", time.CLOCK_MONOTONIC)); p = line[6:].split()
            if p[0].isdigit(): n += 1; lats.append((now - int(p[1])) / 1e6); first = first or time.monotonic() - t0
            else: err = line[6:].decode().strip()
    w.close(); res.append((n, first, time.monotonic() - t0, lats, err))
async def main(n):
    res = []; t = time.monotonic()
    out = await asyncio.gather(*[one("hi", res) for _ in range(n)], return_exceptions=True)
    bad = [repr(e) for e in out if e]
    l = sorted(x for r in res for x in r[3]); full = sum(r[0] == 20 for r in res)
    q = lambda p: l[int(len(l) * p)] if l else -1
    print(f"runs={n} complete={full} failed={len(bad)} wall={time.monotonic()-t:.2f}s slowest_first_event={max((r[1] or 9) for r in res)*1000:.0f}ms relay_ms p50={q(.5):.1f} p99={q(.99):.1f} max={l[-1]:.1f} {bad[:1]}")
async def crash():
    res = []; await asyncio.gather(one("crash", res), one("hi", res))
    print("crash test:", sorted((r[0], r[4]) for r in res))
if sys.argv[1] == "crash": asyncio.run(crash())
else: asyncio.run(main(int(sys.argv[1])))
