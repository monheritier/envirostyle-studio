# EnviroStyle Studio 1.0.3 — GitHub repository update

Target repository: https://github.com/monheritier/envirostyle-studio (branch `main`).

This is an **overlay archive**, not a clone. Extract it directly to the root of your existing local Git checkout, overwriting matching files. Preserve `.git/`, `.github/`, existing `scripts/`, `sample_data/` and any other repository files. The QGIS package is a **different ZIP**.

## Windows PowerShell

From a directory containing your Git repository, run:

```powershell
cd "C:\PATH\TO\envirostyle-studio"
Expand-Archive -LiteralPath "$HOME\Downloads\EnviroStyle_Studio_v1.0.3_GitHub_aggiornamento.zip" -DestinationPath . -Force
python scripts/update_root_readmes_v103.py
python -m pytest -q tests/test_harmony_and_legend.py tests/test_symbol_automation.py tests/test_symbol_studio.py tests/test_release_consistency.py
# Remove old helper docs only IF you had applied the previous 1.0.7 overlay:
Remove-Item docs/RELEASE_NOTES_1.0.7.md -ErrorAction SilentlyContinue
Remove-Item scripts/update_root_readmes_v107.py -ErrorAction SilentlyContinue
# Optional, if present in the existing repository:
python scripts/package_plugin.py
git status
git add -A
git commit -m "Release EnviroStyle Studio v1.0.3 (non-experimental)"
git push origin main
```

If working in the GitHub web UI, extract this archive first and upload files to their existing paths. Uploading the ZIP itself does **not** replace source code. Root README statuses need the included script when working locally.

## Included

- `envirostyle_qgis/`: complete plugin source, with version `1.0.3` and `experimental=False`.
- `tests/`: Symbol Studio/harmony and release-metadata regression tests.
- `CHANGELOG.md`: consolidated 1.0.3 release history.
- `docs/RELEASE_NOTES_1.0.3.md`: QA, install and WebGIS limitations.
- `scripts/update_root_readmes_v103.py`: idempotent README status updater, including old 1.0.7 migration.
- `GITHUB_UPDATE_GUIDE.md`: this guide.

## Important

This is a release-number and metadata consolidation of the prior development snapshot, **not** an implementation of new features. No marketplace checkout or full print-layout-template studio is included.

The project explicitly chooses `experimental=False` for the QGIS plugin metadata. This is independent of test results: the build has not been verified here inside QGIS Desktop nor against a GeoServer instance. The existing CI workflows in your GitHub repository must be run separately.
