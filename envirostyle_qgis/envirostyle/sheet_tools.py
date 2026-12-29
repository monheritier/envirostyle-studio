"""Pure helpers of the printed sheets: legend areas (hydrology, fauna…) and the step of the coordinate grid."""
from __future__ import annotations

import math
import re

from .thematic_domains import normalise

# (key, Italian title, beginnings of words in the six interface languages); the first area that matches wins, so
# "rischio idraulico" is a risk and "acquedotto" is a network, not hydrology. '=' marks a whole word.
AREAS = (
    ('risk', 'Rischi e vincoli', 'risch risk risik risque riesg risc pericol hazard gefahr peligr perig alluvion flood inond inund '
     'hochwasser fran landslid erdrutsch desliz sism seismic seveso vincol constraint contamin'),
    ('networks', 'Reti e impianti', 'acquedott fognat fogna sewer kanalisation egout alcantarill esgot potab elettrodott power '
     'gasdott pipeline tubatur sottoserviz utilit energ solar fotovolt eolic antenn depurator rifiut waste residuo residuos'),
    ('fauna', 'Fauna', 'faun anima wildlife uccell avifaun =aves =ave bird vogel oiseau pajaro mammif mammal anfib rettil reptil pesc '
     'peces fish poisson tier nidific'),
    ('hydrology', 'Idrologia', 'idro idric hidr hydro quebrad =rivi rivo acqu acque agua eau wasser gewasser water fium rio rios river fluss fleuve rivier =seen '
     'torrent arroyo ruscell stream canal lago laghi lagh lagun lake lac see bacin cuenca basin pozz well falda acuifer aquifer '
     'sorgent manantial costa mare =mar'),
    ('vegetation', 'Vegetazione', 'veget bosc bosque forest foret wald alber arbol arvore tree baum arbre flora verd green =parc =parcs =parco '
     '=parchi =parque =parques =park =parks prat prad meadow wiese praton mangl humedal habitat giardin jardin garden'),
    ('mobility', 'Mobilità', 'strad road street strass route =rue calle vialid carreter estrad via viab ferrov rail ferrocarr bahn metro '
     'tram bus ciclab ciclov bike sentier sender path trilh aeroport airport parchegg parking estacion transport trasport'),
    ('soil', 'Suolo e rilievo', 'suol soil sol suelo solo boden geolog litolog litholog rilievo relief quota isoips curvel curvas '
     'contour nivel dem dtm pendenz slope pendient altim topogr uso land corine'),
    ('boundaries', 'Confini', 'confin boundar grenz limit frontier comun municip gemeind commune provinc region paroiss quartier '
     'barrio bairro distrit district stadtteil catast cadast'),
    ('urban', 'Opere urbane', 'urban edific museo museu museum buildin gebaud batiment constru obra opere works infrastr scuol school escuel ecole '
     'ospedal hospital civic servic serviz industr commerc resident lott parcel manzan predio cantier piazz plaza'),
)
OTHER = ('other', 'Altri temi')
TITLES = {key: title for key, title, _words in AREAS} | dict([OTHER])
ORDER = ('hydrology', 'vegetation', 'fauna', 'urban', 'mobility', 'networks', 'soil', 'risk', 'boundaries', 'other')
FROM_ROLE = {'water': 'hydrology', 'green': 'vegetation', 'built': 'urban', 'roads': 'mobility'}
_WORDS = {key: ([w for w in words.split() if w[0] != '=' and len(w) > 3],
                {w.lstrip('=') for w in words.split() if w[0] == '=' or len(w) <= 3}) for key, _t, words in AREAS}


def area_of(name, role=None):
    """The legend area a layer name talks about; ``role`` (water, green…) decides when no word does."""
    text = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', str(name or ''))
    words = [w for w in re.split(r'[^a-z]+', normalise(text)) if w]
    for key, _title, _all in AREAS:
        stems, whole = _WORDS[key]
        if any(w in whole or any(w.startswith(s) for s in stems) for w in words):
            return key
    return FROM_ROLE.get(role, 'other')


_DEGREES = [n / 3600 for n in (1, 2, 5, 10, 15, 30)] + [n / 60 for n in (1, 2, 5, 10, 15, 30)] + [1, 2, 5, 10, 15, 30, 45]


def grid_step(span, degrees=False, lines=5):
    """A round step that gives about ``lines`` lines over ``span`` (map units, or degrees)."""
    if not span or not math.isfinite(span) or span <= 0:
        return 0.0
    ideal = span / lines
    if degrees and ideal >= _DEGREES[0]:
        return min(_DEGREES, key=lambda s: abs(math.log(s / ideal)))
    power = 10 ** math.floor(math.log10(ideal))
    return min((n * power for n in (1, 2, 5, 10)), key=lambda s: abs(math.log(s / ideal)))
