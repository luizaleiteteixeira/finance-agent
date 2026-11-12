"""Retrieval of my own past answers (RAG), to categorize stores the app has never seen.

Memory rules only fire on the exact same store. A new store ("PADARIA SAO JORGE") still goes to the AI with
no idea of how I file that kind of place. Here every transaction I have decided is embedded once; for each new
transaction the code retrieves my few most similar past answers (cosine similarity, above a fixed floor), and
they go to the categorizer as examples of my conventions. The AI still decides; the code only chooses which of
my answers to show it, and similar is not the same: the prompt says so.

Evaluated in evals/eval_retrieval.py (E11) before switching it on.
"""

import math

EMBED_MODEL = "text-embedding-3-small"
K = 3
MIN_SIMILARITY = 0.40   # fixed before the evaluation: unrelated stores score ~0.25, the same kind ~0.5


def text(t):
    return " ".join(f"{t.get('description', '')} {t.get('memo', '') or ''}".split())[:200]


def embed(texts, client):
    """Vectors (unit length) and the cost."""
    from agent.common import cost_usd
    out, tokens = [], 0
    for k in range(0, len(texts), 1000):
        r = client.embeddings.create(model=EMBED_MODEL, input=[x or "-" for x in texts[k:k + 1000]])
        tokens += r.usage.total_tokens
        for d in r.data:
            n = math.sqrt(sum(x * x for x in d.embedding)) or 1.0
            out.append([x / n for x in d.embedding])
    return out, cost_usd(EMBED_MODEL, {"input_uncached": tokens})


def similar_answers(new, past, client, k=K, floor=MIN_SIMILARITY):
    """new: transactions to categorize; past: [(transaction, category I chose)].
    Returns ({txn_id: [{description, category, similarity}]}, cost)."""
    if not new or not past:
        return {}, 0.0
    # one example per store text: ten identical answers say no more than one
    seen, uniq = set(), []
    for t, cat in past:
        key = (text(t).upper(), cat)
        if key not in seen:
            seen.add(key)
            uniq.append((t, cat))
    vecs, cost = embed([text(t) for t, _ in uniq] + [text(t) for t in new], client)
    pv, nv = vecs[:len(uniq)], vecs[len(uniq):]
    out = {}
    for t, v in zip(new, nv):
        scored = sorted(((sum(a * b for a, b in zip(v, p)), i) for i, p in enumerate(pv)), reverse=True)
        hits = [{"description": text(uniq[i][0])[:80], "category": uniq[i][1], "similarity": round(s, 2)}
                for s, i in scored[:k] if s >= floor]
        if hits:
            out[t["txn_id"]] = hits
    return out, cost
