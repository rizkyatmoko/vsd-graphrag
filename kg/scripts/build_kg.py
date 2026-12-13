"""Merge the curated VSD-kakao package with the enrichment layer, validate, and export.

Outputs
  kg/enrichment/  sumber_enrichment.json, entitas_enrichment.jsonl, korpus_enrichment.jsonl,
                  klaim_enrichment.jsonl, ontologi_enrichment.ttl, manifest_enrichment.json
  kg/neo4j/       04_import_enrichment.cypher (run after the original 00/01 scripts)
  kg/out/         triples_semantic.tsv, entities.tsv, validation_enrichment.json

Usage:  .venv/Scripts/python kg/scripts/build_kg.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import rdflib
from rdflib.namespace import OWL, RDF, RDFS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enrichment_data as E  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data_vsd_kakao"
OUT_ENR = ROOT / "kg" / "enrichment"
OUT_NEO = ROOT / "kg" / "neo4j"
OUT = ROOT / "kg" / "out"
NS = E.NS

# Range widened for the enrichment: a fungus that is only *associated* with US VSD is still
# detected by PCR/qPCR/metagenomics. Domain/range of original properties is otherwise kept.
RANGE_EXTENSIONS = {"DETECTS": ["AssociatedFungus"]}

LABELS = {  # entity_type -> extra labels, identical to 01_import_vsd.cypher
    "Disease": "Disease", "HostPlant": "HostPlant:Organism", "Pathogen": "Pathogen:Organism",
    "PlantPart": "PlantPart", "PlantMaterial": "PlantMaterial", "Propagule": "Propagule",
    "EnvironmentalFactor": "EnvironmentalFactor", "Symptom": "Symptom", "Place": "Place",
    "Intervention": "Intervention", "DetectionMethod": "DetectionMethod",
    "AssociatedFungus": "AssociatedFungus:Organism", "ResearchMetric": "ResearchMetric",
    "Cultivar": "Cultivar", "Trait": "Trait", "BiocontrolAgent": "BiocontrolAgent:Organism",
    "Process": "Process", "GeneticFeature": "GeneticFeature", "Taxon": "Taxon",
    "Isolate": "Isolate:Organism",
}


def read_jsonl(p: Path):
    return [json.loads(line) for line in p.read_text(encoding="utf8").splitlines() if line.strip()]


def write_jsonl(p: Path, rows):
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf8")


# ---------------------------------------------------------------- ontology
def load_ontology():
    g = rdflib.Graph()
    g.parse(BASE / "ontologi_vsd.ttl", format="turtle")
    local = lambda u: str(u).split(":")[-1]  # noqa: E731
    parents = collections.defaultdict(set)
    for s, _, o in g.triples((None, RDFS.subClassOf, None)):
        if isinstance(o, rdflib.URIRef):
            parents[local(s)].add(local(o))
    props = {}
    for p in g.subjects(RDF.type, OWL.ObjectProperty):
        dom = [local(d) for d in g.objects(p, RDFS.domain) if isinstance(d, rdflib.URIRef)]
        rng = [local(r) for r in g.objects(p, RDFS.range) if isinstance(r, rdflib.URIRef)]
        props[local(p)] = (dom, rng)
    return parents, props


def ancestors(cls, parents):
    seen, stack = {cls}, [cls]
    while stack:
        for p in parents.get(stack.pop(), ()):
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


# ---------------------------------------------------------------- build
def build():
    base_sources = json.loads((BASE / "sumber.json").read_text(encoding="utf8"))
    base_entities = read_jsonl(BASE / "entitas.jsonl")
    base_chunks = read_jsonl(BASE / "korpus_vsd.jsonl")
    base_claims = read_jsonl(BASE / "klaim.jsonl")

    ent_by_id = {e["id"]: e for e in base_entities}
    chunk_by_id = {c["id"]: c for c in base_chunks}
    src_ids = {s["source_id"] for s in base_sources}
    errors, warnings = [], []

    # sources
    new_sources = []
    for s in E.SOURCES:
        if s["source_id"] in src_ids:
            errors.append(f"duplicate source {s['source_id']}")
        src_ids.add(s["source_id"])
        row = {"uri": f"{NS}source:{s['source_id']}", "id": s["source_id"], "dataset_id": E.DATASET_ID,
               "accessed_on": E.ACCESSED, **{k: v for k, v in s.items() if k != "source_id"}}
        new_sources.append(row)

    # entities
    new_entities = []
    for e in E.ENTITIES:
        if e["id"] in ent_by_id:
            errors.append(f"duplicate entity id {e['id']}")
        if e["entity_type"] not in LABELS:
            errors.append(f"unknown entity_type {e['entity_type']} for {e['id']}")
        for sid in e["naming_source_ids"]:
            if sid not in src_ids:
                errors.append(f"entity {e['id']} names unknown source {sid}")
        row = {"uri": f"{NS}entity:{e['id']}", "id": e["id"], "dataset_id": E.DATASET_ID, "name": e["name"],
               "entity_type": e["entity_type"], "aliases": e["aliases"], "naming_source_ids": e["naming_source_ids"]}
        new_entities.append(row)
        ent_by_id[e["id"]] = row

    # chunks
    new_chunks = []
    for c in E.CHUNKS:
        if c["id"] in chunk_by_id:
            errors.append(f"duplicate chunk {c['id']}")
        for sid in c["source_ids"]:
            if sid not in src_ids:
                errors.append(f"chunk {c['id']} cites unknown source {sid}")
        for eid in c["entity_ids"]:
            if eid not in ent_by_id:
                errors.append(f"chunk {c['id']} mentions unknown entity {eid}")
        row = {"uri": f"{NS}chunk:{c['id']}", "id": c["id"], "title": c["title"], "text": c["text"],
               "source_ids": c["source_ids"], "source_locator": c["source_locator"],
               "evidence_type": c["evidence_type"], "scope": c["scope"], "limitations": c["limitations"],
               "entities": [ent_by_id[x]["name"] for x in c["entity_ids"] if x in ent_by_id],
               "dataset_id": E.DATASET_ID, "language": "id", "accessed_on": E.ACCESSED,
               "mentioned_uris": [f"{NS}entity:{x}" for x in c["entity_ids"]]}
        new_chunks.append(row)
        chunk_by_id[c["id"]] = row

    # claims
    new_claims = []
    for i, c in enumerate(E.CLAIMS, 1):
        cid = f"E{i:03d}"
        chunks = [chunk_by_id.get(x) for x in c["chunk_ids"]]
        if None in chunks:
            errors.append(f"claim {cid} references unknown chunk {c['chunk_ids']}")
            continue
        first = chunks[0]
        chunk_sources = sorted({s for ch in chunks for s in ch["source_ids"]})
        source_ids = c.get("source_ids", chunk_sources)
        if not set(source_ids) <= set(chunk_sources):
            errors.append(f"claim {cid} cites sources {source_ids} outside its chunks {chunk_sources}")
        for k in ("subject", "object"):
            if c[k] not in ent_by_id:
                errors.append(f"claim {cid} {k} unknown entity {c[k]}")
        row = {"uri": f"{NS}claim:{cid}", "id": cid, "dataset_id": E.DATASET_ID, "statement": c["statement"],
               "predicate": c["predicate"], "subject_uri": f"{NS}entity:{c['subject']}",
               "object_uri": f"{NS}entity:{c['object']}",
               "evidence_type": c.get("evidence_type", first["evidence_type"]),
               "scope": c.get("scope", first["scope"]),
               "limitations": c.get("limitations", first["limitations"]),
               "source_locator": c.get("source_locator", first["source_locator"]),
               "chunk_ids": c["chunk_ids"], "source_ids": source_ids}
        for k, v in c.items():
            if k not in ("subject", "object", "statement", "predicate", "chunk_ids", "source_ids",
                         "evidence_type", "scope", "limitations", "source_locator"):
                row[k] = v
        if any(k in row for k in ("value", "value_min", "value_max")) and not ("unit" in row and "metric" in row):
            errors.append(f"claim {cid} has a numeric value without unit/metric")
        new_claims.append(row)

    # domain / range
    parents, props = load_ontology()
    for p, (dom, rng, _) in E.NEW_PROPERTIES.items():
        if p in props:
            errors.append(f"new property {p} already exists in base ontology")
        props[p] = (dom, rng)
    for p, extra in RANGE_EXTENSIONS.items():
        props[p] = (props[p][0], props[p][1] + extra)
    for row in new_claims:
        p = row["predicate"]
        if p not in props:
            errors.append(f"claim {row['id']} uses undeclared predicate {p}")
            continue
        dom, rng = props[p]
        st = ent_by_id[row["subject_uri"].split(":")[-1]]["entity_type"]
        ot = ent_by_id[row["object_uri"].split(":")[-1]]["entity_type"]
        if dom and not (ancestors(st, parents) & set(dom)):
            errors.append(f"domain violation {row['id']}: {st} -{p}-> (expects {dom})")
        if rng and not (ancestors(ot, parents) & set(rng)):
            errors.append(f"range violation {row['id']}: -{p}-> {ot} (expects {rng})")

    # coverage checks
    used_sources = {s for ch in new_chunks for s in ch["source_ids"]}
    for s in new_sources:
        if s["id"] not in used_sources:
            errors.append(f"source {s['id']} not used by any chunk")
    used_ents = {r[k].split(":")[-1] for r in new_claims for k in ("subject_uri", "object_uri")}
    for e in new_entities:
        if e["id"] not in used_ents:
            warnings.append(f"entity {e['id']} is not used by any claim")
    used_chunks = {x for r in new_claims for x in r["chunk_ids"]}
    for ch in new_chunks:
        if ch["id"] not in used_chunks:
            warnings.append(f"chunk {ch['id']} supports no claim")

    return dict(base_sources=base_sources, base_entities=base_entities, base_chunks=base_chunks,
                base_claims=base_claims, sources=new_sources, entities=new_entities, chunks=new_chunks,
                claims=new_claims, ent_by_id=ent_by_id, errors=errors, warnings=warnings, props=props)


# ---------------------------------------------------------------- cypher
def cy(v):
    """Serialize a Python value to a Cypher literal."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return "'" + v.replace("\\", "\\\\").replace("'", "\\'") + "'"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(cy(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {cy(x)}" for k, x in v.items() if x is not None) + "}"
    raise TypeError(type(v))


