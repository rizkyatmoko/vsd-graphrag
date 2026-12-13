"""Embed entity descriptions with a local multilingual embedding model (Ollama) for OPAL's text init.

Writes kg/out/kge/entity_text_emb.npz  (keys: ids, emb [N, D], model)
Usage: .venv/Scripts/python kg/scripts/text_embed.py [--model qwen3-embedding:0.6b]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_kg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "kg" / "out" / "kge"
OLLAMA = "http://localhost:11434/api/embed"

TYPE_TEXT = {  # short English glosses so the embedding sees the role of the entity
    "Disease": "plant disease", "HostPlant": "host plant", "Pathogen": "plant pathogen",
    "AssociatedFungus": "fungus associated with disease", "BiocontrolAgent": "biological control agent",
    "Isolate": "research isolate", "Taxon": "taxonomic group", "Place": "geographic place", "Symptom": "disease symptom",
    "Intervention": "disease management intervention", "Process": "spread process", "DetectionMethod": "detection method",
    "GeneticFeature": "genomic feature", "ResearchMetric": "research metric", "PlantPart": "plant part",
    "PlantMaterial": "plant material", "Cultivar": "cocoa clone or cultivar", "Trait": "plant trait",
    "EnvironmentalFactor": "environmental factor", "Propagule": "fungal propagule",
}


def entity_texts():
    m = build_kg.build()
    rows = []
    for e in m["base_entities"] + m["entities"]:
        alias = f" ({'; '.join(e['aliases'])})" if e["aliases"] else ""
        rows.append((e["id"], f"{e['name']}{alias}. {TYPE_TEXT.get(e['entity_type'], e['entity_type'])}."))
    parents, _ = build_kg.load_ontology()
    classes = set(parents) | {p for ps in parents.values() for p in ps} | {e[2] for e in []}
    for e in m["base_entities"] + m["entities"]:
        classes.add(e["entity_type"])
    for c in sorted(classes):
        rows.append(("class:" + c, f"Ontology class: {c}."))
    return rows


def embed(texts, model, batch=64):
    out = []
    for i in range(0, len(texts), batch):
        req = urllib.request.Request(OLLAMA, data=json.dumps({"model": model, "input": texts[i:i + batch]}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            out += json.loads(r.read())["embeddings"]
    return np.array(out, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-embedding:0.6b")
    args = ap.parse_args()
    rows = entity_texts()
    emb = embed([t for _, t in rows], args.model)
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez(OUT / "entity_text_emb.npz", ids=np.array([i for i, _ in rows]), emb=emb, model=args.model,
             texts=np.array([t for _, t in rows]))
    print(f"embedded {len(rows)} entities/classes with {args.model}: {emb.shape}")
    # release the model from VRAM for training
    urllib.request.urlopen(urllib.request.Request(OLLAMA, data=json.dumps(
        {"model": args.model, "input": "x", "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"}))


if __name__ == "__main__":
    main()
