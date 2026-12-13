"""Enrichment layer for the VSD-kakao knowledge graph (accessed 2026-11-08).

Single source of truth for the enrichment: sources S18-S34, text chunks ENR001-ENR030,
new entities and atomic claims. Schema mirrors data_vsd_kakao (sumber.json, potongan.json,
entitas.jsonl, klaim.jsonl) so both layers load into the same Neo4j graph.

Curation rules carried over from the original package:
- Texts are paraphrases in Indonesian, never copied article text.
- Each claim keeps evidence_type, scope, limitations, chunk_ids and source_ids.
- Association, hypothesis, preprint and negative results stay distinct from causation
  (e.g. ASSOCIATED_WITH_ORGANISM instead of CAUSED_BY for CWBD and US woody-ornamental VSD).
- Pathogen presence (PRESENT_IN, all hosts) is kept separate from disease reports (REPORTED_IN).
"""

DATASET_ID = "vsd-kakao-enrichment-2026-11-08"
BASE_DATASET_ID = "vsd-kakao-2026-10-30"
ACCESSED = "2026-11-08"
NS = "urn:vsd-kakao:"

# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

def _src(sid, authors, year, title, publication, type_, url, access_level, access_note,
         bibliography, doi=None, consulted=None, **extra):
    d = dict(source_id=sid, authors=authors, year=year, title=title, publication=publication,
             type=type_, url=url, doi=doi, access_level=access_level, access_note=access_note,
             bibliography=bibliography, consulted_urls=consulted or [url])
    d.update(extra)
    return d


SOURCES = [
    _src("S18", ["European and Mediterranean Plant Protection Organization"], None,
         "Rhizoctonia theobromae (ONCOTH): distribution", "EPPO Global Database",
         "basis_data_sebaran_resmi", "https://gd.eppo.int/taxon/ONCOTH/distribution",
         "halaman_basis_data_dibaca",
         "Tabel sebaran dibaca 8 November 2026. Status berlaku untuk organisme pada semua inang; tabel tidak memuat tahun laporan pertama.",
         "European and Mediterranean Plant Protection Organization. (tanpa tahun). Rhizoctonia theobromae (ONCOTH): distribution. EPPO Global Database. Diakses 8 November 2026."),
    _src("S19", ["European and Mediterranean Plant Protection Organization"], None,
         "Rhizoctonia theobromae (ONCOTH): host plants", "EPPO Global Database",
         "basis_data_inang_resmi", "https://gd.eppo.int/taxon/ONCOTH/hosts",
         "halaman_basis_data_dibaca",
         "Daftar inang dibaca 8 November 2026. EPPO menyatakan kategori inang bersifat indikatif.",
         "European and Mediterranean Plant Protection Organization. (tanpa tahun). Rhizoctonia theobromae (ONCOTH): host plants. EPPO Global Database. Diakses 8 November 2026."),
    _src("S20", ["IPPC Secretariat", "POARS Steering Group"], 2025,
         "IPPC Pest Alert – Rhizoctonia theobromae (Cantharellales: Ceratobasidiaceae)",
         "International Plant Protection Convention (IPPC)", "peringatan_hama_resmi",
         "https://ippc.int/en/core-activities/capacity-development/programmes/strenghtening-pest-outbreak-alert-and-response-systems/pest-alerts-d/2/",
         "halaman_resmi_dibaca",
         "Halaman peringatan dibaca 8 November 2026. Tanggal terbit 27 November 2025. Penomoran rujukan di halaman tidak konsisten.",
         "IPPC Secretariat. (2025, 27 November). IPPC Pest Alert – Rhizoctonia theobromae (Cantharellales: Ceratobasidiaceae). POARS, International Plant Protection Convention.",
         date_published="2025-11-27"),
    _src("S21", ["European and Mediterranean Plant Protection Organization"], 2026,
         "EPPO Alert List – Vascular streak dieback (woody ornamentals, USA)", "EPPO Alert List",
         "daftar_waspada_resmi",
         "https://eppo.int/ACTIVITIES/plant_quarantine/alert_list_fungi/vascular_streak_dieback",
         "halaman_resmi_dibaca",
         "Halaman Alert List dibaca 8 November 2026; merujuk EPPO RS 2024/110 dan RS 2026/014. Tahun mengikuti pembaruan terakhir yang dirujuk halaman.",
         "European and Mediterranean Plant Protection Organization. (2026). EPPO Alert List – Vascular streak dieback. Diakses 8 November 2026."),
    _src("S22", ["K. H. Belay", "S. Abdelrazek", "S. Kaur", "R. Mazloom", "D. Bily", "T. Gyatso", "F. A. Avin",
                 "J. Bonkowski", "P. Liyanapathiranage", "L. Rodriguez Salamanca", "L. S. Heath", "F. Baysal-Gurel",
                 "B. A. Vinatzer"],
         2026,
         "Genomic insights into Ceratobasidium sp. associated with vascular streak dieback of woody ornamentals in the United States using a metagenomic sequencing approach",
         "Microbiology Spectrum", "artikel_penelitian", "https://doi.org/10.1128/spectrum.02523-25",
         "teks_lengkap_sebagian_dibaca",
         "Teks lengkap PMC12955466 dibaca sekitar 100.000 karakter pertama (pendahuluan, metode, hasil, sebagian diskusi). Nama penulis dicatat dalam bentuk inisial sesuai sumber.",
         "Belay, K. H., Abdelrazek, S., Kaur, S., Mazloom, R., Bily, D., Gyatso, T., Avin, F. A., Bonkowski, J., Liyanapathiranage, P., Rodriguez Salamanca, L., Heath, L. S., Baysal-Gurel, F., & Vinatzer, B. A. (2026). Genomic insights into Ceratobasidium sp. associated with vascular streak dieback of woody ornamentals in the United States using a metagenomic sequencing approach. Microbiology Spectrum, 14(3), e02523-25.",
         doi="10.1128/spectrum.02523-25", consulted=["https://pmc.ncbi.nlm.nih.gov/articles/PMC12955466"],
         volume="14", issue="3", pages="e02523-25"),
    _src("S23", ["A. M. Leiva", "J. M. Pardo", "W. Arinaitwe", "et al."], 2023,
         "Ceratobasidium sp. is associated with cassava witches' broom disease, a re-emerging threat to cassava cultivation in Southeast Asia",
         "Scientific Reports", "artikel_penelitian", "https://doi.org/10.1038/s41598-023-49735-5",
         "abstrak_dan_ringkasan_terindeks",
         "Isi dibatasi pada abstrak dan ringkasan terindeks (PMC10728180, DOAJ) serta abstrak konferensi APPS 2023 (CGSpace hdl 10568/138757). Daftar penulis lengkap belum diverifikasi.",
         "Leiva, A. M., Pardo, J. M., Arinaitwe, W., et al. (2023). Ceratobasidium sp. is associated with cassava witches' broom disease, a re-emerging threat to cassava cultivation in Southeast Asia. Scientific Reports, 13, 22500.",
         doi="10.1038/s41598-023-49735-5",
         consulted=["https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10728180/",
                    "https://cgspace.cgiar.org/items/99a244f4-bda5-4941-a584-caa435283ae0/full"],
         volume="13", pages="22500"),
    _src("S24", ["A. Gil-Ordóñez", "J. M. Pardo", "S. Sheat", "et al."], 2024,
         "Isolation, genome analysis and tissue localization of Ceratobasidium theobromae, a new encounter pathogen of cassava in Southeast Asia",
         "Scientific Reports", "artikel_penelitian", "https://doi.org/10.1038/s41598-024-69061-8",
         "abstrak_dan_ringkasan_terindeks",
         "Isi dibatasi pada abstrak terindeks (DOAJ, Alliance Bioversity-CIAT). Daftar penulis lengkap belum diverifikasi.",
         "Gil-Ordóñez, A., Pardo, J. M., Sheat, S., et al. (2024). Isolation, genome analysis and tissue localization of Ceratobasidium theobromae, a new encounter pathogen of cassava in Southeast Asia. Scientific Reports, 14(1), 18139.",
         doi="10.1038/s41598-024-69061-8",
         consulted=["https://alliancebioversityciat.org/publications-data/isolation-genome-analysis-and-tissue-localization-ceratobasidium-theobromae-new"],
         volume="14", issue="1", pages="18139"),
    _src("S25", ["Shahin S. Ali", "Asman Asman", "Jonathan Shao", "Amanda P. Firmansyah", "Agung W. Susilo",
                 "Ade Rosmana", "Peter McMahon", "Muhammad Junaid", "David Guest", "Tee Yei Kheng",
                 "Lyndel W. Meinhardt", "Bryan A. Bailey"], 2019,
         "Draft genome sequence of fastidious pathogen Ceratobasidium theobromae, which causes vascular-streak dieback in Theobroma cacao",
         "Fungal Biology and Biotechnology", "artikel_penelitian", "https://doi.org/10.1186/s40694-019-0077-6",
         "abstrak_dibaca",
         "Isi dibatasi pada abstrak (PMC6767637).",
         "Ali, S. S., Asman, A., Shao, J., Firmansyah, A. P., Susilo, A. W., Rosmana, A., McMahon, P., Junaid, M., Guest, D., Kheng, T. Y., Meinhardt, L. W., & Bailey, B. A. (2019). Draft genome sequence of fastidious pathogen Ceratobasidium theobromae, which causes vascular-streak dieback in Theobroma cacao. Fungal Biology and Biotechnology, 6, 14.",
         doi="10.1186/s40694-019-0077-6", consulted=["https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6767637/"],
         volume="6", pages="14"),
    _src("S26", ["David Guest", "Philip Keane"], 2007,
         "Vascular-Streak Dieback: A New Encounter Disease of Cacao in Papua New Guinea and Southeast Asia Caused by the Obligate Basidiomycete Oncobasidium theobromae",
         "Phytopathology", "artikel_ulasan", "https://doi.org/10.1094/PHYTO-97-12-1654",
         "abstrak_dibaca",
         "Isi dibatasi pada abstrak (APS, PubMed).",
         "Guest, D., & Keane, P. (2007). Vascular-Streak Dieback: A New Encounter Disease of Cacao in Papua New Guinea and Southeast Asia Caused by the Obligate Basidiomycete Oncobasidium theobromae. Phytopathology, 97(12), 1654–1657.",
         doi="10.1094/PHYTO-97-12-1654",
         consulted=["https://apsnet.org/publications/phytopathology/2007/December/Pages/97_12_1654.aspx"],
         volume="97", issue="12", pages="1654–1657"),
    _src("S27", ["A. Rosmana", "N. Nasaruddin", "H. Hendarto", "A. A. Hakkar", "N. Agriansyah"], 2016,
         "Endophytic Association of Trichoderma asperellum within Theobroma cacao Suppresses Vascular Streak Dieback Incidence and Promotes Side Graft Growth",
         "Mycobiology", "artikel_penelitian", "https://doi.org/10.5941/MYCO.2016.44.3.180",
         "teks_lengkap_dibaca",
         "Teks lengkap PMC5078131 dibaca. Angka kejadian pada abstrak dan bagian hasil sedikit berbeda; korpus memakai bagian hasil.",
         "Rosmana, A., Nasaruddin, N., Hendarto, H., Hakkar, A. A., & Agriansyah, N. (2016). Endophytic Association of Trichoderma asperellum within Theobroma cacao Suppresses Vascular Streak Dieback Incidence and Promotes Side Graft Growth. Mycobiology, 44(3), 180–186.",
         doi="10.5941/MYCO.2016.44.3.180", consulted=["https://pmc.ncbi.nlm.nih.gov/articles/PMC5078131"],
         volume="44", issue="3", pages="180–186"),
    _src("S28", ["Wouter Vanhove", "Niels Vanhoudt", "Patrick Van Damme"], 2016,
         "Biocontrol of vascular streak dieback (Ceratobasidium theobromae) on cacao through induced systemic resistance and direct antagonism",
         "Biocontrol Science and Technology", "artikel_penelitian", "https://doi.org/10.1080/09583157.2015.1128527",
         "abstrak_dan_ringkasan_terindeks",
         "Halaman penerbit menolak akses (HTTP 403); isi dibatasi pada abstrak terindeks (AGRIS, CORE). Volume dan halaman belum diverifikasi.",
         "Vanhove, W., Vanhoudt, N., & Van Damme, P. (2016). Biocontrol of vascular streak dieback (Ceratobasidium theobromae) on cacao through induced systemic resistance and direct antagonism. Biocontrol Science and Technology.",
         doi="10.1080/09583157.2015.1128527",
         consulted=["https://agris.fao.org/search/en/records/65de9d944c5aef494fdcc0cd", "https://core.ac.uk/works/11289354"]),
    _src("S29", ["A.-R. Sayadi Maazou", "F. Doare", "E. Louisanna", "H. Vignes", "D. Tharreau", "H. Adreit",
                 "C. Cayron", "G. M. Ten Hoopen"], 2026,
         "Cassava witches' broom disease in French Guiana: a threat to cacao cultivation and its biodiversity?",
         "bioRxiv (pracetak, belum ditelaah sejawat)", "pracetak", "https://bio.sciencecast.org/casts/sm82i41qjho6",
         "ringkasan_pracetak_dibaca",
         "Pracetak 8 April 2026, belum ditelaah sejawat. DOI dicatat sesuai halaman ScienceCast dan belum diverifikasi di bioRxiv.",
         "Sayadi Maazou, A.-R., Doare, F., Louisanna, E., Vignes, H., Tharreau, D., Adreit, H., Cayron, C., & Ten Hoopen, G. M. (2026). Cassava witches' broom disease in French Guiana: a threat to cacao cultivation and its biodiversity? bioRxiv (preprint).",
         doi="10.64898/2026.04.05.716555", preprint=True),
    _src("S30", ["S. A. S. Oliveira", "S. Sheat", "P. Margaria", "et al."], 2025,
         "Rhizoctonia theobromae associated with a severe witches' broom outbreak in cassava of the Brazilian rainforest and evidence of its Southeast Asian origin",
         "bioRxiv (pracetak, belum ditelaah sejawat)", "pracetak", "https://doi.org/10.1101/2025.02.14.638269",
         "ringkasan_terindeks",
         "Pracetak Februari 2025, belum ditelaah sejawat; isi dibatasi pada ringkasan terindeks dan rujukan IPPC. Daftar penulis lengkap belum diverifikasi.",
         "Oliveira, S. A. S., Sheat, S., Margaria, P., et al. (2025). Rhizoctonia theobromae associated with a severe witches' broom outbreak in cassava of the Brazilian rainforest and evidence of its Southeast Asian origin. bioRxiv (preprint).",
         doi="10.1101/2025.02.14.638269",
         consulted=["https://www.biorxiv.org/content/10.1101/2025.02.14.638269.full.pdf"], preprint=True),
    _src("S31", ["D. M. Landicho", "R. J. M. Montañez", "V. S. Manayon", "et al."], 2025,
         "Detection, isolation, and identification of Rhizoctonia theobromae associated with Cassava witches' broom disease in the Philippines",
         "Physiological and Molecular Plant Pathology", "artikel_penelitian",
         "https://gd.eppo.int/taxon/ONCOTH/distribution/PH",
         "metadata_dan_rujukan_basis_data",
         "Judul, jurnal, dan provinsi deteksi diambil dari rujukan EPPO dan IPPC; abstrak dan teks lengkap belum dibaca.",
         "Landicho, D. M., Montañez, R. J. M., Manayon, V. S., et al. (2025). Detection, isolation, and identification of Rhizoctonia theobromae associated with Cassava witches' broom disease in the Philippines. Physiological and Molecular Plant Pathology, 140, 102872.",
         volume="140", pages="102872"),
    _src("S32", ["J. M. Pardo", "A. Gil-Ordóñez", "A. M. Leiva", "et al."], 2024,
         "First report of cassava witches' broom disease and Ceratobasidium theobromae in the Americas",
         "New Disease Reports", "laporan_penyakit_baru",
         "https://cgiar.org/research/publication/first-report-cassava-witches-broom-disease-ceratobasidium-theobromae-americas",
         "metadata_dan_ringkasan_basis_data",
         "Isi dibatasi pada ringkasan EPPO Reporting Service dan rujukan IPPC.",
         "Pardo, J. M., Gil-Ordóñez, A., Leiva, A. M., et al. (2024). First report of cassava witches' broom disease and Ceratobasidium theobromae in the Americas. New Disease Reports, 50(1), e70002.",
         volume="50", issue="1", pages="e70002"),
    _src("S33", ["A. K. Parawansa", "et al."], 2022,
         "Severity and changed symptoms of vascular streak dieback caused by Ceratobasidium theobromae in several cocoa (Theobroma cacao) clones in Sulawesi, Indonesia",
         "Tropical Plant Pathology", "artikel_penelitian", "https://doi.org/10.1007/s40858-022-00526-9",
         "abstrak_terindeks",
         "Isi dibatasi pada abstrak terindeks (X-MOL, Pestinfo). Ringkasan hanya menyebut nama keluarga penulis pertama; inisial disimpulkan dari S06 dan daftar penulis lengkap belum diverifikasi.",
         "Parawansa, A. K., et al. (2022). Severity and changed symptoms of vascular streak dieback caused by Ceratobasidium theobromae in several cocoa (Theobroma cacao) clones in Sulawesi, Indonesia. Tropical Plant Pathology, 47, 754–769.",
         doi="10.1007/s40858-022-00526-9", consulted=["https://x-mol.com/paper/1563596011459547136"],
         volume="47", pages="754–769"),
    _src("S34", ["Mariana Ceci"], 2025,
         "Fungo vindo da Ásia destrói plantações de mandioca da região Norte", "Revista Pesquisa FAPESP",
         "artikel_media_sains",
         "https://revistapesquisa.fapesp.br/fungo-vindo-da-asia-destroi-plantacoes-de-mandioca-da-regiao-norte/",
         "teks_lengkap_dibaca",
         "Artikel media sains, terbit daring 15 November 2025 (diperbarui 2 Desember 2025). Bukan publikasi penelitian primer.",
         "Ceci, M. (2025, 15 November). Fungo vindo da Ásia destrói plantações de mandioca da região Norte. Revista Pesquisa FAPESP, 358.",
         date_published="2025-11-15"),
]

