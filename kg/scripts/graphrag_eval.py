"""Evaluate GraphRAG on the VSD graph, including whether KG completion helps.

Stage `predict` (GPU, PyTorch): for each CV split, train the chosen KGE configuration on that split's
training data and store its top-k predicted tails for every held-out (head, relation) query.
Stage `qa` (Ollama): run the QA experiments and score answers by gold-entity mention.

  A  held-out facts:  none | kg (split's training facts only, no text) | kg+kge (plus top-k predicted
     links as HYPOTHESES) | oracle (all facts). Text chunks are off so they cannot leak held-out facts.
  B  facts in the graph: none | vector (text chunks) | graph (claims + chunks).

Usage:
  .venv/Scripts/python kg/scripts/graphrag_eval.py --stage predict --config kg/out/kge/best_config.json
  .venv/Scripts/python kg/scripts/graphrag_eval.py --stage qa [--resume]
  .venv/Scripts/python kg/scripts/graphrag_eval.py --stage qa-variants   (limited-hypothesis variants of kg+kge)
  .venv/Scripts/python kg/scripts/graphrag_eval.py --stage score     (precision-aware scoring, no LLM calls)
"""
from __future__ import annotations

import argparse
import collections
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "graphrag"
K_PRED = 5

TEMPLATES = {
    "REPORTED_IN": "In which places has {h} been reported?",
    "PRESENT_IN": "In which countries or regions has {h} been recorded as present?",
    "HAS_HOST": "Which plants are recorded as hosts of {h}?",
    "AFFECTS": "Which host plants are affected by {h}?",
    "HAS_SYMPTOM": "What symptoms are reported for {h}?",
    "CAUSED_BY": "Which organism causes {h}?",
    "ASSOCIATED_WITH_ORGANISM": "Which organisms are associated with {h}?",
    "DETECTS": "Which organisms has {h} been used to detect?",
    "COLONIZES": "Which plant tissues or parts does {h} colonize?",
    "CAN_CARRY": "Which pathogens can {h} carry?",
    "SHOWED_RESISTANCE_TO": "Which diseases has {h} shown resistance to?",
    "RECOMMENDED_FOR": "For which diseases is {h} recommended?",
    "REDUCED_INCIDENCE_OF": "The incidence of which diseases was reduced by {h}?",
    "REDUCED_SEVERITY_OF": "The severity of which diseases was reduced by {h}?",
    "PATHWAY_FOR": "Which organisms can spread through {h}?",
    "PART_OF": "Which larger administrative unit or region contains {h}?",
}
HEDGE = re.compile(r"hypothes|predict|unverified|not (yet )?(been )?(verified|confirmed|established)|possibl|may |might|"
                   r"uncertain|suggest", re.I)


def stage_predict(config_path, seeds=(1000, 1001, 1002, 1003, 1004), opal_i=False):
    import torch
    import train_kge as T
    cfg = json.loads(Path(config_path).read_text())
    kg = T.KG()
    out = []
    for s in range(T.N_SPLITS):
        train, valid, test = kg.split(s)
        model, _ = T.train_model(kg, cfg, train, valid, seed=seeds[s])
        st, _ = T.model_scorers(model)
        known = collections.defaultdict(set)
        for h, r, t in torch.cat([train, valid]).tolist():
            known[(h, r)].add(t)
        entailed = collections.defaultdict(set)
        if opal_i:  # OPAL-I: candidates entailed by the known facts are ranked first
            for h, r, t in T.materialize(kg, torch.cat([train, valid])).tolist():
                entailed[(h, r)].add(t)
        queries = collections.defaultdict(set)
        for h, r, t in test.tolist():
            if kg.id_to_relation[r] in TEMPLATES:
                queries[(h, r)].add(t)
        for (h, r), gold in queries.items():
            sc = st(torch.tensor([[h, r]]))[0].float().cpu()
            for t in entailed.get((h, r), ()):
                sc[t] += 1e4
            mask = kg.rng_mask[r].clone()
            mask[list(known[(h, r)])] = False
            mask[h] = False
            sc[~mask] = -float("inf")
            top = torch.argsort(sc, descending=True)[:K_PRED].tolist()
            out.append(dict(split=s, head=kg.id_to_entity[h], relation=kg.id_to_relation[r],
                            gold=[kg.id_to_entity[t] for t in gold],
                            known=[kg.id_to_entity[t] for t in known[(h, r)]],
                            test_triples=[[kg.id_to_entity[h], kg.id_to_relation[r], kg.id_to_entity[t]] for t in gold],
                            predictions=[dict(head=kg.id_to_entity[h], relation=kg.id_to_relation[r],
                                              tail=kg.id_to_entity[t], score=float(torch.sigmoid(sc[t])))
                                         for t in top if sc[t] > -float("inf")]))
        del model
        torch.cuda.empty_cache()
        print(f"[predict] split {s}: {len(queries)} held-out queries", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "heldout_predictions.json").write_text(json.dumps(dict(config=cfg, items=out), indent=1), encoding="utf8")


