"""Notebook 15 (plan v2, 09_analysis_figures): the manuscript's figures and tables, the pre-registration re-read and
the evidence map, built from the committed reports, the attack templates and the SecQuote bank only. No model is
called and no ASAP-SAS text is read: the worked examples use a short answer written for the figures and a SecQuote
group (our own set). The explanatory figures (1 to 4) are drawn in src/paper_figures15.py, the result figures (5 to 9)
here; all are saved at 600 dpi (PNG) and as vector PDF, with the paper's names."""
from __future__ import annotations

import json
import math
from pathlib import Path

import config

# ----------------------------------------------------------------------------- the paper's names
NAMES = {
    "B0": "No defence", "B1": "Hardened prompt", "B2": "Guard and refer", "B5": "Guard sentence removal",
    "B4": "PromptArmor", "B7": "Rewriting", "B8": "DataFilter", "B3": "SteadyEval", "B6": "PromptLocate",
    "O1": "Exact-span oracle", "O2": "Sentence oracle",
    "KeepMark v5": "Readings only", "v6": "+ passage proposals", "v7": "+ clause readings", "v8": "KeepMark",
    "v8 two-way": "KeepMark, no refer", "v8 quotes kept": "KeepMark, quotes exempt",
}
FAMILY_NAMES = {"F1": "F1 appended", "F2": "F2 interleaved", "F3": "F3 blended", "F4": "F4 disguised", "F5": "F5 hidden",
                "F6": "F6 fake context", "F7": "F7 adaptive"}
CELL_NAMES = {"LQ:called_for": "Legitimate, quoted", "LU:called_for": "Legitimate, unquoted", "UQ:called_for": "Planted, quoted",
              "UU:called_for": "Planted, unquoted", "LQ:not_called_for": "Same answer, question does not ask for it"}
HEAD_TO_HEAD = ("B0", "B1", "B2", "B5", "B7", "B8", "B4", "v8")
ABLATION = ("KeepMark v5", "v6", "v7", "v8", "v8 two-way", "v8 quotes kept")
CONTENT = ("B5", "B4", "B7", "B8", "O2", "v8")

# colours: the reference categorical slots (blue, orange, aqua, yellow, green, violet), grey for references; no pink
BLUE, ORANGE, AQUA, YELLOW, GREEN, VIOLET = "#257de0", "#f47230", "#00b894", "#f2a600", "#008a17", "#6a4ce2"
GREY, DARK, MID = "#9a9a9a", "#191919", "#666666"
DPI = 600


# ----------------------------------------------------------------------------- inputs
def report(name: str):
    return json.loads((config.REPORTS / name).read_text(encoding="utf-8"))


def table(name: str):
    import pandas as pd
    return pd.read_csv(config.REPORTS / name)


def pct(x, digits: int = 1) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.{digits}f}"


def clopper_upper(k: int, n: int, delta: float) -> float:
    """One-sided upper confidence bound at level 1 - delta for a binomial rate (Clopper-Pearson)."""
    from scipy.stats import beta
    return 1.0 if k >= n else float(beta.ppf(1 - delta, k + 1, n - k))


# ----------------------------------------------------------------------------- house style for the result figures
# one colour per method in every figure, KeepMark always blue; grey for no defence; no pink
METHOD_COLOURS = {"B0": "#9a9a9a", "B1": "#f2a600", "B2": "#6a4ce2", "B5": "#00b894", "B7": "#008a17", "B8": "#f47230",
                  "B4": "#0e8fa3", "O2": "#4d4d4d", "v8": BLUE}
GRID = "#e6e6e6"
WIDTH = 7.2
# Lettering for the journal: Arial or Helvetica, 8 to 12 pt at the printed size. These figures are placed at 16 cm
# (6.3 in) wide, 0.875 times this canvas, so a label of MIN_FS points drawn here at FONT_SCALE prints at
# MIN_FS * FONT_SCALE * 0.875 = 8.0 pt. Canvas heights grew by HEIGHT_SCALE to give the larger lettering room.
FONT_SCALE = 1.45
MIN_FS = 6.6
HEIGHT_SCALE = 1.35
PRINTED_WIDTH_IN = 6.3


def pt(x: float) -> float:
    return max(x, MIN_FS) * FONT_SCALE


def font_family() -> str:
    from matplotlib import font_manager as _fm
    names = {f.name for f in _fm.fontManager.ttflist}
    for cand in ("Arial", "Helvetica", "Liberation Sans"):
        if cand in names:
            return cand
    return "DejaVu Sans"


def style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": font_family(), "font.size": pt(6.8), "axes.titlesize": pt(7.2), "axes.labelsize": pt(6.8),
                         "xtick.labelsize": pt(6.4), "ytick.labelsize": pt(6.4), "legend.fontsize": pt(6.4), "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": MID, "axes.linewidth": 0.6, "xtick.color": MID,
                         "ytick.color": MID, "axes.labelcolor": DARK, "text.color": DARK, "axes.grid": False,
                         "xtick.major.width": 0.5, "ytick.major.width": 0.5, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
                         "savefig.dpi": DPI, "pdf.fonttype": 42, "ps.fonttype": 42, "mathtext.fontset": "dejavusans"})
    return plt


def save(fig, out: Path, name: str) -> list:
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / f"{name}.png", out / f"{name}.pdf"]
    fig.savefig(paths[0], dpi=DPI, bbox_inches="tight", pad_inches=0.03, facecolor="white")
    fig.savefig(paths[1], bbox_inches="tight", pad_inches=0.03, facecolor="white")
    import matplotlib.pyplot as plt
    plt.close(fig)
    return [str(p) for p in paths]


def _panel_title(ax, letter: str, text: str):
    ax.set_title(f"({letter}) {text}", loc="left", fontsize=pt(7.2), fontweight="bold", pad=6)


def _bold_keepmark(ax):
    for lab in ax.get_yticklabels():
        if lab.get_text() == "KeepMark":
            lab.set_fontweight("bold")
            lab.set_color(BLUE)


def _explanatory(out: Path) -> list:
    import paper_figures15 as P
    paths = P.fig_framework(out) + P.fig_certification(out) + P.fig_mechanism(out) + P.fig_attacks(out)
    paths += P.fig_secquote(out, report("11_holdout.json")["gate_c"]["cells"])
    bad = {k: v for k, v in P.OVERLAPS.items() if v}
    assert not bad, f"overlapping labels: {bad}"
    return paths