# ---------------------------------------------------------------------------
# Entities (new). Existing entity ids from data_vsd_kakao are reused directly.
# ---------------------------------------------------------------------------

def _ent(eid, name, etype, aliases=(), sources=()):
    return dict(id=eid, name=name, entity_type=etype, aliases=list(aliases), naming_source_ids=list(sources))


ENTITIES = [
    # Diseases
    _ent("cwbd", "Cassava witches' broom disease", "Disease",
         ["CWBD", "penyakit sapu setan singkong", "vassoura-de-bruxa da mandioca"], ["S23", "S20"]),
    _ent("vsd_ornamental", "VSD tanaman hias berkayu (AS)", "Disease",
         ["Vascular streak dieback of woody ornamentals", "VSD redbud"], ["S21", "S22"]),
    # Host plants (species and genera)
    _ent("cassava", "Manihot esculenta", "HostPlant", ["singkong", "ubi kayu", "cassava", "mandioca", "MANES"], ["S19", "S23"]),
    _ent("lonicera", "Lonicera japonica", "HostPlant", ["honeysuckle Jepang", "LONJA"], ["S19"]),
    _ent("avocado", "Persea americana", "HostPlant", ["alpukat", "avocado", "PEBAM"], ["S19"]),
    _ent("redbud", "Cercis canadensis", "HostPlant", ["eastern redbud"], ["S21", "S22"]),
    _ent("acer_freemanii", "Acer × freemanii", "HostPlant", ["Freeman maple"], ["S22"]),
    _ent("cornus_florida", "Cornus florida", "HostPlant", ["flowering dogwood"], ["S22"]),
    _ent("acer", "Acer (genus)", "HostPlant", ["maple"], ["S21"]),
    _ent("cornus", "Cornus (genus)", "HostPlant", ["dogwood"], ["S21"]),
    _ent("carpinus", "Carpinus (genus)", "HostPlant", ["hornbeam"], ["S21"]),
    _ent("catalpa", "Catalpa (genus)", "HostPlant", [], ["S21"]),
    _ent("magnolia", "Magnolia (genus)", "HostPlant", [], ["S21"]),
    _ent("prunus", "Prunus (genus)", "HostPlant", [], ["S21"]),
    _ent("quercus", "Quercus (genus)", "HostPlant", ["oak"], ["S21"]),
    _ent("viburnum", "Viburnum (genus)", "HostPlant", [], ["S21"]),
    # Organisms
    _ent("csp_us", "Ceratobasidium sp. (VSD AS)", "AssociatedFungus", ["Csp", "Ceratobasidium sp. D.P. Rogers"], ["S21", "S22"]),
    _ent("botryosphaeria", "Botryosphaeria spp.", "AssociatedFungus", ["Botryosphaeria dothidea"], ["S21", "S22"]),
    _ent("phomopsis", "Phomopsis spp.", "AssociatedFungus", [], ["S21"]),
    _ent("phytoplasma", "Fitoplasma", "Pathogen", ["phytoplasma"], ["S23"]),
    _ent("t_harzianum", "Trichoderma harzianum", "BiocontrolAgent", [], ["S28"]),
    _ent("bacillus", "Bacillus sp.", "BiocontrolAgent", [], ["S28"]),
    _ent("enterobacter", "Enterobacter spp.", "BiocontrolAgent", [], ["S28"]),
    _ent("lao1", "LAO1", "Isolate", ["C. theobromae LAO1"], ["S22"]),
    _ent("ct2", "CT2", "Isolate", ["C. theobromae CT2"], ["S22"]),
    _ent("gudang4", "Gudang 4", "Isolate", ["C. theobromae Gudang 4"], ["S22"]),
    # Genetic features
    _ent("ct_genome_cacao", "Draf genom C. theobromae asal kakao (2019)", "GeneticFeature", [], ["S25"]),
    _ent("ct_genome_cassava", "Genom C. theobromae asal singkong (2024)", "GeneticFeature", [], ["S24"]),
    _ent("csp_us_genomes", "Draf genom Ceratobasidium sp. AS (17 rakitan)", "GeneticFeature", [], ["S22"]),
    _ent("effectors", "Protein efektor tersekresi", "GeneticFeature", ["secreted effector proteins"], ["S25", "S22"]),
    _ent("cwde", "Enzim pendegradasi dinding sel tanaman", "GeneticFeature", ["plant cell wall degrading enzymes", "CWDE"], ["S25"]),
    # Research metrics
    _ent("genome_size", "Ukuran genom", "ResearchMetric", ["genome size"], ["S25", "S24", "S22"]),
    _ent("gene_count", "Jumlah gen penyandi protein", "ResearchMetric", ["protein-coding gene count"], ["S25", "S22"]),
    _ent("effector_count", "Jumlah efektor terprediksi", "ResearchMetric", [], ["S25"]),
    _ent("gc_content", "Kandungan G+C", "ResearchMetric", ["GC content"], ["S24"]),
    _ent("yield_loss", "Kehilangan hasil", "ResearchMetric", ["yield loss"], ["S20"]),
    _ent("spread_distance", "Jarak sebaran infeksi alami", "ResearchMetric", [], ["S26", "S20"]),
    _ent("host_range", "Kisaran inang", "ResearchMetric", ["host range"], ["S21", "S22"]),
    _ent("unsellable_stock", "Proporsi stok pembibitan tidak layak jual", "ResearchMetric", [], ["S21"]),
    _ent("symptomatic_leaf_share", "Proporsi daun bergejala", "ResearchMetric", [], ["S33"]),
    # Symptoms
    _ent("leaf_scorch", "Tepi daun hangus", "Symptom", ["marginal leaf scorch"], ["S21", "S22"]),
    _ent("wilting", "Layu", "Symptom", ["wilt"], ["S21", "S22", "S30"]),
    _ent("stunting", "Pertumbuhan kerdil", "Symptom", ["stunting"], ["S21", "S22"]),
    _ent("branch_dieback", "Kematian cabang", "Symptom", ["branch dieback", "mati ranting"], ["S21", "S26"]),
    _ent("plant_death", "Kematian tanaman", "Symptom", ["tree death"], ["S21", "S30"]),
    _ent("canker", "Kanker batang", "Symptom", ["canker"], ["S21"]),
    _ent("witches_broom", "Sapu setan (proliferasi tunas)", "Symptom", ["witches' broom"], ["S23", "S30"]),
    _ent("vascular_necrosis", "Nekrosis pembuluh", "Symptom", ["vascular necrosis"], ["S29", "S30"]),
    _ent("white_mycelium", "Lapisan miselium putih pada tunas", "Symptom", [], ["S34"]),
    # Plant parts / materials
    _ent("epidermis", "Epidermis batang", "PlantPart", ["epidermis"], ["S24"]),
    _ent("cassava_cuttings", "Stek batang singkong", "PlantMaterial", ["cassava stem cuttings", "stakes"], ["S20", "S23"]),
    _ent("fg_cacao", "Kakao muda di samping singkong bergejala CWBD (Guyana Prancis)", "PlantMaterial", [], ["S29"]),
    # Processes
    _ent("grafting", "Penyambungan (grafting)", "Process", ["grafting"], ["S23"]),
    _ent("plant_trade", "Perdagangan dan perpindahan bahan tanam jarak jauh", "Process", ["plants for planting trade"], ["S20", "S21"]),
    _ent("tool_use", "Alat pangkas dan sambung", "Process", ["pruning and grafting tools"], ["S21"]),
    # Interventions
    _ent("clean_planting", "Bahan tanam bebas Ceratobasidium", "Intervention", ["clean planting material"], ["S23"]),
    _ent("quarantine_protocol", "Protokol karantina tumbuhan", "Intervention", ["quarantine measures"], ["S23", "S26"]),
    _ent("removal_burning", "Pembongkaran dan pembakaran tanaman terinfeksi", "Intervention", [], ["S21", "S34"]),
    _ent("tool_sanitation", "Sanitasi alat pertanian", "Intervention", [], ["S34"]),
    _ent("scion_soak_asperellum", "Perendaman entres dengan T. asperellum saat sambung samping", "Intervention", [], ["S27"]),
    _ent("bacterial_elicitor", "Inokulasi elisitor bakteri", "Intervention", [], ["S28"]),
    _ent("harzianum_treatment", "Perlakuan T. harzianum", "Intervention", [], ["S28"]),
    _ent("asperellum_isr", "T. asperellum sebagai elisitor ketahanan sistemik", "Intervention", [], ["S28"]),
    # Detection methods
    _ent("qpcr", "PCR real-time (qPCR)", "DetectionMethod", ["real-time PCR"], ["S21", "S22"]),
    _ent("metagenomics", "Sekuensing metagenomik", "DetectionMethod", ["shotgun metagenomics", "Oxford Nanopore"], ["S22", "S23", "S30"]),
    _ent("rnascope", "RNAscope (hibridisasi in situ)", "DetectionMethod", [], ["S24"]),
    _ent("transcriptomics", "Transkriptomik jaringan batang", "DetectionMethod", ["RNA-seq"], ["S25"]),
    # Cultivars
    _ent("pbc123", "PBC123", "Cultivar", ["PBC 123"], ["S33"]),
    _ent("genij", "GeniJ", "Cultivar", [], ["S33"]),
    _ent("m04", "M-04", "Cultivar", ["M04"], ["S27", "S33"]),
    # Places: regions and countries
    _ent("southeast_asia", "Asia Tenggara", "Place", ["Southeast Asia"], ["S20", "S23"]),
    _ent("melanesia", "Melanesia", "Place", [], ["S20", "S26"]),
    _ent("south_america", "Amerika Selatan", "Place", ["South America"], ["S20"]),
    _ent("north_america", "Amerika Utara", "Place", ["North America"], ["S21"]),
    _ent("malaysia", "Malaysia", "Place", [], ["S18", "S20"]),
    _ent("philippines", "Filipina", "Place", ["Philippines"], ["S18", "S20"]),
    _ent("thailand", "Thailand", "Place", [], ["S18", "S23"]),
    _ent("vietnam", "Vietnam", "Place", ["Viet Nam"], ["S18", "S20"]),
    _ent("myanmar", "Myanmar", "Place", [], ["S18"]),
    _ent("cambodia", "Kamboja", "Place", ["Cambodia"], ["S18", "S23"]),
    _ent("laos", "Laos", "Place", ["Lao PDR"], ["S18", "S20"]),
    _ent("china", "Tiongkok", "Place", ["China"], ["S18"]),
    _ent("india", "India", "Place", [], ["S18"]),
    _ent("brazil", "Brasil", "Place", ["Brazil"], ["S18", "S20"]),
    _ent("french_guiana", "Guyana Prancis", "Place", ["French Guiana", "Guyane"], ["S18", "S20"]),
    _ent("suriname", "Suriname", "Place", [], ["S18"]),
    _ent("usa", "Amerika Serikat", "Place", ["USA", "United States"], ["S21"]),
    # Places: subnational
    _ent("sabah", "Sabah", "Place", [], ["S18"]),
    _ent("west_malaysia", "Malaysia Barat", "Place", ["Peninsular Malaysia"], ["S18"]),
    _ent("hainan", "Hainan", "Place", [], ["S18"]),
    _ent("guangdong", "Guangdong", "Place", [], ["S18"]),
    _ent("kerala", "Kerala", "Place", [], ["S18"]),
    _ent("tamil_nadu", "Tamil Nadu", "Place", [], ["S18"]),
    _ent("amapa", "Amapá", "Place", ["Amapa"], ["S18", "S32"]),
    _ent("para", "Pará", "Place", ["Para"], ["S18", "S34"]),
    _ent("oiapoque", "Oiapoque", "Place", [], ["S30", "S34"]),
    _ent("almeirim", "Almeirim", "Place", [], ["S34"]),
    _ent("ntb", "Nusa Tenggara Barat", "Place", ["NTB"], ["S12"]),
    _ent("alabama", "Alabama", "Place", [], ["S21"]),
    _ent("florida", "Florida", "Place", [], ["S21"]),
    _ent("indiana", "Indiana", "Place", [], ["S21", "S22"]),
    _ent("maryland", "Maryland", "Place", [], ["S21", "S22"]),
    _ent("missouri", "Missouri", "Place", [], ["S21", "S22"]),
    _ent("north_carolina", "North Carolina", "Place", [], ["S21", "S22"]),
    _ent("oklahoma", "Oklahoma", "Place", [], ["S21"]),
    _ent("oregon", "Oregon", "Place", [], ["S21"]),
    _ent("pennsylvania", "Pennsylvania", "Place", [], ["S21"]),
    _ent("south_carolina", "South Carolina", "Place", [], ["S21"]),
    _ent("tennessee", "Tennessee", "Place", [], ["S21", "S22"]),
    _ent("virginia", "Virginia", "Place", [], ["S21", "S22"]),
    _ent("texas", "Texas", "Place", [], ["S22"]),
    _ent("isabela", "Isabela", "Place", [], ["S31"]),
    _ent("pangasinan", "Pangasinan", "Place", [], ["S31"]),
    _ent("quezon", "Quezon (provinsi)", "Place", [], ["S31"]),
    _ent("albay", "Albay", "Place", [], ["S31"]),
    _ent("camarines_sur", "Camarines Sur", "Place", [], ["S31"]),
    _ent("leyte", "Leyte", "Place", [], ["S31"]),
    _ent("bohol", "Bohol", "Place", [], ["S31"]),
    _ent("bukidnon", "Bukidnon", "Place", [], ["S31"]),
    _ent("zamboanga_del_sur", "Zamboanga del Sur", "Place", [], ["S31"]),
    _ent("zamboanga_del_norte", "Zamboanga del Norte", "Place", [], ["S31"]),
]

