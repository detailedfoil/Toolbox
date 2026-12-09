import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
FIXTURES = os.path.join(HERE, "fixtures")


def compare(screen, truth):
    """(right, wrong, unsure, mistakes) for a read screen against the text it should say.
    The grid may start a column or row earlier than the terminal's (in its margin), so the best
    line-up is used."""
    best = None
    for dr in (-1, 0, 1):
        for dc in (-2, -1, 0, 1, 2):
            res = _compare(screen, truth, dr, dc)
            if best is None or res[0] - res[1] > best[0] - best[1]:
                best = res
    return best


def _compare(screen, truth, dr, dc):
    from clearterm.glyphs import same_meaning
    right = wrong = unsure = 0
    mistakes = []
    for r0, line in enumerate(truth):
        for c0, want in enumerate(line):
            r, c = r0 + dr, c0 + dc
            if not (0 <= r < screen.rows and 0 <= c < screen.cols):
                continue
            cell = screen.cells[r][c]
            if want == " " and cell.ch == " ":
                continue
            if not cell.ok:
                unsure += 1
            elif same_meaning(cell.ch, want):
                right += 1
            else:
                wrong += 1
                mistakes.append((r, c, want, cell.ch))
    return right, wrong, unsure, mistakes
