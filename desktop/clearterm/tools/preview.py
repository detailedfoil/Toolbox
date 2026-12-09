"""Renders the synthetic test terminal screens through ClearTerm and saves before / after pictures.

    python3 tools/preview.py OUTDIR [theme]
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import synth_terminal as st  # noqa: E402
from clearterm.pipeline import Pipeline  # noqa: E402
from clearterm.render import Style  # noqa: E402


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "preview"
    theme_name = sys.argv[2] if len(sys.argv) > 2 else None
    os.makedirs(out, exist_ok=True)
    pipe = Pipeline(Style(theme_name) if theme_name else Style())
    for i in range(len(st.SCREENS)):
        src = st.draw(i)
        img = pipe.process(np.asarray(src.convert("RGB")))
        img.save(os.path.join(out, "after-%d.png" % (i + 1)))
        both = Image.new("RGB", (src.width * 2 + 12, src.height), (40, 40, 40))
        both.paste(src, (0, 0))
        both.paste(img, (src.width + 12, 0))
        both.save(os.path.join(out, "compare-%d.png" % (i + 1)))
        print("screen", i + 1, "%.0f ms" % (pipe.last_ms))


if __name__ == "__main__":
    main()
