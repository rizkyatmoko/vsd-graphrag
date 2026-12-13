// Step 5: verification (read-only). Run after steps 1-4; every row should show ok = true.
// Expected totals: 900 nodes and 4105 relationships with predictions (step 4);
// 649 nodes and 3103 relationships if you stop after step 3.

// 1. Totals.
RETURN COUNT { MATCH (n) } AS nodes, COUNT { MATCH ()-[r]->() } AS relationships,
       900 AS expected_nodes, 4105 AS expected_relationships,
       COUNT { MATCH (n) } = 900 AND COUNT { MATCH ()-[r]->() } = 4105 AS ok;

// 2. Nodes per kind.
WITH {Claim: 338, Dataset: 2, Entity: 206, KGERun: 1, PredictedClaim: 250, Source: 34, TextChunk: 69} AS expected
MATCH (n:VSDResource)
WITH expected, CASE WHEN n:Dataset THEN 'Dataset' WHEN n:Source THEN 'Source' WHEN n:TextChunk THEN 'TextChunk' WHEN n:Entity THEN 'Entity' WHEN n:Claim THEN 'Claim' WHEN n:KGERun THEN 'KGERun' WHEN n:PredictedClaim THEN 'PredictedClaim' ELSE 'other' END AS kind, count(*) AS got
RETURN kind, got, expected[kind] AS expected, got = expected[kind] AS ok ORDER BY kind;

// 3. Relationships per type.
WITH {AFFECTS: 15, ASSOCIATED_WITH: 1, ASSOCIATED_WITH_ORGANISM: 8, BELONGS_TO_TAXON: 2, CAN_CARRY: 3, CAN_CAUSE: 1, CAN_TRANSMIT: 1, CAUSED_BY: 4, CAUSES_SYMPTOM: 2, CAUSE_NOT_SUPPORTED: 1, CITES: 419, COLONIZES: 4, CONTAINS: 647, CORRECTS: 1, DECREASED_WITH: 1, DETECTS: 11, DISPERSED_BY: 2, DOUBTFUL_HOST: 1, EXTENDS: 1, GENERATED_BY: 250, GENOME_OF: 3, HAS_HOST: 4, HAS_MEASUREMENT: 20, HAS_OBJECT: 338, HAS_PARENT: 2, HAS_SUBJECT: 338, HAS_SYMPTOM: 27, HYPOTHESIZED_TO_INFLUENCE: 2, INDUCED_SYMPTOM: 1, ISOLATED_FROM: 3, ISOLATE_OF: 4, KGE_PREDICTED: 250, LOCATED_IN: 1, MEMBER_OF_GENUS: 2, MENTIONS: 423, MORE_SUSCEPTIBLE_TO: 2, NAMING_SUPPORTED_BY: 259, NEAR_QTL: 1, NOT_SAME_AS: 1, NO_CONTROL_OBSERVED_FOR: 3, NO_CURATIVE_EFFECT_FOR: 1, NO_SIGNIFICANT_REDUCTION_FOR: 2, ORIGINATES_FROM: 1, PART_OF: 60, PATHWAY_FOR: 2, PENETRATES: 1, PHYLOGENETICALLY_CLOSE_TO: 2, PREDICTED_TO_ENCODE: 2, PREDICTS_OBJECT: 250, PREDICTS_SUBJECT: 250, PRESENT_IN: 27, RECOMMENDED_FOR: 8, REDUCED_INCIDENCE_OF: 4, REDUCED_SEVERITY_OF: 4, REPORTED_IN: 66, REQUIRES_FOR_GERMINATION: 1, SECONDARY_COLONIZER_IN: 2, SHOWED_RESISTANCE_TO: 7, SHOWED_SYMPTOM: 1, STUDIED_FOR: 1, SUPPORTED_BY: 339, SUSPECTED_PATHWAY_FOR: 2, TESTED_ON: 2, TESTED_POSITIVE_FOR: 1, TRAINED_ON: 2, TRANSMISSION_NOT_DEMONSTRATED_FOR: 3, USES_AGENT: 5} AS expected
MATCH ()-[r]->()
WITH expected, type(r) AS type, count(*) AS got
RETURN type, got, expected[type] AS expected, got = expected[type] AS ok ORDER BY type;

// 4. Integrity checks: every count must be 0.
RETURN COUNT { MATCH (c:Claim) WHERE NOT EXISTS { (c)-[:CITES]->(:Source) } } AS claims_without_source,
       COUNT { MATCH (c:Claim) WHERE NOT EXISTS { (c)-[:SUPPORTED_BY]->(:TextChunk) } } AS claims_without_text,
       COUNT { MATCH (t:TextChunk) WHERE NOT EXISTS { (t)-[:CITES]->(:Source) } } AS chunks_without_source,
       COUNT { MATCH (c:Claim) WHERE COUNT { (c)-[:HAS_SUBJECT]->() } <> 1 OR COUNT { (c)-[:HAS_OBJECT]->() } <> 1 }
         AS claims_with_bad_subject_or_object,
       COUNT { MATCH (:Entity)-[r]->(:Entity) WHERE r.claim_uri IS NOT NULL
                AND NOT EXISTS { MATCH (c:Claim) WHERE c.uri = r.claim_uri } } AS semantic_edges_without_claim,
       COUNT { MATCH (p:PredictedClaim) WHERE NOT EXISTS { (p)-[:PREDICTS_SUBJECT]->(:Entity) }
                OR NOT EXISTS { (p)-[:PREDICTS_OBJECT]->(:Entity) } } AS predictions_without_entities,
       COUNT { MATCH (n:VSDResource) WHERE n.uri IS NULL } AS nodes_without_uri;
// Duplicate URIs cannot occur: step 1 makes :VSDResource(uri) unique.
