import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import * as m from './model.mjs';
import {makeDocument} from './document.mjs';
const {namespace:ns,datasetId,accessDate,classes,entityRows,semanticRelations,provenanceRelations,claimRows,technicalSources}=m;
const dir=path.dirname(fileURLToPath(import.meta.url));
const read=n=>JSON.parse(fs.readFileSync(path.join(dir,n),'utf8'));
const write=(n,t)=>fs.writeFileSync(path.join(dir,n),t,'utf8');
const sources=read('sumber.json'), chunks=read('potongan.json');
const sourceMap=new Map(sources.map(s=>[s.source_id,s])), chunkMap=new Map(chunks.map(c=>[c.id,c]));
const parents=new Map(classes.map(c=>[c[0],c[1]]));
const ancestry=c=>c?[c,...ancestry(parents.get(c))]:[];
const norm=s=>s.normalize('NFKC').toLowerCase().trim();
const uniq=a=>[...new Set(a)];
const aliases=new Map(), entityMap=new Map();
const entities=entityRows.map(([key,name,type,names,naming_source_ids])=>{
 assert(parents.has(type));
 const e={uri:ns+'entity:'+key,id:key,dataset_id:datasetId,name,entity_type:type,aliases:names,naming_source_ids};
 entityMap.set(key,e);
 for(const a of [name,...names]){assert(!aliases.has(norm(a))||aliases.get(norm(a))===e.uri,'Alias collision '+a);aliases.set(norm(a),e.uri);}
 for(const id of naming_source_ids)assert(sourceMap.has(id));
 return e;
});
const sourceRows=sources.map(({source_id,...s})=>Object.fromEntries(Object.entries({
 uri:ns+'source:'+source_id,id:source_id,dataset_id:datasetId,...s,accessed_on:accessDate
}).filter(([,v])=>v!==null&&v!==undefined)));
const chunkRows=chunks.map(c=>{
 assert(c.text&&c.source_ids.length);
 c.source_ids.forEach(s=>assert(sourceMap.has(s),'Missing source '+s));
 const mentioned_uris=uniq(c.entities.map(n=>{
  const uri=aliases.get(norm(n))||(sourceMap.has(n)?ns+'source:'+n:null);
  assert(uri,'Unknown entity '+n);return uri;
 }));
 return {uri:ns+'chunk:'+c.id,...c,dataset_id:datasetId,language:'id',accessed_on:accessDate,mentioned_uris};
});
const predicates=new Map(semanticRelations.map(r=>[r[0],r]));
const claims=claimRows.map(([cid,head,predicate,tail,statement,extras={}],i)=>{
 const t=chunkMap.get(cid),a=entityMap.get(head),b=entityMap.get(tail),p=predicates.get(predicate);
 assert(t&&a&&b&&p,'Invalid claim '+i);
 assert(ancestry(a.entity_type).includes(p[1])&&ancestry(b.entity_type).includes(p[2]),'Domain/range '+predicate);
 const id='C'+String(i+1).padStart(3,'0');
 const c={uri:ns+'claim:'+id,id,dataset_id:datasetId,statement,predicate,subject_uri:a.uri,object_uri:b.uri,
  evidence_type:t.evidence_type,scope:t.scope,limitations:t.limitations,source_locator:t.source_locator,
  chunk_ids:[cid],source_ids:t.source_ids,...extras};
 if(['value','value_min','value_max'].some(k=>k in c))assert(c.unit&&c.metric,'Missing measurement context');
 return c;
});
const dataset={uri:ns+'dataset:'+datasetId,id:datasetId,dataset_id:datasetId,title:'Korpus VSD kakao untuk Neo4j Aura',
 version:'1.0.0',language:'id',accessed_on:accessDate,source_count:sources.length,chunk_count:chunks.length,
 entity_count:entities.length,claim_count:claims.length,ontology_namespace:ns,
 scope_note:'Korpus awal terkurasi; lengkap untuk sumber yang dipakai, bukan seluruh literatur VSD.',
 text_policy:'Parafrasa ringkas; bukan salinan artikel lengkap.'};