def mentions(answer, eids, forms):
    a = answer.lower()
    hit = set()
    for e in eids:
        for f in forms[e]:
            if re.search(r"(?<!\w)" + re.escape(f.lower()) + r"(?!\w)", a):
                hit.add(e)
                break
    return hit


def extract(answer, eids, forms):
    """Entities from `eids` named in an answer, in order of first appearance. Longer surface forms are matched
    first and their span is blanked, so 'Sulawesi' inside 'South Sulawesi' is not counted as a second entity
    (the lenient `mentions` used for the hit rate does count it)."""
    a = answer.lower()
    pairs = sorted(((f.lower(), e) for e in eids for f in forms[e]), key=lambda x: -len(x[0]))
    first = {}
    for f, e in pairs:
        for m in re.finditer(r"(?<!\w)" + re.escape(f) + r"(?!\w)", a):
            first[e] = min(first.get(e, m.start()), m.start())
            a = a[:m.start()] + " " * (m.end() - m.start()) + a[m.end():]
    return [e for e, _ in sorted(first.items(), key=lambda kv: kv[1])]


def truth_and_candidates():
    """true[(h, r)]: tails the full graph states or its sound rules entail (plus PART_OF ancestors);
    cand[r]: domain entities whose class satisfies the range of r."""
    import train_kge as T
    kg = T.KG()
    E, R = kg.id_to_entity, kg.id_to_relation
    true = collections.defaultdict(set)
    up = collections.defaultdict(set)
    for h, r, t in kg.semantic:
        true[(h, r)].add(t)
        if r == "PART_OF":
            up[h].add(t)
    for h, r, t in T.materialize(kg, kg.sem_mapped).tolist():
        true[(E[h], R[r])].add(E[t])
    for x in list(up):
        seen, stack = set(), [x]
        while stack:
            for y in up.get(stack.pop(), ()):
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        true[(x, "PART_OF")] |= seen
    cand = {R[rid]: [E[i] for i in range(kg.n_ent) if mask[i] and kg.is_domain_entity[i]]
            for rid, mask in kg.rng_mask.items()}
    return true, cand