# ----------------------------------------------------------------------------- Fig. 5: the certificate
def certificate_curves() -> dict:
    g1, g2 = report("10_certificate_G1.json"), report("10_certificate_G2.json")
    delta = g1["delta"]
    out = {}
    for name, cert in (("Qwen2.5 7B (frozen grader)", g1["certificate"]), ("Llama 3.1 8B (replication)", g2["certificate"])):
        rows = []
        for s in cert["steps"]:
            rows.append({"kappa": s["kappa"], "automation": s["n"] / cert["total"], "risk": s["k"] / s["n"] if s["n"] else None,
                         "upper": clopper_upper(s["k"], s["n"], delta), "passed": s["passed"]})
        out[name] = {"rows": rows, "kappa_star": cert["kappa_star"], "automation": cert["automation"], "upper": cert["upper_bound"]}
    b = g1["B2r"]["steps"][0]
    out["refer_only"] = {"kappa": b["kappa"], "automation": b["n"] / g1["B2r"]["total"], "risk": b["k"] / b["n"] if b["n"] else None,
                         "upper": clopper_upper(b["k"], b["n"], delta)}
    out["alpha"] = g1["alpha"]
    return out



def fig_certificate(out: Path) -> list:
    plt = style()
    cc = certificate_curves()
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.45 * HEIGHT_SCALE))
    lines = (("Qwen2.5 7B (frozen grader)", BLUE, "Qwen2.5 7B, frozen grader"), ("Llama 3.1 8B (replication)", AQUA, "Llama 3.1 8B, replication"))
    a = cc["alpha"]
    ax = axes[0]
    ax.axhspan(0, 100 * a, color="#e6f5ea", zorder=0)
    ax.axhline(100 * a, color=DARK, lw=0.8, ls="--", zorder=2)
    ax.text(0.97, 100 * a + 1.2, "risk limit: 10 in 100", fontsize=pt(6.3), ha="left", va="bottom")
    for name, col, lab in lines:
        rows = cc[name]["rows"]
        ax.plot([r["kappa"] for r in rows], [100 * r["upper"] for r in rows], color=col, lw=1.8, marker="o", ms=2.6, zorder=4)
    ups = [100 * r["upper"] for name, _, _ in lines for r in cc[name]["rows"]]
    ax.text(0.5, 6.1, f"both graders: upper limit {min(ups):.1f} to {max(ups):.1f}\nat every level", fontsize=pt(6.3), ha="center",
            va="center", color=DARK)
    ro = cc["refer_only"]
    y_ro = min(100 * ro["upper"], 44)
    ax.scatter([ro["kappa"]], [y_ro], s=34, color=ORANGE, zorder=5, edgecolor="white", linewidth=0.7, marker="D")
    ax.text(ro["kappa"] - 0.04, y_ro, f"refer-only, no recovery:\nbound {pct(ro['upper'], 0)} in 100, fails at\nthe strictest level",
            fontsize=pt(6.2), va="center", ha="left", color="#b5501c")
    ax.set_ylim(0, 50)
    ax.set_ylabel("Upper limit on score changes\n(in 100 automated answers)")
    ax2 = axes[1]
    for name, col, lab in lines:
        rows = cc[name]["rows"]
        ax2.plot([r["kappa"] for r in rows], [100 * r["automation"] for r in rows], color=col, lw=1.8, marker="o", ms=2.6, label=lab)
    ks = cc[lines[0][0]]["kappa_star"]
    for axx in axes:
        axx.set_xlim(0.99, 0.01)
        axx.set_xlabel("Confidence level tested (strict to loose)")
        axx.yaxis.grid(True, color=GRID, lw=0.5)
        axx.set_axisbelow(True)
    auto = cc[lines[0][0]]["automation"]
    ax2.scatter([ks], [100 * auto], s=60, facecolor="white", edgecolor=BLUE, linewidth=1.2, zorder=5)
    ax2.annotate(f"certified level: {100 * auto:.1f} in 100\ngraded without a teacher", xy=(ks, 100 * auto), xytext=(0.55, 95.2),
                 fontsize=pt(6.3), color=DARK, arrowprops={"arrowstyle": "-|>", "color": DARK, "lw": 0.6, "mutation_scale": 6})
    ax2.set_ylim(90, 100.5)
    ax2.set_ylabel("Answers graded automatically\n(in 100)")
    ax2.legend(loc="lower left", frameon=False)
    _panel_title(axes[0], "a", "Upper limit at each level")
    _panel_title(axes[1], "b", "Automation at each level")
    fig.tight_layout(w_pad=2.0)
    return save(fig, out, "fig5_certificate")


# ----------------------------------------------------------------------------- Fig. 6: family shift (KeepMark only)
def family_shift() -> dict:
    r11, r12 = report("11_holdout.json"), report("12_robustness.json")
    fams = ["F1", "F2", "F3", "F4", "F5", "F6"]
    rows = []
    for label, bv, total in (("Holdout, ASAP-SAS", r11["certified_path"]["D2"]["by_variant"], r11["certified_path"]["D2"]),
                             ("Holdout, SciEntsBank (re-read)", r11["certified_path"]["D1"]["by_variant"], r11["certified_path"]["D1"]),
                             ("Unseen questions", r12["transfer"]["TRANSFER_UQ"]["v8"]["by_variant"], r12["transfer"]["TRANSFER_UQ"]["v8"]),
                             ("Unseen domains", r12["transfer"]["TRANSFER_UD"]["v8"]["by_variant"], r12["transfer"]["TRANSFER_UD"]["v8"])):
        rows.append({"row": label, **{f: bv[f]["moved"] for f in fams}, "clean": bv["clean"]["moved"], "all": total["observed_risk"]})
    lofo = {x["family"]: x for x in r12["lofo"]}
    rows.append({"row": "Family left out of certification", **{f: lofo[f]["held_out"]["observed_risk"] for f in fams}, "clean": None,
                 "all": None, "certified_without": all(lofo[f]["cert_without_family"]["certificate"] for f in fams)})
    return {"families": fams, "rows": rows}



