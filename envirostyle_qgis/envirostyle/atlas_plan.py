"""The atlas as a list of plates the user can edit, and the first proposal made by reading the whole map (pure Python).

A plate is a plain dict, saved in the project as JSON:
  id, kind, on         kind is one of KINDS; ``on`` = it goes in the atlas
  title, text          empty = written by EnviroStyle from the data
  layers               layer ids; empty = every theme
  extent               [xmin, ymin, xmax, ymax] of its own framing, None = the framing of the atlas
  place                'right' (map left, words right), 'left' (the opposite), 'full' (map on the whole plate)
  context              opacity of the other layers, 0-100
  words, legend, furniture    what is printed beside the map (on the cover ``legend`` is the index)
  time                 'layer id\\nfield' of the space-time cube
  why                  [template, params]: the reason it was proposed, or left out

A fact is what was read of one layer: id, name, theme, geometry, count, inside (features in the frame), classes,
quiet (all the classes look the same), dates, window (where most of it stands, see dense_window), measure,
top [(label, colour, count, position)], the largest class first.
"""
from __future__ import annotations

KINDS = ('cover', 'map', 'theme', 'zoom', 'layers', 'compare', 'time', 'numbers')
PLACES = ('right', 'left', 'full')
MAPS = ('cover', 'map', 'theme', 'zoom')       # the kinds with one map of their own
THEMES = {'water': 'Acqua', 'green': 'Verde', 'built': 'Edificato', 'roads': 'Mobilità', 'rail': 'Ferrovie',
          'poi': 'Luoghi', 'boundary': 'Confini', 'other': 'Altri temi'}
# what a map with this goal tells first
GOAL_THEMES = {
    'urban_planning': ('built', 'roads', 'rail', 'green', 'poi', 'water', 'other', 'boundary'),
    'environment': ('water', 'green', 'other', 'built', 'roads', 'rail', 'poi', 'boundary'),
    'healthcare': ('poi', 'other', 'roads', 'rail', 'built', 'green', 'water', 'boundary'),
    'mobility': ('roads', 'rail', 'poi', 'built', 'green', 'water', 'other', 'boundary'),
    'generic': ('poi', 'other', 'water', 'green', 'built', 'roads', 'rail', 'boundary'),
}
MAX_ZOOMS = 2
WHY = {
    'cover': 'Titolo e indice.',
    'map': 'Tutti i temi insieme, con la legenda.',
    'theme': '{n} elementi in questa inquadratura.',
    'empty': 'Nessun elemento in questa inquadratura.',
    'boundary': 'I confini si leggono già nella mappa d’insieme.',
    'zoom': 'Il {share}% degli elementi sta nel {area}% della tavola: a scala intera si ammucchiano.',
    'layers': '{n} temi sovrapposti: qui si vedono uno per uno.',
    'few': 'Con pochi temi basta la mappa d’insieme.',
    'compare': '{n} temi alla stessa scala, uno accanto all’altro.',
    'time': 'Date trovate nel campo «{field}».',
    'numbers': 'Conteggi e misure dai dati, fonti e metodo.',
    'habit': 'Di solito la togli: l’ho lasciata fuori.',
    'mine': 'Aggiunta da te.',
}
FACTS = {
    'count': '{name}: {n} elementi.',
    'measure': '{name}: {n} elementi, {measure} in tutto.',
    'top': 'La classe più numerosa è «{label}», {k} su {n}.',
    'window': 'Il {share}% sta in un’area pari al {area}% della tavola d’insieme.',
    'outside': '{n} elementi sono fuori da questa inquadratura.',
    'quiet': '{name}: {n} classi con quasi lo stesso colore, non ripetute in legenda.',
}


def new_page(kind, pages=(), layers=(), why=None, **changes):
    used, number = {p['id'] for p in pages}, 1
    while f'{kind}-{number}' in used:
        number += 1
    page = {'id': f'{kind}-{number}', 'kind': kind, 'on': True, 'title': '', 'text': '', 'layers': list(layers),
            'extent': None, 'place': 'right', 'context': 100 if kind == 'zoom' else 22, 'words': True, 'legend': True,
            'furniture': kind != 'cover', 'time': '', 'why': why or [WHY['mine'], {}]}
    page.update(changes)
    return page


