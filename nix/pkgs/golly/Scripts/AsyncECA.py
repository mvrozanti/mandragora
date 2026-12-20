# Asynchronous elementary CA updated by neighbourhood priority, as in
# AsyncElementaryCAUdsN-python-experiments (aecaudsn.py): each step applies the
# rule in rounds; round L updates, synchronously, only the cells whose current
# neighbourhood has priority L.  Asks for a rule, a scheme and a ring width,
# writes a Golly rule for that pair and grows it from one cell.
#
# Golly rules are one generation per step of a radius-1 rule, so a macro step
# of k rounds is emulated row by row: a cell under a finished row copies its
# parent, then runs one round per generation against its W and E neighbours,
# and is finished after the last round.  States: 0 not computed yet, 1/2 a
# finished cell (0/1), 3+2j+v a cell of the row in progress holding v after j
# rounds.  Checked cell for cell against aecaudsn.py.
import os

try:
    import golly
except ImportError:
    golly = None


def levels(scheme):
    ranks = [1 if ch == "_" else int(ch) for ch in scheme]
    out = []
    for lv in range(1, 9):
        idx = {7 - i for i, r in enumerate(ranks) if r == lv}
        if idx:
            out.append(idx)
    return out


def rule_name(rule, scheme):
    return "AsyncECA-R%d-S%s" % (rule, scheme.replace("_", "1"))


def rule_text(rule, scheme):
    lv = levels(scheme)
    k = len(lv)
    n = 3 + 2 * k

    def st(j, v):
        return 3 + 2 * j + v

    lines = ["@RULE " + rule_name(rule, scheme), "",
             "Asynchronous ECA: Wolfram rule %d, neighbourhood-priority scheme %s" % (rule, scheme),
             "(priorities for neighbourhoods 111 110 101 100 011 010 001 000; '_' = 1).",
             "Each row takes %d generations to appear." % (k + 1), "",
             "@TABLE", "n_states:%d" % n, "neighborhood:Moore", "symmetries:none"]
    for i in range(1, 8):
        lines.append("var a%d={%s}" % (i, ",".join(map(str, range(n)))))
    # Moore order: C,N,NE,E,SE,S,SW,W,NW -> C'
    for v in (0, 1):
        lines.append("0,%d,a1,a2,a3,a4,a5,a6,a7,%d" % (1 + v, st(0, v)))
    for j in range(k):
        for l in (0, 1):
            for c in (0, 1):
                for r in (0, 1):
                    nb = 4 * l + 2 * c + r
                    out = (rule >> nb) & 1 if nb in lv[j] else c
                    nxt = 1 + out if j + 1 == k else st(j + 1, out)
                    lines.append("%d,a1,a2,%d,a3,a4,a5,%d,a6,%d" % (st(j, c), st(j, r), st(j, l), nxt))
    lines += ["", "@COLORS", "0 16 16 24", "1 16 16 24", "2 235 225 210"]
    for j in range(k):
        lines += ["%d 40 40 60" % st(j, 0), "%d 120 110 150" % st(j, 1)]
    return "\n".join(lines) + "\n"


def pattern_text(rule, scheme, cells, notes):
    n = len(cells)
    row = "".join("B" if c else "A" for c in cells)
    runs, i = [], 0
    while i < n:
        j = i
        while j < n and row[j] == row[i]:
            j += 1
        runs.append((str(j - i) if j - i > 1 else "") + row[i])
        i = j
    body, cur = [], ""
    for t in runs + ["!"]:
        if len(cur) + len(t) > 70:
            body.append(cur)
            cur = ""
        cur += t
    body.append(cur)
    head = ["#C " + s for s in notes]
    head.append("x = %d, y = 1, rule = %s:T%d,0" % (n, rule_name(rule, scheme), n))
    return "\n".join(head + body) + "\n"


def parse(text):
    parts = text.split()
    if len(parts) not in (2, 3):
        raise ValueError("expected: rule scheme [width]")
    rule, scheme = int(parts[0]), parts[1]
    n = int(parts[2]) if len(parts) == 3 else 801
    if not 0 <= rule <= 255:
        raise ValueError("rule must be 0-255")
    if len(scheme) != 8 or any(ch not in "12345678_" for ch in scheme):
        raise ValueError("scheme must be 8 characters from 1-8 or _")
    if n < 3:
        raise ValueError("width must be at least 3")
    return rule, scheme, n


def main():
    text = golly.getstring(
        "Rule (0-255), scheme and ring width.\n"
        "Scheme: 8 priorities for neighbourhoods 111 110 101 100 011 010 001 000 ('_' = 1).",
        "51 13133232 801", "Asynchronous ECA")
    try:
        rule, scheme, n = parse(text)
    except ValueError as e:
        golly.exit("Bad input: %s" % e)
        return
    name = rule_name(rule, scheme)
    with open(os.path.join(golly.getdir("rules"), name + ".rule"), "w") as f:
        f.write(rule_text(rule, scheme))
    k = len(levels(scheme))
    golly.new(name)
    golly.setrule("%s:T%d,0" % (name, n))
    left = -(n // 2)
    for i in range(n):
        golly.setcell(left + i, 0, 2 if i == n // 2 else 1)
    golly.setbase(k + 1)
    golly.setstep(1)
    golly.fit()
    golly.show("%s: one row every %d generations" % (name, k + 1))


if golly is not None:
    main()