def write_cypher(m):
    ds_uri = f"{NS}dataset:{E.DATASET_ID}"
    base_uri = f"{NS}dataset:{E.BASE_DATASET_ID}"
    preds = sorted({c["predicate"] for c in m["claims"]})
    L = []
    L.append("// Enrichment layer. Run in Aura/Neo4j Query AFTER 00_constraints.cypher and 01_import_vsd.cypher.")
    L.append("// Several statements (run in order, or all at once with load_neo4j.py); data embedded; no APOC, LOAD CSV, or credentials. Idempotent via MERGE on uri.")
    L.append("// Statement 1: dataset, sources, entities, text chunks.")
    L.append(f"MATCH (base:VSDResource:Dataset {{uri: {cy(base_uri)}}})")
    L.append(f"MERGE (d:VSDResource:Dataset {{uri: {cy(ds_uri)}}})")
    meta = {"uri": ds_uri, "id": E.DATASET_ID, "dataset_id": E.DATASET_ID,
            "title": "Lapisan pengayaan VSD: kakao, singkong, dan tanaman hias berkayu", "version": "1.1.0",
            "language": "id", "accessed_on": E.ACCESSED, "source_count": len(m["sources"]),
            "chunk_count": len(m["chunks"]), "entity_count": len(m["entities"]), "claim_count": len(m["claims"]),
            "ontology_namespace": NS,
            "scope_note": "Pengayaan dari penelusuran daring 8 November 2026: sebaran dan inang R. theobromae (EPPO, IPPC), CWBD singkong, VSD tanaman hias berkayu AS, genomik, dan pengendalian hayati VSD kakao. Bukan tinjauan sistematis."}
    L.append(f"SET d += {cy(meta)}")
    L.append("MERGE (d)-[:EXTENDS]->(base)")
    L.append("WITH d")
    # sources
    L.append("UNWIND [")
    L.append(",\n".join("  " + cy(s) for s in m["sources"]))
    L.append("] AS row")
    L.append("MERGE (s:VSDResource:Source {uri: row.uri})\nSET s += row\nMERGE (d)-[:CONTAINS]->(s)")
    L.append("WITH d, count(*) AS sources_loaded")
    # entities
    L.append("UNWIND [")
    L.append(",\n".join("  " + cy(e) for e in m["entities"]))
    L.append("] AS row")
    L.append("MERGE (e:VSDResource:Entity {uri: row.uri})\nSET e += row")
    for t, lab in LABELS.items():
        L.append(f"FOREACH (_ IN CASE WHEN row.entity_type = '{t}' THEN [1] ELSE [] END | SET e:{lab})")
    L.append("MERGE (d)-[:CONTAINS]->(e)")
    L.append("FOREACH (sid IN row.naming_source_ids | MERGE (s:VSDResource:Source {uri: 'urn:vsd-kakao:source:' + sid}) MERGE (e)-[:NAMING_SUPPORTED_BY]->(s))")
    L.append("WITH d, sources_loaded, count(*) AS entities_loaded")
    # chunks
    L.append("UNWIND [")
    L.append(",\n".join("  " + cy(c) for c in m["chunks"]))
    L.append("] AS row")
    L.append("MERGE (t:VSDResource:TextChunk {uri: row.uri})\nSET t += row\nMERGE (d)-[:CONTAINS]->(t)")
    L.append("FOREACH (sid IN row.source_ids | MERGE (s:VSDResource:Source {uri: 'urn:vsd-kakao:source:' + sid}) MERGE (t)-[:CITES]->(s))")
    L.append("FOREACH (target_uri IN row.mentioned_uris | MERGE (target:VSDResource {uri: target_uri}) MERGE (t)-[:MENTIONS]->(target))")
    L.append("WITH d, sources_loaded, entities_loaded, count(*) AS chunks_loaded")
    L.append("RETURN d.id AS dataset, sources_loaded, entities_loaded, chunks_loaded;")
    L.append("")
    # claims: batched statements keep each statement small enough for the Aura Query editor
    batch = 100
    batches = [m["claims"][i:i + batch] for i in range(0, len(m["claims"]), batch)]
    for bi, rows in enumerate(batches, 2):
        L.append(f"// Statement {bi} of {len(batches) + 1}: claims {rows[0]['id']}-{rows[-1]['id']} and their semantic relationships.")
        L.append(f"MATCH (d:VSDResource:Dataset {{uri: {cy(ds_uri)}}})")
        L.append("WITH d")
        L.append("UNWIND [")
        L.append(",\n".join("  " + cy(c) for c in rows))
        L.append("] AS row")
        L.append("MATCH (a:VSDResource:Entity {uri: row.subject_uri})")
        L.append("MATCH (b:VSDResource:Entity {uri: row.object_uri})")
        L.append("MERGE (c:VSDResource:Claim {uri: row.uri})\nSET c += row\nMERGE (d)-[:CONTAINS]->(c)")
        L.append("MERGE (c)-[:HAS_SUBJECT]->(a)\nMERGE (c)-[:HAS_OBJECT]->(b)")
        L.append("FOREACH (cid IN row.chunk_ids | MERGE (t:VSDResource:TextChunk {uri: 'urn:vsd-kakao:chunk:' + cid}) MERGE (c)-[:SUPPORTED_BY]->(t))")
        L.append("FOREACH (sid IN row.source_ids | MERGE (s:VSDResource:Source {uri: 'urn:vsd-kakao:source:' + sid}) MERGE (c)-[:CITES]->(s))")
        for p in sorted({c["predicate"] for c in rows}):
            L.append(f"FOREACH (_ IN CASE WHEN row.predicate = '{p}' THEN [1] ELSE [] END |")
            L.append(f" MERGE (a)-[r:{p} {{claim_id: row.id}}]->(b)")
            L.append(" SET r.claim_uri=row.uri, r.dataset_id=row.dataset_id, r.evidence_type=row.evidence_type,")
            L.append("     r.scope=row.scope, r.source_ids=row.source_ids, r.chunk_ids=row.chunk_ids)")
        L.append("WITH d, count(*) AS claims_loaded")
        L.append("RETURN d.id AS dataset, claims_loaded;")
        L.append("")
    (OUT_NEO / "04_import_enrichment.cypher").write_text("\n".join(L) + "\n", encoding="utf8")


