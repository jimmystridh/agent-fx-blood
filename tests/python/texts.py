# ---- cases
for s in ["hello World", "ÅÄÖ åäö", "straße", "it's a dog's life", "x1y2 z", "", "ALL", "123"]:
    print(repr(s.upper()), repr(s.lower()), repr(s.title()), repr(s.capitalize()), repr(s.swapcase()), repr(s.casefold()))
    print(s.isupper(), s.islower(), s.isalpha(), s.isalnum(), s.isdigit(), s.isspace(), s.istitle(), s.isidentifier())
# ---- strip and split
s = "  a b  c\t\nd  "
print(repr(s.strip()), repr(s.lstrip()), repr(s.rstrip()), s.split(), s.split(None, 1), s.split(" "), s.rsplit(None, 1))
print("a,b,,c".split(","), "a,b,,c".split(",", 1), "a,b,,c".rsplit(",", 1), "a,b".split(";"), "".split(), "".split(","))
print("xxhixx".strip("x"), "xyhiyx".strip("xy"), "abc".lstrip("ab"), "abc".rstrip("cb"), "a--b--c".split("--"), "a--b--c".rsplit("--", 1))
print("a\nb\r\nc\rd".splitlines(), "a\nb\n".splitlines(True), "".splitlines(), "\n".splitlines(), "a\n\nb".splitlines())
print("k=v=w".partition("="), "k=v=w".rpartition("="), "kv".partition("="), "kv".rpartition("="))
# ---- find and count
s = "abcabcåabc"
print(s.find("c"), s.rfind("c"), s.find("z"), s.index("å"), s.rindex("a"), s.count("abc"), s.count(""), s.find("a", 1), s.find("a", 1, 3), s.count("a", 2), s.find(""), s.rfind(""), s.find("", 99))
print(s.startswith("ab"), s.endswith("bc"), s.startswith(("x", "a")), s.endswith(("x", "y")), s.startswith("bc", 1), s.startswith("", 100))
print(s.replace("abc", "X"), s.replace("abc", "X", 2), s.replace("", "-"), s.replace("z", "y"), "aaa".replace("a", "b", 0))
print("a" in s, "" in s, "cå" in s, "zz" in s)
# ---- padding
print("|".join(["ab".ljust(5), "ab".rjust(5), "ab".center(5), "abc".center(6), "ab".center(5, "*"), "abc".center(4, "*"), "42".zfill(5), "-42".zfill(5), "+4".zfill(4), "abc".ljust(1)]))
print("a\tb\tcc\td".expandtabs(4), "a\tb".expandtabs(), repr("prefix-x".removeprefix("prefix-")), "x.py".removesuffix(".py"), "x".removeprefix("y"))
# ---- join and multiply
print(",".join(["a", "b"]), "".join([]), "-".join("abc"), ", ".join({"x": 1, "y": 2}), "ab" * 3, "ab" * 0, 3 * "x", "-" * 10, "".join(c for c in "abc" if c != "b"))
# ---- join refuses numbers
",".join(["a", 1])
# ---- translate
print("hello".translate(str.maketrans("el", "ip")), "hello".translate(str.maketrans("", "", "l")), "abc".translate({97: "X", 98: None}), "a-b".translate(str.maketrans({"-": "_"})))
# ---- indexes count characters
s = "aåb日c"
print(len(s), s[1], s[3], s[-2], s[1:3], s[::-1], [c for c in s], s.find("c"), s.index("日"), list(enumerate(s)))
# ---- f-strings
name, n, x, d = "Ann", 42, 3.14159, {"k": [1, 2]}
print(f"{name} {n} {x} {d} {d['k'][0]} {n + 1} {n!r} {name!r} {name!s:>5} {'nested'} {{braces}}")
print(f"{n:5}|{n:<5}|{n:>5}|{n:^5}|{n:05}|{n:+}|{n: }|{n:,}|{1234567:,}|{1234567:_}|{n:x}|{n:X}|{n:#x}|{n:b}|{n:#b}|{n:o}|{n:c}|{n:08b}|{n:e}")
print(f"{x:.2f}|{x:8.3f}|{x:<8.3f}|{x:08.2f}|{x:+.1f}|{x:.0f}|{x:e}|{x:.2e}|{x:g}|{x:.3g}|{x:%}|{x:.1%}|{x:10.2%}|{x}")
print(f"{1234567.891:,.2f}|{1234567.891:_.1f}|{-1234567.891:,.0f}|{1e10:,}|{1e20:g}|{1e-7:g}|{100000.0:g}|{1000000.0:g}|{0.0001:g}|{0.00001:g}")
print(f"{name:10}|{name:>10}|{name:^10}|{name:*^10}|{name:.2}|{name:5.1}|{'':5}|{'åäö':>5}|{True}|{True:5}|{None}")
w, p = 10, 3
print(f"{x:{w}.{p}f}|{x:{w}}|{name:{'>'}{w}}|{n:{'0'}{w}}")
print(f"{n=}", f"{x=:.2f}", f"{name = }", f"{n + 1=}")
print(f'{", ".join(str(i) for i in range(3))}', f"{'a' if n else 'b'}", f"{(lambda q: q * 2)(3)}", f"{[i for i in range(3)]}", f"{ {'a': 1} }")
print(f"""multi
{n}
line""", rf"\d{n}", f"{n}" "plain" f"{x:.1f}")
print(f"{float('inf')}|{float('nan')}|{float('inf'):.2f}|{float('-inf'):+.1f}|{0.0:.1f}|{-0.0:.1f}|{-0.0}|{1e16}|{1e-5}")
print(f"{12345.6789:.4g}|{12345.6789:.10g}|{0.5:.0f}|{1.5:.0f}|{2.5:.0f}|{2.675:.2f}|{1.005:.2f}|{123.456:.1f}|{99.995:.2f}|{5:.2f}|{5:.0%}")
print(f"{3.0:.1}|{3.14159:.3}|{1234.5:.2}|{100.0:.3}|{0.1:.1}|{1e10:.3}")
print(f"{-5:05}|{-5:=5}|{5:<05}|{-1234:,}|{1234:010,}|{255:#06x}|{-255:x}|{3.7:n}|{7:n}")
# ---- format method
print("{} {}".format(1, "a"), "{1} {0}".format(1, 2), "{a} {b:.2f}".format(a=1, b=2), "{0[k]} {1.real}".format({"k": 5}, 7), "{:>5}|{:<5}|{:^5}".format("a", "b", "c"), "{{}}".format(), "{!r}".format("x"), "{:{w}}".format("a", w=4))
print("{0:,} {1:.1%}".format(1234567, 0.256), "{:,.2f}".format(1234.5), format(3.14159, ".2f"), format("a", ">3"), format(42), format(255, "x"))
# ---- percent formats
print("%s %d %.2f %5d|%-5d|%05d %x %o %e %g %% %r %c" % ("a", 3, 2.5, 42, 42, 42, 255, 8, 1234.5, 0.0001, "q", "z"))
print("%s" % "one", "%s" % [1, 2], "%(a)s %(b)d" % {"a": 1, "b": 2}, "%5s|%-5s|%.2s" % ("a", "b", "cde"), "%+d % d" % (5, 5), "%i" % 3.7, "%s" % None, "%s %s" % ("å", 1.0))
# ---- percent with too few
"%s %s" % ("a",)
# ---- percent with too many
"%s" % ("a", "b")
# ---- format code for text
f"{'a':d}"
# ---- format code for float
f"{1.5:d}"
# ---- format of a list
f"{[1]:>5}"
# ---- numbers and characters
print(chr(97), chr(229), chr(0x65e5), ord("a"), ord("日"), hex(255), hex(-255), oct(8), bin(5), bin(-5), chr(10) == "\n")
print(sorted("banana"), sorted(["b", "A", "a", "B"]), sorted(["b", "A", "a", "B"], key=str.lower), max("abc"), min("b", "a"))
print("abc" < "abd", "Z" < "a", "a" < "aa", "å" > "z", "a" == "a", "a" != "b")
# ---- escapes and raw
print("tab\there", 'single \'quoted\'', "back\\slash", r"raw\n", "nul\0end" == "nul\x00end", "\101", "a\
b", """triple "quoted" text""", '''it's''')
print(repr("a\nb\tc\\d'e\"f"), repr('"'), repr("'"), repr("\r\x07\x7f\xa0é"), repr("👍"))
# ---- strings are iterable
print(list("abc"), tuple("ab"), set("aa"), dict(zip("ab", "cd")), "".join(reversed("abc")), list(map(str.upper, "abc")), [ord(c) - 97 for c in "abc"])
a, b = "xy"
print(a, b, *"pq")
# ---- text to numbers and back
print(str(5), str(5.0), str(None), str([1]), repr("a"), int("5") + 1, str(True), "5" + str(5), int("-0"), float("1e5"), str(1e5), str(10 ** 15), str(1e-10))
# ---- index error on empty
""[0]
# ---- string methods as functions
print(list(map(str.strip, [" a ", "b "])), list(map(len, ["a", "bb"])), str.join(",", ["a", "b"]), list(filter(str.isdigit, "a1b2")))
# ---- floats with many digits
for x in [0.0047, 0.1, 1.1, 330487599.646821, 1e-7, 123.456, 5e-324, 1.7976931348623157e308, 2.5, 12.5, 0.125, 9.995, 99.95, 1e22, 1e23, 0.5]:
    print([f"{x:.{p}f}" for p in (0, 1, 2, 17, 19, 21, 28, 40)], [f"{x:.{p}e}" for p in (0, 1, 2, 15, 17, 18, 27)], [f"{x:.{p}g}" for p in (1, 2, 3, 17, 18, 28)], round(x, 20), round(x, 2), round(-x, 19))
print(round(1.5e-19, 20), round(1.25e-19, 20), round(-0.4, 0), round(2.5e-300, 299))
