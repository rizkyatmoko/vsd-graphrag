"""Knowledge-graph completion for the merged VSD graph: PyKEEN models, fast 1-N training on GPU.

Stages (all by default, or pick with --stage):
  hpo    Optuna/TPE search per model on split-0 validation (filtered, both-sided MRR)
  cv     5 random 70/15/15 splits; test ranks for every model + non-learned baselines
  final  retrain the top models on all triples, score type-consistent missing links,
         ensemble, attach path explanations, write predictions + entity embeddings

Design
  * Architectures come from PyKEEN (TransE, DistMult, ComplEx, RotatE, TuckER). Training is a
    small custom 1-N loop ("KvsAll": score every entity for each (h, r) query, cross-entropy or
    BCE, inverse relations for head queries, optional N3 regularisation). On this ~300-triple graph
    PyKEEN's stock loop spent ~90% of the time in per-epoch gc.collect() and per-item data loading.
  * Only semantic (claim-backed) triples are split/evaluated. HAS_TYPE / SUBCLASS_OF background
    triples (entity -> ontology class) are always in training.
  * Ranks: filtered (all known semantic triples), realistic (ties averaged), both-sided; reported
    over all entities ("raw") and over type-consistent candidates only ("typed").
  * Baselines: random, relation-frequency (popularity) and 2-hop path count.

Usage:  .venv/Scripts/python kg/scripts/train_kge.py [--stage hpo|cv|final|all] [--trials 40]
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import logging
import math
import statistics
import sys
import time
from pathlib import Path

import networkx as nx
import numpy as np
import optuna
import torch
import torch.nn.functional as F
from pykeen.models import model_resolver
from pykeen.triples import TriplesFactory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_kg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "kge"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODELS = ["TransE", "DistMult", "ComplEx", "RotatE", "TuckER"]
N_SPLITS = 5
MAX_EPOCHS = 400
EVAL_EVERY = 10
PATIENCE = 6  # evaluations without improvement

logging.getLogger("pykeen").setLevel(logging.ERROR)
optuna.logging.set_verbosity(optuna.logging.WARNING)

# Relations worth completing (positive, entity-level facts). Measurements, negative results,
# hypotheses and the geography hierarchy are context, not completion targets.
TARGET_RELATIONS = [
    "REPORTED_IN", "PRESENT_IN", "HAS_HOST", "AFFECTS", "HAS_SYMPTOM", "CAUSED_BY",
    "ASSOCIATED_WITH_ORGANISM", "DETECTS", "COLONIZES", "CAN_CARRY", "SHOWED_RESISTANCE_TO",
    "RECOMMENDED_FOR", "REDUCED_INCIDENCE_OF", "REDUCED_SEVERITY_OF", "PATHWAY_FOR",
]
# Curator questions answered as ranked lists: ("tail", head, rel) = "head rel ?"; ("head", tail, rel) = "? rel tail".
KEY_QUERIES = [
    ("tail", "vsd", "REPORTED_IN"), ("tail", "cwbd", "REPORTED_IN"), ("tail", "vsd_ornamental", "REPORTED_IN"),
    ("tail", "rt", "HAS_HOST"), ("tail", "vsd", "HAS_SYMPTOM"), ("tail", "cwbd", "HAS_SYMPTOM"),
    ("head", "vsd", "SHOWED_RESISTANCE_TO"), ("head", "cwbd", "RECOMMENDED_FOR"),
    ("head", "rt", "DETECTS"), ("head", "rt", "CAN_CARRY"),
]


# ----------------------------------------------------------------------------- data
class KG:
    def __init__(self):
        m = build_kg.build()
        assert not m["errors"], m["errors"]
        self.parents, self.props = build_kg.load_ontology()
        for p, (dom, rng, _) in build_kg.E.NEW_PROPERTIES.items():
            self.props[p] = (dom, rng)
        for p, extra in build_kg.RANGE_EXTENSIONS.items():
            self.props[p] = (self.props[p][0], self.props[p][1] + extra)
        self.ent = {e["id"]: e for e in m["base_entities"] + m["entities"]}
        triples = collections.OrderedDict()
        layer, cw = {}, collections.defaultdict(list)
        for lay, claims in (("curated", m["base_claims"]), ("enrichment", m["claims"])):
            for c in claims:
                key = (c["subject_uri"].split(":")[-1], c["predicate"], c["object_uri"].split(":")[-1])
                triples.setdefault(key, []).append(c["id"])
                layer.setdefault(key, set()).add(lay)
                cw[key].append(evidence_weight(c["evidence_type"], c["source_ids"]))
        self.semantic = list(triples)
        self.claims_of, self.layer_of = triples, layer
        # provenance weight per triple: strongest supporting claim, bonus for corroboration (cap 1.5)
        self.prov_w_lab = {k: max(v) * min(1.5, 1 + 0.2 * (len(v) - 1)) for k, v in cw.items()}
        bg = {(eid, "HAS_TYPE", "class:" + e["entity_type"]) for eid, e in self.ent.items()}
        for cls, ps in self.parents.items():
            for p in ps:
                bg.add(("class:" + cls, "SUBCLASS_OF", "class:" + p))
        self.background = sorted(bg)
        tf = TriplesFactory.from_labeled_triples(np.array(self.semantic + self.background, dtype=str))
        self.entity_to_id, self.relation_to_id = tf.entity_to_id, tf.relation_to_id
        self.id_to_entity = {v: k for k, v in self.entity_to_id.items()}
        self.id_to_relation = {v: k for k, v in self.relation_to_id.items()}
        self.n_ent, self.n_rel = len(self.entity_to_id), len(self.relation_to_id)
        self.sem_mapped = self._map(self.semantic)
        self.bg_mapped = self._map(self.background)
        self.is_domain_entity = torch.tensor([self.id_to_entity[i] in self.ent for i in range(self.n_ent)])
        self.anc = {eid: build_kg.ancestors(e["entity_type"], self.parents) for eid, e in self.ent.items()}
        self.dom_mask, self.rng_mask = {}, {}
        for r, rid in self.relation_to_id.items():
            if r in ("HAS_TYPE", "SUBCLASS_OF"):
                continue
            dom, rng = self.props[r]
            self.dom_mask[rid], self.rng_mask[rid] = self._mask(dom), self._mask(rng)
        self.true_t = collections.defaultdict(set)
        self.true_h = collections.defaultdict(set)
        for h, r, t in self.sem_mapped.tolist():
            self.true_t[(h, r)].add(t)
            self.true_h[(r, t)].add(h)
        self.prov_w = {(self.entity_to_id[h], self.relation_to_id[r], self.entity_to_id[t]): w
                       for (h, r, t), w in self.prov_w_lab.items()}

    def _map(self, lab):
        return torch.tensor([[self.entity_to_id[h], self.relation_to_id[r], self.entity_to_id[t]] for h, r, t in lab],
                            dtype=torch.long)

    def _mask(self, classes):
        m = torch.zeros(self.n_ent, dtype=torch.bool)
        for eid, a in self.anc.items():
            if not classes or (a & set(classes)):
                m[self.entity_to_id[eid]] = True
        return m

    def factory(self, mapped, inverse=True):
        return TriplesFactory(mapped_triples=mapped, entity_to_id=self.entity_to_id,
                              relation_to_id=self.relation_to_id, create_inverse_triples=inverse)

    def split(self, seed):
        """70/15/15 split of semantic triples; every valid/test entity also occurs in train (cleanup)."""
        tr, va, te = self.factory(self.sem_mapped, False).split([0.7, 0.15, 0.15], random_state=seed,
                                                                method="cleanup")
        return tr.mapped_triples, va.mapped_triples, te.mapped_triples


# ----------------------------------------------------------------------------- ranking
def _realistic(scores, true_idx, mask):
    s = scores.masked_fill(~mask, -math.inf)
    st = s[true_idx]
    return 0.5 * (((s > st).sum().item() + 1) + (s >= st).sum().item())


def rank_triples(kg: KG, test, score_t, score_h, cand_mask=None, extra_true=None):
    """score_t(hr[n,2]) -> [n,N]; score_h(rt[n,2]) -> [n,N]. Returns per-triple rank dicts.

    cand_mask (optional, [N] bool) restricts the candidate entities for both raw and typed ranks.
    extra_true (optional, (tail_dict, head_dict)) adds further known-true answers to the filter, e.g. facts
    entailed by sound ontology rules ("ontology-filtered" setting)."""
    if len(test) == 0:
        return []
    ST = score_t(test[:, [0, 1]]).float().cpu()
    SH = score_h(test[:, [1, 2]]).float().cpu()
    base = cand_mask if cand_mask is not None else torch.ones(kg.n_ent, dtype=torch.bool)
    xt, xh = extra_true if extra_true else ({}, {})
    out = []
    for i, (h, r, t) in enumerate(test.tolist()):
        ft = base.clone()
        ft[[x for x in kg.true_t[(h, r)] | xt.get((h, r), set()) if x != t]] = False
        fh = base.clone()
        fh[[x for x in kg.true_h[(r, t)] | xh.get((r, t), set()) if x != h]] = False
        out.append(dict(h=h, r=r, t=t,
                        tail_raw=_realistic(ST[i], t, ft), head_raw=_realistic(SH[i], h, fh),
                        tail_typed=_realistic(ST[i], t, ft & kg.rng_mask[r]),
                        head_typed=_realistic(SH[i], h, fh & kg.dom_mask[r])))
    return out


def summarize(ranks, kind, side="both"):
    sides = ("tail", "head") if side == "both" else (side,)
    rr = np.array([x[f"{s}_{kind}"] for x in ranks for s in sides], dtype=float)
    if len(rr) == 0:
        return dict(mrr=float("nan"), mr=float("nan"), hits1=float("nan"), hits3=float("nan"), hits10=float("nan"))
    return dict(mrr=float(np.mean(1.0 / rr)), mr=float(np.mean(rr)), hits1=float(np.mean(rr <= 1)),
                hits3=float(np.mean(rr <= 3)), hits10=float(np.mean(rr <= 10)))


def model_scorers(model):
    """Batch scorers via predict_t/predict_h, which remap PyKEEN's internal inverse-relation ids."""
    model.eval()

    @torch.no_grad()
    def st(hr):
        return model.predict_t(hr.to(model.device))

    @torch.no_grad()
    def sh(rt):
        return model.predict_h(rt.to(model.device))
    return st, sh


