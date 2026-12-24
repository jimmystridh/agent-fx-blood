# ---- simple
def count(n):
    i = 0
    while i < n:
        yield i
        i += 1
    return "done"
print(list(count(4)), sum(count(5)), [x * 2 for x in count(3)], max(count(3)), tuple(count(2)), sorted(count(3), reverse=True), 2 in count(5), set(count(2)))
g = count(2); print(next(g), next(g), next(g, "end"), list(g))
for a, b in zip(count(3), "abc"): print(a, b, end=" ")
print(dict(zip("ab", count(5))), list(enumerate(count(2), 5)), list(map(lambda x: x + 1, count(3))), list(filter(lambda x: x % 2, count(5))), "".join(str(x) for x in count(3)))
a, b, c = count(3); print(a, b, c); print(*count(3)); print([*count(2), *count(1)])
# ---- delegating
def inner():
    x = yield 1
    yield 2
    return "result"
def outer():
    r = yield from inner()
    print("got", r)
    yield from [10, 20]
    yield 3
print(list(outer()))
# ---- infinite
def naturals():
    n = 0
    while True:
        yield n
        n += 1
from itertools import islice, takewhile
print(list(islice(naturals(), 5)), list(takewhile(lambda x: x < 4, naturals())), next(x for x in naturals() if x > 10), any(x > 3 for x in naturals()))
def first(g, n):
    out = []
    for x in g:
        if len(out) == n: break
        out.append(x)
    return out
g = naturals(); print(first(g, 3), next(g))
# ---- exceptions inside
def bad():
    yield 1
    raise ValueError("in generator")
try:
    for x in bad(): print(x)
except ValueError as e: print("caught", e)
def careful():
    try:
        yield 1
        yield 2
    finally: print("closed")
print(list(careful()))
# ---- uncaught inside
def bad():
    yield 1
    {}["key"]
list(bad())
# ---- recursive
def walk(tree):
    if isinstance(tree, list):
        for t in tree: yield from walk(t)
    else: yield tree
print(list(walk([1, [2, [3, 4]], [[5]]])))
def perms(s):
    if len(s) <= 1: yield s
    else:
        for i, c in enumerate(s):
            for p in perms(s[:i] + s[i+1:]): yield c + p
print(list(perms("abc")))
# ---- generator expressions are lazy
def loud(x): print("loud", x); return x
g = (loud(x) for x in range(3))
print("made"); print(next(g)); print(list(g))
print(any(loud(x) for x in [0, 1, 2]), all(loud(x) for x in [1, 0, 2]))
# ---- pipelines
lines = (l.strip() for l in "a 1\nb 2\n\nc 3".splitlines())
pairs = (l.split() for l in lines if l)
print({k: int(v) for k, v in pairs})
# ---- itertools
from itertools import *
print(list(chain([1], (2, 3), "a")), list(chain.from_iterable([[1], [2, 3]])), list(islice(count(5, 2), 3)), list(islice(cycle("ab"), 5)), list(repeat(1, 3)))
print(list(accumulate([1, 2, 3, 4])), list(accumulate([1, 2, 3], lambda a, b: a * b)), list(accumulate([1, 2], initial=10)), list(product("ab", [1, 2])), list(product([0, 1], repeat=2)))
print(list(permutations([1, 2, 3], 2)), list(combinations("abcd", 2)), list(combinations_with_replacement("ab", 2)), len(list(permutations(range(5)))), list(combinations([1], 2)))
print([(k, list(g)) for k, g in groupby("aabbbca")], [(k, len(list(g))) for k, g in groupby([1, 1, 2], key=lambda x: x)], list(zip_longest([1, 2, 3], "ab", fillvalue="-")), list(pairwise([1, 2, 3])), list(batched("abcde", 2)))
print(list(dropwhile(lambda x: x < 3, [1, 2, 3, 1])), list(compress("abc", [1, 0, 1])), list(starmap(pow, [(2, 3), (3, 2)])), list(filterfalse(lambda x: x % 2, range(5))), list(islice("abcdef", 1, 5, 2)), list(islice("abc", 0)), list(islice("abc", None)))
a, b = tee([1, 2]); print(list(a), list(b))
# ---- functools
from functools import reduce, partial, lru_cache, cache, wraps
print(reduce(lambda a, b: a + b, [1, 2, 3]), reduce(lambda a, b: a * b, [], 7), partial(pow, 2)(5), partial(int, base=2)("101"), partial(lambda a, b, c: (a, b, c), 1, c=3)(2))
@lru_cache(maxsize=None)
def fib(n): return n if n < 2 else fib(n - 1) + fib(n - 2)
print(fib(80))
@cache
def slow(x): print("computing", x); return x * 2
print(slow(2), slow(2), slow(3))
def twice(f):
    @wraps(f)
    def wrapper(*args, **kwargs): return f(f(*args, **kwargs))
    return wrapper
@twice
def add_one(x): return x + 1
print(add_one(1))
def repeat_times(n):
    def deco(f):
        def inner(*a): return [f(*a) for _ in range(n)]
        return inner
    return deco
@repeat_times(3)
def hello(name): return "hi " + name
print(hello("x"))
# ---- reduce of nothing
from functools import reduce
reduce(lambda a, b: a, [])