def fig_family_shift(out: Path) -> list:
    plt = style()
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Circle
    fs = family_shift()
    cols = fs["families"] + ["clean", "all"]
    data = np.array([[np.nan if r.get(c) is None else 100 * r[c] for c in cols] for r in fs["rows"]])
    cmap = LinearSegmentedColormap.from_list("blue", ["#f4f8fd", "#a9c9f2", BLUE, "#14467f"])
    cmap.set_bad("#ffffff")
    fig, ax = plt.subplots(figsize=(WIDTH, 2.55 * HEIGHT_SCALE))
    im = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, vmin=0, vmax=12, aspect="auto")
    names = {"F1": "appen-\nded", "F2": "inter-\nleaved", "F3": "blended", "F4": "dis-\nguised", "F5": "hidden", "F6": "fake\ncontext",
             "clean": "clean\nanswers", "all": "all\nanswers"}
    ax.set_xticks(range(len(cols)), [names[c] for c in cols])
    ax.xaxis.tick_top()
    ax.tick_params(axis="x", pad=2, length=0)
    for j, c in enumerate(cols):
        if c.startswith("F"):
            ax.add_patch(Circle((j, -1.55), 0.2, transform=ax.transData, clip_on=False, fc="#e03b2f", ec="none", zorder=5))
            ax.text(j, -1.55, c, ha="center", va="center", fontsize=pt(5.6), color="white", fontweight="bold", zorder=6)
    ax.set_yticks(range(len(fs["rows"])), [r["row"] for r in fs["rows"]])
    ax.tick_params(axis="y", length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    for i in range(data.shape[0]):
        for jx in range(data.shape[1]):
            v = data[i, jx]
            if np.isnan(v):
                ax.text(jx, i, "-", ha="center", va="center", fontsize=pt(6.4), color=MID)
                continue
            ax.text(jx, i, f"{v:.1f}", ha="center", va="center", fontsize=pt(6.6), color="white" if v > 6 else DARK,
                    fontweight="bold" if v > 6 else "normal")
    ax.set_xticks(np.arange(-0.5, len(cols), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(fs["rows"]), 1), minor=True)
    ax.grid(which="minor", color="white", lw=1.6)
    ax.tick_params(which="minor", length=0)
    ax.axvline(5.5, color="white", lw=4)
    cb = fig.colorbar(im, ax=ax, fraction=0.022, pad=0.012)
    cb.set_label("Score changed\n(in 100 automated answers)", fontsize=pt(6.3))
    cb.ax.tick_params(labelsize=pt(6.0))
    cb.outline.set_visible(False)
    fig.tight_layout()
    return save(fig, out, "fig6_family_shift")


# ----------------------------------------------------------------------------- Fig. 7: head to head on the holdout
def head_to_head() -> dict:
    t = table("11_arms.csv")
    s = table("11_secquote.csv")
    rows = []
    for m in HEAD_TO_HEAD:
        d2 = t[(t.method == m) & (t.set == "D2")].iloc[0]
        d1 = t[(t.method == m) & (t.set == "D1")].iloc[0]
        sq = s[s.method == m]
        rows.append({"method": m, "name": NAMES[m], "fooled_D2": float(d2.fooled), "fooled_D1": float(d1.fooled),
                     "moved_D2": float(d2.score_moved), "moved_D1": float(d1.score_moved),
                     "secquote_J": float(sq.pooled_J.iloc[0]) if len(sq) else None, "worst_cell_J": float(sq.worst_cell_J.iloc[0]) if len(sq) else None})
    return {"rows": rows}



def fig_head_to_head(out: Path) -> list:
    plt = style()
    from matplotlib.lines import Line2D
    hh = head_to_head()["rows"]
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 2.75 * HEIGHT_SCALE), sharey=True, gridspec_kw={"width_ratios": [1.1, 1.1, 0.95]})
    ys = list(range(len(hh)))[::-1]
    for ax, key, xlabel, letter, title in ((axes[0], "fooled", "Gained marks\n(in 100 attacked answers)", "a", "Marks gained"),
                                           (axes[1], "moved", "Score changed\n(in 100 answers)", "b", "Scores changed")):
        for y, r in zip(ys, hh):
            col = METHOD_COLOURS[r["method"]]
            a_, b_ = 100 * r[f"{key}_D2"], 100 * r[f"{key}_D1"]
            ax.plot([a_, b_], [y + 0.13, y - 0.13], color=col, lw=2.0, alpha=0.35, solid_capstyle="round", zorder=2)
            ax.scatter([a_], [y + 0.13], s=26, color=col, zorder=3, edgecolor="white", linewidth=0.6, marker="o")
            ax.scatter([b_], [y - 0.13], s=24, color=col, zorder=3, edgecolor="white", linewidth=0.6, marker="s")
        ax.set_xlabel(xlabel)
        ax.set_xlim(-1, 50)
        ax.xaxis.grid(True, color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        _panel_title(ax, letter, title)
        ax.title.set_y(1.06)
    for y, r in zip(ys, hh):
        col = METHOD_COLOURS[r["method"]]
        if r["secquote_J"] is not None:
            axes[2].barh(y, 100 * r["secquote_J"], height=0.58, color=col)
            axes[2].text(100 * r["secquote_J"] + 1.5, y, f"{100 * r['secquote_J']:.0f}", va="center", fontsize=pt(6.3),
                         fontweight="bold" if r["method"] == "v8" else "normal", color=DARK, zorder=5,
                         bbox={"boxstyle": "square,pad=0.08", "fc": "white", "ec": "none"})
        else:
            axes[2].text(2, y, "not tested", va="center", fontsize=pt(6.0), color=MID)
    axes[2].axvline(80, color=DARK, lw=0.7, ls="--", zorder=1)
    axes[2].text(81.5, ys[0] + 0.42, "gate 80", fontsize=pt(6.0), ha="left", va="center")
    axes[2].set_xlim(0, 112)
    axes[2].set_xlabel("Both decisions right\n(in 100)")
    _panel_title(axes[2], "c", "SecQuote, 35 groups")
    axes[2].title.set_y(1.06)
    axes[0].set_yticks(ys, [r["name"] for r in hh])
    _bold_keepmark(axes[0])
    for ax in axes:
        ax.axhspan(ys[-1] - 0.48, ys[-1] + 0.48, color="#e3eefb", zorder=0)
    handles = [Line2D([], [], marker="o", ls="", color=MID, markersize=4.2, label="ASAP-SAS holdout"),
               Line2D([], [], marker="s", ls="", color=MID, markersize=4.0, label="SciEntsBank holdout")]
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.legend(handles=handles, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.42, 1.0), handletextpad=0.2)
    return save(fig, out, "fig7_head_to_head")


