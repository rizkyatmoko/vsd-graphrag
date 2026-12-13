# Catatan Dataset VSD Kakao

## Ringkasan paket

Paket versi `1.0.0` ini adalah korpus terkurasi untuk pemodelan penyakit vascular streak dieback (VSD) pada kakao di Neo4j Aura. Snapshot sumber diakses pada **30 Oktober 2026**. Isi korpus berupa parafrasa bahasa Indonesia yang mempertahankan penunjuk sumber, konteks penelitian, jenis bukti, dan batas interpretasi.

| Komponen | Jumlah | Keterangan |
|---|---:|---|
| Sumber isi korpus | 17 | Artikel ilmiah, basis data taksonomi, pedoman teknis, publikasi resmi, dan satu koreksi artikel. |
| Potongan teks | 39 | Potongan parafrasa yang masing-masing mempunyai ID sumber, lokasi sumber, jenis bukti, cakupan, dan keterbatasan. |
| Entitas | 85 | Penyakit, patogen, tanaman inang, gejala, tempat, klon, intervensi, metrik, dan konsep terkait. |
| Klaim | 57 | Pernyataan atomik berarah yang terhubung ke teks dan sumber pendukung. |
| Kelas ontologi | 27 | Kelas operasional untuk sumber daya graf dan entitas domain. |
| Jenis relasi semantik | 30 | Relasi seperti `CAUSED_BY`, `HAS_SYMPTOM`, `REPORTED_IN`, dan relasi hasil penelitian yang berkualifikasi. |
| Hasil impor | 199 simpul; 768 relasi | Jumlah yang diharapkan setelah menjalankan Cypher pada basis data kosong atau versi dataset yang sama. |

## Ruang lingkup isi

Korpus mencakup identitas dan sinonim patogen, gejala, epidemiologi/penularan, lokasi pelaporan, deteksi, ketahanan klon, genetika, pengendalian, dan pembeda untuk mati ranting oleh *Lasiodiplodia*. VSD, patogen, dan inang dimodelkan sebagai entitas terpisah. Klaim hipotesis, asosiasi, rekomendasi, dan hasil negatif tidak diubah menjadi sebab-akibat umum.

Paket ini adalah korpus awal terkurasi, bukan tinjauan sistematis seluruh literatur VSD. Tidak ada artikel penuh berhak cipta yang didistribusikan di sini; teks korpus adalah parafrasa. Tingkat akses dan keterbatasan setiap sumber dicatat pada metadata sumber dan daftar pustaka.

## Isi setiap berkas

| Berkas | Isi dan kegunaan |
|---|---|
| `00_constraints.cypher` | Constraint URI unik sebelum impor. |
| `01_import_vsd.cypher` | Satu pernyataan Cypher mandiri untuk membuat seluruh graf dengan `MERGE`; jalankan melalui Aura **Query**. |
| `02_validate.cypher` | Delapan pemeriksaan struktur, sumber, kardinalitas, dan duplikasi; jalankan setiap pernyataan secara terpisah. |
| `03_examples.cypher` | Delapan contoh pencarian gejala, bukti, pengukuran, alias, dan pustaka. |
| `sumber.json` | Metadata lengkap 17 sumber: sitasi, URL, catatan akses, dan tingkat akses. |
| `potongan.json` | Masukan 39 potongan teks beserta sumber, penunjuk lokasi, bukti, cakupan, dan batasan. |
| `korpus_vsd.jsonl` | Versi satu baris per potongan untuk pemrosesan programatik. |
| `korpus_vsd.txt` | Versi teks yang mudah dibaca. |
| `entitas.jsonl` | 85 entitas kanonis, kelas, alias, dan sumber penamaan. |
| `klaim.jsonl` | 57 klaim atomik beserta subjek, predikat, objek, nilai/metrik bila ada, konteks, dan jejak sumber. |
| `ontologi_vsd.ttl` | Kosakata RDFS/OWL: kelas, pewarisan, object properties, serta domain/range. Tidak memuat instance graf. |
| `ontologi_vsd.tex` | Dokumen LaTeX ontologi yang dapat disunting. |
| `ontologi_vsd.pdf` | Dokumen ontologi 11 halaman yang telah dirender dan diperiksa visual. |
| `daftar_pustaka.md` | Daftar pustaka lengkap semua sumber isi korpus, plus referensi teknis implementasi. |
| `manifest.json` | Hitungan target, hitungan relasi per tipe, cakupan sumber, dan hasil pemeriksaan generator. |
| `validation_report.json` | Laporan uji impor lokal, termasuk impor ulang tanpa duplikasi. |
| `README.md` | Petunjuk singkat penggunaan Neo4j Aura, batasan, dan regenerasi. |
| `CATATAN_DATASET.md` | Inventaris paket ini, fungsi setiap berkas, struktur graf, penggunaan, dan batasan. |
| `model.mjs` | Model tunggal yang mendefinisikan kelas, entitas, properti, relasi, dan klaim. |
| `build.mjs` | Generator artefak Cypher, JSONL, TTL, dokumen, dan manifest. |
| `document.mjs` dan `ontologi_template.tex` | Pembentuk dokumen ontologi LaTeX. |
| `queries_for_test.json` | Definisi query yang dipakai pada uji lokal. |

## Struktur graf Neo4j

Graf terdiri dari simpul `Dataset`, `Source`, `TextChunk`, `Claim`, dan `Entity`. Setiap `Claim` memiliki satu `HAS_SUBJECT`, satu `HAS_OBJECT`, minimal satu `SUPPORTED_BY` ke `TextChunk`, dan minimal satu `CITES` ke `Source`. Relasi semantik langsung antara entitas membawa `claim_uri`, sehingga penelusuran graf tetap dapat kembali ke klaim, teks, dan pustaka asalnya.

## Penggunaan di Neo4j Aura

1. Di Aura, buka **Query** dan hubungkan ke database tujuan.
2. Jalankan seluruh isi `00_constraints.cypher`.
3. Jalankan seluruh isi `01_import_vsd.cypher`.
4. Jalankan setiap query dalam `02_validate.cypher`, lalu gunakan `03_examples.cypher` untuk eksplorasi.

`01_import_vsd.cypher` bukan CSV dan tidak ditujukan untuk menu **Import** Aura. Seluruh data tertanam di dalam skrip; paket tidak memerlukan APOC, `LOAD CSV`, URL jarak jauh, atau kredensial. URI stabil dan `MERGE` membuat pengulangan impor versi yang sama tidak menambah duplikasi.

## Status validasi dan batasan

`validation_report.json` mencatat keberhasilan impor pada Neo4j Kernel 2026.03.1, dengan Cypher 5/25. Uji memverifikasi jumlah simpul/relasi, impor kedua tanpa pertambahan data, integritas sumber dan teks, kardinalitas klaim, relasi semantik, pengukuran numerik, dan query contoh. Paket belum dijalankan pada instance Aura milik pengguna.

Untuk memperbarui korpus, ubah masukan dan model dengan hati-hati lalu jalankan `node build.mjs` dari folder ini. PDF perlu dikompile ulang dengan XeLaTeX. Menghapus baris masukan tidak menghapus simpul yang telah ada di graf; perubahan versi memerlukan migrasi eksplisit.
