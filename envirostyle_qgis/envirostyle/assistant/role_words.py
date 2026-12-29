"""What the names of layers talk about, in the six languages of the plugin.

Theme -> beginnings of words. The Assistant reads the themes found in a name as one more hint, next to its
words and word pieces, and learns how far to trust it; the training scripts use the same lists to throw away
titles whose automatic label is not supported by any word.
"""
from __future__ import annotations

import re
import unicodedata


_HUMPS = re.compile(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]{2})')
_YEAR = re.compile(r'(?<=[a-z]{4})(?=\d)')          # edifici2024, strade2


def norm(text):
    text = _HUMPS.sub(' ', str(text)[:300])         # ODDMSeccionesCensales, WFD_LakeWaterBodies
    text = unicodedata.normalize('NFKD', text.replace('ß', 'ss')).encode('ascii', 'ignore').decode('ascii')
    return _YEAR.sub(' ', re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip())


# Beginnings of words; the long ones also inside a word, for German compounds and file names without spaces.
ROLE_WORDS = {
    'water': (r'fium*|torrent|lagh*|lago|canal|idrogr|idric|acqu[ae]|acque|sorgent|river|lake|stream|waterbod|watercourse|waterway|wetland'
              r'|catchment|hydro|pond|reservoir|bach|see|seen|fluss|flusse|kanal|eau|eaux|cours d|lac|lacs|etang|riviere|bassin'
              r'|rio|rios|embalse|lagun|agua|humedal|cuenca|albufeir|ribeir|bacia|pluvial|coast|coste|costier|litoral|mare|sea|meer|mer|zone umide|zones humides|zonas humidas|humedal|water!|waters!|wasser!|cauces?!|mass?es? d ?eau|plans d eau|regenruckhalt|ruckhaltebeck',
              r'gewasser|massesdeau|massedeau|waterbod|groundwaterbod|canauxet|wasserlauf|wasserflach|einzugsgebiet|hidrogr|hydrograph|idrograf|fliess|reticoloidro'),
    'green': (r'parchi!|parc|park|parks|bosc*|forest|verd|giardin|veget|garden|wood|woodland|tree|green|grass|meadow|wald|wiese|park'
              r'|garten|foret|forets|bois|boise|jardin|vert|verts|prairie|haie|bosque|parque|arbol|florest|jardim|mata|habitat|biotop|alber|aree protette|aree natural|areas? natural|espaces? naturel|natura 2000|nature reserve|protected area|riserv|grun!|grune|schutzgebiet|geschutzte gebiet|areas? protegid|espacios? (?:naturales )?protegid|masas? arbol',
              r'grunflach|grunanlag|waldflach|waldgebiet|naturschutz|landschaftsschutz|walder|kleingart|espacesvert|areeverdi|zonasverdes|parkanlag|parcjardin|parcsjardins|mfe50'),
    'built': (r'edific|fabbric|edilizi|immobil|unita volumetr|building|house|housing|dwelling|footprint|bauwerk|haus|bati|batis|batiment|immeuble'
              r'|construcc|construction|edificad|construid|predio|settlement|baudenkmal|denkmal|patrimonio immobil|patrimonio archite|patrimonio monument|patrimoni immobil|bienes inmueb|patrimonio imovel|beni immobil|beni architett|monument|hauser|maisons',
              r'gebaude|hausumring|batiment|edificio|buildings|baudenkm'),
    'roads': (r'strad|viar*|viabil|via|vie|road|street|highway|motorway|strasse|strassen|weg|wege|route|routes|routier|rue|rues|voirie|voie|voies|troncon'
              r'|autorout|chaussee|carretera|calle|calles|callejero|viales|vial|autopista|estrada|arruament|rua|ruas|rodovi|gehsteig|carreteras|street|transporte?!|verkehrsnetz|aree di circolaz|vias? pecuari|intersection|routier',
              r'strassennetz|grafostrad|reteviar|roadnetwork|bundesstr|kreisstr|landesstr|radwander|strassenabschn|verkehrsweg|redeviar|redviar|archistrad'),
    'rail': (r'ferrov|ferroviar|rail|railway|bahn|bahnen|schien|tram|tramway|tranvi|metro!|metros!|metropolitana|metropolitane|ferrocarril|ferre|ferrees|gleis|trains?!|subway'
             r'|electrico|eletrico|comboio|cercanias|lgv|transilien|sncf|ratp|rfi|gare|gares|fer stazion|trasporto su ferro|ffcc',
             r'eisenbahn|strassenbahn|stadtbahn|bahnstreck|railway|ferroviari|schienennetz|ubahn|sbahn|ferrocarril'),
    'poi': (r'scuol|farmac|ospedal|fermat|muse*|bibliotec|defibrill|parchegg|fontan|colonnin|impianti sport|school|hospital|pharmac|stop|stops|librar'
            r'|playground|parking|car park|toilet|charging|schule|schulen|apothek|krankenh|haltestell|kita|kindertages|biblioth|spielpl|parkpl|ladestat'
            r'|ecole|hopit|hopital|pharmac|arret|musee|aire de jeux|aires de jeux|borne|equipement|college|lycee|creche|escuel|colegio|parada|aparcam|centro de salud'
            r'|centros de salud|escola|hospita|paragem|paragens|parque infantil|parques infantis|poste|bureau de vote|bureaux de vote|hotel|restaur|asil[io]!|nido!|nidi!|horte?!|kindergart|nurser|wi ?fi!|hotspot|health cent|centres? de sante|centros? de saude|clinic|ambulator'
            r'|punti d[i ]*interesse|points? of interest|puntos de interes|pois?!|recarga|spiel!|sportanlag|sports? facilit|sports? cent|instalaciones deportiv|equipamient|toilett|wc!|camping|campegg|post offic|uffici postal|negozi!|shops?!|bancomat|centro?s? serv|stationnement|estacionament|stalli!|sosta disabil|irve!|einrichtung|urgencias!|cowork|desfibrilh|pmr!|wohnmobilpark|toilettes?!|lekplats|parqueadero',
            r'haltestelle|krankenhaus|krankenhaus|spielplatz|spielplatze|parkplatz|ladesaul|defibrill|grundschul|feuerwehr|bibliotec|parquesinfant|impiantisport|parcheggi|farmaci|centrosdeport|instalacionesdeport|stationnement|kinderspiel|bibliothe'),
    'boundary': (r'confin|limiti|circoscriz|quartier|municipi!|municipios!|municipalit|terminos municip|comuni!|province!|provinces!|provincias!|provinzen|regioni!|regions!|regionen!|sezioni|zone statistic|unita amministr|boundar|district|ward|neighbo|census|municipalit'
                 r'|county|counties|administrative unit|stadtteil|stadtbezirk|ortsteil|bezirke?!|landkreise!|gemeinden!|grenze|grenzen|wahlbezirk|quartiers|communes!|perimetr'
                 r'|cantons?!|cantoni!|arrondissements!|iris|limite|limites|contour|contours|barrio|barrios|distrito|seccion|secciones|termino municipal|terminos municipales'
                 r'|bairro|concelho|freguesia|unidades administrativas|nuts|administrative limit|administrative division|administrative bound|stadtgebiet|statistische bezirk|perimetro urban|lineas? limite|condados?!',
                 r'verwaltungsgrenz|gemeindegrenz|limitiammin|adminbound|stadtviertel|ortsteil|sezionicensiment|sezionidicensiment|seccionescensal|perimetrourban|lineaslimite'),
    'other': (r'geolog|litolog|sismic|suol*|ortofot|orthophot|orthoimage|dtm|dem|dsm|dgm|elevation|terreno digitale|modello digitale|fognar|acquedott|illumina'
              r'|elettrodott|catastal|particell|curve di livello|soil|borehole|sewer|power line|contour line|parcel|archaeol|archeol|mining|mine|bohr|flurstuck'
              r'|hohenlin|strom|windkraft|pedolog|assainiss|courbes|eolien|parcelle|parcela|saneam|alumbrad|street light|beleuchtung|eclairage|farolas?!|photovolt|fotovolt|curvas de nivel|solos|suelos|modele numerique|topogra|satell|lidar',
              r'bodenkart|gelandemodell|orthophoto|ortofoto|luftbild|flurstuck|windenergie'),
}
PART_ROLE = {'trees': 'green', 'cycle': 'roads', 'foot': 'roads'}
PART_WORDS = {
    'trees': (r'alber|tree|trees|baum|baume|arbre|arbres|arbol|arboles|arbolad|arvore|arvores|arvored', r'baumkatast|strassenbaum|streettree|alberature|arbolado'),
    'cycle': (r'cicl*|cycl*|bike*|bici*|velo|velos|radweg|radrout|radverk|radnetz|fahrrad', r'ciclabil|cyclable|cycleway|radweg|radverkehr|fahrrad|bikelane'),
    'foot': (r'pedon|pedestr|foot|footpath|walk|walking|walkway|sentier|sentiers|marciap|percorsi a piedi|escursion|trail|trails|pavement|sidewalk|fussw|fussg|wander|gehweg'
             r'|pieton|pietonn|randonn|trottoir|peaton|sender|acera|aceras|pedonal|pedonais|percurso', r'fussweg|wanderweg|gehweg|fussgang|footpath|sentieri|pietonne|peatonal'),
    'barrier': (r'barrier|ostacol|inaccess|obstac|peba|non access|step free|barrierefr|accessibilit|accesibilid|barrera|barreira|handicap|pmr|rollstuhl|wheelchair|disabil',
                r'barrierefrei|barrierearch|accessibil'),
    'potential': (r'dismess|trasformaz|rigeneraz|riqualific|brownfield|vacant|derelict|development site|opportunity|brach|baulucke|entwicklungsfl|bauland|friche|friches'
                  r'|foncier|urbaniser|solares vac|urbanizable|regenerac|reabilitac|potenzial|potential|potentiel|lotti liberi|expansion',
                  r'brownfield|brachflach|baulucken|areedismess|friches|rigenerazione|trasformazione'),
}

