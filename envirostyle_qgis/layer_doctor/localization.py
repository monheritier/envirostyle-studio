"""Text for the guided Layer Doctor panel. No dependency on online translation."""

from ..i18n import active_language
from ..i18n_langs import EXTRA, catalog


def label(italian, english):
    lang = active_language()
    if lang == 'it':
        return italian
    if lang in EXTRA:
        return catalog(lang).get(italian) or english
    return english


def issue_text(issue):
    """Present deterministic findings in Italian or English, keeping source data intact.

    This is deliberately separate from the rule engine and JSON reports.
    """
    if active_language() != 'it':
        return issue.title, issue.explanation, issue.guidance

    e = issue.evidence or {}
    rule = issue.rule
    titles = {
        'BROKEN_LAYER': 'Sorgente dati non disponibile',
        'EMPTY_LAYER': 'Layer senza elementi',
        'MISSING_CRS': 'Sistema di riferimento mancante o non valido',
        'REQUIRED_FIELD_NULL': 'Campo obbligatorio senza valore',
        'DUPLICATE_ROW': 'Attributi identici tra elementi',
        'EMPTY_GEOMETRY': 'Geometria mancante o vuota',
        'INVALID_GEOMETRY': 'Geometria non valida',
        'EXACT_DUPLICATE_GEOMETRY': 'Geometrie identiche',
        'ZERO_LENGTH_LINE': 'Linea di lunghezza nulla',
        'PARTIAL_SCAN': 'Scansione parziale',
        'HIGH_NULL_RATE': 'Molti valori mancanti',
        'OPTIONAL_FIELDS_MISSING': 'Campi facoltativi parzialmente vuoti',
        'DISTANCE_CHECK_SKIPPED': 'Controllo distanze non disponibile',
        'LINE_TERMINAL_GAP': 'Possibile interruzione tra due linee',
        'NEARBY_POINTS': 'Punti potenzialmente duplicati',
        'GAP_CHECK_SKIPPED': 'Ricerca gap tra poligoni non eseguita',
        'POLYGON_ENCLOSED_GAP': 'Possibile gap racchiuso tra poligoni',
        'RASTER_NO_BANDS': 'Raster senza bande leggibili',
        'RASTER_SAMPLE_SKIPPED': 'Controllo pixel non disponibile',
        'RASTER_INTERNAL_NODATA': 'Possibile lacuna NoData interna',
        'RASTER_READ_FAILED': 'Impossibile leggere l’anteprima raster',
        'UNSUPPORTED_LAYER_TYPE': 'Controlli specifici non disponibili',
        'SCAN_FAILED': 'Scansione non completata',
    }
    details = {
        'BROKEN_LAYER': ('QGIS non riesce a leggere questo layer.', 'Controlla manualmente percorso, permessi o connessione al servizio.'),
        'EMPTY_LAYER': ('Nessun elemento restituito dal provider.', 'Controlla se il layer vuoto è previsto o se sono applicati filtri sui dati.'),
        'MISSING_CRS': ('Il layer non ha un CRS valido.', 'Recupera il CRS originale dai metadati: non assegnarlo a intuito.'),
        'REQUIRED_FIELD_NULL': (f"Nel campo obbligatorio '{e.get('field','?')}' mancano {e.get('nulls','?')} valori su {e.get('sampled','?')} elementi analizzati.", 'Verifica i valori corretti dalla fonte; usa «Correggi valori…» solo dopo averne controllato l’anteprima.'),
        'DUPLICATE_ROW': ('Due record hanno gli stessi attributi, ma possono avere geometrie diverse.', 'Confronta gli identificativi e il significato dei dati prima di eliminare un record.'),
        'EMPTY_GEOMETRY': ('Un elemento non dispone di una geometria spaziale utilizzabile.', 'Controlla gli attributi e verifica se per questo elemento sia prevista una geometria.'),
        'INVALID_GEOMETRY': ('La geometria non supera il controllo di validità GEOS.', 'Localizza l’elemento e usa Controlla validità di QGIS; correggi eventualmente su una copia dei dati.'),
        'EXACT_DUPLICATE_GEOMETRY': ('Due record hanno geometrie identiche a livello binario. Può essere intenzionale.', 'Confronta identificativi e attributi prima di considerare una rimozione.'),
        'ZERO_LENGTH_LINE': ('Una linea ha lunghezza nulla nel sistema di coordinate originale.', 'Controlla i vertici e la fonte prima di correggere la geometria manualmente.'),
        'PARTIAL_SCAN': (f"Analizzati {e.get('sampled_features','?')} elementi; il dataset non è stato validato interamente.", 'Aumenta il limite di elementi oppure controlla una porzione territoriale più piccola.'),
        'HIGH_NULL_RATE': (f"Il campo '{e.get('field','?')}' presenta {e.get('nulls','?')} valori nulli su {e.get('sampled','?')} elementi analizzati.", 'Verifica se il campo è effettivamente obbligatorio: un valore vuoto può essere legittimo.'),
        'OPTIONAL_FIELDS_MISSING': ("{} campi facoltativi contengono valori nulli: {}. Questi NON sono errori certi.".format(len(e.get('fields', [])), ', '.join("{} ({}/{})".format(f.get('field','?'), f.get('nulls','?'), f.get('sampled','?')) for f in e.get('fields', [])[:15])), 'Scegli un campo, confronta i valori con la fonte e usa «Correggi valori…» per prepararne la modifica con anteprima e conferma. Nessun dato verrà inventato.'),
        'DISTANCE_CHECK_SKIPPED': ('Non è stato possibile scegliere una proiezione metrica locale affidabile.', 'Verifica il CRS e limita l’analisi a un’area geografica meno estesa.'),
        'LINE_TERMINAL_GAP': (f"Due estremità di segmenti sono a {e.get('distance_m','?')} m di distanza e orientate verso il possibile collegamento. Potrebbero però essere terminazioni legittime.", 'Confronta con dati di riferimento e contesto. Se i segmenti devono unirsi, applica manualmente lo snapping con tolleranza adeguata. La linea tratteggiata è soltanto illustrativa.'),
        'NEARBY_POINTS': (f"Due punti distano circa {e.get('distance_m','?')} m. La vicinanza potrebbe essere intenzionale.", 'Confronta ID, date e attributi prima di considerarli duplicati.'),
        'GAP_CHECK_SKIPPED': ('Questa versione analizza i gap interni solo su gruppi di massimo 400 poligoni.', 'Filtra una porzione locale del layer e ripeti. Non ogni spazio libero è un errore.'),
        'POLYGON_ENCLOSED_GAP': (f"Nel mosaico dei poligoni compare un’area interna di circa {e.get('area_m2','?')} m². Potrebbe essere una zona esclusa intenzionalmente.", 'Verifica destinazione d’uso e copertura attesa. Se manca un poligono, correggi su una copia mediante gli strumenti di editing di QGIS.'),
        'RASTER_NO_BANDS': ('Non sono state trovate bande raster leggibili.', 'Controlla formato, sorgente e provider del raster.'),
        'RASTER_SAMPLE_SKIPPED': ('Il controllo NoData è disponibile soltanto per file raster locali supportati da GDAL.', 'Controlla la sorgente originale per i raster remoti o virtuali.'),
        'RASTER_INTERNAL_NODATA': (f"Una zona NoData interna di {e.get('overview_cells','?')} celle compare nella griglia di anteprima; non è una validazione pixel per pixel.", 'Controlla maschera NoData e copertura di acquisizione. Evita interpolazioni automatiche.'),
        'RASTER_READ_FAILED': ('Non è stato possibile campionare il raster.', 'Verifica i metadati e la disponibilità del provider raster.'),
        'UNSUPPORTED_LAYER_TYPE': ('Per questo tipo di layer sono disponibili soltanto controlli generali di sorgente e CRS.', 'Usa gli strumenti specialistici QGIS per i controlli di qualità.'),
        'SCAN_FAILED': ('Un errore ha impedito il completamento della scansione su questo layer.', 'Prova su un layer più piccolo e consulta i log di QGIS.'),
    }
    return titles.get(rule, issue.title), *details.get(rule, (issue.explanation, issue.guidance))
