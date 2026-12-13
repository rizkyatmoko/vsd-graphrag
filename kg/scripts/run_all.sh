#!/usr/bin/env bash
# Rebuild everything in order. Run from the project root:  bash kg/scripts/run_all.sh
# Needs: CUDA PyTorch venv (kg/requirements.txt) and Ollama with qwen3-embedding:0.6b and a local chat model.
# Loading into Neo4j is a separate, explicit step (see kg/README.md, "Load into Neo4j").
set -euo pipefail
PY=.venv/Scripts/python
[ -x "$PY" ] || PY=.venv/bin/python

"$PY" kg/scripts/build_kg.py                                   # merge + validate + Cypher/TSV exports
"$PY" kg/scripts/text_embed.py                                 # entity name embeddings (Ollama) for OPAL text init
"$PY" -u kg/scripts/train_kge.py --stage all --trials 40 | tee kg/out/kge/train_log.txt   # classic models + predictions
"$PY" -u kg/scripts/train_kge.py --stage ablation | tee kg/out/kge/ablation_log.txt
"$PY" -u kg/scripts/kge_benchmark.py --stage all --trials 40 | tee kg/out/kge2/bench_log.txt  # newer models, OPAL
"$PY" -u kg/scripts/kge_components.py | tee kg/out/kge2/components_log.txt
"$PY" kg/scripts/export_predictions.py                         # -> kg/neo4j/05_import_kge_predictions.cypher
"$PY" kg/scripts/make_report.py                                # -> kg/REPORT.md + kg/out/figures/
"$PY" kg/scripts/make_graph_view.py                            # -> kg/out/graph_view.html
"$PY" -u kg/scripts/graphrag_eval.py --stage predict --config kg/out/kge2/best_config.json
"$PY" -u kg/scripts/graphrag_eval.py --stage qa | tee kg/out/graphrag/qa_log.txt
"$PY" -u kg/scripts/graphrag_eval.py --stage examples
