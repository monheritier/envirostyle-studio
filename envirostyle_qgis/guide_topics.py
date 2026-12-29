"""The guide: one topic for every named tool, the same names as the buttons.

'steps' are (where, text): ``where`` is a control of the window (see AskMixin._guide_target), so the
same words are read on the page and shown live, one after the other, by "Mostrami". 'go' is the
button that opens the tool (TOOLS in navigation.py) or a method of the Studio.
Texts are Italian sources of tr(); the pictures are guide/<topic>.jpg (scripts/make_guide_images.py).
"""

TOPICS = {
    'improve': ('wand-sparkles', 'Inizia dai colori consigliati', 'Una proposta completa di colori, da accettare o cambiare.', 'home', (
        ('smart_cta', 'Premi «Inizia dai colori consigliati»: EnviroStyle legge i layer e sceglie una palette adatta.'),
        ('stage', 'Trascina la linea al centro: a sinistra la mappa di prima, a destra quella nuova.'),
        ('apply_btn', 'Premi «Applica alla mappa». «Ripristina stile» riporta tutto com’era.'))),
    'assistant': ('wand-sparkles', 'L’assistente EnviroStyle', 'Un modello nostro che legge la tua mappa, sul tuo computer.', 'home', (
        ('assistant_btn', 'Premi «Assistente», in alto accanto alla domanda: scarichi il modello una volta sola e lo attivi.'),
        ('assistant_btn', 'Riaprilo per vedere cosa ha capito di ogni layer, spegnerlo o cancellare ciò che ha imparato.'))),
    'palette': ('palette', 'Palette', 'Le palette pronte, provate sulla tua mappa.', 'palette', (
        ('sector_combo', 'Scegli il settore: urbanistica, ambiente, acqua, mobilità…'),
        ('pal_list', 'Clicca una palette: la vedi subito su tutta la tua mappa.'),
        ('apply_btn', 'Ti piace? «Applica alla mappa». Prima di questo momento il progetto non cambia.'))),
    'analysis': ('wand-sparkles', 'Analisi', 'L’assistente prepara le analisi che la tua mappa può raccontare.', 'analysis', (
        ('tool:analysis', 'Premi «Analisi»: l’assistente legge i layer e riconosce edifici, verde, strade e date.'),
        ('strip', 'Clicca un’analisi: il tema prende colore e il resto della mappa diventa grigio.'),
        ('analysis_input', 'Qualcosa non torna? Scrivilo, per esempio «i sentieri sono ciclabili»: l’assistente corregge l’anteprima.'),
        ('apply_btn', 'Premi «Applica alla mappa». «Ripristina stile» riporta tutto com’era.'))),
    'describe': ('message-square-text', 'Descrivi la mappa', 'Scrivi il tema e ricevi tre palette.', 'describe', (
        ('describe_input', 'Scrivi il tema, l’atmosfera o i colori, per esempio «centro storico di notte». Oppure premi un esempio.'),
        ('describe_btn', 'Premi «Genera»: avrai tre proposte, create sul computer e senza internet.'),
        ('pal_list', 'Clicca quella che preferisci per vederla sulla mappa.'))),
    'photo': ('image-plus', 'Da foto', 'I colori di una tua immagine diventano una palette.', 'colors', (
        ('tool:photo', 'Premi «Da foto» e scegli un’immagine: resta sul tuo computer.'),
        ('pal_list', 'Dalla foto nascono tre palette: cliccane una per provarla.'))),
    'layer': ('map', 'Colore di un solo layer', 'Clicca un layer e scegli il suo colore.', 'colors', (
        ('stage', 'Clicca il layer sulla mappa, oppure il suo nome nell’elenco.'),
        ('layer_card', 'Scegli uno dei cinque colori della palette o «Altro colore…» per un codice preciso.'),
        ('apply_btn', 'Il resto della mappa segue la palette. «Applica alla mappa» salva tutto insieme.'))),
    'symbols': ('shapes', 'Simboli', 'Punti, linee e poligoni: forma, spessore, icone, tratteggi.', 'symbols', (
        ('layer_choice', 'Scegli il layer, o «Tutta la mappa».'),
        ('controls_scroll', 'Parti dal simbolo consigliato o cercane uno, poi cambia dimensione e spessore.'),
        ('apply_btn', 'Premi «Applica simbolo»: lo stile di prima resta salvato.'))),
    'areas': ('layout-grid', 'Aree confinanti', 'Due aree che si toccano non hanno mai lo stesso colore.', 'areas', (
        ('layer_choice', 'Scegli un layer di poligoni: quartieri, lotti, comuni.'),
        ('area_btn', 'Attiva «Colora le aree confinanti» e scegli quanti colori usare.'),
        ('apply_btn', 'Nasce un nuovo layer: i tuoi dati non cambiano.'))),
    'fibonacci': ('shell', 'Fibonacci', 'Colori distribuiti con l’angolo aureo.', 'colors', (
        ('tool:fibonacci', 'Premi «Fibonacci» e scegli il colore di partenza e quanti colori ti servono.'),
        ('tool:editor', 'Copia i codici o usa la sequenza in una palette tua.'))),
    'editor': ('pencil', 'Crea palette', 'Una palette tua, con i colori del tuo ente.', 'palette', (
        ('tool:editor', 'Premi «Crea palette», inserisci i codici colore e un nome.'),
        ('sector_combo', 'La ritrovi nel filtro «Le mie», anche nei prossimi progetti.'),
        ('palette_menu_btn', 'Da qui modifichi una palette esistente o importi i colori da un file.'))),
    'verify': ('list-checks', 'Problemi', 'Cosa non va nella mappa, e come si corregge.', 'verify', (
        ('doctor_list', 'Ogni scheda è un problema. I numeri sulla mappa dicono dove si trova.'),
        ('doctor_list', '«Correggi» sistema quel problema; altrimenti il pulsante apre lo strumento giusto.'),
        ('apply_btn', '«Correggi tutto» risolve in una volta i casi sicuri. Si può annullare.'))),
    'quality': ('database-zap', 'Qualità dati', 'Valori mancanti e geometrie rotte, riparati con una copia di sicurezza.', 'quality', (
        ('layer_choice', 'Scegli il layer da controllare.'),
        ('controls_scroll', 'Leggi che cosa manca o è rotto e togli la spunta a ciò che non vuoi toccare.'),
        ('apply_btn', 'Premi «Ripara layer». Una copia dei dati resta da parte.'))),
    'rules': ('shield-check', 'Regole dell’ente', 'Colori obbligatori e mappe tutte coerenti, anche per un’intera cartella.', 'verify', (
        ('tool:rules', 'Premi «Regole dell’ente» e indica i colori obbligatori e il contrasto minimo.'),
        ('doctor_list', 'Da quel momento le regole si controllano insieme agli altri problemi.'))),
    'vision': ('eye', 'Visione dei colori', 'La mappa come la vede chi ha un deficit della visione dei colori.', 'verify', (
        ('tool:vision', 'Premi «Visione dei colori»: vedi la mappa con protanopia, deuteranopia e tritanopia.'),
        ('stage', 'Se due temi si confondono, cliccane uno sulla mappa e cambia il suo colore.'))),
    'critic': ('star', 'Map Critic', 'Un parere sulla grafica: equilibrio, gerarchia, etichette.', 'verify', (
        ('tool:critic', 'Premi «Map Critic»: la mappa viene misurata e ogni consiglio ha il suo perché.'),
        ('tool:critic', 'Accetta solo i consigli che ti convincono: li vedi prima di applicarli.'))),
    'passport': ('file-text', 'Accessibility Passport', 'Un documento su contrasto e distinguibilità, da allegare.', 'verify', (
        ('tool:passport', 'Premi «Accessibility Passport» e scegli dove salvare il PDF.'),
        ('doctor_list', 'Correggi prima i problemi: il documento descrive la mappa com’è. Non è una certificazione.'))),
    'atlas': ('layout-template', 'Atlante', 'La mappa raccontata in tavole A3, pronte da stampare.', 'atlas', (
        ('page_list', 'EnviroStyle legge tutta la mappa e propone le tavole: togli la spunta a quelle che non vuoi, trascina per riordinare.'),
        ('atlas_editor', 'Di ogni tavola cambi titolo, testo, layer e inquadratura. In «Tutto l’atlante» ci sono fonte, formato e aspetto.'),
        ('legend_save_btn', 'Premi «Salva…»: un PDF unico o un’immagine per tavola.'))),
    'legend': ('list', 'Mappa e legenda', 'Una tavola con la legenda accanto, o la legenda da sola.', 'legend', (
        ('legend_alone', 'In alto scegli «Mappa con legenda» oppure «Solo legenda».'),
        ('legend_layers', 'Sotto ci sono tutte le opzioni: togli un layer, cambia un nome con un doppio clic, scegli colonne, scala e griglia.'),
        ('legend_save_btn', '«Salva…» crea PNG, PDF o SVG. In «Altro» la copi per un documento o la apri come layout di QGIS.'))),
    'timecube': ('package', 'Cubo spazio-tempo', 'Se un layer ha delle date, il tempo diventa altezza.', 'atlas', (
        ('page_list', 'La tavola «Cubo spazio-tempo» è nell’elenco quando un layer ha delle date: il passato in basso, oggi in alto.'),
        ('atlas_editor', 'Alla voce «Data» scegli il layer e il campo con le date.'))),
    'zoom': ('zoom-in', 'Visibilità per zoom', 'Ogni layer compare solo quando serve.', 'zoom', (
        ('zoom_table', 'Per ogni layer scegli fino a quale scala si vede.'),
        ('zoom_suggest_btn', '«Proponi scale» le sceglie in base al tipo di dato. «Ripristina» torna indietro.'))),
    'web': ('globe', 'Web e condivisione', 'Stili e pacchetti per siti, server e colleghi.', 'web', (
        ('controls_scroll', 'Ogni pulsante crea un tipo di file: pacchetto web, SLD, QML, design token.'),
        ('controls_scroll', 'In basso installi le palette in QGIS o le prepari per i colleghi.'))),
    'kit': ('folder-down', 'Publication Kit', 'Tutto il lavoro in una cartella, pronto da consegnare.', 'web', (
        ('tool:kit', 'Premi «Publication Kit» e scegli la cartella.'),
        ('tool:kit', 'Trovi controllo, tavole, atlante, stili e pacchetto web, con un elenco dei contenuti.'))),
    'undo': ('undo-2', 'Annullare', 'Ogni modifica si può annullare. I dati non vengono toccati.', 'colors', (
        ('undo_btn', 'Il pulsante sopra «Applica» annulla l’ultima modifica di quel passo.'),
        ('undo_btn', 'Lo stile di prima resta anche in QGIS: Proprietà del layer, Stile, elenco degli stili.'))),
    'sample': ('play', 'Mappa di esempio', 'Una città inventata per provare tutto senza rischi.', 'home', (
        ('sample_link', 'Premi «Apri la mappa di esempio»: si apre una copia, il tuo progetto non cambia.'),)),
    'language': ('settings', 'Lingua e impostazioni', 'Sei lingue e poche preferenze.', 'home', (
        ('more_btn', 'In «Impostazioni» scegli la lingua: la finestra si ridisegna da sola.'),)),
}
