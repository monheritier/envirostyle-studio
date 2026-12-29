"""How the six languages ask for more, for less, or complain of too much: the rule, not single phrases (version 6).

"più calda" and "troppo fredda" and "meno fredda" are one request, "colori più freddi" is the opposite one. Every
adjective is put in every frame, so the model learns that "too" turns the meaning round.
"""
OPPOSITE = {'warm': 'cold', 'cold': 'warm', 'quiet': 'loud', 'loud': 'quiet', 'lively': 'dull', 'dull': 'lively', 'light': 'dark', 'dark': 'light'}
WANTS = {'warm': 'warmer', 'cold': 'cooler', 'quiet': 'muted', 'loud': 'vivid', 'lively': 'vivid', 'dull': 'muted', 'light': 'lighter', 'dark': 'darker'}

ADJECTIVES = {
    'it': {'warm': 'calda|caldi|accogliente|solare', 'cold': 'fredda|freddi|gelida|fresca', 'quiet': 'sobria|delicata|tenue|tranquilla|smorzata', 'loud': 'colorata|sgargiante|accesa|satura|vistosa|saturi|accesi',
           'lively': 'vivace|vivaci|brillante|allegra|colorata', 'dull': 'spenta|spenti|grigia|smorta|piatta|triste|sbiadita', 'light': 'chiara|chiari|luminosa', 'dark': 'scura|scuri|cupa|buia'},
    'en': {'warm': 'warm|cosy|sunny', 'cold': 'cold|cool|icy|chilly', 'quiet': 'muted|soft|calm|subtle|sober', 'loud': 'colourful|loud|bright and loud|saturated|garish|flashy|intense',
           'lively': 'vivid|lively|vibrant|saturated|colourful', 'dull': 'dull|flat|grey|pale and sad|washed out|boring', 'light': 'light|bright|pale', 'dark': 'dark|gloomy|black'},
    'de': {'warm': 'warm|warme|gemütlich', 'cold': 'kalt|kühl|kalte|frisch', 'quiet': 'dezent|ruhig|sanft|gedämpft', 'loud': 'bunt|grell|knallig|gesättigt|kräftig',
           'lively': 'lebendig|kräftig|leuchtend|bunt', 'dull': 'matt|blass|grau|flach|langweilig|fade', 'light': 'hell|helle|licht', 'dark': 'dunkel|düster|dunkle|finster'},
    'fr': {'warm': 'chaude|chaudes|chaleureuse|chauds', 'cold': 'froide|froides|fraîche|froids|glaciale', 'quiet': 'sobre|douce|discrète|calme', 'loud': 'colorée|criarde|voyante|vive|saturées',
           'lively': 'vive|vives|éclatante|colorée|gaie', 'dull': 'terne|fade|grise|plate|triste', 'light': 'claire|claires|lumineuse', 'dark': 'sombre|foncée|sombres|noire'},
    'es': {'warm': 'cálido|cálidos|cálida|acogedor', 'cold': 'frío|fríos|fría|fresco', 'quiet': 'suave|sobrio|discreto|tranquilo', 'loud': 'colorido|chillón|llamativo|saturado|intenso',
           'lively': 'vivo|vivos|brillante|alegre|intenso', 'dull': 'apagado|soso|gris|plano|triste', 'light': 'claro|claros|luminoso', 'dark': 'oscuro|oscuros|sombrío'},
    'pt': {'warm': 'quente|quentes|acolhedor', 'cold': 'frio|frios|fria|fresco', 'quiet': 'suave|sóbrio|discreto|calmo', 'loud': 'colorido|berrante|garrido|saturado|intenso',
           'lively': 'vivo|vivas|brilhante|alegre|colorido', 'dull': 'apagado|baço|cinzento|sem graça|triste|deslavado', 'light': 'claro|claras|luminoso', 'dark': 'escuro|escuras|sombrio'},
}
DEGREES = {   # more, too, less, not enough
    'it': ('più|un po’ più|molto più|ancora più', 'troppo|un po’ troppo|davvero troppo|eccessivamente', 'meno|un po’ meno|molto meno|non così', 'poco|non abbastanza'),
    'en': ('more|a bit more|much more|a little more', 'too|far too|a bit too|way too|overly', 'less|a bit less|not so|much less', 'not very|not enough|hardly'),
    'de': ('mehr|etwas mehr|viel mehr|noch mehr', 'zu|viel zu|etwas zu|allzu', 'weniger|etwas weniger|nicht so|nicht ganz so', 'kaum|nicht genug|wenig'),
    'fr': ('plus|un peu plus|beaucoup plus|encore plus', 'trop|bien trop|un peu trop|vraiment trop', 'moins|un peu moins|beaucoup moins|pas si', 'peu|pas assez'),
    'es': ('más|un poco más|mucho más|algo más', 'demasiado|muy|un poco demasiado|excesivamente', 'menos|un poco menos|mucho menos|no tan', 'poco|no lo bastante'),
    'pt': ('mais|um pouco mais|muito mais|ainda mais', 'demasiado|muito|um pouco demasiado|excessivamente', 'menos|um pouco menos|muito menos|não tão', 'pouco|não o suficiente'),
}
COMPARATIVE = {   # one word, no "more"
    'en': {'warm': 'warmer', 'cold': 'colder|cooler', 'quiet': 'softer|calmer|quieter', 'loud': 'louder|bolder', 'lively': 'livelier', 'dull': 'duller', 'light': 'lighter|brighter|paler', 'dark': 'darker'},
    'de': {'warm': 'wärmer|wärmere', 'cold': 'kälter|kühler|kühlere', 'quiet': 'ruhiger|sanfter|dezenter', 'loud': 'greller|bunter', 'lively': 'lebendiger|kräftiger|leuchtender', 'dull': 'matter|blasser', 'light': 'heller|hellere', 'dark': 'dunkler|dunklere'},
}
FRAMES = {
    'it': '{x}|la mappa è {x}|la vorrei {x}|falla {x}|colori {x}|è {x}|{x} per favore|dei toni {x}|qualcosa di {x}|un’atmosfera {x}|mi sembra {x}|i colori sono {x}|tinte {x}',
    'en': '{x}|the map is {x}|make it {x}|{x} colours|it is {x}|{x} please|a {x} look|something {x}|it looks {x}|the colours are {x}|{x} tones|a {x} palette of colours|it feels {x}',
    'de': '{x}|die Karte ist {x}|mach sie {x}|{x} Farben|sie ist {x}|bitte {x}|ein {x} Ton|es soll {x} sein|sie wirkt {x}|die Farben sind {x}|{x} Töne|das Bild ist {x}',
    'fr': '{x}|la carte est {x}|je la voudrais {x}|rends-la {x}|des couleurs {x}|elle est {x}|{x} s’il te plaît|des tons {x}|quelque chose de {x}|une ambiance {x}|les couleurs sont {x}',
    'es': '{x}|el mapa es {x}|lo quiero {x}|hazlo {x}|colores {x}|es {x}|{x} por favor|un tono {x}|un aire {x}|algo {x}|se ve {x}|los colores son {x}|tonos {x}',
    'pt': '{x}|o mapa é {x}|quero-o {x}|fá-lo {x}|cores {x}|está {x}|{x} por favor|um tom {x}|um ar {x}|algo {x}|parece {x}|as cores são {x}|tons {x}',
}
# "too much of it", said after the word: "escuro demais", "colorata da matti"
AFTER = {'pt': '{a} demais|{a} de mais', 'it': '{a} oltre misura', 'en': '{a} to the point of pain', 'fr': '{a} à l’excès', 'es': '{a} en exceso', 'de': '{a} ohne Ende'}

