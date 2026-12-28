"""Punctuation of the print script: the familiar marks in the script's pen, letter heights (provisional shapes, not optimised and not in the
saccade score). PUNCT = {mark: (lines, width)}. Used by script_sheet.py and corpus_viewer.py."""
import math


def _dot(x, y, r=.085):
    return [(x, y)] * (round(r * 100) + 2)


def _arc(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


_TK = [[(.05, 0.), (.05, .24)], [(.25, 0.), (.25, .24)]]
PUNCT = {".": ([_dot(.09, .94)], .18), ",": ([[(.13, .9), (.03, 1.16)]], .18), ":": ([_dot(.09, .38), _dot(.09, .94)], .18),
         ";": ([_dot(.12, .38), [(.13, .9), (.03, 1.16)]], .2), "!": ([[(.09, 0.), (.09, .62)], _dot(.09, .94)], .18),
         "?": ([_arc(.22, .22, .2, .22, 180, 405) + [(.22, .62)], _dot(.22, .94)], .44), "\u2026": ([_dot(.09, .94), _dot(.36, .94), _dot(.63, .94)], .72),
         "(": ([_arc(.3, .5, .28, .62, 235, 125)], .2), ")": ([_arc(-.1, .5, .28, .62, -55, 55)], .2),
         "\u2014": ([[(0., .55), (.6, .55)]], .6), "-": ([[(0., .55), (.28, .55)]], .28), '"': (_TK, .3), "'": (_TK[:1], .1)}
PUNCT.update({"\u201c": PUNCT['"'], "\u201d": PUNCT['"'], "\u2018": PUNCT["'"], "\u2019": PUNCT["'"], "\u2013": PUNCT["\u2014"]})
