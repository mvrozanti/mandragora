# Plays every pattern in Cool-Rules you have not judged yet and records one
# verdict per keypress, so the taste score can be checked against what you
# actually like.  The new finds come first, First-Batch last; stop any time
# with q and the next run picks up where you left off.
#
#   g  gem            o  okay
#   boring because:   s static   r repeats   d dies or freezes
#                     b blobs merge   n nested   x something else
#   w  add a note to this verdict (asked in a box)
#   space pause   = faster   - slower   f fit   tab skip   q quit
#
# Zoom and scroll work as usual.  Verdicts go to
# ~/.local/state/golly/verdicts.tsv (time, file, rule, verdict, generation, note).
import os
import time

import golly as g

VERDICTS = {
    "g": "gem",
    "o": "okay",
    "s": "boring:static",
    "r": "boring:repeats",
    "d": "boring:dies",
    "b": "boring:blobs",
    "n": "boring:nested",
    "x": "boring:other",
}
HELP = "g gem  o okay | boring: s static  r repeats  d dies  b blobs  n nested  x other | w note  space pause  =/- speed  f fit  tab skip  q quit"
LAST = ("First-Batch",)
FRAME = 1 / 60

# Golly runs a script with its folder as the working directory
root = os.getcwd()
state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
logpath = os.path.join(state, "golly", "verdicts.tsv")


def judged():
    done = set()
    if os.path.exists(logpath):
        with open(logpath) as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                if len(cols) > 1:
                    done.add(cols[1])
    return done


def queue():
    files = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):  # Hunt/ is a link to the hunt's finds
        dirnames.sort()
        for name in sorted(filenames):
            if name.endswith(".rle"):
                files.append(os.path.relpath(os.path.join(dirpath, name), root))
    done = judged()
    files = [f for f in files if f not in done]
    return sorted(files, key=lambda f: (f.split(os.sep)[0] in LAST, f))


def record(rel, verdict, note):
    os.makedirs(os.path.dirname(logpath), exist_ok=True)
    note = note.replace("\t", " ").replace("\n", " ")
    with open(logpath, "a") as f:
        f.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), rel, g.getrule(),
                           verdict, g.getgen(), note]) + "\n")


def judge(rel, index, total):
    """Play one pattern until a verdict key; return False to stop judging."""
    g.open(os.path.join(root, rel))
    g.fit()
    g.update()
    exp, paused, note = 2, False, ""
    while True:
        speed = "paused" if paused else "%d gens/frame" % (2 ** exp)
        g.show("%d/%d  %s  [%s%s]   %s" % (index, total, rel, speed,
                                         ", note" if note else "", HELP))
        start = time.time()
        if not paused and not g.empty():
            g.run(2 ** exp)
            g.update()
        event = g.getevent()
        if event.startswith("key "):
            key = event.split()[1]
            if key in VERDICTS:
                record(rel, VERDICTS[key], note)
                return True
            if key == "w":
                note = g.getstring("Note for this verdict:", note, "Judge")
            elif key == "space":
                paused = not paused
            elif key == "=":
                exp = min(exp + 1, 16)
            elif key == "-":
                exp = max(exp - 1, 0)
            elif key == "f":
                g.fit()
                g.update()
            elif key == "tab":
                return True
            elif key == "q":
                return False
            else:
                g.doevent(event)
        elif event:
            g.doevent(event)
        rest = FRAME - (time.time() - start)
        if rest > 0:
            time.sleep(rest)


todo = queue()
if not todo:
    g.show("Every pattern in %s has a verdict in %s." % (root, logpath))
else:
    g.getevent()  # from now on keys come to this script
    for i, rel in enumerate(todo, 1):
        if not judge(rel, i, len(todo)):
            break
    else:
        g.show("All %d judged; verdicts are in %s" % (len(todo), logpath))
