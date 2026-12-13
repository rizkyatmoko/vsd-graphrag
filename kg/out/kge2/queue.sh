#!/usr/bin/env bash
cd "<project>"
PY=.venv/Scripts/python
until grep -qE "^done in|Traceback" kg/out/kge2/bench2_log.txt; do sleep 10; done
echo "[queue] bench2 finished"
$PY -u kg/scripts/kge_components.py > kg/out/kge2/components_log.txt 2>&1; echo "[queue] components exit $?"
$PY -u kg/scripts/kge_openworld.py > kg/out/kge2/openworld_log.txt 2>&1; echo "[queue] openworld exit $?"
$PY -u kg/scripts/graphrag_eval.py --stage predict --config kg/out/kge2/best_config.json > kg/out/graphrag/predict_log.txt 2>&1; echo "[queue] predict exit $?"
$PY -u kg/scripts/graphrag_eval.py --stage examples > kg/out/graphrag/examples_log.txt 2>&1; echo "[queue] examples exit $?"
$PY -u kg/scripts/graphrag_eval.py --stage qa > kg/out/graphrag/qa_log.txt 2>&1; echo "[queue] qa exit $?"
echo "[queue] ALL DONE"
