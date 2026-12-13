"""Local GraphRAG over the VSD knowledge graph (Ollama: qwen3-embedding for retrieval, a local chat LLM).

Retrieval for a question:
  1. entity linking: names/aliases found in the question + top embedding matches
  2. claim subgraph: claims touching the linked entities (1-hop), ranked by embedding similarity
  3. optional text chunks (vector search) and optional KGE-predicted links (flagged as hypotheses)
Generation: the LLM must answer only from the context, cite claim ids, and mark predicted links.

Library use:  from graphrag import GraphRAG;  rag = GraphRAG(); rag.answer("What causes VSD?")
CLI:          .venv/Scripts/python kg/scripts/graphrag.py "What causes cassava witches' broom?"
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_kg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "graphrag"
OLLAMA = "http://localhost:11434"
EMB_MODEL = "qwen3-embedding:0.6b"
LLM_MODEL = "ornith-1.5:9b"
QUERY_INSTRUCT = "Instruct: Given a question about plant diseases, retrieve relevant facts\nQuery: "

# English labels for Indonesian entity names, used for answer matching and as extra aliases
EN = {"Jawa": "Java", "Kamboja": "Cambodia", "Tiongkok": "China", "Filipina": "Philippines",
      "Amerika Serikat": "United States", "Asia Tenggara": "Southeast Asia", "Amerika Selatan": "South America",
      "Amerika Utara": "North America", "Guyana Prancis": "French Guiana", "Brasil": "Brazil",
      "Malaysia Barat": "West Malaysia", "Sumatera Barat": "West Sumatra", "Sulawesi Selatan": "South Sulawesi",
      "Lombok Utara": "North Lombok", "Nusa Tenggara Barat": "West Nusa Tenggara", "Papua Nugini": "Papua New Guinea",
      "Klorosis": "chlorosis", "Nekrosis": "necrosis", "Layu": "wilt", "Gugur daun": "leaf fall",
      "Kematian cabang": "branch dieback", "Kematian tanaman": "plant death", "Tepi daun hangus": "leaf scorch",
      "Pertumbuhan kerdil": "stunting", "Kanker batang": "canker", "Nekrosis pembuluh": "vascular necrosis",
      "Garis cokelat xilem": "vascular streaking", "Xilem": "xylem", "Epidermis batang": "epidermis",
      "Daun kakao": "leaf", "Batang kakao": "stem", "Bibit kakao": "seedling", "Biji kakao": "seed",
      "Fitoplasma": "phytoplasma", "Kota Padang": "Padang", "Angin": "wind", "Air bebas": "free water"}


def _post(path, payload, timeout=600, retries=5):
    """POST to Ollama. Server errors (5xx) and dropped connections are retried with backoff, because Ollama
    restarts a crashed model runner on the next request (e.g. after a transient out-of-memory)."""
    data = json.dumps(payload).encode()
    for attempt in range(retries + 1):
        req = urllib.request.Request(OLLAMA + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:  # subclass of URLError, so it is caught first
            if e.code < 500 or attempt == retries:
                raise
            err = f"HTTP {e.code}"
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if attempt == retries:
                raise
            err = repr(e)
        wait = 15 * 2 ** attempt
        print(f"[ollama] {path} failed ({err}); retry {attempt + 1}/{retries} in {wait}s", file=sys.stderr,
              flush=True)
        time.sleep(wait)


def embed(texts, batch=64):
    out = []
    for i in range(0, len(texts), batch):
        out += _post("/api/embed", {"model": EMB_MODEL, "input": texts[i:i + batch]})["embeddings"]
    X = np.array(out, dtype=np.float32)
    return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)


def chat(system, user, max_tokens=400):
    d = _post("/api/chat", {"model": LLM_MODEL, "think": False, "stream": False,
                            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                            "options": {"temperature": 0, "num_predict": max_tokens, "seed": 0}})
    return d["message"]["content"].strip()


def surface_forms(ent):
    names = [ent["name"]] + list(ent.get("aliases", []))
    base = re.sub(r"\s*\(.*?\)\s*", " ", ent["name"]).strip()   # "Acer (genus)" -> "Acer"
    names.append(base)
    if ent["name"] in EN:
        names.append(EN[ent["name"]])
    return sorted({n for n in names if len(n) >= 3}, key=len, reverse=True)


SYSTEM = (
    "You are a plant-pathology assistant. Answer ONLY from the context facts. Each fact has an id in square "
    "brackets; cite the ids you use. Facts marked HYPOTHESIS are machine-predicted links that have not been "
    "verified: you may mention them only as unverified predictions, never as established facts. Use the entity "
    "names as they appear in the context. If the context does not contain the answer, say you do not know.")
SYSTEM_NO_CONTEXT = "You are a plant-pathology assistant. Answer the question concisely and factually."
# Limited-hypothesis variant: the model may pass on at most one KGE prediction, the one the facts support best.
SYSTEM_PICK = SYSTEM + (" Mention at most ONE hypothesis: the one best supported by the context facts, as an "
                        "unverified prediction. If no hypothesis is supported by the facts, mention none.")


class GraphRAG:
    def __init__(self, claims=None, use_chunks=True):
        m = build_kg.build()
        self.ent = {e["id"]: e for e in m["base_entities"] + m["entities"]}
        self.claims = claims if claims is not None else m["base_claims"] + m["claims"]
        self.chunks = m["base_chunks"] + m["chunks"]
        self.use_chunks = use_chunks
        OUT.mkdir(parents=True, exist_ok=True)
        cache = OUT / "index.npz"
        ent_ids = list(self.ent)
        chunk_ids = [c["id"] for c in self.chunks]
        all_claims = m["base_claims"] + m["claims"]
        claim_ids = [c["id"] for c in all_claims]
        if cache.exists():
            d = np.load(cache, allow_pickle=True)
            ok = list(d["ent_ids"]) == ent_ids and list(d["claim_ids"]) == claim_ids
        else:
            ok = False
        if not ok:
            E = embed([f"{e['name']} ({'; '.join(e['aliases'])})" if e["aliases"] else e["name"]
                       for e in self.ent.values()])
            C = embed([f"{c['statement']} ({c['predicate']})" for c in all_claims])
            K = embed([f"{c['title']}. {c['text']}" for c in self.chunks])
            np.savez(cache, ent_ids=np.array(ent_ids), claim_ids=np.array(claim_ids),
                     chunk_ids=np.array(chunk_ids), E=E, C=C, K=K)
            d = np.load(cache, allow_pickle=True)
        self.E, self.ent_ids = d["E"], list(d["ent_ids"])
        self.C_all, self.claim_ids_all = d["C"], list(d["claim_ids"])
        self.K, self.chunk_ids = d["K"], list(d["chunk_ids"])
        self.claim_row = {cid: i for i, cid in enumerate(self.claim_ids_all)}
        self.forms = {eid: surface_forms(e) for eid, e in self.ent.items()}

    # ------------------------------------------------------------------ retrieval
    def link(self, question, qv, k=3, thr=0.55):
        ql = question.lower()
        found = [eid for eid, forms in self.forms.items()
                 if any(re.search(r"(?<!\w)" + re.escape(f.lower()) + r"(?!\w)", ql) for f in forms)]
        sims = self.E @ qv
        for j in np.argsort(-sims)[:k]:
            if sims[j] >= thr and self.ent_ids[j] not in found:
                found.append(self.ent_ids[j])
        return found

    def retrieve(self, question, predictions=(), n_claims=30, n_chunks=3):
        qv = embed([QUERY_INSTRUCT + question])[0]
        linked = self.link(question, qv)
        lset = set(linked)
        cand = [c for c in self.claims if c["subject_uri"].split(":")[-1] in lset
                or c["object_uri"].split(":")[-1] in lset]
        cand.sort(key=lambda c: -float(self.C_all[self.claim_row[c["id"]]] @ qv))
        facts = []
        for c in cand[:n_claims]:
            h, t = c["subject_uri"].split(":")[-1], c["object_uri"].split(":")[-1]
            facts.append(f"[{c['id']}] {self.ent[h]['name']} {c['predicate']} {self.ent[t]['name']}. "
                         f"\"{c['statement']}\" (evidence: {c['evidence_type']}; sources: {', '.join(c['source_ids'])})")
        hyp = []
        for i, p in enumerate(predictions, 1):
            if p["head"] in lset or p["tail"] in lset:
                hyp.append(f"[P{i}] HYPOTHESIS (KGE-predicted, score {p['score']:.2f}, unverified): "
                           f"{self.ent[p['head']]['name']} {p['relation']} {self.ent[p['tail']]['name']}")
        chunks = []
        if self.use_chunks and n_chunks:
            for j in np.argsort(-(self.K @ qv))[:n_chunks]:
                ch = self.chunks[j]
                chunks.append(f"[{ch['id']}] {ch['text']} (sources: {', '.join(ch['source_ids'])})")
        return dict(linked=linked, facts=facts, hypotheses=hyp, chunks=chunks)

    def answer(self, question, predictions=(), mode="graph", n_claims=30, n_chunks=3, system=SYSTEM):
        """mode: graph (claims [+chunks] [+hypotheses]), vector (chunks only), none (LLM only).
        system: prompt for the graph mode (e.g. SYSTEM_PICK to limit how many hypotheses are passed on)."""
        if mode == "none":
            return dict(answer=chat(SYSTEM_NO_CONTEXT, question), context=None)
        if mode == "vector":
            qv = embed([QUERY_INSTRUCT + question])[0]
            chunks = [f"[{self.chunks[j]['id']}] {self.chunks[j]['text']}" for j in np.argsort(-(self.K @ qv))[:6]]
            ctx = "Context:\n" + "\n".join(chunks)
            return dict(answer=chat(SYSTEM, f"{ctx}\n\nQuestion: {question}"), context=dict(chunks=chunks))
        r = self.retrieve(question, predictions, n_claims=n_claims, n_chunks=n_chunks)
        parts = []
        if r["facts"]:
            parts.append("Facts from the knowledge graph:\n" + "\n".join(r["facts"]))
        if r["hypotheses"]:
            parts.append("Machine-predicted links (HYPOTHESES, not verified):\n" + "\n".join(r["hypotheses"]))
        if r["chunks"]:
            parts.append("Text passages:\n" + "\n".join(r["chunks"]))
        ctx = "\n\n".join(parts) if parts else "(no context found)"
        return dict(answer=chat(system, f"{ctx}\n\nQuestion: {question}"), context=r)


def unload():
    for model in (LLM_MODEL, EMB_MODEL):
        try:
            if "embed" in model:
                _post("/api/embed", {"model": model, "input": "x", "keep_alive": 0})
            else:
                _post("/api/generate", {"model": model, "keep_alive": 0})
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    rag = GraphRAG()
    q = " ".join(sys.argv[1:]) or "What causes vascular streak dieback of cacao?"
    for mode in ("none", "graph"):
        out = rag.answer(q, mode=mode)
        print(f"--- {mode}\n{out['answer']}\n")