# ---------------------------------------------------------------------------
# Text chunks (Indonesian paraphrases). "entities" lists entity ids mentioned.
# ---------------------------------------------------------------------------

def _chunk(cid, title, text, sources, locator, evidence_type, scope, limitations, entities):
    return dict(id=cid, title=title, text=text, source_ids=list(sources), source_locator=locator,
                evidence_type=evidence_type, scope=scope, limitations=limitations, entity_ids=list(entities))


_EPPO_DIST_SCOPE = "Tabel sebaran EPPO untuk R. theobromae, diakses 8 November 2026."
_EPPO_DIST_LIM = "Status keberadaan organisme pada semua inang; bukan laporan VSD kakao dan tidak memuat tahun laporan pertama."

CHUNKS = [
    _chunk("ENR001", "Sebaran R. theobromae di Amerika menurut EPPO",
           "Tabel sebaran EPPO mencatat Rhizoctonia theobromae di Brasil dengan sedikit kejadian, termasuk Amapá (sedikit kejadian) dan Pará (sebaran terbatas), serta di Guyana Prancis dan Suriname tanpa rincian. Status ini berlaku untuk organisme pada semua inang dan tidak otomatis berarti VSD pada kakao.",
           ["S18"], "Tabel Distribution, benua America", "basis_data_sebaran_resmi", _EPPO_DIST_SCOPE, _EPPO_DIST_LIM,
           ["rt", "brazil", "amapa", "para", "french_guiana", "suriname"]),
    _chunk("ENR002", "Sebaran R. theobromae di Asia dan Oseania menurut EPPO",
           "EPPO mencatat organisme ini di Kamboja, Tiongkok (sebaran terbatas; Guangdong dan Hainan), India (sebaran terbatas; Kerala dan Tamil Nadu), Indonesia (tersebar luas; Jawa, Kalimantan, Maluku, Sulawesi, Sumatra), Laos, Malaysia (Sabah dan Malaysia Barat), Myanmar, Filipina, Thailand, Vietnam, dan Papua Nugini. Provinsi Henan di Tiongkok tercatat absen.",
           ["S18"], "Tabel Distribution, benua Asia dan Oceania", "basis_data_sebaran_resmi", _EPPO_DIST_SCOPE, _EPPO_DIST_LIM,
           ["rt", "cambodia", "china", "guangdong", "hainan", "india", "kerala", "tamil_nadu", "indonesia", "java",
            "kalimantan", "maluku", "sulawesi", "sumatra", "laos", "malaysia", "sabah", "west_malaysia", "myanmar",
            "philippines", "thailand", "vietnam", "png"]),
    _chunk("ENR003", "Tanaman inang R. theobromae menurut EPPO",
           "Daftar inang EPPO menempatkan Manihot esculenta dan Theobroma cacao sebagai inang utama, Lonicera japonica sebagai inang, dan Persea americana sebagai inang yang diragukan karena identifikasinya hanya berdasarkan morfologi. EPPO menyatakan kategori inang bersifat indikatif.",
           ["S19"], "Tabel Host plants", "basis_data_inang_resmi",
           "Daftar inang EPPO diakses 8 November 2026.",
           "Kategori inang indikatif; tidak menunjukkan tingkat kerusakan atau penyakit spesifik pada tiap inang.",
           ["rt", "cassava", "cacao", "lonicera", "avocado"]),
    _chunk("ENR004", "Status global, inang, dan wilayah menurut IPPC",
           "Peringatan hama IPPC tanggal 27 November 2025 menggolongkan R. theobromae sebagai hama baru yang menjadi perhatian global. Organisme ini dinyatakan sebagai penyebab VSD pada kakao di Indonesia, Malaysia, dan Vietnam, dan sebagai penyebab yang didukung kuat untuk CWBD pada singkong di Laos dan Filipina. Asia Tenggara dan Melanesia, termasuk Papua Nugini, disebut wilayah asal; Guyana Prancis dan Brasil merupakan introduksi baru yang pertama terdeteksi pada singkong tahun 2023.",
           ["S20"], "Bagian Hosts, Distribution, dan Impact", "peringatan_hama_resmi",
           "Peringatan hama IPPC/POARS, terbit 27 November 2025.",
           "Ringkasan peringatan; status sebab CWBD dinyatakan sebagai dukungan kuat, bukan pembuktian akhir.",
           ["rt", "vsd", "cacao", "cwbd", "cassava", "indonesia", "malaysia", "vietnam", "laos", "philippines",
            "png", "french_guiana", "brazil", "southeast_asia", "melanesia"]),
    _chunk("ENR005", "Jalur penyebaran menurut IPPC",
           "IPPC menyebut perdagangan dan perpindahan bahan tanam terinfeksi, terutama bibit kakao dan stek batang singkong, sebagai jalur internasional utama. Bahan tanam tanpa gejala mungkin menjadi pembawa, walaupun perannya masih diteliti, dan titer jamur yang sangat rendah dapat membuatnya lolos dari inspeksi. Penyebaran alami terjadi melalui basidiospora yang terbawa angin dari bekas duduk daun dan terbatas kurang dari sekitar 100 m.",
           ["S20"], "Bagian Pathways", "peringatan_hama_resmi",
           "Peringatan hama IPPC/POARS, terbit 27 November 2025.",
           "Penilaian jalur risiko oleh lembaga resmi; bukan percobaan penularan.",
           ["rt", "plant_trade", "seedling", "cassava_cuttings", "basidiospore", "wind", "spread_distance"]),
    _chunk("ENR006", "Dampak ekonomi menurut IPPC",
           "IPPC melaporkan kehilangan hasil kakao 30–40% akibat VSD dan kehilangan hasil singkong hingga 50% akibat CWBD karena berkurangnya volume akar dan kandungan pati. Pilihan pengendalian lapangan disebut terbatas.",
           ["S20"], "Bagian Impact", "peringatan_hama_resmi",
           "Peringatan hama IPPC/POARS, terbit 27 November 2025.",
           "Angka rangkuman tanpa rincian lokasi, musim, atau metode pengukuran.",
           ["vsd", "cwbd", "yield_loss", "cacao", "cassava"]),
    _chunk("ENR007", "VSD tanaman hias berkayu di Amerika Serikat",
           "EPPO memasukkan VSD tanaman hias berkayu di Amerika Serikat ke dalam Alert List. Sampel redbud (Cercis canadensis) yang layu dan mati ranting diterima Departemen Pertanian Tennessee pada 2019. Agen penyebab dianggap spesies Ceratobasidium yang dekat dengan C. theobromae, tetapi identitasnya belum jelas dan postulat Koch belum lengkap karena jamur sulit dipelihara di media.",
           ["S21"], "Why, Where, Hosts", "daftar_waspada_resmi",
           "Laporan VSD tanaman hias berkayu di AS sejak 2019 dalam EPPO Alert List.",
           "Agen penyebab belum dipastikan; relasi dengan C. theobromae adalah kedekatan, bukan identitas.",
           ["vsd_ornamental", "redbud", "csp_us", "rt", "tennessee", "usa"]),
    _chunk("ENR008", "Inang dan sebaran VSD tanaman hias di AS",
           "Inang yang disebut meliputi Cercis canadensis serta genus Acer, Cornus, Carpinus, Catalpa, Magnolia, Prunus, Quercus, dan Viburnum; lebih dari 46 genus tanaman hias dan berkayu tercatat sebagai inang. Penyakit dilaporkan di 12 negara bagian: Alabama, Florida, Indiana, Maryland, Missouri, North Carolina, Oklahoma, Oregon, Pennsylvania, South Carolina, Tennessee, dan Virginia. Kerusakan berat terjadi di Virginia, North Carolina, dan Tennessee, dengan 90–100% stok pembibitan kadang tidak layak jual.",
           ["S21"], "Hosts, Where, Damage", "daftar_waspada_resmi",
           "Laporan VSD tanaman hias berkayu di AS hingga 2025 dalam EPPO Alert List.",
           "Daftar genus tidak lengkap terhadap lebih dari 46 genus yang disebut; angka kerusakan berasal dari kasus pembibitan tertentu.",
           ["vsd_ornamental", "redbud", "acer", "cornus", "carpinus", "catalpa", "magnolia", "prunus", "quercus",
            "viburnum", "alabama", "florida", "indiana", "maryland", "missouri", "north_carolina", "oklahoma",
            "oregon", "pennsylvania", "south_carolina", "tennessee", "virginia", "host_range", "unsellable_stock"]),
    _chunk("ENR009", "Gejala, jalur, dan pengendalian VSD tanaman hias",
           "Gejala awal berupa klorosis daun, tepi daun hangus, dan pertumbuhan kerdil atau layu; kemudian cabang mati dan dapat meluas hingga kematian pohon. Cabang bergejala yang dipotong menunjukkan garis atau perubahan warna jaringan pembuluh. Jamur oportunis Botryosphaeria dan Phomopsis mengolonisasi cabang yang lemah dan menimbulkan kanker. Alat pangkas dan sambung serta perdagangan tanaman untuk ditanam diduga menjadi jalur penyebaran. PCR dan PCR real-time telah dikembangkan untuk diagnosis. Belum ada perlakuan kimia atau kultur teknis yang direkomendasikan; tanaman terinfestasi dianjurkan dibongkar dan dibakar.",
           ["S21"], "Symptoms, Pathways, Detection, Control", "daftar_waspada_resmi",
           "Laporan VSD tanaman hias berkayu di AS dalam EPPO Alert List.",
           "Jalur penyebaran masih berupa dugaan; diagnosis molekuler dikembangkan untuk konteks AS.",
           ["vsd_ornamental", "chlorosis", "leaf_scorch", "stunting", "wilting", "branch_dieback", "plant_death",
            "streak", "botryosphaeria", "phomopsis", "canker", "tool_use", "plant_trade", "pcr", "qpcr",
            "removal_burning", "csp_us"]),
    _chunk("ENR010", "Metagenomik Ceratobasidium sp. pada tanaman hias AS",
           "Belay dkk. (2026) menganalisis 106 sampel dari Virginia, Tennessee, North Carolina, Indiana, Texas, Maryland, dan Missouri dengan sekuensing metagenomik Oxford Nanopore. Ceratobasidium sp. (Csp) adalah satu-satunya calon patogen yang konsisten terasosiasi dengan penyakit; tidak ada bakteri, jamur, atau oomiset lain yang konsisten terasosiasi. Semua sampel positif Csp melalui PCR wilayah ITS dan qPCR sebelum sekuensing.",
           ["S22"], "Abstract; Results (sampling, taxonomic profiling)", "asosiasi_metagenomik",
           "106 sampel tanaman hias berkayu dan miselium dari tujuh negara bagian AS, publikasi 2026.",
           "Postulat Koch belum lengkap; asosiasi metagenomik bukan bukti sebab-akibat.",
           ["csp_us", "vsd_ornamental", "metagenomics", "pcr", "qpcr", "virginia", "tennessee", "north_carolina",
            "indiana", "texas", "maryland", "missouri"]),
    _chunk("ENR011", "Inang dan gejala dalam studi metagenomik AS",
           "Sampel berasal dari 34 spesies tanaman hias berkayu dalam 19 famili, terutama Cercis canadensis (28 sampel), Acer × freemanii (18), dan Cornus florida (16). Gejala meliputi tepi daun hangus, klorosis, pertumbuhan kerdil, layu, perubahan warna pembuluh berupa garis cokelat kemerahan ketika batang dibelah, dan mati ranting.",
           ["S22"], "Introduction; Results (sample metadata)", "deskripsi_gejala_dan_inang_sampel",
           "Sampel diagnostik VSD tanaman hias berkayu AS, publikasi 2026.",
           "Jumlah sampel per inang mencerminkan pengiriman sampel diagnostik, bukan prevalensi lapangan.",
           ["vsd_ornamental", "redbud", "acer_freemanii", "cornus_florida", "acer", "cornus", "host_range",
            "leaf_scorch", "chlorosis", "stunting", "wilting", "streak", "branch_dieback"]),
    _chunk("ENR012", "Genom dan filogenomik Ceratobasidium sp. AS",
           "Tujuh belas draf genom Csp berukuran 32,89–38,11 Mb dengan 10.217–11.655 gen teranotasi. Pohon filogenomik menempatkan Csp AS sebagai klad monofiletik yang berbeda dari C. theobromae kakao Asia Tenggara (genom acuan CT2 dan Gudang 4), sedangkan genom C. theobromae singkong LAO1 dari Laos berada pada cabang tersendiri. Penulis menduga Csp AS berasal dari introduksi tunggal yang relatif baru dengan kisaran inang luas; penempatan taksonominya belum terselesaikan.",
           ["S22"], "Results (genome assemblies, phylogenomics); Discussion", "hasil_penelitian_genom",
           "Genom Csp AS dan genom acuan C. theobromae dari kakao dan singkong, publikasi 2026.",
           "Kedekatan filogenetik bukan penetapan spesies; laju galat Nanopore sekitar 1% mengurangi keyakinan pohon SNP.",
           ["csp_us", "csp_us_genomes", "genome_size", "gene_count", "rt", "ct2", "gudang4", "lao1", "cacao",
            "cassava", "laos"]),
    _chunk("ENR013", "Ceratobasidium pada CWBD singkong di Asia Tenggara",
           "Leiva dkk. (2023) melaporkan bahwa CWBD mengancam singkong di Asia Tenggara daratan, dengan kejadian hingga 75% di beberapa lokasi di Laos, Kamboja, Vietnam, dan Thailand. CWBD sebelumnya diduga disebabkan fitoplasma, tetapi metagenomik tidak menemukan sekuens fitoplasma pada tanaman sakit. Jamur Ceratobasidium dengan identitas ITS 98,3–99,7% terhadap C. theobromae hanya ditemukan pada tanaman sakit.",
           ["S23"], "Abstract", "asosiasi_metagenomik",
           "Singkong di Asia Tenggara daratan, publikasi 2023.",
           "Pada 2023 jamur masih diidentifikasi sebagai Ceratobasidium sp.; asosiasi kuat belum sama dengan postulat Koch lengkap.",
           ["cwbd", "cassava", "laos", "cambodia", "vietnam", "thailand", "incidence", "phytoplasma",
            "metagenomics", "rt"]),
    _chunk("ENR014", "Penularan sambungan dan pengelolaan CWBD",
           "Uji PCR menunjukkan jamur sangat terkait dengan gejala CWBD, ditemukan pada sampel sejak wabah pertama di Asia Tenggara, dan dapat ditularkan melalui penyambungan. Pengelolaan yang disarankan mencakup penyesuaian protokol karantina serta produksi dan distribusi bahan tanam bebas Ceratobasidium.",
           ["S23"], "Abstract", "hasil_penelitian",
           "Singkong di Asia Tenggara daratan, publikasi 2023.",
           "Anjuran pengelolaan belum disertai uji efikasi dalam ringkasan yang dibaca.",
           ["pcr", "rt", "grafting", "quarantine_protocol", "clean_planting", "cwbd"]),
    _chunk("ENR015", "Isolasi dan genom C. theobromae dari singkong",
           "Gil-Ordóñez dkk. (2024) mengisolasi dan membiakkan in vitro Ceratobasidium dari singkong bergejala CWBD. Analisis genom hibrida mengidentifikasi isolat sebagai C. theobromae, spesies penyebab VSD kakao di Asia Tenggara; genom berukuran lebih dari 31 Mb dengan kandungan G+C 49%.",
           ["S24"], "Abstract", "hasil_penelitian_genom",
           "Isolat singkong bergejala CWBD di Asia Tenggara, publikasi 2024.",
           "Identitas spesies berbasis genom; patogenisitas lengkap pada singkong tidak dinilai dari ringkasan ini.",
           ["ct_genome_cassava", "rt", "cwbd", "cassava", "genome_size", "gc_content"]),
    _chunk("ENR016", "Lokalisasi jaringan dengan RNAscope",
           "RNAscope menunjukkan sebaran patogen yang tidak merata pada xilem dan epidermis sepanjang batang singkong, yang dapat menjelaskan mengapa bahan tanam sehat kadang diperoleh dari bagian tanaman sakit yang tidak bergejala. Penulis menekankan risiko introduksi C. theobromae melalui perpindahan jarak jauh bahan singkong ke Afrika dan Amerika.",
           ["S24"], "Abstract", "hasil_penelitian",
           "Batang singkong bergejala CWBD, publikasi 2024.",
           "Risiko introduksi dinyatakan sebagai peringatan, bukan pengukuran penularan.",
           ["rnascope", "rt", "xylem", "epidermis", "cassava", "plant_trade"]),
    _chunk("ENR017", "Draf genom C. theobromae dari kakao",
           "Ali dkk. (2019) merakit draf genom 33,90 Mb dari isolat dugaan C. theobromae asal kakao dengan 9.264 gen penyandi protein, 800 di antaranya unik dibanding Rhizoctonia spp. RNA dari empat batang kakao bergejala terpetakan ke 3.550 gen jamur yang aktif, sedangkan hanya 4 gen jamur terdeteksi pada dua batang tanpa gejala.",
           ["S25"], "Abstract", "hasil_penelitian_genom",
           "Isolat C. theobromae asal kakao, publikasi 2019.",
           "Isolat disebut dugaan (putative) C. theobromae; jumlah batang transkriptomik kecil.",
           ["ct_genome_cacao", "rt", "cacao", "genome_size", "gene_count", "transcriptomics"]),
    _chunk("ENR018", "Model patogenesis berbasis genom",
           "Genom tersebut memprediksi model patogenesis yang melibatkan 138 protein efektor tersekresi untuk menekan pertahanan tanaman serta enzim pendegradasi dinding sel tanaman. Model ini merupakan prediksi bioinformatika, bukan hasil uji fungsi.",
           ["S25"], "Abstract", "prediksi_genomik",
           "Draf genom C. theobromae asal kakao, publikasi 2019.",
           "Prediksi in silico; fungsi efektor belum divalidasi secara eksperimental.",
           ["ct_genome_cacao", "effectors", "cwde", "effector_count"]),
    _chunk("ENR019", "VSD sebagai penyakit perjumpaan baru",
           "Guest dan Keane (2007) menyebut VSD sebagai penyakit perjumpaan baru (new encounter disease) pada kakao yang disebabkan basidiomiset obligat Oncobasidium theobromae, yang diidentifikasi di Papua Nugini pada 1960-an. VSD menyebabkan kehilangan bibit dan mematikan cabang kakao dewasa di seluruh Asia Tenggara dan sebagian Melanesia.",
           ["S26"], "Abstract", "ulasan_ilmiah",
           "Ulasan VSD kakao di Papua Nugini dan Asia Tenggara, publikasi 2007.",
           "Ulasan; tidak memuat sensus sebaran per negara.",
           ["vsd", "rt", "cacao", "png", "southeast_asia", "melanesia", "branch_dieback", "seedling"]),
    _chunk("ENR020", "Jarak sebaran, penularan, dan karantina",
           "Sangat sedikit infeksi baru terjadi lebih dari 80 m dari pohon sakit. Penularan melalui biji atau stek terinfeksi belum didemonstrasikan. Tindakan karantina ketat terhadap perpindahan tanaman utuh dinilai penting untuk mengurangi penyebaran.",
           ["S26"], "Abstract", "ulasan_ilmiah",
           "Ulasan VSD kakao di Papua Nugini dan Asia Tenggara, publikasi 2007.",
           "Belum didemonstrasikan tidak sama dengan tidak mungkin; anjuran karantina bukan uji efikasi.",
           ["vsd", "spread_distance", "seed", "vegetative", "quarantine_protocol"]),
    _chunk("ENR021", "Trichoderma asperellum pada sambung samping kakao",
           "Rosmana dkk. (2016) merendam entres dalam suspensi T. asperellum ART-4 sebelum sambung samping pada klon MCC1 dan M04 di kebun dengan serangan VSD sangat tinggi. Setelah 21 minggu kejadian VSD pada kontrol 71,2% (MCC1) dan 70,1% (M04), sedangkan perlakuan menurunkan kejadian menjadi sekitar 15,9–22,0%. Sambungan yang diberi perlakuan juga menghasilkan lebih banyak tunas.",
           ["S27"], "Results (Tabel kejadian VSD 21 minggu)", "percobaan_lapangan_kuantitatif",
           "Sambung samping klon MCC1 dan M04 pada satu kebun berserangan VSD sangat tinggi, publikasi 2016.",
           "Satu kebun dengan 18 sambungan per perlakuan per klon; lokasi kebun tidak disebut pada teks yang dibaca; MCC1 diasumsikan identik dengan MCC-01 dalam korpus.",
           ["scion_soak_asperellum", "asperellum", "mcc01", "m04", "vsd", "incidence"]),
    _chunk("ENR022", "Batas temuan perlakuan T. asperellum",
           "T. asperellum tidak ditemukan kembali pada daun, tangkai daun, atau cabang pada minggu ke-16 sampai 24, sehingga penulis menduga efeknya tidak langsung melalui induksi pertahanan tanaman. Angka kejadian pada abstrak dan bagian hasil sedikit berbeda.",
           ["S27"], "Results; Discussion", "keterbatasan_percobaan",
           "Sambung samping klon MCC1 dan M04, publikasi 2016.",
           "Mekanisme masih dugaan penulis.",
           ["asperellum", "scion_soak_asperellum"]),
    _chunk("ENR023", "Elisitor bakteri dan Trichoderma untuk VSD",
           "Vanhove dkk. (2016) menguji induksi ketahanan sistemik dan antagonisme langsung sebagai alternatif pengendalian kimia VSD yang dinilai tidak efektif. Bibit yang diberi Bacillus sp. dan Enterobacter spp. memiliki lebih sedikit daun bergejala enam bulan setelah inokulasi, dan setelah dipindah ke lapangan semua elisitor bakteri menurunkan jumlah daun bergejala per tanaman dan per cabang. T. harzianum menurunkan skor penyakit daun pada tiga bulan pada tiga klon, sedangkan T. asperellum tidak menunjukkan potensi sebagai elisitor ketahanan sistemik.",
           ["S28"], "Abstract", "percobaan_pengendalian_hayati",
           "Bibit dan tanaman muda kakao dalam percobaan pengendalian hayati, publikasi 2016.",
           "Hasil T. asperellum berbeda dengan aplikasi sambung samping (Rosmana dkk. 2016); konteks aplikasi tidak setara.",
           ["bacterial_elicitor", "bacillus", "enterobacter", "harzianum_treatment", "t_harzianum",
            "asperellum_isr", "asperellum", "vsd"]),
    _chunk("ENR024", "R. theobromae pada kakao di Guyana Prancis",
           "Pracetak 2026 melaporkan uji patogenisitas silang di beberapa kebun singkong Guyana Prancis, dengan bibit kakao ditanam di samping singkong bergejala CWBD. Sebagian tanaman kakao menunjukkan nekrosis pembuluh dan PCR spesifik mengonfirmasi R. theobromae pada jaringan kakao; sekuens dari kakao dan singkong identik 100%. Kakao bergejala di kebun campuran juga positif PCR, yang mengarah pada kemungkinan infeksi alami. Penulis menegaskan data belum membuktikan hubungan sebab-akibat.",
           ["S29"], "Abstract (ScienceCast)", "pracetak_uji_lapangan",
           "Kebun singkong dan kakao di Guyana Prancis, pracetak 2026.",
           "Pracetak belum ditelaah sejawat; sebab-akibat belum terbukti dan jumlah tanaman tidak dilaporkan pada ringkasan.",
           ["fg_cacao", "rt", "vascular_necrosis", "french_guiana", "cacao", "cassava", "cwbd"]),
    _chunk("ENR025", "Wabah sapu setan singkong di Oiapoque, Brasil",
           "Pracetak 2025 mendokumentasikan penyakit baru pada singkong di wilayah adat Oiapoque, Amapá, yang berbatasan dengan Guyana Prancis. Gejalanya meliputi pertumbuhan menyerupai sapu, nekrosis pembuluh, dan layu yang berujung pada kematian tanaman. Sekuensing 50 sampel dari tujuh desa menunjukkan bagian besar sekuens non-singkong berasal dari R. theobromae, dan penulis menyajikan bukti asal Asia Tenggara.",
           ["S30"], "Abstract (ringkasan terindeks)", "pracetak_asosiasi_metagenomik",
           "Singkong di Oiapoque, Amapá, Brasil, pracetak 2025.",
           "Pracetak belum ditelaah sejawat; asosiasi metagenomik.",
           ["cwbd", "oiapoque", "amapa", "brazil", "witches_broom", "vascular_necrosis", "wilting", "plant_death",
            "metagenomics", "rt", "cassava"]),
    _chunk("ENR026", "CWBD dan R. theobromae di Filipina",
           "Landicho dkk. (2025) melaporkan deteksi, isolasi, dan identifikasi R. theobromae yang terasosiasi dengan CWBD di Filipina, pada singkong di Provinsi Isabela, Pangasinan, Quezon, Albay, Camarines Sur, Leyte, Bohol, Bukidnon, Zamboanga del Sur, dan Zamboanga del Norte.",
           ["S31"], "Judul dan daftar provinsi pada rujukan EPPO", "metadata_rujukan_basis_data",
           "Singkong di Filipina, publikasi 2025.",
           "Abstrak belum dibaca; provinsi menunjukkan lokasi deteksi, bukan prevalensi.",
           ["cwbd", "rt", "cassava", "philippines", "isabela", "pangasinan", "quezon", "albay", "camarines_sur",
            "leyte", "bohol", "bukidnon", "zamboanga_del_sur", "zamboanga_del_norte"]),
    _chunk("ENR027", "Laporan pertama CWBD di Amerika",
           "Pardo dkk. (2024) melaporkan CWBD dan C. theobromae untuk pertama kalinya di Amerika. Gejala serupa diamati pada 2023 di komune penanam singkong di Guyana Prancis dan di negara bagian Amapá, Brasil, yang bertetangga.",
           ["S32"], "Ringkasan EPPO Reporting Service", "laporan_penyakit_baru",
           "Singkong di Guyana Prancis dan Amapá, pengamatan 2023, publikasi 2024.",
           "Ringkasan sekunder; rincian metode belum dibaca.",
           ["cwbd", "rt", "french_guiana", "amapa", "cassava"]),
    _chunk("ENR028", "Ketahanan klon dan perubahan gejala VSD di Sulawesi",
           "Parawansa dkk. (2022) melaporkan bahwa lesi nekrotik pada daun terinfeksi telah menggantikan pola klorosis dengan pulau hijau sebagai gejala dominan VSD di Sulawesi. PBC123, M05, dan GeniJ menunjukkan ketahanan tinggi yang konsisten pada uji di tiga kabupaten; lima bulan setelah gejala awal, proporsi daun bergejala pada PBC123 32,6% dibanding 46,9% pada M04 yang lebih rentan. Basidiokarp dari cabang bergejala nekrotik dan klorotik memiliki ukuran spora dan basidium yang sesuai dengan C. theobromae.",
           ["S33"], "Abstract", "uji_lapangan_klon",
           "Klon kakao di tiga kabupaten di Sulawesi, tiga musim, publikasi 2022.",
           "Ketahanan relatif, bukan imunitas; nama kabupaten tidak tercantum pada ringkasan.",
           ["vsd", "necrosis", "chlorosis", "pbc123", "m05", "genij", "m04", "symptomatic_leaf_share", "sulawesi",
            "rt"]),
    _chunk("ENR029", "Darurat fitosanitari CWBD di Brasil",
           "Revista Pesquisa FAPESP melaporkan bahwa C. theobromae pertama kali terdeteksi pada Maret 2023 di komunitas adat di Oiapoque, Amapá. Kementerian Pertanian Brasil menetapkan darurat fitosanitari di Amapá dan Pará pada Januari 2025; hingga Oktober 2025 kebun singkong terinfeksi tercatat di 48 lokasi di Amapá dan di Kotamadya Almeirim, Pará. Jamur menginvasi xilem sehingga cabang layu dan mati, dan dapat membentuk lapisan miselium putih tipis pada tunas dan pangkal daun. Langkah yang dianjurkan mencakup pembongkaran dan pembakaran tanaman terinfeksi serta pembersihan alat.",
           ["S34"], "Teks artikel", "laporan_media_sains",
           "Singkong di Amapá dan Pará, Brasil, hingga Oktober 2025.",
           "Artikel media; angka lokasi berasal dari otoritas yang dikutip, bukan publikasi penelitian.",
           ["cwbd", "rt", "oiapoque", "amapa", "para", "almeirim", "xylem", "wilting", "white_mycelium",
            "witches_broom", "removal_burning", "tool_sanitation", "cassava"]),
    _chunk("ENR030", "Hierarki wilayah untuk pemodelan graf",
           "Untuk menghubungkan laporan pada tingkat wilayah yang berbeda, graf menyimpan relasi PART_OF antarwilayah. Subwilayah dalam tabel EPPO dikelompokkan di bawah negaranya; kabupaten dan kota Sumatera Barat, Desa Rempek di Kecamatan Gangga (Lombok Utara), Sulawesi Selatan, negara bagian AS, dan provinsi Filipina dihubungkan ke wilayah induk sesuai sumber yang menyebutnya. Pengelompokan negara ke kawasan mengikuti pembagian wilayah pada sumber.",
           ["S18", "S05", "S12", "S17", "S20", "S21", "S22", "S23", "S30", "S31", "S34"],
           "Tabel sebaran dan penyebutan wilayah pada masing-masing sumber", "hierarki_geografis_kurasi",
           "Hierarki administratif dan kawasan yang dipakai untuk penelusuran graf.",
           "Keputusan kurasi untuk pemodelan; batas administratif dapat berubah dan bukan klaim epidemiologis.",
           []),
]

