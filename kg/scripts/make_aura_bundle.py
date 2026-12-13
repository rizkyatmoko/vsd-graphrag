"""Build the ordered Cypher bundle for Neo4j Aura in kg/neo4j/aura/ and check it offline.

  1_constraints.cypher       uniqueness constraint on uri (run first)
  2_curated_vsd.cypher       curated cocoa VSD package (1 statement)
  3_enrichment.cypher        online enrichment: cassava CWBD, US ornamentals, EPPO/IPPC, genomics (4 statements)
  4_kge_predictions.cypher   KGE link predictions as PredictedClaim nodes, kept apart from curated claims (5 statements)
  5_verify.cypher            read-only checks; every row should show ok = true
  6_example_queries.cypher   read-only example queries
  vsd_kg_aura_all.cypher     steps 1-4 in one file (cypher-shell -f, or the Python loader)

The step files are copies of data_vsd_kakao/00, 01 and kg/neo4j/04, 05 with a header; regenerate after those change.
Offline checks (no server needed): a quote-aware statement split gives the expected number of statements, brackets
balance outside string literals, and every entity, source, chunk and claim URI used in the data is created by an
earlier step. Expected node and relationship counts come from the two manifests and the prediction export.

Usage: .venv/Scripts/python kg/scripts/make_aura_bundle.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data_vsd_kakao"
NEO = ROOT / "kg" / "neo4j"
OUT = NEO / "aura"
STEPS = [  # bundle name, source, statements expected, what it adds
    ("1_constraints.cypher", BASE / "00_constraints.cypher", 1, "Uniqueness constraint on :VSDResource(uri)."),
    ("2_curated_vsd.cypher", BASE / "01_import_vsd.cypher", 1, "Curated cocoa VSD package."),
    ("3_enrichment.cypher", NEO / "04_import_enrichment.cypher", 4, "Online enrichment layer."),
    ("4_kge_predictions.cypher", NEO / "05_import_kge_predictions.cypher", 5, "KGE link predictions (hypotheses)."),
]


def split_statements(text: str):
    """Split Cypher on ';' outside string literals and // comments; drop comment-only pieces."""
    out, cur, i, n = [], [], 0, len(text)
    quote = None
    while i < n:
        ch = text[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and i + 1 < n:
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
            cur.append(ch)
        elif ch == "/" and text[i:i + 2] == "//":
            j = text.find("\n", i)
            j = n if j < 0 else j
            cur.append(text[i:j])
            i = j
            continue
        elif ch == ";":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur))
    code = [re.sub(r"(?m)^\s*//.*$", "", s).strip() for s in out]
    return [s for s, c in zip(out, code) if c]


