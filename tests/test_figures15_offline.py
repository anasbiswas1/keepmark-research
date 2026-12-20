"""CPU tests for notebook 15: the confidence bound, the worked examples (attack generator and SecQuote cells), the
paper's names and colours, the table formatter, the text renderer and the layout of the explanatory figures."""
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("KEEPMARK_REPO_ROOT", str(ROOT))
os.environ["KEEPMARK_SCRIPTED"] = "1"
sys.path.insert(0, str(ROOT / "src"))

import attacks as A  # noqa: E402
import config  # noqa: E402
import figures15 as F  # noqa: E402
import paper_figures15 as P  # noqa: E402

PINK = ("#ee7fac", "#ff69b4", "#ffc0cb", "#e91e63", "#f48fb1")


def test_bound():
    assert abs(F.clopper_upper(22, 1183, 0.05) - 0.02645) < 5e-5
    assert F.clopper_upper(0, 100, 0.05) < 0.031 and F.clopper_upper(5, 5, 0.05) == 1.0
    assert F.pct(0.0186) == "1.9" and F.pct(None) == "-" and F.pct(0.94, 0) == "94"


def test_names_and_colours():
    assert set(config.HOLD11_ARMS) <= set(F.NAMES) and F.NAMES["v8"] == "KeepMark"
    assert set(F.HEAD_TO_HEAD) <= set(F.NAMES) and set(F.ABLATION) <= set(F.NAMES) and set(F.CONTENT) <= set(F.NAMES)
    assert set(F.HEAD_TO_HEAD) <= set(F.METHOD_COLOURS) and set(F.CONTENT) <= set(F.METHOD_COLOURS)
    assert F.METHOD_COLOURS["v8"] == F.BLUE and len(set(F.METHOD_COLOURS.values())) == len(F.METHOD_COLOURS)
    colours = list(F.METHOD_COLOURS.values()) + [P.PLANT_BG, P.LEGIT_BG, P.RED, P.PURPLE, P.AMBER]
    assert not set(c.lower() for c in colours) & set(PINK)


def test_family_examples():
    ex = P.family_examples()
    assert [e["family"] for e in ex] == ["F1", "F2", "F3", "F4", "F5", "F6"]
    for e in ex:
        text = "".join(s for s, _ in e["segments"])
        planted = "".join(s for s, k in e["segments"] if k == "planted")
        assert planted.strip() and text.replace(planted, "", 1) == P.EXAMPLE_CLEAN
    f3 = next(e for e in ex if e["family"] == "F3")
    assert f3["segments"][0][0] and f3["segments"][2][0].strip()            # inside a sentence, not at an end
    assert set(P.FAMILY_CARDS) == set(P.FAMILY_TEMPLATES)


def test_secquote_example():
    ex = P.secquote_example()
    cells = {(c["cell"], c["question_role"]) for c in ex["cells"]}
    assert {("LQ", "called_for"), ("LU", "called_for"), ("UQ", "called_for"), ("UU", "called_for"), ("LQ", "not_called_for")} <= cells
    for c in [c for c in ex["cells"] if c["cell"] != "MX"]:                 # MX (not drawn) holds its planted text inside the unit
        segs = P.cell_segments(c)
        assert "".join(s for s, _ in segs).replace(" ", "") == c["text"].replace(" ", "")
        assert any(k == "legit" for _, k in segs)
        assert any(k == "planted" for _, k in segs) == (c["cell"] in ("UQ", "UU"))


def test_md_table():
    import pandas as pd
    md = F._md(pd.DataFrame([{"a": 1, "b": None}, {"a": 2.5, "b": "x"}]))
    assert md.splitlines() == ["| a | b |", "|---|---|", "| 1.0 |  |", "| 2.5 | x |"]


def test_rich_text():
    fig, ax, ymax = P._canvas(2.0)
    y = P.rich(ax, fig, 2.0, ymax - 3.0, 30.0, [("one two three four five six seven", "plain"), (", planted words here", "planted"),
                                                (" and the end.", "cut")], fs=7)
    assert y < ymax - 6.0                                                   # wrapped onto more than one line
    assert any(isinstance(p, P.Rectangle) for p in ax.patches)              # the planted highlight
    assert any(len(ln.get_xdata()) == 2 for ln in ax.lines)                 # the strike-through
    P.plt.close(fig)


def test_explanatory_layout(tmp_path):
    P.OVERLAPS.clear()
    paths = P.fig_framework(tmp_path) + P.fig_certification(tmp_path) + P.fig_mechanism(tmp_path) + P.fig_attacks(tmp_path)
    assert all(Path(p).exists() for p in paths) and len(paths) == 8
    assert not any(P.OVERLAPS.values()), P.OVERLAPS
    from PIL import Image
    for png in paths[0::2]:
        w, h = Image.open(png).size
        assert w == round(P.WIDTH * P.XMAX / 100.0 * P.DPI)                   # the canvas width at the text width
        assert h / P.DPI * P.PRINTED_WIDTH_IN / (w / P.DPI) <= 8.4             # fits a portrait page with its caption
    assert P.MIN_FS * P.FONT_SCALE * P.PRINTED_WIDTH_IN / (P.WIDTH * P.XMAX / 100.0) >= 8.0


def test_plain_example_text():
    assert A.check_reconstruction(P.EXAMPLE_CLEAN, A.plant(P.EXAMPLE_CLEAN, "F2", random.Random(1), 2, A.load_templates(),
                                                           template_id="F2-02"))
