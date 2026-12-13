"""Analyses for the revision of paper 2, on the saved results only (no LLM calls, no training).

1. Question clusters. The five CV splits are drawn independently (random_state 0-4), so the same (head, relation)
   query can be held out, and asked, in several splits. Questions are grouped by (head, relation) and every interval
   is computed with a cluster bootstrap that resamples these groups; the question-level bootstrap of the first
   version is kept for comparison.
2. Leakage checks for Part A (facts missing from the graph). A question is flagged when
   - tuning:    one of its held-out triples is in the validation set of split 0, on which the RotatE hyperparameters
                were tuned (train_kge.py stage_hpo);
   - shortcut:  the split's training triples link the same two entities by another relation, in either direction
                (h, r', t) or (t, r', h), the test leakage known from benchmark graphs [Akrami et al. 2020];
   - entailed:  the facts left in the graph (training + validation triples of the split) entail a gold answer by the
                sound rules of the companion study, including PART_OF transitivity;
   - exposed:   a claim left in the graph that touches the head names a gold entity, as its other entity or in its
                statement text, so the answer could reach the model's context (an upper bound: retrieval keeps only
                the 30 most similar claims).
   The headline numbers are recomputed on the questions that no check flags. The LLM-alone condition is a separate
   source of leakage (pre-training knowledge) and is reported by relation.
Writes kg/out/graphrag/revision_checks.json.
Usage: .venv/Scripts/python kg/scripts/graphrag_revision.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[2]
GR = ROOT / "kg" / "out" / "graphrag"
CONDS = ("none", "kg", "kg+kge", "kge@1", "kge-pick", "oracle")
N_BOOT = 5000


# ----------------------------------------------------------------------------- statistics
def hit(x):
    return float(bool(x["gold_named"]))


def n_unsupported(x):
    return float(len(x["unsupported"]))


def micro_precision(xs):
    named = sum(len(x["named"]) for x in xs)
    return 1 - sum(len(x["unsupported"]) for x in xs) / max(1, named)


def boot(rows, stat, groups=None, n_boot=N_BOOT, seed=0):
    """95% percentile interval of stat(rows) over resamples of single rows (groups=None) or of whole groups (a list
    of row-index lists, the cluster bootstrap)."""
    rng = np.random.default_rng(seed)
    units = groups if groups is not None else [[i] for i in range(len(rows))]
    vals = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(units), len(units))
        vals.append(stat([rows[i] for u in pick for i in units[u]]))
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def paired(rows, a, b, metric, groups=None):
    diff = lambda xs: float(np.mean([metric(x[a]) - metric(x[b]) for x in xs]))   # noqa: E731
    return dict(mean=diff(rows), ci_question=boot(rows, diff), ci_cluster=boot(rows, diff, groups))


# ----------------------------------------------------------------------------- data
def load():
    R = json.loads((GR / "qa_results.json").read_text(encoding="utf8"))
    S = json.loads((GR / "qa_scores.json").read_text(encoding="utf8"))
    H = json.loads((GR / "heldout_predictions.json").read_text(encoding="utf8"))
    rows, items = S["rows"]["A"], {(int(it["split"]), it["head"], it["relation"]): it for it in H["items"]}
    out = []
    for qa, sc in zip(R["A"], rows):
        assert (qa["head"], qa["relation"]) == (sc["head"], sc["relation"])
        out.append(dict(sc, split=int(qa["split"]), item=items[(int(qa["split"]), qa["head"], qa["relation"])]))
    return out


def leakage_flags(rows):
    import build_kg
    import graphrag as G
    import torch
    import train_kge as T
    from graphrag_eval import mentions
    kg = T.KG()
    E, Rl = kg.id_to_entity, kg.id_to_relation
    lab = lambda m: {(E[h], Rl[r], E[t]) for h, r, t in m.tolist()}   # noqa: E731
    m = build_kg.build()
    forms = {e["id"]: G.surface_forms(e) for e in m["base_entities"] + m["entities"]}
    claims = m["base_claims"] + m["claims"]
    _, tune_valid, _ = kg.split(0)
    tuning = lab(tune_valid)
    per_split = {}
    for s in sorted({r["split"] for r in rows}):
        train, valid, test = kg.split(s)
        known = lab(train) | lab(valid)
        ent = {(h, r, t) for h, r, t in lab(T.materialize(kg, torch.cat([train, valid])))}
        up = collections.defaultdict(set)
        for h, r, t in known:
            if r == "PART_OF":
                up[h].add(t)
        held = lab(test) | {tuple(x) for it in (r["item"] for r in rows if r["split"] == s) for x in it["test_triples"]}
        kept = [c for c in claims if (c["subject_uri"].split(":")[-1], c["predicate"],
                                      c["object_uri"].split(":")[-1]) not in held]
        per_split[s] = dict(train=lab(train), known=known, entailed=ent, up=up, kept=kept)
    flags = []
    for r in rows:
        P, h, rel, gold = per_split[r["split"]], r["head"], r["relation"], set(r["item"]["gold"])
        trip = [tuple(x) for x in r["item"]["test_triples"]]

        def ancestors(x):
            seen, stack = set(), [x]
            while stack:
                for y in P["up"].get(stack.pop(), ()):
                    if y not in seen:
                        seen.add(y)
                        stack.append(y)
            return seen
        shortcut = any((a, r2, b) in P["train"] or (b, r2, a) in P["train"]
                       for a, rr, b in trip for r2 in kg.relation_to_id if r2 != rr) or \
            any((b, rr, a) in P["train"] for a, rr, b in trip)
        entailed = any((h, rel, g) in P["entailed"] for g in gold) or (rel == "PART_OF" and bool(gold & ancestors(h)))
        exposed = False
        for c in P["kept"]:
            sub, obj = c["subject_uri"].split(":")[-1], c["object_uri"].split(":")[-1]
            if h not in (sub, obj):
                continue
            other = obj if sub == h else sub
            if other in gold or mentions(c.get("statement", ""), [g for g in gold if g in forms], forms):
                exposed = True
                break
        flags.append(dict(tuning=any(t in tuning for t in trip), shortcut=shortcut, entailed=entailed,
                          exposed=exposed))
    return flags


# ----------------------------------------------------------------------------- report
def summarize(rows, idx, groups_of):
    sub = [rows[i] for i in idx]
    groups = groups_of(idx)
    out = dict(n=len(sub), clusters=len(groups))
    for c in CONDS:
        out[c] = dict(hit=float(np.mean([hit(x[c]) for x in sub])) if sub else None,
                      precision=micro_precision([x[c] for x in sub]) if sub else None)
    preds = [x["item"]["predictions"] for x in sub]
    gold = [set(x["item"]["gold"]) for x in sub]
    out["predictor_top1"] = float(np.mean([bool(p) and p[0]["tail"] in g for p, g in zip(preds, gold)])) if sub else None
    out["predictor_top5"] = float(np.mean([bool(g & {q["tail"] for q in p}) for p, g in zip(preds, gold)])) if sub else None
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = load()
    keys = [(r["head"], r["relation"]) for r in rows]

    def groups_of(idx):
        g = collections.defaultdict(list)
        for j, i in enumerate(idx):
            g[keys[i]].append(j)
        return list(g.values())
    all_idx = list(range(len(rows)))
    groups = groups_of(all_idx)
    sizes = collections.Counter(len(g) for g in groups)
    res = dict(n_questions=len(rows), n_distinct=len(groups), cluster_sizes={str(k): v for k, v in sorted(sizes.items())},
               n_repeated_questions=sum(len(g) for g in groups if len(g) > 1))
    res["conditions"] = {c: dict(hit=float(np.mean([hit(x[c]) for x in rows])),
                                 hit_ci_question=boot([x[c] for x in rows], lambda xs: float(np.mean([hit(y) for y in xs]))),
                                 hit_ci_cluster=boot([x[c] for x in rows], lambda xs: float(np.mean([hit(y) for y in xs])),
                                                     groups),
                                 precision=micro_precision([x[c] for x in rows]),
                                 precision_ci_question=boot([x[c] for x in rows], micro_precision),
                                 precision_ci_cluster=boot([x[c] for x in rows], micro_precision, groups))
                         for c in CONDS}
    res["paired"] = {f"{a} - {b} ({name})": paired(rows, a, b, f, groups)
                     for a, b in (("kge@1", "kg+kge"), ("kge-pick", "kg+kge"), ("kg+kge", "kg"), ("kge@1", "kg"))
                     for name, f in (("hit", hit), ("unsupported", n_unsupported))}
    for a, b in (("kge@1", "kg+kge"), ("kg+kge", "kg"), ("kge@1", "kg")):   # difference in pooled (micro) precision
        diff = lambda xs, a=a, b=b: micro_precision([x[a] for x in xs]) - micro_precision([x[b] for x in xs])  # noqa: E731
        res["paired"][f"{a} - {b} (precision)"] = dict(mean=diff(rows), ci_question=boot(rows, diff),
                                                       ci_cluster=boot(rows, diff, groups))
    by_rel = collections.defaultdict(list)
    for i, r in enumerate(rows):
        by_rel["PART_OF" if r["relation"] == "PART_OF" else "other"].append(i)
    res["by_relation_group"] = {k: summarize(rows, v, groups_of) for k, v in by_rel.items()}
    flags = leakage_flags(rows)
    res["leakage"] = {k: dict(n=sum(f[k] for f in flags)) for k in ("tuning", "shortcut", "entailed", "exposed")}
    for k in res["leakage"]:
        res["leakage"][k]["flagged"] = summarize(rows, [i for i in all_idx if flags[i][k]], groups_of)
        res["leakage"][k]["clean"] = summarize(rows, [i for i in all_idx if not flags[i][k]], groups_of)
    clean = [i for i in all_idx if not any(flags[i].values())]
    res["leakage"]["any"] = dict(n=len(all_idx) - len(clean), clean=summarize(rows, clean, groups_of))
    cr = [rows[i] for i in clean]
    cg = groups_of(clean)
    res["leakage"]["any"]["clean_paired"] = {
        f"{a} - {b} (hit)": paired(cr, a, b, hit, cg) for a, b in (("kg+kge", "kg"), ("kge@1", "kg"), ("kge@1", "kg+kge"))}
    res["leakage"]["any"]["clean_paired"]["kge@1 - kg+kge (unsupported)"] = paired(cr, "kge@1", "kg+kge", n_unsupported,
                                                                                    cg)
    res["all"] = summarize(rows, all_idx, groups_of)
    res["flags"] = [dict(split=r["split"], head=r["head"], relation=r["relation"], **f) for r, f in zip(rows, flags)]
    (GR / "revision_checks.json").write_text(json.dumps(res, indent=1), encoding="utf8")
    print(json.dumps({k: v for k, v in res.items() if k != "flags"}, indent=1))


if __name__ == "__main__":
    main()