def baseline_scorers(kg: KG, train, kind):
    n = kg.n_ent
    pt = torch.zeros(kg.n_rel, n)  # popularity of e as tail of r
    ph = torch.zeros(kg.n_rel, n)  # popularity of e as head of r
    A = torch.zeros(n, n)
    for h, r, t in train.tolist():
        pt[r, t] += 1
        ph[r, h] += 1
        A[h, t] += 1
        A[t, h] += 1
    A2 = A @ A
    if kind == "popularity":
        return (lambda hr: pt[hr[:, 1]]), (lambda rt: ph[rt[:, 0]])
    if kind == "pathcount":
        return ((lambda hr: A2[hr[:, 0]] + 0.5 * A[hr[:, 0]] + 1e-3 * pt[hr[:, 1]]),
                (lambda rt: A2[rt[:, 1]] + 0.5 * A[rt[:, 1]] + 1e-3 * ph[rt[:, 0]]))
    if kind == "random":
        g = torch.Generator().manual_seed(0)
        return (lambda hr: torch.rand(len(hr), n, generator=g)), (lambda rt: torch.rand(len(rt), n, generator=g))
    raise ValueError(kind)


# ----------------------------------------------------------------------------- training
def suggest(trial, model: str):
    cfg = dict(model=model,
               embedding_dim=trial.suggest_categorical("embedding_dim", [32, 64, 128, 256]),
               lr=trial.suggest_float("lr", 1e-3, 5e-2, log=True),
               batch_size=trial.suggest_categorical("batch_size", [128, 256, 1024]),
               loss=trial.suggest_categorical("loss", ["ce", "bce"]),
               label_smoothing=trial.suggest_categorical("label_smoothing", [0.0, 0.1, 0.2]),
               n3=trial.suggest_categorical("n3", [0.0, 1e-3, 1e-2, 5e-2]),
               weight_decay=trial.suggest_categorical("weight_decay", [0.0, 1e-6, 1e-5]))
    if model == "TransE":
        cfg["scoring_fct_norm"] = trial.suggest_categorical("scoring_fct_norm", [1, 2])
    if model == "TuckER":
        cfg["relation_dim"] = trial.suggest_categorical("relation_dim", [16, 32, 64])
        cfg["dropout"] = trial.suggest_float("dropout", 0.0, 0.5)
    if model == "NodePiece":
        cfg["num_tokens"] = trial.suggest_categorical("num_tokens", [2, 4, 8])
    return cfg