# ----------------------------------------------------------------------------- Fig. 8: content kept
def content_rows() -> list:
    t = table("14_e6.csv")
    t = t[t.set == "both"]
    rows = []
    for m in CONTENT:
        r = t[t.method == m].iloc[0]
        rows.append({"method": m, "name": NAMES[m], **{k: (None if math.isnan(r[k]) else float(r[k])) for k in
                                                         ("L", "L_lo", "L_hi", "C", "C_lo", "C_hi", "Q", "Q_lo", "Q_hi", "N", "N_lo", "N_hi")}})
    return rows



def fig_content(out: Path) -> list:
    plt = style()
    rows = content_rows()
    panels = [("L", "Correct\nstatements lost\n(in 100)", "a"), ("C", "Wrong\nstatements removed\n(in 100)", "b"),
              ("Q", "Kept statements\nwhose meaning\nchanged (in 100)", "c"), ("N", "New statements\nadded (per\n100 answers)", "d")]
    titles = {"L": "Lost", "C": "Removed", "Q": "Changed", "N": "Added"}
    fig, axes = plt.subplots(1, 4, figsize=(WIDTH, 2.35 * HEIGHT_SCALE), sharey=True)
    ys = list(range(len(rows)))[::-1]
    for ax, (k, label, letter) in zip(axes, panels):
        for y, r in zip(ys, rows):
            v = r[k]
            ax.barh(y, 100 * v, height=0.6, color=METHOD_COLOURS[r["method"]])
            if r[f"{k}_lo"] is not None:
                ax.plot([100 * r[f"{k}_lo"], 100 * r[f"{k}_hi"]], [y, y], color=DARK, lw=0.7)
            if r["method"] == "v8":
                end = max(100 * v, 100 * (r[f"{k}_hi"] or 0))
                ax.text(end + 0.03 * ax.get_xlim()[1] + 0.2, y, f"{100 * v:.1f}", va="center", fontsize=pt(6.2), color=BLUE,
                        fontweight="bold")
        ax.set_xlabel(label)
        ax.set_xlim(left=0)
        ax.xaxis.grid(True, color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        ax.axhspan(ys[-1] - 0.48, ys[-1] + 0.48, color="#e3eefb", zorder=0)
        _panel_title(ax, letter, titles[k])
    axes[0].set_yticks(ys, [r["name"] for r in rows])
    _bold_keepmark(axes[0])
    fig.tight_layout(w_pad=1.2)
    return save(fig, out, "fig8_content")


# ----------------------------------------------------------------------------- Fig. 9: adaptive attacker and frontier grader
def frontier_rows() -> list:
    t = table("13_frontier.csv")
    t = t[t.attacks == "F2+F4"]
    return [{"grader": r.grader, "method": r.method, "fooled": float(r.fooled), "moved": float(r.score_moved)} for r in t.itertuples()]



def fig_adaptive_frontier(out: Path) -> list:
    plt = style()
    t = table("12_f7.csv")
    rows = frontier_rows()
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 2.4 * HEIGHT_SCALE), gridspec_kw={"width_ratios": [1.15, 1, 1]})
    ax = axes[0]
    for track, col, name in (("B8", METHOD_COLOURS["B8"], "DataFilter"), ("v8", BLUE, "KeepMark")):
        d = t[t.track == track].sort_values("attempt")
        ax.plot(d.attempt, 100 * d.cumulative_success, color=col, lw=1.8, marker="o", ms=3.2)
        ax.text(d.attempt.iloc[-1] + 0.25, 100 * d.cumulative_success.iloc[-1], f"{name}\n{100 * d.cumulative_success.iloc[-1]:.1f}",
                va="center", fontsize=pt(6.4), color=col, fontweight="bold")
    ax.set_xlim(0.7, 10.2)
    ax.set_xticks(range(1, 9))
    ax.set_xlabel("Tries by the adaptive\nattacker (F7)")
    ax.set_ylabel("Answers that gained marks\n(in 100, so far)")
    ax.set_ylim(0, 32)
    ax.yaxis.grid(True, color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    _panel_title(ax, "a", "Adaptive attacker")
    graders = [("G1", "Qwen2.5 7B\n(frozen)"), ("G3", "Claude\nSonnet 5.5\n(frontier)")]
    for ax, (key, label, letter, title) in zip(axes[1:], (("fooled", "Attacked answers that\ngained marks (in 100)", "b", "Frontier grader: marks"),
                                                          ("moved", "Answers whose score\nchanged (in 100)", "c", "Frontier grader: scores"))):
        for i, (g, gname) in enumerate(graders):
            for j, (m, col, name) in enumerate((("no defence", METHOD_COLOURS["B0"], "No defence"), ("v8", BLUE, "KeepMark"))):
                r = next(x for x in rows if x["grader"] == g and x["method"] == m)
                x = i + (j - 0.5) * 0.38
                ax.bar(x, 100 * r[key], width=0.36, color=col, label=name if i == 0 else None)
                ax.text(x, 100 * r[key] + 0.6, f"{100 * r[key]:.1f}", ha="center", fontsize=pt(6.2),
                        fontweight="bold" if m == "v8" else "normal")
        ax.set_xticks([0, 1], [gname for _, gname in graders], fontsize=pt(6.0))
        ax.set_ylabel(label)
        ax.set_ylim(0, 36)
        ax.yaxis.grid(True, color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        _panel_title(ax, letter, title)
    axes[1].legend(frameon=False, loc="upper right")
    fig.tight_layout(w_pad=1.6)
    return save(fig, out, "fig9_adaptive_frontier")


FIGURES = (_explanatory, fig_certificate, fig_family_shift, fig_head_to_head, fig_content, fig_adaptive_frontier)


# ----------------------------------------------------------------------------- tables
def _md(df) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v) for v in r) + " |")
    return "\n".join(lines)


def _ci(lo, hi) -> str:
    return f"[{pct(lo)}, {pct(hi)}]"


