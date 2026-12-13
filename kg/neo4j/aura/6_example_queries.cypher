// Step 6: example queries (read-only).

// Lihat graf domain.
MATCH p=(a:Entity)-[r]->(b:Entity) WHERE r.dataset_id='vsd-kakao-2026-10-30' RETURN p LIMIT 100;

// Gejala dan rujukan.
MATCH (:Disease {id:'vsd'})-[r:HAS_SYMPTOM]->(sym:Symptom) MATCH (c:Claim {uri:r.claim_uri})-[:CITES]->(s:Source) RETURN sym.name AS gejala,c.statement AS klaim,c.scope AS konteks,s.id AS source_id,s.bibliography AS pustaka,s.url AS tautan ORDER BY gejala,source_id;

// Pengendalian: nilai selalu dibaca dengan metrik dan konteks.
MATCH (c:Claim {dataset_id:'vsd-kakao-2026-10-30'})-[:HAS_SUBJECT]->(i:Intervention) WHERE c.value IS NOT NULL MATCH (c)-[:CITES]->(s:Source) RETURN i.name AS perlakuan,c.value AS nilai,c.unit AS unit,c.metric AS metrik,c.scope AS konteks,c.limitations AS batasan,s.id AS sumber,s.url AS tautan;

// Hipotesis penulis.
MATCH (c:Claim {dataset_id:'vsd-kakao-2026-10-30',evidence_type:'hipotesis_penulis'}) MATCH p=(c)-[:SUPPORTED_BY]->(:TextChunk)-[:CITES]->(:Source) RETURN p;

// Pencarian teks tanpa embedding.
MATCH (t:TextChunk {dataset_id:'vsd-kakao-2026-10-30'})-[:CITES]->(s:Source) WHERE toLower(t.text) CONTAINS 'xilem' RETURN t.id,t.text,t.scope,s.id,s.bibliography,s.url;

// Seluruh daftar pustaka.
MATCH (s:Source {dataset_id:'vsd-kakao-2026-10-30'}) RETURN s.id,s.bibliography,s.url,s.access_level,s.access_note ORDER BY s.id;

// Sinonim dan sumber normalisasi.
MATCH (p:Pathogen {id:'rt'})-[:NAMING_SUPPORTED_BY]->(s:Source) RETURN p.name,p.aliases,s.id,s.url;

// Koreksi artikel.
MATCH p=(:Source {id:'S15'})-[:CORRECTS]->(:Source {id:'S14'}) RETURN p;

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