# ---------------------------------------------------------------------------
# Claims. Fields not given are inherited from the chunk (sources, locator,
# evidence_type, scope, limitations).
# ---------------------------------------------------------------------------

CLAIMS = []


def C(subject, predicate, obj, statement, chunk, **extra):
    CLAIMS.append(dict(subject=subject, predicate=predicate, object=obj, statement=statement,
                       chunk_ids=[chunk] if isinstance(chunk, str) else list(chunk), **extra))


_STATUS = {"few": "Present, few occurrences", "restricted": "Present, restricted distribution",
           "widespread": "Present, widespread", "nd": "Present, no details"}
_PLACE_NAME = {e["id"]: e["name"] for e in ENTITIES if e["entity_type"] == "Place"}
_PLACE_NAME.update(java="Jawa", kalimantan="Kalimantan", maluku="Maluku", sulawesi="Sulawesi",
                   sumatra="Sumatra", indonesia="Indonesia", png="Papua Nugini")


def _present(place, status, chunk):
    C("rt", "PRESENT_IN", place,
      f"EPPO mencatat R. theobromae di {_PLACE_NAME[place]} ({_STATUS[status]}).", chunk,
      distribution_status=_STATUS[status])


# ENR001-002: EPPO distribution (pathogen presence, all hosts)
for p, s in [("brazil", "few"), ("amapa", "few"), ("para", "restricted"), ("french_guiana", "nd"),
             ("suriname", "nd")]:
    _present(p, s, "ENR001")
