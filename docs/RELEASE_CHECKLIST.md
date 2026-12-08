# Release checklist (QGIS plugin repository)

## Before the first upload

- [ ] Create the public repository `github.com/monheritier/envirostyle-studio` and push: `git remote add origin https://github.com/monheritier/envirostyle-studio.git && git push -u origin main --tags`.
- [ ] Open, **while logged out** (private window): the repository home page (= `homepage`), the code (= `repository`) and `/issues` (= `tracker`). Issues must be enabled in the repository settings.
- [ ] GitHub Actions: both jobs green (`checks`, and `pyqgis` on QGIS 3.44 and 4.2). If an image tag is no longer available, update `.github/workflows/tests.yml`. Add a QGIS 4.4 image when one is published.

## Desktop acceptance (blocking for a stable release)

For **QGIS 3.44** and **QGIS 4.4**, at least on Windows and Linux, with a clean profile:
- [ ] Install the ZIP (*Install from ZIP*), open `sample_data/envirostyle_demo.qgs`, then run `scripts/desktop_smoke_test.py` in the Python console. All checks must pass. Keep `smoke_report_<version>.txt` and the screenshots.
- [ ] Look at the screenshots: thumbnails show the map; neighbouring areas use no water-like colour; the R1-R4 risk layer keeps its colours.
- [ ] By hand: the three starting points, *Show original*, *Restore* with the keep/delete dialog, the English interface (QGIS in English).
- [ ] When both versions pass, set `experimental=False` in `metadata.txt` and note it in the changelog.

## Every release

- [ ] `python -m pytest tests/test_pure.py`, and with QGIS' Python `python -m pytest tests/`.
- [ ] `bandit -q -r envirostyle_qgis` → no findings; `python scripts/check_qt6.py` → 0 problems; `pyflakes` clean.
- [ ] `python scripts/package_plugin.py` builds the ZIP. It refuses metadata placeholders and palettes without `rights_confirmed`.
- [ ] Tag `v<version>` on the commit the ZIP was built from (same source as `repository`).
- [ ] Palette provenance: only palettes listed as confirmed in `docs/PALETTE_PROVENANCE.md` are in `vocabulary.json`.
- [ ] Resource Sharing: still documented as not verified on QGIS 4 until the Resource Sharing plugin supports it.

After the upload, the QGIS team reviews the plugin (security scan included). Answer reviewer comments in the tracker.