def suggest_opal(trial, backbone: str):
    """OPAL = backbone + all components on; the component strengths are tuned like any hyperparameter."""
    cfg = suggest(trial, backbone)
    cfg.update(type_constrained=True, text_init=True, prov_weights=True,
               rules=trial.suggest_categorical("rules", [0.25, 0.5, 1.0]),
               polarity=trial.suggest_categorical("polarity", [0.1, 0.3, 1.0]))
    return cfg


def make_model(kg: KG, cfg, train_tf, seed):
    kw = dict(triples_factory=train_tf, embedding_dim=cfg["embedding_dim"], random_seed=seed)
    if cfg["model"] == "TransE":
        kw["scoring_fct_norm"] = cfg["scoring_fct_norm"]
    if cfg["model"] == "TuckER":
        kw.update(relation_dim=cfg["relation_dim"], dropout_0=cfg["dropout"], dropout_1=cfg["dropout"],
                  dropout_2=cfg["dropout"])
    if cfg["model"] == "NodePiece":
        if cfg.get("anchors"):  # anchors + relational context, as in the original NodePiece paper
            kw["tokenizers"] = ["AnchorTokenizer", "RelationTokenizer"]
            kw["num_tokens"] = [cfg["num_anchor_tokens"], cfg.get("num_tokens", 4)]
            kw["tokenizers_kwargs"] = [dict(selection="degree", selection_kwargs=dict(num_anchors=cfg["num_anchors"])),
                                       dict()]
        else:
            kw["num_tokens"] = cfg.get("num_tokens", 4)
    return model_resolver.make(cfg["model"], **kw).to(DEVICE)


def _n3(x):
    x = torch.view_as_real(x) if x.is_complex() else x
    return x.abs().pow(3).sum() / x.shape[0]


# ----------------------------------------------------------------------------- OPAL components
# OPAL = Ontology- and Provenance-Aware Link prediction. Each component is switched by a cfg key and
# is off by default, so classic models train exactly as before:
#   type_constrained  softmax/BCE only over entities whose class fits the relation's domain/range
#   rules (float)     materialise ontology-entailed triples from the TRAINING split, weight = value
#   polarity (float)  hard negatives from negative/qualified relations (e.g. MORE_SUSCEPTIBLE_TO
#                     argues against SHOWED_RESISTANCE_TO on the same pair), loss weight = value
#   text_init         initialise entity embeddings from multilingual name/alias embeddings (PCA)
#   prov_weights      weight targets by evidence strength and corroboration
NEG_TO_POS = {"MORE_SUSCEPTIBLE_TO": ["SHOWED_RESISTANCE_TO"],
              "NO_CONTROL_OBSERVED_FOR": ["REDUCED_INCIDENCE_OF", "REDUCED_SEVERITY_OF"],
              "DOUBTFUL_HOST": ["HAS_HOST"],
              "CAUSE_NOT_SUPPORTED": ["CAUSED_BY", "ASSOCIATED_WITH_ORGANISM"]}
LOW_TRUST_SOURCES = {"S29", "S30", "S34"}  # two preprints and one science-media article


def opal_on(cfg):
    return any(cfg.get(k) for k in ("type_constrained", "rules", "polarity", "text_init", "prov_weights"))


def evidence_weight(evidence_type, source_ids):
    if set(source_ids) & LOW_TRUST_SOURCES or any(k in evidence_type for k in ("pracetak", "media")):
        return 0.6
    if any(k in evidence_type for k in ("asosiasi", "hipotesis", "survei", "metadata", "rangkuman", "ringkasan")):
        return 0.8
    return 1.0


def materialize(kg: KG, train):
    """Ontology rules applied to training triples only. Returns new (h, r, t) id-triples."""
    lab = {(kg.id_to_entity[h], kg.id_to_relation[r], kg.id_to_entity[t]) for h, r, t in train.tolist()}
    up = collections.defaultdict(set)
    for h, r, t in lab:
        if r == "PART_OF":
            up[h].add(t)

    def ancestors_of(x):
        seen, stack = set(), [x]
        while stack:
            for y in up.get(stack.pop(), ()):
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        return seen
    out = set()
    for h, r, t in lab:
        if r in ("REPORTED_IN", "PRESENT_IN"):                    # R1/R2: report or presence rolls up PART_OF
            out |= {(h, r, y) for y in ancestors_of(t)}
        if r == "CAUSED_BY":                                       # R3: causation implies association
            out.add((h, "ASSOCIATED_WITH_ORGANISM", t))
        if r == "CAN_TRANSMIT":                                    # R4: demonstrated transmission is a pathway
            out.add((h, "PATHWAY_FOR", t))
    caused = {(d, o) for d, r, o in lab if r == "CAUSED_BY"}
    for d, o in caused:                                            # R5: disease report => causal agent present
        for dd, r, x in lab:
            if dd == d and r == "REPORTED_IN":
                out |= {(o, "PRESENT_IN", y) for y in {x} | ancestors_of(x)}
    out = {trip for trip in out - lab if trip[1] in kg.relation_to_id}
    if not out:
        return torch.zeros(0, 3, dtype=torch.long)
    return kg._map(sorted(out))


def polarity_negatives(kg: KG, train):
    """(h, r_pos, t) that a training fact (h, r_neg, t) argues against, unless asserted in training."""
    lab = {(kg.id_to_entity[h], kg.id_to_relation[r], kg.id_to_entity[t]) for h, r, t in train.tolist()}
    neg = set()
    for h, r, t in lab:
        for rp in NEG_TO_POS.get(r, ()):
            if (h, rp, t) not in lab and rp in kg.relation_to_id:
                neg.add((h, rp, t))
    return kg._map(sorted(neg)) if neg else torch.zeros(0, 3, dtype=torch.long)


_TEXT_EMB = {}