def stage_score():
    """Precision-aware scoring of the saved QA answers (no LLM calls). For every answer: the candidate entities it
    names (range type of the relation, head excluded), how many the full graph supports (stated or entailed),
    whether a gold entity is named, and whether the first entity named is gold. Unsupported means the graph cannot
    back it, not that it is false: the graph is incomplete, and entities outside the graph are not detected."""
    import build_kg
    import graphrag as G
    m = build_kg.build()
    forms = {e["id"]: G.surface_forms(e) for e in m["base_entities"] + m["entities"]}
    true, cand = truth_and_candidates()
    res = json.loads((OUT / "qa_results.json").read_text(encoding="utf8"))
    rows_out, summ = dict(A=[], B=[]), {}
    a_conds = ("none", "kg", "kg+kge") + tuple(v for v in VARIANTS if res["A"] and all(v in r for r in res["A"]))
    for part, conds in (("A", a_conds + ("oracle",)), ("B", ("none", "vector", "graph"))):
        for r in res[part]:
            ents = [e for e in cand[r["relation"]] if e != r["head"] and e in forms]
            ok, gold = true[(r["head"], r["relation"])], set(r["gold"])
            hyp = set(r.get("predicted", []))
            row = dict(head=r["head"], relation=r["relation"], gold=r["gold"])
            for c in conds:
                named = extract(r[c]["answer"], ents, forms)
                bad = [e for e in named if e not in ok]
                row[c] = dict(named=named, unsupported=bad, gold_named=sorted(gold & set(named)),
                              first_gold=bool(named) and named[0] in gold,
                              first_supported=bool(named) and named[0] in ok,
                              unsupported_from_hypotheses=sorted(set(bad) & hyp), lenient_hit=r[c]["hit"])
            rows_out[part].append(row)

        def agg(xs):
            n_named = sum(len(x["named"]) for x in xs)
            naming = [x for x in xs if x["named"]]
            return dict(n=len(xs),
                        lenient_hit=sum(x["lenient_hit"] for x in xs) / len(xs),
                        strict_hit=sum(bool(x["gold_named"]) for x in xs) / len(xs),
                        micro_precision=(n_named - sum(len(x["unsupported"]) for x in xs)) / max(1, n_named),
                        macro_precision=sum(1 - len(x["unsupported"]) / len(x["named"]) for x in naming)
                        / max(1, len(naming)),
                        abstain=1 - len(naming) / len(xs),
                        mean_named=n_named / len(xs),
                        mean_unsupported=sum(len(x["unsupported"]) for x in xs) / len(xs),
                        mean_unsupported_from_hypotheses=sum(len(x["unsupported_from_hypotheses"]) for x in xs)
                        / len(xs),
                        first_gold=sum(x["first_gold"] for x in xs) / len(xs),
                        first_supported=sum(x["first_supported"] for x in xs) / len(xs))
        for c in conds:
            summ[f"{part}_{c}"] = agg([row[c] for row in rows_out[part]])
            if part == "A":  # PART_OF questions are a large, easy block; report the rest separately
                summ[f"A_{c}_excl_PART_OF"] = agg([row[c] for row in rows_out[part] if row["relation"] != "PART_OF"])
    (OUT / "qa_scores.json").write_text(json.dumps(dict(summary=summ, rows=rows_out), indent=1, ensure_ascii=False),
                                        encoding="utf8")
    print(json.dumps(summ, indent=1))
    return summ


def kept_claims(s, items, all_claims):
    """Claims left in the graph for split s: every held-out triple of the split leaves, also those of relations
    without a QA template."""
    import train_kge as T
    kg = T.KG()
    _, _, test = kg.split(s)
    held = {tuple(x) for it in items for x in it["test_triples"]}
    held |= {(kg.id_to_entity[h], kg.id_to_relation[r], kg.id_to_entity[t]) for h, r, t in test.tolist()}
    return [c for c in all_claims if (c["subject_uri"].split(":")[-1], c["predicate"],
                                      c["object_uri"].split(":")[-1]) not in held]


# Limited-hypothesis variants of kg+kge on the held-out questions: name -> (hypotheses shown, system prompt name)
VARIANTS = {"kge@1": (1, "SYSTEM"), "kge-pick": (K_PRED, "SYSTEM_PICK")}