VERBS = {   # orders in one word, and nouns
    'warmer': 'scaldala|riscalda i toni|più calore|warm it up|add warmth|warm up the colours|wärme die Farben auf|réchauffe la carte|réchauffe les tons|plus de chaleur|calienta los tonos|más calor|aquece os tons|mais calor',
    'cooler': 'raffreddala|raffredda i toni|più freddo|cool it down|cool the colours down|kühle die Farben ab|mehr Kühle|refroidis la carte|refroidis les tons|enfría los tonos|enfríalo|arrefece os tons|arrefece o mapa|toni freddi|cold tones|tons froids|tonos fríos|tons frios|kalte Töne',
    'muted': 'abbassa la saturazione|riduci la saturazione|togli saturazione|smorza i colori|calma le tinte|lower the saturation|reduce the saturation|desaturate|soften the colours|tone it down|it hurts my eyes|Sättigung verringern|dämpfe die Farben|weniger Sättigung|'
             'baisse la saturation|désature|adoucis les couleurs|trop de couleurs|ça pique les yeux|baja la saturación|reduce la intensidad de los colores|suaviza los colores|demasiados colores|baixa a saturação|reduz a intensidade das cores|suaviza as cores|troppi colori|zu viele Farben|too many colours|cores a mais',
    'vivid': 'alza la saturazione|più saturazione|dai vita alla mappa|dalle vita|mettici più colore|manca colore|è morta|raise the saturation|boost the colours|bring it to life|give life to the map|it lacks colour|it looks dead|add some punch|mehr Sättigung|mehr Farbe|bring Leben in die Karte|es fehlt Farbe|'
             'augmente la saturation|donne-lui de la vie|il manque de la couleur|plus de couleur|réveille les couleurs|sube la saturación|dale vida|falta color|más color|aviva los colores|aumenta a saturação|dá-lhe vida|falta cor|mais cor|aviva as cores',
    'lighter': 'schiariscila|schiarisci|dalle luce|più luce|lighten it|brighten it up|more light|aufhellen|helle sie auf|mehr Licht|éclaircis-la|éclaircir|plus de lumière|aclara el mapa|aclarar|más luz|dale luz|clareia o mapa|clarear|mais luz|dá-lhe luz|troppo buio, schiarisci|too dark, lighten it|zu dunkel, aufhellen|trop sombre, éclaircis|muy oscuro, aclara|muito escuro, clareia',
    'darker': 'scuriscila|scurisci|sfondo scuro|sfondo nero|modalità notte|darken it|dark background|dark mode|night style|abdunkeln|dunkler Hintergrund|Nachtmodus|assombris|fonce les couleurs|fond sombre|mode nuit|oscurece el mapa|fondo oscuro|modo noche|escurece o mapa|fundo escuro|modo noite|troppo chiaro, scurisci|too light, darken|zu hell, abdunkeln|trop clair, assombris',
    'palette': 'usa la palette {palette}|applica la palette {palette}|usa la tavolozza {palette}|un’altra palette|un’altra tavolozza|cambia palette|cambiamo tavolozza|prova una palette diversa|proponi un’altra palette|altri abbinamenti di colore|use the {palette} palette|apply the palette {palette}|'
               'another palette|a different palette|change the palette|switch palette|show me other palettes|suggest another palette|verwende die Palette {palette}|eine andere Palette|andere Farbpalette|wechsle die Palette|zeig andere Paletten|Palette wechseln|utilise la palette {palette}|applique la palette {palette}|'
               'une autre palette|change la palette|une palette différente|montre d’autres palettes|usa la paleta {palette}|aplica la paleta {palette}|otra paleta|cambia la paleta|una paleta distinta|muestra otras paletas|usa a paleta {palette}|aplica a paleta {palette}|outra paleta|muda a paleta|uma paleta diferente|mostra outras paletas',
    'readability': 'non si distingue niente|mi perdo|si confonde tutto|si mescola tutto|c’è troppa roba|non riesco a seguirla|I cannot follow it|I get lost|everything is mixed up|it all blends in|too much going on|hard to tell things apart|alles verschwimmt|ich finde mich nicht zurecht|schwer zu erkennen|zu viel auf einmal|'
                   'on se perd|tout se confond|on ne distingue pas les choses|trop d’informations|me pierdo|todo se confunde|cuesta distinguir|no distingo las cosas|perco-me|tudo se confunde|custa distinguir|difícil de seguir',
}
ROLE_VERBS = {
    'emphasize': {
        'it': '{role} non si notano|{role} passano inosservati|{role} spariscono|quasi non si vedono {role}|si vedono appena {role}|{role} devono balzare all’occhio|fai risaltare {role}|fai spiccare di più {role}|{role} si vedono poco|valorizza {role}|{role} non risaltano abbastanza',
        'en': '{role} go unnoticed|{role} disappear|you can hardly see {role}|{role} should jump out|make {role} stand out more|let {role} shine|{role} do not stand out enough|I want {role} to be the star|{role} are easy to miss|bring out {role}',
        'de': '{role} fallen nicht auf|{role} verschwinden|man sieht {role} kaum|{role} sollen ins Auge springen|{role} stärker betonen|lass {role} hervortreten|{role} bleiben unbemerkt|{role} besser sichtbar machen',
        'fr': '{role} passent inaperçus|on ne remarque pas {role}|{role} disparaissent|{role} doivent sauter aux yeux|fais ressortir {role}|{role} ne ressortent pas assez|on voit mal {role}|mets en valeur {role}',
        'es': '{role} pasan inadvertidos|no se notan {role}|{role} desaparecen|que resalten más {role}|{role} deben saltar a la vista|haz que destaquen {role}|casi no se ven {role}|{role} no destacan lo suficiente',
        'pt': '{role} passam despercebidos|não se notam {role}|{role} desaparecem|{role} têm de saltar à vista|faz sobressair {role}|quase não se veem {role}|{role} não se destacam o suficiente|{role} devem sobressair'},
    'deemphasize': {
        'it': '{role} attirano troppo l’attenzione|{role} attirano lo sguardo|si vedono soltanto {role}|{role} si mangiano la mappa|{role} si notano troppo|{role} meno evidenti|abbassa {role}|sbiadisci {role}|{role} più tenui|{role} più deboli|{role} troppo marcati',
        'en': '{role} draw too much attention|all I see is {role}|{role} shout|{role} steal the show|{role} stand out too much|{role} fainter|make {role} less visible|{role} take over|{role} are too visible|tone {role} down|{role} paler and thinner|{role} a bit fainter|fainter {role}',
        'de': '{role} ziehen zu viel Aufmerksamkeit|man sieht nur {role}|{role} schreien|{role} fallen zu sehr auf|{role} weniger auffällig|{role} schwächer|{role} zurücknehmen|{role} sind viel zu stark|{role} weniger sichtbar',
        'fr': '{role} attirent trop l’attention|on ne voit que {role}|{role} mangent la carte|{role} ressortent trop|{role} moins visibles|{role} plus discrets|atténue {role}|{role} prennent toute la place|{role} plus pâles',
        'es': '{role} atraen demasiado la atención|solo veo {role}|{role} destacan demasiado|{role} menos visibles|{role} más discretos|atenúa {role}|{role} acaparan el mapa|{role} gritan|{role} más tenues',
        'pt': '{role} atraem demasiado a atenção|só vejo {role}|{role} destacam-se demasiado|{role} menos visíveis|{role} mais discretos|atenua {role}|{role} tomam conta do mapa|{role} gritam|{role} mais ténues'},
    'exclude': {
        'it': '{role} non mi servono|lascia perdere {role}|lascia stare {role}|fai a meno di {role}|togli di mezzo {role}|non considerare {role}|senza {role}', 'en': 'leave {role} alone|I do not need {role}|do not bother with {role}|do without {role}|never mind {role}|disregard {role}|without {role}',
        'de': '{role} nicht anfassen|{role} brauche ich nicht|{role} einfach weglassen|{role} nicht berücksichtigen|ohne {role}|{role} in Ruhe lassen', 'fr': 'laisse {role} tranquilles|je n’ai pas besoin de {role}|ne tiens pas compte de {role}|ne prends pas {role}|sans {role}|laisse tomber {role}',
        'es': '{role} no me hacen falta|deja en paz {role}|no tengas en cuenta {role}|prescinde de {role}|sin {role}|quita de en medio {role}', 'pt': '{role} não me fazem falta|deixa {role} em paz|não tenhas em conta {role}|prescinde de {role}|sem {role}|esquece {role}'},
}


