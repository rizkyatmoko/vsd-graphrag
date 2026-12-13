// Example queries for the enriched VSD graph. Run each statement separately.

// 1. One pathogen, three commodities: diseases linked to R. theobromae (causal vs associated kept apart).
MATCH (d:Disease)-[r:CAUSED_BY|ASSOCIATED_WITH_ORGANISM]->(:Pathogen {id:'rt'})
MATCH (c:Claim {uri: r.claim_uri})-[:CITES]->(s:Source)
RETURN d.name AS penyakit, type(r) AS relasi, r.evidence_type AS bukti, collect(DISTINCT s.id) AS sumber;

// 2. Host plants of R. theobromae with EPPO/IPPC host status.
MATCH (:Pathogen {id:'rt'})-[r:HAS_HOST|DOUBTFUL_HOST]->(h:HostPlant)
MATCH (c:Claim {uri: r.claim_uri})
RETURN h.name AS inang, type(r) AS relasi, c.host_status AS status, c.source_ids AS sumber ORDER BY inang;

// 3. Where the pathogen is present (all hosts) but VSD on cacao is NOT yet in the graph.
MATCH (:Pathogen {id:'rt'})-[p:PRESENT_IN]->(pl:Place)
WHERE NOT EXISTS { (:Disease {id:'vsd'})-[:REPORTED_IN]->(pl) }
OPTIONAL MATCH (pl)-[:PART_OF*1..3]->(up:Place)
RETURN pl.name AS wilayah, p.claim_id AS klaim, collect(DISTINCT up.name) AS induk ORDER BY wilayah;

// 4. Shared symptoms across cacao VSD, cassava CWBD and US woody-ornamental VSD.
MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom)
WITH s, collect(DISTINCT d.name) AS penyakit WHERE size(penyakit) > 1
RETURN s.name AS gejala, penyakit;

// 5. Disease reports rolled up the geographic hierarchy (country / region level).
MATCH (d:Disease)-[:REPORTED_IN]->(:Place)-[:PART_OF*0..3]->(c:Place)
RETURN d.name AS penyakit, c.name AS wilayah, count(*) AS laporan ORDER BY penyakit, laporan DESC;

// 6. Biocontrol and other interventions with numbers, metric and limits (read values with context!).
MATCH (c:Claim)-[:HAS_SUBJECT]->(i:Intervention), (c)-[:HAS_OBJECT]->(:Disease {id:'vsd'})
OPTIONAL MATCH (i)-[:USES_AGENT]->(a:BiocontrolAgent)
RETURN i.name AS perlakuan, c.predicate AS hasil, collect(DISTINCT a.name) AS agen,
       coalesce(c.value, c.value_min) AS nilai, c.value_max AS nilai_maks, c.unit AS unit, c.metric AS metrik,
       c.limitations AS batasan, c.source_ids AS sumber;

// 7. Conflicting / nuanced evidence about planting material (carry vs transmission not demonstrated).
MATCH (m:PlantMaterial)-[r:CAN_CARRY|TRANSMISSION_NOT_DEMONSTRATED_FOR]->(x)
MATCH (c:Claim {uri: r.claim_uri})
RETURN m.name AS bahan, type(r) AS relasi, x.name AS target, c.statement AS klaim, c.source_ids AS sumber;

// 8. KGE link predictions (hypotheses, not facts) with explanation paths.
MATCH (p:PredictedClaim)-[:PREDICTS_SUBJECT]->(h), (p)-[:PREDICTS_OBJECT]->(t)
RETURN p.predicate AS relasi, h.name AS subjek, t.name AS objek, p.ensemble_score AS skor,
       p.models_agreeing_top3 AS setuju, p.explanation_paths[0] AS jalur
ORDER BY relasi, p.rank_in_relation LIMIT 60;

// 9. Curation queue: strongest predictions for VSD on cacao, with the pathogen-presence evidence behind them.
MATCH (h:Disease {id:'vsd'})-[k:KGE_PREDICTED {predicate:'REPORTED_IN'}]->(pl:Place)
OPTIONAL MATCH (:Pathogen {id:'rt'})-[pr:PRESENT_IN]->(pl)
RETURN pl.name AS wilayah, k.ensemble_score AS skor, pr IS NOT NULL AS patogen_tercatat_eppo, pr.claim_id AS klaim
ORDER BY skor DESC;

// 10. Full provenance for any curated edge: claim -> text chunk -> source.
MATCH (a:Entity {id:'cwbd'})-[r]->(b:Entity)
MATCH (c:Claim {uri: r.claim_uri})-[:SUPPORTED_BY]->(t:TextChunk)-[:CITES]->(s:Source)
RETURN type(r) AS relasi, b.name AS objek, c.statement AS klaim, t.id AS potongan, s.id AS sumber, s.url AS tautan
LIMIT 50;

// 11. Curation queue with post-hoc literature checks (status set by kg/enrichment/prediction_literature_checks.json).
MATCH (p:PredictedClaim)-[:PREDICTS_SUBJECT]->(h), (p)-[:PREDICTS_OBJECT]->(t)
WHERE p.literature_check_status IS NOT NULL
RETURN p.id AS id, p.predicate AS relasi, h.name AS subjek, t.name AS objek, p.ensemble_score AS skor,
       p.literature_check_status AS cek_pustaka, p.literature_check_note AS catatan, p.literature_check_urls AS tautan
ORDER BY cek_pustaka, skor DESC;

// 12. TEMPLATE (writes data, so it is commented out): record a curator decision on a prediction.
//     Accepting a prediction does NOT make it a Claim: add a sourced claim to the enrichment data and rebuild.
// MATCH (p:PredictedClaim {id: 'P001'})
// SET p.status = 'diterima_kurator', p.reviewed_by = 'nama kurator', p.reviewed_on = date()
// RETURN p.id, p.status;