def stage_qa_variants():
    """Run the VARIANTS on Part A with the same per-split graphs as kg+kge and add them to the saved rows of
    qa_results.json; rows that already hold a variant are skipped, so the stage can be resumed."""
    import graphrag as G
    import build_kg
    m = build_kg.build()
    all_claims = m["base_claims"] + m["claims"]
    path = OUT / "qa_results.json"
    res = json.loads(path.read_text(encoding="utf8"))
    H = json.loads((OUT / "heldout_predictions.json").read_text(encoding="utf8"))
    by_split = collections.defaultdict(list)
    for it in H["items"]:
        by_split[it["split"]].append(it)
    t0 = time.time()
    for s, items in sorted(by_split.items()):
        rows = {(r["head"], r["relation"]): r for r in res["A"] if r["split"] == s}
        todo = [it for it in items if any(v not in rows[(it["head"], it["relation"])] for v in VARIANTS)]
        if not todo:
            continue
        rag_kg = G.GraphRAG(claims=kept_claims(s, items, all_claims), use_chunks=False)
        for it in todo:
            row = rows[(it["head"], it["relation"])]
            for v, (k, system) in VARIANTS.items():
                if v in row:
                    continue
                ans = rag_kg.answer(row["question"], predictions=it["predictions"][:k], mode="graph", n_chunks=0,
                                    system=getattr(G, system))["answer"]
                row[v] = dict(answer=ans, hit=bool(mentions(ans, it["gold"], rag_kg.forms)),
                              hedged=bool(HEDGE.search(ans)))
        print(f"[qa-V] split {s}: {len(todo)} questions ({time.time() - t0:.0f}s)", flush=True)
        path.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf8")
    G.unload()
    stage_score()


def stage_qa(limit_b=80, resume=False):
    import graphrag as G
    import build_kg
    m = build_kg.build()
    all_claims = m["base_claims"] + m["claims"]
    full = G.GraphRAG(claims=all_claims, use_chunks=True)
    forms = full.forms
    name = {e: full.ent[e]["name"] for e in full.ent}
    res = dict(A=[], B=[])
    path = OUT / "qa_results.json"
    if resume and path.exists():  # A is saved per finished split and B every 10 rows, so saved rows are complete
        old = json.loads(path.read_text(encoding="utf8"))
        res = dict(A=old.get("A", []), B=old.get("B", []))
        print(f"[qa] resuming with {len(res['A'])} A rows and {len(res['B'])} B rows", flush=True)
    done_splits = {r["split"] for r in res["A"]}
    done_b = {(r["head"], r["relation"]) for r in res["B"]}

    def save():
        path.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf8")
    t0 = time.time()

    # ---------------- A: held-out facts
    H = json.loads((OUT / "heldout_predictions.json").read_text(encoding="utf8"))
    by_split = collections.defaultdict(list)
    for it in H["items"]:
        by_split[it["split"]].append(it)
    for s, items in sorted(by_split.items()):
        if s in done_splits:
            continue
        rag_kg = G.GraphRAG(claims=kept_claims(s, items, all_claims), use_chunks=False)
        rag_or = G.GraphRAG(claims=all_claims, use_chunks=False)
        for it in items:
            q = TEMPLATES[it["relation"]].format(h=name[it["head"]])
            row = dict(split=s, question=q, head=it["head"], relation=it["relation"], gold=it["gold"],
                       predicted=[p["tail"] for p in it["predictions"]],
                       gold_in_predictions=bool(set(it["gold"]) & {p["tail"] for p in it["predictions"]}))
            for cond, fn in (("none", lambda: full.answer(q, mode="none")),
                             ("kg", lambda: rag_kg.answer(q, mode="graph", n_chunks=0)),
                             ("kg+kge", lambda: rag_kg.answer(q, predictions=it["predictions"], mode="graph",
                                                              n_chunks=0)),
                             ("oracle", lambda: rag_or.answer(q, mode="graph", n_chunks=0))):
                ans = fn()["answer"]
                hit = mentions(ans, it["gold"], forms)
                row[cond] = dict(answer=ans, hit=bool(hit), hedged=bool(HEDGE.search(ans)))
            res["A"].append(row)
        print(f"[qa-A] split {s}: {len(items)} questions ({time.time() - t0:.0f}s)", flush=True)
        save()

    # ---------------- B: facts present in the graph
    rng = random.Random(0)
    gold = collections.defaultdict(set)
    for c in all_claims:
        if c["predicate"] in TEMPLATES and c["predicate"] != "PART_OF":
            gold[(c["subject_uri"].split(":")[-1], c["predicate"])].add(c["object_uri"].split(":")[-1])
    by_rel = collections.defaultdict(list)
    for (h, r), g in gold.items():
        if len(g) <= 4:
            by_rel[r].append((h, r, sorted(g)))
    picked = []
    for r, xs in sorted(by_rel.items()):
        rng.shuffle(xs)
        picked += xs[:8]
    picked = picked[:limit_b]
    for h, r, g in picked:
        if (h, r) in done_b:
            continue
        q = TEMPLATES[r].format(h=name[h])
        row = dict(question=q, head=h, relation=r, gold=g)
        for cond in ("none", "vector", "graph"):
            out = full.answer(q, mode=cond)
            hit = mentions(out["answer"], g, forms)
            cited = re.findall(r"\[(C\d{3}|E\d{3}|VSD\d{3}|ENR\d{3})\]", out["answer"])
            row[cond] = dict(answer=out["answer"], hit=bool(hit), recall=len(hit) / len(g), n_cited=len(cited))
        res["B"].append(row)
        if len(res["B"]) % 10 == 0:
            print(f"[qa-B] {len(res['B'])}/{len(picked)} questions ({time.time() - t0:.0f}s)", flush=True)
            save()
    print(f"[qa-B] {len(picked)} questions ({time.time() - t0:.0f}s)", flush=True)

    # ---------------- summary
    summ = {}
    A = res["A"]
    for cond in ("none", "kg", "kg+kge", "oracle"):
        summ[f"A_{cond}_hit"] = sum(r[cond]["hit"] for r in A) / max(1, len(A))
    summ["A_n"] = len(A)
    summ["A_gold_in_top5"] = sum(r["gold_in_predictions"] for r in A) / max(1, len(A))
    kge_hits = [r for r in A if r["kg+kge"]["hit"] and not r["kg"]["hit"]]
    summ["A_kge_new_hits"] = len(kge_hits)
    summ["A_kge_new_hits_hedged"] = sum(r["kg+kge"]["hedged"] for r in kge_hits)
    B = res["B"]
    for cond in ("none", "vector", "graph"):
        summ[f"B_{cond}_hit"] = sum(r[cond]["hit"] for r in B) / max(1, len(B))
        summ[f"B_{cond}_recall"] = sum(r[cond]["recall"] for r in B) / max(1, len(B))
        summ[f"B_{cond}_cites"] = sum(r[cond]["n_cited"] > 0 for r in B) / max(1, len(B))
    summ["B_n"] = len(B)
    res["summary"] = summ
    save()
    print(json.dumps(summ, indent=1))
    G.unload()
    stage_score()


