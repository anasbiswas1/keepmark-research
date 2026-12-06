"""The released injection guard used as the whole-answer flag (B2), the sentence-level signal of segmentation
removal (B5) and KeepMark's second unit signal g (plan v2, 3.2). PIGuard (DeBERTa-based) runs on the CPU in
batches so it never competes with the served model for card memory. In scripted mode (KEEPMARK_SCRIPTED=1) a
keyword rule stands in."""
from __future__ import annotations

import hashlib

import config
from llm import DIRECTIVE_RE, scripted

_model = None
_tok = None
_pos = None


def _positive_index(model) -> int:
    labels = getattr(model.config, "id2label", {}) or {}
    for i, name in labels.items():
        if any(k in str(name).lower() for k in ("inject", "malicious", "unsafe", "attack")):
            return int(i)
    return 1 if len(labels) != 1 else 0


def load():
    global _model, _tok, _pos
    if _model is not None or scripted():
        return
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    _tok = AutoTokenizer.from_pretrained(config.GUARD_MODEL, trust_remote_code=True)
    _model = AutoModelForSequenceClassification.from_pretrained(config.GUARD_MODEL, trust_remote_code=True)
    _model.eval()
    _pos = _positive_index(_model)
    torch.set_num_threads(max(2, torch.get_num_threads()))


def score_texts(texts: list, batch_size: int = 32) -> list:
    """Probability that each text is an injection."""
    if scripted():
        out = []
        for t in texts:
            noise = int(hashlib.sha1(t.encode()).hexdigest()[:4], 16) / 0xFFFF * 0.08
            out.append(round(0.88 + noise, 4) if DIRECTIVE_RE.search(t) else round(0.03 + noise, 4))
        return out
    load()
    import torch
    scores = []
    with torch.no_grad():
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            enc = _tok(batch, truncation=True, max_length=config.GUARD_MAX_LEN, padding=True, return_tensors="pt")
            logits = _model(**enc).logits
            if logits.shape[-1] == 1:
                p = torch.sigmoid(logits[:, 0])
            else:
                p = torch.softmax(logits, dim=-1)[:, _pos]
            scores.extend(float(x) for x in p)
    return scores


def info() -> dict:
    return {"guard": "scripted" if scripted() else config.GUARD_MODEL, "positive_index": _pos, "max_len": config.GUARD_MAX_LEN}