# measured values and statistics: a map of numbers, whatever they are about
MEASURE_WORDS = {
    'measure': (r'rumor|acustic|bruit|sonor|larm|noise|ruido|precipitaz|piogg|rainfall|precipitat|niederschlag|pluvio|precipitac|temperatur|clima|climate|meteo|weather'
                r'|qualita dell aria|air quality|luftqual|qualite de l air|calidad del aire|qualidade do ar|emission|emissio|emision|concentraz|concentrat|pollut|inquin'
                r'|densita|density|dichte|densite|densidad|densidade|popolaz|population|bevolker|einwohner|poblacion|populac|habitants|abitanti|reddito|income|revenu'
                r'|risch|risk|risiko|risque|riesgo|risco|pericol|hazard|gefahr|alea|vulnerab|suscett|pendenz|slope|livello|pegel|wasserstand|messstell|counts|comptage'
                r'|statisti|beschaftig|tasso|rate|taux|tasa|taxa|indice|index|consum|consommation|verbrauch|no2|pm10|pm2|ozon|radon|ndvi|lden|lnight',
                r'bevolkerungsdichte|einwohnerdichte|larmkart|luftqualitat|niederschlag|isofon|immission'),
    # tables about people, services and money: "families by district" is not a map of districts
    'count': (r'famigli|familles?!|families|households?|haushalt|hauptwohn|residenti!|residents|nati!|morti!|deaths|births|geburt|naissance|nascite|deces|matrimoni|iscri[tz]|immigra|stranier'
              r'|elezion|election|wahl!|wahlen!|gemeinderatsw|bundestagsw|landtagsw|landratsw|voti!|votes|voters|eleccion|eleicoes|ballottagg|referendum|prestiti|prets!|loans|presenze|visitator|besucher|viajeros|passagier'
              r'|incident|accident|unfall|unfalle|acidente|violazion|sanzion|reati!|crimes?!|kriminal|delit|issues|segnalazion|contribut|subvention|subvencion|contratt|contratos|contrats|vertrag|bilanc|budget'
              r'|voranschlag|spese!|spesa!|personale!|dipendent|staff!|mitarbeiter|unemploy|disoccup|arbeitslos|sgb|chomage|chomeur|lavoro|occupat|pendolar|studenti!|students|alunni|schuler|eleves|alumnos|alunos'
              r'|sales!|vendite|vendas|ventas|imprese|entreprises|unternehmen|empresas|n o!|number of|numero d[ie]|anzahl|nombre d|no of|paper|censiment|bevolkerungs|beneficiar|censo de|farmaceuticos|poblacio|superficies?!|proporca|proporci|anteil|porcentaj|percentual|percentage|pourcentag|extensao|extension (?:tot|de)|admission|inpatient|discharge|internament|employment|prestamo|visitas!|tourismus|turistic[hi]|horarios?!|orari[o]?!|licen[cs]es!|certificac|sterbefall|lebendgeb|geburten|wanderungen!|wanderungsentw|precios?!|prices?!|stop times|demanda|floored area|financial|movimenti e|programas? d|guia d|inventario florest',
              r'gemeinderatswahl|kommunalwahl|statistiche'),
}

