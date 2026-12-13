"""Extended KGE benchmark for the paper: classic + newer models, OPAL, and an ontology inference layer.

Models
  classic   TransE, DistMult, ComplEx, RotatE, TuckER       (configs from kg/out/kge/hpo_results.json)
  newer     PairRE, BoxE, CompGCN, NodePiece                 (tuned here, same budget/protocol)
  OPAL-T    RotatE / ComplEx + training-time ontology/provenance components (tuned here)
Ontology inference layer (OPAL-I), applied to any model's scores at ranking time:
  candidates restricted to the relation's domain/range (typed ranking), plus entailment boosting:
  candidates entailed by the KNOWN facts (train+valid) through the ontology rules (PART_OF roll-up;
  CAUSED_BY => ASSOCIATED_WITH_ORGANISM; disease report => causal pathogen present; CAN_TRANSMIT =>
  PATHWAY_FOR) are ranked above non-entailed ones. Contradicting candidates are not demoted; they are
  flagged in the prediction triage (train_kge.categorize).

Stages: hpo | cv | all.   Outputs in kg/out/kge2/.
"""
from __future__ import annotations

import argparse
import collections
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import optuna
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import train_kge as T  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "kge2"
CLASSIC = ["TransE", "DistMult", "ComplEx", "RotatE", "TuckER"]
NEWER = ["PairRE", "BoxE", "CompGCN", "NodePiece", "NodePiece-A"]
OPAL_T = ["OPAL-T-RotatE", "OPAL-T-ComplEx"]
BIG = 1e4


def suggest_any(trial, name):
    if name.startswith("OPAL-T"):
        return T.suggest_opal(trial, name.split("-")[-1])
    if name == "NodePiece-A":  # anchor + relation tokenisation
        cfg = T.suggest(trial, "NodePiece")
        cfg.update(anchors=True, num_anchors=trial.suggest_categorical("num_anchors", [16, 32, 64]),
                   num_anchor_tokens=trial.suggest_categorical("num_anchor_tokens", [4, 8, 16]))
        return cfg
    return T.suggest(trial, name)


def stage_hpo(kg, n_trials, names):
    path = OUT / "hpo_results.json"
    res = json.loads(path.read_text()) if path.exists() else {}
    train, valid, _ = kg.split(0)
    for name in names:
        if name in res:
            continue
        t0 = time.time()

        def objective(trial):
            cfg = suggest_any(trial, name)
            try:
                _, info = T.train_model(kg, cfg, train, valid, seed=trial.number, trial=trial)
            except optuna.TrialPruned:
                raise
            except Exception as ex:  # noqa: BLE001
                print(f"  {name} trial {trial.number} failed: {ex}", flush=True)
                return 0.0
            trial.set_user_attr("best_epoch", info["best_epoch"])
            return info["best_valid_mrr"] or 0.0

        study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=42),
                                    pruner=optuna.pruners.MedianPruner(n_startup_trials=8, n_warmup_steps=60))
        study.optimize(objective, n_trials=n_trials)
        cfg = suggest_any(optuna.trial.FixedTrial(study.best_params), name)
        n_pruned = sum(t.state == optuna.trial.TrialState.PRUNED for t in study.trials)
        res[name] = dict(best_valid_mrr=study.best_value, config=cfg, trials=len(study.trials), pruned=n_pruned,
                         seconds=round(time.time() - t0, 1))
        print(f"[hpo] {name}: valid MRR={study.best_value:.3f} ({time.time() - t0:.0f}s, {n_pruned} pruned) {cfg}",
              flush=True)
        path.write_text(json.dumps(res, indent=1))
    return res


def entailed_index(kg, known):
    """Entailed (h, r, t) id-triples from known facts -> tail/head lookup dicts."""
    inf = {tuple(x) for x in T.materialize(kg, known).tolist()}
    bt, bh = collections.defaultdict(set), collections.defaultdict(set)
    for h, r, t in inf:
        bt[(h, r)].add(t)
        bh[(r, t)].add(h)
    return inf, bt, bh


def boosted(scorers, bt, bh):
    st, sh = scorers

    def st2(hr):
        s = st(hr).float().cpu().clone()
        for i, (h, r) in enumerate(hr.tolist()):
            for t in bt.get((h, r), ()):
                s[i, t] += BIG
        return s

    def sh2(rt):
        s = sh(rt).float().cpu().clone()
        for i, (r, t) in enumerate(rt.tolist()):
            for h in bh.get((r, t), ()):
                s[i, h] += BIG
        return s
    return st2, sh2


def rr(x, kind="typed"):
    return 0.5 * (1 / x[f"tail_{kind}"] + 1 / x[f"head_{kind}"])