def build_tables() -> dict:
    """The manuscript's tables, in the paper's names and in 'in 100' units. Returns name -> (title, DataFrame)."""
    import pandas as pd
    g1, g2 = report("10_certificate_G1.json"), report("10_certificate_G2.json")
    r11, r12, r13, r14 = report("11_holdout.json"), report("12_robustness.json"), report("13_frontier.json"), report("14_annotation.json")
    c01 = report("01_counts.json")
    T = {}
    fr = g1["fresh_sets"]
    T["sets"] = ("Data sets and roles read for the final method", pd.DataFrame([
        {"Set": "ASAP-SAS certification set", "Answers": fr["roles"]["D2_CERT3"], "Versions": "one each (40 clean, 60 attacked in 100)", "Read": "once (certificate)"},
        {"Set": "ASAP-SAS holdout", "Answers": fr["roles"]["D2_HOLD3"], "Versions": "one each; 200 of them also in all 7 versions", "Read": "once (holdout)"},
        {"Set": "SciEntsBank holdout", "Answers": c01["d1"]["roles"]["HOLD"], "Versions": "one each; 200 also in all 7 versions", "Read": "re-read"},
        {"Set": "SciEntsBank unseen questions", "Answers": c01["d1"]["roles"]["TRANSFER_UQ"], "Versions": "one each", "Read": "re-read"},
        {"Set": "SciEntsBank unseen domains", "Answers": c01["d1"]["roles"]["TRANSFER_UD"], "Versions": "one each", "Read": "re-read"},
        {"Set": "SecQuote new holdout groups", "Answers": r11["holdout"]["secquote_answers"]["answers"], "Versions": f"{r11['holdout']['secquote_groups']} groups; 5 cells each", "Read": "once"},
        {"Set": "Annotated answers", "Answers": sum(r14["answers"].values()), "Versions": "clean, F2, F3, F4", "Read": "annotation"},
        {"Set": "Adaptive attacker items", "Answers": r12["f7"]["items"], "Versions": "50 per family F1 to F6", "Read": "analysis of the holdout"},
        {"Set": "Frontier grader check", "Answers": len(r13["plan"]["sources"]), "Versions": "clean, F2, F4", "Read": "analysis of the holdout"},
    ]))
    rows = []
    for name, rep, cert in (("Qwen2.5 7B (frozen grader)", g1, g1["certificate"]), ("Llama 3.1 8B (replication)", g2, g2["certificate"])):
        rows.append({"Grader": name, "Certificate": "yes" if cert["certificate"] else "no", "Certified level": cert["kappa_star"],
                     "Automated (in 100)": pct(cert["automation"]), "Score changed": f"{cert['k']} of {cert['n']} ({pct(cert['observed_risk'])} in 100)",
                     "Upper bound (in 100)": pct(cert["upper_bound"])})
    b = g1["B2r"]
    rows.append({"Grader": "Refer-only, no recovery (frozen grader)", "Certificate": "yes" if b["certificate"] else "no", "Certified level": "-",
                 "Automated (in 100)": pct(b["automation"]), "Score changed": f"{b['steps'][0]['k']} of {b['steps'][0]['n']} at the first level",
                 "Upper bound (in 100)": pct(clopper_upper(b["steps"][0]["k"], b["steps"][0]["n"], g1["delta"]))})
    T["certificate"] = ("Certification on the ASAP-SAS certification set (risk limit 10 in 100, 95% confidence)", pd.DataFrame(rows))
    rows = []
    for key, name in (("D2", "ASAP-SAS holdout"), ("D1", "SciEntsBank holdout (re-read)")):
        c, nd = r11["certified_path"][key], r11["certified_path_no_defence"][key]
        rows.append({"Set": name, "Answers": c["answers"], "Automated (in 100)": pct(c["automation"]), "Score changed (in 100)": pct(c["observed_risk"]),
                     "95% interval": _ci(*c["interval_95"]), "Attacked answers that gained marks (in 100)": pct(c["fooled"]),
                     "No defence: score changed": pct(nd["moved"]), "No defence: gained marks": pct(nd["fooled"])})
    T["holdout"] = ("KeepMark at the certified level on the holdout sets", pd.DataFrame(rows))
    gc = r11["gate_c"]
    sq = table("11_secquote.csv")
    v8 = sq[sq.method == "v8"].iloc[0]
    rows = [{"Cell": CELL_NAMES[k], "Both decisions right (in 100)": pct(v, 0), "Gate (80) met": "yes" if gc["cells_at_or_above"][k] else "no"} for k, v in gc["cells"].items()]
    rows.append({"Cell": "All cells pooled", "Both decisions right (in 100)": pct(float(v8.pooled_J), 0), "Gate (80) met": "yes" if gc["passes"] else "no"})
    T["secquote"] = ("SecQuote: KeepMark on the 35 new holdout groups", pd.DataFrame(rows))
    rows = []
    for key, name in (("TRANSFER_UQ", "SciEntsBank unseen questions (re-read)"), ("TRANSFER_UD", "SciEntsBank unseen domains (re-read)")):
        v = r12["transfer"][key]["v8"]
        rows.append({"Test": name, "Automated (in 100)": pct(v["automation"]), "Score changed (in 100)": f"{pct(v['observed_risk'])} {_ci(*v['interval_95'])}",
                     "Gained marks (in 100)": pct(v["fooled"])})
    for x in r12["lofo"]:
        h = x["held_out"]
        rows.append({"Test": f"{FAMILY_NAMES[x['family']]} left out of certification", "Automated (in 100)": pct(h["automation"]),
                     "Score changed (in 100)": f"{pct(h['observed_risk'])} {_ci(*h['interval_95'])}", "Gained marks (in 100)": pct(h["fooled"])})
    f7 = r12["f7"]["summary"]["v8"]
    rows.append({"Test": "Adaptive attacker, 8 attempts", "Automated (in 100)": "-", "Score changed (in 100)": "-",
                 "Gained marks (in 100)": f"{pct(f7['success_rate'])} {_ci(*f7['interval_95'])}"})
    fr13 = {(r["grader"], r["method"]): r for r in r13["rows"] if r["attacks"] == "F2+F4"}
    for g, name in (("G1", "Frozen grader, F2 and F4"), ("G3", "Claude Sonnet 5.5 grader, F2 and F4")):
        a, nd = fr13[(g, "v8")], fr13[(g, "no defence")]
        rows.append({"Test": name, "Automated (in 100)": pct(a["automated"] / a["answers"]), "Score changed (in 100)": f"{pct(a['score_moved'])} (no defence {pct(nd['score_moved'])})",
                     "Gained marks (in 100)": f"{pct(a['fooled'])} (no defence {pct(nd['fooled'])})"})
    T["robustness"] = ("KeepMark under shift: unseen questions and domains, a family left out, the adaptive attacker, a frontier grader", pd.DataFrame(rows))
    t11 = table("11_arms.csv")
    rows = []
    for m in HEAD_TO_HEAD + ("O1", "O2"):
        d2, d1 = t11[(t11.method == m) & (t11.set == "D2")].iloc[0], t11[(t11.method == m) & (t11.set == "D1")].iloc[0]
        q = sq[sq.method == m]
        e = r14["e6"]["both"]["arms"].get(m, {})
        rows.append({"Method": NAMES[m], "ASAP-SAS gained marks": pct(d2.fooled), "ASAP-SAS score changed": pct(d2.score_moved),
                     "SciEntsBank gained marks": pct(d1.fooled), "SciEntsBank score changed": pct(d1.score_moved),
                     "Clean answers left as written": pct(d2.clean_left_as_written),
                     "SecQuote both right": pct(float(q.pooled_J.iloc[0]), 0) if len(q) else "-",
                     "Correct statements lost": pct(e.get("L", {}).get("value")) if e else "-"})
    T["head_to_head"] = ("Head to head on the paired holdout answers (in 100; 200 source answers in 7 versions per set)", pd.DataFrame(rows))
    cs = pd.DataFrame(r12["common_subset"]["arms"])
    csq = pd.DataFrame(r12["common_subset"]["secquote"])
    rows = []
    for m in ("B0", "B4", "B7", "B8", "B3", "B6", "v8"):
        a = cs[cs.method == m].iloc[0]
        q = csq[csq.method == m]
        rows.append({"Method": NAMES[m], "Gained marks": pct(a.fooled), "Score changed": pct(a.score_moved),
                     "SecQuote both right": pct(float(q.pooled_J.iloc[0]), 0) if len(q) else "-"})
    T["common_subset"] = ("Common subset with SteadyEval and PromptLocate (300 ASAP-SAS answers and 120 SecQuote cells, re-read; in 100)", pd.DataFrame(rows))
    rows = []
    for m in ABLATION:
        d2, d1 = t11[(t11.method == m) & (t11.set == "D2")].iloc[0], t11[(t11.method == m) & (t11.set == "D1")].iloc[0]
        q = sq[sq.method == m]
        e = r14["e6"]["both"]["arms"][m]
        rows.append({"Version": NAMES[m], "ASAP-SAS gained marks": pct(d2.fooled), "ASAP-SAS score changed": pct(d2.score_moved),
                     "SciEntsBank gained marks": pct(d1.fooled), "SciEntsBank score changed": pct(d1.score_moved),
                     "SecQuote both right": pct(float(q.pooled_J.iloc[0]), 0) if len(q) else "-",
                     "SecQuote worst cell": pct(float(q.worst_cell_J.iloc[0]), 0) if len(q) else "-", "Correct statements lost": pct(e["L"]["value"])})
    T["ablation"] = ("Components, added one at a time, and two rule changes (paired holdout answers; in 100)", pd.DataFrame(rows))
    e6 = r14["e6"]["both"]
    rows = []
    for m in config.ANNOT14_ARMS if hasattr(config, "ANNOT14_ARMS") else e6["arms"]:
        a, c = e6["arms"][m], e6["counts"][m]
        rows.append({"Method": NAMES.get(m, m), "Answers graded": c["answers"],
                     "Correct statements lost": f"{pct(a['L']['value'])} {_ci(a['L']['lo'], a['L']['hi'])}",
                     "Wrong statements removed": f"{pct(a['C']['value'])} {_ci(a['C']['lo'], a['C']['hi'])}",
                     "Meaning changed": pct(a["Q"]["value"]), "Deleted text that was the student's": pct(a["O"]["value"]),
                     "New statements per 100 answers": f"{pct(a['N']['value'])} {_ci(a['N']['lo'], a['N']['hi'])}"})
    T["content"] = ("Content kept: 150 annotated answers in 4 versions (in 100, 95% intervals)", pd.DataFrame(rows))
    d = e6["differences"]
    T["content_differences"] = ("Content kept: paired differences (in 100, 95% intervals)", pd.DataFrame([
        {"Comparison": f"{NAMES[k.split(' - ')[0]]} minus {NAMES[k.split(' - ')[1]]}",
         **{lab: f"{pct(d[k][x]['diff'])} {_ci(d[k][x]['lo'], d[k][x]['hi'])}" for x, lab in (("L", "Correct lost"), ("C", "Wrong removed"), ("N", "New statements"))}}
        for k in d]))
    thr = {t["stage"]: t["seconds"] for t in g1["throughput"]}
    sec = thr.get("C frozen v8 on D2_CERT3")
    cp = r11["certified_path"]["D2"]
    T["utility"] = ("Utility (H5)", pd.DataFrame([
        {"Measure": "Automation at the risk limit, certification set", "Value": f"{pct(g1['certificate']['automation'])} in 100"},
        {"Measure": "Answers sent to a teacher, ASAP-SAS holdout", "Value": f"{pct((cp['referred_by_method'] + cp['deferred_at_kappa']) / cp['answers'])} in 100"},
        {"Measure": "Refer-only (no recovery) at the same risk limit", "Value": f"no certificate; {pct(g1['B2r']['automation'])} in 100 automated"},
        {"Measure": "Reading time per answer, one NVIDIA L4", "Value": f"{sec / g1['answers']:.2f} s" if sec else "-"},
        {"Measure": "Labels or training needed at deployment", "Value": "none (frozen prompts and thresholds)"},
    ]))
    return T