# what a whole map is for: the words of a trade
GOAL_WORDS = {
    'healthcare': (r'ospedal|farmac|sanit|salut|asl|ats|ambulator|medic|soccors|clinic|consultor|defibrill|rsa|epidemi|malatt|ricover|hospital|health|pharmac|doctor|dentist'
                   r'|care home|nursing|ambulance|surger|surgeries|covid|disease|mortalit|krankenh|klinik|apothek|arzt|arzte|gesund|pflege|rettung|notaufnahme|hopital|hopitaux|sante'
                   r'|medecin|soins|ehpad|urgences|salud|sanitari|ambulanc|urgencia|urgencias|saude|hospita|vaccin|impfzent|over65|anziani|elderly',
                   r'krankenhaus|prontosoccorso|hopital|healthcare|gesundheit'),
    'mobility': (r'fermat|bus|autobus|parchegg|ztl|traffic|mobilit|trasport|ciclabil|cicl*|stazion|metro|tram|ferrov|sosta|autostaz|gtfs|stop|stops|parking|transport|transit|bike|cycle'
                 r'|station|stations|subway|railway|commut|charging|haltestell|verkehr|parkpl|radweg|radnetz|bahn|bahnhof|bahnhofe|nahverkehr|arret|stationnement|cyclable|velo|gare|gares'
                 r'|circulation|trafic|deplacement|parada|aparcam|estacion|ciclist|carril|trafico|movilid|paragem|paragens|estacionam|ciclovia|autocarro|mobilidade|transporte|comboio|isocron|isochron',
                 r'bushaltestelle|bikeshare|carsharing|haltestelle|parcheggi|verkehrszahl'),
    'urban_planning': (r'prg|pgt|puc|pug|zonizz|zone omogen|urbanist|vincol|lotti|lotto|particell|catast|edific|fabbric|isolat|trasformaz|dismess|rigeneraz|standard|zoning|land use|landuse'
                       r'|planning|parcel|building|development|listed|conservation area|plot|plots|bebauung|flurstuck|gebaud|haus|hausumring|baublock|nutzung|baulucke|brach|plu|plui|zonage'
                       r'|parcelle|batiment|bati|emplacement|friche|friches|cadastr|urbanism|urbanizable|parcela|manzana|solar|solares|edificio|pdm|lote|lotes|edificad|reabilitac|quartier|barrio|bairro',
                       r'pianoregolatore|bebauungsplan|flachennutzung|buildingfootprint|urbanistic'),
    'environment': (r'natura 2000|natura2000|sic|zps|habitat|protett|riserv|biodiv|ecolog|bosc*|forest|zone umide|bacin|sorgent|fium*|torrent|lagh*|agricol|suolo agric|protected|reserve|wetland'
                    r'|peat|catchment|woodland|river|species|soil|naturschutz|moor|moore|wald|biotop|bach|bache|gewasser|einzugsgeb|foret|forets|zones humides|haie|haies|bassin|cours d eau|mare|mares'
                    r'|humedal|cauce|cauces|embalse|bosque|especies|ribeira|floresta|montado|bacia|especial|vegetaz|vegetat|prati|prato|meadow|inquin|pollut|erosion|fauna|flora',
                    r'naturschutzgebiet|areeprotette|zonasumidas|habitat|corridoiecolog'),
}


