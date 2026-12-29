"""Ask EnviroStyle: a question gets the right page of the guide, a request gets a proposal (pure Python).

A small model of our own ships with the plugin (ask_model.json, trained by scripts/train_ask.py):
'topic' says which page of the guide answers, 'intent' what a request wants to change on the map.
No LLM, nothing online. When neither is sure, it says so. What a phrase meant is learned only when the user says it
(lessons.py), on their computer and with the Assistant on.
"""
from __future__ import annotations

import json
import re
from itertools import combinations
from pathlib import Path

from .ask_words import CONCEPTS
from .conversation import find_layers, find_roles, interpret, split_clauses, style_constraints
from .features import _add, _grams, tokens
from .lessons import MEANINGS, marks, request_lesson
from .linear import SoftmaxModel
from .request_words import request_features, settle

MODEL = Path(__file__).with_name('ask_model.json')
TOPIC_SURE = .45         # below: the answer is offered as a guess, with the runner-up
TOPIC_MIN = .2           # below: "I did not understand"
INTENT_SURE = .6
# words that say nothing about the subject, in the six languages of the interface
STOP = set("""a ad al alla alle allo ai agli anche che chi ci come con cosa cui da dal dalla dei del della delle dello di dove e ed
è faccio fa fare gli ho il in io la le lo ma me mi mia mie miei mio modo ne nel nella non o per piu più posso potrei puoi qual quale
quali quando se serve si sono su sulla sul te ti tu tutto un una uno vorrei voglio possibile spieghi devo ha hanno c è
an and any are as at be can could do does for from get give have how i if is it its like me my need of on or please should show so
that the there this to us want was we what when where which who why will with would you your possible
aber als am auf aus bei bin bitte das dass dem den der des die dir du ein eine einem einen einer es für gibt haben hat ich ihr im ist
kann kannst können mein meine meinem meinen meiner mich mir mit möchte nicht oder sein sie sind und von war was welche wenn wer wie
wird wo zeig zu zum zur
au aux avec ce ces cette comment dans de des du elle en est et être faire il ils j je l les leur ma mais mes moi mon montre n ne nous
où par pas peux plus pour puis qu que quel quelle quels qui s sa ses son sont sur t un une veux vous y a d
al algo como cómo con cual cuál de del donde dónde el en es esta este está hay la las lo los más me mi mis no para pero por puedo que qué
quiero se ser si sin sobre su sus te tengo un una unos y ya enséñame posible quisiera
ao aos as com da das do dos em essa este eu há isto meu meus minha muito na não nas no nos num numa o onde os ou para pelo por posso
quais quero são sem ser seu só sua tem um uma mostra possível""".split())
QUESTION = re.compile(r'\?|^\s*(?:come|dove|cosa|che cos|perché|perche|qual|quando|si può|è possibile|a cosa|how|where|what|why|which|'
                      r'when|is it|are there|can i|do i|wie|wo|was|warum|welche|gibt es|kann ich|comment|où|quoi|pourquoi|quel|'
                      r'y a-t-il|est-ce|puis-je|cómo|dónde|qué|por qué|cuál|hay|puedo|como|onde|o que|porque|qual|há|posso)\b', re.I)
NO_CHANGE = ('unknown', 'note')
ASSISTANT = re.compile(r'\b(?:assistent[ei]?|assistant|asistente)\b', re.I)
HEX = re.compile(r'#[0-9a-fA-F]{6}\b')
# colour words -> a colour that reads on a map, not the pure one; beginnings of words, accents removed
COLOURS = (
    ('#C0392B', 'ross red rot rote roten rouge rojo roja vermelh'), ('#2F78B7', 'blu blue blau bleu azul azzurr celest'),
    ('#4F8A4B', 'verd green gruen vert verte'), ('#E0B93A', 'giall yellow gelb jaune amarill amarel'),
    ('#D9822B', 'aranci orange naranj laranj'), ('#7D5BA6', 'viola purple violet lila morad rox'),
    ('#D77A9A', 'rosa pink rose'), ('#8A5A3B', 'marron brown braun brun castan'),
    ('#8A9499', 'grigi gray grey grau gris cinz cinzent'), ('#2B2F31', 'nero nera neri nere black schwarz noir negr pret'),
    ('#1E8A86', 'turches turquoise teal tuerkis turques'), ('#D8C7A3', 'beige sabbia sand arena areia'),
)


_STEMS = [(stem, concept) for concept, words in CONCEPTS.items() for stem in tokens(words, 200)]


def concepts(word):
    """The concepts a word belongs to; very short beginnings must be almost the whole word."""
    return {concept for stem, concept in _STEMS
            if word.startswith(stem) and (len(stem) > 3 or len(word) <= len(stem) + 2)}


def concept_features(found):
    out = {'k:' + concept: 1.0 for concept in sorted(found)}
    for a, b in combinations(sorted(found), 2):
        out['kk:' + a + '+' + b] = .4
    out['bias'] = .3
    return out


def question_features(text, only_concepts=False):
    """The concepts a question talks about, plus the words and word pieces that carry the subject."""
    words = tokens(text, 40)
    kept = [w for w in words if w not in STOP] or words
    out, found = {}, set()
    for i, word in enumerate(kept):
        found |= concepts(word)
        if only_concepts:
            continue
        _add(out, 'w:' + word, .6)
        for g in _grams(word):
            _add(out, 'tc:' + g, .1)
        if i:
            _add(out, 'b:' + kept[i - 1] + '_' + word, .3)
    out.update(concept_features(found))
    return out


