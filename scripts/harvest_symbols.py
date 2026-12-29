"""Collect real dataset titles for the signs of Symbol Studio from data.europa.eu.

Like harvest_open_data.py: only titles, languages, licences and catalogues are read, never data files. The words
searched are the first names of every concept in symbol_names.py. A title is not labelled by the query that found it
but by what it says (symbol_names.label_of), when the model is trained; here it is only collected.

    python scripts/harvest_symbols.py                # adds to data/training/symbols.jsonl
    python scripts/harvest_symbols.py ski_run spa    # only the names of these concepts
"""
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harvest_open_data as portal  # noqa: E402
from symbol_names import CONCEPTS  # noqa: E402

OUT = portal.OUT.with_name('symbols.jsonl')
NAMES = 7                # searched per concept: one in every language, and one more
portal.PAGES = 1
# only what is kept: a page is ten times lighter for the portal and for us
WANTED = 'id,title,translation_meta,catalog.id,distributions.license,distributions.download_url,distributions.access_url'


def fetch(query, page):
    url = portal.API + '?' + urllib.parse.urlencode({'q': query, 'filter': 'dataset', 'limit': 100, 'page': page, 'includes': WANTED})
    with urllib.request.urlopen(urllib.request.Request(url), timeout=60) as r:     # nosec B310: fixed https URL
        return json.load(r)['result']['results']


portal.fetch = fetch


def main():
    rows = {r['id']: r for r in map(json.loads, OUT.open(encoding='utf-8'))} if OUT.exists() else {}
    terms = list(dict.fromkeys(name for c, (_s, names) in CONCEPTS.items() if c in (sys.argv[1:] or CONCEPTS) for name in names.split('|')[:NAMES]))
    with ThreadPoolExecutor(portal.TOGETHER) as pool:
        for done, (term, items) in enumerate(zip(terms, pool.map(portal.pages_of, terms))):
            for item in items:
                lang, title = portal.original_title(item)
                licence = portal.open_licence(item)
                if lang in portal.LANGS and title and licence and item['id'] not in rows:
                    rows[item['id']] = {'id': item['id'], 'text': ' '.join(title.split())[:160], 'lang': lang, 'found_by': term,
                                        'catalog': (item.get('catalog') or {}).get('id', ''), 'license': licence, 'files': portal.file_names(item)}
            if done % 25 == 0:
                print(done, 'of', len(terms), term, len(rows), flush=True)
    with OUT.open('w', encoding='utf-8', newline='\n') as fh:
        for row in sorted(rows.values(), key=lambda r: r['id']):
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    print('kept', len(rows), '->', OUT)


if __name__ == '__main__':
    main()
