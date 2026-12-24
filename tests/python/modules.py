# ---- math
import math
print(math.pi, math.e, math.tau, math.inf, math.sqrt(16), math.sqrt(2), math.floor(2.7), math.floor(-2.7), math.ceil(2.1), math.ceil(-2.1), math.trunc(-2.7), math.fabs(-3))
print(math.pow(2, 3), math.exp(1), math.log(10), math.log(8, 2), math.log2(8), math.log10(1000), math.log1p(1), math.expm1(1), math.hypot(3, 4), math.cbrt(27))
print([round(x, 14) for x in [math.sin(1), math.cos(1), math.tan(1), math.asin(1), math.acos(0), math.atan(1), math.atan2(1, 2), math.sinh(1), math.cosh(1), math.tanh(1), math.degrees(math.pi), math.radians(180)]])
print(math.gcd(12, 18), math.gcd(0, 5), math.gcd(12, 18, 27), math.lcm(4, 6), math.factorial(10), math.factorial(20), math.comb(10, 3), math.comb(50, 25), math.perm(5, 2), math.perm(5), math.isqrt(17), math.prod([1, 2, 3, 4]), math.prod([0.5, 4]))
print(math.isnan(float("nan")), math.isinf(math.inf), math.isfinite(1.0), math.isclose(0.1 + 0.2, 0.3), math.isclose(1, 1.1), math.copysign(3, -1), math.fsum([0.1] * 10), sum([0.1] * 10), math.fmod(-7, 3), math.modf(3.25), math.dist([0, 0], [3, 4]))
# ---- square root of a negative
import math
math.sqrt(-1)
# ---- log of zero
import math
math.log(0)
# ---- json
import json
d = {"name": "Åsa", "n": 1, "x": 1.5, "l": [1, None, True, {"a": []}], "e": {}, "s": "q\"\\\n\t/"}
print(json.dumps(d)); print(json.dumps(d, ensure_ascii=False)); print(json.dumps(d, indent=2, ensure_ascii=False)); print(json.dumps(d, sort_keys=True, separators=(",", ":")))
print(json.dumps([]), json.dumps({}), json.dumps("å👍"), json.dumps(None), json.dumps((1, 2)), json.dumps({1: "a", None: "b", True: "c", 1.5: "d"}), json.dumps([1.0, 1e20, 1e-7, float("inf")]), json.dumps([[], {}], indent=1), json.dumps([1, [2]], indent="--"))
print(json.loads('{"a": [1, 2.5, null, true, "x\\u00e5\\n"], "b": {"c": {}}}'), json.loads("5"), json.loads('"a"'), json.loads(" [1e3, -0, 1E-2] "), json.loads(json.dumps(d)) == d)
from datetime import date
print(json.dumps({"d": date(2025, 1, 2)}, default=str))
# ---- json refuses dates
import json, datetime
json.dumps(datetime.date(2025, 1, 1))
# ---- bad json
import json
try: json.loads("{'a': 1}")
except json.JSONDecodeError as e: print("bad", isinstance(e, ValueError))
json.loads("[1, 2")
# any message
# ---- re
import re
s = "Call 08-123 45 67 or 070-765 43 21. Mail: a.b@example.com, c@d.se"
print(re.findall(r"\d+", s), re.findall(r"(\w+)@(\w+)\.(\w+)", s), re.findall(r"[\w.]+@[\w.]+", s))
m = re.search(r"(\d+)-(\d+)", s); print(m.group(), m.group(1), m.group(2), m.groups(), m.start(), m.end(), m.span(), m.span(2), m[1], bool(m))
print(re.match(r"\d", s), re.match(r"Call", s).group(), re.fullmatch(r"\w+", "abc") is not None, re.fullmatch(r"a|ab", "ab"), re.search("zzz", s))
print(re.sub(r"\d", "#", s), re.sub(r"(\w+)@(\w+)", r"\2 at \1", s), re.sub(r"\s+", " ", "a  b \n c"), re.sub("a", "b", "aaa", count=2), re.subn("a", "b", "aaa"))
print(re.sub(r"\d+", lambda m: str(int(m.group()) * 2), "1 and 22"), re.split(r"[,;]\s*", "a, b;c"), re.split(r"(,)", "a,b"), re.split(r"\s+", "a b  c", maxsplit=1))
p = re.compile(r"(?P<year>\d{4})-(?P<month>\d\d)"); m = p.search("on 2025-03-04"); print(m.group("year"), m.groupdict(), m["month"], p.findall("2025-01 2026-02"), p.sub(r"\g<month>/\g<year>", "2025-03"), p.pattern)
print([m.group() for m in re.finditer(r"\w+", "a bc d")], [m.start() for m in re.finditer("b", "abab")], re.findall("A", "aAa", re.I), re.findall("^x", "x\nx", re.M), re.findall("a.b", "a\nb", re.S), re.findall("a.b", "a\nb"))
print(re.escape("a.b*c"), re.findall(r"a*", "baac"), re.findall(r"(a)|(b)", "ab"), re.findall(r"å\w+", "åäö ål"), re.search("ö", "åäö").start(), re.sub("", "-", "ab"), re.findall(r"\bfoo\b", "foo food foo"))
print(re.findall(r"(?<=\$)\d+", "$5 and $10"), re.findall(r"\w+(?=!)", "hi! there you!"), re.findall(r"(\w)\1", "aabbcd"), re.findall(r"(?i)HELLO", "Hello hello"), re.findall(r"[^\W\d_]+", "abc1 d_e"), re.findall(r"(?:ab)+", "ababab ab"))
print(re.findall(r"\d+$", "a 12\n"), re.findall(r"^\s*(\w+):\s*(.*)$", "a: 1\n  b: two words\nc:", re.M), re.findall(r"a{2,3}", "aaaa a"), re.findall(r"<(.+?)>", "<a><b>"), re.findall(r"""(?x) \d+  # digits
   \s* kg""", "5 kg 10kg"))
