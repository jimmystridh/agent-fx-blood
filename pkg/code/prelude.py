def _list_of(items):
    return [x for x in items]

def _sought(items, x):
    for y in items:
        if y is x or y == x:
            return [x]
    return []

def _failure(x):
    try:
        await x
    except BaseException as e:
        return e

def _awaited(x):
    return await x

def _sorted(items, key, reverse):
    items = list(items)
    return _sort_by(items, [key(x) for x in items], reverse)

def _sort(items, key, reverse):
    items[:] = _sorted(items, key, reverse)

def _plain(v, default):
    if v is None or isinstance(v, (str, int, float)):
        return v
    if isinstance(v, dict):
        return {k: _plain(x, default) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x, default) for x in v]
    return _plain(default(v), default)

def _dumps(obj, *, default, **rest):
    return _json.dumps(_plain(obj, default), **rest)

def _extreme(items, key, is_max, default, has_default):
    items = list(items)
    return _least(items, [key(x) for x in items], is_max, default, has_default)

def _map(function, *many):
    if len(many) == 1:
        for x in many[0]:
            yield function(x)
    else:
        for xs in zip(*many):
            yield function(*xs)

def _filter(function, items):
    for x in items:
        if x if function is None else function(x):
            yield x

def _enumerate(iterable, start=0):
    for x in iterable:
        yield start, x
        start += 1

def _zip(*many, strict=False):
    many = [iter(x) for x in many]
    end = []
    while many:
        row = []
        for i, it in enumerate(many):
            x = next(it, end)
            if x is end:
                if strict and (i > 0 or any(next(other, end) is not end for other in many[1:])):
                    raise ValueError("zip() arguments have different lengths")
                return
            row.append(x)
        yield tuple(row)

def _next(items, *default):
    for x in items:
        return x
    if default:
        return default[0]
    value = _returned(items)
    raise StopIteration if value is None else StopIteration(value)

def _send(items, x):
    _prime(items, x)
    return _next(items)

def _throw(items, e):
    e = e() if isinstance(e, type) else e
    if not _interrupt(items, e):
        raise e
    return _next(items)

def _close(items):
    if _interrupt(items, GeneratorExit()):
        try:
            _next(items)
        except (GeneratorExit, StopIteration):
            return
        raise RuntimeError("generator ignored GeneratorExit")

def _any(items):
    for x in items:
        if x:
            return True
    return False

def _all(items):
    for x in items:
        if not x:
            return False
    return True

def _re_subn(pattern, function, string, count):
    out = []
    start = done = 0
    for found in pattern.finditer(string):
        if count and done >= count:
            break
        out.append(string[start:found.start()])
        out.append(function(found))
        start = found.end()
        done += 1
    out.append(string[start:])
    return "".join(out), done

def _re_sub(pattern, function, string, count):
    return _re_subn(pattern, function, string, count)[0]

def _remembered(function):
    known = {}
    def remembered(*args, **kwargs):
        key = (args, tuple(kwargs.items())) if kwargs else args
        if key in known:
            return known[key]
        result = known[key] = function(*args, **kwargs)
        return result
    return remembered

def functools_lru_cache(maxsize=128, typed=False):
    return _remembered(maxsize) if callable(maxsize) else _remembered

def functools_cache(function):
    return _remembered(function)

def functools_wraps(function):
    return lambda wrapper: wrapper

def functools_partial(function, *args, **kwargs):
    return lambda *more, **named: function(*args, *more, **{**kwargs, **named})

def functools_reduce(function, items, *initial):
    items = iter(items)
    if initial:
        out = initial[0]
    else:
        end = []
        out = next(items, end)
        if out is end:
            raise TypeError("reduce() of empty iterable with no initial value")
    for x in items:
        out = function(out, x)
    return out

def itertools_chain(*many):
    for items in many:
        yield from items

def itertools_chain_from_iterable(many):
    for items in many:
        yield from items

def itertools_count(start=0, step=1):
    while True:
        yield start
        start += step

def itertools_cycle(items):
    items = list(items)
    while items:
        yield from items

def itertools_repeat(x, times=None):
    while times is None or times > 0:
        yield x
        if times is not None:
            times -= 1

def itertools_islice(items, *limits):
    start, stop, step = (0, limits[0], 1) if len(limits) == 1 else (*limits, 1)[:3]
    start = start or 0
    step = step or 1
    if stop is not None and stop <= start:
        return
    i = 0
    for x in items:
        if i >= start and (i - start) % step == 0:
            yield x
        i += 1
        if stop is not None and i >= stop:
            return