def write_ttl(m):
    L = ["@prefix vsd: <urn:vsd-kakao:> .", "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
         "@prefix owl: <http://www.w3.org/2002/07/owl#> .", "",
         "vsd:ontology-enrichment a owl:Ontology ; owl:imports vsd:ontology ; owl:versionInfo \"1.1.0\" ;",
         "  rdfs:label \"Perluasan ontologi VSD: pengayaan lintas komoditas\"@id .", ""]
    for p, (dom, rng, comment) in E.NEW_PROPERTIES.items():
        def cls(xs):
            return f"vsd:{xs[0]}" if len(xs) == 1 else "[ a owl:Class ; owl:unionOf ( " + " ".join(f"vsd:{x}" for x in xs) + " ) ]"
        L.append(f"vsd:{p} a owl:ObjectProperty ; rdfs:domain {cls(dom)} ; rdfs:range {cls(rng)} ; rdfs:comment \"{comment}\"@id .")
        L.append("")
    for p, extra in RANGE_EXTENSIONS.items():
        L.append(f"# Range of vsd:{p} widened in the enrichment to also accept: {', '.join(extra)}.")
    L.append("vsd:EXTENDS a owl:ObjectProperty ; rdfs:domain vsd:Dataset ; rdfs:range vsd:Dataset ; rdfs:comment \"Dataset pengayaan yang memperluas dataset dasar.\"@id .")
    (OUT_ENR / "ontologi_enrichment.ttl").write_text("\n".join(L) + "\n", encoding="utf8")