def apply_text_init(kg: KG, model):
    rep = model.entity_representations[0]
    if not hasattr(rep, "_embeddings"):
        return False
    if "X" not in _TEXT_EMB:
        d = np.load(OUT / "entity_text_emb.npz")
        idx = {e: i for i, e in enumerate(d["ids"].tolist())}
        _TEXT_EMB["X"] = np.stack([d["emb"][idx[kg.id_to_entity[i]]] for i in range(kg.n_ent)])
    X = _TEXT_EMB["X"] - _TEXT_EMB["X"].mean(0, keepdims=True)
    W = rep._embeddings.weight
    D = W.shape[1]
    _, _, vt = np.linalg.svd(X, full_matrices=False)
    P = X @ vt[:D].T if D <= vt.shape[0] else np.pad(X @ vt.T, ((0, 0), (0, D - vt.shape[0])))
    P = torch.tensor(P, dtype=W.dtype, device=W.device)
    with torch.no_grad():
        W.copy_(P / (P.std() + 1e-8) * W.std())
    if hasattr(model, "post_parameter_update"):
        model.post_parameter_update()
    return True


def train_model(kg: KG, cfg, train, valid=None, seed=0, epochs=None, log_curve=False, trial=None):
    """1-N (KvsAll) training with inverse relations. Early stopping on valid MRR if given.

    With any OPAL component enabled (see above) the same loop adds type-constrained candidates,
    rule-materialised triples, polarity hard negatives, text initialisation and provenance weights."""
    torch.manual_seed(seed)
    opal = opal_on(cfg)
    extra = materialize(kg, train) if cfg.get("rules") else torch.zeros(0, 3, dtype=torch.long)
    mapped = torch.cat([train, kg.bg_mapped] + ([extra] if len(extra) else []))
    tf = kg.factory(mapped, inverse=True)
    model = make_model(kg, cfg, tf, seed)
    if cfg.get("text_init"):
        apply_text_init(kg, model)
    # queries with internal relation ids: forward r -> 2r, inverse r -> 2r+1
    q = collections.defaultdict(dict)
    n_sem, n_bg = len(train), len(kg.bg_mapped)
    for i, (h, r, t) in enumerate(mapped.tolist()):
        if i >= n_sem + n_bg:
            w = float(cfg["rules"])                                       # materialised (inferred) triple
        elif i < n_sem and cfg.get("prov_weights"):
            w = kg.prov_w.get((h, r, t), 1.0)
        else:
            w = 1.0
        q[(h, 2 * r)][t] = max(q[(h, 2 * r)].get(t, 0.0), w)
        q[(t, 2 * r + 1)][h] = max(q[(t, 2 * r + 1)].get(h, 0.0), w)
    keys = list(q)
    hr = torch.tensor(keys, dtype=torch.long, device=DEVICE)
    Y = torch.zeros(len(keys), kg.n_ent, device=DEVICE)
    for i, k in enumerate(keys):
        for e, w in q[k].items():
            Y[i, e] = w
    QW = (Y.sum(1) / (Y > 0).sum(1)).clamp(min=1e-6)                      # mean target weight per query
    Yb = (Y > 0).float()
    if cfg.get("type_constrained"):
        C = torch.ones(len(keys), kg.n_ent, dtype=torch.bool, device=DEVICE)
        for i, (_, ri) in enumerate(keys):
            r = ri // 2
            if r in kg.rng_mask:
                C[i] = (kg.rng_mask[r] if ri % 2 == 0 else kg.dom_mask[r]).to(DEVICE)
        C |= Yb.bool()
    pol = polarity_negatives(kg, train) if cfg.get("polarity") else torch.zeros(0, 3, dtype=torch.long)
    if len(pol):
        pq = torch.tensor([[h, 2 * r] for h, r, _ in pol.tolist()] + [[t, 2 * r + 1] for _, r, t in pol.tolist()],
                          dtype=torch.long, device=DEVICE)
        pn = torch.tensor([t for _, _, t in pol.tolist()] + [h for h, _, _ in pol.tolist()], device=DEVICE)
        PC = torch.ones(len(pq), kg.n_ent, dtype=torch.bool, device=DEVICE)
        for i, (_, ri) in enumerate(pq.tolist()):
            r = ri // 2
            if r in kg.rng_mask:
                PC[i] = (kg.rng_mask[r] if ri % 2 == 0 else kg.dom_mask[r]).to(DEVICE)
    opt = torch.optim.Adam(model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    n_ep = epochs or MAX_EPOCHS
    bs = min(cfg["batch_size"], len(keys))
    n_batches = math.ceil(len(keys) / bs)
    gen = torch.Generator(device="cpu").manual_seed(seed)
    best, best_state, best_epoch, bad, curve = -1.0, None, None, 0, []
    ep = 0
    for ep in range(1, n_ep + 1):
        model.train()
        perm = torch.randperm(len(keys), generator=gen).to(DEVICE)
        for b in range(0, len(keys), bs):
            idx = perm[b:b + bs]
            batch, y = hr[idx], Y[idx]
            scores = model.score_t(batch)
            ls = cfg["label_smoothing"]
            if not opal:  # classic objective, unchanged
                if cfg["loss"] == "ce":
                    tgt = y / y.sum(1, keepdim=True)
                    if ls:
                        tgt = (1 - ls) * tgt + ls / kg.n_ent
                    loss = -(tgt * F.log_softmax(scores, dim=1)).sum(1).mean()
                else:
                    tgt = y * (1 - ls) + ls / kg.n_ent
                    loss = F.binary_cross_entropy_with_logits(scores, tgt)
            else:
                cand = C[idx] if cfg.get("type_constrained") else torch.ones_like(y, dtype=torch.bool)
                ncand = cand.sum(1, keepdim=True).float()
                qw = QW[idx] if cfg.get("prov_weights") or cfg.get("rules") else torch.ones(len(idx), device=DEVICE)
                if cfg["loss"] == "ce":
                    tgt = y / y.sum(1, keepdim=True)
                    if ls:
                        tgt = (1 - ls) * tgt + ls * cand.float() / ncand
                    logp = F.log_softmax(scores.masked_fill(~cand, -1e4), dim=1)
                    per_q = -(tgt * logp).sum(1)
                else:
                    yb = Yb[idx]
                    tgt = yb * (1 - ls) + ls / ncand
                    bce = F.binary_cross_entropy_with_logits(scores, tgt, reduction="none")
                    per_q = (bce * cand).sum(1) / ncand.squeeze(1)
                loss = (per_q * qw).sum() / qw.sum()
                if len(pol):
                    s = model.score_t(pq)
                    thr = s.masked_fill(~PC, float("nan")).nanmedian(dim=1).values
                    sneg = s.gather(1, pn.unsqueeze(1)).squeeze(1)
                    loss = loss + float(cfg["polarity"]) / n_batches * F.softplus(sneg - thr.detach() + 1.0).mean()
            if cfg["n3"]:
                ent = model.entity_representations[0](indices=batch[:, 0])
                rel = model.relation_representations[0](indices=batch[:, 1])
                loss = loss + cfg["n3"] * (_n3(ent) + _n3(rel))
            if hasattr(model, "collect_regularization_term"):
                reg = model.collect_regularization_term()
                if torch.is_tensor(reg):
                    loss = loss + reg
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            if hasattr(model, "post_parameter_update"):
                model.post_parameter_update()
        if valid is not None and epochs is None and ep % EVAL_EVERY == 0:
            # A type-constrained model only learns to separate type-consistent candidates, so it is selected
            # on typed MRR (how it is used); all other models keep raw MRR, as in the original runs.
            kind = "typed" if cfg.get("type_constrained") else "raw"
            mrr = summarize(rank_triples(kg, valid, *model_scorers(model)), kind)["mrr"]
            curve.append((ep, loss.item(), mrr))
            if mrr > best + 1e-4:
                best, best_state, best_epoch, bad = mrr, copy.deepcopy(model.state_dict()), ep, 0
            else:
                bad += 1
                if bad >= PATIENCE:
                    break
            if trial is not None:  # Optuna median pruning on the running best validation MRR
                trial.report(best, ep)
                if trial.should_prune():
                    raise optuna.TrialPruned()
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    info = dict(best_epoch=best_epoch or n_ep, best_valid_mrr=best if best >= 0 else None, epochs_run=ep)
    if log_curve:
        info["curve"] = curve
    return model, info


# ----------------------------------------------------------------------------- stages
def stage_hpo(kg: KG, n_trials):
    train, valid, _ = kg.split(0)
    results = {}
    for model in MODELS:
        t0 = time.time()

        def objective(trial):
            cfg = suggest(trial, model)
            try:
                _, info = train_model(kg, cfg, train, valid, seed=trial.number, trial=trial)
            except optuna.TrialPruned:
                raise
            except Exception as ex:  # noqa: BLE001 - a failing config is a bad trial, not a crash
                print(f"  {model} trial {trial.number} failed: {ex}", flush=True)
                return 0.0
            trial.set_user_attr("best_epoch", info["best_epoch"])
            return info["best_valid_mrr"] or 0.0

        study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=42),
                                    pruner=optuna.pruners.MedianPruner(n_startup_trials=8, n_warmup_steps=60))
        study.optimize(objective, n_trials=n_trials)
        cfg = suggest(optuna.trial.FixedTrial(study.best_params), model)
        n_pruned = sum(t.state == optuna.trial.TrialState.PRUNED for t in study.trials)
        results[model] = dict(best_valid_mrr=study.best_value, config=cfg, trials=len(study.trials), pruned=n_pruned,
                              best_epoch=study.best_trial.user_attrs.get("best_epoch"),
                              seconds=round(time.time() - t0, 1),
                              trial_values=[t.value for t in study.trials])
        print(f"[hpo] {model}: best valid MRR={study.best_value:.3f} ({time.time() - t0:.0f}s, {n_pruned} pruned) {cfg}",
              flush=True)
        (OUT / "hpo_results.json").write_text(json.dumps(results, indent=1))
    return results


