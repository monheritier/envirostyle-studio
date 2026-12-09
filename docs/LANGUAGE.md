# EnviroStyle Studio language support

Source strings are Italian. Bundled interface languages: English, Italiano, Français, Español, Deutsch, Português. Any other QGIS language, and any text missing from a catalogue, falls back to English.

- **Default:** follow QGIS locale. `locale/overrideFlag` is respected; without a QGIS override, the system locale is used.
- **Manual:** **⚙ Settings → Language / Lingua / Langue / Idioma / Sprache** → one of the six languages, or **Automatic (QGIS)**.
- The setting persists on the computer through `QSettings('EnviroStyle', 'Studio')`.
- Switching rebuilds the plugin window without editing source data or renderer styles, retaining the current QGIS project's undo data.
- The QGIS Processing Toolbox may need a plugin reload for its cached algorithm names to refresh.
- Translations use `i18n/envirostyle_en.qm` and a bundled Python fallback for newly translated strings; the fallback works even if Qt Linguist tools are not installed.

## Maintaining translations

The single English translation map is maintained in `scripts/translations_en.py` and copied to `envirostyle_qgis/i18n_catalog.py` when adding translations. Run:

```bash
python scripts/update_translations.py
```

This regenerates the source Qt `.ts` catalogue. If `lrelease` is available, the script also compiles `.qm`. The Python fallback is packaged and automatically handles all mapped strings that are not in the compiled Qt catalogue. The CI test suite checks language selection and core UI translations.

### French, Spanish, German, Portuguese

Texts are numbered in `envirostyle_qgis/i18n_langs/sources.py` (Italian source → id). Each language file (`fr.py`, `es.py`, `de.py`, `pt.py`) holds `T = {id: translation}`. After adding or changing UI strings:

```bash
python scripts/update_language_sources.py            # renumber sources (ids are stable)
python scripts/update_language_sources.py --worklist de   # ids still missing in German, with English text
```

`tests/test_i18n.py` checks every catalogue: at least 90% coverage, identical `{placeholders}` and leading/trailing spaces.

## Scope and limitations

Curated palette names are proper product names and remain in Italian when no English brand name exists. Geospatial layer names are never translated automatically. Exported GIS project and data field values are not rewritten. Some diagnostics from optional third-party components can reflect their underlying libraries' language. Complete native Qt UI validation still requires testing in QGIS desktop on both Qt5 and Qt6.
