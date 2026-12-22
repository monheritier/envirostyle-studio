"""Fix the weak labels of opendata.jsonl before training (role task only).

A title's label comes from the theme query that found it, so place names and
look-alike words slip in: "Schulen im Landkreis Ludwigslust-Parchim" was found
by "park", "Atti amministrativi - Comune di Laghi" by "laghi". These rules read
the title only, never the model's answer, and apply to training and test rows
alike, so the evaluation stays honest. Returns the new label, or None to drop a
row that is not a map layer at all (election results, budgets, staff lists).
"""
import re
import unicodedata


def _norm(text):
    text = unicodedata.normalize('NFKD', text.replace('ß', 'ss')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


# not a map layer: tables about people, money, documents
NOT_A_LAYER = re.compile(
    r'\b(elezion\w*|eleicoes|votos?|abstencao|atti amministrativi|compte administratif|budget|bilancio'
    r'|titolari di incarichi|pubblicazioni|digital library|personale dipendente|paro registrado'
    r'|knowledge graph|speeches|trajectories|sportello|iscrizioni|ricoveri|konsultationsinzidenz'
    r'|fussabdrucke|gebuhren|programma di esercizio|validations|data dump|dati aperti comunali|padron'
    r'|registro de consejos|produccion planta|exposition populations|seleccion sexual|arretes|resolutionen'
    r'|sicherheitsuntersuchung|abitanti|popolazione)\b')
# noise maps along roads and railways are measured values, not the network
NOISE = re.compile(r'\b(bruit\w*|larm\w*|ruido|noise|rumore|acustic\w*|sonores?|lden|lnight|nachtlarm\w*)\b')
# measuring stations and counts: values at a place, not the theme around it
MEASURE = re.compile(r'messstelle|\b(pegel|wasserstand|qualite|temperature?|temperatura|precipitazion\w*'
                     r'|niederschlag\w*|rainfall|monitoraggio|counts?|comptage|footfall|zahlstelle)\b')
POI = re.compile(r'\b(schulen|apotheken|scuol\w*|ecoles?|escuelas?|lycees|arrets?|fermat\w*|paradas?'
                 r'|haltes?|stops)\b')
CYCLE = re.compile(r'\b(ciclavel|ciclabil\w*|cycling|cyclable\w*|radweg\w*|radverkehr\w*)\b')


def clean_role(text, label):
    t = _norm(text)
    if NOT_A_LAYER.search(t):
        return None
    if NOISE.search(t) or MEASURE.search(t):
        return 'other'
    if label != 'built' and POI.search(t):
        return 'poi'
    if label == 'rail' and CYCLE.search(t):
        return 'roads'
    return label
