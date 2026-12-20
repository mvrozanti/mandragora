# Starts an asynchronous elementary CA updated by neighbourhood priority, as in
# AsyncElementaryCAUdsN-python-experiments (aecaudsn.py), on a ring of cells,
# from one live cell or a random row.  The AsyncECA-R<rule>-S<scheme> rules are
# built into Mandragora's patched Golly (~/Projects/golly); each macro row takes
# (number of rounds + 1) generations, so the step is set to one row.  The grid
# is a torus with a fixed number of rows: the picture fills and stops.  On an
# endless strip every row is kept, memory grows without limit and chaotic rules
# slow Golly until it stops responding.
import random

import golly


def parse(text):
    parts = text.split()
    if not 2 <= len(parts) <= 5:
        raise ValueError("expected: rule scheme [width] [cell|random] [rows]")
    rule, scheme = int(parts[0]), parts[1]
    n = int(parts[2]) if len(parts) > 2 else 801
    start = parts[3].lower() if len(parts) > 3 else "cell"
    rows = int(parts[4]) if len(parts) > 4 else n
    if not 0 <= rule <= 255:
        raise ValueError("rule must be 0-255")
    if len(scheme) != 8 or any(ch not in "12345678_" for ch in scheme):
        raise ValueError("scheme must be 8 characters from 1-8 or _")
    if n < 3:
        raise ValueError("width must be at least 3")
    if start not in ("cell", "random"):
        raise ValueError("start must be cell or random")
    if rows < 2:
        raise ValueError("rows must be at least 2")
    return rule, scheme, n, start, rows


def main():
    text = golly.getstring(
        "Rule (0-255), scheme, ring width, start (cell or random), rows (default: width).\n"
        "Scheme: 8 priorities for neighbourhoods 111 110 101 100 011 010 001 000 ('_' = 1).",
        "51 13133232 801 cell", "Asynchronous ECA")
    try:
        rule, scheme, n, start, rows = parse(text)
    except ValueError as e:
        golly.exit("Bad input: %s" % e)
        return
    name = "AsyncECA-R%d-S%s" % (rule, scheme)
    rounds = len(set("1" if ch == "_" else ch for ch in scheme))
    if start == "cell":
        cells = [1 if i == n // 2 else 0 for i in range(n)]
    else:
        cells = [random.randint(0, 1) for _ in range(n)]
    golly.new(name)
    golly.setrule("%s:T%d,%d" % (name, n, rows))
    left = -(n // 2)
    for i, c in enumerate(cells):
        golly.setcell(left + i, 0, 2 if c else 1)
    golly.setbase(rounds + 1)
    golly.setstep(1)
    golly.fit()
    golly.show("%s: one row every %d generations" % (name, rounds + 1))


main()
