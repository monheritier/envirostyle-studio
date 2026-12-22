"""What a layer is about, read from its name and from the values in its attribute table (pure Python).

Layer names are often arbitrary ("tavola_12", "layer3"), but the table usually says it:
``landuse = grass / forest / park``, ``fclass = park``, a ``nome`` column full of "Parco ...", "Giardini ...".
A role is proposed only when most of the sampled values agree, so a mixed land-use table stays unresolved.
Only green spaces and water are recognised here: wrong guesses on those two are the ones a reader notices.
"""
from __future__ import annotations

from .assistant.features import tokens

GREEN_STEMS = ('parc', 'park', 'verd', 'green', 'gruen', 'bosc', 'forest', 'foret', 'wood', 'wald', 'bosque', 'floresta',
               'giardin', 'garden', 'jardin', 'jardim', 'garten', 'prat', 'meadow', 'wiese', 'pradera', 'prado', 'grass',
               'erba', 'herbe', 'gras', 'boschi', 'selva', 'scrub', 'macchia', 'brughiera', 'heath', 'orchard', 'frutteto',
               'vigneto', 'vineyard', 'oasi', 'riserva', 'reserve', 'arboreto', 'baum', 'arbre', 'arbol',
               'recreation', 'ricreativ', 'vegetaz', 'vegetat', 'vegetac')
WATER_STEMS = ('acqua', 'acque', 'lago', 'laghi', 'lagun', 'fium', 'torrent', 'canal', 'water', 'river', 'lake', 'stream', 'reservoir',
               'wasser', 'fluss', 'riviere', 'fleuve', 'agua', 'wetland',
               'palude', 'stagn', 'pond', 'bacino', 'idro', 'hydro')
WATER_EXACT = ('see', 'eau', 'rio', 'mare', 'sea', 'bach', 'lac', 'mer')
GREEN_EXACT = ('tree', 'trees', 'natural', 'vert')
# words that look green but are not ("greenhouse" is a building, "verde" in "verdello"...)
NOT_GREEN = ('greenhouse', 'serra', 'parcheggio', 'parking', 'parcel', 'particella', 'park_ride')
# columns whose values describe the thing itself
CLASS_FIELDS = ('landuse', 'land_use', 'fclass', 'class', 'classe', 'type', 'tipo', 'kind', 'category', 'categoria',
                'cat', 'natural', 'leisure', 'uso', 'uso_suolo', 'usosuolo', 'descr', 'descrizione', 'description',
                'destinazione', 'funzione', 'tipologia', 'nome', 'name', 'denominazione', 'toponimo', 'label', 'code_desc',
                'clc_desc', 'label3', 'label2')
MAJORITY = .6
MIN_VALUES = 3


def _role_of_text(text):
    words = tokens(text, 10)
    if any(w.startswith(n) for w in words for n in NOT_GREEN):
        return None
    if any(w in WATER_EXACT or any(w.startswith(s) for s in WATER_STEMS) for w in words):
        return 'water'
    if any(w in GREEN_EXACT or any(w.startswith(s) for s in GREEN_STEMS) for w in words):
        return 'green'
    return None


def is_class_field(name):
    return str(name or '').strip().lower() in CLASS_FIELDS


def infer_role(name, values=(), geometry='polygon'):
    """('green' | 'water' | None, why): from the layer name first, then from the majority of table values."""
    by_name = _role_of_text(name)
    if by_name == 'green' and geometry == 'polygon':
        return 'green', 'name'
    if by_name == 'water' and geometry in ('line', 'polygon'):
        return 'water', 'name'
    sample = [str(v) for v in values if v not in (None, '') and str(v).strip()]
    if len(sample) < MIN_VALUES:
        return None, ''
    votes = {'green': 0, 'water': 0}
    for value in sample:
        role = _role_of_text(value)
        if role:
            votes[role] += 1
    role = max(votes, key=votes.get)
    if votes[role] / len(sample) >= MAJORITY:
        if role == 'green' and geometry != 'polygon':
            return None, ''
        if role == 'water' and geometry == 'point':
            return None, ''
        return role, 'values'
    return None, ''