def itertools_takewhile(function, items):
    for x in items:
        if not function(x):
            return
        yield x

def itertools_dropwhile(function, items):
    drops = True
    for x in items:
        if drops and function(x):
            continue
        drops = False
        yield x

def itertools_filterfalse(function, items):
    for x in items:
        if not (x if function is None else function(x)):
            yield x

def itertools_compress(items, selectors):
    for x, keeps in zip(items, selectors):
        if keeps:
            yield x

def itertools_starmap(function, items):
    for args in items:
        yield function(*args)

def itertools_accumulate(items, func=None, *, initial=None):
    end = []
    total = end if initial is None else initial
    if initial is not None:
        yield total
    for x in items:
        total = x if total is end else (total + x if func is None else func(total, x))
        yield total

def itertools_groupby(iterable, key=None):
    end = []
    current = end
    group = []
    for x in iterable:
        k = x if key is None else key(x)
        if group and k != current:
            yield current, iter(group)
            group = []
        current = k
        group.append(x)
    if group:
        yield current, iter(group)

def itertools_pairwise(items):
    end = []
    before = end
    for x in items:
        if before is not end:
            yield before, x
        before = x

def itertools_batched(items, n, *, strict=False):
    if n < 1:
        raise ValueError("n must be at least one")
    batch = []
    for x in items:
        batch.append(x)
        if len(batch) == n:
            yield tuple(batch)
            batch = []
    if batch:
        if strict:
            raise ValueError("batched(): incomplete batch")
        yield tuple(batch)

def itertools_zip_longest(*many, fillvalue=None):
    many = [list(items) for items in many]
    for i in range(max([len(items) for items in many], default=0)):
        yield tuple([items[i] if i < len(items) else fillvalue for items in many])

def itertools_tee(items, n=2):
    items = list(items)
    return tuple([iter(items) for _ in range(n)])

def itertools_product(*many, repeat=1):
    many = [list(items) for items in many] * repeat
    def rows(i):
        if i == len(many):
            yield ()
        else:
            for x in many[i]:
                for rest in rows(i + 1):
                    yield (x,) + rest
    return rows(0)

def itertools_permutations(items, r=None):
    items = list(items)
    r = len(items) if r is None else r
    def rows(used, n):
        if n == 0:
            yield ()
        else:
            for i in range(len(items)):
                if i not in used:
                    for rest in rows(used + (i,), n - 1):
                        yield (items[i],) + rest
    return rows((), r)

def _picks(items, r, repeats):
    def rows(start, n):
        if n == 0:
            yield ()
        else:
            for i in range(start, len(items)):
                for rest in rows(i if repeats else i + 1, n - 1):
                    yield (items[i],) + rest
    return rows(0, r)

def itertools_combinations(items, r):
    return _picks(list(items), r, False)

def itertools_combinations_with_replacement(items, r):
    return _picks(list(items), r, True)

def operator_itemgetter(*keys):
    if len(keys) == 1:
        return lambda x: x[keys[0]]
    return lambda x: tuple([x[key] for key in keys])

def operator_attrgetter(name):
    return lambda x: getattr(x, name)

def operator_add(a, b): return a + b
def operator_sub(a, b): return a - b
def operator_mul(a, b): return a * b
def operator_truediv(a, b): return a / b
def operator_floordiv(a, b): return a // b
def operator_mod(a, b): return a % b
def operator_pow(a, b): return a ** b
def operator_neg(a): return -a
def operator_and_(a, b): return a & b
def operator_or_(a, b): return a | b
def operator_xor(a, b): return a ^ b
def operator_not_(a): return not a
def operator_eq(a, b): return a == b
def operator_ne(a, b): return a != b
def operator_lt(a, b): return a < b
def operator_le(a, b): return a <= b
def operator_gt(a, b): return a > b
def operator_ge(a, b): return a >= b
def operator_contains(a, b): return b in a
def operator_getitem(a, b): return a[b]

def heapq_heappush(heap, item):
    heap.append(item)
    _sift_down(heap, 0, len(heap) - 1)

def heapq_heappop(heap):
    last = heap.pop()
    if not heap:
        return last
    first = heap[0]
    heap[0] = last
    _sift_up(heap, 0)
    return first

def heapq_heappushpop(heap, item):
    if heap and heap[0] < item:
        item, heap[0] = heap[0], item
        _sift_up(heap, 0)
    return item

def heapq_heapreplace(heap, item):
    first = heap[0]
    heap[0] = item
    _sift_up(heap, 0)
    return first