def stage_cv(kg: KG, hpo):
    per_split = []
    rel_ranks = collections.defaultdict(lambda: collections.defaultdict(list))
    all_ranks = collections.defaultdict(list)
    for s in range(N_SPLITS):
        train, valid, test = kg.split(s)
        row = dict(split=s, n_train=len(train), n_valid=len(valid), n_test=len(test), models={})
        for b in ("random", "popularity", "pathcount"):
            ranks = rank_triples(kg, test, *baseline_scorers(kg, torch.cat([train, valid]), b))
            row["models"][b] = dict(raw=summarize(ranks, "raw"), typed=summarize(ranks, "typed"))
            all_ranks[b] += ranks
        for model in MODELS:
            m, info = train_model(kg, hpo[model]["config"], train, valid, seed=1000 + s)
            ranks = rank_triples(kg, test, *model_scorers(m))
            row["models"][model] = dict(raw=summarize(ranks, "raw"), typed=summarize(ranks, "typed"),
                                        best_epoch=info["best_epoch"])
            all_ranks[model] += ranks
            del m
        per_split.append(row)
        print(f"[cv] split {s} (test={len(test)}): " +
              ", ".join(f"{k}={v['typed']['mrr']:.3f}" for k, v in row["models"].items()), flush=True)
    for name, ranks in all_ranks.items():
        for x in ranks:
            rel_ranks[name][kg.id_to_relation[x["r"]]].append(x)
    agg = {}
    for name in per_split[0]["models"]:
        agg[name] = {}
        for kind in ("raw", "typed"):
            agg[name][kind] = {met: dict(mean=float(np.mean([r["models"][name][kind][met] for r in per_split])),
                                         std=float(np.std([r["models"][name][kind][met] for r in per_split], ddof=1)))
                               for met in ("mrr", "mr", "hits1", "hits3", "hits10")}
            agg[name][kind + "_tail"] = summarize(all_ranks[name], kind, "tail")
            agg[name][kind + "_head"] = summarize(all_ranks[name], kind, "head")
        eps = [r["models"][name].get("best_epoch") for r in per_split if r["models"][name].get("best_epoch")]
        agg[name]["median_best_epoch"] = int(statistics.median(eps)) if eps else None

    # paired comparison vs the strongest baseline on pooled test ranks (typed reciprocal ranks)
    def rr(name):
        return np.array([0.5 * (1 / x["tail_typed"] + 1 / x["head_typed"]) for x in all_ranks[name]])
    base = max(("popularity", "pathcount"), key=lambda b: agg[b]["typed"]["mrr"]["mean"])
    rng = np.random.default_rng(0)
    paired = {}
    for name in MODELS:
        d = rr(name) - rr(base)
        boots = [rng.choice(d, len(d)).mean() for _ in range(5000)]
        paired[name] = dict(vs=base, mean_diff=float(d.mean()),
                            ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                            wins=int((d > 0).sum()), losses=int((d < 0).sum()), ties=int((d == 0).sum()))
    per_rel = {name: {rel: dict(n=len(xs), **summarize(xs, "typed")) for rel, xs in d.items()}
               for name, d in rel_ranks.items()}
    out = dict(per_split=per_split, aggregate=agg, paired_vs_best_baseline=paired, per_relation_typed=per_rel,
               n_test_triples_pooled=len(all_ranks[MODELS[0]]))
    (OUT / "cv_results.json").write_text(json.dumps(out, indent=1))
    return out


