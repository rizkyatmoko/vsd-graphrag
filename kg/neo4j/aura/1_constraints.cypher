// Step 1 of 4: Uniqueness constraint on :VSDResource(uri). Generated from data_vsd_kakao/00_constraints.cypher by kg/scripts/make_aura_bundle.py.
// 1 statement; run them in order (the Aura Query editor runs a pasted file statement by statement).
CREATE CONSTRAINT vsd_resource_uri IF NOT EXISTS
FOR (n:VSDResource) REQUIRE n.uri IS UNIQUE;