assert.equal(uniq(sources.map(s=>s.source_id)).length,sources.length);
assert.equal(uniq(chunks.map(c=>c.id)).length,chunks.length);
for(const s of sources)assert(chunks.some(c=>c.source_ids.includes(s.source_id)),'Unused source '+s.source_id);
for(const row of [dataset,...sourceRows,...chunkRows,...entities,...claims])for(const [k,v] of Object.entries(row))
 assert(['string','number','boolean'].includes(typeof v)||(Array.isArray(v)&&v.every(x=>typeof x==='string')),'Invalid property '+k);
const wordsBySource=Object.fromEntries(sources.map(s=>[s.source_id,chunks.filter(c=>c.source_ids.includes(s.source_id)).reduce((n,c)=>n+c.text.split(/\s+/u).length,0)]));
Object.values(wordsBySource).forEach(n=>assert(n<=190,'Summary too long'));

function cy(v){
 if(v===null)return 'null';
 if(typeof v==='string')return "'"+v.replace(/\\/g,'\\\\').replace(/'/g,"\\'").replace(/\r/g,'\\r').replace(/\n/g,'\\n').replace(/\t/g,'\\t')+"'";
 if(typeof v==='number'){assert(Number.isFinite(v));return String(v);}
 if(typeof v==='boolean')return String(v);
 if(Array.isArray(v))return '['+v.map(cy).join(', ')+']';
 return '{'+Object.entries(v).map(([k,x])=>{assert(/^[a-z_][a-z0-9_]*$/i.test(k));return k+': '+cy(x);}).join(', ')+'}';
}
const list=a=>'[\n'+a.map(v=>'  '+cy(v)).join(',\n')+'\n]';
const lines=[
 '// One complete statement. Run in Aura Query after 00_constraints.cypher.',
 '// Data is embedded; no APOC, LOAD CSV, external downloads, or credentials.',
 'MERGE (d:VSDResource:Dataset {uri: '+cy(dataset.uri)+'})','SET d += '+cy(dataset),'WITH d',
 'UNWIND '+list(sourceRows)+' AS row','MERGE (s:VSDResource:Source {uri: row.uri})','SET s += row',
 'MERGE (d)-[:CONTAINS]->(s)','WITH d, count(*) AS sources_loaded',
 'UNWIND '+list(entities)+' AS row','MERGE (e:VSDResource:Entity {uri: row.uri})','SET e += row'
];
for(const cls of uniq(entities.map(e=>e.entity_type)))lines.push(
 'FOREACH (_ IN CASE WHEN row.entity_type = '+cy(cls)+' THEN [1] ELSE [] END | SET e:'+ancestry(cls).filter(x=>!['Entity','VSDResource'].includes(x)).join(':')+')');
lines.push('MERGE (d)-[:CONTAINS]->(e)',
 'FOREACH (sid IN row.naming_source_ids | MERGE (s:VSDResource:Source {uri: '+cy(ns+'source:')+' + sid}) MERGE (e)-[:NAMING_SUPPORTED_BY]->(s))',
 'WITH d, sources_loaded, count(*) AS entities_loaded',
 'UNWIND '+list(chunkRows)+' AS row','MERGE (t:VSDResource:TextChunk {uri: row.uri})','SET t += row',
 'MERGE (d)-[:CONTAINS]->(t)',
 'FOREACH (sid IN row.source_ids | MERGE (s:VSDResource:Source {uri: '+cy(ns+'source:')+' + sid}) MERGE (t)-[:CITES]->(s))',
 'FOREACH (target_uri IN row.mentioned_uris | MERGE (target:VSDResource {uri: target_uri}) MERGE (t)-[:MENTIONS]->(target))',
 'WITH d, sources_loaded, entities_loaded, count(*) AS chunks_loaded',
 'UNWIND '+list(claims)+' AS row',
 'MATCH (a:VSDResource:Entity {uri: row.subject_uri})','MATCH (b:VSDResource:Entity {uri: row.object_uri})',
 'MERGE (c:VSDResource:Claim {uri: row.uri})','SET c += row','MERGE (d)-[:CONTAINS]->(c)',
 'MERGE (c)-[:HAS_SUBJECT]->(a)','MERGE (c)-[:HAS_OBJECT]->(b)',
 'FOREACH (cid IN row.chunk_ids | MERGE (t:VSDResource:TextChunk {uri: '+cy(ns+'chunk:')+' + cid}) MERGE (c)-[:SUPPORTED_BY]->(t))',
 'FOREACH (sid IN row.source_ids | MERGE (s:VSDResource:Source {uri: '+cy(ns+'source:')+' + sid}) MERGE (c)-[:CITES]->(s))'
);
for(const [p] of semanticRelations)lines.push(
 'FOREACH (_ IN CASE WHEN row.predicate = '+cy(p)+' THEN [1] ELSE [] END |',
 ' MERGE (a)-[r:'+p+' {claim_id: row.id}]->(b)',
 ' SET r.claim_uri=row.uri, r.dataset_id=row.dataset_id, r.evidence_type=row.evidence_type,',
 '     r.scope=row.scope, r.source_ids=row.source_ids, r.chunk_ids=row.chunk_ids)');
lines.push('WITH d, sources_loaded, entities_loaded, chunks_loaded, count(*) AS claims_loaded',
 'MATCH (erratum:VSDResource:Source {uri: '+cy(ns+'source:S15')+'})',
 'MATCH (original:VSDResource:Source {uri: '+cy(ns+'source:S14')+'})',
 'MERGE (erratum)-[:CORRECTS]->(original)',
 'RETURN d.id AS dataset, sources_loaded, entities_loaded, chunks_loaded, claims_loaded;','');
write('00_constraints.cypher','CREATE CONSTRAINT vsd_resource_uri IF NOT EXISTS\nFOR (n:VSDResource) REQUIRE n.uri IS UNIQUE;\n');
write('01_import_vsd.cypher',lines.join('\n'));

const validation=[
 ['Jumlah harus sama dengan manifest.json.',
  "MATCH (n:VSDResource {dataset_id:'"+datasetId+"'}) RETURN count(n) AS resources, sum(CASE WHEN n:Source THEN 1 ELSE 0 END) AS sources, sum(CASE WHEN n:TextChunk THEN 1 ELSE 0 END) AS chunks, sum(CASE WHEN n:Entity THEN 1 ELSE 0 END) AS entities, sum(CASE WHEN n:Claim THEN 1 ELSE 0 END) AS claims"],
 ['Klaim tanpa sumber: 0.',
  "MATCH (c:Claim {dataset_id:'"+datasetId+"'}) WHERE NOT (c)-[:CITES]->(:Source) RETURN count(c) AS claims_without_source"],
 ['Teks tanpa sumber: 0.',
  "MATCH (t:TextChunk {dataset_id:'"+datasetId+"'}) WHERE NOT (t)-[:CITES]->(:Source) RETURN count(t) AS chunks_without_source"],
 ['Klaim tanpa teks: 0.',
  "MATCH (c:Claim {dataset_id:'"+datasetId+"'}) WHERE NOT (c)-[:SUPPORTED_BY]->(:TextChunk) RETURN count(c) AS claims_without_text"],
 ['Subjek dan objek harus tepat satu: hasil 0.',
  "MATCH (c:Claim {dataset_id:'"+datasetId+"'}) OPTIONAL MATCH (c)-[:HAS_SUBJECT]->(s) WITH c,count(s) AS sc OPTIONAL MATCH (c)-[:HAS_OBJECT]->(o) WITH c,sc,count(o) AS oc WHERE sc<>1 OR oc<>1 RETURN count(c) AS invalid_cardinality"],
 ['Relasi semantik tanpa Claim: 0.',
  "MATCH ()-[r]->() WHERE r.dataset_id='"+datasetId+"' OPTIONAL MATCH (c:Claim {uri:r.claim_uri}) WITH r,c WHERE c IS NULL RETURN count(r) AS edges_without_claim"],
 ['URI duplikat: 0.',
  "MATCH (n:VSDResource {dataset_id:'"+datasetId+"'}) WITH n.uri AS uri,count(*) AS total WHERE total>1 RETURN count(*) AS duplicate_uris"],
 ['Sumber yang tidak dipakai teks: 0.',
  "MATCH (s:Source {dataset_id:'"+datasetId+"'}) WHERE NOT (:TextChunk)-[:CITES]->(s) RETURN count(s) AS unused_sources"]
];
const examples=[
 ['Lihat graf domain.',
  "MATCH p=(a:Entity)-[r]->(b:Entity) WHERE r.dataset_id='"+datasetId+"' RETURN p LIMIT 100"],
 ['Gejala dan rujukan.',
  "MATCH (:Disease {id:'vsd'})-[r:HAS_SYMPTOM]->(sym:Symptom) MATCH (c:Claim {uri:r.claim_uri})-[:CITES]->(s:Source) RETURN sym.name AS gejala,c.statement AS klaim,c.scope AS konteks,s.id AS source_id,s.bibliography AS pustaka,s.url AS tautan ORDER BY gejala,source_id"],
 ['Pengendalian: nilai selalu dibaca dengan metrik dan konteks.',
  "MATCH (c:Claim {dataset_id:'"+datasetId+"'})-[:HAS_SUBJECT]->(i:Intervention) WHERE c.value IS NOT NULL MATCH (c)-[:CITES]->(s:Source) RETURN i.name AS perlakuan,c.value AS nilai,c.unit AS unit,c.metric AS metrik,c.scope AS konteks,c.limitations AS batasan,s.id AS sumber,s.url AS tautan"],
 ['Hipotesis penulis.',
  "MATCH (c:Claim {dataset_id:'"+datasetId+"',evidence_type:'hipotesis_penulis'}) MATCH p=(c)-[:SUPPORTED_BY]->(:TextChunk)-[:CITES]->(:Source) RETURN p"],
 ['Pencarian teks tanpa embedding.',
  "MATCH (t:TextChunk {dataset_id:'"+datasetId+"'})-[:CITES]->(s:Source) WHERE toLower(t.text) CONTAINS 'xilem' RETURN t.id,t.text,t.scope,s.id,s.bibliography,s.url"],
 ['Seluruh daftar pustaka.',
  "MATCH (s:Source {dataset_id:'"+datasetId+"'}) RETURN s.id,s.bibliography,s.url,s.access_level,s.access_note ORDER BY s.id"],
 ['Sinonim dan sumber normalisasi.',
  "MATCH (p:Pathogen {id:'rt'})-[:NAMING_SUPPORTED_BY]->(s:Source) RETURN p.name,p.aliases,s.id,s.url"],
 ['Koreksi artikel.',
  "MATCH p=(:Source {id:'S15'})-[:CORRECTS]->(:Source {id:'S14'}) RETURN p"]
];
const queryFile=rows=>rows.map(([n,q])=>'// '+n+'\n'+q+';\n').join('\n');
write('02_validate.cypher',queryFile(validation));write('03_examples.cypher',queryFile(examples));
write('queries_for_test.json',JSON.stringify({validation,examples},null,2)+'\n');
for(const [name,rows] of [['korpus_vsd',chunkRows],['klaim',claims],['entitas',entities]])write(name+'.jsonl',rows.map(x=>JSON.stringify(x)).join('\n')+'\n');
write('korpus_vsd.txt',[
 'KORPUS VSD KAKAO | versi 1.0.0 | akses 30 Oktober 2026',
 'Teks parafrasa dengan konteks penelitian dan sumber.','',
 ...chunks.flatMap(c=>['['+c.id+'] '+c.title,c.text,'Bukti: '+c.evidence_type,'Konteks: '+c.scope,
 'Batasan: '+c.limitations,'Lokator: '+c.source_locator,
 'Sumber: '+c.source_ids.map(s=>'['+s+'] '+sourceMap.get(s).url).join(' | '),''])
].join('\n'));
write('daftar_pustaka.md',[
 '# Daftar pustaka lengkap korpus VSD kakao','',
 'Akses: **30 Oktober 2026**. Seluruh 17 sumber isi korpus tercantum. Daftar ini lengkap untuk paket ini, bukan seluruh literatur VSD yang pernah diterbitkan. Tautan alternatif merujuk karya yang sama.','',
 ...sources.flatMap(s=>['## '+s.source_id,'',s.bibliography+' [Sumber]('+s.url+').','',
 '**Akses:** '+s.access_level+'. '+s.access_note,'',
 '**Potongan teks:** '+chunks.filter(c=>c.source_ids.includes(s.source_id)).map(c=>c.id).join(', ')+'.','',
 ...s.consulted_urls.filter(u=>u!==s.url).map((u,i)=>'- [Akses alternatif '+(i+1)+']('+u+')'),
 ...(s.metadata_crosscheck_urls||[]).map((u,i)=>'- [Pemeriksaan metadata tambahan '+(i+1)+'; bukan sumber fakta penyakit]('+u+')'),'']),
 '## Referensi teknis implementasi','',
 'Sumber teknis berikut mendukung implementasi dan validasi; tidak dihitung sebagai sumber fakta penyakit.','',
 ...technicalSources.map(([id,c,u])=>'- **'+id+'**. '+c+' [Dokumentasi]('+u+'). Akses '+accessDate+'.'),''
].join('\n'));

const ttl=[
 '@prefix vsd: <'+ns+'> .','@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .',
 '@prefix owl: <http://www.w3.org/2002/07/owl#> .','',
 'vsd:ontology a owl:Ontology ; rdfs:label "Ontologi operasional VSD kakao"@id ; owl:versionInfo "1.0.0" .',''
];
for(const [c,p,d] of classes)ttl.push('vsd:'+c+' a owl:Class ; rdfs:label '+JSON.stringify(c)+' ; rdfs:comment '+JSON.stringify(d)+'@id'+(p?' ; rdfs:subClassOf vsd:'+p:'')+' .','');
const rels=new Map();
for(const r of [...semanticRelations,...provenanceRelations])rels.set(r[0],[...(rels.get(r[0])||[]),r]);
const domainExpr=a=>a.length===1?'vsd:'+a[0]:'[ a owl:Class ; owl:unionOf ( '+a.map(c=>'vsd:'+c).join(' ')+' ) ]';
for(const [r,defs] of rels)ttl.push('vsd:'+r+' a owl:ObjectProperty ; rdfs:domain '+domainExpr(uniq(defs.map(d=>d[1])))+' ; rdfs:range '+domainExpr(uniq(defs.map(d=>d[2])))+' ; rdfs:comment '+JSON.stringify(uniq(defs.map(d=>d[3])).join(' '))+'@id .','');
ttl.push('# Vocabulary only. Exchange Claim and provenance with instance data.',
 '# Bare semantic triples lose study context and uncertainty.','');
write('ontologi_vsd.ttl',ttl.join('\n'));
const relCounts={CONTAINS:sources.length+entities.length+chunks.length+claims.length,
 NAMING_SUPPORTED_BY:entities.reduce((n,e)=>n+e.naming_source_ids.length,0),
 MENTIONS:chunkRows.reduce((n,c)=>n+c.mentioned_uris.length,0),
 CITES:chunks.reduce((n,c)=>n+c.source_ids.length,0)+claims.reduce((n,c)=>n+c.source_ids.length,0),
 SUPPORTED_BY:claims.length,HAS_SUBJECT:claims.length,HAS_OBJECT:claims.length,CORRECTS:1};
claims.forEach(c=>relCounts[c.predicate]=(relCounts[c.predicate]||0)+1);
const manifest={dataset_id:datasetId,version:'1.0.0',accessed_on:accessDate,
 counts:{sources:sources.length,chunks:chunks.length,entities:entities.length,claims:claims.length,classes:classes.length,
 semantic_relationship_types:semanticRelations.length,nodes:1+sources.length+chunks.length+entities.length+claims.length,
 relationships:Object.values(relCounts).reduce((a,b)=>a+b,0)},
 expected_relationship_counts:relCounts,words_by_source:wordsBySource,
 validation:{referential_integrity:'passed',domain_range:'passed',property_types:'passed',source_coverage:'passed',live_aura:'not_run'}};
write('manifest.json',JSON.stringify(manifest,null,2)+'\n');
write('ontologi_vsd.tex',makeDocument(m,sources,manifest));
const tick=String.fromCharCode(96);
write('README.md',[
 '# Dataset VSD kakao untuk Neo4j Aura','',
 '**'+sources.length+' sumber · '+chunks.length+' potongan teks · '+entities.length+' entitas · '+claims.length+' klaim · '+classes.length+' kelas.**','',
 '## Cara menjalankan','',
 '1. Buka instance Aura, pilih **Query**, lalu hubungkan ke database tujuan.',
 '2. Salin seluruh isi **00_constraints.cypher** ke editor Query dan jalankan.',
 '3. Salin seluruh isi **01_import_vsd.cypher** ke editor Query dan jalankan. Berkas ini adalah **satu pernyataan Cypher lengkap**.',
 '4. Hasil: sources_loaded='+sources.length+', entities_loaded='+entities.length+', chunks_loaded='+chunks.length+', claims_loaded='+claims.length+'.',
 '5. Jalankan tiap pernyataan dalam **02_validate.cypher** secara terpisah; lanjutkan dengan **03_examples.cypher**.','',
 'Berkas Cypher ini dijalankan melalui **Query**. Menu **Import** Aura memiliki alur sumber data seperti CSV, sehingga jangan mengunggah berkas ini sebagai CSV atau cadangan database. [Query](https://neo4j.com/docs/aura/query/introduction/), [Import](https://neo4j.com/docs/aura/import/introduction/).','',
 'Seluruh data tertanam dalam skrip. Tidak diperlukan APOC, LOAD CSV, URL data publik, atau kredensial di dalam berkas. MERGE memakai URI stabil sehingga pengulangan impor yang sama tidak menambah duplikat.','',
 '## Ontologi dan sumber','',
 '- **ontologi_vsd.pdf / .tex**: definisi kelas, properti, relasi, domain–range, aturan bukti, dan pustaka.',
 '- **ontologi_vsd.ttl**: kosakata kelas dan object properties RDFS/OWL; tidak menjalankan reasoner di Neo4j.',
 '- **daftar_pustaka.md**: seluruh sumber isi korpus, tingkat akses, serta referensi teknis.',
 '- **korpus_vsd.txt / .jsonl**: teks dengan konteks dan ID sumber.',
 '- **manifest.json / validation_report.json**: jumlah yang diharapkan dan hasil pengujian.','',
 tick.repeat(3)+'mermaid','flowchart LR',
 ' D[Dataset] -->|CONTAINS| C[Claim]',
 ' C -->|HAS_SUBJECT| A[Entity subjek]',
 ' C -->|HAS_OBJECT| B[Entity objek]',
 ' A -->|relasi semantik dengan claim_uri| B',
 ' C -->|SUPPORTED_BY| T[TextChunk]',
 ' C -->|CITES| S[Source]',' T -->|CITES| S',tick.repeat(3),'',
 'Baca **Claim** untuk konteks, jenis bukti, angka, dan keterbatasan relasi langsung. Hipotesis, anjuran, asosiasi, dan hasil negatif dipertahankan sebagai jenis bukti berbeda.','',
 'Korpus awal terkurasi; bukan tinjauan sistematis seluruh literatur VSD. Tingkat akses setiap sumber dicatat. Teks merupakan parafrasa; artikel lengkap tidak disalin. Paket belum memuat embedding, indeks vektor, atau sistem penjawab GraphRAG.','',
 '## Regenerasi','',
 'Jalankan **node build.mjs** untuk menghasilkan ulang Cypher, JSONL, LaTeX, TTL, dan dokumentasi dari sumber.json, potongan.json, serta model.mjs. PDF dikompilasi dengan XeLaTeX. Regenerasi menulis ulang berkas hasil di folder ini. Menghapus baris masukan tidak otomatis menghapus graf lama; perubahan versi memerlukan migrasi eksplisit.',''
].join('\n'));
console.log(JSON.stringify({status:'built',...manifest.counts},null,2));