def clean(data):
    """The plates read from a project; damaged parts go back to their default. None when there is no atlas in it."""
    if not isinstance(data, dict) or not isinstance(data.get('pages'), list):
        return None
    pages = []
    for row in data['pages']:
        if not isinstance(row, dict) or row.get('kind') not in KINDS:
            continue
        page = new_page(row['kind'], pages)
        if isinstance(row.get('id'), str) and row['id'] not in {p['id'] for p in pages}:
            page['id'] = row['id']
        for key in ('title', 'text', 'time'):
            page[key] = str(row.get(key) or '')
        for key in ('on', 'words', 'legend', 'furniture'):
            page[key] = bool(row.get(key, page[key]))
        page['layers'] = [str(x) for x in row.get('layers') or ()]
        if row.get('place') in PLACES:
            page['place'] = row['place']
        try:
            page['context'] = max(0, min(100, int(row.get('context', page['context']))))
            extent = [float(x) for x in row.get('extent') or ()]
            page['extent'] = extent if len(extent) == 4 and extent[0] < extent[2] and extent[1] < extent[3] else None
        except (TypeError, ValueError):
            pass
        why = row.get('why')
        if isinstance(why, list) and len(why) == 2 and isinstance(why[0], str) and isinstance(why[1], dict):
            page['why'] = why
        pages.append(page)
    return pages or None


# ------------------------------------------------------------------ reading the map
def dense_window(points, frame, cells=24, share=.7, largest=11):
    """The smallest window with the proportions of the frame that holds ``share`` of the points.

    Returns ([xmin, ymin, xmax, ymax], share held, share of the frame's area), or None when the points are few
    or spread over the frame."""
    xmin, ymin, xmax, ymax = frame
    width, height = xmax - xmin, ymax - ymin
    inside = [(x, y) for x, y in points if xmin <= x <= xmax and ymin <= y <= ymax]
    if len(inside) < 15 or width <= 0 or height <= 0:
        return None
    grid = [[0] * (cells + 1) for _ in range(cells + 1)]       # summed-area table, one empty row and column first
    for x, y in inside:
        grid[min(cells - 1, int((y - ymin) / height * cells)) + 1][min(cells - 1, int((x - xmin) / width * cells)) + 1] += 1
    for r in range(1, cells + 1):
        for c in range(1, cells + 1):
            grid[r][c] += grid[r - 1][c] + grid[r][c - 1] - grid[r - 1][c - 1]
    for size in range(3, largest + 1):
        best = max(((grid[r + size][c + size] - grid[r][c + size] - grid[r + size][c] + grid[r][c], -r, -c)
                    for r in range(cells - size + 1) for c in range(cells - size + 1)))
        if best[0] >= share * len(inside):
            r, c = -best[1], -best[2]
            window = [xmin + c * width / cells, ymin + r * height / cells,
                      xmin + (c + size) * width / cells, ymin + (r + size) * height / cells]
            return window, best[0] / len(inside), (size / cells) ** 2
    return None


