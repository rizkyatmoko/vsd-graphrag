"""OPAL-I under two evaluation protocols.

standard          filtered ranking against all recorded (claim-backed) triples: anything not recorded is "false"
ontology-filtered additionally filters facts entailed by the sound ontology rules from the full graph, i.e.
                  true-by-definition facts that no source happens to state are not counted as errors
Models are retrained with their tuned configurations and the main-CV seeds; ranks are paired per test triple.
Writes kg/out/kge2/openworld.json.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kge_benchmark as B  # noqa: E402
import train_kge as T  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "kge2"
MODELS = ["RotatE", "ComplEx", "PairRE", "TransE", "TuckER", "CompGCN"]


def rr(x):
    return 0.5 * (1 / x["tail_typed"] + 1 / x["head_typed"])


def main():
    cv = json.loads((OUT / "cv_results.json").read_text())
    configs = cv["configs"]
    kg = T.KG()
    # entailed facts of the FULL graph (sound by the ontology's definitions) -> extra known-true answers
    full_inf = {tuple(x) for x in T.materialize(kg, kg.sem_mapped).tolist()}
    xt, xh = collections.defaultdict(set), collections.defaultdict(set)
    for h, r, t in full_inf:
        xt[(h, r)].add(t)
        xh[(r, t)].add(h)
    ranks = collections.defaultdict(list)
    for s in range(T.N_SPLITS):
        train, valid, test = kg.split(s)
        known = torch.cat([train, valid])
        inf, bt, bh = B.entailed_index(kg, known)
        ent = [(h, r, t) in inf for h, r, t in test.tolist()]
        scorers = {"pathcount": T.baseline_scorers(kg, known, "pathcount")}
        models = {}
        for name in MODELS:
            m, _ = T.train_model(kg, configs[name], train, valid, seed=1000 + s)
            models[name] = m
            scorers[name] = T.model_scorers(m)
        for name, sc in scorers.items():
            for proto, extra in (("standard", None), ("ontology", (xt, xh))):
                for tag, scr in ((name, sc), (name + "+OPAL-I", B.boosted(sc, bt, bh))):
                    for x, e in zip(T.rank_triples(kg, test, *scr, extra_true=extra), ent):
                        ranks[f"{proto}|{tag}"].append(dict(rr=rr(x), entailed=e, split=s))
        for m in models.values():
            del m
        torch.cuda.empty_cache()
        print(f"[openworld] split {s} done", flush=True)
    rng = np.random.default_rng(0)
    out = dict(n_full_entailed=len(full_inf), protocols={})
    for proto in ("standard", "ontology"):
        res = {}
        for name in ["pathcount"] + MODELS:
            a = np.array([x["rr"] for x in ranks[f"{proto}|{name}"]])
            b = np.array([x["rr"] for x in ranks[f"{proto}|{name}+OPAL-I"]])
            e = np.array([x["entailed"] for x in ranks[f"{proto}|{name}"]])
            d = b - a
            boots = rng.choice(d, (5000, len(d))).mean(1)
            res[name] = dict(plain=float(a.mean()), opal_i=float(b.mean()), diff=float(d.mean()),
                             ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                             entailed_plain=float(a[e].mean()), entailed_opal_i=float(b[e].mean()),
                             non_entailed_plain=float(a[~e].mean()), non_entailed_opal_i=float(b[~e].mean()),
                             wins=int((d > 0).sum()), losses=int((d < 0).sum()))
            print(f"{proto:9s} {name:10s} {a.mean():.3f} -> {b.mean():.3f}  ({d.mean():+.3f} "
                  f"[{np.percentile(boots, 2.5):+.3f},{np.percentile(boots, 97.5):+.3f}])  "
                  f"entailed {a[e].mean():.3f}->{b[e].mean():.3f}  non-entailed {a[~e].mean():.3f}->{b[~e].mean():.3f}",
                  flush=True)
        out["protocols"][proto] = res
    (OUT / "openworld.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