def heapq_heapify(heap):
    for i in reversed(range(len(heap) // 2)):
        _sift_up(heap, i)

def _sift_down(heap, start, i):
    item = heap[i]
    while i > start:
        above = (i - 1) >> 1
        if not item < heap[above]:
            break
        heap[i] = heap[above]
        i = above
    heap[i] = item

def _sift_up(heap, i):
    end = len(heap)
    start = i
    item = heap[i]
    child = 2 * i + 1
    while child < end:
        right = child + 1
        if right < end and not heap[child] < heap[right]:
            child = right
        heap[i] = heap[child]
        i = child
        child = 2 * i + 1
    heap[i] = item
    _sift_down(heap, start, i)

def heapq_nlargest(n, iterable, key=None):
    return sorted(iterable, key=key, reverse=True)[:max(n, 0)]

def heapq_nsmallest(n, iterable, key=None):
    return sorted(iterable, key=key)[:max(n, 0)]

def heapq_merge(*many, key=None, reverse=False):
    return iter(sorted([x for items in many for x in items], key=key, reverse=reverse))

def bisect_bisect_left(a, x, lo=0, hi=None, *, key=None):
    hi = len(a) if hi is None else hi
    while lo < hi:
        middle = (lo + hi) // 2
        if (a[middle] if key is None else key(a[middle])) < x:
            lo = middle + 1
        else:
            hi = middle
    return lo

def bisect_bisect_right(a, x, lo=0, hi=None, *, key=None):
    hi = len(a) if hi is None else hi
    while lo < hi:
        middle = (lo + hi) // 2
        if x < (a[middle] if key is None else key(a[middle])):
            hi = middle
        else:
            lo = middle + 1
    return lo

def bisect_bisect(a, x, lo=0, hi=None, *, key=None):
    return bisect_bisect_right(a, x, lo, hi, key=key)

def bisect_insort_left(a, x, lo=0, hi=None, *, key=None):
    a.insert(bisect_bisect_left(a, x if key is None else key(x), lo, hi, key=key), x)

def bisect_insort_right(a, x, lo=0, hi=None, *, key=None):
    a.insert(bisect_bisect_right(a, x if key is None else key(x), lo, hi, key=key), x)

def bisect_insort(a, x, lo=0, hi=None, *, key=None):
    bisect_insort_right(a, x, lo, hi, key=key)

def textwrap_dedent(text):
    lines = text.split("\n")
    margin = None
    for line in lines:
        if line.strip():
            own = line[:len(line) - len(line.lstrip())]
            if margin is None:
                margin = own
            while not own.startswith(margin):
                margin = margin[:-1]
    n = len(margin or "")
    return "\n".join([line[n:] if line.strip() else "" for line in lines])

def textwrap_indent(text, prefix, predicate=None):
    return "".join([prefix + line if (predicate(line) if predicate else line.strip()) else line for line in text.splitlines(True)])

def _wrap_pieces(text):
    column = 0
    out = []
    for part in _re.split(r"(\t)", text):
        if part == "\t":
            part = " " * (8 - column % 8)
        column += len(part)
        out.append(part)
    text = _re.sub(r"\s", " ", "".join(out))
    two_letters = r"(?=[^\W\d]-?[^\W\d])"
    end = r"(?<=[^\W\d]{2}-)" + two_letters + r"|(?<=[^\W\d]-[^\W\d]-)" + two_letters + r"|(?= |\Z)|(?<=[\w!\"'&.,?])(?=--+\w)"
    return [piece for piece in _re.split(r"( +|(?<=[\w!\"'&.,?])--+(?=\w)|[^ ]+?(?:" + end + r"))", text) if piece]

def textwrap_wrap(text, width=70, *, initial_indent="", subsequent_indent="", break_long_words=True, break_on_hyphens=True):
    if width <= 0:
        raise ValueError(f"invalid width {width!r} (must be > 0)")
    pieces = _wrap_pieces(text) if break_on_hyphens else [piece for piece in _re.split(r"( +)", _re.sub(r"\s", " ", text)) if piece]
    pieces.reverse()
    lines = []
    while pieces:
        indent = subsequent_indent if lines else initial_indent
        room = width - len(indent)
        line = []
        size = 0
        if lines and pieces[-1].isspace():
            pieces.pop()
        while pieces and size + len(pieces[-1]) <= room:
            size += len(pieces[-1])
            line.append(pieces.pop())
        if pieces and len(pieces[-1]) > room:
            word = pieces[-1]
            end = room - size if room > 0 else 1
            if break_long_words:
                if break_on_hyphens and len(word) > end:
                    hyphen = word.rfind("-", 0, end)
                    if hyphen > 0 and word[:hyphen].strip("-"):
                        end = hyphen + 1
                line.append(word[:end])
                pieces[-1] = word[end:]
            elif not line:
                line.append(pieces.pop())
        if line and line[-1].isspace():
            line.pop()
        if line:
            lines.append(indent + "".join(line))
    return lines

def textwrap_fill(text, width=70, **options):
    return "\n".join(textwrap_wrap(text, width, **options))

def textwrap_shorten(text, width, *, placeholder=" [...]"):
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    out = ""
    for word in text.split():
        longer = out + " " + word if out else word
        if len(longer) + len(placeholder) > width:
            break
        out = longer
    return out + placeholder if out else placeholder.strip()

def string_capwords(s, sep=None):
    return (sep or " ").join([word.capitalize() for word in s.split(sep)])

def calendar_isleap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)

def calendar_monthrange(year, month):
    first = _datetime.date(year, month, 1)
    after = _datetime.date(year + month // 12, month % 12 + 1, 1)
    return first.weekday(), (after - first).days

def calendar_weekday(year, month, day):
    return _datetime.date(year, month, day).weekday()

def time_strftime(format):
    return _datetime.datetime.now().strftime(format)

def pprint_pprint(x):
    print(repr(x))

def pprint_pformat(x):
    return repr(x)

def random_random():
    return _random_next()

def random_seed(a=None):
    pass

def random_uniform(a, b):
    return a + (b - a) * _random_next()

def random_randrange(start, stop=None, step=1):
    if stop is None:
        start, stop = 0, start
    n = len(range(start, stop, step))
    if n == 0:
        raise ValueError("empty range in randrange()")
    return start + step * int(_random_next() * n)

def random_randint(a, b):
    return random_randrange(a, b + 1)

def random_choice(items):
    if not items:
        raise IndexError("Cannot choose from an empty sequence")
    return items[random_randrange(len(items))]

def random_choices(population, weights=None, *, k=1):
    if weights is None:
        return [random_choice(population) for _ in range(k)]
    out = []
    for _ in range(k):
        left = _random_next() * sum(weights)
        for x, weight in zip(population, weights):
            left -= weight
            if left < 0:
                break
        out.append(x)
    return out

def random_shuffle(items):
    for i in reversed(range(1, len(items))):
        j = random_randrange(i + 1)
        items[i], items[j] = items[j], items[i]

def random_sample(population, k):
    items = list(population)
    if k < 0 or k > len(items):
        raise ValueError("Sample larger than population or is negative")
    random_shuffle(items)
    return items[:k]

def random_gauss(mu=0.0, sigma=1.0):
    return mu + sigma * _math.sqrt(-2 * _math.log(1 - _random_next())) * _math.cos(2 * _math.pi * _random_next())

def random_normalvariate(mu=0.0, sigma=1.0):
    return random_gauss(mu, sigma)

def asyncio_run(main):
    return await main

def asyncio_to_thread(function, *args, **kwargs):
    return function(*args, **kwargs)

def asyncio_as_completed(many, timeout=None):
    many = [_begin(x) for x in many]
    return iter(many)

async def asyncio_wait(many, timeout=None, return_when=None):
    many = [_begin(x) for x in many]
    await _gather(*many, return_exceptions=True)
    return set(many), set()

def statistics_harmonic_mean(data):
    data = list(data)
    if not data:
        raise _StatisticsError("harmonic_mean requires at least one data point")
    if min(data) < 0:
        raise _StatisticsError("harmonic mean does not support negative values")
    if 0 in data:
        return 0
    return len(data) / sum([1 / x for x in data])

def statistics_geometric_mean(data):
    data = list(data)
    return _math.exp(_math.fsum([_math.log(x) for x in data]) / len(data))

def statistics_quantiles(data, *, n=4, method="exclusive"):
    data = sorted(data)
    if len(data) < 2:
        raise ValueError("must have at least two data points")
    out = []
    size = len(data) - 1 if method == "inclusive" else len(data) + 1
    for i in range(1, n):
        if method == "inclusive":
            j, rest = divmod(i * size, n)
        else:
            j = min(max(i * size // n, 1), len(data) - 1)
            rest = i * size - j * n
            j -= 1
        out.append((data[j] * (n - rest) + data[min(j + 1, len(data) - 1)] * rest) / n)
    return out

import datetime as _datetime
import json as _json
import math as _math
import re as _re
from statistics import StatisticsError as _StatisticsError
from random import _next as _random_next
from asyncio import gather as _gather
