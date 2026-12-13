"""Single-component study of OPAL's training-time parts on all 5 splits (paired with the backbone).

Pre-specified strengths (not tuned on test data): rules=0.5, polarity=0.3. Backbone = best plain model
from kg/out/kge2/cv_results.json with its tuned configuration and the same seeds as the main CV.
Writes kg/out/kge2/components.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import train_kge as T  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "kge2"
VARIANTS = [("backbone", {}), ("+TC", dict(type_constrained=True)), ("+RA", dict(rules=0.5)),
            ("+PN", dict(polarity=0.3)), ("+TI", dict(text_init=True)), ("+PW", dict(prov_weights=True)),
            ("all five", dict(type_constrained=True, rules=0.5, polarity=0.3, text_init=True, prov_weights=True))]


def main():
    cv = json.loads((OUT / "cv_results.json").read_text())
    backbone = max(("RotatE", "ComplEx"), key=lambda n: cv["table"][n]["typed"]["mrr"])
    base_cfg = cv["configs"][backbone]
    kg = T.KG()
    rr = {name: [] for name, _ in VARIANTS}
    for s in range(T.N_SPLITS):
        train, valid, test = kg.split(s)
        for name, extra in VARIANTS:
            m, _ = T.train_model(kg, dict(base_cfg, **extra), train, valid, seed=1000 + s)
            for x in T.rank_triples(kg, test, *T.model_scorers(m)):
                rr[name].append(0.5 * (1 / x["tail_typed"] + 1 / x["head_typed"]))
            del m
            torch.cuda.empty_cache()
        print(f"[components] split {s} done", flush=True)
    rng = np.random.default_rng(0)
    base = np.array(rr["backbone"])
    out = dict(backbone=backbone, config=base_cfg, n=len(base), variants={})
    for name, _ in VARIANTS:
        a = np.array(rr[name])
        d = a - base
        boots = rng.choice(d, (5000, len(d))).mean(1)
        out["variants"][name] = dict(typed_mrr=float(a.mean()), diff=float(d.mean()),
                                     ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                                     better=int((d > 0).sum()), worse=int((d < 0).sum()))
        print(f"{name:10s} typed MRR {a.mean():.3f}  diff {d.mean():+.3f} "
              f"[{np.percentile(boots, 2.5):+.3f}, {np.percentile(boots, 97.5):+.3f}]", flush=True)
    (OUT / "components.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
