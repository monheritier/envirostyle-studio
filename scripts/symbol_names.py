"""How the layers of each Symbol Studio sign are called, in the six languages of the plugin.

Written by hand for this project. concept -> (geometry -> symbol, names). A concept has no geometry: "frane" is a
landslide whether the layer holds points or areas, and the geometry chooses the sign afterwards.

The first names of every list are also the words searched in the open-data catalogues (harvest_symbols.py).
Between names: '|'. A name found inside a real title gives the title its label (label_of).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'envirostyle_qgis'))
from envirostyle.assistant.role_words import MEASURES, norm, themes  # noqa: E402

P, L, A = 'point', 'line', 'polygon'
CONCEPTS = {
    # services and town
    'monitoring': ({P: 'monitoring'}, 'stazioni di monitoraggio|monitoring stations|Messstationen|stations de mesure|estaciones de medición|estações de monitorização|centraline aria|sensori|stazioni meteo|weather stations|pluviometri|rain gauges|idrometri|piezometri|air quality stations|Luftmessstationen|Pegel|stations météo|sensors|estaciones meteorológicas|réseau de surveillance|monitoring network|rete di monitoraggio|redes de vigilancia|Messnetz|rede de monitorização'),
    'hospital': ({P: 'hospital'}, 'ospedali|hospitals|Krankenhäuser|hôpitaux|hospitales|hospitais|presidi sanitari|case della salute|clinics|Kliniken|centres de santé|centros de salud|centros de saúde|pronto soccorso|health centres|urgences|servicios de urgencias|serviços de urgência|centri di salute'),
    'tree': ({P: 'tree'}, 'alberi|street trees|Baumkataster|arbres|arbolado|árvores|alberature stradali|censimento alberi|tree inventory|Bäume|arbres d’alignement|alberi monumentali|arbolado viario|veteran trees|Naturdenkmal Bäume'),
    'barrier': ({P: 'barrier'}, 'barriere architettoniche|accessibility barriers|Barrieren|obstacles accessibilité|barreras arquitectónicas|barreiras arquitetónicas|punti non accessibili|ostacoli marciapiede|steps and kerbs'),
    'school': ({P: 'school'}, 'scuole|schools|Schulen|écoles|colegios|escolas|asili nido|scuole primarie|kindergartens|Kitas|Grundschulen|collèges et lycées|centros educativos|crèches|universities|scuole dell’infanzia|nidi d’infanzia'),
    'parking': ({P: 'parking'}, 'parcheggi|car parks|Parkplätze|parkings|aparcamientos|parques de estacionamento|stalli di sosta|parking lots|Parkhäuser|aires de stationnement|aparcamientos públicos|parcometri|park and ride'),
    'stop': ({P: 'stop'}, 'fermate autobus|bus stops|Haltestellen|arrêts de bus|paradas de autobús|paragens de autocarro|fermate tpl|fermate tram|tram stops|gtfs stops|Bushaltestellen|points d’arrêt|paradas'),
    'station': ({P: 'station'}, 'stazioni ferroviarie|railway stations|Bahnhöfe|gares|estaciones de tren|estações ferroviárias|stazioni metro|metro stations|train stations|U-Bahnhöfe|stations de métro|estaciones de metro'),
    'monument': ({P: 'monument'}, 'monumenti|monuments|Denkmäler|monuments historiques|monumentos|monumentos nacionais|musei|museums|Museen|musées|museos|beni culturali|listed buildings|Baudenkmale|luoghi della cultura|bienes de interés cultural|patrimonio arquitectónico|statue|statues|statuen|estatuas|estátuas|sculptures'),
    'spring_well': ({P: 'spring_well'}, 'pozzi|springs and wells|Brunnen und Quellen|puits et sources|pozos y manantiales|poços e nascentes|sorgenti|wells|springs|Quellen|captages d’eau|manantiales|pozzi idropotabili|water wells|Trinkwasserbrunnen|furos de água|captaciones'),
    'watercourse': ({L: 'watercourse'}, 'fiumi|rivers|Fließgewässer|cours d’eau|ríos|rios|reticolo idrografico|torrenti|streams|Bäche|ruisseaux|arroyos|ribeiras|rete idrografica|watercourses|red hidrográfica|rede hidrográfica|aste fluviali'),
    'lake': ({A: 'lake'}, 'laghi|lakes|Seen|plans d’eau|lagos|albufeiras|specchi d’acqua|reservoirs|Stauseen|étangs|embalses|waterbodies|ponds|invasi|stehende Gewässer|lagunas'),
    'lake_road': ({}, ''),
    # roads and transport
    'road': ({L: 'road'}, 'strade|roads|Straßen|routes|carreteras|estradas|rete stradale|grafo stradale|road network|Straßennetz|réseau routier|red viaria|rede viária|viabilità|street network|toponomastica stradale|callejero'),
    'motorway': ({L: 'motorway'}, 'autostrade|motorways|Autobahnen|autoroutes|autopistas|autoestradas|rete autostradale|freeways|tratte autostradali|highways motorway'),
    'trunk_road': ({L: 'trunk_road'}, 'strade statali|trunk roads|Bundesstraßen|routes nationales|carreteras nacionales|estradas nacionais|superstrade|tangenziali|A roads|expressways|autovías|itinerários principais'),
    'secondary_road': ({L: 'secondary_road'}, 'strade provinciali|secondary roads|Landesstraßen|routes départementales|carreteras provinciales|estradas municipais|Kreisstraßen|B roads|strade regionali|carreteras comarcales|carreteras autonómicas'),
    'local_road': ({L: 'local_road'}, 'strade comunali|local roads|Gemeindestraßen|voies communales|calles|arruamentos|strade urbane|residential streets|viabilità locale|strade di quartiere|minor roads|calles municipales|ruas|Straßenverzeichnis Gemeinde|vie comunali|rues'),
    'dirt_road': ({L: 'dirt_road'}, 'strade forestali|forest roads|Forstwege|chemins ruraux|caminos rurales|caminhos rurais|strade bianche|strade sterrate|Feldwege|Wirtschaftswege|pistes forestières|pistas forestales|unpaved tracks|strade vicinali|farm tracks|chemins agricoles|viabilità forestale'),
    'railway': ({L: 'railway'}, 'ferrovie|railways|Eisenbahnstrecken|voies ferrées|ferrocarriles|ferrovias|rete ferroviaria|railway lines|Schienennetz|réseau ferré|red ferroviaria|rede ferroviária|binari|railway tracks|linee ferroviarie|Bahnstrecken'),
    'tram': ({L: 'tram'}, 'linee tranviarie|tramways|Straßenbahnlinien|lignes de tramway|líneas de tranvía|linhas de elétrico|rete tram|tram lines|light rail lines|Straßenbahnnetz|metrotranvia|red de tranvías'),
    'metro': ({L: 'metro'}, 'linee metropolitane|metro lines|U-Bahn-Linien|lignes de métro|líneas de metro|linhas de metro|metropolitana|subway lines|U-Bahn Netz|réseau métro|red de metro|underground lines'),
    'bus_line': ({L: 'bus_line'}, 'linee autobus|bus routes|Buslinien|lignes de bus|líneas de autobús|carreiras de autocarros|percorsi bus|bus lines|rete bus|réseau de bus|tpl percorsi|recorridos de autobuses|BRT corridors|corsie preferenziali|bus lanes'),
    'ferry': ({L: 'ferry'}, 'linee traghetti|ferry routes|Fährverbindungen|lignes de ferry|rutas de ferry|rotas de ferry|collegamenti marittimi|ferry lines|Fährlinien|liaisons maritimes|traghetti|líneas marítimas'),
    'trail': ({L: 'trail'}, 'sentieri|hiking trails|Wanderwege|sentiers de randonnée|senderos|percursos pedestres|rete escursionistica|footpaths|cammini|chemins de randonnée|walking trails|GR routes|senderismo|itinerari escursionistici|public rights of way|Winterwanderwege|rutas de senderismo|sendas|rutas|caminos|Wanderrouten|promenades balisées'),
    'pedestrian': ({L: 'pedestrian'}, 'percorsi pedonali|pedestrian network|Fußwege|chemins piétons|aceras|passeios|marciapiedi|sidewalks|Gehwege|trottoirs|itinerarios peatonales|pavements|rete pedonale'),
    'cycleway': ({L: 'cycleway'}, 'piste ciclabili|cycle paths|Radwege|pistes cyclables|carriles bici|ciclovias|ciclovie|cycle network|Radverkehrsnetz|itinéraires cyclables|vías ciclistas|bike lanes|voies vertes|rede ciclável|aménagements cyclables|vías verdes|voies vertes|ecopistas|greenway cycling'),
    # networks and land
    'water_network': ({L: 'water_network'}, 'rete idrica|water supply network|Kanalnetz|réseau d’assainissement|red de saneamiento|rede de saneamento|acquedotti|fognature|sewer network|Wasserleitungen|réseau d’eau potable|red de abastecimiento|collettori fognari|water mains|Trinkwassernetz|alcantarillado|stormwater drains'),
    'power_line': ({L: 'power_line'}, 'elettrodotti|power lines|Hochspannungsleitungen|lignes électriques|líneas eléctricas|linhas elétricas|linee alta tensione|electricity transmission lines|Stromnetz|réseau électrique|tendidos eléctricos|rete elettrica|overhead lines|medium voltage network'),
    'contour': ({L: 'contour'}, 'curve di livello|contour lines|Höhenlinien|courbes de niveau|curvas de nivel|curvas de nível|isoipse|contours 10m|Isohypsen|contour 25 m|altimetria curve|elevation contours'),
    'infrastructure': ({P: 'infrastructure'}, 'infrastrutture puntuali|infrastructure sites|Infrastrukturanlagen|ouvrages|infraestructuras|infraestruturas|impianti tecnologici|cabine elettriche|substations|Umspannwerke|depuratori|treatment plants|antenne|telecom masts|postes électriques|subestaciones'),
    'boundary': ({L: 'boundary'}, 'confini comunali|administrative boundaries|Gemeindegrenzen|limites communales|límites municipales|limites administrativos|limiti amministrativi|confini|borders|Verwaltungsgrenzen|limites administratives|lindes'),
    'residential': ({A: 'residential'}, 'edifici|buildings|Gebäude|bâtiments|edificios|edifícios|edificato|building footprints|Hausumringe|bâti|fabbricati|urban areas|Siedlungsflächen|zones urbaines|núcleos urbanos|unità volumetriche|centri abitati|núcleos de población|aglomerados|built-up areas|zones bâties'),
    'parcel': ({A: 'parcel'}, 'particelle catastali|cadastral parcels|Flurstücke|parcelles cadastrales|parcelas catastrales|parcelas cadastrais|catasto terreni|land parcels|ALKIS Flurstücke|parcelle|mappali|fogli catastali|lotti|plots|Grundstücke|solares y parcelas'),
    'future_park': ({A: 'future_park'}, 'aree dismesse|brownfield land|Brachflächen|friches|suelos vacantes|terrenos expectantes|aree di trasformazione|potential green areas|Potenzialflächen Grün|friches industrielles|aree di rigenerazione|vacant lots'),
    'future_housing': ({A: 'future_housing'}, 'aree edificabili|housing sites|Wohnbauflächen|zones à urbaniser|suelo urbanizable|áreas urbanizáveis|lotti edificabili|housing land|Baulücken|nuove abitazioni|housing allocations|development plots|ambiti residenziali di espansione'),
    'vegetation': ({A: 'vegetation'}, 'boschi|woodland|Wald|forêts|bosques|florestas|aree boscate|forests|Waldflächen|carta forestale|massifs forestiers|masas forestales|povoamentos florestais|copertura vegetale|vegetation cover|aree verdi|green spaces|Grünflächen|espaces verts|zonas verdes'),
    'protected': ({A: 'protected'}, 'aree protette|protected areas|Naturschutzgebiete|espaces protégés|espacios protegidos|áreas protegidas|parchi nazionali|Natura 2000|riserve naturali|nature reserves|Landschaftsschutzgebiete|parcs naturels régionaux|zps|zsc|SSSI|ZNIEFF|LIC ZEPA|national parks|FFH-Gebiete|réserves naturelles|parques naturales|parchi naturali|parcs naturels|reservas de la biosfera|réserves de biosphère|biosphere reserves|riserve della biosfera'),
    'risk': ({A: 'risk'}, 'rischio idrogeologico|hazard zones|Gefahrenzonen|zones de risques|zonas de riesgo|zonas de risco|pericolosità|risk areas|Gefahrenkarte|plan de prévention des risques|aree a rischio|pericolosità sismica|aléa|peligrosidad|carta del rischio|PPR|hazard map'),
    # geology
    'fault': ({L: 'fault'}, 'faglie|geological faults|Verwerfungen|failles géologiques|fallas geológicas|falhas geológicas|faglie attive|active faults|tettonica|Störungen Geologie|lineamenti tettonici|fault lines|failles|estructuras tectónicas|faglie capaci'),
    'normal_fault': ({L: 'normal_fault'}, 'faglie dirette|normal faults|Abschiebungen|failles normales|fallas normales|falhas normais|faglie estensionali|extensional faults|faglie normali'),
    'thrust': ({L: 'thrust'}, 'sovrascorrimenti|thrust faults|Überschiebungen|chevauchements|cabalgamientos|cavalgamentos|faglie inverse|reverse faults|fronti di accavallamento|thrusts|Aufschiebungen|accavallamenti'),
    'dextral_fault': ({L: 'dextral_fault'}, 'faglie trascorrenti destre|dextral strike-slip faults|dextrale Seitenverschiebungen|décrochements dextres|fallas dextrales|desligamentos direitos|right-lateral faults|trascorrenti destre'),
    'sinistral_fault': ({L: 'sinistral_fault'}, 'faglie trascorrenti sinistre|sinistral strike-slip faults|sinistrale Seitenverschiebungen|décrochements sénestres|fallas sinistrales|desligamentos esquerdos|left-lateral faults|trascorrenti sinistre'),
    'inferred_fault': ({L: 'inferred_fault'}, 'faglie presunte|inferred faults|vermutete Verwerfungen|failles supposées|fallas supuestas|falhas prováveis|faglie sepolte|concealed faults|faglie incerte|buried faults|failles masquées'),
    'section_trace': ({L: 'section_trace'}, 'tracce di sezione|cross section lines|Profilspuren|traces de coupe|trazas de corte|traços de corte|sezioni geologiche tracce|section traces|Schnittlinien|linee di sezione|geological section lines|ubicazione sezioni'),
    'scarp': ({L: 'scarp'}, 'orli di terrazzo|scarps|Geländekanten|escarpements|escarpes|escarpas|scarpate|orli di scarpata|nicchie di distacco|landslide scarps|Böschungskanten|talus|corone di frana|cigli di scarpata|terrace edges|taludes'),
    'bedding': ({P: 'bedding'}, 'giaciture|strike and dip|Schichtlagerung|pendages|buzamientos|atitudes das camadas|misure strutturali|bedding measurements|structural measurements|mesures structurales|dati strutturali|orientation measurements|Fallzeichen'),
    'borehole': ({P: 'borehole'}, 'sondaggi geognostici|boreholes|Bohrungen|forages|sondeos geológicos|sondagens geológicas|carotaggi|drill holes|Bohrpunkte|sondages|indagini geognostiche|penetrometrie|CPT tests|Bohrdatenbank|banque du sous-sol|perforazioni|borehole records'),
    'landslide': ({P: 'landslide_point', A: 'landslide_area'}, 'frane|landslides|Rutschungen|glissements de terrain|deslizamientos|deslizamentos|IFFI|inventario frane|landslide inventory|mouvements de terrain|dissesti|Hangrutschungen|movimientos de ladera|movimentos de vertente|corpi di frana|mass movements|smottamenti|colate detritiche|debris flows|movimientos de ladera|movimentos de vertente|versanti in dissesto|dissesti|mouvements de terrain|slope instability'),
    # water and flood
    'levee': ({L: 'levee'}, 'argini|levees|Deiche|digues|diques|motas y diques|rilevati arginali|flood embankments|Hochwasserschutzdeiche|ouvrages de protection inondation|flood defences|arginature|endiguements|difese spondali'),
    'flow': ({L: 'flow'}, 'direzione di deflusso|flow direction|Fließrichtung|sens d’écoulement|dirección de flujo|direção do escoamento|verso di scorrimento|flow paths|Abflusswege|axes de ruissellement|linee di flusso|groundwater flow lines|overland flow'),
    'canal': ({L: 'canal'}, 'canali irrigui|irrigation canals|Bewässerungskanäle|canaux d’irrigation|canales de riego|canais de rega|canali di bonifica|rete irrigua|drainage ditches|Entwässerungsgräben|fossés|acequias|rogge|valas de drenagem|canales y acequias|scoline'),
    'flood_area': ({A: 'flood_area'}, 'aree allagabili|flood zones|Überschwemmungsgebiete|zones inondables|zonas inundables|zonas inundáveis|aree esondabili|floodplain|flood extent|Hochwassergefahrenflächen|fasce fluviali|allagamenti|TRI inondation|llanuras de inundación|alluvioni PGRA|HQ100|áreas inundadas|perimetro alluvione|strategic flood risk zones|flood zone 3'),
    'burnt_area': ({A: 'burnt_area'}, 'aree percorse dal fuoco|burnt areas|Waldbrandflächen|zones incendiées|áreas quemadas|áreas ardidas|incendi boschivi|wildfires|feux de forêt|incendios forestales|incêndios florestais|fire perimeters|catasto incendi|burn scars|perímetros de incendios'),
    # civil protection
    'assembly': ({P: 'assembly_point', A: 'assembly_zone'}, 'aree di attesa|emergency assembly points|Sammelplätze|points de rassemblement|puntos de encuentro|pontos de encontro|punti di raccolta|muster points|Notfalltreffpunkte|aree di attesa popolazione|assembly areas|pc aree attesa'),
    'camp': ({P: 'camp', A: 'camp_zone'}, 'aree di accoglienza|emergency shelters|Notunterkünfte|centres d’hébergement d’urgence|albergues de emergencia|zonas de acolhimento|tendopoli|aree di ricovero|refugee camps|campi di accoglienza|aree ricovero popolazione|abri d’urgence|evacuation shelters|pc aree accoglienza'),
    'staging': ({P: 'staging_point', A: 'staging_zone'}, 'aree di ammassamento|emergency staging areas|Bereitstellungsräume|zones de regroupement des secours|áreas de concentración de medios|zonas de concentração de meios|ammassamento soccorritori|ammassamento risorse|staging areas|points de transit secours'),
    'gate': ({P: 'gate'}, 'cancelli protezione civile|roadblocks|Straßensperrungen|points de barrage|controles de acceso|barragens de estrada|cancelli|posti di blocco|road closures points|checkpoints|varchi di accesso emergenza'),
    'hydrant': ({P: 'hydrant'}, 'idranti|fire hydrants|Hydranten|bornes incendie|hidrantes|bocas de incêndio|punti acqua antincendio|poteaux incendie|Löschwasserentnahmestellen|points d’eau incendie|water points fire|bocas de riego|PEI SDIS|hidrantes contra incendios'),
    'evacuation': ({L: 'evacuation'}, 'vie di fuga|evacuation routes|Fluchtwege|itinéraires d’évacuation|rutas de evacuación|percursos de evacuação|percorsi di evacuazione|escape routes|viabilità di emergenza|Evakuierungsrouten|vías de evacuación|tsunami evacuation routes'),
    # farms
    'arable': ({A: 'arable'}, 'seminativi|arable land|Ackerland|terres arables|tierras arables|terras aráveis|campi seminativi|cereali|crop fields|Ackerflächen|cultures annuelles|cultivos herbáceos|winter wheat|maize fields|culturas anuais|grandes cultures'),
    'vineyard': ({A: 'vineyard'}, 'vigneti|vineyards|Weinberge|vignobles|viñedos|vinhas|vigneti DOC|Rebflächen|parcelles viticoles|denominazioni vino|aires viticoles|Weinbaulagen|viñedo|regiões vinícolas|vigne|wine growing areas'),
    'olive_grove': ({A: 'olive_grove'}, 'oliveti|olive groves|Olivenhaine|oliveraies|olivares|olivais|uliveti|olive trees|olivar|plantations d’oliviers|DOP olio aree|olival'),
    'orchard': ({A: 'orchard'}, 'frutteti|orchards|Obstwiesen|vergers|frutales|pomares|agrumeti|Streuobstwiesen|fruit trees|noccioleti|citrus groves|traditional orchards|almendros|castagneti da frutto|Obstplantagen|cítricos|mandorleti'),
    'rice_field': ({A: 'rice_field'}, 'risaie|rice fields|Reisfelder|rizières|arrozales|arrozais|paddy fields|riso superfici|rice paddies|cámaras de arroz'),
    'pasture': ({A: 'pasture'}, 'pascoli|pastures|Grünland|prairies permanentes|pastizales|pastagens|prati stabili|grasslands|Weiden|prati da sfalcio|estives|dehesas|hay meadows|Mähwiesen|malghe pascolo|permanent grassland|alpages|praderas'),
    'greenhouse': ({A: 'greenhouse'}, 'serre|greenhouses|Gewächshäuser|serres agricoles|invernaderos|estufas agrícolas|colture protette|polytunnels|glasshouses|tunnel agricoli|serres maraîchères'),
    'irrigated_area': ({A: 'irrigated_area'}, 'aree irrigue|irrigated areas|Bewässerungsflächen|périmètres irrigués|zonas regables|perímetros de rega|comprensori irrigui|irrigation districts|zonas de regadío|surfaces irriguées|consorzi irrigui|regadíos|aproveitamentos hidroagrícolas'),
    'farmland': ({A: 'farmland'}, 'aree agricole|farmland|landwirtschaftliche Flächen|parcelles agricoles|zonas agrícolas|áreas agrícolas|campi coltivati|registre parcellaire graphique|agricultural land|Feldblöcke|crop map|colture|LPIS|suolo agricolo|cultivos|SIGPAC|cropland|RPG'),
    'hedgerow': ({L: 'hedgerow'}, 'siepi e filari|hedgerows|Hecken|haies|setos vivos|sebes vivas|filari|tree rows|Feldhecken|linéaire de haies|siepi campestri|windbreaks|bocage|Knicks|frangivento'),
    'dry_wall': ({L: 'dry_wall'}, 'muretti a secco|dry stone walls|Trockenmauern|murets en pierre sèche|muros de piedra seca|muros de pedra seca|terrazzamenti|terrace walls|muri a secco|terrasses agricoles|bancales|socalcos'),
    'farm': ({P: 'farm'}, 'aziende agricole|farms|Bauernhöfe|exploitations agricoles|explotaciones agrarias|explorações agrícolas|agriturismi|masserie|cascine|farmsteads|Hofstellen|sièges d’exploitation|fermes|quintas|granjas agrícolas|farm shops|fattorie|fattorie didattiche|granjas|quintas pedagógicas|fermes'),
    'livestock': ({P: 'livestock'}, 'allevamenti|livestock farms|Tierhaltungsanlagen|élevages|explotaciones ganaderas|explorações pecuárias|allevamenti zootecnici|stalle|poultry farms|Viehbetriebe|bâtiments d’élevage|granjas porcinas|suinicolture|cattle farms|allevamenti avicoli|capi bovini aziende'),
    'beehive': ({P: 'beehive'}, 'apiari|beehives|Bienenstände|ruchers|colmenas|apiários|alveari|apiaries|Bienenstöcke|apicoltura|colmenares|postazioni apistiche|emplacements de ruches'),
    # archaeology
    'arch': ({P: 'arch_site', A: 'arch_area'}, 'siti archeologici|archaeological sites|Bodendenkmäler|sites archéologiques|yacimientos arqueológicos|sítios arqueológicos|aree archeologiche|scheduled monuments|archäologische Fundstellen|zones de présomption archéologique|vincolo archeologico|nuraghi|MOSI|carta archeologica|patrimonio arqueológico|entités archéologiques'),
    'dig': ({P: 'arch_site', A: 'dig_area'}, 'aree di scavo|excavation areas|Grabungsflächen|zones de fouille|áreas de excavación arqueológica|áreas de escavação|saggi di scavo|trenches|fouilles archéologiques|trincee esplorative|saggi archeologici|test pits|Grabungen|sondages archéologiques|trial trenches'),
    'finds': ({P: 'arch_find', A: 'sherd_area'}, 'reperti archeologici|archaeological finds|archäologische Funde|mobilier archéologique|hallazgos arqueológicos|achados arqueológicos|frammenti fittili|pottery scatters|Streufunde|ritrovamenti|sherd scatter|finds spots|area di materiale mobile|coin finds|metal detecting finds|ceramica superficie'),
    'burial': ({P: 'burial', A: 'burial_area'}, 'necropoli|burial mounds|Gräberfelder|nécropoles|necrópolis|necrópoles|tombe|Grabhügel|tumuli|barrows|sepolture|tombs|sépultures|Hügelgräber|graves|tumulus|sepolcreti|cista burials'),
    'ancient_settlement': ({P: 'ancient_settlement'}, 'insediamenti antichi|ancient settlements|vorgeschichtliche Siedlungen|habitats anciens|poblados antiguos|povoados antigos|abitati preistorici|deserted medieval villages|ville romane|roman villas|villages désertés|castros|terramare|villae|villages médiévaux'),
    'megalith': ({P: 'megalith'}, 'dolmen e menhir|megaliths|Megalithgräber|mégalithes|dólmenes|antas e menires|standing stones|menhir|stone circles|Hünengräber|alignements mégalithiques|dolmens|tombe dei giganti|statue stele'),
    'ancient_fort': ({P: 'ancient_fort'}, 'castellieri|hillforts|Burgwälle|oppida|castros fortificados|fortificazioni antiche|roman forts|Wallanlagen|enceintes fortifiées|castra|cinte fortificate|Römerkastelle|éperons barrés|Ringwälle|Burgställe'),
    'masonry': ({L: 'old_wall', A: 'masonry'}, 'strutture murarie|masonry walls|Mauerreste|murs antiques|estructuras murarias|estruturas murárias|murature|wall remains|muri antichi|stone foundations|usm|Mauerwerk|maçonneries|muri romani|cinta muraria antica'),
    'hypothesis': ({L: 'hypothesis'}, 'ipotesi ricostruttive|hypothetical structures|Rekonstruktionslinien|hypothèses de restitution|reconstrucción hipotética|reconstituição hipotética|strutture ipotetiche|conjectural walls|ricostruzione planimetrica|restitution hypothétique|reconstructed plan'),
    'ancient_road': ({L: 'ancient_road'}, 'viabilità antica|roman roads|Römerstraßen|voies romaines|calzadas romanas|vias romanas|strade romane|tracciati viari antichi|ancient routes|Altstraßen|voies antiques|caminos históricos|via Appia tracciato|centuriazione|historische Wege|vías pecuarias antiguas|holloways'),
    'dig_cut': ({L: 'dig_cut'}, 'tagli archeologici|archaeological cuts|Grabungsbefunde Gruben|creusements|cortes arqueológicos|unidades negativas|unità stratigrafiche negative|pit edges|usn|ditch cuts|fossa tagli|Grubenränder|limiti di taglio'),
    'dig_limit': ({L: 'dig_limit'}, 'limiti di scavo|limits of excavation|Grabungsgrenzen|limites de fouille|límites de excavación|limites de escavação|perimetro di scavo|trench outline|LOE|Schnittgrenzen|emprise de fouille|bordo scavo'),
    # ecology
    'fauna': ({P: 'fauna_sighting'}, 'osservazioni faunistiche|wildlife observations|Tierbeobachtungen|observations de faune|avistamientos de fauna|observações de fauna|segnalazioni di specie|species records|Artenfunde|données naturalistes|bird sightings|avifauna|lupo segnalazioni|bat records|Fledermausnachweise|observations oiseaux|mammal records|anfibi e rettili'),
    'flora': ({P: 'flora_station'}, 'flora protetta|rare plants|seltene Pflanzen|flore patrimoniale|flora amenazada|flora ameaçada|stazioni di orchidee|plant records|Pflanzenfunde|stations botaniques|specie floristiche|orchid sites|flore protégée|rilievi floristici|botanical records|localidades de flora'),
    'nest': ({P: 'nest'}, 'siti di nidificazione|nesting sites|Brutplätze|sites de nidification|zonas de nidificación|locais de nidificação|nidi di rapaci|bird nests|Horste|nids de cigognes|nidi di cicogna|swift nests|Storchennester|colonie riproduttive|seabird colonies|colonias de cría|Horststandorte|aires de rapaces'),
    'invasive': ({P: 'invasive'}, 'specie aliene invasive|invasive species|invasive Arten|espèces exotiques envahissantes|especies exóticas invasoras|espécies invasoras|specie alloctone|japanese knotweed|Neophyten|ambroisie signalements|ailanto|giant hogweed|vespa velutina|Riesenbärenklau|frelon asiatique|avispa asiática|zanzara tigre|jussie'),
    'wildlife_crossing': ({P: 'wildlife_crossing'}, 'attraversamenti faunistici|wildlife crossings|Wildbrücken|passages à faune|pasos de fauna|passagens para fauna|ecodotti|green bridges|Grünbrücken|sottopassi per anfibi|amphibian tunnels|écoducs|ecoductos|Krötentunnel|crapauducs|toad crossings'),
    'camera_trap': ({P: 'camera_trap'}, 'fototrappole|camera traps|Wildkameras|pièges photographiques|cámaras trampa|armadilhas fotográficas|fototrappolaggio|trail cameras|Fotofallen|fototrampeo|camera trap stations'),
    'eco_corridor': ({L: 'eco_corridor'}, 'corridoi ecologici|ecological corridors|Biotopverbundachsen|corridors écologiques|corredores ecológicos|corredores verdes|corridoi faunistici|wildlife corridors|Wildtierkorridore|trame verte et bleue|connessioni ecologiche|habitat connectivity|continuités écologiques|conectividad ecológica|Wanderkorridore'),
    'fauna_barrier': ({L: 'fauna_barrier'}, 'barriere per la fauna|wildlife fences|Wildschutzzäune|clôtures faune|vallados cinegéticos|vedações para fauna|recinzioni faunistiche|amphibian fences|Amphibienschutzzäune|barriere anfibi|obstacles à la continuité|deer fences|Krötenzäune|barreras para la fauna|obstacles aux continuités'),
    'transect': ({L: 'transect'}, 'transetti|survey transects|Transekte|transects|transectos|transectos de amostragem|percorsi di censimento|line transects|Begehungsrouten|butterfly transects|Tagfalter Transekte|recorridos de muestreo|itinéraires échantillons|bird count routes'),
    'core_area': ({A: 'core_area'}, 'aree nucleo|core areas|Kernflächen Biotopverbund|réservoirs de biodiversité|áreas núcleo|áreas nucleares|nodi della rete ecologica|biodiversity core areas|Kernzonen|gangli|cœurs de nature|Kernlebensräume|hábitats núcleo'),
    'buffer_zone': ({A: 'buffer_zone'}, 'fasce tampone|buffer zones|Pufferzonen|zones tampons|zonas de amortiguación|zonas tampão|zona cuscinetto|area contigua|Gewässerrandstreifen|riparian buffers|bandes enherbées|zonas periféricas de protección|buffer strips|fasce di rispetto fluviale vegetate'),
    'stepping_stone': ({A: 'stepping_stone'}, 'stepping stones|isole di biodiversità|Trittsteinbiotope|pas japonais écologiques|puntos de paso ecológicos|isole ecologiche di passaggio naturale|stepping stone habitats|Trittsteine|îlots de biodiversité|enclaves de biodiversidad|elementi puntuali rete ecologica'),
    'habitat': ({A: 'habitat_area'}, 'habitat|habitats|Biotope|habitats naturels|hábitats de interés comunitario|habitats naturais|carta degli habitat|priority habitats|Biotopkartierung|FFH-Lebensraumtypen|habitat 6210|Annex I habitats|geschützte Biotope|cartographie des habitats|carta della natura|EUNIS habitats|Lebensraumtypen'),
    'dune': ({A: 'dune'}, 'dune costiere|coastal dunes|Küstendünen|dunes littorales|dunas costeras|dunas costeiras|cordoni dunali|sand dunes|Dünen|massifs dunaires|sistemas dunares|dune embrionali|cordões dunares|dune mobili'),
    # sea
    'buoy': ({P: 'buoy_special'}, 'boe|buoys|Bojen|bouées|boyas|boias|segnalamenti marittimi|sea marks|Seezeichen|balisage maritime|balizamiento|aids to navigation|Tonnen|ayudas a la navegación|assinalamento marítimo|bouées jaunes|boe di delimitazione|bathing buoys|boe balneazione'),
    'buoy_port': ({P: 'buoy_port'}, 'boe laterali sinistre|port lateral buoys|Backbordtonnen|bouées bâbord|boyas de babor|boias de bombordo|laterale rossa|port hand marks|red can buoys|Backbord Fahrwassertonnen'),
    'buoy_starboard': ({P: 'buoy_starboard'}, 'boe laterali dritte|starboard lateral buoys|Steuerbordtonnen|bouées tribord|boyas de estribor|boias de estibordo|laterale verde|starboard hand marks|green conical buoys'),
    'buoy_north': ({P: 'buoy_north'}, 'boe cardinali nord|north cardinal buoys|Kardinaltonnen Nord|bouées cardinales nord|boyas cardinales norte|boias cardinais norte|north cardinal marks|cardinale nord'),
    'buoy_east': ({P: 'buoy_east'}, 'boe cardinali est|east cardinal buoys|Kardinaltonnen Ost|bouées cardinales est|boyas cardinales este|boias cardinais este|east cardinal marks|cardinale est'),
    'buoy_south': ({P: 'buoy_south'}, 'boe cardinali sud|south cardinal buoys|Kardinaltonnen Süd|bouées cardinales sud|boyas cardinales sur|boias cardinais sul|south cardinal marks|cardinale sud'),
    'buoy_west': ({P: 'buoy_west'}, 'boe cardinali ovest|west cardinal buoys|Kardinaltonnen West|bouées cardinales ouest|boyas cardinales oeste|boias cardinais oeste|west cardinal marks|cardinale ovest'),
    'buoy_danger': ({P: 'buoy_danger'}, 'boe di pericolo isolato|isolated danger marks|Einzelgefahrenzeichen|marques de danger isolé|marcas de peligro aislado|marcas de perigo isolado|isolated danger buoys|pericolo isolato'),
    'buoy_safe': ({P: 'buoy_safe'}, 'boe di acque sicure|safe water marks|Mitte-Fahrwasser-Tonnen|marques d’eaux saines|marcas de aguas navegables|marcas de águas seguras|fairway buoys|safe water buoys|acque sicure'),
    'mooring': ({P: 'mooring'}, 'campi boe|mooring buoys|Ankerbojen|zones de mouillage organisées|fondeos|amarrações|gavitelli di ormeggio|moorings|bouées d’amarrage|boyas de amarre|ormeggi|corps-morts|punti di ormeggio|posti barca|berths|Liegeplätze'),
    'cetacean': ({P: 'cetacean'}, 'cetacei|cetacean sightings|Walsichtungen|observations de cétacés|avistamientos de cetáceos|avistamentos de cetáceos|delfini|whale sightings|dolphin sightings|Schweinswale|harbour porpoise|cétacés|tursiopi|spiaggiamenti cetacei|marine mammal strandings|échouages mammifères marins|ballenas'),
    'sea_turtle': ({P: 'sea_turtle'}, 'nidi di tartaruga|sea turtle nests|Meeresschildkröten|tortues marines|tortugas marinas|tartarugas marinhas|Caretta caretta|turtle nesting beaches|Nester Meeresschildkröten|pontes de tortues|nidos de tortuga|tartarughe spiaggiate'),
    'isobath': ({L: 'isobath'}, 'isobate|depth contours|Tiefenlinien|isobathes|isóbatas|batimétricas|batimetria|bathymetry|bathymetric contours|Tiefenlinien Seen|courbes bathymétriques|curve batimetriche|linee di profondità|curvas batimétricas|lake bathymetry contours|modelos batimétricos|modelli batimetrici|bathymetric models|levés bathymétriques|Bathymetrie|batimetria|bathymetry'),
    'sea_cable': ({L: 'sea_cable'}, 'cavi sottomarini|submarine cables|Seekabel|câbles sous-marins|cables submarinos|cabos submarinos|subsea cables|Unterseekabel|telecom cables emodnet|cavidotti marini|export cable offshore wind|câbles télégraphiques'),
    'sea_pipe': ({L: 'sea_pipe'}, 'condotte sottomarine|submarine pipelines|Offshore-Pipelines|conduites sous-marines|emisarios submarinos|emissários submarinos|subsea pipelines|gasdotti offshore|oil and gas pipelines offshore|sealine|émissaires en mer|gasoductos submarinos|scarichi a mare'),
    'shore_erosion': ({L: 'shore_erosion'}, 'erosione costiera|coastal erosion|Küstenerosion|érosion côtière|erosión costera|erosão costeira|costa in erosione|shoreline retreat|Küstenrückgang|recul du trait de côte|arretramento costa|cliff retreat|retroceso de la costa|recuo da linha de costa'),
    'shore_advance': ({L: 'shore_advance'}, 'avanzamento della costa|shoreline accretion|Küstenzuwachs|accrétion du littoral|avance de la línea de costa|avanço da linha de costa|costa in accrescimento|beach accretion|engraissement des plages|acreción costera|ripascimento'),
    'breakwater': ({L: 'breakwater'}, 'opere di difesa costiera|breakwaters|Buhnen|ouvrages côtiers|espigones|esporões|scogliere frangiflutti|groynes|Wellenbrecher|brise-lames|rompeolas|quebra-mares|pennelli a mare|jetties|coastal defences|épis et digues en mer|moli|sea defence structures|molhes'),
    'sea_lane': ({L: 'sea_lane'}, 'rotte marittime|shipping lanes|Schifffahrtswege|routes maritimes|rutas marítimas|rotas marítimas|canali navigabili|navigation channels|Fahrrinnen|chenaux de navigation|canales de navegación|fairways|traffic separation scheme|corridoi di navigazione|Bundeswasserstraßen|voies navigables|vessel density routes|AIS tracks'),
    'seagrass': ({A: 'seagrass'}, 'posidonia oceanica|seagrass meadows|Seegraswiesen|herbiers de posidonie|praderas de posidonia|pradarias marinhas|praterie di fanerogame|eelgrass beds|zostera|herbiers marins|cymodocea|seagrass beds|fanerógamas marinas|matte morta|saltmarsh and seagrass'),
    'coral': ({A: 'coral'}, 'coralligeno|coral reefs|Korallenriffe|récifs coralliens|arrecifes de coral|recifes de coral|biocostruzioni marine|cold water corals|barriere coralline|coraux|coral cover|maërl|corales de aguas frías|gorgonie|jardins de coral'),
    'sand_bottom': ({A: 'sand_bottom'}, 'fondali sabbiosi|sandy seabed|Sandboden Meer|fonds sableux|fondos arenosos|fundos arenosos|sabbie fini ben calibrate|sandbanks|Sandbänke|bancs de sable|bancos de arena|sabbie relitte|sublittoral sand|depositi sabbiosi marini'),
    'mud_bottom': ({A: 'mud_bottom'}, 'fondali fangosi|muddy seabed|Schlickflächen|fonds vaseux|fondos fangosos|fundos lodosos|fanghi terrigeni|mudflats|Wattflächen|vasières|sublittoral mud|velme|marismas de fango|estran vaseux|intertidal mudflats|barene e velme'),
    'gravel_bottom': ({A: 'gravel_bottom'}, 'fondali ghiaiosi|gravel seabed|Kiesgrund|fonds graveleux|fondos de grava|fundos de cascalho|sedimenti grossolani|coarse sediment|galets et graviers marins|ghiaie marine|sublittoral coarse sediment|detritico costiero|marine aggregates|granulats marins'),
    'rock_bottom': ({A: 'rock_bottom'}, 'fondali rocciosi|rocky reefs|Felsriffe|fonds rocheux|fondos rocosos|fundos rochosos|substrato duro|rocky seabed|affioramenti rocciosi marini|infralittoral rock|roches infralittorales|secche|reef habitats|circalittoral rock|Steinriffe|bajos rocosos'),
    'aquaculture': ({A: 'aquaculture'}, 'impianti di acquacoltura|aquaculture sites|Aquakulturanlagen|concessions aquacoles|instalaciones acuícolas|estabelecimentos aquícolas|mitilicoltura|fish farms|shellfish farms|Muschelbänke Kultur|parcs à huîtres|bateas|allevamenti ittici|viveros de moluscos|cadastre conchylicole|vongolare|mussel farms|maricoltura|aquaculture leases'),
    'no_anchor': ({A: 'no_anchor'}, 'divieti di ancoraggio|anchoring prohibited areas|Ankerverbotszonen|zones d’interdiction de mouillage|zonas de prohibición de fondeo|zonas de proibição de fundear|divieto di ormeggio|no anchor zones|zone interdette alla navigazione|prohibited anchorage|mouillage interdit|restricted areas marine|fondeo prohibido'),
    # town planning
    'photo_point': ({P: 'photo_point'}, 'coni visivi|photo points|Fotostandorte|points de vue photographiques|conos visuales|pontos fotográficos|punti di ripresa fotografica|geotagged photos|punti fotografici|view cones|Fotopunkte|coni ottici'),
    'building_site': ({P: 'building_site'}, 'cantieri|construction sites|Baustellen|chantiers|obras en curso|estaleiros|cantieri stradali|roadworks|obras en la vía pública|travaux de voirie|cantieri edili|obras em curso|building sites'),
    'plan_limit': ({L: 'plan_limit'}, 'perimetro del piano|plan boundaries|Geltungsbereich Bebauungsplan|périmètre du PLU|ámbito del plan|limite do plano|limiti di piano|Geltungsbereiche|local plan boundary|emprise du PLU|perimetri dei piani'),
    'building_line': ({L: 'building_line'}, 'allineamenti obbligatori|compulsory building lines|Baulinien|alignements obligatoires|alineaciones oficiales|alinhamentos obrigatórios|build to lines|allineamenti edilizi|alineaciones de edificación'),
    'building_limit': ({L: 'building_limit'}, 'limiti di edificabilità|building setback lines|Baugrenzen|marges de recul des constructions|límites de edificación|limites de edificação|linee di arretramento|fili edilizi|building limit lines|líneas de edificación'),
    'planned_road': ({L: 'planned_road'}, 'strade di progetto|planned roads|geplante Straßen|projets routiers|carreteras proyectadas|estradas projetadas|viabilità di progetto|proposed roads|voirie projetée|Straßenplanung|road proposals|viario previsto|nuova viabilità'),
    'view_axis': ({L: 'view_axis'}, 'assi visuali|protected views|Sichtachsen|axes visuels|ejes visuales|eixos visuais|view corridors|strategic views|assi prospettici|cônes de vue|sight lines|vistas protegidas'),
    'active_front': ({L: 'active_front'}, 'fronti commerciali|shopping frontages|aktive Erdgeschosszonen|linéaires commerciaux|ejes comerciales|frentes comerciais|active frontages|primary shopping frontage|linéaires de diversité commerciale|retail frontages|assi commerciali|Geschäftsstraßen'),
    'green_link': ({L: 'green_link'}, 'connessioni verdi|green links|Grünverbindungen|liaisons vertes|corredores verdes urbanos|cintura verde|Grünzüge|greenways|coulées vertes|anillo verde|raggi verdi|regionale Grünzüge'),
    'historic_centre': ({A: 'historic_centre'}, 'centri storici|conservation areas|Altstadt|centres historiques|cascos históricos|centros históricos|nuclei di antica formazione|Denkmalbereiche|historic centres|sites patrimoniaux remarquables|Erhaltungssatzung|conjunto histórico|nuclei storici|secteurs sauvegardés'),
    'public_services': ({A: 'public_services'}, 'attrezzature pubbliche|public facilities|Gemeinbedarfsflächen|équipements publics|equipamientos públicos|equipamentos coletivos|servizi pubblici|standard urbanistici|equipamientos municipales|community facilities|öffentliche Einrichtungen|aree a servizi|dotaciones públicas'),
    'productive_area': ({A: 'productive_area'}, 'aree industriali|industrial estates|Gewerbegebiete|zones d’activités économiques|polígonos industriales|zonas industriais|insediamenti produttivi|employment land|Industriegebiete|zones industrielles|aree produttive|suelo industrial|parchi industriali|Gewerbeflächen|business parks|áreas empresariais|espacios productivos|zonas productivas|localizzazione industriale'),
    'commercial_area': ({A: 'commercial_area'}, 'centri commerciali|town centre retail areas|Einkaufszentren|zones commerciales|centros comerciales|centros comerciais|shopping centres|zentrale Versorgungsbereiche|aree commerciali|retail parks|grande distribuzione|centralités commerciales|zonas comerciales'),
    'regeneration': ({A: 'regeneration'}, 'rigenerazione urbana|regeneration areas|Sanierungsgebiete|renouvellement urbain|regeneración urbana|reabilitação urbana|Stadterneuerung|urban renewal areas|áreas de reabilitação urbana|quartiers prioritaires|Stadtumbaugebiete|ambiti di rigenerazione|áreas de rehabilitación|housing renewal areas'),
    'implementing_plan': ({A: 'implementing_plan'}, 'piani attuativi|masterplan areas|Bebauungspläne|zones d’aménagement concerté|planes parciales|planos de pormenor|piani di lottizzazione|vorhabenbezogene Bebauungspläne|piani particolareggiati|ZAC|Bebauungsplan|planes especiales|supplementary planning areas|opportunity areas|plan parcial|piani urbanistici attuativi'),
    'landscape_constraint': ({A: 'landscape_constraint'}, 'vincoli paesaggistici|landscape protection areas|sites classés|paisajes protegidos|paisagens protegidas|beni paesaggistici|sites inscrits|areas of outstanding natural beauty|vincolo paesaggistico|special landscape areas|aree di notevole interesse pubblico|piano paesaggistico'),
    'no_build': ({A: 'no_build'}, 'aree inedificabili|no build zones|Bauverbotszonen|zones inconstructibles|zonas no edificables|zonas non aedificandi|inedificabilità assoluta|zones non aedificandi|Bauverbot|exclusion zones for construction'),
    'respect_area': ({A: 'respect_area'}, 'fasce di rispetto|protection strips|Schutzstreifen|servitudes d’utilité publique|servidumbres|servidões administrativas|rispetto cimiteriale|fascia di rispetto stradale|safeguarding zones|Leitungsschutzstreifen|servitude d’utilité publique|fascia di rispetto|servidumbre|Anbauverbotszonen|perimetri di salvaguardia dei pozzi|périmètres de protection des captages|perímetros de proteção de captações|zone di rispetto dei pozzi|Wasserschutzzonen'),
    # tourism
    'trailhead': ({P: 'trailhead'}, 'inizio sentieri|trailheads|Wandereinstiege|départs de randonnée|inicio de senderos|início de trilhos|punti di partenza escursioni|Wanderparkplätze|points de départ randonnée|trail heads'),
    'stage': ({P: 'stage'}, 'tappe del cammino|pilgrim stages|Etappenorte|étapes d’itinéraire|etapas del camino|etapas do caminho|tappe Via Francigena|etapas Camino de Santiago|haltes jacquaires|posti tappa'),
    'spa': ({P: 'spa'}, 'terme|thermal baths|Thermalbäder|établissements thermaux|balnearios|termas|stabilimenti termali|spa towns|Heilbäder|stations thermales|sorgenti termali|aguas termales|Kurorte|estâncias termais'),
    'winery': ({P: 'winery'}, 'cantine vinicole|wineries|Weingüter|caves vinicoles|bodegas|adegas|enoteche|caveaux de dégustation|Winzer|cantine|wine cellars|caves coopératives'),
    'cable_station': ({P: 'cable_station'}, 'stazioni funivie|cable car stations|Seilbahnstationen|gares de téléphérique|estaciones de teleférico|estações de teleférico|Bergstationen|gondola stations|Talstationen'),
    'canoe_launch': ({P: 'canoe_launch'}, 'imbarchi per canoe|canoe access points|Kanueinstiege|embarcadères canoë|embarcaderos de canoas|embarcadouros de canoas|Wasserwanderrastplätze|canoe launches|kayak launch|Kanuanlegestellen|slipways'),
    'stargazing': ({P: 'stargazing'}, 'osservazione delle stelle|stargazing sites|Sternenpark|observation du ciel nocturne|observación de estrellas|observação de estrelas|astroturismo|dark sky sites|osservatori astronomici|Sternwarten|cielo oscuro|observatoires astronomiques|miradores estelares'),
    'walking_route': ({L: 'walking_route'}, 'cammini storici|long distance paths|Fernwanderwege|chemins de Saint-Jacques|Camino de Santiago|caminhos de Santiago|Via Francigena|national trails|Jakobsweg|chemins de Compostelle|grande randonnée|pilgrim routes|cammino di San Benedetto|itinerari culturali|Pilgerwege|gran recorrido|GR footpaths'),
    'horse_trail': ({L: 'horse_trail'}, 'ippovie|bridleways|Reitwege|itinéraires équestres|rutas ecuestres|percursos equestres|horse riding trails|randonnée équestre|rutas a caballo|chemins équestres|percorsi a cavallo|Reitwegenetz'),
    'wine_route': ({L: 'wine_route'}, 'strade del vino|wine routes|Weinstraßen|routes des vins|rutas del vino|rotas do vinho|strade dei sapori|wine trails|route des vins|Weinwanderwege|itinerari enogastronomici|ruta del vino|strada del vino'),
    'scenic_road': ({L: 'scenic_road'}, 'strade panoramiche|scenic routes|Panoramastraßen|routes panoramiques|carreteras paisajísticas|estradas panorâmicas|scenic roads|routes touristiques|Ferienstraßen|tourist routes|strada panoramica|rutas escénicas'),
    'canoe_route': ({L: 'canoe_route'}, 'percorsi in canoa|canoe trails|Kanurouten|parcours canoë kayak|rutas en kayak|percursos de canoagem|Wasserwanderwege|kayak trails|itinéraires nautiques|sentieri d’acqua|rutas de piragüismo|canoeing routes|blueways|Kanustrecken'),
    'via_ferrata': ({L: 'via_ferrata'}, 'vie ferrate|via ferrata routes|Klettersteige|via ferrata|vías ferratas|vias ferratas|sentieri attrezzati|vie attrezzate|Klettersteig'),
    'ski_run': ({L: 'ski_run'}, 'piste da sci|ski runs|Skipisten|pistes de ski|pistas de esquí|pistas de esqui|ski slopes|pistes de ski alpin|piste sciistiche|Skiabfahrten|downhill ski trails'),
    'nordic_ski': ({L: 'nordic_ski'}, 'piste di sci di fondo|cross country ski trails|Loipen|pistes de ski de fond|pistas de esquí de fondo|pistas de esqui de fundo|Langlaufloipen|ski nordique|nordic ski trails|sci nordico|domaines nordiques'),
    'cableway': ({L: 'cableway'}, 'impianti di risalita|cable cars|Seilbahnen|remontées mécaniques|teleféricos|telesillas|funivie|chairlifts|téléphériques|seggiovie|Skilifte|ski lifts|impianti a fune|teleférico|cableways'),
    'ski_area': ({A: 'ski_area'}, 'comprensori sciistici|ski areas|Skigebiete|domaines skiables|estaciones de esquí|estâncias de esqui|ski resorts|stations de ski|aree sciabili|domaine skiable|dominios esquiables|stazioni sciistiche'),
    'beach_concession': ({A: 'beach_concession'}, 'stabilimenti balneari|beach concessions|Strandbäder|concessions de plage|concesiones de playa|concessões balneares|concessioni demaniali marittime|plages concédées|spiagge attrezzate|chiringuitos|concessioni balneari|apoios de praia'),
    'campsite_area': ({A: 'campsite_area'}, 'campeggi|campsites|Campingplätze|terrains de camping|campings|parques de campismo|villaggi turistici|caravan sites|camping|caravan parks|campamentos turísticos|hôtellerie de plein air|aree di sosta camper|Wohnmobilstellplätze'),
    'tourist_district': ({A: 'tourist_district'}, 'distretti turistici|tourism areas|Tourismusregionen|zones touristiques|zonas turísticas|zonas de turismo|stations classées de tourisme|municipios turísticos|sistemi turistici locali|tourism regions|Tourismusgebiete|destinations touristiques|comuni turistici'),
}
del CONCEPTS['lake_road']
NONE = 'none'
CLASSES = (NONE, *CONCEPTS)

# names that say nothing about a sign, or are about something we have no sign for
WITHOUT = ('layer|nuovo layer|export|output|buffer 100 m|clip|dissolve|griglia|grid|centroids|punti|points|poligoni|polygons|selezione|copia|result|temp|test|sheet1|dati|data|untitled|senza titolo|Ergebnis|Raster|résultat|sin título|rascunho'
           '|area di studio|study area|Untersuchungsgebiet|zone d’étude|área de estudio|área de estudo|area of interest|aoi|bbox|quartieri|neighbourhoods|Stadtteile|quartiers|barrios|bairros|comuni|municipalities|Gemeinden|communes|municipios|municípios'
           '|province|districts|Landkreise|départements|provincias|distritos|sezioni di censimento|census tracts|secciones censales|popolazione|population density|Einwohnerdichte|densité de population|reddito|income|affitti|rent|prezzi|house prices'
           '|farmacie|pharmacies|Apotheken|farmacias|ristoranti|restaurants|hotel|alberghi|Hotels|negozi|shops|cimiteri|cemeteries|Friedhöfe|cimetières|impianti sportivi|sports grounds|Sportplätze|equipements sportifs|biblioteche|libraries|Bibliotheken|bibliothèques'
           '|colonnine di ricarica|charging stations|Ladesäulen|bornes de recharge|fontanelle|defibrillatori|cassonetti|recycling points|toilets|wifi|farolas|street lights|Straßenbeleuchtung|lampioni|panchine|benches'
           '|litologia|geological units|geologische Karte|unité géologique|suoli|soil map|Bodenkarte|pedologia|uso del suolo|land use|Flächennutzung|occupation du sol|usos del suelo|corine land cover|zonizzazione|zoning|PLU zonage|planeamiento'
           '|ortofoto|orthophoto|DTM|hillshade|slope|NDVI|satellite footprint|tiles index|curve isofoniche|noise map|Lärmkarte|incidenti stradali|road accidents|Verkehrsunfälle|accidents de la route|accidentes|elezioni|election results|crimes|traffico veicolare|traffic counts'
           '|cuencas hidrográficas|bacini idrografici|distretti idrografici|river basin districts|distretti forestali|musei premi|awards|prizes|Preisträger|contratti|contracts|Verträge|Verordnungen|regulations'
           '|catchments|Einzugsgebiete|bassins versants|cuencas|zone umide|wetlands|Feuchtgebiete|zones humides|humedales|spiagge|beaches|Strände|plages|playas|porti|ports|Häfen|puertos|fari|lighthouses|aeroporti|airports|impianti eolici|wind turbines|Windkraftanlagen|éoliennes|fotovoltaico|solar farms'
           '|discariche|landfills|cave|quarries|Steinbrüche|carrières|canteras|miniere|mines|siti contaminati|contaminated sites|Altlasten|sites pollués|industrie|industrial sites|codici postali|postcodes|PLZ|indirizzi|addresses|Adressen|numeri civici|rotatorie|semafori|traffic lights|ponti|bridges|Brücken|ponts|puentes')

_FORMS = {}


def singulars(name, place):
    """"boreholes" -> "borehole", "vigneti" -> "vigneto": rough, and harmless when it makes a word nobody writes.

    The first six names of a list are Italian, English, German, French, Spanish and Portuguese, in this order."""
    words = norm(name).split()
    if place == 0:
        ways = [{'i': 'o', 'e': 'a'}, {'i': 'e', 'e': 'a'}]
    elif place == 2:
        ways = [{'en': ''}, {'n': ''}, {'e': ''}, {'er': ''}]
    else:
        ways = [{'ies': 'y', 's': ''}, {'es': '', 's': ''}, {'aux': 'al', 's': ''}, {'oes': 'ao', 's': ''}]
    out = []
    for way in ways:
        made = [next((w[:-len(end)] + new for end, new in way.items() if w.endswith(end) and len(w) > 4), w) for w in words]
        if made != words and len(' '.join(made)) > 4:
            out.append(' '.join(made))
    return out


def _forms():
    """One search for every name, the longest first: "strade romane" is an ancient road, not a road."""
    if not _FORMS:
        for concept, names in [(NONE, WITHOUT), *((c, names) for c, (_s, names) in CONCEPTS.items())]:
            _FORMS.update({norm(name): concept for name in names.split('|') if len(norm(name)) > 3})
        for concept, (_s, names) in CONCEPTS.items():
            for place, name in enumerate(names.split('|')):
                for one in singulars(name, place):
                    _FORMS.setdefault(one, concept)
        _FORMS['search'] = re.compile(r'\b(?:' + '|'.join(re.escape(n) for n in sorted(_FORMS, key=lambda n: (-len(n), n))) + r')\b')
    return _FORMS


def label_of(title):
    """The concept a real title names in so many words, or None when it names none or more than one.

    Tables about people and money ("olive oil production by region") are none: they are not a layer of olive groves."""
    forms = _forms()
    found = {forms[m.group()] for m in forms['search'].finditer(norm(title))}
    concepts = found - {NONE}
    if not concepts:
        return NONE if found else None
    if 'count' in themes(title, MEASURES):
        return NONE
    return concepts.pop() if len(concepts) == 1 else None


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from envirostyle_qgis.symbol_studio_core import BUILTIN
    known, used = {s['id'] for s in BUILTIN}, {i for ids, _n in CONCEPTS.values() for i in ids.values()}
    print(len(CONCEPTS), 'concepts;', 'signs without a concept:', sorted(known - used), 'unknown:', sorted(used - known))
    twice = {}
    for concept, (_ids, names) in CONCEPTS.items():
        for name in names.split('|'):
            twice.setdefault(norm(name), set()).add(concept)
    print('names of two concepts:', {n: c for n, c in twice.items() if len(c) > 1})