# Relations that assert absence, doubt or non-identity. A prediction whose every short supporting
# path runs through one of these is flagged: KGE treats any edge as similarity evidence.
NEGATIVE_RELATIONS = {"NOT_SAME_AS", "CAUSE_NOT_SUPPORTED", "NO_SIGNIFICANT_REDUCTION_FOR", "NO_CONTROL_OBSERVED_FOR",
                      "NO_CURATIVE_EFFECT_FOR", "TRANSMISSION_NOT_DEMONSTRATED_FOR", "DOUBTFUL_HOST",
                      "HYPOTHESIZED_TO_INFLUENCE"}
PLACE_RELATIONS = {"REPORTED_IN", "PRESENT_IN", "LOCATED_IN", "ORIGINATES_FROM"}
# A predicted edge that the graph already contradicts on the same (head, tail) pair.
# (NO_SIGNIFICANT_REDUCTION_FOR is not opposing: M-05 and S-1 legitimately carry both labels, as
# resistant scions and as rootstocks without significant reduction.)
OPPOSING = {"SHOWED_RESISTANCE_TO": {"MORE_SUSCEPTIBLE_TO"},
            "REDUCED_INCIDENCE_OF": {"NO_CONTROL_OBSERVED_FOR"},
            "REDUCED_SEVERITY_OF": {"NO_CONTROL_OBSERVED_FOR"},
            "HAS_HOST": {"DOUBTFUL_HOST"},
            "CAUSED_BY": {"CAUSE_NOT_SUPPORTED"},
            "ASSOCIATED_WITH_ORGANISM": {"CAUSE_NOT_SUPPORTED"}}
# A predicted edge already implied by a stronger relation on the same pair.
IMPLIED_BY = {"ASSOCIATED_WITH_ORGANISM": {"CAUSED_BY"}, "PATHWAY_FOR": {"CAN_TRANSMIT"}}
# Narrower candidate types for prediction than the ontology's domain/range (which admit any Organism).
PATHOGENIC = ["Pathogen", "AssociatedFungus"]
PRED_DOMAIN = {"PRESENT_IN": PATHOGENIC, "COLONIZES": PATHOGENIC}
PRED_RANGE = {"PATHWAY_FOR": PATHOGENIC, "CAN_TRANSMIT": PATHOGENIC, "SUSPECTED_PATHWAY_FOR": PATHOGENIC,
              "ASSOCIATED_WITH_ORGANISM": PATHOGENIC, "CAUSED_BY": PATHOGENIC}


def explain_paths(G, h, t, kg: KG, k=3, cutoff=3):
    """Up to k shortest undirected paths (<= cutoff hops) as (text, relations) pairs."""
    U = G.to_undirected(as_view=True)
    if h not in U or t not in U:
        return []
    paths = sorted(nx.all_simple_paths(U, h, t, cutoff=cutoff), key=len)[:k]
    out = []
    for p in paths:
        parts, rels = [kg.ent[p[0]]["name"]], []
        for a, b in zip(p, p[1:]):
            if G.has_edge(a, b):
                r = next(iter(G[a][b].values()))["r"]
                parts.append(f"-[{r}]->")
            else:
                r = next(iter(G[b][a].values()))["r"]
                parts.append(f"<-[{r}]-")
            rels.append(r)
            parts.append(kg.ent[b]["name"])
        out.append((" ".join(parts), rels))
    return out


def place_ancestors(kg: KG):
    up = collections.defaultdict(set)
    for h, r, t in kg.semantic:
        if r == "PART_OF":
            up[h].add(t)
    anc = {}
    for x in list(up):
        seen, stack = set(), [x]
        while stack:
            for y in up.get(stack.pop(), ()):
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        anc[x] = seen
    return anc


def categorize(kg: KG, anc, h, rel, t, paths):
    """First matching category, in priority order:

    bertentangan_dengan_klaim   the graph holds an opposing claim on the same pair (e.g. MORE_SUSCEPTIBLE_TO)
    tersirat_hierarki           implied by a report in a sub-region (PART_OF roll-up)
    tersirat_relasi_lebih_kuat  implied by a stronger relation on the same pair (CAUSED_BY => ASSOCIATED_WITH)
    tersirat_laporan_penyakit   organism present where a disease it causes/is associated with is reported
    jalur_relasi_negatif        every short supporting path runs through a negative relation
    kandidat_baru               none of the above: a genuinely new candidate
    """
    pair_rels = {r for (hh, r, tt) in kg.semantic if hh == h and tt == t}
    if pair_rels & OPPOSING.get(rel, set()):
        return "bertentangan_dengan_klaim"
    if rel in PLACE_RELATIONS:
        for (hh, rr, x) in kg.semantic:
            if hh == h and rr == rel and t in anc.get(x, ()):
                return "tersirat_hierarki"
    if pair_rels & IMPLIED_BY.get(rel, set()):
        return "tersirat_relasi_lebih_kuat"
    if rel == "PRESENT_IN":
        diseases = {d for (d, r, o) in kg.semantic if o == h and r in ("CAUSED_BY", "ASSOCIATED_WITH_ORGANISM")}
        for (d, r, x) in kg.semantic:
            if d in diseases and r == "REPORTED_IN" and (x == t or t in anc.get(x, ())):
                return "tersirat_laporan_penyakit"
    if paths and all(any(r in NEGATIVE_RELATIONS for r in rels) for _, rels in paths):
        return "jalur_relasi_negatif"
    return "kandidat_baru"


