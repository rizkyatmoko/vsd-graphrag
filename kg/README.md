# kg/ — enriched VSD knowledge graph + KGE completion

Builds on `../data_vsd_kakao` (curated package v1.0.0, untouched) and adds:

1. **Enrichment layer** (v1.1.0, accessed 2026-11-08): 17 new sources (S18–S34), 30 text chunks,
   121 entities, 281 claims covering *R. theobromae* distribution and hosts (EPPO, IPPC), cassava
   witches' broom disease (CWBD) in Southeast Asia and South America, vascular streak dieback of US woody
   ornamentals, genomics, biocontrol, and clone resistance in cocoa. Same schema and evidence rules as
   the original package.
2. **KGE link prediction** on the merged graph with GPU training (PyKEEN models), evaluated against
   non-learned baselines, plus a ranked, explained curation queue of missing links.
3. **Neo4j import scripts** for the enrichment and the predictions (Aura- or local-compatible).

Results and numbers: see [REPORT.md](REPORT.md).

## Layout

| Path | What |
|---|---|
| `scripts/enrichment_data.py` | Source of truth for the enrichment (sources, chunks, entities, claims, new properties) |
| `scripts/build_kg.py` | Merge + validate (referential integrity, domain/range, provenance, units) and export |
| `scripts/train_kge.py` | HPO → 5-split CV vs. baselines → ensemble predictions + embeddings (GPU); `--stage ablation` tests whether the enrichment helps complete the curated triples |
| `scripts/export_predictions.py` | Predictions → `neo4j/05_import_kge_predictions.cypher` |
| `scripts/make_aura_bundle.py` | Builds the ordered Aura bundle `neo4j/aura/` from the import scripts and checks it offline |
| `scripts/load_neo4j.py` | Runs the bundle's steps 1–4 against a Neo4j instance (Aura, Desktop, local) and verifies it |
| `neo4j/aura/` | **Ready-to-run Cypher for Aura**: steps 1–4, verification, example queries, one-file version, README |
| `scripts/make_report.py` | Writes `REPORT.md` and `out/figures/*.png` |
| `scripts/graphrag.py`, `scripts/graphrag_eval.py` | Local GraphRAG (Ollama) and its evaluation for paper 2: `--stage predict` (held-out KGE hypotheses), `--stage qa [--resume]` (LLM answers, `out/graphrag/qa_results.json`), `--stage qa-variants` (kg+kge with only the top-1 hypothesis, and with all five but "mention at most one"), `--stage score` (precision-aware scoring of the saved answers, no LLM calls, `out/graphrag/qa_scores.json`) |
| `enrichment/` | `sumber_enrichment.json`, `entitas_enrichment.jsonl`, `korpus_enrichment.jsonl`, `klaim_enrichment.jsonl`, `ontologi_enrichment.ttl`, `manifest_enrichment.json` |
| `neo4j/04_import_enrichment.cypher` | Enrichment import, 4 statements (each smaller than the original 01 script) |
| `neo4j/05_import_kge_predictions.cypher` | `:PredictedClaim` nodes + `KGE_PREDICTED` edges, kept apart from curated claims |
| `neo4j/06_examples_enrichment.cypher` | Example queries (cross-commodity, provenance, curation queue) |
| `out/triples_semantic.tsv`, `out/entities.tsv` | Flat exports of the merged graph |
| `out/kge/` | `hpo_results.json`, `cv_results.json`, `predictions.{json,tsv}`, `entity_embeddings_*.tsv`, model weights, `train_log.txt` |

## Reproduce

```bash
python -m venv .venv
```
```bash
.venv/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
```
```bash
.venv/Scripts/python -m pip install -r kg/requirements.txt
```
```bash
.venv/Scripts/python kg/scripts/build_kg.py
```
```bash
.venv/Scripts/python kg/scripts/train_kge.py --stage all --trials 40
```
```bash
.venv/Scripts/python kg/scripts/export_predictions.py
```
```bash
.venv/Scripts/python kg/scripts/make_report.py
```

The RTX 50-series (sm_120) needs a CUDA 12.8+ PyTorch build, hence the `cu128` index.
`bash kg/scripts/run_all.sh` runs every step after installation in order (about 25 minutes on an RTX 5060 Ti).

## Load into Neo4j

Use the ready-made bundle in [`neo4j/aura/`](neo4j/aura/README.md): numbered steps `1_constraints` →
`2_curated_vsd` → `3_enrichment` → `4_kge_predictions`, then `5_verify` (900 nodes and 4,105 relationships when
complete). All scripts are idempotent (`MERGE` on `uri`) and need no APOC or `LOAD CSV`. The bundle is generated
from `data_vsd_kakao/00, 01` and `kg/neo4j/04, 05` by `scripts/make_aura_bundle.py`, which also checks it offline.

* **Aura / Desktop Query editor**: paste each step file in order.
* **Scripted** (any instance): pass the credentials file Aura gives you (or any env file with `NEO4J_URI`,
  `NEO4J_USERNAME`, `NEO4J_PASSWORD`) and keep it out of git:

```bash
.venv/Scripts/python kg/scripts/load_neo4j.py --env path/to/credentials.txt
```

It loads steps 1–4, runs the checks of `5_verify.cypher` (totals, nodes per kind, relationships per type, and
integrity counts that must be 0), prints `STATUS: passed` or `failed`, and writes `out/neo4j_validation.json`.
* Note: a standalone Neo4j **Enterprise** server (for example the binaries cached by Neo4j Desktop) refuses to
  start until someone accepts a commercial or evaluation license; a DBMS created inside Neo4j Desktop, Aura, or
  Neo4j Community Edition does not need that step.

## Modelling rules worth knowing before querying

* Curated edges carry `claim_uri`; follow it to `Claim → TextChunk → Source` for evidence and limits.
* `PRESENT_IN` = pathogen recorded in a place on any host (EPPO); `REPORTED_IN` = a disease reported there.
* `ASSOCIATED_WITH_ORGANISM` (CWBD, US ornamental VSD) is weaker than `CAUSED_BY` (cocoa VSD only).
* Preprint sources carry `preprint: true`; abstract-only sources say so in `access_level` / `access_note`.
* KGE outputs are `:PredictedClaim {status: 'kandidat_belum_diverifikasi'}` linked by `PREDICTS_SUBJECT` /
  `PREDICTS_OBJECT`, with a convenience `KGE_PREDICTED {predicate, ensemble_score}` edge. They have no sources.
* Each prediction has a `category` (first match wins): `bertentangan_dengan_klaim` (contradicts a claim on the same
  pair, e.g. resistance predicted for a clone recorded as more susceptible), `tersirat_hierarki` (implied by a report
  in a sub-region via `PART_OF`), `tersirat_relasi_lebih_kuat` (implied by e.g. `CAUSED_BY`),
  `tersirat_laporan_penyakit` (organism present where a disease it causes/is associated with is reported),
  `jalur_relasi_negatif` (every short supporting path runs through a negative relation such as `NOT_SAME_AS`;
  usually a KGE artefact), or `kandidat_baru` (a genuinely new candidate).
* `enrichment/prediction_literature_checks.json` records quick post-hoc web checks of selected predictions
  (`didukung_sumber_sekunder`, `didukung_dengan_catatan`, `tidak_terverifikasi`, `tidak_ditemukan`). They are copied
  onto the `PredictedClaim` as `literature_check_*` properties and never promote a prediction to a curated claim.
