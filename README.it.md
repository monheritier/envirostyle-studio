# EnviroStyle Studio

**Mappe QGIS dall'aspetto professionale in pochi minuti, in sicurezza e offline, con Prima/Dopo e annullamento.**

Un plugin QGIS per tutto il percorso dai layer grezzi alla mappa pubblicata: colori, simboli, riparazione dei dati, tavola con legenda e le stesse regole di scala sul web.

QGIS 3.34 o successivi, compresi 3.44 (ultima LTR della serie 3.x) e 4.x · Windows, Linux, macOS · italiano, English, Français, Español, Deutsch, Português · GPL-3.0-or-later · [English](README.md)

[![Offrimi un caffè con PayPal](https://img.shields.io/badge/PayPal-offrimi%20un%20caff%C3%A8-0070BA?logo=paypal&logoColor=white)](https://paypal.me/alessiolerede)

> **In breve** (ogni versione è nel [changelog](CHANGELOG.md)):
>
> - **Novità: l'assistente EnviroStyle.** Facoltativo, un modello nostro, gira sul tuo computer: lo scarichi solo se vuoi, legge i nomi dei layer *e le tabelle attributi* (un layer chiamato `tavola_12` il cui `landuse` dice `grass` è un'area verde) e capisce richieste scritte come "i parchi restano verdi, non categorizzarli". **Impara da te**: ricorda le correzioni che fai nelle analisi e cosa intendevi con le tue parole. Ogni cosa imparata resta sul tuo computer, si legge in una riga e si può dimenticare; se vuoi, puoi mandarla tu per migliorare la versione successiva.
> - **Colori consigliati**, dalla *Home*: EnviroStyle legge tutta la mappa e propone una palette, con anteprima Prima/Dopo e annullamento in un clic.
> - **Un atlante dalla tua mappa**: le tavole sono proposte, tu le tieni, le modifichi e le riordini, poi salvi un solo PDF.
> - **Il verde resta verde e l'acqua resta blu**, qualunque palette (una palette glicine non colora più i parchi di viola). Spunta *Colori originali della palette* per usarla com'è.
> - **Map Critic** giudica la mappa proposta come la vede chi la legge (daltonici, strade che si confondono con le aree, etichette illeggibili, troppo fitta da lontano) e propone correzioni di solo stile da provare in anteprima.
> - **Palette**: palette bandiera e combinazioni, colori dell'anno e del giorno, palette Fibonacci e una palette condivisa da QGIS, GeoServer e web.
> - **Installare le palette in QGIS** aggiunge il tag *EnviroStyle* agli elementi dello Style Manager solo se lo vuoi: te lo chiede e ricorda la scelta.
> - Le mappe di valori restano protette e nulla lascia il tuo computer se non lo esporti.

*Tutte le schermate sono il plugin vero, in QGIS 4.2, su dati OpenStreetMap di Vienna (© OpenStreetMap contributors) e sul progetto di esempio incluso.*

## Una finestra, tutto a un clic

Apri *Plugin › EnviroStyle › EnviroStyle Studio*. La mappa è sempre in vista a destra e il lavoro va in tre passi: **1 Stile**, **2 Controlla**, **3 Pubblica**, ognuno con i suoi strumenti. Nascondi un layer o cliccalo sulla mappa per cambiarne il colore; se non sai dove si trova una cosa, scrivila nella barra **Chiedi**. **Inizia dai colori consigliati** è la via più breve: legge la mappa e propone una palette.

![Home dello Studio](docs/images/it/studio_home.png)

## Colori per tutta la mappa

Scegli *Tutta la mappa*, poi una palette: dodici palette originali, filtrate per settore, con ogni miniatura disegnata **sulla tua mappa**. Puoi anche **descrivere** la mappa a parole o estrarre i colori **da una foto** (sul tuo computer, senza caricamenti). **Prima e dopo** sono sempre lì, sotto un cursore; poi **Applica alla mappa**; **Ripristina stile** annulla.

![Anteprima della palette su Vienna](docs/images/it/studio_colours.png)

**Descrivi la mappa** capisce un tema, un'atmosfera o dei colori («centro storico», «città di notte», «blu e oro»), dice cosa ha capito e propone tre palette sulla tua mappa.

![Descrivi la mappa: tre proposte per «centro storico»](docs/images/it/studio_describe.png)

### Analisi, preparate dall'assistente

Con l'assistente attivo, **Analisi** riconosce i tuoi layer e propone ciò che la mappa può raccontare: **densità edificata**, **età degli edifici**, **verde e acqua**, **mobilità**, **potenziale urbano**. Un tema prende colore, tutto il resto diventa grigio. La pagina dice quale layer ha usato per cosa e quali dati servirebbero per le altre analisi. **Qualcosa non torna?** Scrivilo («i sentieri sono ciclabili», «alta oltre il 40 %», «togli i parchi») o scegli che cos'è un layer dal menu accanto al suo nome: l'assistente corregge l'anteprima, dice che cosa ha cambiato e può tornare indietro. Le tabelle non vengono toccate e **Ripristina stile** annulla.

![Le analisi proposte dall'assistente su Vienna](docs/images/it/studio_analysis.png)

### Una palette intera da un colore

Nell'editor delle palette, **Costruisci da un colore**: dal colore Principale nascono un Accento ruotato dell'angolo aureo (137,5°), un Chiaro e uno Scuro, calcolati in Oklch con contrasto garantito (Scuro su Chiaro ≥ 7:1, Accento su Chiaro ≥ 3:1). **Usa per i ruoli della mappa** li trasforma in sfondo, acqua, verde, edificato, accento e strade, distinguibili anche da chi ha un deficit nella visione dei colori. Anche le palette da foto, da HEX o da descrizione propongono la loro armonia.

![Palette Harmony Builder](docs/images/it/palette_harmony.png)

## Simboli

**Symbol Studio** propone un simbolo in base al nome e alla geometria del layer (qui il nuovo simbolo **Ferrovia** per il layer `rail`), con libreria personale e pack condivisibili. I colori seguono la palette scelta.

![Symbol Studio propone il simbolo ferrovia](docs/images/it/studio_symbols.png)

### Strade per tipo

Per una rete stradale, **Stile per tipo di strada** legge il campo del tipo (`highway`/`class` di OSM, o nomi come *autostrada*, *statale*, *comunale*) e dà a ogni tipo spessore e colore dalla palette: autostrade, strade principali, strade locali, zone pedonali e strade storiche (puntinate), piste ciclabili, sentieri. Gli spessori seguono lo zoom e le strade minori compaiono solo avvicinandosi.

![Le strade di Vienna per tipo](docs/images/it/studio_roads.png)

### Colori per categoria, per qualsiasi tema

**Colori per categoria** riconosce il tema di un campo e colora ogni valore di conseguenza: stato delle acque (WFD), siti contaminati, rischio ambientale, energia, elettrodotti, CORINE, zonizzazione acustica, zone urbanistiche, aree protette, qualità dell'aria, zone sismiche, frane, litologia, reti, rifiuti, stazioni di monitoraggio, Seveso, pozzi, classe energetica, consumo di suolo. Le classi normative mantengono le tinte previste. Un tema mai visto viene **capito dai suoi valori**, offline: qui un campo di uso del suolo (residenziale, commerciale, industriale, parco, servizi) nel progetto di esempio. In opzione, *Interpreta con l'AI locale* chiede a un modello Ollama sul tuo computer.

![Uso del suolo colorato dai suoi valori](docs/images/it/studio_theme.png)

## Ripara i dati

**Layer Doctor** ricostruisce i valori mancanti dal layer stesso (geometria, campi collegati, sequenze di codici, elementi vicini), ognuno con un livello di affidabilità, e ripara geometrie non valide e linee interrotte. Seleziona una riga per vedere l'elemento sulla mappa. **Ripara layer** salva prima un backup GeoPackage; **Annulla riparazione** rimette tutto com'era. I valori senza indizi restano vuoti: niente viene inventato.

![Qualità dati su un layer del progetto di esempio con sei valori tolti](docs/images/it/studio_quality.png)

## Mappa e legenda in un'unica tavola

Lo strumento **Mappa e legenda** mostra la mappa con la sua legenda esattamente come verrà salvata: titolo, legenda accanto o sotto la mappa (o da sola), colonne, sfondo chiaro o scuro, scala di stampa, griglia, **scala grafica, freccia del nord** e una riga con la **fonte dei dati** salvata nel progetto. **Salva** un unico PNG, PDF o SVG, oppure da **Altro** copiala in un documento o aprila come layout di QGIS.

![Tavola con mappa e legenda](docs/images/it/studio_legend.png)

### Un atlante dalla tua mappa

**Atlante** legge tutta la mappa e propone le tavole, ognuna con il suo motivo: copertina, mappa e legenda, una tavola per tema, ingrandimenti dove gli elementi si ammucchiano, layer esplosi, numeri e fonti. Spunta, riordina e modifica le tavole una per una; scegli formato (A3, A4, 16:9), aspetto, caratteri e griglia. Il risultato è un solo PDF o un layout modificabile.

![Atlante: le tavole proposte e quella da vicino sugli edifici](docs/images/it/studio_atlas.png)

### Visibilità per zoom

Scegli da quale scala si vede ogni layer, oppure premi **Proponi scale**: civici e alberi da 1:10 000, edifici e sentieri da 1:25 000, strade secondarie da 1:50 000, ferrovie da 1:250 000; confini, stazioni di monitoraggio e autostrade sempre visibili. Sono le normali regole di visibilità per scala di QGIS, salvate nel progetto: valgono in QGIS, nei layout di stampa, in QGIS Server e Lizmap, e la legenda mostra solo ciò che si vede. **Ripristina** le annulla.

![Visibilità per zoom](docs/images/it/studio_zoom.png)

### Le stesse regole sul web

**Web e condivisione › Pacchetto web** crea una cartella con stili SLD che contengono le regole di scala (pronti per **GeoServer**), stili QML e una piccola legenda per **Leaflet, OpenLayers e MapLibre** che segue lo zoom. La pagina demo del pacchetto lo mostra: a 1:21 000 ci sono tutti i layer, a 1:166 000 solo quelli ancora disegnati.

![La legenda web a due scale](docs/images/web_legend.png)

Copia la cartella accanto alla tua mappa web e aggiungi poche righe (istruzioni nel README del pacchetto):

```html
<link rel="stylesheet" href="legend/envirostyle-legend.css">
<div id="legend"></div>
<script src="legend/legend-data.js"></script>
<script src="legend/envirostyle-legend.js"></script>
<script>EnviroStyleLegend.leaflet(map, 'legend');   // oppure .openlayers(map, 'legend') / .maplibre(map, 'legend')</script>
```

## Verifica e condividi

- **Verifica:** Accessibility Passport in PDF (o HTML/JSON) su contrasto, contorni e aree che si toccano davvero; simulazione della visione dei colori; adiacenze.
- **Web e condivisione:** pacchetto web, design token (JSON, CSS, SLD, MapLibre, GPL), stili QML per ruolo, controllo di uno stile già pubblicato; palette nello Style Manager di QGIS e repository per il team.
- **Crea:** nuova palette con contrasto e visione dei colori in tempo reale, modifica, importazione dei token del tuo ente.

## Colorare le aree confinanti (mappe qualitative)

![Aree confinanti: i distretti di Vienna, nessuna coppia di vicini con lo stesso colore](docs/images/it/studio_neighbours.png)

Selezionando un **layer poligonale** compare **Colora le aree confinanti**: ogni area riceve un colore della palette diverso da quello delle aree vicine.
- **Applica** crea un nuovo layer, salvato come GeoPackage accanto al progetto. I dati di partenza non cambiano.
- **Ripristina** rimuove il nuovo layer e chiede se conservare o eliminare il file.
- **In batch:** lo stesso motore è in *Processing › EnviroStyle › Cartografia*.

**Rispetto a QGIS.** L'algoritmo nativo **Topological coloring** assegna *indici* di colore diversi a poligoni adiacenti. EnviroStyle aggiunge:
- colori reali da palette curate;
- una scelta che massimizza la distanza percettiva (Oklab) tra vicini;
- una **verifica indicativa** con protanopia, deuteranopia e tritanopia simulate. Non è una validazione clinica.

**Mappe di valori protette.** Prima di ricolorare, EnviroStyle controlla se i colori del layer rappresentano un valore: rischio, pericolosità, temperatura, inquinanti, densità, quote, classi R1-R4, "alto/medio/basso".
- **Mappa quantitativa:** l'azione è bloccata, in *Tutta la mappa* il layer resta invariato e Processing si ferma.
- **Caso incerto:** serve una conferma esplicita, anche in Processing.
- **Senza stile:** il controllo vale anche per gli elementi selezionati e per i file aperti senza il loro stile, perché guarda anche i valori dei campi.
- **AI locale facoltativa (Lab):** può solo rendere il giudizio più prudente.

## Alto contrasto, condivisione, WebGIS

- **Alto contrasto:** ogni palette ha una variante con contorni ad almeno 3:1 su sfondo e riempimento.
- **Accessibility Passport:** valuta le coppie di colori che si toccano davvero sulla mappa. È un controllo preliminare, non una certificazione.
- **Condivisione:** Style Manager, XML, QML, repository QGIS Resource Sharing, design token (JSON, CSS, SLD, MapLibre, GPL), importazione dei token dell'ente, controllo di deriva di uno stile SLD o MapLibre già pubblicato. Il plugin Resource Sharing dichiara oggi compatibilità solo con QGIS 3.x: su QGIS 4 questa modalità **non è verificata**, quindi usa il file di stile XML.

## Finitura cartografica

Attive per impostazione e disattivabili: bordi sottili di 0,1 mm sugli edifici; stile per scala (spessori di strade e simboli che seguono la scala, bordi degli edifici da 1:20.000, impronte degli edifici visibili da 1:75.000).

## Palette e provenienza

Il pacchetto pubblico contiene **dodici palette originali** (verifica completa in `docs/PALETTE_AUDIT.md`), calcolate con regole Oklch dichiarate in `scripts/design_original_palettes.py` e validate automaticamente. Le palette con provenienza o diritti non confermati non vengono pubblicate: vedi `docs/PALETTE_PROVENANCE.md`.

## Progetto di esempio

`sample_data/envirostyle_demo.qgs` è una città completamente sintetica con quartieri, uso del suolo, fiume, strade e rischio idraulico R1-R4. In QGIS il modo più rapido è *Plugin › EnviroStyle › Apri mappa di esempio…*: apre una copia nuova, quindi la demo inclusa non viene mai modificata.

## Privacy

Funziona offline e in locale. Le funzioni Lab sono spente per default:
- AI locale con Ollama su `127.0.0.1`, da installare a parte;
- catalogo online.

Tutte le connessioni passano dallo stack di rete di QGIS.

## Autore

Alessio Lerede · alessioleredework@gmail.com · GPL-3.0-or-later

EnviroStyle è gratuito. Se ti fa risparmiare tempo puoi [offrirmi un caffè con PayPal](https://paypal.me/alessiolerede): anche 1 € aiuta a mandarlo avanti.

### Lingua del plugin

EnviroStyle segue automaticamente la lingua di QGIS: sono incluse **English, Italiano, Français, Español, Deutsch e Português**; per le altre lingue di QGIS l'interfaccia è in inglese. Per sceglierla indipendentemente da QGIS apri **⚙ Impostazioni → Language / Lingua / Langue / Idioma / Sprache** nello Studio, oppure **Automatic (QGIS)**. La finestra viene aggiornata senza cambiare gli stili già applicati. Tutto funziona offline.