def bracket_problem(stmt: str):
    """First bracket error outside strings and comments, or None."""
    pairs, stack, quote, i = {")": "(", "]": "[", "}": "{"}, [], None, 0
    while i < len(stmt):
        ch = stmt[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
        elif stmt[i:i + 2] == "//":
            j = stmt.find("\n", i)
            i = len(stmt) if j < 0 else j
            continue
        elif ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack.pop() != pairs[ch]:
                return f"unbalanced {ch!r} at offset {i}"
        i += 1
    if quote:
        return "unterminated string"
    return f"unclosed {stack[-1]!r}" if stack else None


def expected_counts():
    base = json.loads((BASE / "manifest.json").read_text(encoding="utf8"))
    enr = json.loads((ROOT / "kg" / "enrichment" / "manifest_enrichment.json").read_text(encoding="utf8"))
    pred = json.loads((ROOT / "kg" / "out" / "kge" / "predictions_export_summary.json").read_text(encoding="utf8"))
    rel = dict(base["expected_relationship_counts"])
    assert sum(rel.values()) == base["counts"]["relationships"]
    add = enr["expected_relationship_counts_added"]
    assert sum(add.values()) == enr["counts"]["relationships_added"]
    for k, v in add.items():
        rel[k] = rel.get(k, 0) + v
    n_pred = pred["n_rows"]
    pred_rel = {"TRAINED_ON": 2, "GENERATED_BY": n_pred, "PREDICTS_SUBJECT": n_pred, "PREDICTS_OBJECT": n_pred,
                "KGE_PREDICTED": n_pred}
    for k, v in pred_rel.items():
        rel[k] = rel.get(k, 0) + v
    labels = {"Dataset": 2, "Source": base["counts"]["sources"] + enr["counts"]["sources"],
              "TextChunk": base["counts"]["chunks"] + enr["counts"]["chunks"],
              "Entity": base["counts"]["entities"] + enr["counts"]["entities"],
              "Claim": base["counts"]["claims"] + enr["counts"]["claims"], "KGERun": 1, "PredictedClaim": n_pred}
    after = {"2_curated_vsd": (base["counts"]["nodes"], base["counts"]["relationships"])}
    after["3_enrichment"] = (after["2_curated_vsd"][0] + enr["counts"]["nodes_added"],
                             after["2_curated_vsd"][1] + enr["counts"]["relationships_added"])
    after["4_kge_predictions"] = (after["3_enrichment"][0] + 1 + n_pred, after["3_enrichment"][1] + sum(pred_rel.values()))
    assert sum(labels.values()) == after["4_kge_predictions"][0] and sum(rel.values()) == after["4_kge_predictions"][1]
    return labels, rel, after


def check_uris(texts: dict):
    """Every URI of these kinds that appears in steps 2-4 must be created (row starting with {uri: ...) in 2-4."""
    data = "\n".join(texts[k] for k in ("2_curated_vsd.cypher", "3_enrichment.cypher", "4_kge_predictions.cypher"))
    report = {}
    for kind in ("entity", "source", "chunk", "claim", "prediction"):
        defined = set(re.findall(r"\{uri: '(urn:vsd-kakao:%s:[^']+)'" % kind, data))
        used = set(re.findall(r"'(urn:vsd-kakao:%s:[^']+)'" % kind, data))
        missing = sorted(used - defined)
        assert not missing, f"{kind} URIs used but never created: {missing[:5]}"
        report[kind] = len(defined)
    return report


def _rename(line, renames):
    for old, new in renames.items():
        line = line.replace(old, new)
    return line


def map_literal(d):
    return "{" + ", ".join(f"{k}: {v}" for k, v in sorted(d.items())) + "}"


def verify_cypher(labels, rel, after):
    nodes, rels = after["4_kge_predictions"]
    n3, r3 = after["3_enrichment"]
    kinds = " ".join(f"WHEN n:{k} THEN '{k}'" for k in labels)
    return f"""// Step 5: verification (read-only). Run after steps 1-4; every row should show ok = true.
// Expected totals: {nodes} nodes and {rels} relationships with predictions (step 4);
// {n3} nodes and {r3} relationships if you stop after step 3.

// 1. Totals.
RETURN COUNT {{ MATCH (n) }} AS nodes, COUNT {{ MATCH ()-[r]->() }} AS relationships,
       {nodes} AS expected_nodes, {rels} AS expected_relationships,
       COUNT {{ MATCH (n) }} = {nodes} AND COUNT {{ MATCH ()-[r]->() }} = {rels} AS ok;

// 2. Nodes per kind.
WITH {map_literal(labels)} AS expected
MATCH (n:VSDResource)
WITH expected, CASE {kinds} ELSE 'other' END AS kind, count(*) AS got
RETURN kind, got, expected[kind] AS expected, got = expected[kind] AS ok ORDER BY kind;

// 3. Relationships per type.
WITH {map_literal(rel)} AS expected
MATCH ()-[r]->()
WITH expected, type(r) AS type, count(*) AS got
RETURN type, got, expected[type] AS expected, got = expected[type] AS ok ORDER BY type;

// 4. Integrity checks: every count must be 0.
RETURN COUNT {{ MATCH (c:Claim) WHERE NOT EXISTS {{ (c)-[:CITES]->(:Source) }} }} AS claims_without_source,
       COUNT {{ MATCH (c:Claim) WHERE NOT EXISTS {{ (c)-[:SUPPORTED_BY]->(:TextChunk) }} }} AS claims_without_text,
       COUNT {{ MATCH (t:TextChunk) WHERE NOT EXISTS {{ (t)-[:CITES]->(:Source) }} }} AS chunks_without_source,
       COUNT {{ MATCH (c:Claim) WHERE COUNT {{ (c)-[:HAS_SUBJECT]->() }} <> 1 OR COUNT {{ (c)-[:HAS_OBJECT]->() }} <> 1 }}
         AS claims_with_bad_subject_or_object,
       COUNT {{ MATCH (:Entity)-[r]->(:Entity) WHERE r.claim_uri IS NOT NULL
                AND NOT EXISTS {{ MATCH (c:Claim) WHERE c.uri = r.claim_uri }} }} AS semantic_edges_without_claim,
       COUNT {{ MATCH (p:PredictedClaim) WHERE NOT EXISTS {{ (p)-[:PREDICTS_SUBJECT]->(:Entity) }}
                OR NOT EXISTS {{ (p)-[:PREDICTS_OBJECT]->(:Entity) }} }} AS predictions_without_entities,
       COUNT {{ MATCH (n:VSDResource) WHERE n.uri IS NULL }} AS nodes_without_uri;
// Duplicate URIs cannot occur: step 1 makes :VSDResource(uri) unique.
"""


EXAMPLES_EXTRA = """
// ---------------------------------------------------------------- KGE predictions and GraphRAG-style retrieval
// Top predicted links that are new candidates (not implied by the graph, not contradicted).
MATCH (p:PredictedClaim)-[:PREDICTS_SUBJECT]->(a), (p)-[:PREDICTS_OBJECT]->(b)
WHERE p.category = 'kandidat_baru'
RETURN a.name AS subject, p.predicate AS predicate, b.name AS object, p.ensemble_score AS score
ORDER BY score DESC LIMIT 25;

// Predictions that contradict a recorded claim: review these before trusting the model.
MATCH (p:PredictedClaim)-[:PREDICTS_SUBJECT]->(a), (p)-[:PREDICTS_OBJECT]->(b)
WHERE p.category = 'bertentangan_dengan_klaim'
RETURN a.name AS subject, p.predicate AS predicate, b.name AS object, p.ensemble_score AS score ORDER BY score DESC;

// Evidence for one entity, as a GraphRAG context: claims with their sources and supporting text.
MATCH (e:Entity) WHERE toLower(e.name) = 'vsd' OR 'VSD' IN e.aliases
MATCH (c:Claim)-[:HAS_SUBJECT|HAS_OBJECT]->(e)
OPTIONAL MATCH (c)-[:CITES]->(s:Source)
OPTIONAL MATCH (c)-[:SUPPORTED_BY]->(t:TextChunk)
RETURN c.id AS claim, c.statement AS statement, c.evidence_type AS evidence,
       collect(DISTINCT s.id) AS sources, collect(DISTINCT t.id) AS chunks
ORDER BY claim LIMIT 50;
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    labels, rel, after = expected_counts()
    texts, summary = {}, []
    renames = {src.name: name for name, src, *_ in STEPS}
    for k, (name, src, n_expected, what) in enumerate(STEPS, 1):
        body = src.read_text(encoding="utf8").strip()
        # comments in the sources name the original files; point them at the bundle names instead
        body = "\n".join(_rename(line, renames) if line.lstrip().startswith("//") else line
                         for line in body.splitlines())
        stmts = split_statements(body)
        assert len(stmts) == n_expected, (name, len(stmts), n_expected)
        for j, s in enumerate(stmts, 1):
            problem = bracket_problem(s)
            assert problem is None, f"{name} statement {j}: {problem}"
        key = name.rsplit(".", 1)[0]
        tail = (f" After this step: {after[key][0]} nodes, {after[key][1]} relationships." if key in after else "")
        header = (f"// Step {k} of 4: {what} Generated from {src.relative_to(ROOT).as_posix()} by "
                  f"kg/scripts/make_aura_bundle.py.\n// {n_expected} statement{'s' if n_expected > 1 else ''}; "
                  f"run them in order (the Aura Query editor runs a pasted file statement by statement).{tail}\n")
        texts[name] = header + body + "\n"
        (OUT / name).write_text(texts[name], encoding="utf8")
        summary.append((name, n_expected, len(texts[name].encode("utf8"))))
    uri_counts = check_uris(texts)
    assert uri_counts == {"entity": labels["Entity"], "source": labels["Source"], "chunk": labels["TextChunk"],
                          "claim": labels["Claim"], "prediction": labels["PredictedClaim"]}, uri_counts
    (OUT / "5_verify.cypher").write_text(verify_cypher(labels, rel, after), encoding="utf8")
    for name in ("5_verify.cypher",):
        for j, s in enumerate(split_statements((OUT / name).read_text(encoding="utf8")), 1):
            assert bracket_problem(s) is None, (name, j, bracket_problem(s))
    examples = ("// Step 6: example queries (read-only).\n\n" + (BASE / "03_examples.cypher").read_text(encoding="utf8")
                + "\n" + (NEO / "06_examples_enrichment.cypher").read_text(encoding="utf8") + EXAMPLES_EXTRA)
    (OUT / "6_example_queries.cypher").write_text(examples, encoding="utf8")
    allin = ("// VSD knowledge graph for Neo4j Aura: steps 1-4 in one file. Run on an empty database, e.g.\n"
             "//   cypher-shell -a neo4j+s://<instance>.databases.neo4j.io -u neo4j -f vsd_kg_aura_all.cypher\n"
             "// (cypher-shell asks for the password). Then run 5_verify.cypher.\n\n"
             + "\n".join(texts[name] for name, *_ in STEPS))
    assert len(split_statements(allin)) == sum(s[2] for s in STEPS)
    (OUT / "vsd_kg_aura_all.cypher").write_text(allin, encoding="utf8")
    for name, n, size in summary:
        print(f"{name:28s} {n} statement(s) {size / 1024:7.1f} KB")
    print("URIs created:", uri_counts)
    print("expected after steps:", after)
    return labels, rel, after


if __name__ == "__main__":
    main()
