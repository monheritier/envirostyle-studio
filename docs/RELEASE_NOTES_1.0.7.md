# EnviroStyle Studio 1.0.7

**Make QGIS maps look professional in minutes, safely and offline, with Before/After and undo.**

## New in 1.0.7 — safety and reliability

A release with no new features: every undo and restore is now safe, so that no data are lost.

- **Temporary layers come back whole**: when Layer Doctor puts a repaired copy in place of a temporary (memory) layer, *Undo repair* brings back the same layer with all its features.
- **Backups never overwrite**: every Layer Doctor backup and repaired copy gets its own file.
- **Undo respects your later edits**: values and geometries you edited after a repair are kept when you undo it.
- **Honest messages when saving fails**: you are told whether anything was written; if part of the repair was saved, *Undo repair* stays available.
- **Undo survives a language change**, also for Layer Doctor and zoom scales.
- **Removing a temporary layer asks first**, and zoom-scale *Restore* leaves alone scales you changed later in QGIS.

## Install

In QGIS: *Plugins › Manage and Install Plugins › Install from ZIP*, then pick `envirostyle_qgis-1.0.7.zip` from the assets below. Requires QGIS 3.34 or later, including 4.x.

Full history: [CHANGELOG.md](../CHANGELOG.md). Previous release: [RELEASE_NOTES_1.0.6.md](RELEASE_NOTES_1.0.6.md).