# ---- collections
from collections import Counter, defaultdict, deque, OrderedDict
c = Counter("abracadabra"); print(c, c["a"], c["z"], c.most_common(2), c.most_common(), sum(c.values()), dict(c), c.total())
c.update("aaa"); c["q"] += 1; print(c, Counter(a=1) + Counter(a=2, b=1), Counter("aab") - Counter("ab"), sorted(Counter("ba").elements()), Counter([1, 1, 2]) == Counter([2, 1, 1]), Counter())
d = defaultdict(list); d["a"].append(1); d["a"].append(2); d["b"]; print(d, dict(d), len(d), "z" in d, d.get("z"))
n = defaultdict(int); n["x"] += 5; print(n, n["y"], sorted(n)); l = defaultdict(lambda: [0, 0]); l["p"][1] += 3; print(dict(l)); nested = defaultdict(lambda: defaultdict(int)); nested["a"]["b"] += 1; print({k: dict(v) for k, v in nested.items()})
q = deque([1, 2, 3], maxlen=3); q.append(4); print(q, q.popleft(), q.pop(), len(q), list(q)); q.appendleft(0); q.extend([7, 8, 9]); print(q); r = deque([1, 2, 3, 4]); r.rotate(1); print(r, r[0], r[-1]); r.rotate(-2); r.extendleft([5, 6]); print(list(r))
o = OrderedDict(); o["b"] = 1; o["a"] = 2; print(list(o.items()))
# ---- statistics
import statistics as st
print(st.mean([1, 2, 3, 4]), st.mean([1, 2, 3]), st.mean([1.5, 2.5]), st.median([3, 1, 2]), st.median([1, 2, 3, 4]), st.mode([1, 1, 2]), st.multimode("aabb"), st.stdev([1, 2, 3, 4]), st.pstdev([1, 2, 3, 4]), st.variance([1, 2, 3, 4]), st.fmean([1, 2]), st.median_low([1, 2, 3, 4]), st.median_high([1, 2, 3, 4]), st.pvariance([1, 3]))
print(st.quantiles([1, 2, 3, 4, 5]), st.quantiles(range(1, 101), n=10), st.quantiles([1, 2, 3, 4], method="inclusive"), round(st.harmonic_mean([40, 60]), 6), round(st.geometric_mean([54, 24, 36]), 6))
# ---- mean of nothing
import statistics
statistics.mean([])
# any message
# ---- dates
from datetime import datetime, date, timedelta, timezone, time
d = datetime(2024, 2, 29, 13, 5, 9); print(d, repr(d), d.isoformat(), d.date(), d.time(), d.year, d.month, d.day, d.hour, d.minute, d.second, d.weekday(), d.isoweekday(), d.isocalendar()[1])
print(d.strftime("%Y-%m-%d %H:%M:%S %y %j %A %a %B %b %p %I %d/%m %% %U %W %V"), f"{d:%d %b %Y}", d + timedelta(days=1), d - timedelta(hours=14), d.replace(year=2025, day=1), (d - datetime(2024, 1, 1)).days)
print(date(2024, 1, 31) + timedelta(weeks=1), date(2025, 3, 1) - date(2025, 2, 1), (date(2025, 3, 1) - date(2025, 2, 1)).days, date(2024, 1, 1) < date(2024, 1, 2), date.fromisoformat("2024-05-06"), repr(date(2024, 5, 6)), str(date(2024, 5, 6)), date(2024, 5, 6).isoformat())
print(datetime.strptime("2024-03-05 14:30", "%Y-%m-%d %H:%M"), datetime.strptime("5 Mar 2024", "%d %b %Y"), datetime.strptime("03/05/24 02:30 PM", "%m/%d/%y %I:%M %p"), datetime.fromisoformat("2024-03-05T14:30:00+02:00"), datetime.fromisoformat("2024-03-05"), datetime.fromisoformat("2024-03-05T14:30:00Z"))
t = timedelta(days=1, hours=2, minutes=3, seconds=4); print(t, repr(t), t.total_seconds(), t.days, t.seconds, t * 2, t / 2, t / timedelta(hours=1), -t, timedelta(seconds=90), timedelta(hours=1) > timedelta(minutes=59), abs(-t), timedelta(0), sum([timedelta(1), timedelta(2)], timedelta()))
u = datetime(2024, 1, 1, 12, tzinfo=timezone.utc); z = timezone(timedelta(hours=2)); print(u, u.astimezone(z), u.isoformat(), repr(u), u.timestamp(), u.tzinfo, datetime.fromtimestamp(0, timezone.utc), u == u.astimezone(z), time(9, 30), time(9, 30) < time(10), datetime.combine(date(2024, 1, 2), time(3, 4)))
print(sorted([date(2024, 2, 1), date(2024, 1, 1)]), max(date(2024, 2, 1), date(2024, 1, 1)), {date(2024, 1, 1): 1}[date(2024, 1, 1)], d.isoformat(sep=" ", timespec="minutes"), date.today() == datetime.now().date(), isinstance(d, date))
import calendar; print(calendar.monthrange(2024, 2)[1], calendar.isleap(2024), calendar.month_name[3], calendar.day_name[0], calendar.month_abbr[12])
# ---- bad date
from datetime import date
date(2024, 2, 30)
# ---- bad time text
from datetime import datetime
datetime.strptime("hello", "%Y-%m-%d")
# ---- leftover time text
from datetime import datetime
datetime.strptime("2024-01-01 10:00", "%Y-%m-%d")
# ---- bad iso date
from datetime import date
date.fromisoformat("nope")
# ---- naive and aware
from datetime import datetime, timezone
datetime(2024, 1, 1) < datetime(2024, 1, 1, tzinfo=timezone.utc)
# ---- string, operator, bisect, heapq, textwrap
import string, operator, bisect, heapq, textwrap
print(string.ascii_lowercase, string.digits, string.punctuation, string.capwords("a bc d"))
print(sorted([(1, "b"), (0, "c")], key=operator.itemgetter(1)), operator.add(1, 2), operator.itemgetter("a", "b")({"a": 1, "b": 2}))
l = [1, 3, 5]; bisect.insort(l, 4); print(l, bisect.bisect_left(l, 3), bisect.bisect_right(l, 3), bisect.bisect(l, 100))
h = [5, 3, 8, 1, 9, 2]; heapq.heapify(h); print(h, heapq.heappop(h), h); heapq.heappush(h, 0); print(h, heapq.nlargest(2, h), heapq.nsmallest(2, h), heapq.nlargest(1, [{"a": 1}, {"a": 5}], key=lambda x: x["a"]))
print(repr(textwrap.dedent("  a\n    b\n  c")), textwrap.fill("the quick brown fox jumps over the lazy dog", 20), textwrap.wrap("aaa bbb ccc", 7), textwrap.shorten("the quick brown fox", 15), repr(textwrap.indent("a\nb\n", "> ")))
# ---- random stays within its limits
import random
print(all(1 <= random.randint(1, 6) <= 6 for _ in range(100)), all(0 <= random.random() < 1 for _ in range(100)), random.choice([5]), sorted(random.sample(range(5), 5)), len(random.choices("ab", k=4)))
l = list(range(10)); random.shuffle(l); print(sorted(l))
# ---- unknown module
# any message
import notthere
# ---- unknown name in a module
# any message
from math import nothing
