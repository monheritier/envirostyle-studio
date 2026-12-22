# Training data sources (EnviroStyle Assistant)

opendata.jsonl holds dataset **titles** (metadata only, no data files) collected from the
[data.europa.eu](https://data.europa.eu) search API by `scripts/harvest_open_data.py`.
Kept only: titles in their original language (machine translations dropped), in the plugin's
six languages, with an open licence, found by the queries of exactly one label. Each row keeps
the dataset id, its catalogue and licence, so every example can be traced back to its source.

Labels are weak: they come from the theme query that found the title, so a few are wrong.
Your own reviewed projects (data/training/private/) are never committed.

Rows: 5880 · languages: it 1651, de 1160, es 1090, fr 1029, en 675, pt 275

## Licences

- CC_BY_4_0: 1983
- https://creativecommons.org/licenses/by/4.0/: 1081
- https://www.etalab.gouv.fr/licence-ouverte-open-licence: 666
- CC0: 272
- http://dcat-ap.de/def/licenses/cc-by/4.0: 255
- http://www.opendefinition.org/licenses/cc-by: 210
- https://www.etalab.gouv.fr/wp-content/uploads/2014/05/Licence_Ouverte.pdf: 159
- http://opendatacommons.org/licenses/odbl/summary/: 129
- https://creativecommons.org/licenses/by/4.0/legalcode.es: 101
- https://creativecommons.org/licenses/by/4.0: 94
- http://creativecommons.org/licenses/by-nc/2.0/cc-by-nc-2.0: 69
- https://creativecommons.org/licenses/by/4.0/deed.de: 63
- http://creativecommons.org/licenses/by-nc/2.0/cc-by-sa-4.0: 60
- CC_BYSA_4_0: 58
- DLDE_BY_2_0: 54
- https://creativecommons.org/licenses/by/4.0/legalcode: 48
- http://creativecommons.org/licenses/by/3.0/es: 47
- https://creativecommons.org/licenses/by/4.0/deed.es_ES: 45
- https://www.govdata.de/dl-de/zero-2-0: 43
- https://creativecommons.org/licenses/by/4.0/legalcode.de: 36
- https://creativecommons.org/licenses/by/4.0/deed.es: 33
- http://dcat-ap.de/def/licenses/cc-by-de/3.0: 30
- http://creativecommons.org/publicdomain/zero/1.0/: 30
- http://creativecommons.org/licenses/by/4.0/deed.es: 25
- IODL_2_0: 22
- http://dcat-ap.de/def/licenses/cc-by: 21
- cc-by: 19
- https://opendefinition.org/licenses/cc-by: 19
- https://creativecommons.org/licenses/by-nc/4.0/: 18
- http://www.opendefinition.org/licenses/odc-by: 15
- http://www.opendefinition.org/licenses/odc-pddl: 15
- https://creativecommons.org/licenses/by/3.0/it/: 14
- https://creativecommons.org/licenses/by-sa/3.0/es/: 11
- https://opendatacommons.org/licenses/by/summary/: 11
- http://dcat-ap.de/def/licenses/dl-de-zero-2.0: 9
- OGL-UK-3.0: 8
- http://dcat-ap.de/def/licenses/cc-by-sa/4.0: 8
- https://creativecommons.org/licenses/by-sa/4.0/deed.gl: 7
- CC_BY: 6
- https://creativecommons.org/licenses/by/3.0/es/: 6
- ODC_BY: 6
- https://creativecommons.org/licenses/by-sa/4.0/: 5
- https://creativecommons.org/licenses/by/4.0/deed.ca: 5
- http://www.opendefinition.org/licenses/cc-by-sa: 5
- https://publications.europa.eu/resource/authority/licence/CC_BY_4_0: 4
- https://creativecommons.org/licenses/by-sa/4.0/deed.es_ES: 4
- http://dcat-ap.de/def/licenses/cc-by-nc/4.0: 3
- http://creativecommons.org/licenses/by-nc/2.0/eu-pl-1.2: 3
- https://creativecommons.org/licenses/by/2.0/: 3
- https://creativecommons.org/licenses/by-nd/4.0/: 3
- https://creativecommons.org/licenses/by-nc-sa/4.0/deed.es: 3
- http://creativecommons.org/licenses/by-sa/3.0/es/: 2
- http://dcat-ap.de/def/licenses/cc-by-nc-de/3.0: 2
- https://creativecommons.org/licenses/by/4.0/deed.lt: 2
- https://creativecommons.org/licenses/by-sa/4.0/legalcode: 2
- http://www.govdata.de/dl-de/by-2-0: 2
- ODC_BL: 2
- http://creativecommons.org/licenses/by/4.0/legalcode: 2
- CC_BY_3_0: 2
- https://creativecommons.org/licenses/by-sa/3.0/: 2
- https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode: 2
- https://creativecommons.org/licenses/by-nc/3.0/legalcode.it: 2
- http://dcat-ap.de/def/licenses/cc-by-nd/4.0: 1
- https://creativecommons.org/licenses/by-nd/4.0/legalcode.de: 1
- odc-odbl: 1
- http://dcat-ap.de/def/licenses/odcpddl: 1
- CC_BYNCND_4_0: 1
- https://www.dcat-ap.de/def/licenses/cc-by-sa/4.0: 1
- https://creativecommons.org/licenses/by/3.0/: 1
- odc-pddl: 1
- CC_BYNC_4_0: 1
- CC_BYNC_2_0: 1
- https://creativecommons.org/licenses/by/3.0/at/: 1
- https://creativecommons.org/licenses/by-nc-nd/4.0/: 1
- http://creativecommons.org/licenses/by/4.0/deed.es_ES: 1
- https://creativecommons.org/licenses/by-nc-nd/4.0/legalcode: 1

## Catalogues (as named by data.europa.eu)

- dati-gov-it: 1618
- plateforme-ouverte-des-donnees-publiques-francaises: 959
- datos-gob-es: 918
- govdata: 375
- data-gov-ie: 292
- dados-gov-pt: 275
- data-gv-at: 196
- data-gov-be: 156
- estat: 152
- bev-at: 137
- idee: 134
- bmlfuw-at: 106
- gdi-de: 98
- yoda: 62
- codsi: 56
- geoportal-be: 51
- zenodo: 48
- rndt: 44
- oppnadata: 31
- geoportal-lu: 29
- la-plateforme-de-donnees-luxembourgeoise: 21
- jrc: 21
- data-gov-uk: 14
- data-gov-mt: 13
- geoportal-pl: 12
- geoportal-ie: 12
- beopen: 10
- data-gov-gr: 8
- paikkatietohakemisto: 6
- geology-cz: 5
- geoportal-lt: 5
- commu: 4
- interstat: 4
- data-gov-lt: 2
- cnect: 2
- geoportal-cr: 1
- salted: 1
- ecdc: 1
- comp: 1