def stage_final(kg: KG, hpo, cv, top_k_models=3, per_relation=15):
    ranking = sorted(MODELS, key=lambda m: cv["aggregate"][m]["typed"]["mrr"]["mean"], reverse=True)
    chosen = ranking[:top_k_models]
    print(f"[final] ensemble of {chosen}", flush=True)
    models = {}
    for name in chosen:
        ep = cv["aggregate"][name]["median_best_epoch"] or 200
        m, _ = train_model(kg, hpo[name]["config"], kg.sem_mapped, None, seed=7, epochs=ep)
        models[name] = m
        torch.save(m.state_dict(), OUT / f"model_{name}.pt")
        with torch.no_grad():
            emb = m.entity_representations[0](indices=None).detach().cpu()
        emb = torch.view_as_real(emb).flatten(1) if emb.is_complex() else emb
        with open(OUT / f"entity_embeddings_{name}.tsv", "w", encoding="utf8") as f:
            for i in range(kg.n_ent):
                f.write(kg.id_to_entity[i] + "\t" + " ".join(f"{x:.5f}" for x in emb[i].tolist()) + "\n")

    G = nx.MultiDiGraph()
    for h, r, t in kg.semantic:
        G.add_edge(h, t, r=r)
    anc = place_ancestors(kg)
    preds, queries = [], []
    for rel in TARGET_RELATIONS:
        rid = kg.relation_to_id[rel]
        dmask = kg._mask(PRED_DOMAIN[rel]) if rel in PRED_DOMAIN else kg.dom_mask[rid]
        rmask = kg._mask(PRED_RANGE[rel]) if rel in PRED_RANGE else kg.rng_mask[rid]
        heads = [i for i in range(kg.n_ent) if dmask[i] and kg.is_domain_entity[i]]
        tails = [i for i in range(kg.n_ent) if rmask[i] and kg.is_domain_entity[i]]
        if not heads or not tails:
            continue
        H, T_ = torch.tensor(heads), torch.tensor(tails)
        known = torch.zeros(len(heads), len(tails), dtype=torch.bool)
        for i, h in enumerate(heads):
            for j, t in enumerate(tails):
                if t in kg.true_t[(h, rid)] or h == t:
                    known[i, j] = True
        per_model = {}
        for name, m in models.items():
            st, sh = model_scorers(m)
            S_t = st(torch.stack([H, torch.full_like(H, rid)], 1)).float().cpu()[:, T_]  # [|H|, |T|]
            S_h = sh(torch.stack([torch.full_like(T_, rid), T_], 1)).float().cpu()[:, H].T  # [|H|, |T|]
            # rank of each candidate among unknown candidates of the same query (tail query / head query)
            tail_rank = S_t.masked_fill(known, -math.inf).argsort(1, descending=True).argsort(1) + 1
            head_rank = S_h.masked_fill(known, -math.inf).argsort(0, descending=True).argsort(0) + 1
            per_model[name] = (tail_rank, head_rank, S_t)
        ens = torch.zeros(len(heads), len(tails))
        for name in chosen:
            tr_, hr_, _ = per_model[name]
            ens += 0.5 * (1.0 / tr_.float() + 1.0 / hr_.float())
        ens = (ens / len(chosen)).masked_fill(known, -1.0)
        # per-query ranked lists for curator questions
        for direction, anchor, qrel in KEY_QUERIES:
            if qrel != rel or anchor not in kg.entity_to_id:
                continue
            a = kg.entity_to_id[anchor]
            if direction == "tail" and a in heads:
                i = heads.index(a)
                rr = sum(1.0 / per_model[n][0][i].float() for n in chosen) / len(chosen)
                rr = rr.masked_fill(known[i], -1.0)
                cand = [(tails[j], j) for j in torch.argsort(rr, descending=True)[:12].tolist() if rr[j] >= 0]
                items = [(anchor, kg.id_to_entity[e], dict(zip(chosen, [int(per_model[n][0][i, j]) for n in chosen])),
                          float(rr[j])) for e, j in cand]
            elif direction == "head" and a in tails:
                j = tails.index(a)
                rr = sum(1.0 / per_model[n][1][:, j].float() for n in chosen) / len(chosen)
                rr = rr.masked_fill(known[:, j], -1.0)
                cand = [(heads[i], i) for i in torch.argsort(rr, descending=True)[:12].tolist() if rr[i] >= 0]
                items = [(kg.id_to_entity[e], anchor, dict(zip(chosen, [int(per_model[n][1][i, j]) for n in chosen])),
                          float(rr[i])) for e, i in cand]
            else:
                continue
            ranked = []
            for hl, tl, ranks, score in items:
                paths = explain_paths(G, hl, tl, kg)
                ranked.append(dict(head=hl, head_name=kg.ent[hl]["name"], tail=tl, tail_name=kg.ent[tl]["name"],
                                   score=round(score, 4), model_ranks=ranks,
                                   category=categorize(kg, anc, hl, rel, tl, paths), paths=[p for p, _ in paths]))
            queries.append(dict(direction=direction, anchor=anchor, anchor_name=kg.ent[anchor]["name"], relation=rel,
                                n_candidates=int((~known[i]).sum()) if direction == "tail" else int((~known[:, j]).sum()),
                                ranked=ranked))
        flat = torch.argsort(ens.flatten(), descending=True)[:per_relation]
        for k, idx in enumerate(flat.tolist(), 1):
            i, j = divmod(idx, len(tails))
            if ens[i, j] < 0:
                break
            h, t = heads[i], tails[j]
            hl, tl = kg.id_to_entity[h], kg.id_to_entity[t]
            detail = {name: dict(tail_rank=int(per_model[name][0][i, j]), head_rank=int(per_model[name][1][i, j]),
                                 score=round(float(per_model[name][2][i, j]), 4)) for name in chosen}
            paths = explain_paths(G, hl, tl, kg)
            preds.append(dict(
                relation=rel, head=hl, head_name=kg.ent[hl]["name"], tail=tl, tail_name=kg.ent[tl]["name"],
                rank_in_relation=k, ensemble_score=round(float(ens[i, j]), 4), models=detail,
                n_tail_candidates=int((~known[i]).sum()), n_head_candidates=int((~known[:, j]).sum()),
                agreement=sum(1 for v in detail.values() if v["tail_rank"] <= 3 or v["head_rank"] <= 3),
                category=categorize(kg, anc, hl, rel, tl, paths), paths=[p for p, _ in paths]))
    (OUT / "predictions.json").write_text(json.dumps(dict(ensemble=chosen, model_ranking=ranking, predictions=preds,
                                                          queries=queries), ensure_ascii=False, indent=1),
                                          encoding="utf8")
    with open(OUT / "predictions.tsv", "w", encoding="utf8") as f:
        f.write("relation\trank\thead\ttail\tensemble_score\tmodels_agreeing_top3\tcategory\tbest_path\n")
        for p in preds:
            f.write(f"{p['relation']}\t{p['rank_in_relation']}\t{p['head_name']}\t{p['tail_name']}\t"
                    f"{p['ensemble_score']}\t{p['agreement']}/{len(chosen)}\t{p['category']}\t{(p['paths'] or [''])[0]}\n")
    cats = collections.Counter(p["category"] for p in preds)
    print(f"[final] wrote {len(preds)} predictions {dict(cats)}", flush=True)
    return preds


