# Dataset VSD kakao untuk Neo4j Aura

**17 sumber · 39 potongan teks · 85 entitas · 57 klaim · 27 kelas.**

## Cara menjalankan

1. Buka instance Aura, pilih **Query**, lalu hubungkan ke database tujuan.
2. Salin seluruh isi **00_constraints.cypher** ke editor Query dan jalankan.
3. Salin seluruh isi **01_import_vsd.cypher** ke editor Query dan jalankan. Berkas ini adalah **satu pernyataan Cypher lengkap**.
4. Hasil: sources_loaded=17, entities_loaded=85, chunks_loaded=39, claims_loaded=57.
5. Jalankan tiap pernyataan dalam **02_validate.cypher** secara terpisah; lanjutkan dengan **03_examples.cypher**.

Berkas Cypher ini dijalankan melalui **Query**. Menu **Import** Aura memiliki alur sumber data seperti CSV, sehingga jangan mengunggah berkas ini sebagai CSV atau cadangan database. [Query](https://neo4j.com/docs/aura/query/introduction/), [Import](https://neo4j.com/docs/aura/import/introduction/).

Seluruh data tertanam dalam skrip. Tidak diperlukan APOC, LOAD CSV, URL data publik, atau kredensial di dalam berkas. MERGE memakai URI stabil sehingga pengulangan impor yang sama tidak menambah duplikat.

## Ontologi dan sumber

- **CATATAN_DATASET.md**: inventaris seluruh dataset, skema berkas, struktur graf, penggunaan, status validasi, dan batasan.
- **ontologi_vsd.pdf / .tex**: definisi kelas, properti, relasi, domain–range, aturan bukti, dan pustaka.
- **ontologi_vsd.ttl**: kosakata kelas dan object properties RDFS/OWL; tidak menjalankan reasoner di Neo4j.
- **daftar_pustaka.md**: seluruh sumber isi korpus, tingkat akses, serta referensi teknis.
- **korpus_vsd.txt / .jsonl**: teks dengan konteks dan ID sumber.
- **manifest.json / validation_report.json**: jumlah yang diharapkan dan hasil pengujian.

```mermaid
flowchart LR
 D[Dataset] -->|CONTAINS| C[Claim]
 C -->|HAS_SUBJECT| A[Entity subjek]
 C -->|HAS_OBJECT| B[Entity objek]
 A -->|relasi semantik dengan claim_uri| B
 C -->|SUPPORTED_BY| T[TextChunk]
 C -->|CITES| S[Source]
 T -->|CITES| S
```

Baca **Claim** untuk konteks, jenis bukti, angka, dan keterbatasan relasi langsung. Hipotesis, anjuran, asosiasi, dan hasil negatif dipertahankan sebagai jenis bukti berbeda.

Korpus awal terkurasi; bukan tinjauan sistematis seluruh literatur VSD. Tingkat akses setiap sumber dicatat. Teks merupakan parafrasa; artikel lengkap tidak disalin. Paket belum memuat embedding, indeks vektor, atau sistem penjawab GraphRAG.

## Regenerasi

Jalankan **node build.mjs** untuk menghasilkan ulang Cypher, JSONL, LaTeX, TTL, dan dokumentasi dari sumber.json, potongan.json, serta model.mjs. PDF dikompilasi dengan XeLaTeX. Regenerasi menulis ulang berkas hasil di folder ini. Menghapus baris masukan tidak otomatis menghapus graf lama; perubahan versi memerlukan migrasi eksplisit.
