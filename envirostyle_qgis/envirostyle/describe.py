"""«Describe the map»: words in six languages become three palettes of the vocabulary (pure Python).

A description is read for what it is about (historic centre, sea, risk...), its mood (night, autumn, pastel...),
the country it names and the colours it asks for. The palettes come from the vocabulary, so they are designed ones;
mood and colours then change them. Words nobody understood never stop the proposals: they follow the goal of the
map instead, and ``known`` says so. Nothing goes online.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .assistant.ask import HEX, colour_of
from .assistant.conversation import NEGATIONS, mood_variant
from .assistant.features import tokens
from .high_contrast import darken_to_contrast
from .map_goals import goal as goal_of
from .matching import _make_oklch, clean_hex, contrast_ratio, to_oklch
from .vocabulary import list_design_palettes

LIMIT = 400
# id: (label, palettes best first, beginnings of words without accents, whole words)
SUBJECTS = {
    'historic': ('centro storico', ('pietra_calcarea', 'carta_archivio', 'porto_imbrunire'),
                 'storic mediev rinasc barocc borg monument patrimon heritage histor altstadt denkmal mittelalt cultur kultur '
                 'castell castle castillo chatea castelo schloss chies church kirch eglise iglesia igreja archeol archaeol arqueol '
                 'museo museum musee museu architett architec architekt arquitect arquitet', 'casco duomo dom'),
    'sea': ('mare e coste', ('litorale', 'bandiera_grecia', 'porto_imbrunire'),
            'spiagg cost coast kust kuest beach strand plage playa praia lungomar isol island insel ilha harbo hafen marin marit '
            'ocean ozean lagun seaside litoral littoral',
            'mare mari sea seas meer mer mers mar mares ile iles isla islas porto porti port ports puerto portos'),
    'water': ('acque', ('delta', 'aqua_2027_urban', 'litorale'),
              'fium fluv lagh acqu idro idri canal torrent ruscell bacin river lake stream creek water wasser fluss fluess gewaess '
              'riviere fleuv embals ribeir wetland hydro', 'lago lac lacs see seen eau eaux rio rios agua aguas lagos'),
    'nature': ('verde e natura', ('abetaia', 'delta', 'uliveto'),
               'parc park bosc forest foret florest natur giardin garden jardin jardim riserv reserv habitat biodiv ecolog ambient '
               'umwelt environ wald waeld gruenfl alber baum wood tree arbre arbol arvor bosqu', 'verde verdi vert verts green'),
    'mountain': ('montagna', ('abetaia', 'bandiera_austria', 'carta_archivio'),
                 'montagn mountain montan sentier escurs trek hiking wander gebirg randonn sender rifug vette dolomit',
                 'monte monti alpi alps alpen alpes berg berge trail trails hike'),
    'farm': ('campagna e agricoltura', ('uliveto', 'vigna_autunno', 'orto_settembre'),
             'agri rural campagn countrys vign viney vined vinha weinb uliv oliv coltiv cultiv farm crop landwirt laendl ackerb '
             'champ frutt orchard huert horta', 'campi campo wine wein vin vino vinho orto orti'),
    'urban': ('città e urbanistica', ('nebbia_urbana', 'inchiostro', 'aqua_2027_urban'),
              'citt urban quartier edific palazz residen building stadt staedt ciudad cidad barrio bairro district distrit '
              'zonizz zoning catast pianific planung batim gebaeud wohn lottizz municip',
              'city cities town ville villes case casa casas house houses haus prg comune comuni'),
    'industry': ('industria ed energia', ('reti', 'nebbia_urbana', 'inchiostro'),
                 'industr fabbric factor fabrik logistic logistik energ impiant infrastr elettr electr elektr', 'usine usines'),
    'mobility': ('strade e mobilità', ('reti', 'inchiostro', 'nebbia_urbana'),
                 'strad traffic trafic traspor transp mobil cicl cycl bicic ferrov stazion rail railw treni train strass verkehr '
                 'fahrrad radweg pist carreter estrad rodov parchegg parking parkpl pedon pedest aeroport airport flughaf '
                 'aeropuer autob autost circul movilid', 'bici bike bikes bus metro tram road roads street streets velo velos vie rotte '
                 'route routes rue rues calle calles rua ruas bahn'),
    'tourism': ('turismo', ('pietra_calcarea', 'agrumeto', 'litorale'),
                'turis touris visit vacan holiday urlaub reise viagg voyag viaje viagem travel hotel ristor restaur restaurant locali '
                'itinerar', 'tour tours cibo food guida'),
    'services': ('servizi pubblici', ('sicura', 'nebbia_urbana', 'inchiostro'),
                 'scuol school schul ecole escuel escola ospedal hospit krankenh hopita sanit salut serviz servic servici farmac '
                 'pharma apothek gesund health', 'sante salud saude'),
    'people': ('popolazione', ('sicura', 'nebbia_urbana', 'inchiostro'),
               'popolaz populat demograf demogr abitant habitant census censim reddit bevoelk poblac popula einwohn', 'income'),
    'risk': ('rischi', ('base_rischio', 'nebbia_urbana', 'inchiostro'),
             'risch risk risik risqu riesg risc alluv flood hochwas inond inund incend wildfir hazard pericol sism terremot '
             'earthqu emergen emergenz allert vulnerab', 'frana frane gefahr'),
    'climate': ('clima e ambiente misurato', ('base_rischio', 'inchiostro', 'nebbia_urbana'),
                'temperat clima klima calor hitze chaleur inquin pollut pollu schadst contamin precipit piogg ozon rumor',
                'heat noise laerm bruit ndvi rain pm lst uhi'),
}
# moods: (label, palettes, what it does to every palette, beginnings, whole words)
STYLES = {
    'night': ('notte', ('notte',), ('night',), 'nott night nacht naecht noctur nuit scur dunk sombr oscur escur',
              'dark noche noches noite noites buio'),
    'vintage': ('carta antica', ('carta_archivio', 'pietra_calcarea', 'porto_imbrunire'), (),
                'vintag antic antiq antig antik ancien vecchi alte seppi sepia', 'retro old vieux vieille viejo vieja velho'),
    'pastel': ('toni pastello', ('aqua_2027_coastal', 'glicine', 'agrumeto'), ('muted', 'lighter'),
               'pastel tenu delicat zart suav sanft', 'soft doux douce douces leggera leggeri light'),
    'vivid': ('toni vivaci', ('aqua_2027_urban', 'agrumeto', 'bandiera_spagna'), ('vivid',),
              'vivac vivid vibr brillant bright allegr lebend kraeft lebhaft', 'bold vif vifs vive vives accesi accesa vivo vivos'),
    'sober': ('sobrio', ('inchiostro', 'nebbia_urbana', 'glicine'), ('muted',),
              'sobri sober elegan minimal neutr sempl simpl schlicht einfach sencill profess pulit nuecht', 'clean sobre sobres'),
    'warm': ('toni caldi', ('pietra_calcarea', 'vigna_autunno', 'bandiera_spagna'), ('warmer',), 'cald warm chaud calid quent', ''),
    'cool': ('toni freddi', ('nebbia_urbana', 'bandiera_svezia', 'aqua_2027_coastal'), ('cooler',),
             'fredd kalt kuehl froid fresc', 'cold cool frio fria frios frias'),
    'autumn': ('autunno', ('vigna_autunno', 'orto_settembre', 'carta_archivio'), (), 'autun autum automn herbst otono outon', 'fall'),
    'winter': ('inverno', ('nebbia_urbana', 'bandiera_austria', 'inchiostro'), ('cooler',),
               'invern winter hiver invier schnee neig', 'neve snow nieve'),
    'spring': ('primavera', ('glicine', 'agrumeto', 'aqua_2027_coastal'), (), 'primav fruehl printem', 'spring'),
    'summer': ('estate', ('litorale', 'agrumeto', 'bandiera_spagna'), (), 'estat estiv summer sommer veran verao', 'ete'),
    'sunset': ('tramonto', ('porto_imbrunire', 'vigna_autunno', 'bandiera_spagna'), ('warmer',),
               'tramont sunset sonnenunt imbrun crepus daemmer atardec entardec', 'dusk'),
    'readable': ('leggibile da tutti', ('sicura', 'inchiostro', 'aqua_2027_accessible'), (),
                 'daltoni accessib barrieref colorbl farbenbl leggibil lisibl legib lesbar', ''),
}
PLACES = {
    'italia': 'ital firenz florenc venez veni napol tosc sicil sardeg puglia torino bologn', 'francia': 'franci france franc frankr paris parig',
    'germania': 'german deutsch allemag aleman tedesc berlin muench munich', 'spagna': 'spagn spain spani espan espagn madrid barcel sivigl sevil',
    'portogallo': 'portog portug lisb', 'austria': 'austri oesterr autrich vienn wien salisb salzb',
    'grecia': 'greci greec grec greek griech athen atene', 'paesi_bassi': 'oland holland niederl netherl amsterd',
    'svezia': 'svez swed schwed sued suec stoccol stockh estocol', 'irlanda': 'irland ireland irish irlan dublin',
}
PLACE_WORDS = {'roma': 'italia', 'rome': 'italia', 'rom': 'italia', 'milano': 'italia', 'milan': 'italia', 'viena': 'austria'}
PLACE_NAMES = {'italia': 'Italia', 'francia': 'Francia', 'germania': 'Germania', 'spagna': 'Spagna', 'portogallo': 'Portogallo',
               'austria': 'Austria', 'grecia': 'Grecia', 'paesi_bassi': 'Paesi Bassi', 'svezia': 'Svezia', 'irlanda': 'Irlanda'}
GREY = '#8A9499'
SCIENTIFIC = {'people', 'risk', 'climate'}
MORE_COLOURS = {'#C9A227': 'oro gold dorat golden dore doree dorad dourad ouro', '#FFFFFF': 'bianc white weiss blanc branc'}
COLOUR_NAMES = {'#C0392B': 'rosso', '#2F78B7': 'blu', '#4F8A4B': 'verde', '#E0B93A': 'giallo', '#D9822B': 'arancione', '#7D5BA6': 'viola',
                '#D77A9A': 'rosa', '#8A5A3B': 'marrone', '#8A9499': 'grigio', '#2B2F31': 'nero', '#1E8A86': 'turchese',
                '#D8C7A3': 'beige', '#C9A227': 'oro', '#FFFFFF': 'bianco'}
_ROLE_OF = {'#2F78B7': 'water', '#1E8A86': 'water', '#4F8A4B': 'green', '#FFFFFF': 'background', '#D8C7A3': 'built', '#8A9499': 'built'}
# ideas for who does not know what to write; every one is understood in the six languages (tested)
EXAMPLES = ('Centro storico', 'Fiumi e laghi', 'Mare e spiagge', 'Parchi e boschi', 'Piste ciclabili', 'Città di notte',
            'Vigneti in autunno', 'Carta antica', 'Toni pastello', 'Blu e oro')
_PHRASES = ((re.compile(r'\bisol[ae] di calore|\bheat islands?|\bwarmeinseln?|\bilots? de chaleur|\bislas? de calor|\bilhas? de calor', re.I), 'calore'),
            (re.compile(r'\bpaesi bassi|\bpays[- ]bas|\bpa[ií]ses ba(?:jos|ixos)', re.I), 'olanda'),
            (re.compile(r'\bscala di grigi|\bgr[ae]y ?scale|\bgraustufen|\bniveaux de gris|\bescala de gris(?:es)?|\btons de cinza', re.I), 'bianco nero'))


def _find(word, table, stems_at, words_at):
    """(id, length of the matching beginning) of the entry that explains most of the word."""
    best = (None, 0)
    for key, row in table.items():
        if word in row[words_at].split():
            return key, 99
        for stem in row[stems_at].split():
            if len(stem) > best[1] and word.startswith(stem):
                best = (key, len(stem))
    return best


def _almost(word):
    """The table and entry a mistyped word was probably meant for: 'storcio' -> historic."""
    best = (None, None, .84)
    for table, at in ((SUBJECTS, 2), (STYLES, 3)):
        for key, row in table.items():
            for stem in row[at].split():
                if len(stem) > 4 and word[0] == stem[0]:
                    ratio = max(SequenceMatcher(None, word[:len(stem) + n], stem).ratio() + (.02 if len(stem) > 5 else 0) for n in (0, 1))
                    if ratio > best[2]:
                        best = (table, key, ratio)
    return best[:2]


def _colour(word):
    more = next((h for h, stems in MORE_COLOURS.items() if any(
        word == s or (len(s) > 4 and word.startswith(s) and len(word) <= len(s) + 2) for s in stems.split())), None)
    return more or colour_of(word)


def read(text):
    """{'subjects','styles','places','colours','hex','words','known','labels'}: what the description says, in its order."""
    raw = str(text or '').strip()
    if len(raw) > LIMIT:
        raise ValueError('Testo troppo lungo (massimo 400 caratteri).')
    found = {'subjects': [], 'styles': [], 'places': [], 'colours': [], 'labels': [], 'words': set()}
    code = HEX.search(raw)
    found['hex'] = clean_hex(code.group(0)) if code else None
    raw = HEX.sub(' ', raw)
    for pattern, plain in _PHRASES:
        raw = pattern.sub(plain, raw)
    words = tokens(raw, 80)

    def add(kind, key, label):
        if key not in found[kind]:
            found[kind].append(key)
            found['labels'].append(label)
    skip = 0
    for at, word in enumerate(words):
        # Portuguese "no" is "in the" ("vinhas no outono"): it refuses only at the start
        if word in NEGATIONS and (word != 'no' or at == 0):     # "non troppo scura", "without red": the next words are not wanted
            skip = 3
            continue
        skip -= 1
        if skip >= 0 and len(word) > 2:
            hit = _find(word, STYLES, 3, 4)[0] or _find(word, SUBJECTS, 2, 3)[0] or _colour(word)
            skip = 0 if hit else skip
            continue
        found['words'].add(word)
        place = PLACE_WORDS.get(word) or next((p for p, stems in PLACES.items() if any(word.startswith(s) for s in stems.split())), None)
        subject, sure = _find(word, SUBJECTS, 2, 3)
        style, style_sure = _find(word, STYLES, 3, 4)
        colour = _colour(word) if max(sure, style_sure) < 5 or word in SUBJECTS['nature'][3].split() else None
        if place:
            add('places', place, PLACE_NAMES[place])
        elif colour:
            add('colours', colour, COLOUR_NAMES[colour])
        elif style and style_sure >= sure:
            add('styles', style, STYLES[style][0])
        elif subject:
            add('subjects', subject, SUBJECTS[subject][0])
        elif len(word) > 5:
            table, key = _almost(word)
            if table:
                add('subjects' if table is SUBJECTS else 'styles', key, table[key][0])
    if found['colours'] == ['#4F8A4B'] and not found['subjects']:       # "verde" alone is the subject, not a tint
        found['colours'], found['subjects'], found['labels'] = [], ['nature'], [
            SUBJECTS['nature'][0] if label == 'verde' else label for label in found['labels']]
    if found['hex']:
        found['labels'].append(found['hex'])
    found['known'] = bool(found['labels'])
    return found


def _rank(found, entries, goal):
    """The palettes of the vocabulary, the most fitting first."""
    score = {entry['id']: 0.0 for entry in entries}

    def vote(ids, first):
        for place, short in enumerate(ids):
            if 'es_' + short in score:
                score['es_' + short] += max(1.0, first - place)
    for place, key in enumerate(found['subjects']):
        vote(SUBJECTS[key][1], (4 if key in SCIENTIFIC else 3) - .1 * place)       # data to read: a quiet base first
    for key in found['styles']:
        vote(STYLES[key][1], 3.4)
    if GREY in found['colours']:
        vote(('grigio_bugiardo',), 3.2)
    for key in found['places']:
        vote(('bandiera_' + key,), 4)
    for entry in entries:
        name = {w for w in tokens(entry['name']) if len(w) > 2}
        if name and name <= found['words']:               # the palette called by its name
            score[entry['id']] += 6
    first = max(entries, key=lambda e: score[e['id']])
    near = set(first.get('sectors', ())) - {'cartographic_art'} if score[first['id']] else set()
    wanted = set(goal_of(goal)['sectors']) or {'urban_planning', 'landscape', 'environment'}

    def fill(entry):
        special = bool(entry.get('group') == 'envirostyle_bandiere' or entry['id'] == 'es_notte' or entry.get('user_authored'))
        sectors = set(entry.get('sectors', ()))
        return len(sectors & near) + .5 * len(sectors & wanted) - 9 * special
    order = {entry['id']: i for i, entry in enumerate(entries)}
    return sorted(entries, key=lambda e: (-score[e['id']], -fill(e), order[e['id']]))


def night(colors):
    """The same hues on a dark ground: light roads, a bright accent, surfaces one step above the ground."""
    levels = {'background': (.205, .025), 'built': (.345, .035), 'water': (.40, .075), 'green': (.42, .06), 'accent': (.80, .13)}
    out = {}
    for role, (light, chroma) in levels.items():
        _l, c, h = to_oklch(colors[role])
        out[role] = _make_oklch(light, min(chroma, max(c, .012)), h)
    out['roads'] = _make_oklch(.76, .015, to_oklch(colors['roads'])[2])
    return {role: out.get(role, value) for role, value in colors.items()}


def _paint(colors, asked):
    """The colours named in the description, each on the role it suits; the others go to accent, then buildings."""
    out = dict(colors)
    dark = to_oklch(out['background'])[0] < .5
    if '#FFFFFF' in asked and '#2B2F31' in asked:       # black and white
        for role, value in out.items():
            out[role] = _make_oklch(to_oklch(value)[0], 0, 0)
        if not dark:
            out.update(background='#FFFFFF', accent='#2B2F31')
        asked = [c for c in asked if c not in ('#FFFFFF', '#2B2F31')]
    free = ['accent', 'built']
    for colour in asked:
        light, chroma, hue = to_oklch(colour)
        role = _ROLE_OF.get(colour) or (free.pop(0) if free else None)
        if role is None or (role == 'background' and dark):
            continue
        if role == 'background':
            out[role] = '#FFFFFF'
        elif role == 'accent':
            out[role] = darken_to_contrast(colour, [out['background']], minimum=3.0)
            if len(asked) == 1 and chroma > .03 and not dark:            # one colour only: the whole map takes its tint
                out['built'] = _make_oklch(max(.88, to_oklch(out['built'])[0]), .035, hue)
                out['background'] = _make_oklch(.975, .012, hue)
        else:
            own = to_oklch(out[role])[0]
            out[role] = _make_oklch(own if role == 'built' else (own + light) / 2, min(chroma, .05) if role == 'built' else chroma, hue)
    out['roads'] = darken_to_contrast(out['roads'], [out['background']], minimum=3.0)
    return out


def _hex_role(found):
    for key in found['subjects']:
        if key in ('water', 'sea'):
            return 'water'
        if key in ('nature', 'farm', 'mountain'):
            return 'green'
    return 'accent'


def propose(text, goal='generic', count=3, entries=None):
    """{'found', 'scientific', 'goal', 'proposals'}. A proposal: id, name, labels (Italian, what was changed), colors,
    'entry' (the vocabulary palette when it is used as it is, else None), water_scheme."""
    if not str(text or '').strip():
        raise ValueError('Scrivi una parola o inserisci un colore HEX.')
    found = read(text)
    if entries is None:
        entries = [e for e in list_design_palettes() if e.get('variant') != 'high_contrast']
    chosen = _rank(found, entries, goal)[:count]
    moods = [m for key in found['styles'] for m in STYLES[key][2]]
    out = []
    for entry in chosen:
        preset = {'name': entry['name'], 'colors': {k: clean_hex(v) for k, v in entry['map_roles'].items()}}
        labels = []
        if 'night' in moods and to_oklch(preset['colors']['background'])[0] > .5:
            preset['colors'] = night(preset['colors'])
            labels.append(STYLES['night'][0])
        for mood in dict.fromkeys(m for m in moods if m != 'night'):
            changed = mood_variant(preset, mood)
            if changed:
                preset = {'name': entry['name'], 'colors': changed['colors'], 'mood_labels': []}
                labels.append(changed['mood_labels'][-1])
        if found['colours'] and not (found['colours'] == [GREY] and entry['id'] == 'es_grigio_bugiardo'):      # already grey
            preset['colors'] = _paint(preset['colors'], found['colours'])
            labels += [COLOUR_NAMES[c] for c in found['colours']]
        if found['hex']:                        # the exact colour, never adjusted
            preset['colors'] = {**preset['colors'], _hex_role(found): found['hex']}
            labels.append(found['hex'])
        same = preset['colors'] == {k: clean_hex(v) for k, v in entry['map_roles'].items()}
        out.append({'id': entry['id'], 'name': entry['name'], 'labels': labels, 'colors': preset['colors'],
                    'subtitle': entry.get('use', ''), 'water_scheme': entry.get('water_scheme', 'adriatic'),
                    'entry': entry if same else None,
                    'warnings': ['Il colore richiesto è poco visibile sullo sfondo: serve un contorno.']
                    if found['hex'] and contrast_ratio(found['hex'], preset['colors']['background']) < 3 else []})
    if found['hex']:
        from .harmony_builder import proposal
        out.insert(1, {**proposal(found['hex']), 'labels': [], 'entry': None})
    return {'found': found, 'scientific': bool(SCIENTIFIC & set(found['subjects'])), 'goal': goal, 'proposals': out}
