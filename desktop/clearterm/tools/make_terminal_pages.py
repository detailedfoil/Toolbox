"""Writes desktop/test-terminal/pages.h: the made-up pages of clearterm/stress.py (TERMINAL_SEEDS)
as extra screens of the Trade Counter Test Terminal, so they can be tried with ClearTerm on a real PC.

    python3 tools/make_terminal_pages.py            (writes the file)
    python3 tools/make_terminal_pages.py --check    (fails if the file is out of date)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from clearterm import stress  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "test-terminal", "pages.h")
ATTR = {"fg": "f", "bright": "b", "dim": "d", "alert": "a"}


def colorref(rgb):
    r, g, b = rgb
    return "0x%02x%02x%02x" % (b, g, r)


def cstr(text):
    # UTF-8 straight into the wide string, as screens.h does (GCC reads the source as UTF-8)
    return 'L"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def page_name(p):
    return "%s, %s, %d columns" % (p.kind.replace("+", " and "), p.theme[0], p.cols)


def make():
    lines = ["// Made by desktop/clearterm/tools/make_terminal_pages.py from clearterm/stress.py: don't edit by hand.",
             "// Each page: its text row by row, and a letter a cell for its colour (f text, b bright, d dim,",
             "// a alert; upper case = reverse video).", ""]
    entries = []
    for n, seed in enumerate(stress.TERMINAL_SEEDS):
        p = stress.make(seed)
        lines.append("static const wchar_t *const page%d_text[] = {" % n)
        for row in p.truth:
            lines.append("    %s," % cstr(row))
        lines.append("};")
        lines.append("static const char *const page%d_attr[] = {" % n)
        for r in range(p.rows):
            a = "".join(ATTR[p.colour[r][c]].upper() if p.inverse[r][c] else ATTR[p.colour[r][c]]
                        for c in range(p.cols))
            lines.append('    "%s",' % a)
        lines.append("};")
        _, fg, bg, bright, dim, alert = p.theme
        face = stress.TERMINAL_FACES[n % len(stress.TERMINAL_FACES)]
        entries.append('    {L"%s",%d,%d,%d,{%s,%s,%s,%s,%s},L"%s",page%d_text,page%d_attr},' % (
            page_name(p), seed, p.cols, p.rows, colorref(bg), colorref(fg), colorref(bright), colorref(dim),
            colorref(alert), face, n, n))
    lines += ["", "typedef struct {",
              "    const wchar_t *name;",
              "    int seed, cols, rows;",
              "    D colours[5];  // background, text, bright, dim, alert",
              "    const wchar_t *face;",
              "    const wchar_t *const *text;",
              "    const char *const *attr;",
              "} Page;", "",
              "static const Page pages[] = {"] + entries + ["};",
              "#define PAGE_COUNT ((int)(sizeof pages / sizeof pages[0]))", ""]
    return "\n".join(lines)


def main():
    text = make()
    if "--check" in sys.argv:
        with open(OUT, encoding="utf-8") as f:
            if f.read() != text:
                raise SystemExit("pages.h is out of date: run python3 tools/make_terminal_pages.py")
        print("pages.h is up to date")
        return
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("wrote", os.path.normpath(OUT), len(stress.TERMINAL_SEEDS), "pages")


if __name__ == "__main__":
    main()