for p, s in [("cambodia", "nd"), ("china", "restricted"), ("guangdong", "nd"), ("hainan", "nd"),
             ("india", "restricted"), ("kerala", "nd"), ("tamil_nadu", "nd"), ("indonesia", "widespread"),
             ("java", "nd"), ("kalimantan", "nd"), ("maluku", "nd"), ("sulawesi", "nd"), ("sumatra", "nd"),
             ("laos", "nd"), ("malaysia", "nd"), ("sabah", "nd"), ("west_malaysia", "nd"), ("myanmar", "nd"),
             ("philippines", "nd"), ("thailand", "nd"), ("vietnam", "nd"), ("png", "nd")]:
    _present(p, s, "ENR002")

# ENR003: EPPO hosts
C("rt", "HAS_HOST", "cacao", "EPPO menempatkan Theobroma cacao sebagai inang utama R. theobromae.", "ENR003", host_status="major host")
C("rt", "HAS_HOST", "cassava", "EPPO menempatkan Manihot esculenta sebagai inang utama R. theobromae.", "ENR003", host_status="major host")
C("rt", "HAS_HOST", "lonicera", "EPPO mencatat Lonicera japonica sebagai inang R. theobromae.", "ENR003", host_status="host")
C("rt", "DOUBTFUL_HOST", "avocado", "EPPO mencatat Persea americana sebagai inang yang diragukan karena identifikasi hanya morfologis.", "ENR003", host_status="doubtful host")

