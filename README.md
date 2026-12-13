# VSD knowledge graph and GraphRAG evaluation

Data and code for the paper *Predicted Links in Local GraphRAG: A Precision-Aware Evaluation on a Vascular Streak
Dieback Knowledge Graph* by Slamin, R. A. Atmoko, Y. Lin, A. C. Prihandoko, Q. A. Ar Ruhimat, A. F. M. Harvyanti,
M. A. Furqon, B. T. W. Putra and R. Hasni (*INFORMAL: Informatics Journal*, under review).

The repository holds a provenance-preserving knowledge graph of vascular streak dieback (VSD) and its pathogen
*Rhizoctonia theobromae* across cocoa, cassava and woody ornamentals; the link predictions of a knowledge graph
embedding model; the questions, every answer and every score of the GraphRAG evaluation; and the scripts that
produced them.

## Contents

| Folder | What it holds |
|---|---|
| `data_vsd_kakao/` | The curated core dataset (version 1.0.0, sources accessed 30 October 2026): 17 sources, 39 text passages, 85 entities, 57 claims, the ontology (`ontologi_vsd.ttl`, documented in `ontologi_vsd.pdf`) and its Cypher import. Its own notes are in Indonesian (`CATATAN_DATASET.md`). |
| `kg/enrichment/` | The online enrichment (8 November 2026): 17 further sources, 30 passages, 121 entities, 281 claims, ontology additions, and literature checks of predicted links. |
| `kg/neo4j/` | Cypher scripts; `kg/neo4j/aura/` loads the combined graph (206 entities, 338 claims, 34 sources, 69 passages, 250 predicted links) into Neo4j Aura, see its README. |
| `kg/out/` | Results: the 291 semantic triples and the entities as TSV, the KGE benchmark of the companion study (`kge/`, `kge2/`), and the GraphRAG evaluation (`graphrag/`). |
| `kg/scripts/` | All scripts: graph build and validation, KGE training and benchmark, GraphRAG evaluation and scoring, and the revision analyses. |

Every claim is a reified statement with one subject and one object, written in Indonesian, linked to the passages
and sources it rests on. **The text passages are paraphrases in Indonesian written by the curators**; each records its
source, the location in that source, the evidence type, its scope and its limitations. No copyrighted source text is
included. Source metadata are in `data_vsd_kakao/sumber.json` and `kg/enrichment/sumber_enrichment.json`, and the
bibliography in `data_vsd_kakao/daftar_pustaka.md`.

## Where the numbers of the paper come from

| In the paper | File |
|---|---|
| Graph statistics (Section 3.1) | `kg/enrichment/manifest_enrichment.json` |
| RotatE configuration and its tuning | `kg/out/kge2/best_config.json`; tuning trials in `kg/out/kge/hpo_results.json` |
| Predicted links shown to the model | `kg/out/graphrag/heldout_predictions.json` |
| Answers of all conditions (Parts A and B) | `kg/out/graphrag/qa_results.json` |
| Table 1, Table 3, Figure 2 points | `kg/out/graphrag/qa_scores.json` (`summary`, and per question in `rows`) |
| Table 2, cluster bootstrap intervals, leakage checks | `kg/out/graphrag/revision_checks.json` |

## Reproducing

Python 3.12 with `pip install -r kg/requirements.txt` (PyTorch with CUDA for training), and
[Ollama](https://ollama.com) with `qwen3-embedding:0.6b` for retrieval and `ornith-1.5:9b` for answers.

```bash
python kg/scripts/build_kg.py                                    # merge and validate the graph
python kg/scripts/graphrag_eval.py --stage predict --config kg/out/kge2/best_config.json   # RotatE per split (GPU)
python kg/scripts/graphrag_eval.py --stage qa                    # answers of the local LLM (Ollama)
python kg/scripts/graphrag_eval.py --stage qa-variants           # one predicted link; five with "pick one"
python kg/scripts/graphrag_eval.py --stage score                 # precision-aware scoring, no LLM calls
python kg/scripts/graphrag_revision.py                           # cluster bootstrap and leakage checks
```

The last two commands need neither a GPU nor an LLM: they recompute `qa_scores.json` and `revision_checks.json`
from the saved answers. `kg/scripts/run_all.sh` runs the whole pipeline, including the KGE benchmark of the
companion study. `kg/README.md` describes every script.

## Licence

Code: MIT (`LICENSE`). Data, that is the graph, passages, questions, answers, scores and predictions: CC BY 4.0
(`LICENSE-DATA.md`).

## Contact

Rizky Alfanio Atmoko, Department of Informatics, Faculty of Computer Science, University of Jember, Indonesia,
rizkyaatmoko@unej.ac.id.
