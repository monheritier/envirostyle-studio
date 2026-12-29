"""Words that mean the same thing in the six languages, for requests about the style of the map.

concept -> beginnings of words (accents removed, German umlauts written out). A request becomes the
concepts it talks about, so the Assistant understands words it never met in a training phrase.
Pure Python; the words were chosen from dictionaries, not from the test phrases.
"""
from __future__ import annotations

import re
from itertools import combinations

from .features import text_features, tokens

REQUEST_CONCEPTS = {
    'read': 'leggib legg lettur capi capir comprens comprend intellig interpret decifr legib read understand understood clear lesbar lesen versteh '
            'verstand erkenn deutlich lisib lire compris compren clart lecture lecteur entend legibil lee leer entiend claridad percib ler percet perceb entend',
    'confused': 'confus confond caos caotic disordin pasticci groviglio mess messy clutter chaos chaotisch unuebersichtlich durcheinander '
                'verwirr desordr embrouill fouillis brouill desorden lio liad desordem baralh confuso ordine order ordnung ordre orden ordem',
    'blind': 'dalton protan deuteran tritan cecita ciechi colorblind blind blindness farbenblind farbfehlsicht sehschwaech farbsehschwaech schwaeche '
             'rot gruen barrierefrei barrierearm accessib acessiv accesib wcag',
    'redgreen': 'rosso verde red green rot gruen rouge vert rojo vermelho',
    'notice': 'risalt evidenz spicc emerg notar notin nota attenzion protagonist visibil importanz focus fuoco primo piano highlight stand emphas '
              'promin visible attention spotlight feature notice catch eye betont betone hervorheb hervor auffall sichtbar aufmerksam augenmerk blick '
              'fokus valeur ressort soulign attir attention visibles priorit resalt destac llam atencion protagonis realc relevo sobress atencao visiv',
    'weak': 'poco poca pochi hardly barely scarcely kaum peu poco pouco debol deboli weak faint schwach faible debil fraco',
    'recede': 'sfond secondo discret invadent invasiv attenu smorz abbass copr coprono nascond dominan prevalg sovrast distra ruba background discreet recede '
              'soften fade dominat distract overpower overwhelm loud strong heavy hintergrund dezent zurueck zuruecknehm ablenk dominier aufdringlich '
              'attenue arriere adouci distrai envahi domin prend fondo atenu suaviz distra molest estorb tapan segundo plano discreto invasiv atenua fundo',
    'heavy': 'pesant forte forti grosse spess heavy thick bold strong loud stark dick schwer fort forts lourd epais fuerte pesad grues forte fortes carregad',
    'warm': 'cald calor scald accoglient autunn estiv terra terros arancio tramont solar warm cozy autumn sunset earthy sunny orange waerm warm gemuet '
            'herbst erdig sonnig chaud chaleur automn ensoleil terreux calid calidez otono soleado quent calor outon ensolar terroso',
    'cold': 'fredd gelid gelo ghiacc invern nord azzurr fresc polar cold cool chill icy ice winter wintry frost arctic blue bluish kalt kuehl kaelt eisig '
            'froid fraic frais glac hiver bleut frio frios fria fresco helad inviern azulad gelad inverno azul',
    'loud': 'sparat accec chiassos sgargiant strident eccessiv occhi fluo acces saturi satur garish gaudy loud bright flashy glaring eyes grell knall '
            'schrill bunt vif vive criard flashy tape satur chillon estriden ojos vivos garrid berrant olhos',
    'quiet': 'sobri tenu delicat smorz soft pastell elegant seri tranquill modera calm quiet muted subtle subdu tone sober refined pale gedaempf dezent '
             'zurueckhalt ruhig sanft schlicht doux douce sobre discret pastel calme suave sobria elegante discret calmo',
    'dull': 'smort spent grigi piatt anonim noios trist sbiad banal scialb dull flat boring lifeless bland drab washed grey fad blass langweil trist '
            'leblos matt terne plat ennuy fade morne triste apagad soso aburrid sin vida gris baco apagada sem monoton',
    'lively': 'vivac vivid energi brio allegr colorat pop vitalit frizzant punch lively vibrant energy energetic colourful colorful cheer lebend '
              'lebhaft kraeft farbig froehlich energie vivant pep colore dynam gai vivo vivos vida energia alegre colorid vibrant viva animad',
    'light': 'chiar schiar lumin luce alleggeri legger sbianc light lighter lighten brighten pale paler bright hell heller aufhell licht clair eclairc '
             'lumineu lumiere aclar clar claro luz luminos ilumin clarei leve',
    'dark': 'scur scuri nott notturn buio nero sera ombr dark darker darken night black evening dimmed dunkel dunkler abdunk nacht schwarz abend sombre '
            'assombr fonce nuit noir soir oscur oscurec noche negro escur escurec noite preto',
    'print': 'stamp stampa print druck imprim impres proiett project beamer ecran schermo screen bildschirm',
    'purpose': 'serve scopo obiettiv uso utilizz destinat allegat present report relazion studio valutazion document piano progett purpose goal use used '
               'intended part attach study assessment report plan planning meeting zweck ziel dient studie bericht gutachten plan vorlage etude rapport '
               'usage sert objectif dossier estudio informe sirve objetivo anexo relatorio estudo serve parecer anexo',
    'theme': 'sanit salut epidemi ospedal asl ambient ecolog paesagg traffic mobilit trasport bus urbanist regolator edilizi health epidemi hospital '
             'environment ecolog landscape traffic mobility transport transit urban zoning gesundheit umwelt oekolog verkehr mobilitaet nahverkehr '
             'stadtplan flaechennutz bebauung sante environnement ecolog transport mobilite urbanis plu salud ambiental medio trafico movilidad '
             'transporte urbanism saude ambient trafego mobilidade urban',
    'try': 'prova provar provi vedi vedere veder usa usare metti mett passa cambi appli scegl con try see show use switch apply put with look about probier '
           'zeig nimm verwend wechsl mit sieht essaie montre utilis passe applique avec prueb usa cambia aplica pon muestr ver con experimenta muda poe com',
    'leave': 'togl esclud lasci fuori ignor saltar salta tralasc dimentic elimin rimuov senza perdere remove exclude leave ignore skip forget drop without '
             'out weg weglass ausschliess ignorier vergiss ohne enlev exclu ignore laiss cote oubli sans quit excluy ignor olvid deja fuera sin tira exclu '
             'esquec ignora fora sem',
    'keep': 'mante manten conserv intatt rispett ufficial normativ legge legal toccar tocc stess restar resta rimang keep leave intact unchanged official '
            'legal standard respect preserve touch stay remain behalt unveraender amtlich gesetz beibehalt respektier bleib garde intact officiel legal '
            'respect preserv touch reste rester conserv intact oficial legal respet toc mantiene queden mante mexer oficia respeit intact',
    'classes': 'class categor legend leggenda scala soglie classes category legend scale thresholds klasse kategorie legende stufen categorie legende '
               'echelle clase categoria leyenda escala classe legenda',
    'palette': 'palett tavolozz farbpalett paleta abbinament',
    'other': 'altro altra altri altre divers other another differ ander autre autres otro otra otros distint outro outra outros',
    'unseen': 'inosserv spariscon appena unnotic disappear barely hardly unbemerkt verschwind kaum inapercu disparaiss inadvert desaperceb desaparec quase casi quasi',
    'saturation': 'saturaz satur saettig desatur',
    'only': 'solo soltanto only nur que solo so apenas unicamente',
    'also': 'anche pure aggiung includ inclu reinser rimett ricomprend also too add include back again well auch dazu hinzu wieder aufnehm einbezieh '
            'aussi ajout inclu remet remett rajout tambien anad inclu vuelve tambem adicion junta inclu volta',
    'not': 'non no senza not dont never no without nicht kein keine nie ohne pas ne jamais sans no nunca sin nao nunca sem',
    'too': 'tropp eccess too excessive overly zu ubermass trop demasiad excesiv demais',
    'more': 'piu maggior more mehr plus mas mais',
    'less': 'meno less fewer weniger moins menos',
    'colour': 'color colour tint tonal toni tone shade hue farb ton toene couleur teinte color tono cor cores tom tons',
    'map': 'mapp cart map karte carte mapa',
    'thing': 'strad vie road street rout strasse calle carreter estrada rua fium corsi acqu lag river water lake stream fluess wasser seen rivier eau lac rio agua '
             'parc parch bosch verd park forest wood gruen wald foret espac bosque zona edific palazz cas buildings building houses gebaeude haeus batiment '
             'maison edificio scuol osped farmac school hospital pharmac schul krankenh ecole hopit escuel escol ferrov rail bahn etichett label beschrift etiquet '
             'sentier percors trail path weg',
    'layer': 'layer livell stra confin rischi rumor quartier censiment allag alluvion protett boundar risk noise flood census district grenz rischio laerm '
             'risiko ueberschwemm zone zones inondabl risqu bruit limite riesgo ruido inundabl barrio risco freguesia concelho municip comun',
    'action': 'esport apri salv calcol scaric convert invi manda scriv export open save compute calculate download convert send write run buffer exportier '
              'oeffne speicher berechn schick exporte ouvre enregistr calcul envoi abre guarda calcula descarg exporta guard envia',
    'chat': 'ciao grazie quanto cost barzell tempo meteo nome hello thank joke weather price cost name who where hallo danke witz wetter preis wer wo bonjour merci '
            'blague prix meteo hola gracias chiste precio cuanto cuantos ola obrigad piada preco capital quant',
}
_STEMS = tuple((stem, concept) for concept, words in REQUEST_CONCEPTS.items() for stem in sorted(set(tokens(words, 400))))
_NAMES = None


