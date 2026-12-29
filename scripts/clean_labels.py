"""Fix the weak labels of opendata.jsonl before training (role task only).

A title's label comes from the theme query that found it, so place names and
look-alike words slip in: "Schulen im Landkreis Ludwigslust-Parchim" was found
by "park", "Atti amministrativi - Comune di Laghi" by "laghi". These rules read
the title only, never the model's answer, and apply to training and test rows
alike, so the evaluation stays honest. Returns the new label, or None to drop a
row that is not a map layer at all (election results, budgets, staff lists).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'envirostyle_qgis'))
from envirostyle.assistant.role_words import MEASURES, PARTS, norm as _norm, themes  # noqa: E402


# not a map layer: tables about people, money, documents
NOT_A_LAYER = re.compile(
    r'\b(elezion\w*|eleicoes|votos?|abstencao|atti amministrativi|compte administratif|budget|bilancio'
    r'|titolari di incarichi|pubblicazioni|digital library|personale dipendente|paro registrado'
    r'|knowledge graph|speeches|trajectories|sportello|iscrizioni|ricoveri|konsultationsinzidenz'
    r'|fussabdrucke|gebuhren|programma di esercizio|validations|data dump|dati aperti comunali|padron'
    r'|registro de consejos|produccion planta|exposition populations|seleccion sexual|arretes|resolutionen'
    r'|sicherheitsuntersuchung|abitanti|popolazione|notas de leitura|huella de carbono|personale|protokoll|sitzung)\b')
# noise maps along roads and railways are measured values, not the network
NOISE = re.compile(r'\b(bruit\w*|larm\w*|ruido|noise|rumore|acustic\w*|sonores?|lden|lnight|nachtlarm\w*)\b')
# measuring stations and counts: values at a place, not the theme around it
MEASURE = re.compile(r'messstelle|\b(pegel|wasserstand|qualite|temperature?|temperatura|precipitazion\w*'
                     r'|niederschlag\w*|rainfall|monitoraggio|counts?|comptage|footfall|zahlstelle)\b')
POI = re.compile(r'\b(schulen|apotheken|scuol\w*|ecoles?|escuelas?|lycees|arrets?|fermat\w*|paradas?'
                 r'|haltes?|stops)\b')
# a title found by a rail query must say something about rail; otherwise the query matched a look-alike word
RAIL = re.compile(r'ferrov|ferroviar|\brail|bahn|schien|\btram|tranvi|metro\b|\bmetro|ferrocarril|ferre|gleis|\btrain'
                  r'|electrico|eletrico|comboio|\bfer\b|\bferro\b|\blgv\b|transilien|sncf|ratp|\brfi\b')
ROAD = re.compile(r'\b(strad\w*|viari\w*|viabilita|road\w*|strass\w*|route\w*|rue|calle\w*|carretera\w*|estrada\w*'
                  r'|bus\w*|autobus\w*)\b')
CYCLE = re.compile(r'\b(ciclavel|ciclabil\w*|cycling|cyclable\w*|radweg\w*|radverkehr\w*)\b')


def believed_role(text, label):
    """clean_role(), then the theme must be written in the title; a title about one other theme takes that one."""
    label = clean_role(text, label)
    if label is None:
        return None
    found = themes(text)
    if 'count' in themes(text, MEASURES):      # families by district, loans of the libraries: tables, not places
        return 'other'
    if label in found or (label == 'other' and (NOISE.search(_norm(text)) or MEASURE.search(_norm(text)))):
        return label
    return found.pop() if len(found) == 1 and found != {'boundary'} else None


def believed_part(text, label):
    found = themes(text, PARTS)
    return label if label in found else None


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
    if label == 'rail' and not RAIL.search(t):
        return 'roads' if ROAD.search(t) else None
    return label