def write_triples(m):
    ent = m["ent_by_id"]
    agg = collections.OrderedDict()
    for layer, claims in (("curated", m["base_claims"]), ("enrichment", m["claims"])):
        for c in claims:
            key = (c["subject_uri"].split(":")[-1], c["predicate"], c["object_uri"].split(":")[-1])
            a = agg.setdefault(key, {"claims": [], "layers": set(), "evidence": set(), "sources": set()})
            a["claims"].append(c["id"])
            a["layers"].add(layer)
            a["evidence"].add(c["evidence_type"])
            a["sources"].update(c["source_ids"])
    with open(OUT / "triples_semantic.tsv", "w", encoding="utf8") as f:
        f.write("head\trelation\ttail\tn_claims\tclaim_ids\tlayers\tsource_ids\tevidence_types\n")
        for (h, r, t), a in agg.items():
            f.write(f"{h}\t{r}\t{t}\t{len(a['claims'])}\t{','.join(a['claims'])}\t{','.join(sorted(a['layers']))}"
                    f"\t{','.join(sorted(a['sources']))}\t{','.join(sorted(a['evidence']))}\n")
    with open(OUT / "entities.tsv", "w", encoding="utf8") as f:
        f.write("id\tname\tentity_type\tlayer\n")
        for e in m["base_entities"]:
            f.write(f"{e['id']}\t{e['name']}\t{e['entity_type']}\tcurated\n")
        for e in m["entities"]:
            f.write(f"{e['id']}\t{e['name']}\t{e['entity_type']}\tenrichment\n")
    return agg


