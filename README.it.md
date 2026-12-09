# EnviroStyle Studio

**Mappe QGIS dall'aspetto professionale in pochi minuti, in sicurezza e offline, con Prima/Dopo e annullamento.**

> **Novità 1.0.4:** *EnviroStyle › Apri mappa di esempio* carica con un clic una città dimostrativa sintetica, per provare tutte le funzioni senza i tuoi dati.
>
> **Novità 1.0.3:** **Layer Doctor** per la qualità dei dati con correzioni guidate · **Symbol Studio** per punti, linee e poligoni con suggerimenti, libreria e pack condivisibili · **armonizzazione dell'intera mappa con un clic** · **legende** native (PNG/SVG/PDF o legenda editabile nel Print Layout) · esportazione **QML/SLD** per GeoServer.

Palette cartografiche per QGIS: colora le aree confinanti in base alla distanza percettiva, lascia intatte le mappe di valori e condividi la stessa palette tra QGIS, GeoServer e web.

QGIS 3.34 o successivi, compresi 3.44 (ultima LTR della serie 3.x) e 4.x · Windows, Linux, macOS · italiano e inglese · GPL-3.0-or-later · [English](README.md)

![EnviroStyle Studio sul progetto di esempio](docs/images/demo_whole_map.png)

## Come si usa

Apri **Plugin › EnviroStyle › EnviroStyle Studio**. In alto scegli **Questo layer** o **Tutta la mappa**, poi parti in uno di tre modi:

- **Descrivi**: scrivi cosa rappresenta la mappa e premi *Genera* per avere tre proposte.
- **Scegli una palette**: dieci palette originali, filtrate per settore. Ogni miniatura è disegnata **sulla tua mappa**.
- **Da foto**: i colori vengono estratti da un'immagine sul tuo computer, senza caricamenti online.

Guarda l'anteprima, attiva *Mostra originale* per il confronto Prima/Dopo, poi premi **Applica**. **Ripristina** annulla l'ultima modifica.

Sotto l'anteprima le tessere tengono in vista le altre funzioni:
- **Verifica:** Accessibilità, Visione colori, Adiacenze.
- **Condividi:** In QGIS, Al team, Per il web.
- **Crea:** Nuova palette, Modifica, Da token.

Tutto il resto è in **Tutte le funzioni**.

## Colorare le aree confinanti (mappe qualitative)

Selezionando un **layer poligonale** compare **Colora le aree confinanti**: ogni area riceve un colore della palette diverso da quello delle aree vicine.
- **Applica** crea un nuovo layer, salvato come GeoPackage accanto al progetto. I dati di partenza non cambiano.
- **Ripristina** rimuove il nuovo layer e chiede se conservare o eliminare il file.
- **Tutte le funzioni › File generati da EnviroStyle** elenca i file creati e permette di eliminarli.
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

Il pacchetto pubblico contiene **dieci palette originali** (verifica completa in `docs/PALETTE_AUDIT.md`), calcolate con regole Oklch dichiarate in `scripts/design_original_palettes.py` e validate automaticamente. Le palette con provenienza o diritti non confermati non vengono pubblicate: vedi `docs/PALETTE_PROVENANCE.md`.

## Progetto di esempio

`sample_data/envirostyle_demo.qgs` è una città completamente sintetica con quartieri, uso del suolo, fiume, strade e rischio idraulico R1-R4. In QGIS il modo più rapido è *Plugin › EnviroStyle › Apri mappa di esempio…*: apre una copia nuova, quindi la demo inclusa non viene mai modificata.

## Privacy

Funziona offline e in locale. Le funzioni Lab sono spente per default:
- AI locale con Ollama su `127.0.0.1`, da installare a parte;
- catalogo online.

Tutte le connessioni passano dallo stack di rete di QGIS.

## Autore

Alessio Lerede · alessioleredework@gmail.com · GPL-3.0-or-later

### Lingua del plugin

EnviroStyle segue automaticamente la lingua di QGIS: sono incluse **English, Italiano, Français, Español, Deutsch e Português**; per le altre lingue di QGIS l'interfaccia è in inglese. Per sceglierla indipendentemente da QGIS apri **⚙ Impostazioni → Language / Lingua / Langue / Idioma / Sprache** nello Studio, oppure **Automatic (QGIS)**. La finestra viene aggiornata senza cambiare gli stili già applicati. Tutto funziona offline.