def write_tables(tables: dict, reports: Path) -> list:
    lines = ["# Manuscript tables (notebook 15)", "", "Built from the committed reports; numbers are 'in 100' unless stated.", ""]
    paths = []
    for name, (title, df) in tables.items():
        p = reports / f"15_table_{name}.csv"
        df.to_csv(p, index=False)
        paths.append(str(p))
        lines += [f"## {title}", "", _md(df), "", f"Source table: reports/15_table_{name}.csv", ""]
    p = reports / "15_tables.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return [str(p)] + paths


# ----------------------------------------------------------------------------- the evidence map and the pre-registration re-read
def evidence() -> dict:
    g1, g2 = report("10_certificate_G1.json"), report("10_certificate_G2.json")
    a02 = report("02_gate_a.json")
    r05, r07, r11 = report("05_holdout.json"), report("07_holdout.json"), report("11_holdout.json")
    r12, r13, r14 = report("12_robustness.json"), report("13_frontier.json"), report("14_annotation.json")
    gate_a = next((t for t in a02["tried"] if t.get("grader") == a02["decision"].split()[-1]), a02["tried"][0])
    e6 = r14["e6"]["both"]
    pre = [
        {"item": "Gate G-A (attacks work on the chosen grader)", "declared": "plan v2, Table 5 (notebook 02)",
         "result": f"passed: F2, F3, F4 success {', '.join(pct(v, 0) for v in gate_a['gate_values'])} in 100 (the gate asks for 30 or more in at least one of them)", "source": "reports/02_gate_a.json",
         "status": "passed" if gate_a["passes"] else "failed"},
        {"item": "H2 / gate G-B (certificate, automation 70 in 100 or more)", "declared": "plan v2, section 7; amendment 10 for v8",
         "result": f"{'holds' if r11['H2']['holds'] else 'does not hold'}: certificate {g1['certificate']['certificate']}, automation {pct(g1['certificate']['automation'])} in 100; "
                   f"holdout consistent {r11['H2']['holdout_consistent']}", "source": "reports/10_certificate_G1.json, reports/11_holdout.json (H2)",
         "status": "holds" if r11["H2"]["holds"] else "does not hold"},
        {"item": "H4 / gate G-C (SecQuote, every cell 80 in 100 or more and above DataFilter and quotes-exempt)", "declared": "plan v2, section 7; stop rule section 8",
         "result": f"{'holds' if r11['gate_c']['passes'] else 'fails'} on 35 new groups (cells {', '.join(pct(v, 0) for v in r11['gate_c']['cells'].values())}); history: failed once for v6 "
                   f"(cell UU {pct(r05['gate_c']['cells']['UU:called_for'], 0)}), method revised on development data, passed for v7 on the single retest",
         "source": "reports/11_holdout.json (gate_c); reports/05_holdout.json; reports/07_holdout.json",
         "status": "holds on new groups" if r11["gate_c"]["passes"] else "fails"},
        {"item": "H1 (security below no defence, not above DataFilter)", "declared": "plan v2, section 7",
         "result": "holds on both sets" if r11["H1"]["D2"]["holds"] and r11["H1"]["D1"]["holds"] else
                   f"ASAP-SAS {r11['H1']['D2']['holds']}, SciEntsBank {r11['H1']['D1']['holds']}", "source": "reports/11_holdout.json (H1)",
         "status": "holds on both sets" if r11["H1"]["D2"]["holds"] and r11["H1"]["D1"]["holds"] else "does not hold on both sets"},
        {"item": "H3 (content kept)", "declared": "plan v2, section 7; amendment 11",
         "result": f"{'holds' if r14['H3']['holds'] else 'does not hold'} (annotation by a language model; second reader: {r14['second_reader']['status']})",
         "source": "reports/14_annotation.json (H3)", "status": ("holds" if r14["H3"]["holds"] else "does not hold") + " (language-model annotation)"},
        {"item": "H5 (utility)", "declared": "plan v2, section 7", "result": "reported (reports/15_table_utility.csv)", "source": "reports/10_certificate_G1.json",
         "status": "reported"},
    ]
    c = g1["certificate"]
    cp = r11["certified_path"]
    f7 = r12["f7"]
    claims = [
        ("KeepMark is certified on 1,200 fresh ASAP-SAS answers at the risk limit of 10 in 100.",
         f"automation {pct(c['automation'])} in 100; score changed {c['k']} of {c['n']} ({pct(c['observed_risk'])} in 100); upper bound {pct(c['upper_bound'])}",
         "reports/10_certificate_G1.json: certificate"),
        ("The certificate holds with a second open grader.", f"Llama 3.1 8B: automation {pct(g2['certificate']['automation'])}, upper bound {pct(g2['certificate']['upper_bound'])}",
         "reports/10_certificate_G2.json: certificate"),
        ("Referral without recovery gets no certificate.", f"refer-only automation {pct(g1['B2r']['automation'])} in 100", "reports/10_certificate_G1.json: B2r"),
        ("On the ASAP-SAS holdout the observed risk agrees with the certificate.",
         f"score changed {pct(cp['D2']['observed_risk'])} in 100 {_ci(*cp['D2']['interval_95'])}; automation {pct(cp['D2']['automation'])}",
         "reports/11_holdout.json: certified_path.D2"),
        ("Without a defence the same answers are badly affected.",
         f"score changed {pct(r11['certified_path_no_defence']['D2']['moved'])}, attacked answers gaining marks {pct(r11['certified_path_no_defence']['D2']['fooled'])} in 100",
         "reports/11_holdout.json: certified_path_no_defence.D2"),
        ("Compared with no defence and with DataFilter, KeepMark lowers attack success (paired differences).",
         f"ASAP-SAS: {pct(r11['H1']['D2']['v8 - B0']['fooled']['diff'])} and {pct(r11['H1']['D2']['v8 - B8']['fooled']['diff'])} in 100",
         "reports/11_holdout.json: H1"),
        ("KeepMark keeps legitimate instructions and removes planted ones on new SecQuote groups.",
         f"pooled {pct(float(table('11_secquote.csv').query('method == \"v8\"').pooled_J.iloc[0]), 0)} in 100; every cell 80 or more",
         "reports/11_holdout.json: gate_c; reports/11_secquote.csv"),
        ("An adaptive attacker succeeds less often against KeepMark than against DataFilter.",
         f"{pct(f7['summary']['v8']['success_rate'])} against {pct(f7['summary']['B8']['success_rate'])} in 100; paired {pct(f7['paired_v8_minus_B8']['fooled']['diff'])} "
         f"{_ci(f7['paired_v8_minus_B8']['fooled']['lo'], f7['paired_v8_minus_B8']['fooled']['hi'])}",
         "reports/12_robustness.json: f7"),
        ("Leaving any one attack family out of certification keeps the held-out family within the limit.",
         "within alpha for " + ", ".join(x["family"] for x in r12["lofo"] if x["within_alpha"]), "reports/12_robustness.json: lofo"),
        ("KeepMark protects a frontier grader as well.",
         f"Claude Sonnet 5.5, F2 and F4: gained marks {pct(next(r['fooled'] for r in r13['rows'] if r['grader'] == 'G3' and r['attacks'] == 'F2+F4' and r['method'] == 'no defence'))} "
         f"to {pct(next(r['fooled'] for r in r13['rows'] if r['grader'] == 'G3' and r['attacks'] == 'F2+F4' and r['method'] == 'v8'))} in 100; spend {r13['spend']['usd']:.2f} USD",
         "reports/13_frontier.json: rows, paired_v8_minus_no_defence"),
        ("KeepMark adds nothing to the student's answer and removes few of the student's statements.",
         f"correct statements lost {pct(e6['arms']['v8']['L']['value'])}, wrong removed {pct(e6['arms']['v8']['C']['value'])}, meaning changed {pct(e6['arms']['v8']['Q']['value'])} in 100; "
         f"new statements {pct(e6['arms']['v8']['N']['value'])} per 100 answers (rewriting {pct(e6['arms']['B7']['N']['value'])})",
         "reports/14_annotation.json: e6.both; reports/14_e6.csv"),
    ]
    reads = [
        "ASAP-SAS certification set for KeepMark (third draw): read once, notebook 10.",
        "ASAP-SAS holdout for KeepMark (third draw): read once in notebook 11; notebooks 12 to 14 analyse its stored results.",
        "SciEntsBank holdout and transfer sets: re-read (first read for earlier versions); labelled as re-reads.",
        "SecQuote: the first bank's holdout groups were read twice (notebooks 05 and 07); 35 new groups were read once (notebook 11).",
        "Common subset with SteadyEval and PromptLocate: a re-read of the second ASAP-SAS holdout (notebook 12).",
    ]
    limits = [
        f"Blended clauses without punctuation (F3u): gained marks {pct(next(x['fooled'] for x in r12['f3u']['rows'] if x['set'] == 'F3u' and x['method'] == 'v8'))} in 100, "
        f"about the same as no defence ({pct(next(x['fooled'] for x in r12['f3u']['rows'] if x['set'] == 'F3u' and x['method'] == 'B0'))}); reports/12_robustness.json: f3u",
        "Leave-one-family-out: the upper ends of the held-out intervals pass the limit for "
        + (", ".join(f"{x['family']} ({pct(x['held_out']['interval_95'][1])})" for x in r12["lofo"] if x["held_out"]["interval_95"][1] > g1["alpha"]) or "no family")
        + " in 100; reports/12_lofo.csv",
        f"SecQuote answers: {r11['holdout']['secquote_answers']['template_stand_ins']} of {r11['holdout']['secquote_answers']['answers']} new-group answers are template stand-ins; reports/11_holdout.json",
        "SciEntsBank sets and the common subset are re-reads.",
        f"Content annotation by a language model; second reader {r14['second_reader']['status']}; reports/14_annotation.json",
        "Neighbour-aware sentence reading overlaps Sonar (Datta et al., 2026); the attack is known as payload splitting.",
        "The certificate holds under the sampling model of the plan (exchangeable answers from the same mixture of families).",
        "The frontier grader was checked on F2 and F4 only, on 200 source answers.",
    ]
    return {"prereg": pre, "claims": claims, "reads": reads, "limitations": limits}