def main():
    for d in (OUT_ENR, OUT_NEO, OUT):
        d.mkdir(parents=True, exist_ok=True)
    m = build()
    if m["errors"]:
        print("VALIDATION ERRORS:")
        for e in m["errors"]:
            print("  -", e)
        sys.exit(1)

    (OUT_ENR / "sumber_enrichment.json").write_text(json.dumps(m["sources"], ensure_ascii=False, indent=1), encoding="utf8")
    write_jsonl(OUT_ENR / "entitas_enrichment.jsonl", m["entities"])
    write_jsonl(OUT_ENR / "korpus_enrichment.jsonl", m["chunks"])
    write_jsonl(OUT_ENR / "klaim_enrichment.jsonl", m["claims"])
    write_ttl(m)
    write_cypher(m)
    agg = write_triples(m)

    rel_counts = collections.Counter(c["predicate"] for c in m["claims"])
    sem_new = sum(rel_counts.values())
    # Neo4j object counts the enrichment script adds (for validation after import)
    rels = {
        "CONTAINS": len(m["sources"]) + len(m["entities"]) + len(m["chunks"]) + len(m["claims"]),
        "EXTENDS": 1,
        "NAMING_SUPPORTED_BY": sum(len(e["naming_source_ids"]) for e in m["entities"]),
        "MENTIONS": sum(len(c["mentioned_uris"]) for c in m["chunks"]),
        "CITES": sum(len(c["source_ids"]) for c in m["chunks"]) + sum(len(c["source_ids"]) for c in m["claims"]),
        "SUPPORTED_BY": sum(len(c["chunk_ids"]) for c in m["claims"]),
        "HAS_SUBJECT": len(m["claims"]), "HAS_OBJECT": len(m["claims"]), **dict(sorted(rel_counts.items())),
    }
    manifest = {
        "dataset_id": E.DATASET_ID, "extends": E.BASE_DATASET_ID, "version": "1.1.0", "accessed_on": E.ACCESSED,
        "counts": {"sources": len(m["sources"]), "chunks": len(m["chunks"]), "entities": len(m["entities"]),
                   "claims": len(m["claims"]), "new_object_properties": len(E.NEW_PROPERTIES),
                   "nodes_added": 1 + len(m["sources"]) + len(m["entities"]) + len(m["chunks"]) + len(m["claims"]),
                   "relationships_added": sum(rels.values())},
        "expected_relationship_counts_added": rels,
        "combined": {"entities": len(m["base_entities"]) + len(m["entities"]),
                     "claims": len(m["base_claims"]) + len(m["claims"]),
                     "sources": len(m["base_sources"]) + len(m["sources"]),
                     "distinct_semantic_triples": len(agg),
                     "triples_supported_by_both_layers": sum(1 for a in agg.values() if len(a["layers"]) == 2),
                     "triples_with_multiple_claims": sum(1 for a in agg.values() if len(a["claims"]) > 1)},
        "validation": {"referential_integrity": "passed", "domain_range": "passed",
                       "claim_sources_within_chunk_sources": "passed", "numeric_units": "passed",
                       "source_coverage": "passed", "warnings": m["warnings"]},
    }
    (OUT_ENR / "manifest_enrichment.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf8")
    print(json.dumps(manifest["counts"], indent=1))
    print(json.dumps(manifest["combined"], indent=1))
    print("warnings:", m["warnings"])


if __name__ == "__main__":
    main()
