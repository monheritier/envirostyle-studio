# Training data sources (EnviroStyle Assistant)

opendata.jsonl holds dataset **titles** (metadata only, no data files) collected from the
[data.europa.eu](https://data.europa.eu) search API by `scripts/harvest_open_data.py`.
Kept only: titles in their original language (machine translations dropped), in the plugin's
six languages, with an open licence that allows commercial use (no NC or ND), found by the queries of exactly one label. Each row keeps
the dataset id, its catalogue and licence, so every example can be traced back to its source.

Labels are weak: they come from the theme query that found the title, so some are wrong.
`scripts/clean_labels.py` fixes them before training, reading only the title: place names taken
for themes, tables that are not maps (budgets, elections, minutes), noise maps and measuring stations.
Your own reviewed projects and the corrections users choose to send by e-mail
(data/training/private/: layers and `richieste.csv`) are read by a person line by
line before training and are never committed.

Some rows also keep the names of the dataset's files and web layers (`files`): they look like the layer names
of a real project. `scripts/clean_labels.py` keeps an automatic label only when a word of the title supports it.

`gold.jsonl`: titles and file names **labelled by hand**. `dev` and `test` were read while improving the model and are
not learned. `final` (160, version 5) and `final6` (240, drawn and labelled before any change of version 6) are not
learned either, their errors are never looked at, and together they give the published accuracy. `train` (version 6)
holds the names the previous version was least sure of: they are lessons, and they count more than automatic labels.

`scripts/product_layers.py`: names and fields of the layers of public map products, written by hand from their public
naming. The model learns them by heart, so they are not a test. `scripts/intent_grammar.py`: requests built from "more",
"less" and "too" with adjectives in six languages. `HELD_OUT_REQUESTS_4` in `scripts/intent_phrases.py` was opened once,
on the finished model.

`symbols.jsonl` (version 7): 16414 more titles, collected in the same way and under the same licences by
`scripts/harvest_symbols.py`, for the "which sign" task. The query gives no label: a title gets one only when it names a
sign in so many words (`scripts/symbol_names.py`, names written by hand in six languages). `gold_symbols.jsonl` holds 390
titles of catalogues kept aside, labelled by hand before any model was trained; Portugal has a single catalogue, so there
one series of titles in five was kept aside. `dev` (218) was read while improving the model; the errors on `final` (172)
were not looked at, and it was scored once, on the finished model.

Rows of `opendata.jsonl`: 26810 · tasks: role 20428, part 4148, nature 2234 · languages: it 7302, fr 6602, de 5587, es 3491, en 2886, pt 942

## Licences

- CC_BY_4_0: 8168
- https://www.etalab.gouv.fr/licence-ouverte-open-licence: 4534
- https://creativecommons.org/licenses/by/4.0/: 4221
- http://dcat-ap.de/def/licenses/cc-by/4.0: 2134
- CC0: 1008
- http://opendatacommons.org/licenses/odbl/summary/: 906
- https://www.etalab.gouv.fr/wp-content/uploads/2014/05/Licence_Ouverte.pdf: 846
- http://www.opendefinition.org/licenses/cc-by: 688
- https://creativecommons.org/licenses/by/4.0/legalcode: 521
- DLDE_BY_2_0: 379
- https://creativecommons.org/licenses/by/4.0/legalcode.es: 339
- https://creativecommons.org/licenses/by/4.0/deed.de: 331
- CC_BYSA_4_0: 232
- https://creativecommons.org/licenses/by/4.0: 214
- https://www.govdata.de/dl-de/zero-2-0: 199
- https://creativecommons.org/licenses/by/4.0/legalcode.de: 195
- https://creativecommons.org/licenses/by/4.0/deed.es_ES: 172
- https://opendefinition.org/licenses/cc-by: 159
- http://dcat-ap.de/def/licenses/cc-by: 137
- http://creativecommons.org/licenses/by/3.0/es: 106
- http://creativecommons.org/licenses/by/4.0/deed.es: 102
- http://creativecommons.org/publicdomain/zero/1.0/: 102
- https://creativecommons.org/licenses/by/4.0/deed.es: 98
- cc-by: 95
- http://dcat-ap.de/def/licenses/cc-by-sa/4.0: 76
- http://dcat-ap.de/def/licenses/cc-by-de/3.0: 68
- IODL_2_0: 58
- OGL-UK-3.0: 53
- http://www.opendefinition.org/licenses/odc-pddl: 50
- http://www.govdata.de/dl-de/by-2-0: 47
- http://dcat-ap.de/def/licenses/dl-de-zero-2.0: 45
- https://opendatacommons.org/licenses/by/summary/: 45
- http://www.opendefinition.org/licenses/odc-by: 43
- https://creativecommons.org/licenses/by/4.0/deed.ca: 38
- https://creativecommons.org/licenses/by-sa/3.0/es/: 37
- ODC_BY: 34
- http://creativecommons.org/licenses/by-sa/3.0/es/: 31
- https://creativecommons.org/licenses/by-sa/4.0/: 30
- https://creativecommons.org/licenses/by/3.0/it/: 26
- https://creativecommons.org/licenses/by-sa/4.0/deed.gl: 20
- https://creativecommons.org/licenses/by-sa/3.0/: 16
- http://www.opendefinition.org/licenses/cc-by-sa: 15
- https://creativecommons.org/licenses/by-sa/4.0/legalcode: 14
- https://creativecommons.org/licenses/by/3.0/at/: 14
- https://publications.europa.eu/resource/authority/licence/CC_BY_4_0: 12
- https://creativecommons.org/licenses/by/4.0/deed.lt: 12
- CC_BY: 11
- http://dcat-ap.de/def/licenses/cc-by-sa: 11
- http://creativecommons.org/licenses/by/4.0/legalcode: 9
- https://creativecommons.org/licenses/by-sa/4.0/deed.es_ES: 8
- http://opendatacommons.org/licenses/by/summary/: 8
- https://creativecommons.org/licenses/by/3.0/es/: 8
- cc-by-sa: 7
- ODC_BL: 7
- CC_BY_3_0: 7
- http://creativecommons.org/licenses/by/4.0/deed.es_ES: 5
- https://creativecommons.org/licenses/by/2.5/it/: 5
- http://dcat-ap.de/def/licenses/odcpddl: 4
- https://creativecommons.org/licenses/by/2.0/: 4
- https://creativecommons.org/publicdomain/zero/1.0/legalcode: 4
- https://creativecommons.org/licenses/by-sa/4.0/deed.es: 4
- http://www.opendefinition.org/licenses/odc-odbl: 3
- http://dcat-ap.de/def/licenses/ODC-ODbL: 3
- https://creativecommons.org/publicdomain/zero/1.0/deed.en: 3
- odc-odbl: 2
- http://dcat-ap.de/def/licenses/dl-de-by/2.0: 2
- https://www.dcat-ap.de/def/licenses/cc-by-sa/4.0: 1
- http://data.europa.eu/88u/.well-known/genid/728e2683cc0af59abae199efe0d80115: 1
- http://data.europa.eu/88u/.well-known/genid/fc136912f153001673e90f9d5c1cc095: 1
- http://creativecommons.org/licenses/by/4.0: 1
- cc0-1-0: 1
- http://dcat-ap.de/def/licenses/cc-by-sa-de/3.0: 1
- https://creativecommons.org/licenses/by/3.0/: 1
- odc-pddl: 1
- Link:%20http://creativecommons.org/licenses/by/4.0/: 1
- http://data.europa.eu/88u/.well-known/genid/13dccacc0202df46417adf853c0613c4: 1
- http://geoh.conterra:8080/oai-pmh-geo-harvest/harvesters/Licenza%20CC-BY%204.0: 1
- http://opendatacommons.org/licenses/pddl/summary/: 1
- http://publications.europa.eu/resource/authority/licence/CC_BY_4_82: 1
- https://data.gov.cz/zdroj/datové-sady/45249130/e389c20ff1fe464162a4a870cdf9bb8e/distribuce/25facc0c3a49a9819fe921ffe2f08b8a/podmínky-užití: 1
- http://resources.geodata.se/codelist/metadata/anvandningsrestriktioner.xml#CC01.0: 1
- https://creativecommons.org/licenses/by/4.0/deed.sk: 1
- https://opendatacommons.org/licenses/dbcl/1.0/: 1
- https://data.gov.cz/zdroj/datové-sady/44992785/164662ee36643dcf6dd72e1ecb2e4eae/distribuce/6e6d1ac8cc0b6247ca5e23bc76ba6af1/podmínky-užití: 1
- https://data.gov.cz/zdroj/datové-sady/44992785/9371a25398d07694bcec8667f9b02043/distribuce/52540dcd8a40b1a8f8cc0852e1c64bec/podmínky-užití: 1
- odc-by: 1
- https://creativecommons.org/licenses/by/3.0/at/deed.de: 1
- http://data.europa.eu/88u/.well-known/genid/d236a7b505ccc048fe463b5879c41640: 1
- CC_BY_3_0_AT: 1
- https://creativecommons.org/licenses/by-sa/3.0/deed.de: 1
- OGL_3_0: 1

## Catalogues

- dati-gov-it: 7135
- plateforme-ouverte-des-donnees-publiques-francaises: 6322
- datos-gob-es: 3027
- govdata: 2839
- data-gov-ie: 1191
- data-gv-at: 1111
- dados-gov-pt: 942
- data-gov-be: 581
- gdi-de: 580
- zenodo: 533
- idee: 476
- estat: 243
- bev-at: 221
- rndt: 198
- bmlfuw-at: 170
- geoportal-be: 167
- codsi: 154
- data-gov-uk: 131
- yoda: 125
- la-plateforme-de-donnees-luxembourgeoise: 110
- oppnadata: 106
- geoportal-lu: 90
- geology-cz: 83
- jrc: 56
- geoportal-ie: 33
- data-gov-gr: 27
- beopen: 27
- data-gov-mt: 21
- cnect: 20
- geoportal-lt: 15
- geoportal-pl: 13
- data-gov-lt: 12
- paikkatietohakemisto: 10
- interstat: 10
- commu: 9
- publ: 4
- geoportal-is: 3
- nkod-opendata-cz: 3
- salted: 2
- geonorge: 2
- empl: 2
- geoportal-cr: 1
- datenatlas-zg: 1
- regio: 1
- geodata-se: 1
- era: 1
- comp: 1
