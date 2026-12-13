# VSD knowledge graph: Cypher for Neo4j Aura

These files build the whole graph in an empty Neo4j database. AuraDB Free is enough: the result is 900 nodes and
4,105 relationships. The data is embedded in the scripts, so no CSV files, APOC or downloads are needed. Every node
has the label `VSDResource` and a unique `uri`, and the scripts use `MERGE`, so running a step twice does not create
duplicates.

| File | Statements | Adds | Total after this step |
|---|---:|---|---|
| `1_constraints.cypher` | 1 | uniqueness constraint on `:VSDResource(uri)` | |
| `2_curated_vsd.cypher` | 1 | curated cocoa VSD package: 17 sources, 39 text chunks, 85 entities, 57 claims | 199 nodes, 768 relationships |
| `3_enrichment.cypher` | 4 | online enrichment (cassava witches' broom, US ornamental dieback, EPPO and IPPC records, genomics, field trials): 17 sources, 30 chunks, 121 entities, 281 claims | 649 nodes, 3,103 relationships |
| `4_kge_predictions.cypher` | 5 | 250 KGE link predictions as `PredictedClaim` nodes, kept apart from the curated claims | 900 nodes, 4,105 relationships |
| `5_verify.cypher` | 4 | read-only checks | |
| `6_example_queries.cypher` | | read-only example queries | |
| `vsd_kg_aura_all.cypher` | 11 | steps 1–4 in one file | |

Step 4 is optional: stop after step 3 if you want only sourced facts in the database.

## Load it into Aura

1. Create an instance at https://console.neo4j.io (AuraDB Free works) and download the credentials file Aura
   offers. The password is shown only once.
2. Run steps 1–4 in order, in one of three ways:
   * **In the browser, nothing to install.** Open the instance, go to **Query**, paste the whole of
     `1_constraints.cypher` and run it; then do the same with `2_curated_vsd.cypher`, `3_enrichment.cypher` and
     `4_kge_predictions.cypher`. Files 3 and 4 hold several statements, which the editor runs one after the other;
     each starts with a `// Statement n` comment, so if your editor runs only the first one, run them one at a time.
     Step 2 is a single 120 KB statement and may take a few seconds.
   * **With the Python loader in this repository.** It runs steps 1–4 and the checks of step 5, prints
     `STATUS: passed` when everything holds, and writes `kg/out/neo4j_validation.json`:
     ```bash
     .venv/Scripts/python kg/scripts/load_neo4j.py --env "path/to/Neo4j-xxxxxxxx-Created-....txt"
     ```
     Add `--skip-predictions` to stop after step 3, or `--dry-run` to list what would run without connecting.
   * **With cypher-shell.** It asks for the password, so do not put it on the command line:
     ```bash
     cypher-shell -a neo4j+s://<instance-id>.databases.neo4j.io -u neo4j -f vsd_kg_aura_all.cypher
     ```
3. Run `5_verify.cypher` (the Python loader does this for you). Every row should show `ok = true`, and every count
   in the last row should be 0. If you stopped after step 3, expect 649 nodes and 3,103 relationships instead, and
   no `KGERun`, `PredictedClaim` or prediction relationships.

Load into an empty database. To start again, `MATCH (n:VSDResource) DETACH DELETE n` removes the whole graph; it
cannot be undone.

## What is in the graph

* **Provenance.** `(:Claim)-[:CITES]->(:Source)`, `(:Claim)-[:SUPPORTED_BY]->(:TextChunk)`,
  `(:Claim)-[:HAS_SUBJECT]->(:Entity)` and `(:Claim)-[:HAS_OBJECT]->(:Entity)`; text chunks cite their sources and
  `MENTIONS` the entities they name; each dataset `CONTAINS` its nodes, and the enrichment dataset `EXTENDS` the
  curated one.
* **Facts.** Each claim also appears as a direct edge between its entities, for example
  `(VSD)-[:CAUSED_BY]->(Rhizoctonia theobromae)`, carrying `claim_id`, `claim_uri`, the evidence type and the source
  ids. There are 53 such semantic relationship types (67 types in all, with the provenance and prediction ones);
  association, preprint and negative results never become `CAUSED_BY`.
* **Entities** have a class label as well, for example `Disease`, `Pathogen`, `HostPlant`, `Place`, `Symptom` or
  `Cultivar`, with `name` and `aliases`. Places form a `PART_OF` hierarchy.
* **Predictions** are hypotheses, not facts: `(:PredictedClaim)-[:PREDICTS_SUBJECT|PREDICTS_OBJECT]->(:Entity)` and
  `-[:GENERATED_BY]->(:KGERun)`, plus a direct `KGE_PREDICTED` edge between the two entities with the predicate, the
  ensemble score and a triage `category` (`kandidat_baru` = new candidate, `bertentangan_dengan_klaim` = contradicts
  a recorded claim, `tersirat_*` = already implied by the graph, `jalur_relasi_negatif` = supported only through a
  negative relation).
* **Language.** Claim statements and text chunks are Indonesian paraphrases; entity names keep the source language,
  with English aliases where they differ.

## Next: GraphRAG on Aura

Aura has native vector and full-text indexes. The GraphRAG step will add multilingual text embeddings (the local
experiments used Qwen3-Embedding 0.6B, 1,024 dimensions) to `TextChunk`, `Claim` and `Entity` nodes, create the
indexes, and port the retrieval of `kg/scripts/graphrag.py`: link the question to entities, collect their claims
with sources and text, and add KGE predictions as clearly flagged hypotheses. In the paper 2 experiments, showing
only the top-ranked prediction kept answers far more precise than showing five.

The step files are generated from `data_vsd_kakao/00_constraints.cypher`, `01_import_vsd.cypher` and
`kg/neo4j/04_import_enrichment.cypher`, `05_import_kge_predictions.cypher` by `kg/scripts/make_aura_bundle.py`,
which also checks them offline: statement counts, balanced brackets, and that every URI the data refers to is
created by an earlier step.