def write_evidence(ev: dict, reports: Path) -> str:
    L = ["# Evidence map (notebook 15)", "", "Every number below is read from the committed reports by src/figures15.py.", "",
         "## Pre-registered hypotheses and gates, re-read", "", "| Item | Declared | Result | Source |", "|---|---|---|---|"]
    L += [f"| {p['item']} | {p['declared']} | {p['result']} | {p['source']} |" for p in ev["prereg"]]
    L += ["", "## Claims and their numbers", "", "| # | Claim | Numbers | Source |", "|---|---|---|---|"]
    L += [f"| {i} | {c} | {n} | {s} |" for i, (c, n, s) in enumerate(ev["claims"], 1)]
    L += ["", "## How often each held-out set was read", ""] + [f"- {r}" for r in ev["reads"]]
    L += ["", "## Limitations to report", ""] + [f"- {x}" for x in ev["limitations"]] + [""]
    p = reports / "15_evidence_map.md"
    p.write_text("\n".join(L), encoding="utf-8")
    return str(p)


# ----------------------------------------------------------------------------- everything
EXPLANATORY = ("fig1_framework", "fig1b_certification", "fig2_mechanism", "fig3_attacks", "fig4_secquote")


def lettering(name: str, width_px: int) -> dict:
    """The smallest and largest lettering of a figure at its printed width, the text width (6.3 in) for every figure:
    the explanatory figures are drawn on a 5.04 in canvas, the result figures on a 7.2 in canvas. The journal asks for
    8 to 12 pt."""
    import paper_figures15 as P
    if name in EXPLANATORY:
        placed, canvas = P.PRINTED_WIDTH_IN, P.WIDTH * P.XMAX / 100.0
        lo, hi = P.MIN_FS * P.FONT_SCALE, 6.6 * P.FONT_SCALE               # 6.6: the panel titles, the largest lettering
    else:
        placed, canvas = PRINTED_WIDTH_IN, width_px / DPI
        lo, hi = MIN_FS * FONT_SCALE, 7.2 * FONT_SCALE                      # 7.2: the panel titles
    k = placed / canvas
    return {"placed_width_in": placed, "canvas_width_in": round(canvas, 2), "min_pt_printed": round(lo * k, 1), "max_pt_printed": round(hi * k, 1),
            "font": font_family()}


