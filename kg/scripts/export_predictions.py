"""Turn KGE predictions into an idempotent Cypher script (05_import_kge_predictions.cypher).

Predictions are kept apart from curated knowledge:
  (:VSDResource:PredictedClaim {status:'kandidat_belum_diverifikasi', evidence_type:'prediksi_kge'})
     -[:PREDICTS_SUBJECT]->(head)  -[:PREDICTS_OBJECT]->(tail)  -[:GENERATED_BY]->(:KGERun)
  (head)-[:KGE_PREDICTED {predicate, ensemble_score, prediction_uri}]->(tail)
They never get a curated relationship type (REPORTED_IN, HAS_HOST, ...) or a Claim label.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_kg import cy  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
KGE = ROOT / "kg" / "out" / "kge"
NS = "urn:vsd-kakao:"
RUN_ID = "kge-2026-11-08"


def main():
    P = json.loads((KGE / "predictions.json").read_text(encoding="utf8"))
    cv = json.loads((KGE / "cv_results.json").read_text(encoding="utf8"))
    hpo = json.loads((KGE / "hpo_results.json").read_text(encoding="utf8"))
    agg = cv["aggregate"]
    run = {
        "uri": f"{NS}kge-run:{RUN_ID}", "id": RUN_ID, "created_on": "2026-11-08",
        "ensemble_models": P["ensemble"], "model_ranking": P["model_ranking"],
        "library": "PyKEEN 1.11.1 / PyTorch 2.11 (CUDA, RTX 5060 Ti)",
        "protocol": "5 random 70/15/15 splits of claim-backed triples; filtered, realistic, both-sided ranks; typed = candidates restricted to ontology domain/range",
        "cv_typed_mrr": json.dumps({k: round(v["typed"]["mrr"]["mean"], 4) for k, v in agg.items()}),
        "cv_typed_hits10": json.dumps({k: round(v["typed"]["hits10"]["mean"], 4) for k, v in agg.items()}),
        "hyperparameters": json.dumps({k: v["config"] for k, v in hpo.items()}),
        "note": "Prediksi adalah kandidat hipotesis untuk kurasi; bukan klaim berbukti dan tidak memiliki sumber pustaka.",
    }
    # Optional post-hoc literature checks of individual predictions (kept on the prediction, never
    # promoted to a curated Claim automatically).
    chk_path = ROOT / "kg" / "enrichment" / "prediction_literature_checks.json"
    checks = {}
    if chk_path.exists():
        for c in json.loads(chk_path.read_text(encoding="utf8"))["checks"]:
            checks[(c["head"], c["relation"], c["tail"])] = c
    # Union of (a) the global top-k per relation and (b) the per-query rankings for curator questions.
    by_key = {}
    for p in P["predictions"]:
        by_key[(p["head"], p["relation"], p["tail"])] = dict(
            head_name=p["head_name"], tail_name=p["tail_name"], rank_in_relation=p["rank_in_relation"],
            ensemble_score=p["ensemble_score"], models_agreeing_top3=p["agreement"],
            model_detail=json.dumps(p["models"]), explanation_paths=p["paths"],
            category=p.get("category", "kandidat_baru"), query_rankings=[], view="global")
    for q in P.get("queries", []):
        label = (f"{q['anchor_name']} {q['relation']} ?" if q["direction"] == "tail"
                 else f"? {q['relation']} {q['anchor_name']}")
        for rank, x in enumerate(q["ranked"][:10], 1):
            key = (x["head"], q["relation"], x["tail"])
            entry = f"{label} #{rank} (skor {x['score']:.3f})"
            if key in by_key:
                by_key[key]["query_rankings"].append(entry)
                by_key[key]["view"] = "global+query"
            else:
                by_key[key] = dict(head_name=x["head_name"], tail_name=x["tail_name"], rank_in_relation=None,
                                   ensemble_score=x["score"], models_agreeing_top3=None,
                                   model_detail=json.dumps(x["model_ranks"]), explanation_paths=x["paths"],
                                   category=x["category"], query_rankings=[entry], view="query")
    rows = []
    for i, ((h, r, t), v) in enumerate(by_key.items(), 1):
        row = {
            "uri": f"{NS}prediction:{RUN_ID}:P{i:03d}", "id": f"P{i:03d}", "predicate": r,
            "subject_uri": f"{NS}entity:{h}", "object_uri": f"{NS}entity:{t}",
            "statement": f"Prediksi KGE: {v['head_name']} {r} {v['tail_name']}",
            "rank_in_relation": v["rank_in_relation"], "ensemble_score": v["ensemble_score"],
            "models_agreeing_top3": v["models_agreeing_top3"], "model_detail": v["model_detail"],
            "explanation_paths": v["explanation_paths"], "query_rankings": v["query_rankings"], "view": v["view"],
            "status": "kandidat_belum_diverifikasi", "category": v["category"],
            "evidence_type": "prediksi_kge", "kge_run": RUN_ID,
        }
        c = checks.get((h, r, t))
        if c:
            row.update(literature_check_status=c["status"], literature_check_note=c["note"],
                       literature_check_urls=[s["url"] for s in c["sources"]],
                       literature_check_sources=[s["citation"] for s in c["sources"]],
                       literature_checked_on=c["checked_on"])
        rows.append(row)
    (KGE / "predictions_export_summary.json").write_text(json.dumps(dict(
        n_rows=len(rows), n_global=sum(1 for r in rows if r["view"] != "query"),
        n_query_only=sum(1 for r in rows if r["view"] == "query"),
        n_with_literature_check=sum(1 for r in rows if "literature_check_status" in r)), indent=1), encoding="utf8")
    batch = 70
    batches = [rows[i:i + batch] for i in range(0, len(rows), batch)]
    L = ["// KGE link predictions. Run AFTER 04_import_enrichment.cypher. Idempotent (MERGE on uri).",
         "// Predictions are hypotheses for curation, stored apart from curated Claim nodes.",
         f"// {len(batches) + 1} statements: run them in order (or all at once with kg/scripts/load_neo4j.py).",
         "// Statement 1: the KGE run node.",
         f"MERGE (run:VSDResource:KGERun {{uri: {cy(run['uri'])}}})",
         f"SET run += {cy(run)}",
         "WITH run",
         "MATCH (d:VSDResource:Dataset) WHERE d.id IN ['vsd-kakao-2026-10-30', 'vsd-kakao-enrichment-2026-11-08']",
         "MERGE (run)-[:TRAINED_ON]->(d)",
         "RETURN run.id AS kge_run, count(d) AS datasets_linked;", ""]
    for bi, part in enumerate(batches, 2):
        L += [f"// Statement {bi}: predictions {part[0]['id']}-{part[-1]['id']}.",
              f"MATCH (run:VSDResource:KGERun {{uri: {cy(run['uri'])}}})",
              "UNWIND ["]
        L.append(",\n".join("  " + cy(r) for r in part))
        L += ["] AS row",
              "MATCH (a:VSDResource:Entity {uri: row.subject_uri})",
              "MATCH (b:VSDResource:Entity {uri: row.object_uri})",
              "MERGE (p:VSDResource:PredictedClaim {uri: row.uri})",
              "SET p += row",
              "MERGE (p)-[:GENERATED_BY]->(run)",
              "MERGE (p)-[:PREDICTS_SUBJECT]->(a)",
              "MERGE (p)-[:PREDICTS_OBJECT]->(b)",
              "MERGE (a)-[k:KGE_PREDICTED {prediction_uri: row.uri}]->(b)",
              "SET k.predicate = row.predicate, k.ensemble_score = row.ensemble_score, k.category = row.category,",
              "    k.rank_in_relation = row.rank_in_relation, k.status = row.status, k.kge_run = row.kge_run",
              "RETURN count(*) AS predictions_loaded;", ""]
    out = ROOT / "kg" / "neo4j" / "05_import_kge_predictions.cypher"
    out.write_text("\n".join(L) + "\n", encoding="utf8")
    print(f"wrote {out} with {len(rows)} predictions")


if __name__ == "__main__":
    main()
