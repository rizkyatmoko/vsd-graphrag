"""Load the VSD knowledge graph into Neo4j (Aura, Desktop or a local server) and verify it.

Runs the bundle in kg/neo4j/aura/ (built by make_aura_bundle.py): steps 1-4, then the read-only checks of
5_verify.cypher, and writes kg/out/neo4j_validation.json. Credentials come from environment variables or from an
env file passed with --env, never from the command line. The credentials file that Aura offers when you create an
instance works as it is:
    NEO4J_URI=neo4j+s://xxxx.databases.neo4j.io   (or bolt://localhost:7687)
    NEO4J_USERNAME=neo4j
    NEO4J_PASSWORD=...
    NEO4J_DATABASE=neo4j                          (optional)

Usage:
    .venv/Scripts/python kg/scripts/load_neo4j.py --env path/to/Neo4j-xxxx-Created-....txt [--skip-predictions]
    .venv/Scripts/python kg/scripts/load_neo4j.py --dry-run      (list what would run, no connection)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_aura_bundle import split_statements  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
AURA = ROOT / "kg" / "neo4j" / "aura"
OUT = ROOT / "kg" / "out"
STEPS = ["1_constraints.cypher", "2_curated_vsd.cypher", "3_enrichment.cypher", "4_kge_predictions.cypher"]


def trust_certifi():
    """Aura's certificate chains to an SSL.com root that some Windows trust stores lack ("self-signed certificate
    in certificate chain"); add the Mozilla CA bundle from certifi to the roots OpenSSL trusts."""
    try:
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except ImportError:
        pass


def read_env(path):
    if path:
        for line in Path(path).read_text(encoding="utf8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    return (os.environ["NEO4J_URI"], os.environ.get("NEO4J_USERNAME", "neo4j"),
            os.environ["NEO4J_PASSWORD"], os.environ.get("NEO4J_DATABASE", "neo4j"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", help="env file with NEO4J_* variables (e.g. the Aura credentials file)")
    ap.add_argument("--skip-predictions", action="store_true", help="load steps 1-3 only")
    ap.add_argument("--dry-run", action="store_true", help="list the statements that would run and exit")
    args = ap.parse_args()
    steps = STEPS[:3] if args.skip_predictions else STEPS
    plan = [(name, split_statements((AURA / name).read_text(encoding="utf8"))) for name in steps]
    checks = split_statements((AURA / "5_verify.cypher").read_text(encoding="utf8"))
    if args.dry_run:
        for name, stmts in plan:
            print(f"{name}: {len(stmts)} statement(s), {sum(len(s) for s in stmts) / 1024:.0f} KB")
        print(f"5_verify.cypher: {len(checks)} check(s)")
        return
    trust_certifi()
    from neo4j import GraphDatabase
    uri, user, pw, db = read_env(args.env)
    host = uri.split("@")[-1]
    # the report is committed with the repository: name the kind of target, not the Aura instance address
    report = {"target": "Neo4j Aura" if ".neo4j.io" in host else host, "loaded": {}, "checks": []}
    with GraphDatabase.driver(uri, auth=(user, pw)) as driver:
        driver.verify_connectivity()
        with driver.session(database=db) as s:
            for name, stmts in plan:
                for q in stmts:
                    report["loaded"].setdefault(name, []).extend(r.data() for r in s.run(q))
                print(f"loaded {name}: {report['loaded'][name]}")
            for q in checks:
                report["checks"].append([r.data() for r in s.run(q)])
    totals, kinds, types, integrity = report["checks"]
    ok = True
    if args.skip_predictions:   # totals and per-kind expectations assume step 4; check only what steps 1-3 load
        kinds = [r for r in kinds if r["kind"] not in ("KGERun", "PredictedClaim")]
        types = [r for r in types if r["type"] not in ("TRAINED_ON", "GENERATED_BY", "PREDICTS_SUBJECT",
                                                      "PREDICTS_OBJECT", "KGE_PREDICTED")]
    else:
        ok &= totals[0]["ok"]
    bad = [r for r in kinds + types if not r["ok"]] + [{k: v} for k, v in integrity[0].items() if v != 0]
    ok &= not bad
    report["status"] = "passed" if ok else "failed"
    report["problems"] = bad
    (OUT / "neo4j_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str),
                                               encoding="utf8")
    print("totals:", totals[0])
    print("integrity (all should be 0):", integrity[0])
    print("problems:", bad or "none")
    print("STATUS:", report["status"])


if __name__ == "__main__":
    main()