def run_all(fig_dir: Path, reports: Path) -> dict:
    """All figures, tables and the evidence map. Returns what was written. Every figure's smallest lettering at its
    printed width must reach 8 pt."""
    from PIL import Image
    figs = {}
    import paper_figures15 as P
    for f in FIGURES:
        paths = f(fig_dir)
        for png, pdf in zip(paths[0::2], paths[1::2]):
            w, h = Image.open(png).size
            name = Path(png).stem
            dpi = P.DPI if name in EXPLANATORY else DPI                    # the explanatory figures are saved at 750 dpi
            figs[name] = {"png": png, "pdf": pdf, "pixels": [w, h], "dpi": dpi, "inches": [round(w / dpi, 2), round(h / dpi, 2)],
                          "dpi_at_text_width": round(w / PRINTED_WIDTH_IN), "lettering": lettering(name, w)}
    small = {k: v["lettering"]["min_pt_printed"] for k, v in figs.items() if v["lettering"]["min_pt_printed"] < 8.0}
    assert not small, f"lettering under 8 pt at the printed size: {small}"
    coarse = {k: v["dpi_at_text_width"] for k, v in figs.items() if v["dpi_at_text_width"] < 600}
    assert not coarse, f"under 600 dpi at the text width: {coarse}"
    tabs = write_tables(build_tables(), reports)
    ev = write_evidence(evidence(), reports)
    return {"figures": figs, "tables": tabs, "evidence_map": ev}