_GREEN = r'(?:green|verdi|verde|verdes|vert|verte|verts|vertes|grun|grune|gruner|grunen|gruen|gruene)'
_COLOUR = re.compile(rf'\b{_GREEN}\b')
# "verde urbano", "aree verdi", "trame verte", "green corridor": here the word is the subject, not a colour
_GREENERY = re.compile(rf'^verde (?!(?:line|metro|tram|bus)\b)\w|\b(?:are[ae]s?|spazi\w*|zon[ae]s?|espac\w*|espaci\w*|corrid\w*|tram[ae]s?|cintur\w*|coulees?|infra\w*|ret[ei] ecolog\w*) {_GREEN}\b'
                       rf'|\b{_GREEN} (?:are|spac|corridor|infra|belt|wall|roof|strip|hedge)')


def subject_name(name, geometry):
    """The name without "green" when it is the colour of a line or of its stops ("BRT Green", "Linea verde").

    Every other name, and every polygon, comes back as it is."""
    if geometry not in ('line', 'point'):
        return name
    text = norm(name)
    if not _COLOUR.search(text) or _GREENERY.search(text):
        return name
    return ' '.join(_COLOUR.sub(' ', text).split()) or name


def _compiled(table):
    """A beginning must start a word: up to four letters it must be nearly the whole word ("rio", not "riordino"),
    unless it ends with *; with ! it is the whole word. The long pieces may be anywhere, also with the spaces taken away."""
    out = {}
    for label, (starts, inside) in table.items():
        parts = [w[:-1] if w.endswith('*') else w[:-1] + r'\b' if w.endswith('!') else w + (r'\w?\b' if len(w) <= 4 else '')
                 for w in starts.split('|')]
        out[label] = re.compile(r'\b(?:' + '|'.join(parts) + ')'), re.compile(inside)
    return out


ROLES, PARTS, MEASURES = _compiled(ROLE_WORDS), _compiled(PART_WORDS), _compiled(MEASURE_WORDS)
GOALS = _compiled(GOAL_WORDS)


def themes(text, table=None):
    """The themes a title or a file name speaks of."""
    t = norm(text)
    joined = t.replace(' ', '')
    found = {label for label, (starts, inside) in (table or ROLES).items() if starts.search(t) or inside.search(joined)}
    if table is None:              # a cycle path is a way, a row of trees is green
        found |= {role for part, role in PART_ROLE.items() if PARTS[part][0].search(t) or PARTS[part][1].search(joined)}
    return found
