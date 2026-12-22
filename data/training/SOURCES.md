# Training data sources (EnviroStyle Assistant)

opendata.jsonl holds dataset **titles** (metadata only, no data files) collected from the
[data.europa.eu](https://data.europa.eu) search API by `scripts/harvest_open_data.py`.
Kept only: titles in their original language (machine translations dropped), in the plugin's
six languages, with an open licence that allows commercial use (no NC or ND), found by the queries of exactly one label. Each row keeps
the dataset id, its catalogue and licence, so every example can be traced back to its source.

Labels are weak: they come from the theme query that found the title, so some are wrong.
`scripts/clean_labels.py` fixes them before training, reading only the title: place names taken
for themes, tables that are not maps (budgets, elections, minutes), noise maps and measuring stations.
Your own reviewed projects (data/training/private/) are never committed.

Rows: 8245 · languages: it 2364, fr 1727, de 1572, es 1227, en 982, pt 373

## Licences

- CC_BY_4_0: 2753
- https://creativecommons.org/licenses/by/4.0/: 1540
- https://www.etalab.gouv.fr/licence-ouverte-open-licence: 1148
- CC0: 368
- http://dcat-ap.de/def/licenses/cc-by/4.0: 353
- http://www.opendefinition.org/licenses/cc-by: 269
- http://opendatacommons.org/licenses/odbl/summary/: 233
- https://www.etalab.gouv.fr/wp-content/uploads/2014/05/Licence_Ouverte.pdf: 232
- https://creativecommons.org/licenses/by/4.0/legalcode.es: 126
- https://creativecommons.org/licenses/by/4.0: 121
- https://creativecommons.org/licenses/by/4.0/legalcode: 99
- https://creativecommons.org/licenses/by/4.0/deed.de: 96
- DLDE_BY_2_0: 91
- https://creativecommons.org/licenses/by/4.0/deed.es_ES: 68
- CC_BYSA_4_0: 65
- http://creativecommons.org/licenses/by/3.0/es: 58
- https://creativecommons.org/licenses/by/4.0/legalcode.de: 48
- https://www.govdata.de/dl-de/zero-2-0: 47
- cc-by: 46
- http://creativecommons.org/publicdomain/zero/1.0/: 44
- https://creativecommons.org/licenses/by/4.0/deed.es: 42
- IODL_2_0: 42
- http://creativecommons.org/licenses/by/4.0/deed.es: 36
- http://dcat-ap.de/def/licenses/cc-by-de/3.0: 33
- http://dcat-ap.de/def/licenses/cc-by: 28
- http://www.opendefinition.org/licenses/odc-pddl: 27
- https://opendefinition.org/licenses/cc-by: 26
- https://creativecommons.org/licenses/by/3.0/it/: 17
- http://dcat-ap.de/def/licenses/dl-de-zero-2.0: 16
- http://www.opendefinition.org/licenses/odc-by: 15
- https://creativecommons.org/licenses/by-sa/3.0/es/: 14
- https://opendatacommons.org/licenses/by/summary/: 13
- https://creativecommons.org/licenses/by-sa/4.0/deed.gl: 9
- OGL-UK-3.0: 9
- http://www.govdata.de/dl-de/by-2-0: 8
- http://dcat-ap.de/def/licenses/cc-by-sa/4.0: 8
- CC_BY: 7
- https://creativecommons.org/licenses/by-sa/4.0/: 7
- ODC_BY: 7
- https://creativecommons.org/licenses/by/4.0/deed.ca: 6
- http://www.opendefinition.org/licenses/cc-by-sa: 6
- https://creativecommons.org/licenses/by/3.0/es/: 6
- https://creativecommons.org/licenses/by-sa/4.0/deed.es_ES: 5
- https://publications.europa.eu/resource/authority/licence/CC_BY_4_0: 4
- https://creativecommons.org/licenses/by-sa/4.0/deed.es: 4
- https://creativecommons.org/licenses/by/4.0/deed.lt: 3
- https://creativecommons.org/licenses/by-sa/4.0/legalcode: 3
- http://creativecommons.org/licenses/by/4.0/deed.es_ES: 3
- ODC_BL: 3
- https://creativecommons.org/licenses/by/3.0/at/: 3
- https://creativecommons.org/licenses/by/2.0/: 3
- cc-by-sa: 3
- http://creativecommons.org/licenses/by-sa/3.0/es/: 2
- http://creativecommons.org/licenses/by/4.0/legalcode: 2
- CC_BY_3_0: 2
- CC_BYNC_4_0: 2
- https://creativecommons.org/licenses/by-sa/3.0/: 2
- DLDE_BYNC_1_0: 1
- odc-odbl: 1
- http://dcat-ap.de/def/licenses/odcpddl: 1
- CC_BYNCND_4_0: 1
- https://www.dcat-ap.de/def/licenses/cc-by-sa/4.0: 1
- https://creativecommons.org/licenses/by/3.0/: 1
- odc-pddl: 1
- http://geoh.conterra:8080/oai-pmh-geo-harvest/harvesters/Licenza%20CC-BY%204.0: 1
- http://dcat-ap.de/def/licenses/ODC-ODbL: 1
- CC_BYNC_2_0: 1
- http://data.europa.eu/88u/.well-known/genid/d236a7b505ccc048fe463b5879c41640: 1
- http://dcat-ap.de/def/licenses/cc-by-sa: 1
- https://creativecommons.org/publicdomain/zero/1.0/deed.en: 1
- OGL_3_0: 1

## Catalogues (as named by data.europa.eu)

- dati-gov-it: 2292
- plateforme-ouverte-des-donnees-publiques-francaises: 1618
- datos-gob-es: 1031
- govdata: 498
- data-gov-ie: 435
- dados-gov-pt: 373
- data-gv-at: 281
- data-gov-be: 208
- bev-at: 181
- estat: 175
- idee: 174
- gdi-de: 155
- bmlfuw-at: 115
- zenodo: 96
- rndt: 86
- geoportal-be: 75
- codsi: 68
- yoda: 62
- la-plateforme-de-donnees-luxembourgeoise: 52
- geoportal-lu: 48
- oppnadata: 45
- geology-cz: 31
- jrc: 29
- data-gov-uk: 21
- geoportal-ie: 14
- geoportal-pl: 12
- data-gov-mt: 12
- beopen: 12
- data-gov-gr: 11
- paikkatietohakemisto: 9
- geoportal-lt: 6
- commu: 4
- interstat: 4
- data-gov-lt: 3
- cnect: 2
- geoportal-cr: 1
- salted: 1
- ecdc: 1
- publ: 1
- geoportal-is: 1
- era: 1
- comp: 1