def _palette_names():
    """Words of the names of the palettes that ship with the plugin."""
    global _NAMES
    if _NAMES is None:
        from ..vocabulary import vocabulary
        common = {'palette', 'delta', 'base', 'per', 'tutti', 'blu', 'carta', 'il', 'di', 'e', 'la', 'reti', 'mobilita', 'rischio', 'urbana', 'quiet'}
        _NAMES = {tok for p in vocabulary()['palettes'] for tok in tokens(p.get('name'))
                  if len(tok) > 3 and tok not in common}
    return _NAMES


def request_concepts(word):
    return {concept for stem, concept in _STEMS
            if word.startswith(stem) and (len(stem) > 3 or len(word) <= len(stem) + (1 if len(stem) == 3 else 0))}


def request_features(text):
    """text_features() plus the concepts of the request and their pairs ("too" + "strong" + "roads")."""
    out = text_features(text)
    found = set()
    for word in tokens(text, 40):
        found |= request_concepts(word)
        if word in _palette_names():
            found.add('palettename')
    out.update(_pairs(found))
    return out



# "do not include", "non escludere": what is asked is the opposite, and no probability may decide it
_BUT = r"(?:\b(?:do not|don.?t|must not be|not|non|nicht|ne|não|nao|never|mai)\s+|\bn['’])(?:\w+\s+be\s+)?"
_NOT_INCLUDE = re.compile(_BUT + r"(?:includ|inclu|aggiung|add\b|added|einbez|hinzuf|einf[aä]rb|ajout|color|colour|acrescent|pint)|\bno\s+(?:incluy|añad|colore)", re.I)
_NOT_EXCLUDE = re.compile(_BUT + r"(?:esclud|exclu|toglier|leave out|remove|weglass|ausschlie|auslass|retir)|\bno\s+(?:excluy|quites|dejes fuera)|\b(?:do not|don.?t) leave\b.*\bout\b", re.I)


def settle(text, intent, p):
    """The intent of the model, turned round when the request says "not"."""
    if intent == 'include' and _NOT_INCLUDE.search(text):
        return 'exclude', p
    if intent == 'exclude' and _NOT_EXCLUDE.search(text) and not _NOT_INCLUDE.search(text):
        return 'include', p
    return intent, p


def concept_only(found):
    """The same concepts without a word: training examples in no language."""
    return {**_pairs(found), 'bias': 1.0}


def _pairs(found):
    out = {'rk:' + concept: .8 for concept in sorted(found)}
    out.update({'rp:' + a + '+' + b: .35 for a, b in combinations(sorted(found), 2)})
    return out
