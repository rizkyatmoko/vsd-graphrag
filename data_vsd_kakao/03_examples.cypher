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