def stage_cv(kg, configs, only=None):
    """CV for all models, or (only=[...]) for the listed models merged into the saved ranks."""
    names_all = [n for n in CLASSIC + NEWER + OPAL_T if n in configs]
    epochs_prev = {}
    if only:
        ranks = collections.defaultdict(list, json.loads((OUT / "cv_ranks.json").read_text()))
        epochs_prev = {k: v.get("median_best_epoch")
                       for k, v in json.loads((OUT / "cv_results.json").read_text())["table"].items()}
        for n in only:
            ranks.pop(n, None)
            ranks.pop(n + "+OPAL-I", None)
        run_names, run_baselines = list(only), False
    else:
        ranks = collections.defaultdict(list)   # name -> per-triple rank dicts (with split, entailed)
        run_names, run_baselines = names_all, True
    epochs = collections.defaultdict(list)
    for s in range(T.N_SPLITS):
        train, valid, test = kg.split(s)
        known = torch.cat([train, valid])
        inf, bt, bh = entailed_index(kg, known)
        deg = collections.Counter()
        for h, _, t in train.tolist():
            deg[h] += 1
            deg[t] += 1
        meta = [dict(split=s, entailed=(h, r, t) in inf, sparse=min(deg[h], deg[t]) <= 2) for h, r, t in test.tolist()]
        for b in (("random", "popularity", "pathcount") if run_baselines else ()):
            sc = T.baseline_scorers(kg, known, b)
            for tag, scr in ((b, sc), (b + "+OPAL-I", boosted(sc, bt, bh))):
                for x, mm in zip(T.rank_triples(kg, test, *scr), meta):
                    ranks[tag].append({**x, **mm})
        for name in run_names:
            cfg = configs[name]
            model, info = T.train_model(kg, cfg, train, valid, seed=1000 + s)
            epochs[name].append(info["best_epoch"])
            sc = T.model_scorers(model)
            for tag, scr in ((name, sc), (name + "+OPAL-I", boosted(sc, bt, bh))):
                for x, mm in zip(T.rank_triples(kg, test, *scr), meta):
                    ranks[tag].append({**x, **mm})
            del model
            torch.cuda.empty_cache()
        line = ", ".join(f"{n}={np.mean([rr(x) for x in ranks[n] if x['split'] == s]):.3f}"
                         for n in ["pathcount"] + run_names)
        print(f"[cv] split {s} (test={len(test)}, entailed={sum(m['entailed'] for m in meta)}): {line}", flush=True)
    names = [n for n in names_all if n in ranks]

    def summ(xs, kind="typed"):
        a = np.array([x[f"tail_{kind}"] for x in xs] + [x[f"head_{kind}"] for x in xs], dtype=float)
        return dict(n=len(xs), mrr=float(np.mean(1 / a)), hits1=float(np.mean(a <= 1)),
                    hits3=float(np.mean(a <= 3)), hits10=float(np.mean(a <= 10)))

    def per_split_mrr(xs, kind="typed"):
        return [float(np.mean([rr(x, kind) for x in xs if x["split"] == s])) for s in range(T.N_SPLITS)]

    rng = np.random.default_rng(0)

    def paired(a, b, n_boot=5000):
        d = np.array([rr(x) for x in ranks[a]]) - np.array([rr(x) for x in ranks[b]])
        boots = rng.choice(d, (n_boot, len(d))).mean(1)
        return dict(a=a, b=b, mean_diff=float(d.mean()), ci95=[float(np.percentile(boots, 2.5)),
                                                                 float(np.percentile(boots, 97.5))],
                    wins=int((d > 0).sum()), losses=int((d < 0).sum()), ties=int((d == 0).sum()))

    table = {}
    for tag, xs in ranks.items():
        ps = per_split_mrr(xs)
        table[tag] = dict(typed=summ(xs), raw=summ(xs, "raw"), typed_mrr_split_mean=float(np.mean(ps)),
                          typed_mrr_split_sd=float(np.std(ps, ddof=1)),
                          entailed=summ([x for x in xs if x["entailed"]]),
                          non_entailed=summ([x for x in xs if not x["entailed"]]),
                          sparse=summ([x for x in xs if x["sparse"]]),
                          median_best_epoch=(int(statistics.median(epochs[tag])) if epochs.get(tag)
                                             else epochs_prev.get(tag)))
    model_tags = [n for n in names]
    best_plain = max(model_tags, key=lambda n: table[n]["typed"]["mrr"])
    best_base = max(("popularity", "pathcount"), key=lambda n: table[n]["typed"]["mrr"])
    comparisons = [paired(n, best_base) for n in model_tags]
    comparisons += [paired(n + "+OPAL-I", n) for n in model_tags]
    comparisons += [paired(n, best_plain) for n in model_tags if n != best_plain]
    comparisons += [paired(best_base + "+OPAL-I", best_base)]
    out = dict(table=table, comparisons=comparisons, best_plain=best_plain, best_baseline=best_base,
               n_test=len(ranks[best_plain]), n_entailed=sum(x["entailed"] for x in ranks[best_plain]),
               configs={n: configs[n] for n in names})
    (OUT / "cv_results.json").write_text(json.dumps(out, indent=1))
    (OUT / "cv_ranks.json").write_text(json.dumps(ranks))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["hpo", "cv", "all"])
    ap.add_argument("--trials", type=int, default=40)
    ap.add_argument("--only", nargs="*", help="tune/evaluate only these models and merge into saved results")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    kg = T.KG()
    t0 = time.time()
    classic = json.loads((ROOT / "kg" / "out" / "kge" / "hpo_results.json").read_text())
    if args.stage in ("hpo", "all"):
        new = stage_hpo(kg, args.trials, args.only or (NEWER + OPAL_T))
    else:
        new = json.loads((OUT / "hpo_results.json").read_text())
    configs = {n: v["config"] for n, v in {**classic, **new}.items()}
    if args.stage in ("cv", "all"):
        out = stage_cv(kg, configs, only=args.only)
        print(json.dumps({k: round(v["typed"]["mrr"], 3) for k, v in out["table"].items()}, indent=1))
    print(f"done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
