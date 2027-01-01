"""Every icon on the bar must exist in the bar's fonts and be as big as its neighbours.

Usage: test_bar_icons.py <waybar.nix> <snippets dir> <font file>...

Fonts are given in the order the bar tries them. An icon no font has shows up
blank or comes from a stranger's font. A plain text symbol (the snowflake
U+2744) is drawn at letter size, a third smaller than the icons beside it.
"""

import pathlib
import re
import sys
import unicodedata

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

# Share of the font size the longer side must fill. Icons sit at 0.67 to 1.0, text symbols below.
SMALLEST = 0.66
FAULTS = {"a text symbol as icon": 'icon="\u2744"', "an icon no font has": 'icon="\U000f9999"'}


def sources(bar, snippets):
    """The bar's own config, its scripts, and each menu command the config asks for bar text."""
    menus = set(re.findall(r'exec = "([\w-]+) waybar', bar.read_text()))
    return [bar, snippets / "eppctl.sh", *sorted(snippets.glob("waybar-*.sh")),
            *(file for name in sorted(menus) if (file := snippets / f"{name}.py").exists())]


def icons(line):
    line = re.sub(r"(?:\\x[0-9a-f]{2})+", lambda m: bytes.fromhex(m[0].replace("\\x", "")).decode("utf-8", "replace"), line)
    line = re.sub(r"\\U([0-9a-fA-F]{8})|\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1] or m[2], 16)), line)
    private = {c for c in line if unicodedata.category(c) == "Co"}
    # A text symbol counts only when it is the whole string: in "↑ 12 KB" it is text.
    alone = {c for c in re.findall(r"""["'](.)["']""", line) if unicodedata.category(c) == "So"}
    return private | alone


def size(char, fonts):
    for font in fonts:
        if name := font.getBestCmap().get(ord(char)):
            glyphs = font.getGlyphSet()
            pen = BoundsPen(glyphs)
            glyphs[name].draw(pen)
            left, low, right, high = pen.bounds or (0, 0, 0, 0)
            return max(right - left, high - low) / font["head"].unitsPerEm
    return None


def problems(where, text, fonts):
    for number, line in enumerate(text.splitlines(), 1):
        for char in sorted(icons(line)):
            big = size(char, fonts)
            if big is None:
                yield f"{where}:{number}: U+{ord(char):04X} is in none of the bar's fonts"
            elif big < SMALLEST:
                yield f"{where}:{number}: U+{ord(char):04X} fills {big:.2f} of the font size; icons need {SMALLEST}"


def main(bar, snippets, *fonts):
    fonts = [TTFont(font) for font in fonts]
    for fault, text in FAULTS.items():
        if not list(problems("planted", text, fonts)):
            sys.exit(f"FAIL: this test would miss {fault}")
    files = sources(pathlib.Path(bar), pathlib.Path(snippets))
    if found := [p for file in files for p in problems(file.name, file.read_text(), fonts)]:
        sys.exit("FAIL: icons on the bar are missing or too small; pick one from the icon font:\n  " + "\n  ".join(found))
    print(f"ok: every icon in {len(files)} bar files exists and is full size")


if __name__ == "__main__":
    main(*sys.argv[1:])
