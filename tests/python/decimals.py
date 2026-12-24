# ---- decimals are exact
from decimal import Decimal
print(Decimal("0.1") + Decimal("0.2"), Decimal("0.1") + Decimal("0.2") == Decimal("0.3"), Decimal("1.10") + 1, 2 * Decimal("3.50"), Decimal("10.00") / 4, Decimal("10") / 4, Decimal(1) / 3, Decimal(10) / 3, Decimal(2) / 3, Decimal("0.00") / 3)
print(Decimal("7") // 2, Decimal("-7") // 2, Decimal("-7") % 2, Decimal("7.5") % 2, Decimal("1.05") ** 10, Decimal(2) ** -2, Decimal("1.5") ** 0, -Decimal("1.5"), +Decimal("1.5"), abs(Decimal("-2.50")), divmod(Decimal("7.5"), 2))
print([Decimal("1.50"), Decimal(5), Decimal(" -3.10 "), Decimal("1_000.5"), Decimal(".5"), Decimal("5."), Decimal("1.5e-3"), Decimal("1.25E1"), Decimal(0.5), Decimal(True), Decimal()], (Decimal("1"),), {"a": Decimal("2.0")})
print(Decimal("0.000001"), Decimal("0.0000001"), Decimal("0.00000012"), Decimal("0.000"), Decimal("0.0000000"), Decimal("123456789012345678.90"))
print(Decimal("12345678901234567890.12345678") * 3, Decimal("0.12345678901234567890") * Decimal("1.1"), Decimal("99999999999999.99") + Decimal("0.01"))
# ---- amounts are rounded
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN, ROUND_UP, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_DOWN, ROUND_HALF_EVEN
import decimal
cent = Decimal("0.01")
for x in ["2.675", "2.665", "-2.675", "2.671", "2", "1234567.895"]:
    d = Decimal(x)
    print(d.quantize(cent), d.quantize(cent, rounding=ROUND_HALF_UP), d.quantize(cent, ROUND_DOWN), [d.quantize(cent, r) for r in (ROUND_UP, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_DOWN, ROUND_HALF_EVEN)], round(d, 2), round(d, 1), round(d), int(d), float(d))
print(Decimal("2.5").to_integral_value(), Decimal("2.5").to_integral_value(rounding=decimal.ROUND_HALF_UP), Decimal("3.500").normalize(), Decimal("1.5").quantize(Decimal(1)), Decimal("1.5").quantize(Decimal("1.")), Decimal("1.5").quantize(Decimal("1.000")))
import math
print(math.floor(Decimal("-2.5")), math.ceil(Decimal("2.1")), math.trunc(Decimal("-2.9")), math.sqrt(Decimal("16")), str(Decimal("1.50")), repr(Decimal("1.50")), type(Decimal(1)), type(Decimal(1)).__name__, bool(Decimal("0.00")), bool(Decimal("0.01")))
# ---- decimals in text
from decimal import Decimal
d = Decimal("1234567.895")
print(f"{d:.2f}|{d:,.2f}|{d:,}|{d}|{d:>15.1f}|{d:<15}|{d:015.2f}|{d:+.0f}|{-d:,.2f}|{Decimal('0.256'):.1%}|{Decimal('0.25'):%}|{Decimal('1.5'):f}|{Decimal('1.5'):.4f}|{Decimal('3'):.2f}|{Decimal('1.23456789'):f}|{Decimal('0.125'):.2f}|{Decimal('0.375'):.2f}")
print("%.2f %s %d" % (d, d, d), "{:.2f}".format(d), "{0:,.1f}".format(d), str(d).split("."), f"{Decimal('5'):>5}|{Decimal('0.0000001')}|{Decimal('0.0000001'):f}")
# ---- decimals and other numbers
from decimal import Decimal
print(Decimal("2.50") == 2.5, Decimal("2.5") == Decimal("2.50"), Decimal("0.1") == 0.1, Decimal(3) == 3, Decimal("1.5") > 1, 1 < Decimal("1.5"), Decimal("1.5") < 1.6, 0.05 < Decimal("0.1"), 0.1 < Decimal("0.1"), Decimal("1.5") != 1, Decimal(1) in [1, 2], Decimal("1") == "1", Decimal("1") is None)
print({Decimal("1.0"): "a"}[1], {2.5: "b"}[Decimal("2.50")], len({Decimal("1"), 1, 1.0, Decimal("1.00")}), max(Decimal("1.5"), 2, Decimal("1.7")), min([Decimal("3"), Decimal("2.9")]), sorted([Decimal("3"), 1, Decimal("2.5"), 2.75]), sum([Decimal("1.10"), Decimal("2.20")]), sum([Decimal("0.1")] * 10), sum([], Decimal("0.00")))
print(isinstance(Decimal(1), Decimal), isinstance(Decimal(1), (int, float)), isinstance(1, Decimal), Decimal("1.2").is_zero(), Decimal("-0.5").is_signed(), Decimal("1.2").compare(Decimal("1.3")), Decimal("123.4").adjusted(), float(Decimal("0.1")) + 0.2, int(Decimal("9.99")))
# ---- a decimal and a float
from decimal import Decimal
Decimal("1.5") * 1.1
# ---- a float and a decimal
from decimal import Decimal
print(1.1 + Decimal("1"))
# ---- a decimal is divided by zero
from decimal import Decimal, DivisionByZero, InvalidOperation
try: Decimal(1) / 0
except DivisionByZero as e: print("caught", isinstance(e, ZeroDivisionError), isinstance(e, ArithmeticError))
try: Decimal(1) // Decimal("0.0")
except ZeroDivisionError: print("caught")
for f in (lambda: Decimal(0) / 0, lambda: Decimal(1) % 0, lambda: Decimal("abc"), lambda: Decimal(""), lambda: Decimal("1,5"), lambda: Decimal("1.2.3"), lambda: Decimal("--1"), lambda: Decimal("1e"), lambda: Decimal("e5")):
    try: print(f())
    except InvalidOperation: print("invalid")
# ---- statistics of decimals
from decimal import Decimal
import statistics
from collections import Counter, defaultdict
a = [Decimal("1.10"), Decimal("2.20"), Decimal("4.50"), Decimal("2.20")]
print(statistics.mean(a), statistics.median(a), statistics.mode(a), statistics.fmean(a))
t = defaultdict(Decimal)
for k, v in [("x", "1.10"), ("y", "2"), ("x", "0.90")]: t[k] += Decimal(v)
print(dict(t), t["x"], sum(t.values()), Counter(a).most_common(1), sorted(t.items(), key=lambda kv: -kv[1]))
# ---- json with a function for the rest
from decimal import Decimal
from datetime import date
import json
def plain(v):
    if isinstance(v, Decimal): return float(v)
    if isinstance(v, date): return {"on": v.isoformat(), "of": {v.year}}
    if isinstance(v, set): return sorted(v)
    raise TypeError(f"what is {type(v).__name__}?")
d = {"a": [Decimal("1.50"), (date(2025, 1, 2), None)], "b": {3, 1, 2}, "c": {"d": True}}
print(json.dumps(d, default=plain)); print(json.dumps(d, default=lambda v: "?", indent=1, sort_keys=True, ensure_ascii=False)); print(json.dumps([1, "å"], default=plain))
try: json.dumps([lambda: 1], default=plain)
except TypeError as e: print(e)
# ---- decimals aren't json
from decimal import Decimal
import json
print(json.dumps({"a": Decimal("1.50")}, default=str), json.dumps([Decimal("1.50")], default=float))
json.dumps(Decimal("1.50"))
# ---- an invoice
from decimal import Decimal, ROUND_HALF_UP
rows = [("Paper", 3, "49.90", "0.25"), ("Coffee", 12, "7.35", "0.12"), ("Book", 1, "219.00", "0.06")]
net = vat = Decimal("0")
for name, n, price, rate in rows:
    amount = n * Decimal(price)
    tax = (amount * Decimal(rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    net += amount; vat += tax
    print(f"{name:<8}{n:>3} x {price:>7} = {amount:>8,.2f} + {tax:>6} ({Decimal(rate):.0%})")
print(f"Net {net:,.2f}, VAT {vat:,.2f}, total {net + vat:,.2f}")
# ---- interest
from decimal import Decimal
balance = Decimal("10000")
for year in range(1, 4):
    interest = (balance * Decimal("0.035")).quantize(Decimal("0.01"))
    balance += interest
    print(year, interest, balance)
print(Decimal("1.035") ** 3, (Decimal(1) + Decimal("0.05") / 12) ** 2)