class AskModel:
    """The bundled model; ``predict_intent`` makes it usable by conversation.interpret()."""

    def __init__(self, data):
        if data.get('format') != 'envirostyle-ask':
            raise ValueError('Il file non è un modello EnviroStyle.')
        self.topic = SoftmaxModel.from_dict(data['tasks']['topic'])
        self.intent = SoftmaxModel.from_dict(data['tasks']['intent'])
        self.metrics = data.get('metrics') or {}
        self.taught = None              # what the user said their phrases mean, when the Assistant is on

    def topics(self, text):
        """[(topic, probability)], best first."""
        p = self.topic.proba(question_features(text))
        return sorted(p.items(), key=lambda kv: -kv[1])

    def intents(self, text):
        features = {**request_features(text), **marks(request_lesson(text, None))}
        return self.intent.proba(features, extra=self.taught)

    def predict_intent(self, text):
        p = self.intents(text)
        best = max(p, key=p.get)
        return settle(text, best, p[best]) if p[best] >= INTENT_SURE else ('unknown', p[best])


_LOADED = None


def load():
    global _LOADED
    if _LOADED is None:
        _LOADED = AskModel(json.loads(MODEL.read_text(encoding='utf-8')))
    return _LOADED


class Told:
    """In place of the model when the user has said what the phrase means."""

    def __init__(self, intent):
        self.intent = intent

    def predict_intent(self, _text):
        return self.intent, 1.0


def meaning(text, model=None):
    """(what one single phrase was taken for, how sure) when it can be told to mean something else, or None."""
    if len(split_clauses(text)) != 1:
        return None
    intent, p = (model or load()).predict_intent(text)
    return (intent, p) if intent in MEANINGS else None


def guesses(text, layers=(), model=None, skip=(), least=0.0):
    """Up to three other things the phrase may mean, likeliest first; the ones about a subject only if it names one."""
    if len(split_clauses(text)) != 1:
        return []
    words = tokens(text, 40)
    subject = bool([r for r in find_roles(words) if r != 'labels'] or find_layers(words, layers))
    p = (model or load()).intents(text)
    allowed = [m for m in MEANINGS if m not in skip and p.get(m, 0) >= least and (m in ('emphasize', 'deemphasize')) <= subject]
    return sorted(allowed, key=lambda m: -p.get(m, 0))[:3]


def colour_of(word):
    """The colour a word names ("rosse", "grey"), or None."""
    return next((hex_ for hex_, stems in COLOURS
                 if any(word.startswith(stem) and len(word) <= len(stem) + 2 for stem in stems.split())), None)


def paint_ops(text, layers, refused=None):
    """'strade rosse', 'il fiume #2B7FB8': one colour for the layers named, when they may take it.
    Layers whose colours mean something (classes, values) go in ``refused``."""
    ops = []
    for clause in split_clauses(text):
        code = HEX.search(clause)
        words = tokens(HEX.sub(' ', clause), 40)
        if any(style_constraints(words)):       # "i parchi restano verdi" keeps a family, it does not paint
            continue
        things = [w for w in words if not colour_of(w)]     # "strade verdi" is about roads, not parks
        named = find_layers(things, layers)
        roles = set(find_roles(things))
        colour = code.group(0).upper() if code else next(filter(None, map(colour_of, words)), None)
        targets = named or [layer for layer in layers if layer.get('role') in roles]
        free = [layer for layer in targets if not layer.get('protected')]
        if colour and refused is not None:
            refused += [layer['name'] for layer in targets if layer.get('protected')]
        if colour and free:
            ops.append({'op': 'paint', 'color': colour, 'ids': [layer['id'] for layer in free], 'on': True,
                        'confidence': 1.0, 'text': 'Colore {color} per: {layers}',
                        'params': {'color': colour, 'layers': ', '.join(layer['name'] for layer in free)}})
    return ops


def answer(text, layers=(), palettes=(), model=None):
    """{'ops': changes to propose, 'topics': pages of the guide, best first, 'sure': bool, 'question': bool,
    'refused': names of the layers asked for that keep their colours}.

    A request ("rivers more visible") gives ops; a question ("how do I export the legend?") gives a page.
    Both can be there: "how do I make the roads stand out?" gets the proposal and the page."""
    model = model or load()
    ranked = [(t, p) for t, p in model.topics(text)]
    question = bool(QUESTION.search(text))
    refused = []
    ops = paint_ops(text, layers, refused)
    if not ops and not refused:
        ops = [op for op in interpret(text, model, layers, palettes) if op['op'] not in NO_CHANGE]
    best, p = ranked[0]
    if question and best != 'other' and p >= TOPIC_SURE and not any(op.get('role') or op['op'] in ('palette', 'paint') for op in ops):
        ops = []                # "how do I check readability?" asks where, not to do it now
    topics = [t for t, q in ranked[:3] if t != 'other' and q >= TOPIC_MIN]
    if best == 'other' and p >= TOPIC_SURE:
        topics = []
    if not ops and ASSISTANT.search(text):         # its own name: no model needed to find its page
        return {'ops': [], 'topics': ['assistant'] + topics[:2], 'sure': True, 'question': question, 'refused': refused}
    return {'ops': ops, 'topics': topics, 'sure': best != 'other' and p >= TOPIC_SURE, 'question': question, 'refused': refused}