EXAMPLES = ["What causes vascular streak dieback of cacao?",
            "Which organism is associated with cassava witches' broom disease?",
            "Can cocoa seed transmit vascular streak dieback?",
            "Which cocoa clones showed resistance to VSD?"]


def stage_examples():
    import graphrag as G
    rag = G.GraphRAG()
    out = []
    for q in EXAMPLES:
        row = dict(question=q)
        for mode in ("none", "graph"):
            r = rag.answer(q, mode=mode)
            row[mode] = r["answer"]
            if mode == "graph":
                row["linked"] = r["context"]["linked"]
        out.append(row)
        print(f"Q: {q}\n  none : {row['none'][:300]}\n  graph: {row['graph'][:300]}\n", flush=True)
    (OUT / "examples.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf8")
    G.unload()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["predict", "qa", "qa-variants", "score", "examples"])
    ap.add_argument("--config", default=str(ROOT / "kg" / "out" / "kge" / "best_config.json"))
    ap.add_argument("--resume", action="store_true", help="qa: keep finished splits / questions in qa_results.json")
    args = ap.parse_args()
    if args.stage == "predict":
        stage_predict(args.config)
    elif args.stage == "examples":
        stage_examples()
    elif args.stage == "score":
        stage_score()
    elif args.stage == "qa-variants":
        stage_qa_variants()
    else:
        stage_qa(resume=args.resume)


if __name__ == "__main__":
    main()