# ENR004-006: IPPC
C("vsd", "CAUSED_BY", "rt", "IPPC menyatakan R. theobromae sebagai penyebab VSD kakao yang telah dikonfirmasi.", "ENR004")
for p in ["indonesia", "malaysia", "vietnam"]:
    C("vsd", "REPORTED_IN", p, f"IPPC mencatat VSD kakao dengan agen penyebab terkonfirmasi di {_PLACE_NAME[p]}.", "ENR004")
C("vsd", "REPORTED_IN", "png", "IPPC menyebut Papua Nugini sebagai bagian wilayah asal tempat patogen lama menetap pada kakao.", "ENR004")
C("cwbd", "ASSOCIATED_WITH_ORGANISM", "rt", "IPPC menilai R. theobromae didukung kuat sebagai penyebab CWBD di Laos dan Filipina.", "ENR004", association_strength="strongly_supported")
C("rt", "HAS_HOST", "cassava", "IPPC menyebut singkong sebagai inang yang terasosiasi kuat dengan R. theobromae.", "ENR004", host_status="strongly associated host")
for p in ["laos", "philippines"]:
    C("cwbd", "REPORTED_IN", p, f"IPPC mencatat CWBD pada singkong di {_PLACE_NAME[p]}.", "ENR004")
for p in ["french_guiana", "brazil"]:
    C("cwbd", "REPORTED_IN", p, f"IPPC mencatat CWBD pada singkong di {_PLACE_NAME[p]} sejak deteksi pertama 2023.", "ENR004", as_of_year=2023)
C("plant_trade", "PATHWAY_FOR", "rt", "IPPC menyebut perdagangan bahan tanam terinfeksi sebagai jalur internasional utama R. theobromae.", "ENR005")
C("seedling", "CAN_CARRY", "rt", "IPPC menyebut bibit kakao terinfeksi sebagai bahan tanam yang dapat membawa R. theobromae.", "ENR005")
C("cassava_cuttings", "CAN_CARRY", "rt", "IPPC menyebut stek batang singkong sebagai bahan tanam yang dapat membawa R. theobromae.", "ENR005",
  limitations="Bahan tanpa gejala disebut pembawa potensial; perannya masih diteliti.")
C("basidiospore", "DISPERSED_BY", "wind", "IPPC menyebut basidiospora R. theobromae tersebar oleh angin.", "ENR005")
C("basidiospore", "HAS_MEASUREMENT", "spread_distance", "Penyebaran alami basidiospora terbatas kurang dari sekitar 100 m.", "ENR005",
  value=100, comparator="<", unit="m", metric="natural spread distance")
C("vsd", "HAS_MEASUREMENT", "yield_loss", "IPPC melaporkan kehilangan hasil kakao 30–40% akibat VSD.", "ENR006",
  value_min=30, value_max=40, unit="percent", metric="yield loss")
C("cwbd", "HAS_MEASUREMENT", "yield_loss", "IPPC melaporkan kehilangan hasil singkong hingga 50% akibat CWBD.", "ENR006",
  value=50, comparator="<=", unit="percent", metric="yield loss")

# ENR007-009: EPPO Alert List, VSD of woody ornamentals (USA)
C("vsd_ornamental", "ASSOCIATED_WITH_ORGANISM", "csp_us", "EPPO menganggap Ceratobasidium sp. dekat C. theobromae sebagai agen VSD tanaman hias di AS, dengan identitas belum jelas.", "ENR007", association_strength="considered_causal_agent_unconfirmed")
C("csp_us", "PHYLOGENETICALLY_CLOSE_TO", "rt", "EPPO menyebut agen VSD AS sebagai spesies Ceratobasidium yang dekat dengan C. theobromae.", "ENR007")
C("vsd_ornamental", "AFFECTS", "redbud", "Cercis canadensis adalah inang awal VSD tanaman hias di AS.", "ENR007")
C("vsd_ornamental", "REPORTED_IN", "tennessee", "Sampel redbud bergejala VSD diterima di Tennessee pada 2019.", "ENR007", as_of_year=2019)
C("vsd_ornamental", "REPORTED_IN", "usa", "VSD tanaman hias berkayu dilaporkan di Amerika Serikat.", "ENR007")
for g in ["acer", "cornus", "carpinus", "catalpa", "magnolia", "prunus", "quercus", "viburnum"]:
    nm = [e["name"] for e in ENTITIES if e["id"] == g][0]
    C("vsd_ornamental", "AFFECTS", g, f"EPPO mencantumkan {nm} sebagai inang VSD tanaman hias di AS.", "ENR008")
for st in ["alabama", "florida", "indiana", "maryland", "missouri", "north_carolina", "oklahoma", "oregon",
           "pennsylvania", "south_carolina", "virginia"]:
    C("vsd_ornamental", "REPORTED_IN", st, f"EPPO mencatat VSD tanaman hias berkayu di {_PLACE_NAME[st]}.", "ENR008")
C("vsd_ornamental", "HAS_MEASUREMENT", "host_range", "Lebih dari 46 genus tanaman hias dan berkayu tercatat sebagai inang VSD di AS.", "ENR008",
  value=46, comparator=">", unit="genera", metric="recorded host genera")
C("vsd_ornamental", "HAS_MEASUREMENT", "unsellable_stock", "Pada beberapa kasus 90–100% stok pembibitan tidak layak jual akibat VSD.", "ENR008",
  value_min=90, value_max=100, unit="percent", metric="unsellable nursery stock")
for sym, txt in [("chlorosis", "klorosis daun"), ("leaf_scorch", "tepi daun hangus"), ("stunting", "pertumbuhan kerdil"),
                 ("wilting", "layu"), ("branch_dieback", "kematian cabang"), ("plant_death", "kematian pohon"),
                 ("streak", "garis atau perubahan warna jaringan pembuluh")]:
    C("vsd_ornamental", "HAS_SYMPTOM", sym, f"VSD tanaman hias di AS menunjukkan {txt}.", "ENR009")
for fung, nm in [("botryosphaeria", "Botryosphaeria"), ("phomopsis", "Phomopsis")]:
    C(fung, "SECONDARY_COLONIZER_IN", "vsd_ornamental", f"{nm} mengolonisasi cabang yang dilemahkan VSD secara oportunis.", "ENR009")
    C(fung, "CAUSES_SYMPTOM", "canker", f"{nm} oportunis menimbulkan kanker pada cabang lemah.", "ENR009")
C("tool_use", "SUSPECTED_PATHWAY_FOR", "csp_us", "Alat pangkas dan sambung diduga dapat memindahkan patogen VSD AS.", "ENR009")
C("plant_trade", "SUSPECTED_PATHWAY_FOR", "csp_us", "Perdagangan tanaman untuk ditanam diduga menjadi jalur jarak jauh VSD AS.", "ENR009")
C("pcr", "DETECTS", "csp_us", "PCR dikembangkan untuk diagnosis VSD tanaman hias di AS.", "ENR009")
C("qpcr", "DETECTS", "csp_us", "PCR real-time dikembangkan untuk diagnosis VSD tanaman hias di AS.", "ENR009")
C("removal_burning", "RECOMMENDED_FOR", "vsd_ornamental", "Tanaman terinfestasi VSD dianjurkan dibongkar dan dibakar.", "ENR009")

# ENR010-012: Belay et al. 2026
C("metagenomics", "DETECTS", "csp_us", "Sekuensing metagenomik Nanopore mendeteksi Ceratobasidium sp. pada sampel VSD AS.", "ENR010")
C("vsd_ornamental", "ASSOCIATED_WITH_ORGANISM", "csp_us", "Csp adalah satu-satunya calon patogen yang konsisten terasosiasi dengan VSD tanaman hias AS.", "ENR010", association_strength="consistent_metagenomic_association")
C("pcr", "DETECTS", "csp_us", "PCR wilayah ITS mendeteksi Csp pada seluruh 106 sampel.", "ENR010")
C("qpcr", "DETECTS", "csp_us", "qPCR mendeteksi Csp pada sampel VSD AS.", "ENR010")
for st in ["virginia", "tennessee", "north_carolina", "indiana", "texas", "maryland", "missouri"]:
    C("vsd_ornamental", "REPORTED_IN", st, f"Sampel VSD tanaman hias dalam studi metagenomik berasal dari {_PLACE_NAME[st]}.", "ENR010")
for h, n in [("redbud", 28), ("acer_freemanii", 18), ("cornus_florida", 16)]:
    nm = [e["name"] for e in ENTITIES if e["id"] == h][0]
    C("vsd_ornamental", "AFFECTS", h, f"{nm} termasuk inang tersering dalam sampel VSD AS ({n} sampel).", "ENR011", value=n, unit="samples", metric="diagnostic samples")
