"""Standalone interactive view of the merged graph (curated + enrichment + KGE predictions).

Writes kg/out/graph_view.html (vis-network via pyvis). Open it in a browser; no Neo4j needed.
Node colour = entity group (8 groups, fixed palette order); dashed blue edges = KGE predictions.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from pyvis.network import Network

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_kg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GROUPS = {  # entity_type -> display group (<= 8 groups, palette slots in fixed order)
    "Disease": "Disease", "Pathogen": "Organism", "HostPlant": "Organism", "AssociatedFungus": "Organism",
    "BiocontrolAgent": "Organism", "Isolate": "Organism", "Taxon": "Organism",
    "Place": "Place", "Symptom": "Symptom",
    "Intervention": "Intervention / process", "Process": "Intervention / process",
    "DetectionMethod": "Method / genome / metric", "GeneticFeature": "Method / genome / metric",
    "ResearchMetric": "Method / genome / metric",
    "PlantPart": "Plant part / material", "PlantMaterial": "Plant part / material", "Cultivar": "Plant part / material",
    "Trait": "Other", "EnvironmentalFactor": "Other", "Propagule": "Other",
}
# Reference categorical palette in its fixed slot order. Every node also carries a text label and a
# type tooltip, so identity never rests on colour alone (8 groups exceed the 3-slot all-pairs limit).
PALETTE = {"Organism": "#2a78d6", "Disease": "#eb6834", "Place": "#1baf7a", "Symptom": "#eda100",
           "Intervention / process": "#e87ba4", "Plant part / material": "#008300",
           "Method / genome / metric": "#6250d6", "Other": "#e34948"}


def main():
    m = build_kg.build()
    ents = {e["id"]: e for e in m["base_entities"] + m["entities"]}
    layer = {e["id"]: "curated" for e in m["base_entities"]}
    layer.update({e["id"]: "enrichment" for e in m["entities"]})
    net = Network(height="900px", width="100%", directed=True, bgcolor="#fcfcfb", font_color="#0b0b0b",
                  cdn_resources="remote")
    net.barnes_hut(gravity=-6000, central_gravity=0.25, spring_length=120)
    deg = {}
    claims = m["base_claims"] + m["claims"]
    for c in claims:
        for k in ("subject_uri", "object_uri"):
            i = c[k].split(":")[-1]
            deg[i] = deg.get(i, 0) + 1
    for eid, e in ents.items():
        if eid not in deg:
            continue
        g = GROUPS[e["entity_type"]]
        net.add_node(eid, label=e["name"], color=PALETTE[g], size=12 + 3 * min(deg[eid], 30) ** 0.8, font={"size": 16},
                     title=f"{e['name']}\n{e['entity_type']} ({g}) · {layer[eid]}\naliases: {', '.join(e['aliases']) or '-'}",
                     borderWidth=2 if layer[eid] == "curated" else 1)
    seen = set()
    for c in claims:
        h, t = c["subject_uri"].split(":")[-1], c["object_uri"].split(":")[-1]
        key = (h, c["predicate"], t)
        if key in seen:
            continue
        seen.add(key)
        cur = c["dataset_id"] == build_kg.E.BASE_DATASET_ID
        net.add_edge(h, t, label=c["predicate"] if c["predicate"] not in ("PART_OF", "PRESENT_IN") else "",
                     title=f"{c['predicate']}\n{c['statement']}\n[{', '.join(c['source_ids'])}] {c['evidence_type']}",
                     color="#52514e" if cur else "#a8a7a0", width=1.6 if cur else 1.0, arrows="to",
                     font={"size": 9, "color": "#52514e"})
    pred_path = ROOT / "kg" / "out" / "kge" / "predictions.json"
    if pred_path.exists():
        for p in json.loads(pred_path.read_text(encoding="utf8"))["predictions"]:
            if p["head"] in deg and p["tail"] in deg and p["rank_in_relation"] <= 5:
                net.add_edge(p["head"], p["tail"], label=f"? {p['relation']}", dashes=True, color="#2a78d6",
                             width=1.2, arrows="to", font={"size": 9, "color": "#2a78d6"},
                             title=f"KGE prediction (not a fact)\n{p['relation']} score {p['ensemble_score']}\n"
                                   + "\n".join(p["paths"][:2]))
    out = ROOT / "kg" / "out" / "graph_view.html"
    net.write_html(str(out), notebook=False)
    legend = "".join(f'<span style="display:inline-flex;align-items:center;margin-right:14px">'
                     f'<span style="width:11px;height:11px;border-radius:50%;background:{c};margin-right:5px"></span>{g}</span>'
                     for g, c in PALETTE.items())
    html = out.read_text(encoding="utf8").replace(
        "<body>", '<body><div style="font:13px system-ui,sans-serif;color:#0b0b0b;padding:10px 16px">'
                  "<b>VSD knowledge graph</b> · curated (dark edges) + enrichment (light edges) + "
                  '<span style="color:#2a78d6">KGE predictions (dashed, hypotheses)</span><br>' + legend + "</div>", 1)
    out.write_text(html, encoding="utf8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