def stage_ablation(kg: KG, hpo, cv, seeds=(11, 12)):
    """Does the enrichment help complete the ORIGINAL curated graph?

    Leave-one-out over curated triples whose head and tail keep at least one other curated edge.
    The best CV model (fixed config/epochs) is trained twice per held-out triple: on curated triples
    only, and on curated + enrichment triples. Same filtering (all known triples) in both conditions.
    """
    best = max(MODELS, key=lambda m: cv["aggregate"][m]["typed"]["mrr"]["mean"])
    cfg, ep = hpo[best]["config"], cv["aggregate"][best]["median_best_epoch"] or 200
    curated = [i for i, trip in enumerate(kg.semantic) if "curated" in kg.layer_of[trip]]
    cur_set = set(curated)
    deg = collections.Counter()
    for i in curated:
        h, _, t = kg.semantic[i]
        deg[h] += 1
        deg[t] += 1
    eligible = [i for i in curated if deg[kg.semantic[i][0]] > 1 and deg[kg.semantic[i][2]] > 1]
    cur_ents = {x for i in curated for x in (kg.semantic[i][0], kg.semantic[i][2])}
    bg_keep = torch.tensor([kg.id_to_entity[int(h)] in cur_ents or kg.id_to_entity[int(h)].startswith("class:")
                            for h in kg.bg_mapped[:, 0]])
    # rank only among entities that exist in the curated graph, in both conditions
    cand = torch.tensor([kg.id_to_entity[i] in cur_ents for i in range(kg.n_ent)])
    full_bg = kg.bg_mapped
    out = []
    t0 = time.time()
    for n, i in enumerate(eligible, 1):
        test = kg.sem_mapped[i:i + 1]
        row = dict(triple=list(kg.semantic[i]))
        for cond in ("curated_only", "curated_plus_enrichment"):
            idx = [j for j in (cur_set if cond == "curated_only" else range(len(kg.semantic))) if j != i]
            train = kg.sem_mapped[sorted(idx)]
            kg.bg_mapped = full_bg[bg_keep] if cond == "curated_only" else full_bg
            ranks = []
            for sd in seeds:
                m, _ = train_model(kg, cfg, train, None, seed=sd, epochs=ep)
                ranks += rank_triples(kg, test, *model_scorers(m), cand_mask=cand)
                del m
            kg.bg_mapped = full_bg
            row[cond] = dict(typed_rr=float(np.mean([0.5 * (1 / x["tail_typed"] + 1 / x["head_typed"]) for x in ranks])),
                             raw_rr=float(np.mean([0.5 * (1 / x["tail_raw"] + 1 / x["head_raw"]) for x in ranks])),
                             typed_hits3=float(np.mean([(x["tail_typed"] <= 3) + (x["head_typed"] <= 3) for x in ranks]) / 2))
        out.append(row)
        if n % 10 == 0:
            print(f"[ablation] {n}/{len(eligible)} ({time.time() - t0:.0f}s)", flush=True)
    summ = {}
    rng = np.random.default_rng(0)
    for key in ("typed_rr", "raw_rr", "typed_hits3"):
        a = np.array([r["curated_only"][key] for r in out])
        b = np.array([r["curated_plus_enrichment"][key] for r in out])
        d = b - a
        boots = [rng.choice(d, len(d)).mean() for _ in range(5000)]
        summ[key] = dict(curated_only=float(a.mean()), curated_plus_enrichment=float(b.mean()), diff=float(d.mean()),
                         ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                         better=int((d > 0).sum()), worse=int((d < 0).sum()), same=int((d == 0).sum()))
    res = dict(model=best, config=cfg, epochs=ep, seeds=list(seeds), n_heldout=len(out), summary=summ, per_triple=out)
    (OUT / "ablation_enrichment.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf8")
    print(f"[ablation] {best}: typed MRR curated-only {summ['typed_rr']['curated_only']:.3f} -> "
          f"with enrichment {summ['typed_rr']['curated_plus_enrichment']:.3f} (n={len(out)})", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["hpo", "cv", "final", "ablation", "all"])
    ap.add_argument("--trials", type=int, default=40)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    kg = KG()
    print(f"device={DEVICE} ({torch.cuda.get_device_name(0) if DEVICE == 'cuda' else 'cpu'}) entities={kg.n_ent} "
          f"relations={kg.n_rel} semantic={len(kg.semantic)} background={len(kg.background)}", flush=True)
    t0 = time.time()
    hpo = stage_hpo(kg, args.trials) if args.stage in ("hpo", "all") else \
        json.loads((OUT / "hpo_results.json").read_text())
    if args.stage in ("cv", "all"):
        cv = stage_cv(kg, hpo)
    else:
        cv = json.loads((OUT / "cv_results.json").read_text()) if args.stage in ("final", "ablation") else None
    if args.stage in ("final", "all"):
        stage_final(kg, hpo, cv)
    if args.stage in ("ablation", "all"):
        stage_ablation(kg, hpo, cv)
    print(f"done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
