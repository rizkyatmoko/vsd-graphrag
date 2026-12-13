// Jumlah harus sama dengan manifest.json.
MATCH (n:VSDResource {dataset_id:'vsd-kakao-2026-10-30'}) RETURN count(n) AS resources, sum(CASE WHEN n:Source THEN 1 ELSE 0 END) AS sources, sum(CASE WHEN n:TextChunk THEN 1 ELSE 0 END) AS chunks, sum(CASE WHEN n:Entity THEN 1 ELSE 0 END) AS entities, sum(CASE WHEN n:Claim THEN 1 ELSE 0 END) AS claims;

// Klaim tanpa sumber: 0.
MATCH (c:Claim {dataset_id:'vsd-kakao-2026-10-30'}) WHERE NOT (c)-[:CITES]->(:Source) RETURN count(c) AS claims_without_source;

// Teks tanpa sumber: 0.
MATCH (t:TextChunk {dataset_id:'vsd-kakao-2026-10-30'}) WHERE NOT (t)-[:CITES]->(:Source) RETURN count(t) AS chunks_without_source;

// Klaim tanpa teks: 0.
MATCH (c:Claim {dataset_id:'vsd-kakao-2026-10-30'}) WHERE NOT (c)-[:SUPPORTED_BY]->(:TextChunk) RETURN count(c) AS claims_without_text;

// Subjek dan objek harus tepat satu: hasil 0.
MATCH (c:Claim {dataset_id:'vsd-kakao-2026-10-30'}) OPTIONAL MATCH (c)-[:HAS_SUBJECT]->(s) WITH c,count(s) AS sc OPTIONAL MATCH (c)-[:HAS_OBJECT]->(o) WITH c,sc,count(o) AS oc WHERE sc<>1 OR oc<>1 RETURN count(c) AS invalid_cardinality;

// Relasi semantik tanpa Claim: 0.
MATCH ()-[r]->() WHERE r.dataset_id='vsd-kakao-2026-10-30' OPTIONAL MATCH (c:Claim {uri:r.claim_uri}) WITH r,c WHERE c IS NULL RETURN count(r) AS edges_without_claim;

// URI duplikat: 0.
MATCH (n:VSDResource {dataset_id:'vsd-kakao-2026-10-30'}) WITH n.uri AS uri,count(*) AS total WHERE total>1 RETURN count(*) AS duplicate_uris;

// Sumber yang tidak dipakai teks: 0.
MATCH (s:Source {dataset_id:'vsd-kakao-2026-10-30'}) WHERE NOT (:TextChunk)-[:CITES]->(s) RETURN count(s) AS unused_sources;
