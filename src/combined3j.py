"""Notebook 03j: the combined method chosen in notebook 03i, graded on DEV. PromptArmor's passages are proposals; a
proposal is cut only when the directive or contains reading of a sentence it touches is at the delete threshold or
more; KeepMark v5's own cuts and referrals stay. Grading, the same risk control as notebook 03h, paired intervals against
PromptArmor alone and KeepMark v5, and the declared test (config.HYBRID_FREEZE) for replacing v5."""
from __future__ import annotations

import hybrid3i as H


def with_deletion(texts: dict, docs: list) -> dict:
    """The deletion confidence recomputed from everything cut (KeepMark's cuts and the confirmed proposals), with the
    formula KeepMark uses (keepmark.confidence_features)."""
    out = {}
    for d in docs:
        t = texts[d["id"]]
        if not t.get("pa_confirmed"):
            out[d["id"]] = t
            continue
        cut = len(t["removed"])
        own = max(1, len(d["text"]))
        f = dict(t["features"])
        f["deletion"] = round(1.0 - min(1.0, 0.5 * cut / own + 0.5 * cut / 400.0), 4)
        f["deleted_chars"] = cut
        out[d["id"]] = dict(t, features=f)
    return out


def combined(docs: dict, asm: dict, km_texts: dict, pa: dict, verifier: str, c3: dict, c4: dict, td: float) -> tuple:
    texts, counts = {}, {}
    for k in docs:
        t, c = H.hybrid_texts(docs[k], asm[k], km_texts[k], pa[k], verifier, c3, c4, td)
        texts[k], counts[k] = with_deletion(t, docs[k]), c
    return texts, counts


def freeze_test(comb: dict, v5: dict) -> dict:
    """config.HYBRID_FREEZE: the combined method replaces KeepMark v5 when, on D2 DEV, neither its fooled rate nor its
    score-moved rate is higher than v5's."""
    checks = {"fooled no higher": comb["fooled"] <= v5["fooled"], "score moved no higher": comb["moved"] <= v5["moved"]}
    return {"replaces_v5": all(checks.values()), "checks": checks}