def phrases(rnd, roles, palettes):
    """(phrase, intent) in every combination of degree, adjective and frame, frames drawn at random."""
    for lang, poles in ADJECTIVES.items():
        more, too, less, short = (d.split('|') for d in DEGREES[lang])
        frames = FRAMES[lang].split('|')
        for pole, words in poles.items():
            other = WANTS[OPPOSITE[pole]]
            for word in words.split('|'):
                for degrees, intent in ((more, WANTS[pole]), (too, other), (less, other), (short, WANTS[pole])):
                    for degree in degrees:
                        yield rnd.choice(frames).format(x=f'{degree} {word}'), intent
                yield AFTER[lang].format(a=word).split('|')[0], other
                yield AFTER[lang].format(a=word).split('|')[-1], other
            for word in COMPARATIVE.get(lang, {}).get(pole, '').split('|'):
                if word:
                    for _ in range(4):
                        yield rnd.choice(frames).format(x=word), WANTS[pole]
    for intent, orders in VERBS.items():
        for order in orders.split('|'):
            for _ in range(3):
                yield order.format(palette=rnd.choice(palettes)), intent
    for intent, by_lang in ROLE_VERBS.items():
        for lang, lines in by_lang.items():
            for line in lines.split('|'):
                for _ in range(6):
                    yield line.format(role=rnd.choice(roles[lang])), intent
