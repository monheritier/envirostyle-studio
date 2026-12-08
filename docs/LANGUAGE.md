# EnviroStyle Studio language support (v1.0.1)

EnviroStyle is bilingual: Italian original strings and English translations.

- **Default:** follow QGIS locale. `locale/overrideFlag` is respected; without a QGIS override, the system locale is used.
- **Manual:** **All features / Tutte le funzioni → Language / Lingua → English | Italiano | Automatic (QGIS)**.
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

## Scope and limitations

Curated palette names are proper product names and remain in Italian when no English brand name exists. Geospatial layer names are never translated automatically. Exported GIS project and data field values are not rewritten. Some diagnostics from optional third-party components can reflect their underlying libraries' language. Complete native Qt UI validation still requires testing in QGIS desktop on both Qt5 and Qt6.