def _overlap(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def groups(facts, goal='generic'):
    """[(theme, [facts])] in the order this goal tells them: a classified layer stands alone, plain ones go by theme."""
    order = GOAL_THEMES.get(goal, GOAL_THEMES['generic'])
    alone, plain = [], {}
    for fact in facts:
        if fact['classes'] > 1 or fact['theme'] == 'other':
            alone.append((fact['theme'], [fact]))
        else:
            plain.setdefault(fact['theme'], []).append(fact)
    found = alone + list(plain.items())
    return sorted(found, key=lambda g: order.index(g[0]) if g[0] in order else len(order))


def propose(facts, goal='generic', avoided=()):
    """The plates for this map, each with its reason; the ones that would add nothing are listed but left out.

    avoided: kinds the user usually takes out for this goal (Design Memory)."""
    pages = []

    def add(kind, layers=(), on=True, why=None, **changes):
        if on and kind in avoided:
            on, why = False, ('habit', {})
        key, params = why or (kind, {})
        pages.append(new_page(kind, pages, layers, [WHY[key], params], on=on, **changes))

    add('cover')
    add('map')
    themes, zooms = 0, []
    for theme, members in groups(facts, goal):
        inside = sum(f['inside'] for f in members)
        ids = [f['id'] for f in members]
        if not inside:
            add('theme', ids, False, ('empty', {}))
            continue
        if theme == 'boundary' and all(f['quiet'] or f['classes'] < 2 for f in members):
            add('theme', ids, False, ('boundary', {}))
            continue
        themes += 1
        # little to explain (one symbol): the map takes the whole plate
        plain = all(f['quiet'] or f['classes'] < 2 for f in members)
        add('theme', ids, why=('theme', {'n': inside}), place='full' if plain else 'right')
        for fact in members:
            if not fact.get('window') or len(zooms) >= MAX_ZOOMS:
                continue
            window, share, area = fact['window']
            if any(_overlap(window, z) > .5 for z in zooms):
                continue
            zooms.append(window)
            dx, dy = (window[2] - window[0]) * .06, (window[3] - window[1]) * .06
            add('zoom', [fact['id']], why=('zoom', {'share': round(100 * share), 'area': max(1, round(100 * area))}),
                extent=[window[0] - dx, window[1] - dy, window[2] + dx, window[3] + dy])
    shown = [f for f in facts if f['inside']]
    count = len(groups(shown))
    add('layers', on=count >= 3, why=('layers', {'n': count}) if count >= 3 else ('few', {}))
    add('compare', on=count >= 4, why=('compare', {'n': count}) if count >= 4 else ('few', {}))
    for fact in facts:
        for field in fact['dates'][:1]:
            add('time', [fact['id']], why=('time', {'field': field}), time=f'{fact["id"]}\n{field}')
    add('numbers')
    return pages


def words(page, facts):
    """[(template, params)]: what the data say about the layers of a plate. Counted, never guessed."""
    out = []
    for fact in facts:
        params = {'name': fact['name'], 'n': fact['count'], 'measure': fact['measure']}
        if fact['count'] >= 0 and page['kind'] != 'map':
            out.append((FACTS['measure' if fact['measure'] else 'count'], params))
        if page['kind'] in ('theme', 'zoom') and fact['top'] and not fact['quiet']:
            label, _color, k, _at = fact['top'][0]
            out.append((FACTS['top'], {'label': label, 'k': k, 'n': sum(row[2] for row in fact['top'])}))
        if page['kind'] == 'zoom' and fact.get('window'):
            _w, share, area = fact['window']
            out.append((FACTS['window'], {'share': round(100 * share), 'area': max(1, round(100 * area))}))
        if page['kind'] == 'theme' and not page['extent'] and 0 < fact['inside'] < fact['count']:
            out.append((FACTS['outside'], {'n': fact['count'] - fact['inside']}))
        if fact['quiet'] and page['legend']:
            out.append((FACTS['quiet'], {'name': fact['name'], 'n': fact['classes']}))
    return out


def changed_kinds(proposed, final):
    """({kinds the user took out}, {kinds the user brought back}) between the proposal and the atlas that was saved."""
    before = {p['id']: p for p in proposed}
    after = {p['id']: p for p in final}
    out = {p['kind'] for i, p in before.items() if p['on'] and not (i in after and after[i]['on'])}
    back = {p['kind'] for i, p in after.items() if p['on'] and not before.get(i, {'on': False})['on']}
    kept = {p['kind'] for p in final if p['on']}
    return out - kept, back


def add_new(pages, facts, known, goal='generic'):
    """The plates of an atlas the user already edited, plus those of the layers that joined the map since."""
    fresh = [f for f in facts if f['id'] not in known]
    if not fresh:
        return pages
    extra = [p for p in propose(fresh, goal) if p['kind'] in ('theme', 'zoom', 'time')]
    at = next((i for i, p in enumerate(pages) if p['kind'] in ('layers', 'compare', 'time', 'numbers')), len(pages))
    out = list(pages)
    for page in extra:
        page['id'] = new_page(page['kind'], out)['id']
        out.insert(at, page)
        at += 1
    return out


def palette_look(colors):
    """Paper and titles taken from the palette of the map; the titles are darkened until they read well."""
    from .matching import _make_oklch, contrast_ratio, to_oklch
    lightness, chroma, hue = to_oklch(colors.get('background') or '#FBF7EE')
    paper = _make_oklch(max(.965, lightness), min(chroma, .02), hue)
    lightness, chroma, hue = to_oklch(max(colors.values(), key=lambda c: to_oklch(c)[1]))
    accent = _make_oklch(lightness, chroma, hue)
    while contrast_ratio(accent, paper) < 5.5 and lightness > .1:
        lightness -= .03
        accent = _make_oklch(lightness, chroma, hue)
    return {'paper': paper, 'accent': accent}
