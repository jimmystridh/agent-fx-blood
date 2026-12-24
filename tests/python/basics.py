# ---- arithmetic
print(7 // 2, -7 // 2, 7 // -2, -7 // -2, 7 % 3, -7 % 3, 7 % -3, -7 % -3)
print(7 / 2, 6 / 3, 1 / 3, 2 ** 10, 2 ** -1, 2 ** 0.5, (-2) ** 3, 0 ** 0)
print(7.5 // 2, -7.5 // 2, 7.5 % 2, -7.5 % 2, 7.5 % -2, 1e300 * 1e10, -0.0, 0.1 + 0.2)
print(5 & 3, 5 | 3, 5 ^ 3, ~5, 1 << 10, 1024 >> 3, -5 >> 1, -5 & 0xff)
print(True + True, True * 3, True & False, True | False, True ^ True, not 5, -True)
print(1 == 1.0, 1 < 2 < 3, 1 < 3 < 2, 3 > 2 >= 2, 1 != 2, "a" < "b", [1, 2] < [1, 3], (1,) < (1, 0))
print(divmod(17, 5), divmod(-17, 5), divmod(17.5, 5), pow(3, 4, 5), pow(2, 100, 1000000007), abs(-3.5), abs(-3))
print(round(2.5), round(3.5), round(-2.5), round(2.675, 2), round(1234.5678, -2), round(1250, -2), round(1350, -2), round(5, 2), round(2.0, 1))
print(int("42"), int(" -17 "), int("ff", 16), int("0x1f", 16), int("0b101", 0), int(3.99), int(-3.99), int("1_000"), int(True))
print(float("1.5"), float("  -2e3 "), float("inf"), float("-inf"), float("nan"), float("1_0.5"), float(".5"), float("5."))
print(1_000_000, 0xff, 0o17, 0b1010, 1e3, 1.5e-7, 123456789012345678)
# ---- floats are shown as in Python
for x in [1.0, 100.0, 1e15, 1e16, 1e17, 123456789.123, 1e-4, 1e-5, 0.1, 1/3, 2/3, 1e100, 1.5e300, 5e-324, 1.7976931348623157e308, 12345678901234567.0, 0.00001234, 1e22, 1e23]:
    print(x, -x, repr(x), str(x))
# ---- division by zero
1 / 0
# ---- division by zero with floats
1.0 / 0
# ---- modulo by zero
1 % 0
# ---- text and number
"a" + 1
# ---- number and text
1 + "a"
# ---- list and tuple
[1] + (2,)
# ---- comparing what can't be
1 < "a"
# ---- unknown name
print(nothing_here)
# ---- unknown before it is set
def f():
    print(x)
    x = 1
f()
# ---- bad int
int("12.5")
# ---- bad float
float("abc")
# ---- index out of range
[1, 2, 3][5]
# ---- text index out of range
"abc"[5]
# ---- missing key
{"a": 1}["b"]
# ---- missing number key
{"a": 1}[3]
# ---- no attribute
"abc".foo
# ---- no method
[1].foo()
# ---- not callable
x = 5
x()
# ---- not iterable
for x in 5: pass
# ---- not subscriptable
(5)[0]
# ---- none has nothing
None.foo
# ---- unpack too many
a, b = [1, 2, 3]
# ---- unpack too few
a, b, c = [1, 2]
# ---- variables and loops
total = 0
for i in range(10):
    if i == 3: continue
    if i == 8: break
    total += i
else:
    print("never")
print(total, i)
while total > 0:
    total -= 7
else:
    print("done", total)
for x in []: pass
else: print("empty")
x = y = [1]
x.append(2)
print(y, x is y, x == [1, 2])
a, (b, c), *d = 1, (2, 3), 4, 5
print(a, b, c, d)
*a, b = "abc"
print(a, b)
a, b = b, a
print(a, b)
i = 5
i += 1; i -= 2; i *= 3; i //= 2; i **= 2; i %= 7; i /= 2
print(i)
if (n := 10) > 5: print(n)
print([y := 1, y ** 2], y)
# ---- conditions
def kind(x):
    if x is None: return "none"
    elif isinstance(x, bool): return "bool"
    elif isinstance(x, (int, float)): return "number"
    else: return "other"
print([kind(x) for x in [None, True, 1, 1.5, "a", []]])
print("yes" if 0 else "no", 0 or "x", "" or [] or 0, 1 and 2, None and 1, not [] and 5)
print(bool([]), bool([0]), bool(""), bool("0"), bool(0.0), bool({}), bool(range(0)), bool(None))
print(1 in [1, 2], 3 not in [1, 2], "a" in {"a": 1}, "bc" in "abcd", 2 in range(0, 10, 2), 3 in range(0, 10, 2), None in [None])
# ---- functions
def f(a, b=2, *args, c, d=4, **kwargs):
    return a, b, args, c, d, kwargs
print(f(1, c=3))
print(f(1, 2, 3, 4, c=5, e=6))
print(f(*[1, 2, 3], **{"c": 1, "z": 2}))
def g(x, /, y, *, z): return x + y + z
print(g(1, y=2, z=3))
def outer():
    n = 0
    def inc():
        nonlocal n
        n += 1
        return n
    return inc
i = outer()
print(i(), i(), i())
print((lambda x, y=2: x * y)(5), (lambda *a: a)(1, 2), (lambda: None)())
def fact(n): return 1 if n < 2 else n * fact(n - 1)
print(fact(20))
fs = [lambda: i for i in range(3)]
print([f() for f in fs])
fs = [lambda i=i: i for i in range(3)]
print([f() for f in fs])
counter = 0
def bump():
    global counter
    counter += 1
bump(); bump()
print(counter)
def default(a, items=[]):
    items.append(a)
    return items
print(default(1), default(2))
def no_return(): pass
print(no_return())
print(f.__name__ if hasattr(f, "__name__") else "", fact.__name__)
# ---- missing argument
def f(a, b): pass
f(1)
# ---- two missing arguments
def f(a, b, c): pass
f(1)
# ---- too many arguments
def f(a): pass
f(1, 2, 3)
# ---- unknown keyword
def f(a): pass
f(1, b=2)
# ---- twice the same argument
def f(a): pass
f(1, a=2)
# ---- missing keyword only
def f(*, a): pass
f()
# ---- too deep
def f(n): return f(n + 1)
f(0)
# ---- comprehensions
print([x * y for x in range(3) for y in range(3) if x != y])
print({x: x ** 2 for x in range(5)}, {x % 3 for x in range(10)})
print(sum(x for x in range(100)), list(x for x in "abc"), max(len(w) for w in ["a", "abc"]))
print([[i * j for j in range(3)] for i in range(3)])
x = 5
print([x for x in range(3)], x)
print([(a, b) for a, b in {"x": 1, "y": 2}.items()])
print([y for x in [[1, 2], [3]] for y in x], {k: v for k, v in zip("abc", [1, 2, 3])})
print([z for z in range(20) if z % 2 if z % 3], any(x > 2 for x in [1, 2, 3]), all(x > 0 for x in []))
def f(k): return [k + i for i in range(3)], {k: [k * j for j in range(i)] for i in range(3)}
print(f(10))
# ---- exceptions
def risky(n):
    try:
        if n == 0: raise ValueError("zero")
        if n == 1: return "returned"
        if n == 2: {}["missing"]
        if n == 3: 1 / 0
        if n == 4: raise KeyError
        return "ok"
    except ValueError as e:
        return f"value {e} {type(e).__name__} {e.args}"
    except (KeyError, IndexError) as e:
        return f"key {e} {e!r}"
    except Exception as e:
        return f"other {e!r}"
    finally:
        print("finally", n)
for n in range(6): print(risky(n))
try:
    try: raise ValueError("inner")
    finally: print("cleanup")
except ValueError as e: print("caught", e)
try:
    try: 1 / 0
    except ZeroDivisionError as e: raise RuntimeError("wrapped") from e
except RuntimeError as e: print(e, repr(e.__cause__))
try:
    pass
except Exception: print("no")
else: print("else")
def f():
    for i in range(3):
        try:
            if i == 1: continue
            if i == 2: break
            print("body", i)
        finally: print("fin", i)
    return "end"
print(f())
def g():
    try: return "try"
    finally: print("before return")
print(g())
try: raise Exception
except Exception as e: print(repr(e), str(e) == "", e.args)
try: raise ValueError("a", 1)
except ValueError as e: print(e, repr(e), e.args)
try: [].pop()
except IndexError as e: print(e)
try: assert 1 == 2, "not equal"
except AssertionError as e: print(e)
try: assert False
except AssertionError as e: print(repr(e))
try:
    try: raise ValueError("again")
    except ValueError: raise
except ValueError as e: print("re", e)
print(isinstance(KeyError("x"), LookupError), issubclass(KeyError, Exception), issubclass(ValueError, KeyError))
# ---- uncaught in a function
def a(): b()
def b(): raise ValueError("deep down")
a()
# ---- uncaught with two arguments
raise ValueError("a", 2)
# ---- raise what isn't an exception
raise 5
# ---- exit ends it
print("a")
exit()
print("b")
# ---- printing
print()
print("a", "b", sep="-", end="!\n")
print(1, None, True, 2.0, [1, "a", None], {"k": (1,)}, {1}, set(), (), [], {}, sep="|")
print("multi\nline", 'quo"te', "it's", ["it's", 'quo"te', 'bo"th\''], ["\n\t\\"])
print("åäö", ["åäö", "日本", "\x00\x1f", "\u200b"], len("åäö日本"))
print(range(5), range(1, 10, 2), slice(1, 2), type(5), type("a"), ValueError, len, [int, str])
print(frozenset([1]), {1: {2: {3: 4}}}, dict(a=1).items(), dict(a=1).keys(), dict(a=1).values())
print("a" "b" 'c', r"\n", "\x41\u00e5", "a\
b")
# ---- star expressions
a = [1, 2]
print([*a, 3, *a], (*a, 9), {*a, 5}, {**{"a": 1}, "b": 2, **{"a": 3}}, *a)
first, *_ = [1, 2, 3]
print(first)
for a, *b in [(1, 2, 3), (4, 5)]: print(a, b)
# ---- delete
d = {"a": 1, "b": 2}
del d["a"]
print(d)
l = [1, 2, 3, 4, 5]
del l[0], l[-1]
print(l)
del l[0:2]
print(l)
x = 1
del x
try: x
except NameError as e: print(e)
# ---- chained calls and slices
s = "hello world"
print(s[0], s[-1], s[1:4], s[:3], s[-3:], s[::2], s[::-1], s[5:2], s[100:], s[-100:3])
l = list(range(10))
print(l[2:5], l[::-2], l[8:2:-2], l[-3:-1], l[:], l[10:], l[::3])
l[2:5] = ["a"]
print(l)
l[::2] = [0] * len(l[::2])
print(l)
l[1:1] = [7, 8]
print(l, (1, 2, 3)[1:], range(10)[2:5], range(10)[::-1], range(0, 20, 3)[2])
# ---- huge numbers are refused
# any message
x = 10 ** 18
print(x)
# ---- with
from contextlib import suppress
with suppress(ValueError, KeyError):
    raise KeyError("gone")
print("after")
with suppress(ValueError):
    print("inside")
# ---- main
def main():
    print("in main")
if __name__ == "__main__":
    main()
# ---- docstrings and annotations
"""A module docstring."""
from __future__ import annotations
from typing import Any, Dict, List, Optional
x: int = 5
y: "str"
def f(a: int, b: Optional[List[str]] = None) -> Dict[str, Any]:
    """Does something."""
    return {"a": a, "b": b}
print(f(x))
# ---- lines and comments
x = (1 +
     2 +  # comment
     3)
y = [
    1,
    2,
]
if x == 6 and \
   y:
    print("ok"); print("same line")
# ---- isinstance with types
from collections.abc import Mapping, Iterable
print(isinstance({}, Mapping), isinstance([], Iterable), isinstance(5, int | str), isinstance(None, type(None)), type(1) is int, type("a") == str, type([]).__name__)