C("acer_freemanii", "MEMBER_OF_GENUS", "acer", "Acer × freemanii termasuk genus Acer.", "ENR011")
C("cornus_florida", "MEMBER_OF_GENUS", "cornus", "Cornus florida termasuk genus Cornus.", "ENR011")
C("vsd_ornamental", "HAS_MEASUREMENT", "host_range", "Sampel VSD AS berasal dari 34 spesies tanaman hias berkayu dalam 19 famili.", "ENR011",
  value=34, unit="species", metric="sampled host species (19 families)")
for sym, txt in [("leaf_scorch", "tepi daun hangus"), ("chlorosis", "klorosis"), ("stunting", "pertumbuhan kerdil"),
                 ("wilting", "layu"), ("streak", "garis cokelat kemerahan pada pembuluh"), ("branch_dieback", "mati ranting")]:
    C("vsd_ornamental", "HAS_SYMPTOM", sym, f"Studi metagenomik AS mencatat gejala {txt}.", "ENR011")
C("csp_us_genomes", "GENOME_OF", "csp_us", "Tujuh belas draf genom berkualitas tinggi dirakit untuk Ceratobasidium sp. AS.", "ENR012")
C("csp_us_genomes", "HAS_MEASUREMENT", "genome_size", "Ukuran rakitan genom Csp AS 32,89–38,11 Mb.", "ENR012",
  value_min=32.89, value_max=38.11, unit="Mb", metric="assembly size")
C("csp_us_genomes", "HAS_MEASUREMENT", "gene_count", "Genom Csp AS memuat 10.217–11.655 gen teranotasi.", "ENR012",
  value_min=10217, value_max=11655, unit="genes", metric="annotated genes")
C("csp_us", "PHYLOGENETICALLY_CLOSE_TO", "rt", "Csp AS membentuk klad monofiletik yang dekat tetapi berbeda dari C. theobromae.", "ENR012")
for iso, host in [("ct2", "cacao"), ("gudang4", "cacao"), ("lao1", "cassava")]:
    nm = [e["name"] for e in ENTITIES if e["id"] == iso][0]
    C(iso, "ISOLATE_OF", "rt", f"{nm} dipakai sebagai genom acuan C. theobromae.", "ENR012")
    C(iso, "ISOLATED_FROM", host, f"Genom acuan {nm} berasal dari {'kakao' if host == 'cacao' else 'singkong'}.", "ENR012")
C("lao1", "ORIGINATES_FROM", "laos", "Genom acuan LAO1 berasal dari Laos.", "ENR012")

# ENR013-014: Leiva et al. 2023
C("cwbd", "AFFECTS", "cassava", "CWBD merupakan penyakit pada singkong.", "ENR013")
for p in ["laos", "cambodia", "vietnam", "thailand"]:
    C("cwbd", "REPORTED_IN", p, f"CWBD dilaporkan di {_PLACE_NAME[p]}.", "ENR013")
C("cwbd", "HAS_MEASUREMENT", "incidence", "Kejadian CWBD dilaporkan mencapai 75% di beberapa lokasi.", "ENR013",
  value=75, comparator="<=", unit="percent", metric="disease incidence")
C("cwbd", "CAUSE_NOT_SUPPORTED", "phytoplasma", "Fitoplasma sebelumnya diduga penyebab CWBD, tetapi sekuensnya tidak ditemukan pada tanaman sakit.", "ENR013", evidence_type="hasil_negatif_metagenomik")
C("metagenomics", "DETECTS", "rt", "Metagenomik menemukan Ceratobasidium yang identik 98,3–99,7% (ITS) dengan C. theobromae pada singkong sakit.", "ENR013")
C("cwbd", "ASSOCIATED_WITH_ORGANISM", "rt", "Ceratobasidium yang dekat C. theobromae hanya ditemukan pada singkong bergejala CWBD.", "ENR013", association_strength="strong_association")
C("pcr", "DETECTS", "rt", "Uji PCR dikembangkan untuk mendeteksi Ceratobasidium pada singkong.", "ENR014")
C("grafting", "CAN_TRANSMIT", "rt", "Ceratobasidium penyebab CWBD dapat ditularkan melalui penyambungan.", "ENR014")
C("quarantine_protocol", "RECOMMENDED_FOR", "cwbd", "Penyesuaian protokol karantina dianjurkan untuk CWBD.", "ENR014", evidence_type="anjuran_pengelolaan")
C("clean_planting", "RECOMMENDED_FOR", "cwbd", "Produksi dan distribusi bahan tanam bebas Ceratobasidium dianjurkan untuk CWBD.", "ENR014", evidence_type="anjuran_pengelolaan")

# ENR015-016: Gil-Ordonez et al. 2024
C("ct_genome_cassava", "GENOME_OF", "rt", "Genom hibrida isolat singkong mengidentifikasinya sebagai C. theobromae.", "ENR015")
C("ct_genome_cassava", "HAS_MEASUREMENT", "genome_size", "Genom C. theobromae asal singkong berukuran lebih dari 31 Mb.", "ENR015",
  value=31, comparator=">", unit="Mb", metric="genome size")
C("ct_genome_cassava", "HAS_MEASUREMENT", "gc_content", "Kandungan G+C genom C. theobromae asal singkong 49%.", "ENR015",
  value=49, unit="percent", metric="G+C content")
C("cwbd", "ASSOCIATED_WITH_ORGANISM", "rt", "Isolat dari singkong bergejala CWBD diidentifikasi sebagai C. theobromae.", "ENR015", association_strength="isolate_identified")
C("rnascope", "DETECTS", "rt", "RNAscope melokalisasi C. theobromae pada jaringan batang singkong.", "ENR016")
C("rt", "COLONIZES", "xylem", "C. theobromae ditemukan tidak merata pada xilem batang singkong.", "ENR016")
C("rt", "COLONIZES", "epidermis", "C. theobromae ditemukan tidak merata pada epidermis batang singkong.", "ENR016")
C("plant_trade", "PATHWAY_FOR", "rt", "Perpindahan jarak jauh bahan singkong berisiko memperkenalkan C. theobromae ke Afrika dan Amerika.", "ENR016",
  limitations="Dinyatakan sebagai risiko; bukan pengukuran penularan.")

# ENR017-018: Ali et al. 2019
C("ct_genome_cacao", "GENOME_OF", "rt", "Draf genom dirakit dari isolat dugaan C. theobromae asal kakao.", "ENR017")
C("ct_genome_cacao", "HAS_MEASUREMENT", "genome_size", "Draf genom C. theobromae asal kakao berukuran 33,90 Mb.", "ENR017",
  value=33.90, unit="Mb", metric="assembly size")
C("ct_genome_cacao", "HAS_MEASUREMENT", "gene_count", "Draf genom memuat 9.264 gen penyandi protein.", "ENR017",
  value=9264, unit="genes", metric="protein-coding genes")
C("transcriptomics", "DETECTS", "rt", "RNA batang bergejala memetakan 3.550 gen jamur aktif, dibanding 4 gen pada batang tanpa gejala.", "ENR017",
  value=3550, unit="genes", metric="transcriptionally active fungal genes in symptomatic stems")
C("ct_genome_cacao", "PREDICTED_TO_ENCODE", "effectors", "Genom diprediksi menyandikan protein efektor tersekresi.", "ENR018")
C("ct_genome_cacao", "PREDICTED_TO_ENCODE", "cwde", "Genom diprediksi menyandikan enzim pendegradasi dinding sel tanaman.", "ENR018")
C("ct_genome_cacao", "HAS_MEASUREMENT", "effector_count", "Genom memprediksi 138 protein efektor.", "ENR018",
  value=138, unit="proteins", metric="predicted effectors")

# ENR019-020: Guest & Keane 2007
C("vsd", "CAUSED_BY", "rt", "Oncobasidium theobromae diidentifikasi sebagai penyebab VSD kakao.", "ENR019")
C("vsd", "REPORTED_IN", "png", "VSD diidentifikasi di Papua Nugini pada 1960-an.", "ENR019", as_of_year=1960)
C("vsd", "AFFECTS", "cacao", "VSD merupakan penyakit perjumpaan baru pada kakao.", "ENR019")
C("vsd", "HAS_SYMPTOM", "branch_dieback", "VSD mematikan cabang pada kakao dewasa.", "ENR019")
for reg in ["southeast_asia", "melanesia"]:
    C("vsd", "REPORTED_IN", reg, f"VSD menimbulkan kerugian di {_PLACE_NAME[reg]}.", "ENR019")
C("vsd", "HAS_MEASUREMENT", "spread_distance", "Sangat sedikit infeksi baru VSD terjadi lebih dari 80 m dari pohon sakit.", "ENR020",
  value=80, comparator=">", unit="m", metric="distance beyond which few new infections occur")
C("seed", "TRANSMISSION_NOT_DEMONSTRATED_FOR", "vsd", "Penularan VSD melalui biji belum didemonstrasikan.", "ENR020")
C("vegetative", "TRANSMISSION_NOT_DEMONSTRATED_FOR", "vsd", "Penularan VSD melalui stek terinfeksi belum didemonstrasikan.", "ENR020",
  limitations="Berbeda penekanan dengan pedoman CacaoNet 2024 yang memperingatkan bahan vegetatif dapat membawa patogen.")
C("quarantine_protocol", "RECOMMENDED_FOR", "vsd", "Karantina ketat terhadap perpindahan tanaman utuh dinilai penting untuk VSD.", "ENR020", evidence_type="anjuran_ulasan_ilmiah")

# ENR021-022: Rosmana et al. 2016
C("scion_soak_asperellum", "REDUCED_INCIDENCE_OF", "vsd", "Perendaman entres dengan T. asperellum menurunkan kejadian VSD dari sekitar 70% menjadi 15,9–22,0% pada 21 minggu.", ["ENR021", "ENR022"],
  value_min=15.9, value_max=22.0, control_value_min=70.1, control_value_max=71.2, unit="percent", metric="VSD incidence at 21 weeks (treated vs control)")
C("scion_soak_asperellum", "USES_AGENT", "asperellum", "Perlakuan sambung samping memakai T. asperellum ART-4.", "ENR021")
C("scion_soak_asperellum", "TESTED_ON", "mcc01", "Perlakuan diuji pada klon MCC1.", "ENR021")
C("scion_soak_asperellum", "TESTED_ON", "m04", "Perlakuan diuji pada klon M04.", "ENR021")

# ENR023: Vanhove et al. 2016
C("bacterial_elicitor", "REDUCED_SEVERITY_OF", "vsd", "Elisitor bakteri menurunkan jumlah daun bergejala VSD per tanaman dan per cabang di lapangan.", "ENR023",
  metric="VSD-affected leaves per plant and per branch")
C("bacterial_elicitor", "USES_AGENT", "bacillus", "Elisitor bakteri mencakup Bacillus sp.", "ENR023")
C("bacterial_elicitor", "USES_AGENT", "enterobacter", "Elisitor bakteri mencakup Enterobacter spp.", "ENR023")
C("harzianum_treatment", "REDUCED_SEVERITY_OF", "vsd", "T. harzianum menurunkan skor penyakit daun pada tiga bulan pada tiga klon.", "ENR023",
  metric="leaf disease score at 3 months")
C("harzianum_treatment", "USES_AGENT", "t_harzianum", "Perlakuan memakai Trichoderma harzianum.", "ENR023")
C("asperellum_isr", "NO_CONTROL_OBSERVED_FOR", "vsd", "T. asperellum tidak menunjukkan potensi sebagai elisitor ketahanan sistemik terhadap VSD.", "ENR023", evidence_type="hasil_negatif_percobaan_hayati")
C("asperellum_isr", "USES_AGENT", "asperellum", "Perlakuan induksi ketahanan memakai T. asperellum.", "ENR023")

# ENR024: French Guiana cacao (preprint)
C("fg_cacao", "TESTED_POSITIVE_FOR", "rt", "PCR spesifik mengonfirmasi R. theobromae pada jaringan kakao di samping singkong bergejala CWBD.", "ENR024")
C("fg_cacao", "SHOWED_SYMPTOM", "vascular_necrosis", "Sebagian kakao uji menunjukkan nekrosis pembuluh.", "ENR024")
C("fg_cacao", "LOCATED_IN", "french_guiana", "Uji kakao dilakukan di kebun singkong Guyana Prancis.", "ENR024")

# ENR025: Oliveira et al. 2025 (preprint)
for p in ["oiapoque", "amapa", "brazil"]:
    C("cwbd", "REPORTED_IN", p, f"Wabah sapu setan singkong didokumentasikan di {_PLACE_NAME[p]}.", "ENR025")
for sym, txt in [("witches_broom", "pertumbuhan menyerupai sapu"), ("vascular_necrosis", "nekrosis pembuluh"),
                 ("wilting", "layu"), ("plant_death", "kematian tanaman")]:
    C("cwbd", "HAS_SYMPTOM", sym, f"CWBD di Oiapoque menunjukkan {txt}.", "ENR025")
C("metagenomics", "DETECTS", "rt", "Sekuensing 50 sampel singkong menunjukkan bagian besar sekuens non-singkong berasal dari R. theobromae.", "ENR025")
C("cwbd", "ASSOCIATED_WITH_ORGANISM", "rt", "R. theobromae terasosiasi dengan wabah sapu setan singkong di Brasil.", "ENR025", association_strength="metagenomic_association_preprint")

# ENR026: Landicho et al. 2025
C("cwbd", "ASSOCIATED_WITH_ORGANISM", "rt", "R. theobromae dideteksi, diisolasi, dan diidentifikasi dari singkong bergejala CWBD di Filipina.", "ENR026", association_strength="isolate_identified")
C("cwbd", "REPORTED_IN", "philippines", "CWBD dengan R. theobromae dilaporkan di Filipina.", "ENR026")
for prov in ["isabela", "pangasinan", "quezon", "albay", "camarines_sur", "leyte", "bohol", "bukidnon",
             "zamboanga_del_sur", "zamboanga_del_norte"]:
    C("cwbd", "REPORTED_IN", prov, f"R. theobromae pada singkong ber-CWBD terdeteksi di {_PLACE_NAME[prov]}.", "ENR026")

# ENR027: Pardo et al. 2024
for p in ["french_guiana", "amapa"]:
    C("cwbd", "REPORTED_IN", p, f"CWBD dan C. theobromae dilaporkan pertama kali di Amerika, termasuk {_PLACE_NAME[p]}, pada 2023.", "ENR027", as_of_year=2023)
C("cwbd", "ASSOCIATED_WITH_ORGANISM", "rt", "Laporan pertama di Amerika menghubungkan CWBD dengan C. theobromae.", "ENR027", association_strength="first_report")

# ENR028: Parawansa et al. 2022
for cv in ["pbc123", "m05", "genij"]:
    nm = {"pbc123": "PBC123", "m05": "M05", "genij": "GeniJ"}[cv]
    C(cv, "SHOWED_RESISTANCE_TO", "vsd", f"{nm} menunjukkan ketahanan tinggi yang konsisten terhadap VSD di tiga kabupaten Sulawesi.", "ENR028")
C("m04", "MORE_SUSCEPTIBLE_TO", "vsd", "M04 lebih rentan terhadap VSD dibanding PBC123.", "ENR028")
C("pbc123", "HAS_MEASUREMENT", "symptomatic_leaf_share", "Proporsi daun bergejala pada PBC123 32,6% lima bulan setelah gejala awal.", "ENR028",
  value=32.6, unit="percent", metric="symptomatic leaves per branch at 5 months")
C("m04", "HAS_MEASUREMENT", "symptomatic_leaf_share", "Proporsi daun bergejala pada M04 46,9% lima bulan setelah gejala awal.", "ENR028",
  value=46.9, unit="percent", metric="symptomatic leaves per branch at 5 months")
C("vsd", "HAS_SYMPTOM", "necrosis", "Lesi nekrotik daun menjadi gejala dominan VSD di Sulawesi.", "ENR028")
C("vsd", "REPORTED_IN", "sulawesi", "Uji ketahanan klon terhadap VSD dilakukan di tiga kabupaten Sulawesi.", "ENR028")

# ENR029: FAPESP 2025
for p in ["oiapoque", "amapa", "para", "almeirim"]:
    C("cwbd", "REPORTED_IN", p, f"Kebun singkong terinfeksi CWBD tercatat di {_PLACE_NAME[p]}.", "ENR029")
C("rt", "COLONIZES", "xylem", "C. theobromae menginvasi xilem singkong sehingga cabang layu dan mati.", "ENR029")
for sym, txt in [("wilting", "layu"), ("white_mycelium", "lapisan miselium putih pada tunas"), ("witches_broom", "tunas kering berbentuk sapu")]:
    C("cwbd", "HAS_SYMPTOM", sym, f"CWBD di Brasil menunjukkan {txt}.", "ENR029")
C("removal_burning", "RECOMMENDED_FOR", "cwbd", "Pembongkaran dan pembakaran tanaman terinfeksi dianjurkan untuk CWBD di Brasil.", "ENR029", evidence_type="anjuran_otoritas_dikutip_media")
C("tool_sanitation", "RECOMMENDED_FOR", "cwbd", "Pembersihan alat dianjurkan untuk mencegah penyebaran CWBD.", "ENR029", evidence_type="anjuran_otoritas_dikutip_media")

# ENR030 + original chunks: geographic hierarchy and taxonomy
_PART_OF = [
    # (child, parent, source)
    ("java", "indonesia", "S18"), ("kalimantan", "indonesia", "S18"), ("maluku", "indonesia", "S18"),
    ("sulawesi", "indonesia", "S18"), ("sumatra", "indonesia", "S18"),
    ("sabah", "malaysia", "S18"), ("west_malaysia", "malaysia", "S18"),
    ("hainan", "china", "S18"), ("guangdong", "china", "S18"),
    ("kerala", "india", "S18"), ("tamil_nadu", "india", "S18"),
    ("amapa", "brazil", "S18"), ("para", "brazil", "S18"),
    ("limapuluh", "west_sumatra", "S05"), ("padang_pariaman", "west_sumatra", "S05"), ("padang", "west_sumatra", "S05"),
    ("west_sumatra", "sumatra", "S05"),
    ("rempek", "gangga", "S12"), ("gangga", "north_lombok", "S12"), ("north_lombok", "ntb", "S12"),
    ("ntb", "indonesia", "S12"),
    ("south_sulawesi", "sulawesi", "S17"),
    ("oiapoque", "amapa", "S30"), ("almeirim", "para", "S34"),
    ("indonesia", "southeast_asia", "S20"), ("malaysia", "southeast_asia", "S20"), ("vietnam", "southeast_asia", "S20"),
    ("laos", "southeast_asia", "S20"), ("philippines", "southeast_asia", "S20"),
    ("cambodia", "southeast_asia", "S23"), ("thailand", "southeast_asia", "S23"), ("myanmar", "southeast_asia", "S18"),
    ("png", "melanesia", "S20"),
    ("french_guiana", "south_america", "S20"), ("brazil", "south_america", "S20"), ("suriname", "south_america", "S18"),
    ("usa", "north_america", "S21"),
] + [(st, "usa", "S21") for st in ["alabama", "florida", "indiana", "maryland", "missouri", "north_carolina",
                                    "oklahoma", "oregon", "pennsylvania", "south_carolina", "tennessee", "virginia"]] \
  + [("texas", "usa", "S22")] \
  + [(pv, "philippines", "S31") for pv in ["isabela", "pangasinan", "quezon", "albay", "camarines_sur", "leyte",
                                            "bohol", "bukidnon", "zamboanga_del_sur", "zamboanga_del_norte"]]

_EXISTING_PLACE_NAMES = dict(limapuluh="Lima Puluh Kota", padang_pariaman="Padang Pariaman", padang="Kota Padang",
                             west_sumatra="Sumatera Barat", rempek="Rempek", gangga="Gangga",
                             north_lombok="Lombok Utara", south_sulawesi="Sulawesi Selatan")
_PLACE_NAME.update(_EXISTING_PLACE_NAMES)
for child, parent, sid in _PART_OF:
    C(child, "PART_OF", parent, f"{_PLACE_NAME[child]} merupakan bagian dari {_PLACE_NAME[parent]}.", "ENR030",
      source_ids=[sid])

C("rt", "BELONGS_TO_TAXON", "rhizoctonia", "Revisi 2025 menerima R. theobromae sebagai spesies dalam genus Rhizoctonia.", "VSD037",
  source_ids=["S16"], source_locator="Entri Rhizoctonia theobromae", evidence_type="revisi_taksonomi",
  scope="Perlakuan taksonomi Ceratobasidiaceae 2025.",
  limitations="Penyatuan genus tidak berarti R. theobromae identik dengan spesies Rhizoctonia lain.")
C("rhizoctonia", "BELONGS_TO_TAXON", "family", "Rhizoctonia dalam revisi 2025 merupakan genus dalam Ceratobasidiaceae.", "VSD037",
  source_ids=["S16"], source_locator="Judul dan ruang lingkup revisi", evidence_type="revisi_taksonomi",
  scope="Perlakuan taksonomi Ceratobasidiaceae 2025.",
  limitations="Relasi taksonomi tingkat genus-famili; bukan klaim biologi penyakit.")

# ---------------------------------------------------------------------------
# Ontology extension: new object properties (domain/range use original classes)
# ---------------------------------------------------------------------------

NEW_PROPERTIES = {
    "PRESENT_IN": (["Organism"], ["Place"], "Keberadaan organisme di wilayah menurut basis data atau peringatan resmi; mencakup semua inang."),
    "PART_OF": (["Place"], ["Place"], "Hierarki administratif atau kawasan untuk penelusuran graf."),
    "HAS_HOST": (["Pathogen"], ["HostPlant"], "Tanaman yang tercatat sebagai inang organisme; status inang disimpan pada Claim."),
    "DOUBTFUL_HOST": (["Pathogen"], ["HostPlant"], "Inang yang dicatat sumber sebagai diragukan."),
    "ASSOCIATED_WITH_ORGANISM": (["Disease"], ["Organism"], "Asosiasi penyakit dengan organisme yang konsisten atau didukung kuat tanpa penetapan sebab final."),
    "CAUSE_NOT_SUPPORTED": (["Disease"], ["Organism"], "Organisme yang pernah diduga penyebab tetapi tidak didukung data sumber."),
    "PHYLOGENETICALLY_CLOSE_TO": (["Organism"], ["Organism"], "Kedekatan filogenetik; bukan identitas spesies."),
    "GENOME_OF": (["GeneticFeature"], ["Organism"], "Rakitan genom milik organisme atau isolat."),
    "PREDICTED_TO_ENCODE": (["GeneticFeature"], ["GeneticFeature"], "Prediksi bioinformatika kandungan gen; bukan validasi fungsi."),
    "ISOLATED_FROM": (["Isolate"], ["HostPlant"], "Inang asal isolat penelitian."),
    "ORIGINATES_FROM": (["Isolate"], ["Place"], "Wilayah asal isolat penelitian."),
    "CAN_TRANSMIT": (["Process"], ["Organism"], "Proses yang terbukti dapat memindahkan organisme dalam percobaan."),
    "PATHWAY_FOR": (["Process"], ["Organism"], "Jalur penyebaran yang dinilai lembaga atau penulis; bukan pengukuran penularan."),
    "SUSPECTED_PATHWAY_FOR": (["Process"], ["Organism"], "Jalur penyebaran yang masih berupa dugaan."),
    "USES_AGENT": (["Intervention"], ["BiocontrolAgent"], "Agen hayati yang dipakai perlakuan."),
    "TESTED_ON": (["Intervention"], ["Cultivar"], "Klon tempat perlakuan diuji."),
    "SECONDARY_COLONIZER_IN": (["Organism"], ["Disease"], "Organisme oportunis yang mengolonisasi jaringan yang telah dilemahkan penyakit."),
    "CAUSES_SYMPTOM": (["Organism"], ["Symptom"], "Gejala yang ditimbulkan organisme menurut sumber."),
    "BELONGS_TO_TAXON": (["Organism", "Taxon"], ["Taxon"], "Penempatan taksonomi."),
    "MEMBER_OF_GENUS": (["HostPlant"], ["HostPlant"], "Spesies tanaman inang termasuk genus tanaman inang."),
    "TESTED_POSITIVE_FOR": (["PlantMaterial"], ["Organism"], "Bahan tanaman positif dalam uji deteksi organisme."),
    "SHOWED_SYMPTOM": (["PlantMaterial"], ["Symptom"], "Gejala yang tampak pada bahan tanaman uji."),
    "LOCATED_IN": (["PlantMaterial"], ["Place"], "Lokasi bahan tanaman uji."),
}
